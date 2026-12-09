#!/usr/bin/env python3
"""LLM usage of the specte-rs sessions, read from the OpenCode session store.

The supervisor ledger has durations and outcomes, no tokens (IMP-017). The session
store of OpenCode keeps one row per session with its token counts, so the usage of
a unit run or of a lane can be measured after the fact, by title and by directory.
Read-only. It does not see Hermes sessions, which keep their own store.

    python3 docs/research/experiments/2026-12-08-llm-usage/llm_usage.py [--ledger build/supervisor/ledger.jsonl]
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import sqlite3
import statistics as st

DB = os.path.expanduser("~/.local/share/opencode/opencode.db")
UNIT_PREFIX = "specte-"          # the supervisor's titles: specte-<unit>
KEPT = ("tokens_input", "tokens_output", "tokens_reasoning", "tokens_cache_read")


def in_scope(directory: str | None) -> bool:
    return bool(directory) and ("specte" in directory or "specter" in directory or directory == "/root/rewrite")


def kind(title: str) -> str:
    if title.startswith(UNIT_PREFIX + "divergence"):
        return "unit: divergence"
    if title.startswith(UNIT_PREFIX + "widget"):
        return "unit: widget"
    if title.startswith(UNIT_PREFIX):
        return "unit: other"
    return "lane session"


def day(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%m-%d")


def m(x: float) -> str:
    return f"{x / 1e6:,.2f}M"


def load() -> list[tuple]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        "select title, directory, model, tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, time_created "
        "from session order by time_created").fetchall()
    con.close()
    return [r for r in rows if in_scope(r[1])]


def table(rows: list[tuple], key) -> None:
    agg: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for r in rows:
        c = agg[key(r)]
        c["sessions"] += 1
        for name, v in zip(("input", "output", "reasoning", "cache_read"), r[3:7]):
            c[name] += v or 0
    for k in sorted(agg):
        c = agg[k]
        print(f"  {k:16s} sessions {c['sessions']:3d}  input {m(c['input']):>9}  output {m(c['output']):>7}"
              f"  reasoning {m(c['reasoning']):>7}  cache_read {m(c['cache_read']):>9}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="build/supervisor/ledger.jsonl")
    args = ap.parse_args()
    rows = load()
    tot = collections.Counter()
    for r in rows:
        tot["sessions"] += 1
        for name, v in zip(("input", "output", "reasoning", "cache_read"), r[3:7]):
            tot[name] += v or 0
    print(f"sessions in scope: {tot['sessions']}, {day(rows[0][7])} to {day(rows[-1][7])} (UTC)")
    print(f"total: input {m(tot['input'])}  output {m(tot['output'])}  reasoning {m(tot['reasoning'])}  cache_read {m(tot['cache_read'])}")
    print("\nby day (UTC):")
    table(rows, lambda r: day(r[7]))
    print("\nby kind:")
    table(rows, lambda r: kind(r[0] or ""))
    lanes = sorted((r for r in rows if kind(r[0] or "") == "lane session"), key=lambda r: -(r[4] or 0))
    lane_out = sum(r[4] or 0 for r in lanes)
    print(f"\nlane sessions hold {100 * lane_out / max(1, tot['output']):.0f}% of the output tokens; the largest:")
    for r in lanes[:8]:
        print(f"  {day(r[7])} output {r[4] or 0:>9,}  cache_read {m(r[6] or 0):>9}  {(r[0] or '')[:60]}")
    units = [r for r in rows if (r[0] or "").startswith(UNIT_PREFIX) and not (r[0] or "").startswith(UNIT_PREFIX + "rs")]
    outcomes: dict[str, str] = {}
    if os.path.exists(args.ledger):
        for line in open(args.ledger):
            rec = json.loads(line)
            log = (rec.get("log") or "").split("/")[-1]
            outcomes[log] = rec.get("outcome")
    print("\nsupervisor unit runs (the session title names the unit; the ledger names the log file):")
    for k in ("unit: divergence", "unit: widget"):
        sel = [r for r in units if kind(r[0]) == k]
        if not sel:
            continue
        joined = [(r, next((o for log, o in outcomes.items() if log.startswith(r[0][len(UNIT_PREFIX):] + "-")), None)) for r in sel]
        green = [r for r, o in joined if o == "green"]
        print(f"  {k}: runs {len(sel)}, of which green in the ledger {len(green)}; per run, median: output "
              f"{int(st.median(r[4] or 0 for r in sel)):,}  uncached input {m(st.median(r[3] or 0 for r in sel))}  "
              f"cache_read {m(st.median(r[6] or 0 for r in sel))}")
    print("  models:", collections.Counter((r[2] or "").replace('"', "").replace("{", "").replace("}", "")[:44] for r in rows).most_common(4))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
