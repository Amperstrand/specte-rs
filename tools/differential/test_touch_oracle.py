#!/usr/bin/env python3
"""The tests of the legacy side of `touch_seq` that need no simulator (SPECTER-DIFF-FUZZ,
specte-rs#442 c8249448863; amperstrand-ops#761).

stdlib only; nothing imported beyond tools/differential (orchestrator, corpus, touch,
touch_oracle). Proven here: the fingerprint against the published FNV-1a 64 vectors; the point a
selector names, corners included; the LVGL key layout of touch_boot.py (its one pure function,
lifted out of the MicroPython script with ast) against rectangles computed by hand from
lv_btnm.c:165-250; that a masked area's text never appears in an observation; the comparison on
fake traces (parity, one differing field, oracle-gap, a layout difference named and not counted a
finding). NOT proven here: that the MicroPython of touch_boot.py runs at all - that is
`WithSimulator`, SKIPPED unless SPECTER_LEGACY_ROOT names a tree with bin/micropython_unix.

    python3 tools/differential/test_touch_oracle.py -v
    SPECTER_LEGACY_ROOT=<the tree at fa39eb7 with bin/micropython_unix> python3 tools/differential/test_touch_oracle.py -v
"""

import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import touch_oracle as to  # noqa: E402
import touch  # noqa: E402

# FNV-1a 64 test vectors (the FNV reference, draft-eastlake-fnv): the offset basis is the empty string
FNV_EMPTY = "cbf29ce484222325"
FNV_A = "af63dc4c8601ec8c"
FNV_FOOBAR = "85944171f73967e8"
PIN = "1234"
LEFT, OK, CLOSE = "\uf053", "\uf00c", "\uf00d"
RIGHT = "\uf054"


def layout_fn():
    """touch_boot.py's `_layout`, lifted out of the script (which cannot be imported: it boots the
    oracle's MicroPython at import) - the very code the simulator runs, pure over its arguments."""
    tree = ast.parse(to.TOUCH_BOOT.read_text(encoding="utf-8"))
    fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_layout")
    namespace = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(to.TOUCH_BOOT), "exec"), namespace)
    return namespace["_layout"]


# ---------------------------------------------------------------- fake steps, shaped as each side shapes them
KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", LEFT, "0", OK]


def port_step(step, event, **over):
    """A step as touch_seq.rs writes it (observe, :229-249): the screen event the console answered,
    the widgets with one area's fingerprint, the lines said - the screen query's ack among them."""
    said = {"event": "screen", "seq": 1, "screen": "NumericScreen", "popup": False, "labels": [], "buttons": [{"text": k, "value": None, "key": True} for k in KEYS]}
    out = {"step": step, "event": event, "pointer": None, "screen_queried": True,
           "screen": {k: v for k, v in said.items()},
           "widgets": {"template": "numeric_input", "buttons": [], "keys": list(KEYS),
                       "areas": [{"masked": False, "len": 0, "print": FNV_EMPTY}]},
           "said": [{"event": "ack", "cmd": "screen", "ok": True, "seq": 1}, said]}
    out.update(over)
    return out


def legacy_step(step, event, **over):
    """A step as touch_boot.py writes it (_step): the snapshot's screen fields without its widgets,
    every key also a button with its enabled state, what the finger was on."""
    out = {"step": step, "event": event, "pointer": None, "screen_queried": True,
           "screen": {"event": "screen", "screen": "NumericScreen", "popup": False, "seq": 1, "labels": [],
                      "buttons": [{"text": k, "key": True} for k in KEYS], "anti_phishing_words": None},
           "widgets": {"template": "numeric_input", "buttons": [{"text": k, "enabled": True, "key": True} for k in KEYS],
                       "keys": list(KEYS), "areas": [{"masked": False, "len": 0, "print": FNV_EMPTY}]},
           "said": [{"event": "screen", "screen": "NumericScreen", "popup": False, "labels": [],
                     "buttons": [{"text": k, "key": True} for k in KEYS]}],
           "hit": None, "on": None}
    out.update(over)
    return out


def typed(step, event, digit, length):
    """The step after a digit was typed: both sides say the area holds `length` characters whose
    fingerprint is that of the digits typed."""
    text = digit * length
    area = {"masked": False, "len": length, "print": to.fingerprint(text)}
    p = port_step(step, event)
    p["widgets"]["areas"] = [dict(area)]
    p["said"].append({"event": "ack", "cmd": "digits", "ok": True})
    p["pointer"] = {"phase": "up", "x": 1, "y": 1, "tap": True}
    p["event"] = {"t": "up"}
    l = legacy_step(step, event)
    l["widgets"]["areas"] = [dict(area)]
    l["pointer"] = {"phase": "up", "x": 1, "y": 1, "tap": True}
    l["on"] = {"kind": "key", "name": digit}
    return p, l


class TestFingerprint(unittest.TestCase):
    def test_published_vectors(self):
        self.assertEqual(to.fingerprint(""), FNV_EMPTY)
        self.assertEqual(to.fingerprint("a"), FNV_A)
        self.assertEqual(to.fingerprint("foobar"), FNV_FOOBAR)

    def test_bytes_not_characters(self):
        # e9 is two bytes in UTF-8: the hash runs over bytes, the length is counted in characters
        self.assertNotEqual(to.fingerprint("\u00e9"), to.fingerprint("\u00e8"))
        self.assertEqual(to.area_entry("\u00e9", False)["len"], 1)

    def test_masked_area_holds_length_only(self):
        entry = to.area_entry(PIN, True)
        self.assertEqual(entry, {"masked": True, "len": 4, "print": to.fingerprint("****")})
        self.assertNotEqual(entry["print"], to.fingerprint(PIN))
        self.assertEqual(entry["print"], to.area_entry("9876", True)["print"], "two entries of one length show the same")
        self.assertNotEqual(entry["print"], to.area_entry("123", True)["print"])
        # the print is hex and may hold any digit ("****" prints 450141c77b398305): what must
        # not appear is the PIN itself, as text (touch-oracle-1 failed this on the "1" of the hash)
        self.assertNotIn(PIN, json.dumps(entry))
        self.assertNotIn("text", entry)

    def test_the_port_s_glyph_and_lvgl_s_differ(self):
        # the world difference the note names: the port masks with the theme's glyph, LVGL with '*'
        self.assertNotEqual(to.fingerprint("\u25cf" * 4), to.fingerprint("*" * 4))


class TestSelector(unittest.TestCase):
    rect = [10, 20, 100, 50]

    def test_corners(self):
        # touch_seq.rs:122-141: `tr` is (w, 0) - one pixel outside the half-open box
        expected = {"center": (60, 45), "tl": (10, 20), "tr": (110, 20), "bl": (10, 70), "br": (110, 70),
                    "in-tl": (11, 21), "in-tr": (109, 21), "in-bl": (11, 69), "in-br": (109, 69),
                    "out-tl": (9, 19), "out-tr": (111, 19), "out-bl": (9, 71), "out-br": (111, 71)}
        for at, point in expected.items():
            self.assertEqual(to.point_in(self.rect, at), point, at)
        self.assertEqual(to.point_in(self.rect, None), (60, 45), "no `at` is the center")

    geometry = {"keys": [[2, 2, 158, 119, "7"], [159, 2, 159, 119, "5"], [2, 121, 158, 119, LEFT]],
                "buttons": [[20, 700, 440, 70, "Next \uf054"]], "areas": [[20, 109, 440, 31, "pin"]]}

    def test_by_name_and_at(self):
        self.assertEqual(to.resolve_point({"key": "5", "at": "center"}, self.geometry), (159 + 159 // 2, 2 + 119 // 2))
        self.assertEqual(to.resolve_point({"key": "7", "at": "br"}, self.geometry), (160, 121))
        self.assertEqual(to.resolve_point({"button": "Next \uf054"}, self.geometry), (240, 735))

    def test_a_button_the_legacy_holds_as_a_key(self):
        # the port models the input keyboard's Back and Done as buttons; the legacy's are keys
        geometry = {"buttons": [], "keys": [[2, 254, 158, 64, LEFT + " Back"]]}
        self.assertEqual(to.resolve_point({"button": LEFT + " Back", "at": "center"}, geometry), (81, 286))

    def test_the_port_s_plain_name_is_the_legacy_s_glyphed_control(self):
        # measured 2026-12-31 (HP jobs toracle-2, toracle-7): the port's geometry names "Back",
        # "Done" and "Next" without the glyph; the legacy's map and caption carry it. The same
        # control is found by its plain name, on either list, and spelled either way
        geometry = {"buttons": [[20, 700, 440, 70, "Next " + RIGHT]], "keys": [[2, 734, 158, 64, LEFT + " Back"], [317, 734, 160, 64, OK + " Done"]]}
        self.assertEqual(to.resolve_point({"button": "Done", "at": "center"}, geometry), (317 + 80, 734 + 32))
        self.assertEqual(to.resolve_point({"button": "Back", "at": "tl"}, geometry), (2, 734))
        self.assertEqual(to.resolve_point({"button": "Next", "at": "center"}, geometry), (240, 735))
        self.assertEqual(to.resolve_point({"button": "Next " + RIGHT}, geometry), (240, 735), "the glyphed spelling still resolves")
        self.assertEqual(to.resolve_point({"button": "Cancel"}, geometry), (None, 'button "Cancel"'))
        self.assertEqual(to.plain("Next " + RIGHT), "Next")
        self.assertEqual(to.plain(LEFT + " Back"), "Back")
        self.assertEqual(to.plain("[    space    ]"), "[    space    ]")
        # and the lift that lands on the legacy's glyphed key is a press on the port's plain one:
        # no layout note (the note compares the plain names)
        p = port_step(1, {"t": "down", "button": "Done", "x": 397, "y": 766})
        l = legacy_step(1, {"t": "down", "button": "Done", "x": 397, "y": 766}, on={"kind": "key", "name": OK + " Done"})
        self.assertFalse(any(n.get("layout") for n in to.normalise(p, l)[2]), to.normalise(p, l)[2])

    def test_unresolved_names(self):
        # spelled as the port spells it (touch_seq.rs:157, :163: the name in Rust's {:?})
        self.assertEqual(to.resolve_point({"key": "h"}, self.geometry), (None, 'key "h"'))
        self.assertEqual(to.resolve_point({"button": "Done"}, self.geometry), (None, 'button "Done"'))
        self.assertEqual(to.resolve_point({"key": "5", "index": 1}, self.geometry), (None, 'key "5"'))
        self.assertEqual(to.resolve_point({"t": "down"}, self.geometry), (None, "names no point"))
        self.assertEqual(to.resolve_point({"key": "5"}, None), (None, 'key "5"'))

    def test_raw_point(self):
        self.assertEqual(to.resolve_point({"x": -5, "y": 10000}, self.geometry), (-5, 10000))
        self.assertEqual(to.resolve_point({"x": "7", "y": "9"}, None), (7, 9))


class TestLayout(unittest.TestCase):
    """The keys of a button matrix by lv_btnm_set_map (lv_btnm.c:165-250), over the night theme's
    btnm.bg paddings (2 on every side, no inner: lv_theme_night.c:449-456), computed by hand."""

    pads = (2, 2, 2, 2, 0)
    pin_map = ["3", "7", "1", "\n", "9", "0", "5", "\n", "2", "8", "6", "\n", CLOSE, "4", " ", ""]
    pin_rects = [[2, 2, 158, 119, "3"], [159, 2, 159, 119, "7"], [317, 2, 160, 119, "1"],
                 [2, 121, 158, 119, "9"], [159, 121, 159, 119, "0"], [317, 121, 160, 119, "5"],
                 [2, 240, 158, 119, "2"], [159, 240, 159, 119, "8"], [317, 240, 160, 119, "6"],
                 [2, 359, 158, 119, CLOSE], [159, 359, 159, 119, "4"], [317, 359, 160, 119, " "]]

    def test_the_pin_pad(self):
        # 480x480: max_h 476, four rows of 118 (119 pixels), the last row 359..477
        self.assertEqual(layout_fn()(0, 0, 480, 480, self.pin_map, self.pads), self.pin_rects)

    def test_the_pad_where_its_source_puts_it(self):
        # IN_BOTTOM_MID of a 480x480 pad on 480x800, 100 up (input.py:238-240): y = 800 - 480 - 100.
        # The boxes are half-open [y, y+h): the last row spans 579..697 and its box ends at 698,
        # two pixels above the pad's bottom (padding.bottom 2) - touch-oracle-1 read 698 and the
        # test said 697, the last pixel, mixing the two conventions
        laid = layout_fn()(0, 220, 480, 480, self.pin_map, self.pads)
        self.assertEqual([r[1] for r in laid[:3]], [222, 222, 222])
        self.assertEqual((laid[-1][1], laid[-1][1] + laid[-1][3]), (579, 698))

    def test_ten_in_a_row_and_a_last_row_of_three(self):
        # the input keyboard (input.py:15-63): 480x320, five rows; a row of ten equal units of
        # 476 (47, 48, 49 ... pixels: the rounding is recovered at every key), the last row of three
        m = ["%d" % i for i in range(10)] + ["\n"] + ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "\n"] + \
            ["a", "s", "d", "f", "g", "h", "j", "k", "l", "\n"] + ["z", "x", "c", "v", "b", "n", "m", LEFT, "\n"] + \
            [LEFT + " Back", "[    space    ]", OK + " Done", ""]
        laid = layout_fn()(0, 480, 480, 320, m, self.pads)
        self.assertEqual([r[:4] for r in laid[:10]], [[2, 482, 47, 63], [48, 482, 48, 63], [95, 482, 49, 63], [143, 482, 48, 63], [190, 482, 49, 63],
                                                      [238, 482, 49, 63], [286, 482, 48, 63], [333, 482, 49, 63], [381, 482, 48, 63], [428, 482, 49, 63]])
        self.assertEqual(laid[11][:4], [48, 545, 48, 63], "q: the second key of the second row")
        self.assertEqual([r[:4] for r in laid[-3:]], [[2, 734, 158, 64], [159, 734, 159, 64], [317, 734, 160, 64]])
        self.assertEqual([r[4] for r in laid[-3:]], [LEFT + " Back", "[    space    ]", OK + " Done"])

    def test_a_port_center_can_land_on_another_legacy_key(self):
        # the port splits a keypad evenly in fixed columns (lib.rs:1915-1945): its space key is 48
        # wide at x 48, center (72, 768) - inside the legacy's Back, which is 158 wide. The oracle
        # reports it as the layout difference it is; it is not a finding (test_compare_names_it)
        laid = layout_fn()(0, 480, 480, 320, ["x"] * 10 + ["\n"] + ["y"] * 10 + ["\n"] + ["z"] * 9 + ["\n"] + ["a"] * 8 + ["\n"]
                           + [LEFT + " Back", "[    space    ]", OK + " Done", ""], self.pads)
        back, space = laid[-3], laid[-2]
        self.assertTrue(back[0] <= 72 < back[0] + back[2] and back[1] <= 768 < back[1] + back[3])
        self.assertFalse(space[0] <= 72 < space[0] + space[2])

    def test_inner_padding_makes_gaps(self):
        # lv_btnm.c:165-250 by hand: 100x40, inner 4, two rows of two. max_h 40, btn_h
        # (40-4)//2-1 = 17 (18 pixels), all_unit_w 100-4 = 96, act_unit_w 96//2-1 = 47 (48
        # pixels); inclusive x2 = act_x+47 becomes a half-open [x, x+48) box, like every other
        # test here (the pin pad's 118 is 119 pixels). touch-oracle-1 failed on 47 and 17 - the
        # inclusive far edges of the first key and the heights, against 48 on the second key
        laid = layout_fn()(0, 0, 100, 40, ["a", "b", "\n", "c", "d", ""], (0, 0, 0, 0, 4))
        self.assertEqual([r[:4] for r in laid], [[0, 0, 48, 18], [52, 0, 48, 18], [0, 22, 48, 18], [52, 22, 48, 18]])
        # with inner padding the rounding is not recovered: each key is placed by its own act_x
        self.assertTrue(laid[0][0] + laid[0][2] < laid[1][0])


class TestObservation(unittest.TestCase):
    snapshot = {"event": "screen", "screen": "PinScreen", "popup": False, "title": "Enter your PIN code",
                "note": "Do you recognize these words?", "network": "regtest",
                "labels": ["Enter your PIN code", "using #FF9A00 internal storage #", "Do you recognize these words?", "letter zoo"],
                "buttons": [{"text": "Next \uf054", "has_value": False, "value": None, "g": [20, 700, 440, 70]},
                            {"text": "5", "has_value": False, "value": None, "key": True}],
                "widgets": [{"role": "title", "t": "label", "x": 20, "y": 20, "w": 440, "h": 31, "text": "Enter your PIN code"},
                            {"role": "pin", "t": "ta", "x": 20, "y": 109, "w": 440, "h": 31, "text": PIN}]}

    def test_the_screen_fields_and_no_widget(self):
        screen = to.screen_of_snapshot(self.snapshot, words="letter zoo")
        self.assertEqual(screen["screen"], "PinScreen")
        self.assertEqual(screen["labels"], ["using #FF9A00 internal storage #"])
        self.assertEqual(screen["buttons"], [{"text": "Next \uf054", "key": False}, {"text": "5", "key": True}])
        self.assertEqual(screen["anti_phishing_words"], "letter zoo")
        self.assertNotIn(PIN, json.dumps(screen), "the password area's text is in widgets[], which is left out whole")

    def test_scrub_strips_a_raw_snapshot(self):
        # a simulator that answered with a raw snapshot: only the keys a step is shaped with survive
        leaky = {"step": 1, "event": {"t": "poll"}, "screen": {**self.snapshot, "text": PIN}, "widgets": {"buttons": [{"text": "5", "enabled": True, "pin": PIN}], "areas": [{"masked": True, "len": 4, "print": "x", "text": PIN}]},
                 "said": [{**self.snapshot, "widgets": self.snapshot["widgets"]}], "extra": {"text": PIN}, "on": None}
        clean = to.scrub(leaky)
        self.assertNotIn(PIN, json.dumps(clean))
        self.assertNotIn("widgets", clean["screen"])
        self.assertEqual(clean["widgets"]["areas"], [{"masked": True, "len": 4, "print": "x"}])
        self.assertEqual(clean["widgets"]["buttons"], [{"text": "5", "enabled": True}])
        self.assertNotIn("extra", clean)
        self.assertEqual(clean["said"][0]["buttons"][0]["text"], "Next \uf054")

    def test_masked_area_is_compared_by_masking_and_length(self):
        p = port_step(0, {"t": "boot"}, widgets={"template": "pin", "buttons": [], "keys": [], "areas": [{"masked": True, "len": 4, "print": to.fingerprint("\u25cf" * 4)}]})
        l = legacy_step(0, {"t": "boot"}, widgets={"template": "pin", "buttons": [], "keys": [], "areas": [to.area_entry(PIN, True)]})
        np_, nl_, notes = to.normalise(p, l)
        self.assertNotIn(PIN, json.dumps(nl_))
        self.assertEqual(np_["widgets"]["areas"], [{"masked": True, "len": 4}])
        self.assertEqual(nl_["widgets"]["areas"], [{"masked": True, "len": 4}])
        self.assertTrue(any(n["what"] == to.MASK_NOTE for n in notes))

    def test_anti_phishing_words_are_said_apart(self):
        l = legacy_step(0, {"t": "boot"}, screen={"event": "screen", "screen": "PinScreen", "popup": False, "labels": ["using #FF9A00 internal storage #"], "buttons": [], "anti_phishing_words": "letter zoo"})
        p = port_step(0, {"t": "boot"}, screen={"event": "screen", "screen": "PinScreen", "popup": False, "labels": ["using #FF9A00 internal storage #"], "buttons": []})
        np_, nl_, notes = to.normalise(p, l)
        self.assertTrue(any(n["what"] == to.WORDS_NOTE and n["legacy"] == "letter zoo" for n in notes))
        self.assertIsNone(to.corpus.divergence_of(np_, nl_))


class TestCompare(unittest.TestCase):
    def case(self, port_steps, legacy_steps):
        return to.compare({"v": 1, "trace": port_steps}, {"v": 1, "trace": legacy_steps})

    def test_parity(self):
        events = [{"t": "boot"}, {"t": "poll"}, {"t": "down", "key": "5", "at": "center"}, {"t": "up"}, {"t": "clock", "ns": 400}]
        port = [port_step(0, events[0]), port_step(1, events[1]), port_step(2, {**events[2], "x": 1, "y": 1}), typed(3, events[3], "5", 1)[0], port_step(4, events[4])]
        legacy = [legacy_step(0, events[0]), legacy_step(1, events[1]), legacy_step(2, {**events[2], "x": 1, "y": 1}, on={"kind": "key", "name": "5"}, hit={"kind": "key", "name": "5"}, pointer={"phase": "down", "x": 1, "y": 1, "tap": False}), typed(3, events[3], "5", 1)[1], legacy_step(4, events[4])]
        verdict, divergence, world, compared = self.case(port, legacy)
        self.assertEqual((verdict, divergence, compared), ("parity", None, 5))
        # the port's ack of its own tap is named, not compared; so is the tap's meaning
        whats = {w["what"] for w in world}
        self.assertIn(to.ACK_NOTE, whats)
        self.assertIn(to.TAP_NOTE, whats)
        self.assertIn(to.QUERY_NOTE, whats)

    def test_one_differing_field(self):
        p, l = typed(2, {"t": "up"}, "5", 1)
        p["widgets"]["areas"][0]["len"] = 2
        verdict, divergence, world, compared = self.case([port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "key": "5"}), p],
                                                        [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "key": "5"}), l])
        self.assertEqual(verdict, "value-mismatch")
        self.assertEqual(divergence["path"], "trace.2.widgets.areas.0.len")
        self.assertEqual((divergence["port"], divergence["legacy"]), (2, 1))
        self.assertEqual(compared, 2)

    def test_a_disabled_control_both_name(self):
        # mnemonic.recover: Next word and Done are keys of the legacy and buttons of the port, inactive
        # until the phrase is complete - their enabled state is compared, the kind is named
        keys = ["Q", "Next word", OK + " Done"]
        p = port_step(0, {"t": "boot"}, screen={"screen": "RecoverMnemonicScreen", "popup": False, "labels": [], "buttons": [{"text": "fix", "value": None}, {"text": "Next word", "key": True}, {"text": OK + " Done", "key": True}]},
                       widgets={"buttons": [{"text": "fix", "enabled": True}, {"text": "Next word", "enabled": False}, {"text": OK + " Done", "enabled": False}], "keys": keys, "areas": []})
        l = legacy_step(0, {"t": "boot"}, screen={"screen": "RecoverMnemonicScreen", "popup": False, "labels": [], "buttons": [{"text": "fix", "key": False}, {"text": "Next word", "key": True}, {"text": OK + " Done", "key": True}]},
                         widgets={"buttons": [{"text": "fix", "enabled": True, "key": False}, {"text": "Next word", "enabled": False, "key": True}, {"text": OK + " Done", "enabled": False, "key": True}], "keys": keys, "areas": []})
        verdict, divergence, _, compared = self.case([p], [l])
        self.assertEqual((verdict, compared), ("parity", 1))
        l2 = json.loads(json.dumps(l))
        l2["widgets"]["buttons"][1]["enabled"] = True
        verdict, divergence, _, _ = self.case([p], [l2])
        self.assertEqual((verdict, divergence["path"]), ("value-mismatch", "trace.0.widgets.buttons.Next word"))

    def test_what_one_side_alone_models_is_named(self):
        # the port lists no letter keys for the input keyboard; the legacy lists them all, and
        # holds Back and Done as keys where the port holds them as buttons: the letters are
        # "named by one side alone", Back and Done are the kind note's (touch-oracle-1 read all
        # three under the first note: nothing named by both sides is one side alone)
        p = port_step(0, {"t": "boot"}, screen={"screen": "InputScreen", "popup": False, "labels": [], "buttons": [{"text": LEFT + " Back", "value": None}, {"text": OK + " Done", "value": None}]},
                       widgets={"buttons": [{"text": LEFT + " Back", "enabled": True}, {"text": OK + " Done", "enabled": True}], "keys": [], "areas": [{"masked": False, "len": 0, "print": FNV_EMPTY}]})
        l = legacy_step(0, {"t": "boot"}, screen={"screen": "InputScreen", "popup": False, "labels": [], "buttons": [{"text": "q", "key": True}, {"text": LEFT + " Back", "key": True}, {"text": OK + " Done", "key": True}]},
                         widgets={"buttons": [{"text": "q", "enabled": True, "key": True}, {"text": LEFT + " Back", "enabled": True, "key": True}, {"text": OK + " Done", "enabled": True, "key": True}], "keys": ["q", LEFT + " Back", OK + " Done"], "areas": [{"masked": False, "len": 0, "print": FNV_EMPTY}]})
        verdict, _, world, _ = self.case([p], [l])
        self.assertEqual(verdict, "parity")
        whats = {w["what"]: w for w in world}
        self.assertEqual(whats["keys named by one side alone"]["legacy"], ["q"])
        self.assertEqual(whats["a button on one side is a key on the other"]["legacy"], [OK + " Done", LEFT + " Back"],
                         "in the sorted order of the names both hold: Done (U+F00C) before Back (U+F053)")

    def test_oracle_gap_when_the_legacy_did_not_run(self):
        self.assertEqual(self.case([port_step(0, {"t": "boot"})], None)[:2], ("oracle-gap", None))
        verdict, divergence, world, compared = to.compare({"trace": []}, {"unreachable": "oracle-gap: no binary"})
        self.assertEqual((verdict, divergence, compared), ("oracle-gap", None, 0))
        self.assertEqual(world[0]["why"], "oracle-gap: no binary")
        verdict, _, world, compared = self.case([port_step(0, {"t": "boot"}), port_step(1, {"t": "poll"})], [legacy_step(0, {"t": "boot"})])
        self.assertEqual((verdict, compared), ("oracle-gap", 1))

    def test_the_stand_in_releases(self):
        # a Done on the input screen: the legacy stand-in releases at the lift - the steps before
        # it are compared, the release and what follows are not, and the row says why. The
        # legacy's event is the case's as taken, plus the point (touch_oracle._reading): the port
        # says `button`, so does the legacy's event - what the legacy holds is said by `on`
        port = [port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "button": OK + " Done"}), port_step(2, {"t": "up"}), port_step(3, {"t": "poll"})]
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "button": OK + " Done", "x": 1, "y": 1}, on={"kind": "key", "name": OK + " Done"}),
                  legacy_step(2, {"t": "up"}, released=True), {"step": 3, "event": {"t": "poll"}, "unreachable": "the screen released at step 2: the stand-in has no caller for its value"}]
        verdict, divergence, world, compared = self.case(port, legacy)
        self.assertEqual((verdict, divergence, compared), ("oracle-gap", None, 2))
        self.assertEqual([w["step"] for w in world if w["what"] == to.RELEASE_NOTE], [2])

    def test_a_difference_after_a_layout_note_is_not_a_finding(self):
        # the port's space key lies on the legacy's Back: the legacy released, the port typed a space
        port = [port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "key": "[    space    ]"}), typed(2, {"t": "up"}, " ", 1)[0]]
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "key": "[    space    ]", "x": 72, "y": 768}, on={"kind": "key", "name": LEFT + " Back"}), legacy_step(2, {"t": "up"}, released=True)]
        verdict, divergence, world, compared = self.case(port, legacy)
        # two steps compared (the boot and the press, whose observation is equal though the two
        # sides pressed different controls - that is the layout note), the release skipped
        self.assertEqual((verdict, compared), ("oracle-gap", 2))
        layout = [w for w in world if w.get("layout")]
        self.assertEqual((layout[0]["step"], layout[0]["port"], layout[0]["legacy"]), (1, "[    space    ]", LEFT + " Back"))

    def test_a_difference_before_any_layout_note_is_a_finding(self):
        p, l = typed(2, {"t": "up"}, "5", 1)
        p["widgets"]["areas"][0]["len"] = 2
        port = [port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "key": "5"}), p, port_step(3, {"t": "down", "key": "q"})]
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "key": "5"}), l,
                  legacy_step(3, {"t": "down", "key": "q"}, on={"kind": "none", "name": None})]
        verdict, divergence, _, _ = self.case(port, legacy)
        self.assertEqual((verdict, divergence["path"]), ("value-mismatch", "trace.2.widgets.areas.0.len"))

    def test_a_name_one_side_holds_alone_is_a_layout_note(self):
        # the port presses a key the legacy's screen does not hold: the port reads a point, the
        # legacy marks the event unresolved and reads nothing - said, and what follows is not a
        # finding. Both unresolved spell it alike, and that is parity (no reading on either side)
        port = [port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "key": "5", "x": 1, "y": 1}), typed(2, {"t": "up"}, "5", 1)[0]]
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "key": "5", "unresolved": 'key "5"'}), legacy_step(2, {"t": "up"})]
        verdict, divergence, world, compared = self.case(port, legacy)
        self.assertEqual((verdict, compared), ("oracle-gap", 1))
        self.assertTrue(any(w["what"].startswith("layout: a control one side holds") for w in world), world)
        self.assertEqual(divergence["path"], "trace.1.event.unresolved")
        both = self.case([port_step(1, {"t": "down", "key": "5", "unresolved": 'key "5"'})], [legacy_step(1, {"t": "down", "key": "5", "unresolved": 'key "h"'})])
        self.assertEqual((both[0], both[3]), ("parity", 1))

    def test_the_port_s_plain_button_name_is_the_legacy_s_glyphed_key(self):
        # measured 2026-12-31 (HP job toracle-2): the port's widgets.buttons say "Done" where its
        # own screen event and the legacy's map say "\uf00c Done". One control, compared by its
        # plain name - so a difference in `enabled` is a finding, never hidden by the spelling
        p = port_step(0, {"t": "boot"}, widgets={"buttons": [{"text": "Done", "enabled": True}], "keys": [], "areas": []})
        l = legacy_step(0, {"t": "boot"}, widgets={"buttons": [{"text": OK + " Done", "enabled": False, "key": True}], "keys": [OK + " Done"], "areas": []})
        verdict, divergence, world, compared = self.case([p], [l])
        self.assertEqual((verdict, divergence["path"], compared), ("value-mismatch", "trace.0.widgets.buttons.Done", 0))
        self.assertFalse(any(w["what"] == "controls named by one side alone (buttons)" and OK + " Done" in (w.get("legacy") or []) for w in world),
                         "the glyphed key is not named alone: the port holds the control")
        l2 = json.loads(json.dumps(l))
        l2["widgets"]["buttons"][0]["enabled"] = True
        verdict, _, world, compared = self.case([p], [l2])
        self.assertEqual((verdict, compared), ("parity", 1))
        self.assertEqual(to.plain("\uf053 Back"), "Back")
        self.assertEqual(to.plain("Next word"), "Next word")

    def test_the_port_s_re_tell_after_a_tap_is_named_not_compared(self):
        # measured 2026-12-31 (HP job toracle-8): after a digit the port's `said` holds the
        # screen event of the screen it changed, the legacy's holds nothing. A world difference
        # of the wire (PORT_SAYS_NOTE cites the legacy lines): named, not compared - a popup's
        # event still is
        p = typed(2, {"t": "up"}, "5", 1)[0]
        p["said"].append({"event": "screen", "screen": "NumericScreen", "popup": False, "labels": [], "buttons": []})
        l = typed(2, {"t": "up"}, "5", 1)[1]
        np_, nl_, notes = to.normalise(p, l)
        self.assertTrue(any(n["what"] == to.PORT_SAYS_NOTE for n in notes))
        self.assertEqual(np_["said"], nl_["said"], "the re-tell is dropped on the port, the load's own event on the legacy")
        p2 = json.loads(json.dumps(p))
        p2["said"].append({"event": "screen", "screen": "Prompt", "popup": True, "labels": [], "buttons": []})
        self.assertEqual(to.normalise(p2, l)[0]["said"], [["Prompt", True]], "a popup's event is compared")
        self.assertIsNone(to.corpus.divergence_of(np_, nl_))
        self.assertEqual(self.case([port_step(0, {"t": "boot"}), p], [legacy_step(0, {"t": "boot"}), l])[:1], ("parity",))

    def test_a_raw_point_that_taps_on_one_side_alone(self):
        port = [port_step(0, {"t": "boot"}), port_step(1, {"t": "down", "x": 0, "y": 220}), port_step(2, {"t": "up"}, pointer={"phase": "up", "x": 0, "y": 220, "tap": True})]
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "down", "x": 0, "y": 220}, on={"kind": "none", "name": None}), legacy_step(2, {"t": "up"}, pointer={"phase": "up", "x": 0, "y": 220, "tap": False}, on={"kind": "none", "name": None})]
        verdict, _, world, _ = self.case(port, legacy)
        self.assertEqual(verdict, "parity")
        self.assertEqual([w["step"] for w in world if w.get("layout")], [2])

    def test_crashed_and_injected(self):
        self.assertEqual(to.compare({"trace": []}, {"crashed": "MemoryError"})[0], "legacy-crashed")
        legacy = [legacy_step(0, {"t": "boot"}), legacy_step(1, {"t": "console", "line": "5"}, console={"ok": True})]
        verdict, _, world, _ = self.case([port_step(0, {"t": "boot"}), port_step(1, {"t": "console", "line": "5"})], legacy)
        self.assertEqual(verdict, "parity")
        self.assertTrue(any("console" in w["what"] for w in world))


class TestSideWithoutSimulator(unittest.TestCase):
    def test_no_binary_is_an_oracle_gap_and_nothing_starts(self):
        with tempfile.TemporaryDirectory() as empty:
            side = to.LegacyTouch(root=Path(empty))
            self.assertTrue(side.gap.startswith("oracle-gap: no legacy simulator"))
            side.start()
            self.assertIsNone(side.sim)
            answer = side.ask({"cmd": "touch_seq", "mode": "numeric.account", "boot": {}, "events": [{"t": "poll"}]})
            self.assertEqual(answer, {"unreachable": side.gap})
            self.assertEqual(side.ask({"cmd": "hello"}), {"unreachable": side.gap})

    def test_hello_before_start_is_unreachable(self):
        side = to.LegacyTouch.__new__(to.LegacyTouch)
        side.gap, side.hello, side.sim, side.process, side._saved = None, None, None, None, None
        self.assertEqual(side.ask({"cmd": "hello"}), {"unreachable": "the legacy touch oracle is not started"})
        self.assertTrue(side.ask({"cmd": "touch_seq", "mode": "no.such.mode", "events": []})["unreachable"].startswith("oracle-gap: no legacy screen"))
        self.assertTrue(side.run("numeric.account", [])["unreachable"].startswith("oracle-gap: the legacy simulator is not running"))
        self.assertTrue(side.ask({"cmd": "bogus"})["unreachable"].startswith("unknown command"))

    def test_the_spec_phrase_is_the_vector_wallet(self):
        self.assertEqual(to.spec_phrase(), "abandon " * 11 + "about")
        self.assertEqual(to.template_of("input.passphrase"), "input")
        self.assertEqual(to.template_of("no.such.mode"), None)

    def test_check_without_the_flag_keeps_the_legacy_absent(self):
        class Never:
            process = object()

            def run(self, mode, events, boot=None):
                return {"v": 1, "trace": [{"step": 0, "event": {"t": "boot"}, "said": []}]}
        rows = touch.check(Never(), [{"id": "c", "mode": "numeric.account", "events": [{"t": "poll"}]}])
        self.assertEqual(rows[0]["legacy"], touch.LEGACY_ABSENT)
        self.assertEqual(rows[0]["verdict"], "oracle-gap")


class TestLedger(unittest.TestCase):
    """A divergence an entry of the ledger claims is `known`, as the text tier records it - and
    only an entry that cites a legacy line claims anything."""

    def test_an_entry_claims_a_divergence_by_place_and_cites(self):
        entry = {"id": "recover-done-inactive", "state": "accepted", "reference": "src/gui/screens/mnemonic.py:226-231",
                 "kinds": ["touch_seq"], "when": {"verdict": ["value-mismatch"], "modes": ["mnemonic.recover"], "path": "trace."}}
        found = {"step": 0, "path": "trace.0.widgets.buttons.Done", "port": True, "legacy": False}
        self.assertEqual(to.known_of("mnemonic.recover", found, "value-mismatch", [entry])["id"], "recover-done-inactive")
        self.assertIsNone(to.known_of("numeric.account", found, "value-mismatch", [entry]), "another mode")
        self.assertIsNone(to.known_of("mnemonic.recover", found, "parity", [entry]), "another verdict")
        self.assertIsNone(to.known_of("mnemonic.recover", found, "value-mismatch", [dict(entry, when={"path": "trace.1"})]), "another place")
        self.assertIsNone(to.known_of("mnemonic.recover", found, "value-mismatch", [dict(entry, reference="")]), "no citation: no claim")
        self.assertIsNone(to.known_of("mnemonic.recover", found, "value-mismatch", [dict(entry, kinds=["path_parse"])]), "another kind")
        self.assertEqual(to.known_of("mnemonic.recover", found, "value-mismatch", [dict(entry, kinds=["*"])])["id"], "recover-done-inactive")

    def test_an_entry_claims_by_place_pattern_and_an_absent_side(self):
        # the class "the port says a screen event where the legacy says nothing on the wire":
        # any step, said.<n>, the port's value present and the legacy's absent
        entry = {"id": "port-announces-the-screen", "state": "accepted", "reference": "tools/legacy_sim/trace_sim.py:678-699", "kinds": ["touch_seq"],
                 "when": {"verdict": ["value-mismatch"], "path_re": r"^trace\.\d+\.said\.\d+$", "legacy_absent": True}}
        said = {"step": 3, "path": "trace.3.said.0", "port": ["NumericScreen", False], "legacy": {"absent": True}}
        self.assertEqual(to.known_of("numeric.account", said, "value-mismatch", [entry])["id"], "port-announces-the-screen")
        self.assertIsNone(to.known_of("numeric.account", dict(said, path="trace.3.widgets.areas.0.len"), "value-mismatch", [entry]))
        self.assertIsNone(to.known_of("numeric.account", dict(said, legacy=3), "value-mismatch", [entry]), "the legacy's value present: not this class")
        self.assertIsNone(to.known_of("numeric.account", dict(said, port={"absent": True}, legacy=["NumericScreen", False]), "value-mismatch", [entry]),
                         "the other way round is not this class")

    def test_tally_counts_a_claimed_row_as_known(self):
        rows = [{"id": "a", "verdict": "value-mismatch", "known": "x", "invariants": []},
                {"id": "b", "verdict": "parity", "invariants": ["pin-unmasked"]}]
        self.assertEqual(touch.tally(rows)["by_verdict"], {"known": 1, "parity": 1})


ROOT = os.getenv("SPECTER_LEGACY_ROOT")
HAS_ORACLE = bool(ROOT) and (Path(ROOT) / "bin" / "micropython_unix").is_file()


@unittest.skipUnless(HAS_ORACLE, "SPECTER_LEGACY_ROOT does not name a tree with bin/micropython_unix: the simulator is NOT_RUN")
class WithSimulator(unittest.TestCase):
    """Boots the oracle (port 8787 free, the tree at the pin) and asks it `hello`: the only proof
    that the MicroPython of touch_boot.py runs. Every mode is shown and read once."""

    @classmethod
    def setUpClass(cls):
        cls.side = to.LegacyTouch()
        cls.side.start()
        if cls.side.gap:
            raise unittest.SkipTest("the oracle did not start: %s" % cls.side.gap)

    @classmethod
    def tearDownClass(cls):
        cls.side.stop()

    def test_hello(self):
        said = self.side.ask({"cmd": "hello"})
        self.assertTrue(said.get("touch_seq"), said)
        self.assertEqual(said["seam"], to.SEAM)
        self.assertTrue(self.side.identity and self.side.identity.get("application", {}).get("commit", "").startswith("fa39eb7"), self.side.identity)

    def test_every_mode_shows_and_observes(self):
        gaps, shown = {}, []
        for mode in touch.MODES:
            answer = self.side.run(mode, [{"t": "poll"}, {"t": "clock", "ns": 400_000_000}, {"t": "poll"}])
            if "unreachable" in answer and not answer.get("trace"):
                gaps[mode] = answer["unreachable"]
                continue
            trace = answer["trace"]
            self.assertEqual([s["step"] for s in trace], [0, 1, 2, 3], mode)
            self.assertEqual(trace[0]["screen"]["screen"], {"input.passphrase": "InputScreen", "wallet.rename": "InputScreen", "storage.name": "InputScreen", "wallet.name_input": "InputScreen", "pin.enter": "PinScreen", "pin.setup.choose": "PinScreen", "numeric.account": "NumericScreen", "derivation.input": "DerivationScreen", "mnemonic.recover": "RecoverMnemonicScreen", "mnemonic.new": "NewMnemonicScreen"}[mode])
            self.assertEqual(answer["clock"], to.CLOCK_NOTE)
            for step in trace:
                self.assertNotIn("text", step["widgets"]["areas"][0] if step["widgets"]["areas"] else {}, "no area carries text")
                self.assertTrue(all("widgets" not in s for s in step["said"]), "what was said carries no widgets: no text leaves the simulator")
            shown.append(mode)
        for mode in touch.MODES:
            if mode in shown:
                continue
            # a gap is allowed only for pin.*, and only when it names the pad (the design: the
            # shuffled order is replayed and verified at boot, else unreachable - never a guess).
            # touch-oracle-1's assertion demanded the gap for pin.*; a verified pad is the goal
            self.assertTrue(mode.startswith("pin.") and "pad" in gaps[mode],
                            "%s is a gap and may not be one: %s" % (mode, gaps.get(mode)))

    def test_a_digit_reaches_the_real_callback(self):
        answer = self.side.run("numeric.account", [{"t": "down", "key": "5", "at": "center"}, {"t": "up"}])
        self.assertNotIn("unreachable", answer, answer)
        area = answer["trace"][-1]["widgets"]["areas"][0]
        self.assertEqual((area["masked"], area["len"], area["print"]), (False, 1, to.fingerprint("5")))
        self.assertEqual(answer["trace"][-1]["pointer"]["tap"], True)
        # the entry is the fingerprint and nothing of the text: the hash is hex and may hold
        # the digit itself (a text field is what must be absent)
        self.assertEqual(set(area), {"masked", "len", "print"})

    def test_a_lift_after_a_release_stops_the_walk(self):
        answer = self.side.run("derivation.input", [{"t": "down", "key": "\uf00c", "at": "center"}, {"t": "up"}, {"t": "poll"}, {"t": "reset"}, {"t": "poll"}])
        trace = answer["trace"]
        self.assertEqual(answer["released_at"], [2])
        self.assertIn("unreachable", trace[3])
        self.assertEqual(trace[3]["unreachable"], "the screen released at step 2: the stand-in has no caller for its value")
        self.assertNotIn("unreachable", trace[4], "a reset resumes")


if __name__ == "__main__":
    sys.exit(unittest.main())
