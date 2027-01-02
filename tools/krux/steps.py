#!/usr/bin/env python3
"""The steps of a story of the Krux frontend, as its file writes them and as both executors
take them (`tools/krux/gen_stories.py` composes them, `tools/krux/ref.py` and the story
runner `rust/board/device/tests/krux_stories.rs` expand them).

The notation is short enough to read a journey at a glance: `A`, `B`, `C` a press of a button
of the Amigo (ENTER, PAGE, PAGE_PREV); `LA`, `LB`, `LC` a press held for a second (the
upstream's swipes); a number after a button repeats it (`A4` is four presses of ENTER); `{A4 C}11` a run of
steps repeated, here the eleven words of a mnemonic typed on the keypad; `T<n>` a touch on
the n-th cell of the panel, as the upstream's touch takes an index; `Q(payload)` a frame of
the camera, its payload what the code says. A step as a device takes it is an object as
before: `{"k": "BUTTON_A"}`, `{"tap": n}` or `{"qr": payload}`.
"""

import re

TOKEN = re.compile(r"(L?[ABC]|T)(\d*)$")
GROUP = re.compile(r"\{(.*?)\}(\d+)$")


def expand(text):
    """The steps of a story from its notation, as the executors take them."""
    out = []
    i = 0
    while i < len(text):
        if text[i] == " ":
            i += 1
            continue
        if text.startswith("Q(", i):
            j = text.index(")", i)
            out.append({"qr": text[i + 2 : j]})
            i = j + 1
            continue
        if text[i] == "{":
            j = text.index("}", i)
            k = j + 1
            while k < len(text) and text[k].isdigit():
                k += 1
            times = int(text[j + 1 : k])
            if not 1 <= times <= 100:
                raise ValueError("`%s` repeats a run too many times" % text[i:k])
            out.extend(expand(text[i + 1 : j]) * times)
            i = k
            continue
        j = text.find(" ", i)
        token, i = (text[i:], len(text)) if j < 0 else (text[i:j], j)
        m = TOKEN.match(token)
        if not m:
            raise ValueError("`%s` is no step of a story" % token)
        name, count = m.group(1), int(m.group(2) or "1")
        if name == "T":
            out.append({"tap": count})
            continue
        if not 1 <= count <= 100:
            raise ValueError("`%s` repeats a button too many times" % token)
        key = "LONG_" + name[1] if name.startswith("L") else "BUTTON_" + name
        out.extend([{"k": key}] * count)
    return out


def compose(steps):
    """The notation of a list of steps: the reverse of `expand`. A run of one button is
    counted; a run of a few steps that comes back three times or more is a group counted
    (`{A4 C}11`), which is what a word typed on the keypad looks like."""
    out = []
    i = 0
    while i < len(steps):
        # the shortest run of steps that repeats at least three times from here
        group = None
        for width in range(2, 21):
            if any("k" not in step for step in steps[i : i + width]):
                break
            if all(step == steps[i] for step in steps[i : i + width]):
                continue  # a run of one button is counted, not grouped
            times = 0
            while steps[i + times * width : i + (times + 1) * width] == steps[i : i + width]:
                times += 1
            if times >= 3:
                group = (width, times)
                break
        if group:
            width, times = group
            out.append("{%s}%d" % (plain(steps[i : i + width]), times))
            i += width * times
            continue
        run, same = button(steps[i]), 1
        i += 1
        while i < len(steps) and "k" in steps[i] and button(steps[i]) == run:
            same += 1
            i += 1
        if run is None:
            out.append("Q(%s)" % steps[i - 1]["qr"] if "qr" in steps[i - 1] else "T%d" % steps[i - 1]["tap"])
        else:
            out.append(run if same == 1 else "%s%d" % (run, same))
    return " ".join(out)


def button(step):
    """The token of a step that presses a button, None for any other step."""
    if "k" not in step:
        return None
    k = step["k"]
    return k[len("BUTTON_") :] if k.startswith("BUTTON_") else "L" + k[len("LONG_") :]


def plain(steps):
    """The steps of a group as written inside it: buttons alone, a run of one counted."""
    out, i = [], 0
    while i < len(steps):
        run, same = button(steps[i]), 1
        i += 1
        while i < len(steps) and button(steps[i]) == run:
            same, i = same + 1, i + 1
        out.append(run if same == 1 else "%s%d" % (run, same))
    return " ".join(out)
