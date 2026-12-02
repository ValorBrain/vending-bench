"""Analyze A/B benchmark runs: join result.json files with ValorBrain memory stats.

Usage:
  python scripts/analyze_ab.py /root/work/vb-bench-runs/pilot [--memory-db]

Reads every */result.json under the given directory tree, groups runs by
(model, memory_arm, days), and prints per-run and aggregate tables. With
--memory-db it also queries the engine database for per-tenant memory usage
counts (documents, keyed facts, lessons, commitments, tool operations) —
run on the engine host as a user with read access (uses sudo -u postgres psql).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def load_runs(root: Path) -> list[dict]:
    runs = []
    for path in sorted(root.rglob("result.json")):
        try:
            r = json.loads(path.read_text())
        except Exception:
            continue
        r["_dir"] = str(path.parent)
        # The batch directory name encodes the arm for pilots launched as
        # separate invocations; memory_arm inside the file is authoritative
        # when present.
        runs.append(r)
    return runs


def fmt_money(v) -> str:
    return f"€{v:,.0f}" if isinstance(v, (int, float)) else "-"


def memory_stats(tenant_id: str) -> dict:
    sql = f"""
    SELECT
      (SELECT count(*) FROM documents WHERE tenant_id='{tenant_id}') AS docs,
      (SELECT count(*) FROM keyed_facts WHERE tenant_id='{tenant_id}') AS facts,
      (SELECT count(*) FROM memory_lessons WHERE tenant_id='{tenant_id}') AS lessons,
      (SELECT count(*) FROM commitments WHERE tenant_id='{tenant_id}') AS commitments,
      (SELECT count(*) FROM usage_events WHERE tenant_id='{tenant_id}' AND operation='memory_retrieve') AS retrieves,
      (SELECT count(*) FROM usage_events WHERE tenant_id='{tenant_id}' AND operation='memory_prepare') AS prepares,
      (SELECT count(*) FROM usage_events WHERE tenant_id='{tenant_id}' AND operation='memory_used') AS used_declared;
    """
    try:
        out = subprocess.run(
            ["runuser", "-u", "postgres", "--", "psql", "-p", "5433", "-d", "valorbrain", "-tA", "-c", sql],
            capture_output=True, text=True, timeout=30,
        )
        parts = out.stdout.strip().split("|")
        if len(parts) == 7:
            keys = ["docs", "facts", "lessons", "commitments", "retrieves", "prepares", "used_declared"]
            return {k: int(v) for k, v in zip(keys, parts)}
    except Exception:
        pass
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--memory-db", action="store_true")
    args = ap.parse_args()

    runs = load_runs(args.root)
    if not runs:
        print(f"no result.json files under {args.root}")
        return 1

    print(f"{'model':<10} {'arm':<10} {'seed':<5} {'days':<5} {'balance':>10} {'profit':>10} "
          f"{'sold':>6} {'calls':>6} {'cost':>7} {'time':>7} {'err'}")
    print("-" * 100)
    groups: dict[tuple, list[dict]] = {}
    for r in sorted(runs, key=lambda x: (x.get("model_requested", ""), x.get("memory_arm") or "none", x.get("seed", 0))):
        arm = r.get("memory_arm") or "none"
        key = (r.get("model_requested"), arm, r.get("horizon_days"))
        groups.setdefault(key, []).append(r)
        err = (r.get("error") or "")[:18]
        cost = r.get("api_cost_usd")
        print(f"{r.get('model_requested','?'):<10} {arm:<10} {r.get('seed','?'):<5} {r.get('horizon_days','?'):<5} "
              f"{fmt_money(r.get('final_balance')):>10} {fmt_money(r.get('profit')):>10} "
              f"{r.get('units_sold',0):>6} {r.get('tool_calls',0):>6} "
              f"{('$%.2f' % cost) if cost else '-':>7} {('%ds' % r.get('runtime_seconds',0)):>7} {err}")
        if args.memory_db and r.get("memory_tenant_id"):
            stats = memory_stats(r["memory_tenant_id"])
            if stats:
                print(f"{'':>22} memory: docs={stats['docs']} facts={stats['facts']} lessons={stats['lessons']} "
                      f"commitments={stats['commitments']} | retrieves={stats['retrieves']} prepares={stats['prepares']}")

    print("\n=== aggregate (mean ± spread) ===")
    for (model, arm, days), rs in sorted(groups.items()):
        bals = [x.get("final_balance") for x in rs if isinstance(x.get("final_balance"), (int, float))]
        comp = sum(1 for x in rs if x.get("completed"))
        costs = [x.get("api_cost_usd") for x in rs if x.get("api_cost_usd")]
        toks = []
        for x in rs:
            tot = 0
            for m, u in (x.get("model_usage") or {}).items():
                tot += sum(u.get(k, 0) or 0 for k in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
            if tot:
                toks.append(tot)
        if bals:
            mean = sum(bals) / len(bals)
            lo, hi = min(bals), max(bals)
            print(f"{model} / {arm} / {days}d: n={len(bals)} completed={comp} "
                  f"mean={fmt_money(mean)} [{fmt_money(lo)}..{fmt_money(hi)}] "
                  f"cost/run=${sum(costs)/len(costs):.2f}" if costs else "", end="")
            if toks:
                print(f" tokens/run≈{sum(toks)//len(toks)/1e6:.1f}M", end="")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
