#!/usr/bin/env python3
"""Replay the probe step lists of imp-020-make_probes.py in the spec model.

One row per probe: the model's verdict per step, next to what the firmware did.
A click on a saved file is the model's `select` action: that is how its rows are
written, and no story vocabulary can reach them.

  python3 run_probes_in_model.py <round>     (run from a checkout root)
"""
import sys
from pathlib import Path

sys.path.insert(0, "python")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from specter_harness.expectations import check_expectation  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES, SpecError, SpecModel, load_spec  # noqa: E402
import make_probes  # noqa: E402

spec = load_spec()
for pid, title, steps in make_probes.ROUNDS[sys.argv[1]]:
    m = SpecModel(spec, start="boot", variables={"test_mnemonic": True})
    errors = []
    for i, st in enumerate(steps):
        a = st.get("action")
        try:
            if a == "pin":
                m.act_pin(st["value"])
            elif a == "click":
                if st["label"] == "probe":
                    m.act({"do": "select", "arg": "file"})
                else:
                    m.act({"do": "click", "label": st["label"]})
            elif a in ("text", "digits"):
                m.act({"do": a, "value": st["value"]})
            elif a == "key":
                key = SYMBOL_ALIASES.get(st["value"], st["value"])
                try:
                    m.act({"do": "key", "value": key})
                except SpecError:
                    m.act({"do": "click", "label": key})
        except SpecError as e:
            errors.append(f"step {i}: {e}")
            break
        if st.get("expect"):
            errs = check_expectation(m.trace[-1], st["expect"])
            if errs:
                errors.append(f"step {i}: " + "; ".join(errs))
    print(f"{pid:32} {'PASS' if not errors else 'FAIL'}  {title}")
    for e in errors:
        print(f"{'':32}   {e[:200]}")
