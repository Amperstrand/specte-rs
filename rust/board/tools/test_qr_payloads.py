#!/usr/bin/env python3
"""The tool that reads the code on the panel, moment by moment, without a device: what it
makes of what the legacy simulator prints, of what its snapshot carries, of what `zbarimg`
writes, and how it judges a moment of the port against one of the legacy.

  .venv/bin/python rust/board/tools/test_qr_payloads.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qr_payloads as tool  # noqa: E402

WIF = b"L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr"


class WhatTheSimulatorPrints(unittest.TestCase):
    def test_a_text_is_itself_in_utf8(self) -> None:
        self.assertEqual(tool.printed_payload("QR on screen: " + WIF.decode()), WIF)
        self.assertEqual(tool.printed_payload("QR on screen: caf\u00e9"), "caf\u00e9".encode("utf-8"))

    def test_a_bytes_object_is_its_bytes(self) -> None:
        # the compact SeedQR of the test mnemonic: MicroPython prints the entropy as it prints bytes
        self.assertEqual(tool.printed_payload("QR on screen: " + repr(bytes(16))), bytes(16))
        self.assertEqual(tool.printed_payload("QR on screen: b'\\x00\\x01\\xff'"), b"\x00\x01\xff")

    def test_any_other_line_is_no_code(self) -> None:
        for line in ("", "QR on screen:", "Text", "b'abandon'", "[Errno 2] ENOENT"):
            self.assertIsNone(tool.printed_payload(line), line)

    def test_the_widget_of_the_snapshot_carries_the_bytes(self) -> None:
        # the tap writes a bytes object one character per byte, and a text as it is
        self.assertEqual(tool.widget_payload("\x00" * 16), bytes(16))
        self.assertEqual(tool.widget_payload(WIF.decode()), WIF)
        # a character of Latin-1 alone is a byte of a bytes object, as the tap carries one
        self.assertEqual(tool.widget_payload("caf\u00e9"), b"caf\xe9")
        self.assertEqual(tool.widget_payload("r\u00e9sum\u00e9 d\u00e9j\u00e0 \u20ac"), "r\u00e9sum\u00e9 d\u00e9j\u00e0 \u20ac".encode("utf-8"))
        self.assertIsNone(tool.widget_payload(None))
        self.assertEqual(tool.hex_of(None), None)
        self.assertEqual(tool.hex_of(bytes(2)), "0000")


class WhatZbarimgWrites(unittest.TestCase):
    def test_the_data_comes_back_as_it_was(self) -> None:
        self.assertEqual(tool.unescape(b"abandon art"), b"abandon art")
        # a byte outside the printable ASCII is written as \xNN, a backslash as two
        self.assertEqual(tool.unescape(b"\\x00\\x00\\x01"), b"\x00\x00\x01")
        self.assertEqual(tool.unescape(b"a\\\\b\\x41"), b"a\\bA")
        self.assertEqual(tool.unescape(b""), b"")

    def test_a_picture_without_a_code_says_nothing(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            blank = Path(tmp, "blank.png")
            Image.new("RGB", (64, 64), "white").save(blank)
            self.assertIsNone(tool.zbar(blank))
            self.assertEqual(tool.decode(blank), {"picture": "blank.png", "zbar": None, "zxing": None})
            self.assertEqual(tool.decode(None), {"picture": None, "zbar": None, "zxing": None})


class TheJudgement(unittest.TestCase):
    WAS = {"zbar": WIF.hex(), "zxing": WIF.hex()}

    def test_the_same_bytes_are_equal_whichever_decoder_read_them(self) -> None:
        for read in ({"zbar": WIF.hex(), "zxing": WIF.hex()}, {"zbar": WIF.hex(), "zxing": None}, {"zbar": None, "zxing": WIF.hex()}):
            self.assertEqual(tool.verdict(WIF, self.WAS, read), "equal")

    def test_other_bytes_are_different_and_silence_is_no_code(self) -> None:
        self.assertEqual(tool.verdict(WIF, self.WAS, {"zbar": (b"Kzyv4uF39d4Jrw2W7UryTHwZr1zQVNk4dAFyqE6BuMrMh1Za7uhp").hex(), "zxing": None}), "different")
        self.assertEqual(tool.verdict(WIF, self.WAS, {"zbar": None, "zxing": None}), "no code")
        self.assertEqual(tool.verdict(None, self.WAS, self.WAS), "no legacy")

    def test_a_grid_neither_decoder_reads_is_not_a_difference(self) -> None:
        # after "Toggle transcribe" the legacy's own panel reads nothing: neither must the port's
        silent = {"zbar": None, "zxing": None}
        self.assertEqual(tool.verdict(WIF, silent, silent), "none on either")
        self.assertEqual(tool.verdict(WIF, self.WAS, silent), "no code")

    def test_the_table_joins_the_moments_by_story_and_name(self) -> None:
        legacy = [{"id": "s.1", "ok": True, "errors": [], "moments": [
            {"name": "wif", "printed": WIF.hex(), "widget": WIF.hex(), "widget_text": WIF.decode(), "picture": "legacy.png",
             "zbar": WIF.hex(), "zxing": None, "screen": "QRWithSD", "title": "Derived private key", "note": "index: 0"},
            {"name": "grid", "printed": WIF.hex(), "widget": WIF.hex(), "widget_text": WIF.decode(), "picture": "grid.png",
             "zbar": None, "zxing": None, "screen": "QRWithSD", "title": "Derived private key", "note": "index: 0"},
        ]}]
        port = [{"id": "s.1", "ok": True, "errors": [], "moments": [
            {"name": "wif", "zbar": WIF.hex(), "zxing": WIF.hex(), "picture": "port.png", "screen": "qr_with_sd",
             "title": "Derived private key", "note": "index: 0", "message": WIF.decode()},
            {"name": "grid", "zbar": None, "zxing": None, "picture": "grid.png", "screen": "qr_with_sd",
             "title": "Derived private key", "note": "index: 0", "message": WIF.decode()},
        ]}]
        table = tool.judge(legacy, port)
        self.assertEqual([row["verdict"] for row in table], ["equal", "none on either"])
        self.assertEqual(table[0]["legacy"], WIF.hex())
        self.assertEqual((table[0]["screen"], table[0]["title"], table[0]["note"], table[0]["message"]),
                         (("QRWithSD", "qr_with_sd"), ("Derived private key",) * 2, ("index: 0",) * 2, (None, WIF.decode())))
        self.assertEqual(table[0]["same"], {"title": True, "note": True, "message": False, "buttons": True})
        # a moment the port never reached is no code, and says so with nothing of its own
        self.assertEqual(tool.judge(legacy, [{"id": "s.1", "moments": []}]), [])

    def test_the_texts_of_a_screen_are_read_where_each_executor_keeps_them(self) -> None:
        # the legacy: the message is a label among the others, the title and the note too; no note is
        # nothing; the port: the template and its own message
        legacy = {"screen": "QRAlert", "title": "Derived 12-word mnemonic", "note": "index: 0", "buttons": [],
                  "labels": ["Derived 12-word mnemonic", "index: 0", "prosper short ramp prepare exchange stove life snack client enough purpose fold"]}
        self.assertEqual(tool.shown_text(legacy), {"screen": "QRAlert", "title": "Derived 12-word mnemonic", "note": "index: 0",
                                                   "message": "prosper short ramp prepare exchange stove life snack client enough purpose fold"})
        self.assertEqual(tool.shown_text({"screen": "QRAlert", "title": "Export wallet Default", "note": None, "labels": ["Export wallet Default", "Scan this QR code with compatible software wallet"]})["note"], "")
        port = {"template": "qr_alert", "title": "Export wallet Default", "note": "", "message": "Scan this QR code with compatible software wallet", "buttons": []}
        self.assertEqual(tool.shown_text({**port, "screen": "qr_alert"}), {"screen": "qr_alert", "title": "Export wallet Default", "note": "", "message": "Scan this QR code with compatible software wallet"})



class TheStories(unittest.TestCase):
    def test_the_steps_become_lines_of_the_console_and_a_look_becomes_none(self) -> None:
        self.assertEqual(tool.line_of({"action": "pin", "value": "1234"}), '{"cmd": "pin", "value": "1234"}')
        self.assertEqual(tool.line_of({"action": "click", "label": "Show QR code", "expect": {"screen": "qr_alert"}}), '{"cmd": "click", "text": "Show QR code"}')
        for action in ("mnemonic", "digits", "key"):
            self.assertEqual(json.loads(tool.line_of({"action": action, "value": "x"})), {"cmd": action, "value": "x"})
        self.assertIsNone(tool.line_of({"in_place": True, "expect": {"screen": "qr_alert"}}))

    def test_the_file_of_the_stories_names_a_code_at_a_step_that_shows_one(self) -> None:
        stories = tool.load(tool.STORIES)
        self.assertEqual(len(stories), 10)
        self.assertEqual(len(tool.load(tool.STORIES, ["qr.bip85_wif"])), 1)
        for story in stories:
            self.assertTrue(story["code"], story["id"])
            for code in story["code"]:
                step = story["steps"][code["at"]]
                self.assertIn(step["expect"]["screen"], ("qr_alert", "qr_with_sd"), (story["id"], code))
                # the stories recover the public vector: no key is made on the device
            self.assertNotIn("Generate new key", [step.get("label") for step in story["steps"]])
        moments = sorted(code["name"] for story in stories for code in story["code"])
        self.assertEqual(moments.count("mnemonic.plain.transcribe") + moments.count("mnemonic.seedqr.transcribe") + moments.count("mnemonic.compact.transcribe"), 3)
        self.assertIn("wallet.export", moments)
        self.assertIn("bip85.entropy32", moments)


class TheLoopback(unittest.TestCase):
    def test_the_binary_named_wins_over_the_one_cargo_built(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["SPECTE_LOOPBACK"] = "/named/loopback"
            self.assertEqual(tool.loopback_built(), "/named/loopback")
            del os.environ["SPECTE_LOOPBACK"]
            os.environ["CARGO_TARGET_DIR"] = tmp
            self.assertIsNone(tool.loopback_built())
            built = Path(tmp, "x86_64-unknown-linux-gnu", "debug", "examples", "loopback")
            built.parent.mkdir(parents=True)
            built.write_bytes(b"#!/bin/sh\n")
            self.assertEqual(tool.loopback_built(), str(built))


if __name__ == "__main__":
    unittest.main()
