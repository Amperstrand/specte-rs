#!/usr/bin/env python3
"""How many record bytes a second record kind would save: a vertical run, "the next k pixels are the pixel one row up".

Simulated on PNG captures of the board, with the record sizes of the console dump: a horizontal run of less than 255
pixels 5 bytes, a longer one 7, a vertical run 4 and no pixel bytes. At every record the longer of the two runs is
taken, and neither may cross the end of its row.

usage: vertical_runs_simulation.py <directory of 480x800 PNG files>
"""
import os
import sys

import numpy as np
from PIL import Image

WIDTH = 480


def sizes(path):
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)
    height = rgb.shape[0]
    frame = np.concatenate([rgb.reshape(height, WIDTH, 3), np.full((height, WIDTH, 1), 255, np.uint8)], axis=2)
    same_left = np.all(frame[:, 1:] == frame[:, :-1], axis=2)
    same_above = np.all(frame[1:] == frame[:-1], axis=2)
    horizontal = np.ones((height, WIDTH), np.int64)
    for x in range(WIDTH - 2, -1, -1):
        horizontal[:, x] = np.where(same_left[:, x], horizontal[:, x + 1] + 1, 1)
    vertical = np.zeros((height, WIDTH), np.int64)
    for x in range(WIDTH - 2, -1, -1):
        vertical[1:, x] = np.where(same_above[:, x], vertical[1:, x + 1] + 1, 0)
    flat_h, flat_v = horizontal.reshape(-1), vertical.reshape(-1)

    def walk(with_vertical):
        i = total = records = 0
        while i < height * WIDTH:
            run, up = int(flat_h[i]), int(flat_v[i]) if with_vertical else 0
            if up > run:
                total += 4
                step = up
            else:
                total += 5 if run < 255 else 7
                step = run
            records += 1
            i += step
        return total, records

    return height, int(np.all(same_above, axis=1).sum()), walk(False), walk(True)


def main():
    now_total = new_total = now_records = new_records = 0
    rows = []
    for name in sorted(os.listdir(sys.argv[1])):
        if not name.endswith(".png"):
            continue
        height, same, (now, now_n), (new, new_n) = sizes(os.path.join(sys.argv[1], name))
        now_total += now
        new_total += new
        now_records += now_n
        new_records += new_n
        rows.append((new / now, now, now_n, new, new_n, height, same, name))
    for ratio, now, now_n, new, new_n, height, same, name in sorted(rows):
        print(f"{name:<44} rows like the one above {same:3}/{height - 1:3}  now {now:6} B {now_n:5} records"
              f"   with vertical runs {new:6} B {new_n:5} records = {ratio:.0%}")
    print(f"ALL {len(rows)} screens: now {now_total} B in {now_records} records;"
          f" with vertical runs {new_total} B in {new_records} records"
          f" = {new_total / now_total:.0%} of the bytes, {new_records / now_records:.0%} of the records")


if __name__ == "__main__":
    main()
