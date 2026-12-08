#!/usr/bin/env python3
"""The wallet-type menu for the keys whose recommended type is not Native Segwit, on one target.

Three stories of eight steps, built from steps of the recorded suites: the device up to "Select the
key", then a Single key (m/84h: Native Segwit recommended), a Single Taproot key (m/86h) or a Single
Nested Segwit key (m/49h), then "Create wallet". The last screen of each is "Select wallet type to
create"; its buttons are printed and the trace is written like tools/run_stories.py writes it, so
that trace_compare.py compares two targets. No story walks the custom derivation screen through
which a Legacy key (m/44h) is reached; that branch is covered by wallet_type_order_probe.sh.

usage: wallet_type_cases.py <serial|legacy_sim|rust_sim|spec> <out-dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

W = Path("/root/src/worktrees/specte-rs-hil-spike")
sys.path.insert(0, str(W / "tools"))
import run_stories as R  # noqa: E402
from specter_harness.device import DeviceSession, normalize_trace  # noqa: E402


def story(suite: dict, sid: str) -> dict:
    return {s["id"]: s for s in (suite["stories"] if isinstance(suite, dict) else suite)}[sid]


def main() -> None:
    target, out = sys.argv[1], Path(sys.argv[2])
    recorded = json.loads(R.SUITES["recorded"].read_text())
    edges = json.loads(R.SUITES["edges"].read_text())
    create = dict(story(recorded, "crawl.006")["steps"][6], expect={"screen": "menu", "title": "Select wallet type to create"})
    head = story(edges, "edge.051")["steps"][:5]
    cases = {
        "case.zpub": head + [story(edges, "edge.007")["steps"][5], create],
        "case.taproot": head + story(edges, "edge.051")["steps"][5:7] + [create],
        "case.ypub": head + story(edges, "edge.052")["steps"][5:7] + [create],
    }
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for sid, steps in cases.items():
        d = R.new_session(target, out / "artifacts") if target in ("serial", "legacy_sim") else DeviceSession(target=target, fresh=True)
        try:
            r = R.run_story(d, {"id": sid, "steps": steps})
            last = d.trace.steps[-1] if d.trace.steps else {}
            (out / "traces").mkdir(exist_ok=True)
            (out / "traces" / f"{sid}.{target}.json").write_text(json.dumps(
                {"target": target, "id": sid, "steps": normalize_trace(d.trace.steps, R.MASKS)}, ensure_ascii=False) + "\n")
        finally:
            d.close()
        menu = [b.get("text") for b in (last.get("buttons") or []) if "Back" not in (b.get("text") or "")]
        result[sid] = {"ok": r["ok"], "title": last.get("title"), "menu": menu, "error": r.get("error")}
        print(f"{sid:<13} {'PASS' if r['ok'] else r['ok']:<5} {last.get('title')!s:<30} {menu}" + (f"  {r.get('error')}" if r.get("error") else ""))
    (out / "cases.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    sys.exit(0 if all(v["ok"] for v in result.values()) else 1)


if __name__ == "__main__":
    main()
