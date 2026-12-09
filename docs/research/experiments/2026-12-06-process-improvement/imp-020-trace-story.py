#!/usr/bin/env python3
"""Replay stories in the spec model and print state and stack after every step.

  python3 trace_story.py <stories.json> <story id> [...]      (run from a checkout root)

The action mapping is the one of tools/validate_spec.py; this only adds the print.
"""
import json
import sys

sys.path.insert(0, "python")
from specter_harness.spec import SYMBOL_ALIASES, SpecError, SpecModel, load_spec  # noqa: E402

stories = {s["id"]: s for s in json.load(open(sys.argv[1])).get("stories", [])}
spec = load_spec()
for sid in sys.argv[2:]:
    story = stories[sid]
    setup = story.get("setup", {})
    variables = dict(setup.get("vars", {}))
    variables["test_mnemonic"] = True
    m = SpecModel(spec, start=setup.get("state", "boot"), variables=variables)
    print(f"== {sid}: start {m.state}, stack {m.stack}")
    for i, st in enumerate(story["steps"]):
        a = st.get("action")
        lab = st.get("label") or st.get("value") or st.get("request")
        try:
            if a == "pin":
                m.act_pin(st["value"])
            elif a == "click":
                m.act({"do": "click", "label": st["label"]})
            elif a in ("text", "digits", "mnemonic"):
                m.act({"do": a, "value": st["value"]})
            elif a == "key":
                key = SYMBOL_ALIASES.get(st["value"], st["value"])
                try:
                    m.act({"do": "key", "value": key})
                except SpecError:
                    m.act({"do": "click", "label": key})
            elif a == "host":
                m.act({"do": "host", "request": st["request"], "confirm": st.get("confirm"), "expect": st.get("expect")})
            elif a:
                print(f"  {i:2} {a} {lab!r}: not replayed here")
                continue
        except SpecError as e:
            print(f"  {i:2} {a:6} {str(lab)[:36]:36} -> ERROR {e}")
            break
        if a:
            last = m.trace[-1]
            print(f"  {i:2} {a:6} {str(lab)[:36]:36} -> {m.state:34} stack {m.stack} | {last.get('template')} {json.dumps(last.get('title'), ensure_ascii=False)[:44]}")
