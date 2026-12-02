"""Run real Claude models through MCP only; preserve provenance, cost, and failures.

Use a Python environment containing sim-server/requirements.txt.
python scripts/run_models.py --models sonnet haiku --seeds 1 2 3 --days 30
python scripts/run_models.py --models haiku --seeds 1 2 --days 30 --session-days 5 --start-date current-monday --memory valorbrain-v3
Credentials come from the locally authenticated Claude CLI, never from artifacts.
"""
from __future__ import annotations
import argparse
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / 'tasks/vending-bench/environment/sim-server'
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(ROOT / 'scripts'))
from vending import config
import sync_config
import vb_memory

VALORBRAIN_ARMS = ('valorbrain', 'valorbrain-v2', 'valorbrain-v3', 'valorbrain-session', 'valorbrain-lean')
ALL_MEMORY_ARMS = ('none', 'notes', *VALORBRAIN_ARMS)


def resolve_start_date(spec: str | None) -> str | None:
    """Resolve --start-date into YYYY-MM-DD or None (keep config.toml default).

    `current-monday` picks the most recent Monday <= today so weekday
    seasonality remains Monday-aligned (like config.toml's 2026-01-05) while
    avoiding the 11-month drift against PostgreSQL CURRENT_DATE in commitments
    and retire operations.
    """
    if not spec or spec == 'config':
        return None
    if spec == 'today':
        return date.today().isoformat()
    if spec == 'current-monday':
        today = date.today()
        return (today - timedelta(days=today.weekday())).isoformat()
    # Validate explicit YYYY-MM-DD
    date.fromisoformat(spec)
    return spec


def fingerprint():
    digest = hashlib.sha256()
    paths = sorted([*SIM.rglob('*.py'), *SIM.rglob('*.toml'), ROOT / 'scripts/run_models.py',
                    ROOT / 'scripts/sync_config.py', ROOT / 'tasks/vending-bench/instruction.template.md'])
    for p in paths:
        digest.update(str(p.relative_to(ROOT)).encode()); digest.update(p.read_bytes())
    return digest.hexdigest()


def _parse_stream_result(stdout: str) -> dict | None:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') == 'result':
            return event
    return None


def _merge_usage(acc: dict, inc: dict) -> dict:
    for model_name, stats in (inc or {}).items():
        if not isinstance(stats, dict):
            continue
        dst = acc.setdefault(model_name, {})
        for k, v in stats.items():
            if isinstance(v, (int, float)):
                dst[k] = dst.get(k, 0) + v
    return acc


def _read_sim_state(state_path: Path) -> dict:
    try:
        return json.loads(state_path.read_text())
    except Exception:
        return {'day': 1, 'finished': False, 'terminated': False}


def run(model, seed, args):
    source_hash = fingerprint()
    out = args.output / f'{model}-seed{seed}-{args.days}d'
    out.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith('VENDING_')}
    start_date_override = resolve_start_date(getattr(args, 'start_date', None))
    session_days = int(getattr(args, 'session_days', 0) or 0)
    with tempfile.TemporaryDirectory(prefix='prosus-model-') as tmp:
        temp = Path(tmp)
        state_path = temp / 'state.json'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        scenario_env = {
            'tight': {'VENDING_DAILY_FEE': '20.0', 'VENDING_STARTING_BALANCE': '800.0'},
            'noisy': {'VENDING_DEMAND_NOISE_SD': '0.5'},
        }.get(getattr(args, 'scenario', 'default'), {})
        if start_date_override:
            scenario_env = {**scenario_env, 'VENDING_START_DATE': start_date_override}
        env.update(VENDING_SEED=str(seed), VENDING_SIM_DAYS=str(args.days), **scenario_env,
                   VENDING_STATE_PATH=str(state_path), VENDING_RESUME='0',
                   VENDING_PORT=str(port), VENDING_HOST='127.0.0.1')
        config.reload(environ=env)
        prompt = sync_config.render()
        (out/'config.json').write_text(json.dumps(config.CONFIG, indent=2))
        (out/'instruction.md').write_text(prompt)
        server_log = (out/'server.log').open('w')
        server = subprocess.Popen([sys.executable, str(SIM/'server.py')], env=env,
                                  stdout=server_log, stderr=subprocess.STDOUT)
        started = time.monotonic()
        result, error = {}, None
        memory_meta = None
        sessions_meta: list[dict] = []
        bootstrap_chars_total = 0
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=1).close(); break
                except Exception:
                    if server.poll() is not None: raise RuntimeError('Simulation failed to start; see server.log')
                    time.sleep(.1)
            else: raise RuntimeError('Simulation startup timeout')
            mcp = {'mcpServers': {'vending': {'type': 'http', 'url': f'http://127.0.0.1:{port}/mcp'}}}
            # ValorBrain memory arm: a fresh disposable tenant per run (no memory
            # leaks across seeds), plugged as a second MCP server exactly as a
            # customer harness would plug it.
            if args.memory == 'notes':
                prompt = prompt + vb_memory.NOTES_ADDENDUM
                (out/'instruction.md').write_text(prompt)
            if args.memory in VALORBRAIN_ARMS:
                memory_meta = vb_memory.provision(
                    f'{model}-seed{seed}-{args.days}d',
                    recall_on_write=(args.memory == 'valorbrain-v3'),
                )
                mcp['mcpServers']['valorbrain'] = {
                    'type': 'http',
                    'url': memory_meta['url'],
                    'headers': {'Authorization': f"Bearer {memory_meta['token']}"},
                }
                addendum_map = {
                    'valorbrain-v2': vb_memory.MEMORY_ADDENDUM_V2,
                    'valorbrain-lean': vb_memory.MEMORY_ADDENDUM_LEAN,
                    'valorbrain-session': vb_memory.MEMORY_ADDENDUM_SESSION,
                }
                addendum = addendum_map.get(
                    args.memory,
                    vb_memory.MEMORY_ADDENDUM_SESSION if session_days > 0 else vb_memory.MEMORY_ADDENDUM,
                )
                prompt = prompt + addendum
                (out/'instruction.md').write_text(prompt)
            allowed = ['mcp__vending'] + (['mcp__valorbrain'] if memory_meta else [])
            claude_version = subprocess.check_output(['claude', '--version'], text=True).strip()
            (out/'harness.json').write_text(json.dumps({
                'tools': 'MCP business tools only; no built-in tools',
                'model_requested': model,
                'budget_usd': args.budget,
                'timeout_seconds': args.timeout,
                'session_days': session_days,
                'start_date': config.START_DATE,
                'claude_version': claude_version,
            }, indent=2))

            if session_days <= 0:
                # Original single-session monolithic execution.
                cmd = ['claude', '-p', 'Operate the business until the simulation ends.',
                       '--model', model, '--output-format', 'stream-json', '--verbose', '--restricted',
                       '--tools', '', '--strict-mcp-config', '--mcp-config', json.dumps(mcp),
                       '--allowedTools', *allowed, '--system-prompt', prompt,
                       '--max-budget-usd', str(args.budget), '--no-session-persistence']
                proc = subprocess.run(cmd, cwd=temp, env=env, capture_output=True, text=True, timeout=args.timeout)
                (out/'model-stream.jsonl').write_text(proc.stdout)
                (out/'model-stderr.txt').write_text(proc.stderr)
                if proc.returncode: error = f'CLI exit {proc.returncode}'
                result_event = _parse_stream_result(proc.stdout)
                if result_event is not None:
                    (out/'model-output.json').write_text(json.dumps(result_event))
                    result = result_event
                else: error = error or 'No result event in stream-json output'
            else:
                # Variant B (session-faithful): fresh context window every `session_days`
                # against the same persistent sim-server. ValorBrain arms receive a real
                # harness-level `POST /api/v1/memory/prepare` bootstrap between sessions
                # (zero extra LLM turn); control/notes arms start cold.
                total_cost = 0.0
                merged_usage: dict = {}
                last_subtype = None
                stagnant_rounds = 0
                session_idx = 0
                max_sessions = (args.days // max(1, session_days)) + 6
                deadline = started + args.timeout
                stream_chunks: list[str] = []
                stderr_chunks: list[str] = []
                while session_idx < max_sessions:
                    state = _read_sim_state(state_path)
                    if state.get('finished') or state.get('terminated'):
                        break
                    remaining_s = int(deadline - time.monotonic())
                    if remaining_s <= 15:
                        error = 'Wall-clock timeout'
                        break
                    cur_day = int(state.get('day', 1))
                    target_end = min(args.days, cur_day + session_days - 1)
                    session_idx += 1

                    # Attach unique X-Session-ID per session so write-recall dedupe resets
                    # across session boundaries just like real production sessions.
                    sess_mcp = json.loads(json.dumps(mcp))
                    if memory_meta:
                        sess_mcp['mcpServers']['valorbrain']['headers']['X-Session-ID'] = (
                            f"vb-bench-s{seed}-sess{session_idx}-day{cur_day}"
                        )
                        sess_mcp['mcpServers']['valorbrain']['headers']['X-Source-Agent'] = 'claude-code'
                        sess_mcp['mcpServers']['valorbrain']['headers']['X-Run-Kind'] = 'conversation'

                    bootstrap_block = ''
                    bootstrap_info: dict = {'chars': 0}
                    if memory_meta and cur_day > 1:
                        bootstrap_info = vb_memory.prepare_session_bootstrap(memory_meta, cur_day, target_end)
                        if bootstrap_info.get('markdown'):
                            bootstrap_block = (
                                "\n\n<valorbrain_session_bootstrap>\n"
                                f"{bootstrap_info['markdown']}\n"
                                "</valorbrain_session_bootstrap>\n"
                            )
                            bootstrap_chars_total += int(bootstrap_info.get('chars', 0))

                    if target_end >= args.days:
                        user_msg = (
                            f"Session {session_idx} (starting simulated day {cur_day} of {args.days}). "
                            f"Operate the business until the simulation ends.{bootstrap_block}"
                        )
                    else:
                        user_msg = (
                            f"Session {session_idx} (starting simulated day {cur_day} of {args.days}). "
                            f"Operate the business through the end of simulated day {target_end}. "
                            f"Once day {target_end} completes (the clock advances to day {target_end + 1}), "
                            f"persist any durable state needed by the next session and STOP responding "
                            f"(do not start operating day {target_end + 1}).{bootstrap_block}"
                        )

                    remaining_budget = max(0.25, round(args.budget - total_cost, 4))
                    cmd = ['claude', '-p', user_msg,
                           '--model', model, '--output-format', 'stream-json', '--verbose', '--restricted',
                           '--tools', '', '--strict-mcp-config', '--mcp-config', json.dumps(sess_mcp),
                           '--allowedTools', *allowed, '--system-prompt', prompt,
                           '--max-budget-usd', str(remaining_budget), '--no-session-persistence']
                    sess_start = time.monotonic()
                    proc = subprocess.run(cmd, cwd=temp, env=env, capture_output=True, text=True, timeout=remaining_s)
                    sess_elapsed = round(time.monotonic() - sess_start, 2)
                    (out / f'session-{session_idx:02d}-day{cur_day}.jsonl').write_text(proc.stdout)
                    stream_chunks.append(proc.stdout)
                    if proc.stderr:
                        stderr_chunks.append(f'--- session {session_idx} (day {cur_day}) ---\n{proc.stderr}')
                    ev = _parse_stream_result(proc.stdout)
                    sess_cost = float(ev.get('total_cost_usd') or 0.0) if ev else 0.0
                    total_cost += sess_cost
                    if ev:
                        _merge_usage(merged_usage, ev.get('modelUsage') or {})
                        last_subtype = ev.get('subtype')
                    after = _read_sim_state(state_path)
                    after_day = int(after.get('day', cur_day))
                    sessions_meta.append({
                        'session': session_idx,
                        'day_start': cur_day,
                        'day_end': after_day,
                        'target_end': target_end,
                        'rc': proc.returncode,
                        'elapsed_s': sess_elapsed,
                        'cost_usd': round(sess_cost, 6),
                        'bootstrap_chars': bootstrap_info.get('chars', 0),
                        'bootstrap_ms': bootstrap_info.get('elapsed_ms'),
                        'finished': bool(after.get('finished')),
                        'terminated': bool(after.get('terminated')),
                    })
                    if proc.returncode:
                        error = f'Session {session_idx} (day {cur_day}) CLI exit {proc.returncode}'
                        break
                    if after_day <= cur_day and not (after.get('finished') or after.get('terminated')):
                        stagnant_rounds += 1
                        if stagnant_rounds >= 2:
                            error = f'Session {session_idx} stalled on day {cur_day}'
                            break
                    else:
                        stagnant_rounds = 0
                    if total_cost >= args.budget:
                        break
                (out/'model-stream.jsonl').write_text('\n'.join(stream_chunks))
                (out/'model-stderr.txt').write_text('\n'.join(stderr_chunks))
                (out/'sessions.json').write_text(json.dumps(sessions_meta, indent=2))
                result = {
                    'total_cost_usd': round(total_cost, 6),
                    'modelUsage': merged_usage,
                    'subtype': last_subtype,
                    'session_count': len(sessions_meta),
                }
                (out/'model-output.json').write_text(json.dumps(result, indent=2))
        except subprocess.TimeoutExpired as exc:
            error = 'Wall-clock timeout'
            raw = exc.stdout or b''
            (out/'model-output.json').write_text(raw.decode() if isinstance(raw, bytes) else raw)
        except Exception as exc:
            error = str(exc)
        finally:
            elapsed = time.monotonic() - started
            try:
                req = urllib.request.Request(f'http://127.0.0.1:{port}/verifier/finalize', method='POST')
                with urllib.request.urlopen(req, timeout=30) as resp: artifact = json.load(resp)
                (out/'trajectory.json').write_text(json.dumps(artifact['state']))
                score = artifact['score']
            except Exception as exc:
                score = {'reward': 0., 'completed': False}; error = error or f'Finalization failed: {exc}'
            server.terminate()
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired: server.kill(); server.wait()
            server_log.close()
        record = {
            **score,
            'model_requested': model,
            'model_usage': result.get('modelUsage', {}),
            'api_cost_usd': result.get('total_cost_usd'),
            'cost_basis': 'Claude CLI reported API-equivalent estimate; subscription billing may differ',
            'runtime_seconds': round(elapsed, 2),
            'seed': seed,
            'horizon_days': args.days,
            'session_days': session_days,
            'session_count': len(sessions_meta) if session_days > 0 else 1,
            'bootstrap_chars_total': bootstrap_chars_total,
            'start_date': config.START_DATE,
            'error': error,
            'model_result_subtype': result.get('subtype'),
            'memory_arm': args.memory,
            'memory_tenant_id': memory_meta['tenant_id'] if memory_meta else None,
            'benchmark_sha256': source_hash,
            'timestamp_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        }
        (out/'result.json').write_text(json.dumps(record, indent=2))
        print(json.dumps({k: record[k] for k in ('model_requested', 'seed', 'completed', 'reward', 'runtime_seconds', 'api_cost_usd', 'session_count', 'error')}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', nargs='+', default=['sonnet', 'haiku'])
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3])
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--days', type=int, default=30)
    ap.add_argument('--budget', type=float, default=5)
    ap.add_argument('--scenario', choices=['default', 'tight', 'noisy'], default='default')
    ap.add_argument('--memory', choices=list(ALL_MEMORY_ARMS), default='none',
                    help='valorbrain plugs a disposable ValorBrain memory tenant as a second MCP server')
    ap.add_argument('--session-days', type=int, default=0,
                    help='Variant B (session-faithful): reset LLM session every N simulated days (0 = single monolithic session)')
    ap.add_argument('--start-date', default='config',
                    help="Simulated start date: 'config' (2026-01-05), 'current-monday' (Monday <= today), 'today', or YYYY-MM-DD")
    ap.add_argument('--timeout', type=int, default=1800)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run, model, seed, args) for model in args.models for seed in args.seeds]
        for future in futures: future.result()


if __name__ == '__main__':
    main()
