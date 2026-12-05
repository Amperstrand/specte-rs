#!/usr/bin/env python3
"""Coverage of the spec by the user stories (generated status, never hand-written).

  python3 tools/coverage.py             # summary
  python3 tools/coverage.py --list      # list the unexercised transitions

Replays every story through the spec model and records which transitions and
states actually fire. Transitions are classified as `simulator` (reachable in
the legacy unix simulator) or `hardware` (need an SD card, camera, smartcard or
printer), so the number says how much of the testable surface the acceptance
suite really pins down.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import validate_spec  # noqa: E402
from specter_harness.spec import SpecModel, load_spec  # noqa: E402

HW = re.compile(r"(^|\.|_)(sd|qrcode|qr|scan|camera|smartcard|javacard|card|printer|memorycard)(_|\.|$)")
HW_CMD = {"loadsdtxt", "savesdtxt", "qrcode", "scan", "showqr", "print", "listsdfiles"}


def hardware_transition(t: dict, states: dict) -> bool:
    return bool(HW.search(t["from"]) or HW.search(str(t.get("to"))) or HW.search(str(t.get("push")))
                or HW.search(str(t.get("pipeline"))))


class Recording(SpecModel):
    fired: list

    def _find_transition(self, action):  # type: ignore[override]
        t = super()._find_transition(action)
        if t is not None:
            self.fired.append(t)
        return t

    def _answer_prompt(self, confirm, yes, no):  # type: ignore[override]
        before = len(self.fired)
        try:
            return super()._answer_prompt(confirm, yes, no)
        finally:
            if len(self.fired) == before:
                # prompts answered inside host flows are found through a helper
                pass


def key(t: dict) -> tuple:
    return (t["from"], t.get("do"), t.get("arg"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true", help="machine-readable summary on stdout")
    args = ap.parse_args()
    spec = load_spec()
    by_key = {key(t): t for t in spec["transitions"]}
    fired_keys: set = set()
    states_seen: set = set()
    cmds_seen: set = set()

    orig = validate_spec.SpecModel
    for story in spec["stories"]:
        recs: list = []

        def factory(*a, **k):
            m = Recording(*a, **k)
            m.fired = recs
            return m

        validate_spec.SpecModel = factory
        errors = validate_spec.replay(spec, story)
        validate_spec.SpecModel = orig
        if errors:
            print(f"story {story['id']} does not replay: {errors[0]}")
        for t in recs:
            fired_keys.add(key(t))
        for step in story["steps"]:
            if step.get("action") == "host":
                cmds_seen.add(step["request"].split(" ")[0])
                cmds_seen.add(step["request"].split(" ")[0].split("&")[0])

    # states reached: from the transitions fired + their explicit targets
    for k in fired_keys:
        t = by_key.get(k)
        if t:
            states_seen.add(t["from"])
            for nxt in (t.get("to"), t.get("push")):
                if nxt and not str(nxt).startswith("$"):
                    states_seen.add(nxt)
    states_seen.add("boot")

    total = len(spec["transitions"])
    hw = [t for t in spec["transitions"] if hardware_transition(t, spec["states"])]
    hw_keys = {key(t) for t in hw}
    sim_keys = {key(t) for t in spec["transitions"]} - hw_keys
    sim_fired = fired_keys & sim_keys
    all_states = set(spec["states"])
    hw_states = {s for s in all_states if HW.search(s)}
    cmds_total = set(spec["commands"])
    cmds_hw = {c for c in cmds_total if c in HW_CMD or "sd" in c or "qr" in c.lower()}
    cmds_sim = cmds_total - cmds_hw

    summary = {
        "transitions_total": total,
        "transitions_fired": len(fired_keys & set(by_key)),
        "transitions_simulator_testable": len(sim_keys),
        "transitions_simulator_fired": len(sim_fired),
        "states_total": len(all_states),
        "states_seen": len(states_seen & all_states),
        "host_commands_total": len(cmds_total),
        "host_commands_exercised": len(cmds_seen & cmds_total),
        "host_commands_simulator_testable": len(cmds_sim),
        "stories": len(spec["stories"]),
    }
    summary["coverage_simulator_percent"] = round(100 * len(sim_fired) / max(1, len(sim_keys)), 1)
    summary["coverage_states_percent"] = round(100 * len(states_seen & all_states) / max(1, len(all_states)), 1)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"stories: {summary['stories']}")
        print(f"transitions: {summary['transitions_fired']}/{total} fired "
              f"({summary['transitions_simulator_fired']}/{summary['transitions_simulator_testable']} of the simulator-testable ones "
              f"= {summary['coverage_simulator_percent']}%, {len(hw_keys)} need hardware fixtures)")
        print(f"states: {summary['states_seen']}/{summary['states_total']} seen ({summary['coverage_states_percent']}%, "
              f"{len(hw_states)} hardware-only)")
        print(f"host commands: {summary['host_commands_exercised']}/{summary['host_commands_total']} exercised "
              f"({summary['host_commands_simulator_testable']} simulator-testable)")
    if args.list:
        print("\nunexercised simulator-testable transitions:")
        for t in spec["transitions"]:
            if key(t) not in fired_keys and key(t) in sim_keys:
                print(f"  {t['from']:<34} {t.get('do'):<6} {str(t.get('arg'))[:40]:<40} -> {t.get('to')}")
        print("\nunexercised states (simulator-testable):")
        for s in sorted(all_states - states_seen - hw_states):
            print("  ", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
