#!/usr/bin/env python3
"""Checks of the IMP-021 filter in tools/supervisor.py, with a stand-in for the replay.

  /usr/bin/python3 imp-021-test_supervisor_filter.py <worktree>

Stdlib only. Every check prints one line; the exit code is 1 when one fails.
"""
import json
import sys
import tempfile
from pathlib import Path

W = Path(sys.argv[1])
sys.path.insert(0, str(W / "tools"))
import supervisor as S  # noqa: E402

TRAP = {"id": "crawl.010", "errors": ["step 6: title: expected 'Success!', device shows 'Saved!'"]}
GOOD = {"id": "crawl.004", "errors": ["step 6: title: expected 'Success!', device shows 'Saved!'"]}
OTHER = {"id": "edge.038", "errors": ["step 6: title: expected 'Success!', device shows 'Saved!'"]}
GONE = {"id": "crawl.999", "errors": ["no transition for click 'Nowhere' in state 'menu.main'"]}
REAL = S.replay_on_firmware
failed = 0


def check(name, cond, detail=""):
    global failed
    failed += not cond
    print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f": {detail}" if detail else ""))


def setup(t, mismatches):
    d = Path(t)
    (d / "crawl" / "legacy_sim").mkdir(parents=True, exist_ok=True)
    m = d / "crawl" / "legacy_sim" / "mismatches.json"
    m.write_text(json.dumps(mismatches))
    c = d / "crawl" / "legacy_sim" / "crawl.json"
    c.write_text('{"root": "x"}')
    S.MISMATCHES, S.CRAWL_RECORDING, S.OUT, S.VERDICTS = m, c, d / "supervisor", d / "supervisor" / "firmware_verdicts.json"
    S._tried_in_this_run.clear()


def stand_in(verdicts):
    calls = []

    def run(ids):
        calls.append(list(ids))
        return {i: verdicts.get(i, {"ok": None}) for i in ids}
    return run, calls


with tempfile.TemporaryDirectory() as t:
    setup(t, [TRAP, OTHER])
    S.replay_on_firmware = REAL
    units = S.units_from_worklist(replay=False)
    v, missing = S.firmware_verdicts(replay=False)
    check("no cache, dry run: nothing queued, both stories without a verdict",
          units == [] and v == {} and missing == ["crawl.010", "edge.038"], f"{units} {missing}")
    check("no cache, dry run: nothing written", not S.VERDICTS.exists() and not S.OUT.exists())

    run, calls = stand_in({"crawl.010": {"ok": False}, "edge.038": {"ok": False}})
    S.replay_on_firmware = run
    units = S.units_from_worklist(replay=True)
    check("both stories rejected by the firmware: no divergence unit, one replay for both",
          units == [] and calls == [["crawl.010", "edge.038"]], f"{units} {calls}")
    cached = json.loads(S.VERDICTS.read_text())
    check("verdicts kept with format and signature",
          cached["format"] == S.VERDICT_FORMAT and cached["signature"] == S.worklist_signature()
          and {k: x["ok"] for k, x in cached["stories"].items()} == {"crawl.010": False, "edge.038": False})
    queue = S.pending_units([])
    check("with the trap gone no divergence unit is queued; only widget units follow, as many as the base has",
          not any(u["kind"] == "divergence" for u in queue) and all(u["kind"] == "widget" for u in queue),
          f"{len(queue)} widget units")
    check("second call: served from the cache, no new replay", calls == [["crawl.010", "edge.038"]])

with tempfile.TemporaryDirectory() as t:
    setup(t, [TRAP, OTHER, GOOD, GONE])
    run, calls = stand_in({"crawl.010": {"ok": False}, "edge.038": {"ok": False}, "crawl.004": {"ok": True}})
    S.replay_on_firmware = run
    units = S.units_from_worklist(replay=True)
    check("mixed cause: the unit keeps only the story the firmware replays; the unknown id is not queued",
          len(units) == 1 and units[0]["stories"] == ["crawl.004"] and units[0]["key"] == "divergence:text-saved",
          f"{[u['stories'] for u in units]}")
    check("every story without a verdict is asked for, once", calls == [["crawl.010", "edge.038", "crawl.004", "crawl.999"]])
    _, missing = S.firmware_verdicts(replay=False)
    check("the story without a verdict stays listed as missing", missing == ["crawl.999"], f"{missing}")
    text = S.task_text(units[0])[0]
    check("brief names the spec model as the one that shows the unexpected screen",
          "The spec model shows, where the story expects what the firmware did:" in text and "legacy firmware showed" not in text)
    S.replay_on_firmware = lambda ids: {i: {"ok": True} for i in ids}

    setup(t, [GOOD])
    queue = S.pending_units([])
    check("a story the firmware replays still holds the widget units back",
          len(queue) >= 1 and queue[0]["kind"] == "divergence" and not any(u["kind"] == "widget" for u in queue[:1])
          and queue[0]["key"] == "divergence:text-saved", [u["key"] for u in queue[:3]])

    setup(t, [TRAP, OTHER])
    run, calls = stand_in({})
    S.replay_on_firmware = lambda ids: calls.append(list(ids)) or {}   # the script crashed or timed out
    units = S.units_from_worklist(replay=True)
    units2 = S.units_from_worklist(replay=True)
    check("replay gives no answer: nothing is queued (fail closed)", units == [] and units2 == [])
    check("... and it is tried once per run, not at every claim", calls == [["crawl.010", "edge.038"]], f"{calls}")
    _, missing = S.firmware_verdicts(replay=False)
    check("... both stories stay without a verdict", missing == ["crawl.010", "edge.038"])

    setup(t, [TRAP])
    run, calls = stand_in({"crawl.010": {"ok": None}})
    S.replay_on_firmware = run
    S.units_from_worklist(replay=True)
    cached = json.loads(S.VERDICTS.read_text())
    check("no verdict (ok null) is not kept as one", cached["stories"] == {} and "crawl.010" not in cached["stories"])

    setup(t, [TRAP])
    S.VERDICTS.parent.mkdir(parents=True, exist_ok=True)
    S.VERDICTS.write_text(json.dumps({"format": 1, "signature": "not-the-current-one", "stories": {"crawl.010": {"ok": True}}}))
    S.replay_on_firmware = lambda ids: calls.append(list(ids)) or {}
    units = S.units_from_worklist(replay=False)
    _, missing = S.firmware_verdicts(replay=False)
    check("a cache from another work list or recording is ignored", units == [] and missing == ["crawl.010"])

    setup(t, [TRAP])
    S.VERDICTS.write_text(json.dumps({"format": 99, "signature": S.worklist_signature(), "stories": {"crawl.010": {"ok": True}}}))
    units = S.units_from_worklist(replay=False)
    check("a cache of another format is ignored", units == [])

    S.VERDICTS.write_text(json.dumps({"format": 1, "signature": S.worklist_signature(), "stories": {"crawl.010": {"ok": True}}}))
    n = len(calls)
    units = S.units_from_worklist(replay=False)
    check("a matching cache is used without a replay", len(units) == 1 and units[0]["stories"] == ["crawl.010"]
          and len(calls) == n, f"{[u['stories'] for u in units]}, {len(calls) - n} replays")

    S.VERDICTS.write_text("not json")
    units = S.units_from_worklist(replay=False)
    check("a damaged cache file is ignored", units == [])

    setup(t, [TRAP])
    (Path(t) / "crawl" / "legacy_sim" / "crawl.json").write_text('{"root": "y"}')
    S.replay_on_firmware = lambda ids: calls.append(list(ids)) or {}
    units = S.units_from_worklist(replay=True)
    check("a changed recording makes the verdicts stale", units == [] and calls[-1] == ["crawl.010"])

    S.MISMATCHES = Path(t) / "nowhere.json"
    S.replay_on_firmware = lambda ids: (_ for _ in ()).throw(AssertionError("replay without a work list"))
    check("no work list: nothing queued, no replay, no missing", S.units_from_worklist(replay=True) == [] and S.firmware_verdicts(replay=True) == ({}, []))

S.replay_on_firmware = REAL
print(f"{failed} failed") if failed else print("all checks pass")
sys.exit(1 if failed else 0)
