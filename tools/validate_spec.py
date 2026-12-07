#!/usr/bin/env python3
"""Validate the UX spec and replay every story through the spec model.

  python3 tools/validate_spec.py            # integrity + story replay
  python3 tools/validate_spec.py --verbose  # print every step

Integrity: every transition target, menu id, screen template and command gui
reference must exist; every state must be reachable from the initial state.
Story replay: the model (python/specter_harness/spec.py) executes the user
actions of each story and every `expect` is checked against the resulting
snapshot. This is the TDD anchor for the spec itself: a story that the model
cannot walk is a contradiction between the story and the flow tables.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.expectations import check_expectation, snapshot_template  # noqa: E402
from specter_harness.spec import SpecError, SpecModel, load_spec, normalize_label, SYMBOL_ALIASES  # noqa: E402


def integrity(spec: dict) -> list[str]:
    errors: list[str] = []
    templates = set(spec["screens"]["screens"])
    menus = set(spec["menus"]["menus"])
    states = spec["states"]
    for sid, st in states.items():
        if st.get("screen") and st["screen"] not in templates:
            errors.append(f"state {sid}: unknown screen template {st['screen']!r}")
        if st.get("menu") and st["menu"] not in menus:
            errors.append(f"state {sid}: unknown menu {st['menu']!r}")
    for t in spec["transitions"]:
        if t["from"] not in states:
            errors.append(f"transition from unknown state {t['from']!r}")
        to = t.get("to")
        if to and not to.startswith("$") and to != "error" and to not in states:
            errors.append(f"transition {t['from']} -> unknown state {to!r}")
        # a pushed return target must be a real state ("$pop" here once broke every pop after it)
        if t.get("push") and t["push"] not in states and t["push"] != "$from":
            errors.append(f"transition {t['from']}: push of unknown state {t['push']!r}")
    for cmd in spec["commands"].values():
        for g in cmd.get("gui", []):
            base = g.split(" (")[0]
            if base not in states:
                errors.append(f"command {cmd['id']}: unknown gui state {base!r}")
    for pipe in spec["pipelines"].values():
        for s in pipe["stages"]:
            if s["state"] not in states:
                errors.append(f"pipeline stage {s['state']!r} is not a state")
    # reachability from boot over explicit targets + pushes
    seen = {"boot"}
    frontier = ["boot"]
    for cmd in spec["commands"].values():
        for g in cmd.get("gui", []):
            base = g.split(" (")[0]
            if base in states:
                seen.add(base)
                frontier.append(base)
    for pipe in spec["pipelines"].values():
        for s_ in pipe["stages"]:
            if s_["state"] in states:
                seen.add(s_["state"])
                frontier.append(s_["state"])
    while frontier:
        cur = frontier.pop()
        for t in spec["transitions"]:
            if t["from"] != cur:
                continue
            for nxt in (t.get("to"), t.get("push")):
                if nxt and not nxt.startswith("$") and nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
    for sid in states:
        if sid not in seen and not sid.startswith("boot"):
            errors.append(f"state {sid!r} is unreachable from boot")
    # the name tables live in the spec and in both models: they must not drift
    for table, module_table in (("network_names", "NETWORK_NAMES"), ("network_short_names", "NETWORK_SHORT_NAMES")):
        if spec["menus"].get(table) != getattr(sys.modules["specter_harness.spec"], module_table):
            errors.append(f"spec/menus.json {table} differs from {module_table} in the Python model")
    # a story names its network: the Robot suites start the device on regtest, so a setup
    # without one would replay on another network here than in the suites
    for s in spec["stories"]:
        if (s.get("setup") or {}).get("vars", {}).get("network") is None:
            errors.append(f"story {s['id']}: the setup names no network (the Robot suites run it on regtest)")
    # stories reference templates
    for s in spec["stories"]:
        for i, st in enumerate(s["steps"]):
            e = st.get("expect") or {}
            if "screen" in e and e["screen"] not in templates:
                errors.append(f"story {s['id']} step {i}: unknown screen template {e['screen']!r}")
            if "action" not in st and "expect" not in st:
                errors.append(f"story {s['id']} step {i}: empty step")
    return errors


def replay(spec: dict, story: dict, verbose: bool = False) -> list[str]:
    errors: list[str] = []
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    model = SpecModel(spec, start=setup.get("state", "boot"), variables=variables)
    last = model.trace[-1]
    response: str | None = None
    for i, st in enumerate(story["steps"]):
        action = st.get("action")
        expect = st.get("expect")
        if action:
            try:
                if action == "pin":
                    last = model.act_pin(st["value"])
                elif action == "click":
                    last = model.act({"do": "click", "label": st["label"]})
                elif action in ("text", "digits", "mnemonic"):
                    last = model.act({"do": action, "value": st["value"]})
                elif action == "key":
                    key = SYMBOL_ALIASES.get(st["value"], st["value"])
                    try:
                        last = model.act({"do": "key", "value": key})
                    except SpecError:
                        # the firmware's key '<DONE>' is the spec's click on '\uf00c Done'
                        last = model.act({"do": "click", "label": key})
                elif action == "host":
                    last = model.act({"do": "host", "request": st["request"], "confirm": st.get("confirm"), "expect": expect})
                    response = model.host_result
                else:
                    errors.append(f"step {i}: unknown action {action!r}")
            except SpecError as e:
                errors.append(f"step {i} ({action} {st.get('label') or st.get('value') or st.get('request')!r}): {e}")
                break
        if verbose:
            print(f"    [{i}] {action or 'expect':<7} -> {snapshot_template(last)} {str(last.get('title'))[:60]!r}")
        if expect:
            if "response_psbt_sigs_like" in expect:
                if response != expect["response_psbt_sigs_like"]:
                    errors.append(f"step {i}: response differs from the legacy vector (model: {response!r})")
                # the model does not compute signatures: the structural comparison
                # happens against real implementations in the Robot suite
            else:
                errors.extend(f"step {i}: {e}" for e in check_expectation(last, expect, response))
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--only", help="story id substring")
    args = ap.parse_args()
    spec = load_spec()
    errors = integrity(spec)
    print(f"spec: {len(spec['states'])} states, {len(spec['transitions'])} transitions, "
          f"{len(spec['menus']['menus'])} menus, {len(spec['screens']['screens'])} screen templates, "
          f"{len(spec['commands'])} host commands, {len(spec['stories'])} stories")
    if errors:
        print("INTEGRITY ERRORS:")
        for e in errors:
            print("  -", e)
    failed = 0
    for story in spec["stories"]:
        if args.only and args.only not in story["id"]:
            continue
        print(f"story {story['id']}: ", end="")
        errs = replay(spec, story, args.verbose)
        if errs:
            failed += 1
            print("FAIL")
            for e in errs:
                print("  -", e)
        else:
            print("ok")
    print(f"integrity errors: {len(errors)}, stories failed: {failed}/{len(spec['stories'])}")
    return 1 if (errors or failed) else 0


if __name__ == "__main__":
    sys.exit(main())
