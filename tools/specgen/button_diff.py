#!/usr/bin/env python3
"""What the firmware shows on its buttons where the model lists a whole button list.

Reads a generated tier in the --exact-buttons form and the traces of a firmware run of the same
stories (the subset form runs furthest there), screen by screen along each story's path, and
classes every difference between the model's list and the device's.

  .venv/bin/python tools/specgen/button_diff.py --tier build/specgen/exact-buttons.json \
      --traces build/specgen/verify-first/robot-legacy_sim/traces/legacy_sim

A trace holds one observation of the initial screen and then one after every action. A story is
followed from its first check to the check where its title check would fail on the device.

Two comparisons are made on every check. The whole list, as the harness compares it. And a
second one that leaves the keys of a keyboard out: a screen that shows ten or more single
digits or letters has a keyboard, and there the keys and the symbols without a word are keys.
The same rule is applied to the model's list and to the device's; a symbol without a word on
a screen without a keyboard is a button on both sides (the arrows of the wallet screen).
"""
import argparse
import collections
import glob
import json
import os

KEYBOARD_CONTROLS = {"fix", "#@"}


def is_key(label: str) -> bool:
    """A key of the firmware's keyboard: a digit, a letter, a keyboard control, the space key."""
    if label in KEYBOARD_CONTROLS or (len(label) == 1 and label.isalnum()):
        return True
    return label.startswith("[") and "space" in label.lower()


def is_bare_symbol(label: str) -> bool:
    return bool(label) and all(ord(c) in range(0xF000, 0xF100) or c.isspace() for c in label)


def logical_buttons(labels: list[str], keyboard: bool) -> list[str]:
    """The labels without the keys of a keyboard; the same rule for both sides."""
    return [b for b in labels if not is_key(b) and not (keyboard and is_bare_symbol(b))]


def classify(want: list[str], have: list[str]) -> str:
    """None when the lists are equal, else the class of the difference."""
    if sorted(want) == sorted(have):
        return "the same buttons in another order"
    if set(want) == set(have):
        if have == want + want or (len(have) == 2 * len(want) and have[::2] == want):
            return "each button listed twice on the device"
        return "the same buttons, some listed twice on the device and in another order"
    model_only = [b for b in want if b not in have]
    device_only = [b for b in have if b not in want]
    if model_only and device_only:
        return "different buttons on both sides"
    if model_only:
        return "the model lists buttons the device does not show"
    return "the device shows buttons the model does not list"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tier", required=True, help="the generated tier in the --exact-buttons form")
    ap.add_argument("--traces", required=True, help="the directory of a firmware run's traces")
    args = ap.parse_args()
    tier = {s["id"]: s for s in json.load(open(args.tier))["stories"]}
    checks = exact = logical = stories = 0
    classes: dict[str, list] = {}
    per_screen: dict[str, list[int]] = {}
    stories_equal = 0
    for path in sorted(glob.glob(os.path.join(args.traces, "gen.*.json"))):
        sid = os.path.basename(path)[:-5]
        if sid not in tier:
            continue
        stories += 1
        shown = [r for r in json.load(open(path))["steps"] if "screen" in r]
        j, equal_so_far, ended = 1, True, True
        for st in tier[sid]["steps"]:
            e = st.get("expect") or {}
            if not e.get("screen") or st.get("action") == "host":
                continue
            if j >= len(shown):
                ended = False
                break
            firm = shown[j]
            j += 1
            if e.get("title") is not None and firm.get("title") != e["title"]:
                ended = False
                break
            want = e.get("buttons_exact") or []
            have = firm.get("buttons") or []
            checks += 1
            row = per_screen.setdefault(firm["screen"], [0, 0, 0])
            row[0] += 1
            exact += want == have
            row[1] += want == have
            keyboard = sum(1 for b in have if len(b) == 1 and b.isalnum()) >= 10
            want_logical = logical_buttons(want, keyboard)
            have_logical = logical_buttons(have, keyboard)
            same = want_logical == have_logical
            logical += same
            row[2] += same
            if same:
                continue
            equal_so_far = False
            c = classify(want_logical, have_logical)
            entry = classes.setdefault(c, [0, collections.Counter(), []])
            entry[0] += 1
            entry[1][firm["screen"]] += 1
            if len(entry[2]) < 3 and firm["screen"] not in ("Prompt", "HostSettings"):
                entry[2].append((sid, firm["screen"], (firm.get("title") or "")[:40], want_logical, have_logical))
        stories_equal += ended and equal_so_far
    print(f"stories {stories}; screen checks on the stories' paths {checks}")
    print(f"whole list equal: {exact}; equal without keys and bare symbols: {logical}; "
          f"stories equal at every check (second form): {stories_equal}")
    for c, (n, screens, examples) in sorted(classes.items(), key=lambda kv: -kv[1][0]):
        print(f"\n{c}: {n} checks on {dict(screens.most_common(6))}")
        for x in examples:
            print("   ", x)
    print("\nper firmware screen (checks, whole list equal, equal without keys):")
    for sc, row in sorted(per_screen.items(), key=lambda kv: -kv[1][0]):
        print(f"  {sc}: {row}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
