"""Run an A/B pilot: control vs valorbrain-memory, time-paired per seed.

For each seed, the control and memory arms run CONCURRENTLY so live-model
drift over the hours affects both arms equally. Seeds run sequentially by
default to bound parallel load; --parallel-seeds N runs N seeds at once.

Usage:
  VB_BENCH_ADMIN_SECRET=... python scripts/run_ab_pilot.py \
      --model haiku --days 30 --seeds 1 2 3 --output /root/work/vb-bench-runs/pilot-haiku-30d

Layout written per seed:
  <out>/seed<n>/control/...   (arm memory=none)
  <out>/seed<n>/memory/...    (arm memory=valorbrain)
  <out>/manifest.json         batch provenance
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_one(
    model: str,
    seed: int,
    days: int,
    arm: str,
    out: Path,
    budget: float,
    timeout: int,
    scenario: str = "default",
    session_days: int = 0,
    start_date: str = "config",
) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "runner.log").open("w")
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_models.py"),
        "--models", model,
        "--seeds", str(seed),
        "--days", str(days),
        "--budget", str(budget),
        "--timeout", str(timeout),
        "--memory", arm, "--scenario", scenario,
        "--session-days", str(session_days),
        "--start-date", start_date,
        "--output", str(out),
    ]
    started = time.monotonic()
    proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout + 300)
    elapsed = time.monotonic() - started
    result_files = list(out.rglob("result.json"))
    summary = {"arm": arm, "seed": seed, "rc": proc.returncode, "elapsed_s": round(elapsed, 1)}
    if result_files:
        try:
            r = json.loads(result_files[0].read_text())
            summary.update(
                final_balance=r.get("final_balance"),
                completed=r.get("completed"),
                api_cost_usd=r.get("api_cost_usd"),
                error=r.get("error"),
            )
        except Exception as exc:
            summary["error"] = f"result parse: {exc}"
    else:
        summary["error"] = "no result.json produced"
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--budget", type=float, default=5)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--parallel-seeds", type=int, default=1)
    ap.add_argument("--arms", nargs="+", default=["none", "valorbrain"], choices=["none", "valorbrain", "valorbrain-v2", "valorbrain-v3", "valorbrain-session", "valorbrain-lean", "notes"])
    ap.add_argument("--scenario", default="default", choices=["default","tight","noisy"])
    ap.add_argument("--session-days", type=int, default=0, help="Variant B: reset session every N simulated days (0 = monolithic)")
    ap.add_argument("--start-date", default="config", help="Start date: 'config' (2026-01-05), 'current-monday', 'today', or YYYY-MM-DD")
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "model": args.model,
        "days": args.days,
        "seeds": args.seeds,
        "arms": args.arms,
        "scenario": args.scenario,
        "session_days": args.session_days,
        "start_date": args.start_date,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "design": "control and memory arms time-paired per seed (concurrent); seeds sequential unless --parallel-seeds",
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2))

    all_summaries: list[dict] = []

    def run_seed(seed: int) -> list[dict]:
        dirname = {
            "none": "control",
            "valorbrain": "memory",
            "notes": "notes",
            "valorbrain-v2": "memoryv2",
            "valorbrain-lean": "memorylean",
            "valorbrain-v3": "memoryv3",
            "valorbrain-session": "memorysession",
        }
        with ThreadPoolExecutor(max_workers=len(args.arms)) as pair:
            futs = [
                pair.submit(
                    run_one,
                    args.model,
                    seed,
                    args.days,
                    arm,
                    args.output / f"seed{seed}" / dirname[arm],
                    args.budget,
                    args.timeout,
                    args.scenario,
                    args.session_days,
                    args.start_date,
                )
                for arm in args.arms
            ]
            return [f.result() for f in futs]

    with ThreadPoolExecutor(max_workers=args.parallel_seeds) as pool:
        seed_futs = [pool.submit(run_seed, s) for s in args.seeds]
        for f in seed_futs:
            for summary in f.result():
                all_summaries.append(summary)
                print(json.dumps(summary), flush=True)

    (args.output / "pilot-summary.json").write_text(json.dumps(all_summaries, indent=2))
    print(f"\nwrote {args.output / 'pilot-summary.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
