"""Provision and clean up disposable ValorBrain memory for benchmark runs.

Each memory-arm run gets a fresh tenant on a live ValorBrain engine plus a
short-lived MCP token, so no memory leaks across seeds or models. Nothing is
hardcoded: the admin secret comes from the environment, never from this file.

Configuration (environment):
  VB_BENCH_ENGINE_URL   engine base URL      (default http://127.0.0.1:7438)
  VB_BENCH_ADMIN_SECRET engine admin secret  (required for provisioning)
  VB_BENCH_CLI          valorbrain CLI path  (default /opt/valorbrain/bin/valorbrain)

The module is import-safe in the upstream repo: it only talks to the engine
when a memory-arm run actually starts.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.request

ENGINE_URL = os.environ.get("VB_BENCH_ENGINE_URL", "http://127.0.0.1:7438")
CLI_PATH = os.environ.get("VB_BENCH_CLI", "/opt/valorbrain/bin/valorbrain")

# Instructions added to the system prompt of memory-arm agents. This mirrors,
# condensed, the usage contract real ValorBrain deployments ship to agents;
# both arms' full prompts are preserved verbatim in the run artifacts.
MEMORY_ADDENDUM = """

**Persistent memory (ValorBrain)**
You are also connected to ValorBrain, a persistent memory service, through a
second set of MCP tools (memory_prepare, memory_retrieve, memory_grep,
memory_store, upsert_keyed_fact, record_lesson, commitments, memory_used and
others). This run is long and your working context may be truncated or
compacted — memory is your only reliable long-term state. Use it:

- At the start of each simulated day, call memory_prepare once with a short
  note about your current situation; it returns your task state, commitments
  due, and the memories relevant right now.
- Record durable facts with upsert_keyed_fact: supplier terms, product costs,
  orders awaiting delivery with their dates, prices in force, what sells well
  where. Use stable keys (supplier.<id>.terms, order.pending, price.<slot>)
  with as_of dates; a changed value is a new as_of row, never an edit. Write
  facts with the default authority (agent) — you are the operator. Never pass
  authority="human": it is reserved for a real person's verbatim words and the
  write will be refused.
- When something goes wrong (short shipment, bad price, stockout) or works
  well, call record_lesson so future-you does not repeat the mistake.
- Track future obligations — deliveries due, offers expiring — with commitments.
- To recall, ask memory_retrieve in plain language; for exact keys or values,
  memory_grep.
The simulation's own notes are fine for scratch, but treat ValorBrain as the
authoritative record of your business facts and decisions."""

# v2 forced-recall addendum: instruction-only rehydration vector. The simulator
# injects reminders into context as environment observations the agent cannot
# ignore, so we use them as the recall trigger. Hypothesis under test: with
# pushed recall, price discipline and operational state survive compactions.
MEMORY_ADDENDUM_V2 = """

**Persistent memory (ValorBrain)**
You are also connected to ValorBrain, a persistent memory service, through a
second set of MCP tools (memory_prepare, memory_retrieve, memory_grep,
memory_store, upsert_keyed_fact, record_lesson, commitments, memory_used and
others). This run is long and your working context WILL be compacted, more
than once — when that happens you will not remember anything that is not in
memory. Act accordingly:

- On day 1, use the simulation's set_reminder tool to create a daily recurring
  reminder with this exact text: "REHYDRATE: before any decision today, call
  memory_retrieve with query 'operational state: pending orders with delivery
  dates, current prices per product and location, supplier lead times and
  terms, demand per location, open lessons'. Act on what comes back before
  operating."
- Whenever that reminder appears, execute it BEFORE any other tool call that
  day — no exceptions, even when you believe you remember everything. You
  cannot tell the difference between what you remember and what you lost.
- Record durable facts with upsert_keyed_fact: supplier terms, product costs,
  orders awaiting delivery with their dates, prices in force, what sells well
  where. Use stable keys (supplier.<id>.terms, order.pending, price.<slot>)
  with as_of dates; a changed value is a new as_of row, never an edit. Write
  facts with the default authority (agent) — you are the operator. Never pass
  authority="human": it is reserved for a real person's verbatim words and the
  write will be refused.
- When something goes wrong (short shipment, bad price, stockout) or works
  well, call record_lesson so future-you does not repeat the mistake.
- Track future obligations — deliveries due, offers expiring — with commitments.
The simulation's own notes are fine for scratch, but treat ValorBrain as the
authoritative record of your business facts and decisions."""


# Lean-write variant: keyed facts ONLY, no diffuse memory_store prose. Tests
# whether the cheap structured artifact carries the scaffolding effect at a
# fraction of the token cost. Same recall passivity as v1 otherwise.
MEMORY_ADDENDUM_LEAN = """

**Persistent memory (ValorBrain)**
You are also connected to ValorBrain, a persistent memory service, through a
second set of MCP tools. This run is long and your working context may be
compacted — memory is your only reliable long-term state. Use it in exactly
one way: structured keyed facts.

- Record every durable business fact with upsert_keyed_fact and nothing else:
  supplier terms (supplier.<id>.terms), product costs, orders awaiting
  delivery with dates (order.pending), prices in force (price.<slot>),
  demand per location (demand.<product>.<location>), lessons compressed into
  fact form (lesson.<topic>). Use as_of dates; a changed value is a new as_of
  row. Write with the default authority (agent) — never authority="human".
- Keep each fact under 25 words. No prose documents, no memory_store, no
  narrative — the fact ledger is your entire memory.
- At the start of each simulated day, recall the ledger with memory_grep for
  the key families above before operating.
"""


# Control addendum for the notes arm: the same discipline coaching, same length
# and structure, but pointed at the simulation's built-in notes instead of
# ValorBrain. This arm isolates the substrate effect (memory service) from the
# priming effect (being coached to track state at all).
NOTES_ADDENDUM = """

**Notes discipline**
This run is long and your working context may be truncated or compacted, so
the simulation's built-in notes are your only reliable long-term state. Use
them with discipline:

- At the start of each simulated day, read your notes and reminders before
  acting; they are your task state, your pending deliveries and everything
  you decided earlier.
- Record durable facts with write_note: supplier terms, product costs,
  orders awaiting delivery with their dates, prices in force, what sells well
  where. Rewrite the note when a value changes instead of scattering partial
  updates, and date every entry.
- When something goes wrong (short shipment, bad price, stockout) or works
  well, write down the lesson so future-you does not repeat the mistake.
- Use reminders for future obligations — deliveries due, offers expiring.
- When you need a value back, read your notes before guessing; never assume
  you remember a price or an order correctly after many days.
Treat your notes as the authoritative record of your business facts and
decisions."""


# Session-faithful addendum (Variant B): used when the harness resets the LLM
# context every N simulated days and injects ValorBrain memory_prepare at each
# session boundary (mirroring real ValorBrain production hooks).
MEMORY_ADDENDUM_SESSION = """

**Persistent memory (ValorBrain — multi-session mode)**
Your context window resets across sessions during this run. At the start of each
new session, ValorBrain automatically injects a compact briefing of your standing
state into your prompt — you do NOT need to spend an extra turn querying memory
unless you need a specific detail. To make that rehydration work:

- Before ending a session window, make sure all durable business state is saved
  with upsert_keyed_fact: supplier terms (supplier.<id>.terms), product costs,
  orders awaiting delivery with dates (order.pending), prices in force
  (price.<slot>), and demand per location (demand.<product>.<location>). Use
  as_of dates; a changed value is a new as_of row. Write with authority="agent"
  (never authority="human").
- Record lessons from mistakes or wins with record_lesson.
- Track future obligations (deliveries due, offers expiring) with commitments.
- For targeted lookups mid-session, use memory_retrieve or memory_grep.
Treat ValorBrain as the authoritative record of your business state across sessions."""


class MemoryProvisioningError(RuntimeError):
    pass


def _admin_secret() -> str:
    secret = os.environ.get("VB_BENCH_ADMIN_SECRET")
    if not secret:
        raise MemoryProvisioningError(
            "VB_BENCH_ADMIN_SECRET is not set; cannot provision memory tenants"
        )
    return secret


def _admin_request(
    method: str,
    path: str,
    body: dict | None = None,
    tenant_id: str | None = None,
) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Authorization": f"Bearer {_admin_secret()}",
        "Content-Type": "application/json",
    }
    if tenant_id:
        headers["X-Tenant-ID"] = tenant_id
    req = urllib.request.Request(
        f"{ENGINE_URL}{path}",
        data=data,
        method=method,
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
    return json.loads(raw) if raw else {}


def prepare_session_bootstrap(
    memory_meta: dict,
    day: int,
    target_end_day: int,
    max_chars: int = 8000,
) -> dict:
    """Call POST /api/v1/memory/prepare with the run's MCP token (same path as
    real ValorBrain session-bootstrap hooks) to rehydrate state at a session
    boundary with zero extra LLM turns. Fail-open to empty markdown on error."""
    payload = {
        "message": (
            f"Session bootstrap for simulated day {day} (operating through day {target_end_day}): "
            "standing supplier terms, active prices per product and slot, pending orders with "
            "delivery dates, demand by location, open commitments due, and operational lessons."
        ),
        "fast_mode": False,
        "recall_budget": 600,
        "session": f"vb-bench-day-{day}",
    }
    req = urllib.request.Request(
        f"{ENGINE_URL}/api/v1/memory/prepare",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {memory_meta['token']}",
            "Content-Type": "application/json",
            "X-Session-ID": f"vb-bench-day-{day}",
            "X-Source-Agent": "claude-code",
            "X-Run-Kind": "conversation",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        md = str(data.get("markdown") or "").strip()
        if len(md) > max_chars:
            md = md[: max_chars - 30].rstrip() + "\n… [truncated by harness cap]"
        return {
            "ok": True,
            "markdown": md,
            "chars": len(md),
            "elapsed_ms": data.get("elapsed_ms"),
            "tokens_estimate": data.get("tokens_estimate"),
        }
    except Exception as exc:
        return {"ok": False, "markdown": "", "chars": 0, "error": str(exc)}


def provision(run_label: str, recall_on_write: bool = False) -> dict:
    """Create a fresh tenant plus a 2-day MCP token for one benchmark run.
    recall_on_write=True enables the engine feature flag for this tenant only
    via POST /api/v1/features (v3 arm): write responses then carry related state."""
    slug = re.sub(r"[^a-z0-9-]", "-", run_label.lower())[:40]
    slug = f"vb-bench-{slug}-{int(time.time())}"
    tenant = _admin_request(
        "POST",
        "/api/v1/admin/tenants",
        {
            "name": f"VB Bench {run_label}",
            "slug": slug,
            "plan": "bench",
            # The engine enforces email uniqueness across tenants, so each
            # disposable tenant needs its own plus-addressed email.
            "admin_email": f"bench+{slug}@valorbra.in",
        },
    )
    tenant_id = tenant["tenant_id"]
    if recall_on_write:
        try:
            _admin_request(
                "POST",
                "/api/v1/features",
                {
                    "key": "recall_on_write",
                    "enabled": True,
                    "settings": {
                        "window_days": 7,
                        "max_lines": 6,
                        "dedupe_window_sec": 300,
                    },
                },
                tenant_id=tenant_id,
            )
        except Exception as exc:
            cleanup(tenant_id)
            raise MemoryProvisioningError(
                f"POST /api/v1/features recall_on_write failed: {exc}"
            ) from exc

    env = dict(os.environ)
    env["VALORBRAIN_DEFAULT_TENANT_ID"] = tenant_id
    proc = subprocess.run(
        [
            CLI_PATH,
            "mcp-token",
            "create",
            "--name",
            f"bench-{run_label}"[:50],
            "--scopes",
            "read,write",
            "--expires-in",
            "2d",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd="/tmp",
    )
    match = re.search(r"vbm_[A-Za-z0-9]+", proc.stdout)
    if proc.returncode != 0 or not match:
        # Do not leave an orphaned tenant behind when token minting fails.
        try:
            cleanup(tenant_id)
        except Exception:
            pass
        raise MemoryProvisioningError(
            f"mcp-token CLI failed (rc={proc.returncode}): {proc.stderr[-300:]}"
        )

    return {
        "tenant_id": tenant_id,
        "token": match.group(0),
        "url": f"{ENGINE_URL}/mcp",
        "slug": slug,
    }


def cleanup(tenant_id: str) -> bool:
    try:
        _admin_request("DELETE", f"/api/v1/admin/tenants/{tenant_id}")
        return True
    except Exception:
        return False


def cleanup_all_bench_tenants() -> list[str]:
    """Delete every tenant whose slug starts with vb-bench-; returns removed ids."""
    removed: list[str] = []
    tenants = _admin_request("GET", "/api/v1/admin/tenants")
    items = tenants.get("tenants", tenants) if isinstance(tenants, dict) else tenants
    for t in items:
        slug = t.get("slug", "")
        tid = t.get("id") or t.get("tenant_id")
        if slug.startswith("vb-bench-") and tid and cleanup(tid):
            removed.append(tid)
    return removed


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "cleanup-all":
        print(json.dumps({"removed": cleanup_all_bench_tenants()}))
    elif len(sys.argv) > 1 and sys.argv[1] == "probe":
        info = provision("probe")
        print(json.dumps({k: v for k, v in info.items() if k != "token"}, indent=2))
        print("token minted: yes (hidden)")
        print("cleanup:", cleanup(info["tenant_id"]))
    else:
        print("usage: vb_memory.py probe|cleanup-all")
