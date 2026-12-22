#!/usr/bin/env python3
"""How far the model of `bench_camera.py` holds: each knob turned alone, until the count misses.

    python3 sweep.py <frames dir> [out dir]      writes sweep.txt in the out dir (here), and prints it

`<frames dir>` holds the four frames of `bench_camera.FRAMES`. For every value of a knob the
four frames are made, set upright and counted as `bench_camera` does: a value counts if all four
come out as expected. The threshold of `bench_camera.count` is taken from each frame; the same
frames are counted again with a fixed threshold, 162, halfway of the photo the model was fitted
to, which is what a bench would have if it did not read the threshold from the frame.

The model is not the camera, and no photo of a board was taken with the blocks on it: this says
how far the made frames go, nothing more.
"""
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import bench_camera as bc

FIXED_AT = 162.0
# each knob: the values tried, in the order they are turned
KNOBS = {
    "blur": dict(blur=[1.6, 3, 4, 5, 6, 7, 8, 10]),
    "darker": dict(lift=[-30, -60, -90, -120, -150, -180, -210, -240]),
    "brighter": dict(lift=[30, 60, 90, 120, 150, 180]),
    "contrast": dict(gain=[0.5, 0.35, 0.3, 0.25, 0.22, 0.2, 0.18, 0.15]),
    "noise": dict(noise=[4, 10, 25, 50, 75, 100, 150]),
}


def counted(frames, i, **knob):
    """One made frame: its count by the frame's threshold, and by the fixed one; `None` where
    the lit panel is not found, so nothing can be counted."""
    name = bc.FRAMES[i][0]
    shot = bc.bench_camera(f"{frames}/{name}.png", seed=7 + i, **knob)
    out = io.BytesIO()
    shot.save(out, format="JPEG", quality=60)
    out.seek(0)
    try:
        rect = bc.rectified(Image.open(out))
    except ValueError:
        return None, None
    band = np.asarray(rect.convert("RGB")).astype(float).mean(2)[6:16].mean(0)
    return bc.count(rect)[0], int(sum(band[24 + 48 * k] > FIXED_AT for k in range(10)))


def sweep(frames, knob, values):
    """A row per value: whether all four frames count, by each threshold; and whether the lit
    panel was found in all four."""
    rows = []
    for value in values:
        got = [counted(frames, i, **{knob: value}) for i in range(4)]
        found = all(g is not None for g in got)
        right = [[g is not None and g == bc.FRAMES[i][1] for i, g in enumerate(column)] for column in zip(*got)]
        rows.append((value, all(right[0]), all(right[1]), found))
    return rows


def first_miss(rows, which):
    """Up to where all four frames count, in the order tried, and the first value at which one
    misses (`None` if none does); then the values after it at which all four count again."""
    ok = [r[which] for r in rows]
    if False not in ok:
        return rows[-1][0], None, []
    at = ok.index(False)
    before = [r[0] for r in rows[:at] if r[which]]
    return (before[-1] if before else None), rows[at][0], [r[0] for r in rows[at + 1:] if r[which]]


def main(frames, out):
    lines = []
    for label, tried in KNOBS.items():
        knob, values = next(iter(tried.items()))            # the label may differ: darker and brighter both turn `lift`
        rows = sweep(frames, knob, values)
        lines.append(f"{label}:")
        for value, by_frame, fixed, found in rows:
            how = "panel not found" if not found else "MISSED"
            lines.append(f"  {value:>6}: by the frame's threshold {'counted' if by_frame else how};"
                         f" by 162 {'counted' if fixed else how}")
        for which, name in ((1, "the frame's threshold"), (2, "the fixed threshold, 162")):
            good, bad, again = first_miss(rows, which)
            line = f"  by {name}: counted to {good}"
            if bad is None:
                line += " and to the end of what was tried"
            else:
                line += f", first missed at {bad}"
                if again:
                    line += f"; counted again at {', '.join(str(v) for v in again)}"
            lines.append(line)
    text = "\n".join(lines) + "\n"
    Path(out, "sweep.txt").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ".")
