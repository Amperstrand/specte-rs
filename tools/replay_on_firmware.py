#!/usr/bin/env python3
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
