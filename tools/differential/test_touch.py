"""The tests of the touch tier that need no driver (tools/differential/touch.py): the invariants
read from a trace made here, as the driver writes it.

    .venv/bin/python tools/differential/test_touch.py -v

The port's driver (the `touch_seq` example, built by cargo) is not needed: `violations` reads
the answer alone, and the traces are made as a run would write them.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import touch  # noqa: E402


def step(number, event, pointer=None, lengths=(0,), screen="PinScreen"):
    """One entry of a trace: its event, the pointer event `Session::touch` returned, the class of
    the screen and the lengths of its text areas after it."""
    return {"step": number, "event": event, "pointer": pointer, "screen_queried": True, "screen": {"screen": screen},
            "widgets": {"areas": [{"masked": True, "len": length} for length in lengths]}, "said": []}


def digit_tapped(lengths):
    """The answer to a digit pressed on a pin screen and lifted: the text areas are `lengths`
    long after the lift."""
    return {"trace": [
        step(0, {"t": "boot"}, None, [0]),
        step(1, {"t": "down", "key": "5", "x": 10, "y": 20}, {"phase": "down", "x": 10, "y": 20, "tap": False}, [0]),
        step(2, {"t": "up"}, {"phase": "up", "x": 10, "y": 20, "tap": True}, lengths),
    ]}


class Invariants(unittest.TestCase):
    def test_a_digit_that_moves_an_area_by_more_than_one_is_a_jump_read_at_the_lift(self):
        # review #651 F2: the port takes a key at the lift, so the lengths are compared there
        answer = digit_tapped([3])
        self.assertEqual(touch.violations(answer), ["digit-length-jump"])
        self.assertEqual(touch.verdict_of(answer), ("invariant:digit-length-jump", ["digit-length-jump"]))

    def test_a_digit_that_adds_one_character_at_the_lift_breaks_nothing(self):
        self.assertEqual(touch.violations(digit_tapped([1])), [])

    def test_a_lift_on_a_screen_that_is_no_digit_screen_is_not_read_for_a_digit(self):
        answer = digit_tapped([3])
        for entry in answer["trace"]:
            entry["screen"]["screen"] = "WalletScreen"
        self.assertEqual(touch.violations(answer), [])


class Shrink(unittest.TestCase):
    def test_the_report_of_a_shrink_says_the_invariant_it_kept(self):
        # review #651 F3: the row was dropped before it was read, and `invariants` was always null
        kept = {"shrunk": True, "tried": 15, "events": [{"t": "down"}],
                "row": {"id": "t", "invariants": ["tap-without-press"], "verdict": "invariant:tap-without-press"}}
        said = touch.report_of(kept)
        self.assertEqual(said["invariants"], ["tap-without-press"])
        self.assertEqual((said["shrunk"], said["tried"]), (True, 15))
        self.assertNotIn("row", said)
        self.assertIsNone(touch.report_of({"shrunk": False, "why": "the case breaks nothing", "events": []})["invariants"])


if __name__ == "__main__":
    unittest.main()
