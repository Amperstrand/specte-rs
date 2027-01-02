"""The tests of the touch tier that need no driver (tools/differential/touch.py): the invariants
read from a trace made here, as the driver writes it.

    .venv/bin/python tools/differential/test_touch.py -v

The port's driver (the `touch_seq` example, built by cargo) is not needed: `violations` reads
the answer alone, and the traces are made as a run would write them.
"""

import platform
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


    def test_a_cross_case_invariant_says_one_case_cannot_be_shrunk_for_it(self):
        # review #651 N1: it answered "the case does not break what it is kept for"
        said = touch.shrink(None, {"id": "t", "mode": "pin.enter", "events": [{"t": "poll"}]}, keep="masked-area-leaks-content")
        self.assertFalse(said["shrunk"])
        self.assertTrue(said["why"].startswith("masked-area-leaks-content is a property of two cases together"))
        self.assertEqual(said["events"], [{"t": "poll"}])


class Driver(unittest.TestCase):
    def test_the_triple_of_the_driver_is_the_host_s_not_one_hard_coded_one(self):
        # review #651 F12: the driver sat under x86_64-unknown-linux-gnu on every host
        self.assertRegex(touch.host_triple(), r"^[a-z0-9_]+-[a-z]+-[a-z]+(-[a-z]+)?$")
        self.assertEqual(touch.TOUCH_DRIVER.parts[-4], touch.HOST_TRIPLE)
        held = touch.subprocess.run
        touch.subprocess.run = lambda *args, **kwargs: type("Said", (), {"stdout": "rustc 1.2.3\nhost: aarch64-unknown-linux-gnu\n"})()
        try:
            self.assertEqual(touch.host_triple(), "aarch64-unknown-linux-gnu")
        finally:
            touch.subprocess.run = held

    def test_without_rustc_the_machine_and_the_system_name_the_triple(self):
        held = touch.subprocess.run
        touch.subprocess.run = lambda *args, **kwargs: (_ for _ in ()).throw(OSError("no rustc"))
        try:
            self.assertEqual(touch.host_triple(), "%s-%s" % (touch.MACHINES.get(platform.machine().lower(), "x86_64"), touch.SYSTEMS.get(sys.platform, "unknown-linux-gnu")))
        finally:
            touch.subprocess.run = held

    def test_a_mode_this_file_has_no_boot_for_is_a_named_unreachable(self):
        # review #651 N8: MODES[mode] raised a KeyError out of the driver on a corpus case
        bare = touch.TouchDriver.__new__(touch.TouchDriver)
        self.assertEqual(bare.run("no-such-mode", []), {"unreachable": "touch.py: no boot is known for the mode 'no-such-mode'"})
        self.assertEqual(touch.verdict_of(bare.run("no-such-mode", [])), ("driver-gap", []))

    def test_what_the_machine_raises_for_a_broken_port_is_no_assertion_error(self):
        # review #651 N6: any AssertionError — Hypothesis's own too — read as "the port broke";
        # the machine itself is not run here (it needs the hypothesis package and the driver)
        self.assertTrue(issubclass(touch.PortBroke, Exception))
        self.assertFalse(issubclass(touch.PortBroke, AssertionError))

    def test_generate_probes_the_driver_it_is_given(self):
        # review #651 F12: generate built TouchDriver() with the default, whatever --driver said
        with self.assertRaises(SystemExit) as refused:
            touch.generate("s", 1, ["pin.enter"], Path("/no/such/touch_seq"))
        self.assertIn("no touch driver at /no/such/touch_seq", str(refused.exception))


if __name__ == "__main__":
    unittest.main()
