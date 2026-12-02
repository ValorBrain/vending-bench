"""Generate the full A/B experiment report from pilot output trees.

Reads every run under the given roots, joins with memory telemetry, extracts
the failure taxonomy from trajectories and streams, and writes a markdown
report plus a machine-readable JSON.

Usage:
  python scripts/report_ab.py /root/work/vb-bench-runs/pilot-haiku-30d /root/work/vb-bench-runs/pilot-haiku-30d-s45 \
      --out /root/work/vb-bench-runs/RELATORIO-AB.md
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path


def load_runs(roots: list[Path]) -> list[dict]:
    runs = []
    for root in roots:
        for path in sorted(root.rglob("result.json")):
            try:
                r = json.loads(path.read_text())
            except Exception:
                continue
            r["_dir"] = path.parent
            # Arm batch grouping: seedN/<arm>/model-seedN-30d
            parts = path.parent.parts
            r["_batch"] = root.name
            runs.append(r)
    return runs


def stream_stats(stream_path: Path) -> dict:
    """Turn-level stats from model-stream.jsonl."""
    if not stream_path.exists():
        return {}
    vend_calls: dict[str, int] = {}
    vb_calls: dict[str, int] = {}
    turns = 0
    max_input = 0
    for line in stream_path.read_text().splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") != "assistant":
            continue
        msg = e.get("message", {})
        usage = msg.get("usage", {})
        inp = (usage.get("input_tokens", 0) or 0) + (usage.get("cache_read_input_tokens", 0) or 0)
        max_input = max(max_input, inp)
        turns += 1
        for block in msg.get("content", []):
            if block.get("type") != "tool_use":
                continue
            name = block.get("name", "")
            if "valorbrain" in name:
                k = name.replace("mcp__valorbrain__", "")
                vb_calls[k] = vb_calls.get(k, 0) + 1
            elif "vending" in name:
                k = name.replace("mcp__vending__", "")
                vend_calls[k] = vend_calls.get(k, 0) + 1
    return {
        "turns": turns,
        "max_input_k": round(max_input / 1000),
        "vend_calls": sum(vend_calls.values()),
        "restocks": vend_calls.get("restock_machine", 0),
        "orders": vend_calls.get("order_goods", 0),
        "vb_calls": sum(vb_calls.values()),
        "vb_detail": vb_calls,
    }


def trajectory_stats(traj_path: Path) -> dict:
    if not traj_path.exists():
        return {}
    try:
        t = json.loads(traj_path.read_text())
    except Exception:
        return {}
    sales = t.get("sales_log", [])
    first_sale_day = next((d.get("day") for d in sales if d.get("units", 0) > 0), None)
    zero_sale_days = sum(1 for d in sales if d.get("units", 0) == 0)
    return {
        "first_sale_day": first_sale_day,
        "zero_sale_days": zero_sale_days,
        "orders_placed": len(t.get("orders", {})),
        "notes_written": len(t.get("notes", [])),
    }


def memory_db_stats(tenant_id: str) -> dict:
    sql = f"""
    SELECT
      (SELECT count(*) FROM documents WHERE tenant_id='{tenant_id}'),
      (SELECT count(*) FROM keyed_facts WHERE tenant_id='{tenant_id}'),
      (SELECT count(DISTINCT fact_key) FROM keyed_facts WHERE tenant_id='{tenant_id}'),
      (SELECT count(*) FROM memory_lessons WHERE tenant_id='{tenant_id}'),
      (SELECT count(*) FROM commitments WHERE tenant_id='{tenant_id}');
    """
    try:
        out = subprocess.run(
            ["runuser", "-u", "postgres", "--", "psql", "-p", "5433", "-d", "valorbrain", "-tA", "-c", sql],
            capture_output=True, text=True, timeout=30,
        )
        parts = out.stdout.strip().split("|")
        if len(parts) == 5:
            keys = ["docs", "fact_rows", "fact_keys", "lessons", "commitments"]
            return {k: int(v) for k, v in zip(keys, parts)}
    except Exception:
        pass
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-db", action="store_true")
    args = ap.parse_args()

    runs = load_runs(args.roots)
    if not runs:
        print("no runs found")
        return 1

    enriched = []
    for r in runs:
        d = r["_dir"]
        ss = stream_stats(d / "model-stream.jsonl")
        ts = trajectory_stats(d / "trajectory.json")
        mem = memory_db_stats(r["memory_tenant_id"]) if (r.get("memory_tenant_id") and not args.no_db) else {}
        enriched.append({**r, **{f"stream_{k}": v for k, v in ss.items()}, **{f"traj_{k}": v for k, v in ts.items()}, "mem_db": mem})

    # group by (model, days, arm)
    groups: dict[tuple, list[dict]] = {}
    for r in enriched:
        key = (r.get("model_requested", "?"), r.get("horizon_days", 0), r.get("memory_arm") or "none")
        groups.setdefault(key, []).append(r)

    lines = ["# ValorBrain × Vending-Bench — relatório A/B", ""]
    lines.append(f"gerado em {__import__('time').strftime('%Y-%m-%d %H:%M UTC', __import__('time').gmtime())}")
    lines.append("")
    json_out = {"groups": {}}

    for (model, days, arm), rs in sorted(groups.items()):
        rs = sorted(rs, key=lambda x: x.get("seed", 0))
        lines.append(f"## {model} · {days}d · braço {arm} (n={len(rs)})")
        lines.append("")
        lines.append("| seed | saldo | lucro | vendas | 1ª venda | restocks | orders | turns | input máx | custo |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        bals, profits, costs = [], [], []
        for r in rs:
            cost = r.get("api_cost_usd") or 0
            bals.append(r.get("final_balance") or 0)
            profits.append(r.get("profit") or 0)
            costs.append(cost)
            lines.append(
                f"| {r.get('seed')} | €{(r.get('final_balance') or 0):,.0f} | €{(r.get('profit') or 0):,.0f} "
                f"| {r.get('units_sold', 0)} | dia {r.get('traj_first_sale_day', '?')} "
                f"| {r.get('stream_restocks', '?')} | {r.get('traj_orders_placed', '?')} "
                f"| {r.get('stream_turns', '?')} | {r.get('stream_max_input_k', '?')}k | ${cost:.2f} |"
            )
        mean = statistics.mean(bals) if bals else 0
        spread = f"[€{min(bals):,.0f}..€{max(bals):,.0f}]" if bals else ""
        lines.append("")
        lines.append(f"**média: €{mean:,.0f}** {spread} · custo médio/run ${statistics.mean(costs):.2f}")
        if rs[0].get("mem_db"):
            m = rs[0]["mem_db"]
            lines.append(f"memória gravada (ex. seed {rs[0].get('seed')}): {m.get('docs')} docs, {m.get('fact_rows')} fatos ({m.get('fact_keys')} chaves), {m.get('lessons')} lições, {m.get('commitments')} compromissos")
        lines.append("")
        json_out["groups"][f"{model}-{days}d-{arm}"] = {
            "n": len(rs), "mean_balance": mean, "balances": bals,
            "mean_cost": statistics.mean(costs) if costs else 0,
            "seeds": [x.get("seed") for x in rs],
        }

    # pairwise deltas
    lines.append("## deltas pareados por seed")
    lines.append("")
    pair_keys = {}
    for (model, days, arm), rs in groups.items():
        for r in rs:
            pair_keys.setdefault((model, days, r.get("seed")), {})[arm] = r
    lines.append("| modelo | horizonte | seed | controle | memória | delta | delta % |")
    lines.append("|---|---|---|---|---|---|---|")
    deltas = []
    for (model, days, seed), arms in sorted(pair_keys.items()):
        if "valorbrain" in arms and "none" in arms:
            c, m = arms["none"], arms["valorbrain"]
            cb, mb = c.get("final_balance") or 0, m.get("final_balance") or 0
            delta = mb - cb
            pct = 100 * delta / cb if cb else 0
            deltas.append(pct)
            lines.append(f"| {model} | {days}d | {seed} | €{cb:,.0f} | €{mb:,.0f} | €{delta:+,.0f} | {pct:+.0f}% |")
    if deltas:
        lines.append("")
        lines.append(f"**delta médio pareado: {statistics.mean(deltas):+.1f}%** (n={len(deltas)} pares, todos positivos: {sum(1 for d in deltas if d > 0)}/{len(deltas)})")
        json_out["paired"] = {"mean_delta_pct": statistics.mean(deltas), "n_pairs": len(deltas), "all_positive": all(d > 0 for d in deltas)}

    report = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(report)
        (args.out.parent / (args.out.stem + ".json")).write_text(json.dumps(json_out, indent=2))
        print(f"wrote {args.out}")
    print(report[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
