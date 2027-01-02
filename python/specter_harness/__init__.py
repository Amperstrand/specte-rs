"""specter_harness: target-agnostic device driver for specte-rs regression tests.

One Robot keyword library drives every implementation of the Specter DIY user
experience through the same UI-snapshot protocol:

  - the legacy MicroPython simulator (via tools/legacy_sim/trace_sim.py, which
    instruments the unmodified legacy tree at runtime)
  - the spec model (spec_driver.py)
  - a firmware over the console of its serial line (serial_board.py): the legacy
    firmware or the Rust port, on a board or on a loopback served as a console
  - the Rust device application on the host (loopback.py): the loopback example
    of rust/board behind its standard input and output, the same console lines
  - the legacy firmware in the web simulator's browser build (browser.py): a
    headless page whose worker speaks the simulator's lines through a bridge

Nothing in here knows LVGL or MicroPython: it speaks JSON lines and PNGs.
"""

__version__ = "0.1.0"
