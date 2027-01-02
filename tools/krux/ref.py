#!/usr/bin/env python3
"""The reference executor of the Krux frontend: the actual upstream application
(selfcustody/krux, the pinned checkout) run headlessly, deterministically, one input event
at a time, and recorded as the Rust half records it (`rust/board/device/tests/krux_stories.rs`).

What the upstream's own simulator does (`simulator/simulator.py`) is kept: the real
`src/boot.py` under the mocks of `kruxsim` — the board of the Amigo, the LCD, the buttons,
the touch — on a virtual display. What is replaced is everything that makes the simulator's
run not repeatable:

- the input: `Input.wait_for_button` and `wait_for_fastnav_button` take the events of the
  story one at a time, in order, instead of the keyboard and the mouse, with the rule of the
  upstream for the first press on a device with a touch (`ACTIVATING_BUTTONS`); a tap
  sets the touch's index as the touch driver would;
- the clock: `time.ticks_ms` is a counter the `sleep_ms` of the app moves, so that a
  debounce or a wait of `wait_duration` ends where the upstream's would, without sleeping;
- the storage: the SD card and the flash are made empty and new before the story, with the
  disclaimer acknowledged or not as the story says, so that no setting, no stored mnemonic
  and no acknowledgment of an earlier story reaches the next one (the contamination the
  SeedSigner campaign found in the upstream's settings). One story a process: the settings
  of the upstream live in singletons.

The record: at every input the upstream asks for, the calls its display made since the
input before (`draw_string`, `fill_rectangle`, `outline`, `draw_qr_code`...) are the
screen, as the Rust frontend's layout writes its own (`specte_krux::layout::draws`). The
letters of a passphrase typed on the keypad are not kept: the record counts them.

Usage (the paths are the pinned checkout and its virtual environment):

    <krux>/.venv/bin/python tools/krux/ref.py --krux <checkout> --story <file> \\
        --name <story> --out <dir>

`--krux` is the checkout of selfcustody/krux at `v26.11.0` (`659df8d`), its submodules
initialised; `DISPLAY` must be a virtual display (Xvfb): the simulator measures its fonts
through pygame.

The mocks, the record and this story mode are the scaffold the oracle of the console
protocol shares (`tools/wallets/oracles/krux_scaffold.py`, imported by its directory: the
oracles are no package). The names this module always had are the scaffold's.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wallets", "oracles"))

import krux_scaffold  # noqa: E402
from krux_scaffold import (  # noqa: E402,F401  (the names this module always had)
    ACTIVATING_BUTTONS,
    BUTTON_TOUCH,
    LONG,
    QR,
    SHORT,
    End,
    Record,
    fnv,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--krux", required=True)
    parser.add_argument("--story", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--screenshots", default=None, help="a directory for the frames of a virtual display")
    args = parser.parse_args()
    krux_scaffold.story_main(args)


if __name__ == "__main__":
    main()
