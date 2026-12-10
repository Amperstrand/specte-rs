#!/usr/bin/env python3
"""What if the models had the rule: a push of a name that is already on the stack adds nothing
and drops what lies above that name. The rule is applied on top of the spec model in this
process only (the file python/specter_harness/spec.py is not touched), and then the stories
are replayed and every button is walked: on the tables of the tree, and on the tables of main
(the eight pushes put back).

  .venv/bin/python whatif-rule.py tree|main [depth]      from the root of a checkout
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import explore_lib as X  # noqa: E402
import validate_spec as V  # noqa: E402
from specter_harness.spec import SpecModel  # noqa: E402


class Rule(SpecModel):
    """The spec model, with the rule applied after each action."""

    def _unwind(self, before):
        # one name was pushed, and it was on the stack already: nothing is added, and what
        # lies above the name that was there is dropped
        if len(self.stack) == len(before) + 1 and self.stack[-1] in before:
            self.stack[:] = self.stack[: self.stack.index(self.stack[-1]) + 1]

    def act(self, action):
        before = list(self.stack)
        out = super().act(action)
        self._unwind(before)
        return out

    def act_pin(self, value):
        before = list(self.stack)
        out = super().act_pin(value)
        self._unwind(before)
        return out


mode = sys.argv[1] if len(sys.argv) > 1 else "tree"
depth = int(sys.argv[2]) if len(sys.argv) > 2 else 5
spec = X.load(mode)
V.SpecModel = Rule
failed = []
for story in spec["stories"]:
    errs = V.replay(spec, story)
    if errs:
        failed.append((story["id"], errs[:1]))
print(f"== {mode} tables + the rule: {len(spec['stories']) - len(failed)} of {len(spec['stories'])} stories pass")
for sid, e in failed[:20]:
    print("   ", sid, e)
stay, own, acts, seen_n = X.explore(spec, Rule, depth)
X.report(stay, own, acts, seen_n, depth)
