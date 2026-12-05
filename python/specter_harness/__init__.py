"""specter_harness: target-agnostic device driver for specte-rs regression tests.

One Robot keyword library drives every implementation of the Specter DIY user
experience through the same UI-snapshot protocol:

  - the legacy MicroPython simulator (via tools/legacy_sim/trace_sim.py, which
    instruments the unmodified legacy tree at runtime)
  - the Rust simulator (same wire protocol; see docs/ui-snapshot-protocol.md)
  - the board over the UART test console (TEST_* commands, feature/hil)

Nothing in here knows LVGL or MicroPython: it speaks JSON lines and PNGs.
"""

__version__ = "0.1.0"
