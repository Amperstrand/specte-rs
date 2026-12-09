#!/usr/bin/env python3
"""IMP-021: the supervisor replays a work-list story on the firmware before a unit is built for it.

Exact-anchor edits to tools/supervisor.py and tools/status.py of the worktree given as argv[1],
and a new tools/replay_on_firmware.py. Every anchor must be found exactly once, or nothing
is written. The hunk that corrects the heading of a unit's brief is marked BRIEF.
"""
import sys
from pathlib import Path

W = Path(sys.argv[1])
new: dict[str, str] = {}
edits: dict[str, list[tuple[str, str]]] = {"tools/supervisor.py": [], "tools/status.py": []}

# ------------------------------------------------------------ the new script
new["tools/replay_on_firmware.py"] = r'''#!/usr/bin/env python3
"""Replay recorded stories on the legacy firmware; one JSON object on stdout.

  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
      .venv/bin/python tools/replay_on_firmware.py crawl.010 edge.038

A recorded story is a valid oracle only if the firmware still does what was
recorded: on 2026-12-06 two of the 55 recorded stories were wrong, and the units
sent on them turned green without making anything right (IMP-021). The
supervisor builds a unit for a story of the work list only when this script
says the firmware replays it.

Output, as the last line: {"stories": {"<id>": {"ok": true | false | null,
"step": n, "shown": "...", "expect": {...}, "errors": [...]}}, "unknown_ids": [...]}.
`ok` is null when no verdict was reached (the simulator did not start, a step
raised): nothing is proven then. Exit code 0 when every requested id got a
verdict, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))


def recorded_stories() -> dict[str, dict]:
    """Every candidate story of the recording, by id: the ids of the suites and of the work list."""
    import crawl_legacy as C

    ctx = json.loads((C.OUT_DIR / "crawl.json").read_text())
    cands, _ = C.recorded_stories(ctx, 40, 60)
    return {s["id"]: s for s in cands}


def verdict(story: dict) -> dict:
    """Replay one story on a fresh simulator: what the firmware shows at every step against what the story expects."""
    import crawl_legacy as C
    from specter_harness.expectations import check_expectation

    res: dict = {"ok": None}
    d = None
    try:
        d = C.new_session()
        C.boot(d, {"boot_sids": set(), "boot_screens": []})
        res["ok"] = True
        for i, step in enumerate(story["steps"][2:], start=2):   # steps 0 and 1 are the boot's two PIN entries
            C.perform(d, [{"do": step["action"], **{k: v for k, v in step.items() if k not in ("action", "expect")}}])
            snap = C.observe(d)
            errs = check_expectation(snap, step.get("expect") or {})
            if errs:
                res.update(ok=False, step=i, action={k: v for k, v in step.items() if k != "expect"},
                           expect=step.get("expect"), shown=C.short(snap), errors=errs)
                break
    except Exception as ex:  # noqa: BLE001
        res.update(ok=None, error=f"{type(ex).__name__}: {str(ex)[:160]}")
    finally:
        if d is not None:
            try:
                d.close()
            except Exception:  # noqa: BLE001
                pass
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+", help="story ids of the recording (crawl.NNN, edge.NNN)")
    args = ap.parse_args()
    stories = recorded_stories()
    out: dict = {"stories": {}, "unknown_ids": []}
    for sid in args.ids:
        st = stories.get(sid)
        if st is None:
            out["unknown_ids"].append(sid)
            continue
        out["stories"][sid] = verdict(st)
    print(json.dumps(out, ensure_ascii=False), flush=True)
    got = [v for v in out["stories"].values()]
    return 0 if not out["unknown_ids"] and got and all(v["ok"] is not None for v in got) else 1


if __name__ == "__main__":
    sys.exit(main())
'''

S = edits["tools/supervisor.py"]

# ------------------------------------------------------------ docstring
S.append((
"A work unit is either a recorded path the spec model does not replay (the work\n"
"list in build/crawl/legacy_sim/mismatches.json) or, once that list is drained,\n",
"A work unit is either a recorded path that the spec model does not replay but the\n"
"legacy firmware does (the work list in build/crawl/legacy_sim/mismatches.json,\n"
"screened by tools/replay_on_firmware.py) or, once that list is drained,\n"))

# ------------------------------------------------------------ constants
S.append((
'MISMATCHES = ROOT / "build" / "crawl" / "legacy_sim" / "mismatches.json"\n',
'MISMATCHES = ROOT / "build" / "crawl" / "legacy_sim" / "mismatches.json"\n'
'CRAWL_RECORDING = MISMATCHES.with_name("crawl.json")\n'
'# IMP-021: which stories of the work list the legacy firmware replays, by id. A unit is\n'
'# built only for a story with "ok": true; a story without a verdict is never queued.\n'
'VERDICTS = OUT / "firmware_verdicts.json"\n'
'VERDICT_FORMAT = 1\n'
'REPLAY_TIMEOUT = 300        # one story on the simulator, seconds\n'))

# ------------------------------------------------------------ queue: verdicts, filter
S.append((
"def units_from_worklist() -> list[dict]:\n"
"    if not MISMATCHES.exists():\n"
"        return []\n"
"    groups: dict[str, dict] = {}\n"
"    for it in json.loads(MISMATCHES.read_text()):\n"
"        errs = it.get(\"errors\", [])\n",
r'''def worklist_signature() -> str:
    """Changes when the work list or the recording changes: then every verdict is computed again."""
    h = hashlib.sha256()
    for p in (MISMATCHES, CRAWL_RECORDING):
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def replay_on_firmware(ids: list[str]) -> dict[str, dict]:
    """What tools/replay_on_firmware.py says about these story ids; {} when it did not answer."""
    try:
        p = subprocess.run(["tools/netns-exec", ".venv/bin/python", "tools/replay_on_firmware.py", *ids], cwd=ROOT,
                           capture_output=True, text=True, timeout=REPLAY_TIMEOUT * max(1, len(ids)) + 120,
                           env={**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
                                "PYTHONDONTWRITEBYTECODE": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"replay on the firmware did not answer: {type(e).__name__}")
        return {}
    line = next((l for l in reversed(p.stdout.splitlines()) if l.startswith('{"stories": ')), None)
    if line is None:
        log(f"replay on the firmware gave no verdict (exit {p.returncode}): {p.stderr.strip()[-200:]}")
        return {}
    try:
        return json.loads(line)["stories"]
    except (ValueError, KeyError, TypeError):
        return {}


_tried_in_this_run: set[str] = set()   # a story that got no verdict is replayed once per supervisor run


def firmware_verdicts(replay: bool = True) -> tuple[dict[str, dict], list[str]]:
    """(verdict by story id, work-list stories without one).

    A recorded story is a valid oracle only if the firmware still does what was recorded
    (IMP-021). tools/replay_on_firmware.py answers that, one boot of the legacy simulator
    per story, so the answers are kept until the work list or the recording changes. A
    dry run only reads them: it starts no simulator.
    """
    if not MISMATCHES.exists():
        return {}, []
    ids = [it["id"] for it in json.loads(MISMATCHES.read_text())]
    cache: dict = {}
    if VERDICTS.exists():
        try:
            cache = json.loads(VERDICTS.read_text())
        except (OSError, ValueError):
            cache = {}
    if cache.get("format") != VERDICT_FORMAT or cache.get("signature") != worklist_signature():
        cache = {}
    verdicts: dict[str, dict] = dict(cache.get("stories") or {})
    wanted = [i for i in ids if verdicts.get(i, {}).get("ok") is not True and i not in _tried_in_this_run]
    if wanted and replay:
        _tried_in_this_run.update(wanted)
        fresh = replay_on_firmware(wanted)
        verdicts.update({k: v for k, v in fresh.items() if v.get("ok") is not None})   # no verdict: not kept
        OUT.mkdir(parents=True, exist_ok=True)
        VERDICTS.write_text(json.dumps({"format": VERDICT_FORMAT, "signature": worklist_signature(), "ts": utc(),
                                        "stories": verdicts}, indent=1, ensure_ascii=False) + "\n")
        log(f"firmware replays {sum(1 for v in fresh.values() if v.get('ok') is True)} of {len(fresh)} "
            f"work-list stories just replayed")
    missing = [i for i in ids if i not in verdicts]
    return verdicts, missing


def units_from_worklist(replay: bool = True) -> list[dict]:
    """One unit per cause over the stories of the work list that the legacy firmware replays.

    A story the firmware does not replay is a wrong story: a unit sent on it can turn green
    only without making anything right, and two did (IMP-021). A story without a verdict is
    not queued either: nothing is proven for it.
    """
    verdicts, _ = firmware_verdicts(replay)
    groups: dict[str, dict] = {}
    for it in json.loads(MISMATCHES.read_text()) if MISMATCHES.exists() else []:
        if verdicts.get(it["id"], {}).get("ok") is not True:
            continue
        errs = it.get("errors", [])
'''))

S.append((
"def pending_units(rows: list[dict]) -> list[dict]:\n",
"def pending_units(rows: list[dict], replay: bool = True) -> list[dict]:\n"))
S.append((
"    for u in units_from_worklist() or []:\n",
"    for u in units_from_worklist(replay=replay) or []:\n"))

# ------------------------------------------------------------ BRIEF: the heading of the error list
S.append((
r'''                f"The legacy firmware showed:\n{errs}\n\n"''',
r'''                f"The spec model shows, where the story expects what the firmware did:\n{errs}\n\n"'''))

# ------------------------------------------------------------ check mode and main
S.append((
"def main() -> int:\n"
"    ap = argparse.ArgumentParser()\n",
r'''def check_worklist(rows: list[dict]) -> int:
    """The firmware's verdict on every story of the work list and the queue they give (IMP-021).
    Replays the stories that have no verdict yet and keeps the answers. No unit starts."""
    if not MISMATCHES.exists():
        print("work list: none")
        return 0
    held = False
    lock = None
    if OUT.exists():
        lock = (OUT / "lock").open("w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            held = True   # a supervisor runs in this checkout: read its answers, start no simulator
    verdicts, _ = firmware_verdicts(replay=not held)
    print(f"work list: {MISMATCHES} ({utc()}), verdicts kept in {VERDICTS.name}" + (", read only: a supervisor runs" if held else ""))
    for it in json.loads(MISMATCHES.read_text()):
        v = verdicts.get(it["id"])
        if v is None:
            print(f"  - {it['id']}: no verdict: the replay did not answer; not queued")
        elif v.get("ok") is True:
            print(f"  - {it['id']}: the firmware replays it")
        else:
            print(f"  - {it['id']}: the firmware does NOT replay it: step {v.get('step')} shows {v.get('shown')}"
                  f", the story expects {json.dumps(v.get('expect'), ensure_ascii=False)[:110]}")
    queue = pending_units(rows, replay=False)
    print("queue:")
    for q in queue:
        print(f"  - {q['key']} attempt {q['attempt']} ({q['kind']})")
    if not queue:
        print("  (empty)")
    if lock is not None:
        lock.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
'''))
S.append((
'    ap.add_argument("--dry-run", action="store_true")\n'
"    args = ap.parse_args()\n",
'    ap.add_argument("--dry-run", action="store_true")\n'
'    ap.add_argument("--check-worklist", action="store_true",\n'
'                    help="replay the stories of the work list on the firmware and keep the verdicts; no unit starts")\n'
"    args = ap.parse_args()\n"))
S.append((
"    rows = read_ledger()\n"
"    queue = pending_units(rows)\n",
"    rows = read_ledger()\n"
"    if args.check_worklist:\n"
"        return check_worklist(rows)\n"
"    queue = pending_units(rows, replay=not args.dry_run)\n"))
S.append((
"    if not queue:\n"
"        print(\"  (empty)\")\n"
"    if args.dry_run:\n"
"        return 0\n",
"    if not queue:\n"
"        print(\"  (empty)\")\n"
"    if args.dry_run:\n"
"        _, missing = firmware_verdicts(replay=False)\n"
"        if missing:\n"
"            print(f\"  ({len(missing)} work-list story(ies) without a firmware verdict, not queued: \"\n"
"                  f\"{', '.join(missing[:8])}. `tools/supervisor.py --check-worklist` replays them)\")\n"
"        return 0\n"))

# ------------------------------------------------------------ status.py: the count
T = edits["tools/status.py"]
T.append((
"            out.append(f\"  - {it.get('id')}: {err[:150]}\")\n"
"    return out\n",
"            out.append(f\"  - {it.get('id')}: {err[:150]}\")\n"
"        v = ROOT / \"build\" / \"supervisor\" / \"firmware_verdicts.json\"   # IMP-021\n"
"        if v.exists():\n"
"            sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
"            import supervisor  # noqa: E402  (stdlib only; for worklist_signature)\n"
"            w = json.loads(v.read_text())\n"
"            if w.get(\"signature\") != supervisor.worklist_signature():\n"
"                out.append(\"  firmware verdicts: stale (the work list or the recording changed since they were taken)\")\n"
"            else:\n"
"                got = {k: x for k, x in (w.get(\"stories\") or {}).items() if k in {it.get(\"id\") for it in j}}\n"
"                bad = sorted(k for k, x in got.items() if x.get(\"ok\") is False)\n"
"                out.append(f\"  firmware replays {sum(1 for x in got.values() if x.get('ok') is True)} of {len(j)} of them; \"\n"
"                           f\"does not replay {len(bad)}\" + (f\" ({', '.join(bad[:8])})\" if bad else \"\") + f\" ({age(v)})\")\n"
"    return out\n"))

# ------------------------------------------------------------ apply
texts: dict[str, str] = {}
for rel, pairs in edits.items():
    t = (W / rel).read_text()
    for old, new_text in pairs:
        n = t.count(old)
        assert n == 1, (rel, n, old[:80])
        t = t.replace(old, new_text)
    texts[rel] = t
for rel, t in texts.items():
    (W / rel).write_text(t)
(W / "tools/replay_on_firmware.py").write_text(new["tools/replay_on_firmware.py"])
(W / "tools/replay_on_firmware.py").chmod(0o755)
print("written:", {k: len(v) for k, v in edits.items()}, "+ tools/replay_on_firmware.py")
