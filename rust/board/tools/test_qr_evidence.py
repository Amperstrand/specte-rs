#!/usr/bin/env python3
"""The tool that judges the QR codes of the port, held to what it says (`qr_evidence.py`).

  .venv/bin/python rust/board/tools/test_qr_evidence.py

What needs no device: the moments and their steps, the geometry read from pixels (on pictures the
test draws: a card, a finder pattern, the seam of one pixel that the pictures of the legacy
carry), the verdicts, the joining of the frames of an animation, and the table. What needs the
evidence of the unit: the pictures committed under `docs/research/experiments/` are read again
with both decoders, and what they say is held against the atlas committed beside them. What is
skipped where it is not there: `zbarimg`, the evidence, and the Python of a venv with the legacy's
`embit` (`SPECTER_QR_EMBIT_PYTHON`), which makes the expectations once more.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import qr_evidence as tool  # noqa: E402

EVIDENCE = tool.EVIDENCE
ZBAR = shutil.which("zbarimg")
EMBIT_PYTHON = os.environ.get("SPECTER_QR_EMBIT_PYTHON", "")

def picture(width=480, height=800, background=(25, 36, 50)):
    from PIL import Image

    return Image.new("RGB", (width, height), background)

def draw_code(image, card, modules=45, module=6, quiet=24, seam=()):
    """A white card (the box is exclusive, as the tool's boxes are) with a symbol of `modules`
    rows of `module` pixels: a checkerboard, and the three finder patterns of a QR code (so the
    top edge of the top-left finder is seven dark modules, and the top row ends with seven), the
    symbol `quiet` pixels inside the card. `seam`: columns of the card drawn black from its top
    to its bottom, as the pictures of the legacy's code carry."""
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    x, y = card[0] + quiet, card[1] + quiet
    dark, light = (0, 0, 0), (255, 255, 255)

    def at(row, column, colour):
        draw.rectangle((x + column * module, y + row * module, x + (column + 1) * module - 1, y + (row + 1) * module - 1), fill=colour)

    draw.rectangle((card[0], card[1], card[2] - 1, card[3] - 1), fill=light)
    for row in range(modules):
        for column in range(modules):
            at(row, column, dark if (row + column) % 2 == 0 else light)
    for top, left in ((0, 0), (0, modules - 7), (modules - 7, 0)):
        for row in range(top, top + 7):
            for column in range(left, left + 7):
                ring = max(abs(row - top - 3), abs(column - left - 3))
                at(row, column, dark if ring in (0, 1, 3) else light)
    for column in seam:
        draw.line((column, card[1], column, card[3] - 1), fill=dark)
    return image

class TheMoments(unittest.TestCase):
    def test_their_names_are_their_own_and_their_screen_has_a_code(self) -> None:
        moments = tool.moments()
        names = [m["name"] for m in moments]
        self.assertEqual(len(names), len(set(names)))
        for m in moments:
            if m.get("screen") is not None:
                self.assertIsNotNone(tool.qr_box(m["screen"]), f"{m['name']}: {m['screen']} has no qrcode row")
            # a moment is walked on a side, or a note says why it cannot be
            for side in ("port", "oracle"):
                self.assertTrue(tool.steps_of(m, side) is not None or isinstance(m.get(side), str), f"{m['name']}: {side}")

    def test_the_journeys_that_pass_a_code_are_named(self) -> None:
        # every journey of journey.py that reads a code has its moments, by name
        journey_names = {m["journey"] for m in tool.moments() if m["journey"]}
        # the five that read a code, and the journey of a transaction (the moment `tx.signed`)
        self.assertEqual({"export", "export-more", "derivation", "words24", "generate", "recover"}, journey_names)

    def test_the_steps_are_lines_of_the_console_or_the_tool_s_own(self) -> None:
        own = {"words", "sign", "card"}
        for m in tool.moments():
            for side in ("port", "oracle"):
                for step in tool.steps_of(m, side) or []:
                    self.assertIn(step[0], set(tool.FIELDS) | own, f"{m['name']}: {step}")
                    if step[0] in tool.FIELDS:
                        tool.line_of(step)

    def test_a_moment_is_chosen_by_its_name_or_its_group(self) -> None:
        class Args:
            only = "xpub.single,blinding"
        chosen = [m["name"] for m in tool.chosen(Args)]
        self.assertEqual(["xpub.single", "blinding.key"], chosen)
        self.assertEqual(len(tool.moments()), len(tool.chosen(type("Args", (), {"only": None})())))

class TheLines(unittest.TestCase):
    def test_a_step_is_one_line_of_the_console(self) -> None:
        self.assertEqual(tool.line_of(("pin", "1234")), '{"cmd": "pin", "value": "1234"}')
        self.assertEqual(json.loads(tool.line_of(("click", "Close"))), {"cmd": "click", "text": "Close"})
        self.assertEqual(json.loads(tool.line_of(("host", "fingerprint"))), {"cmd": "host", "request": "fingerprint"})
        with self.assertRaises(ValueError):
            tool.line_of(("words", "generated"))

    def test_the_harness_does_the_same_thing(self) -> None:
        class Session:
            def __init__(self):
                self.done = []

            def enter_pin(self, pin):
                self.done.append(("pin", pin))

            def click(self, text):
                self.done.append(("click", text))

            def enter_mnemonic(self, phrase):
                self.done.append(("mnemonic", phrase))

            def press_key(self, key):
                self.done.append(("key", key))

            def type_text(self, text):
                self.done.append(("type", text))

            def enter_digits(self, digits):
                self.done.append(("digits", digits))

            def host_query(self, request):
                self.done.append(("host", request))
                return b"done"

        session = Session()
        for step in (("pin", "1234"), ("click", "Close"), ("mnemonic", "words"), ("key", "\uf00c"), ("type", "abc"),
                     ("digits", "0"), ("host", "fingerprint")):
            tool.harness_step(session, step)
        self.assertEqual([tuple(step) for step in (("pin", "1234"), ("click", "Close"), ("mnemonic", "words"), ("key", "\uf00c"),
                                                   ("type", "abc"), ("digits", "0"), ("host", "fingerprint"))], session.done)

    def test_the_words_are_not_written_down(self) -> None:
        told = tool.told([("mnemonic", "abandon " * 11 + "about"), ("click", "Close")])
        self.assertEqual([["mnemonic", "<12 words>"], ["click", "Close"]], told)

class TheGeometry(unittest.TestCase):
    def test_the_box_of_the_row_is_in_pixels_of_the_picture(self) -> None:
        # the spec writes [x, y, w, h]
        self.assertEqual((80, 80, 400, 400), tool.qr_box("xpub"))
        self.assertEqual((65, 113, 415, 463), tool.qr_box("wallet_address"))
        self.assertIsNone(tool.qr_box("menu"))

    def test_a_card_with_a_code(self) -> None:
        image = draw_code(picture(), (80, 80, 400, 400))
        seen = tool.measure(image, (80, 80, 400, 400), {"zxing": {"found": [{"version": "7"}]}})
        self.assertTrue(seen["code"])
        self.assertEqual([80, 80, 400, 400], seen["card"])
        self.assertTrue(seen["card_in_template_box"])
        self.assertEqual((seen["modules_a_side"], seen["module_px"], seen["finder_px"]), (45, 6.0, 42))
        self.assertEqual(seen["margin_px"], {"left": 24, "top": 24, "right": 26, "bottom": 26})
        self.assertEqual(seen["box"][0], 104)

    def test_without_the_decoder_it_counts_by_the_finder(self) -> None:
        # 33 modules of 8 px, 43 px inside the card: the finder says 56 px, seven modules
        seen = tool.measure(draw_code(picture(), (65, 113, 415, 463), modules=33, module=8, quiet=43))
        self.assertEqual(seen["finder_px"], 56)
        self.assertEqual((seen["modules_a_side"], seen["module_px"]), (33, 8.0))

    def test_a_seam_of_one_pixel_does_not_cut_the_card(self) -> None:
        plain = tool.measure(draw_code(picture(), (65, 71, 415, 421), modules=37, module=8, quiet=27))
        seamed = tool.measure(draw_code(picture(), (65, 71, 415, 421), modules=37, module=8, quiet=27, seam=(228, 284)))
        self.assertEqual([65, 71, 415, 421], seamed["card"])
        self.assertEqual(plain["box"], seamed["box"])

    def test_no_card_and_an_empty_card(self) -> None:
        self.assertEqual((False, "no white card is drawn on the panel"),
                         (lambda seen: (seen["code"], seen["why"]))(tool.measure(picture(), (80, 80, 400, 400))))
        empty = picture()
        empty.paste((255, 255, 255), (80, 80, 400, 400))
        seen = tool.measure(empty)
        self.assertEqual((seen["code"], seen["why"]), (False, "a card is drawn, with nothing dark in it"))

    def test_a_card_outside_the_box_of_the_template(self) -> None:
        seen = tool.measure(draw_code(picture(), (80, 80, 400, 400)), (65, 90, 415, 430))
        self.assertFalse(seen["card_in_template_box"])

class TheVerdicts(unittest.TestCase):
    @staticmethod
    def line(*texts, reached=True, geometry=None, **more):
        """A line of a side that read `texts`, or nothing: what else it says is `more`."""
        symbols = [{"text": text, "hex": text.encode().hex()} for text in texts]
        return {"reached": reached, "decoded": {"zxing": {"found": symbols}, "zbar": {"found": symbols}, "agree": "agree"},
                "geometry": geometry or {"why": "nothing was read"}, **more}

    def test_equal_different_and_the_form(self) -> None:
        want = {"kind": "xpub", "payload": "[73c5da0a/84h/1h/0h]vpub", "neither switch": "tpub"}
        self.assertEqual("equal", tool.judge(self.line("[73c5da0a/84h/1h/0h]vpub"), want, "port")["verdict"])
        other = tool.judge(self.line("tpub"), want, "port")
        self.assertEqual((other["verdict"], other["matches"]), ("different", ["neither switch"]))

    def test_no_code_not_reached_and_not_run(self) -> None:
        self.assertEqual("not run", tool.judge(None, {"payload": "x"}, "port")["verdict"])
        self.assertEqual("not reached", tool.judge({"reached": False, "why": "the steps were refused"}, {"payload": "x"}, "port")["verdict"])
        note = tool.judge({"reached": False, "attempted": False, "why": "no card"}, {"payload": "x"}, "port")
        self.assertEqual((note["verdict"], note["detail"]), ("not reachable", "no card"))
        self.assertEqual("no code", tool.judge(self.line(), {"payload": "x"}, "port")["verdict"])
        signed = tool.judge(self.line(reached=True, geometry={"why": "no white card is drawn on the panel"},
                                      sign={"screens": [{"template": "transaction"}, {"template": "menu"}]}),
                            {"kind": "signed_psbt"}, "port")
        self.assertEqual((signed["verdict"], signed["detail"]), ("no code", "no white card is drawn on the panel; after the confirmation the console named transaction, menu and no screen with a code"))

    def test_bytes_that_are_not_text(self) -> None:
        raw = {"reached": True, "decoded": {"zxing": {"found": [{"text": "\x00" * 16, "hex": "00" * 16}]}}}
        self.assertEqual("equal", tool.judge(raw, {"kind": "mnemonic", "hex": "00" * 16}, "oracle")["verdict"])
        self.assertEqual("different", tool.judge(raw, {"kind": "mnemonic", "hex": "00" * 15 + "01"}, "oracle")["verdict"])

    def test_a_key_the_device_made_is_judged_by_its_own_side(self) -> None:
        want = {"kind": "xpub", "payload": "[aaaa]", "oracle_payload": "[bbbb]"}
        self.assertEqual("equal", tool.judge(self.line("[bbbb]"), want, "oracle")["verdict"])
        self.assertEqual("different", tool.judge(self.line("[bbbb]"), want, "port")["verdict"])

    def test_a_signed_psbt_against_what_the_side_signed(self) -> None:
        base = {"kind": "signed_psbt"}
        compared = {"format": "text", "compared": True, "every_part_read": True, "same_bytes": True, "core_finalizes": True}
        # the port: the answer of the console; the oracle: the file on the card. Same verdicts
        for side in ("port", "oracle"):
            same = self.line("cHNi", sign={"answer": "cHNi"}, against=compared)
            self.assertEqual("equal", tool.judge(same, base, side)["verdict"], side)
            other = self.line("cHNi", sign={"answer": "cHNj"}, against={**compared, "same_bytes": False})
            self.assertEqual("different", tool.judge(other, base, side)["verdict"], side)
        ur = self.line("UR:BYTES/x", "UR:BYTES/y", against={"format": "UR", "compared": False, "why": "a UR is not put together here"})
        self.assertEqual("not decoded", tool.judge(ur, base, "oracle")["verdict"])
        one_ur = self.line("UR:BYTES/x", against={"format": "UR", "compared": False, "why": "a UR is not put together here"})
        self.assertEqual("not decoded", tool.judge(one_ur, base, "oracle")["verdict"])
        parts = self.line("p1of2 a", "p2of2 b", against={"format": "text", "compared": False, "every_part_read": False, "why": ""})
        self.assertEqual("not decoded", tool.judge(parts, base, "oracle")["verdict"])
        none = self.line("cHNi", against={"format": None, "compared": False, "why": "nothing was read"})
        self.assertEqual("no expectation", tool.judge(none, base, "port")["verdict"])

    def test_against_a_signed_psbt(self) -> None:
        def read(*texts):
            return {"decoded": {"zxing": {"found": [{"text": text} for text in texts]}, "zbar": {"found": []}}}

        # whole, in base64: the same text
        whole = tool.against_signed(read("cHNidP8="), "cHNidP8=", {"complete": True})
        self.assertEqual((whole["compared"], whole["same_bytes"], whole["core_finalizes"]), (True, True, True))
        # the card holds the PSBT as the request gave it: the bytes themselves
        self.assertTrue(tool.against_signed(read("cHNidP8="), "psbt\u00ff", None)["same_bytes"])
        self.assertFalse(tool.against_signed(read("cHNidP8="), "cHNieP8=", None)["same_bytes"])
        # in parts that name themselves: put together where every part was read
        parts = {"frames": [read("p1of2 cHNi"), read("p2of2 dP8=")], "rejoined": {"parts": 2, "joined": "cHNidP8="}}
        self.assertTrue(tool.against_signed(parts, "cHNidP8=", {"complete": True})["same_bytes"])
        short = {"frames": [read("p1of2 cHNi")], "rejoined": {"parts_read": [1], "parts": 2}}
        self.assertFalse(tool.against_signed(short, "cHNidP8=", {"complete": True})["compared"])
        self.assertEqual("UR", tool.against_signed(read("UR:BYTES/x"), "x", None)["format"])
        self.assertEqual("nothing was read", tool.against_signed(read(), "x", None)["why"])

    def test_words_that_cannot_be_settled(self) -> None:
        line = {"reached": True}
        with tempfile.TemporaryDirectory() as directory:
            picture = Path(directory) / "panel.png"
            picture.touch()
            tool.settle(line, "generated", picture, Path(directory) / "parted.png", "73c5da0a")
        self.assertEqual({}, line.get("found", {}))
        # an empty file is no picture: the reader's error is the one written down
        self.assertTrue(line["words_unsettled"].startswith("UnidentifiedImageError:"), line["words_unsettled"])
        seen = self.line("tpub")
        seen["words_unsettled"] = line["words_unsettled"]
        self.assertIn("could not be settled", tool.judge(seen, {"kind": "xpub", "payload": None, "port_why": "not read"}, "port")["detail"])
        # a side without words of its own is not judged against the other side's words
        want = {"kind": "xpub", "payload": "[port]", "oracle_payload": None}
        self.assertEqual("no expectation", tool.judge(self.line("[port]"), want, "oracle")["verdict"])

    def test_no_expectation(self) -> None:
        self.assertEqual("no expectation", tool.judge(self.line("x"), None, "port")["verdict"])
        self.assertEqual("no expectation", tool.judge(self.line("x"), {"kind": "x", "payload": None}, "port")["verdict"])

class TheFrames(unittest.TestCase):
    def test_the_verdicts_of_the_atlas_are_the_tool_s(self) -> None:
        if not (EVIDENCE / "atlas.json").exists():
            self.skipTest("the evidence of the unit is not in this checkout")
        atlas = json.loads((EVIDENCE / "atlas.json").read_text())
        for m in atlas["moments"]:
            for side in ("port", "oracle"):
                self.assertEqual(m[f"{side}_verdict"], tool.judge(m.get(side), m.get("expectation"), side), f"{m['name']}: {side}")

    def test_the_parts_of_the_simple_animation_are_joined_in_their_order(self) -> None:
        readings = [{"decoded": {"zxing": {"found": [{"text": "p2of3 bb"}]}, "zbar": {"found": []}}},
                    {"decoded": {"zxing": {"found": [{"text": "p1of3 aa"}]}, "zbar": {"found": []}}},
                    {"decoded": {"zxing": {"found": [{"text": "p3of3 cc"}]}, "zbar": {"found": []}}}]
        oracle = object.__new__(tool.Oracle)
        joined = oracle.rejoin(readings)
        self.assertEqual((joined["parts"], joined["joined"]), (3, "aabbcc"))
        short = oracle.rejoin(readings[:2])
        self.assertEqual((short["parts_read"], "joined" in short), ([1, 2], False))
        self.assertIsNone(oracle.rejoin([{"decoded": {"zxing": {"found": [{"text": "UR:BYTES/x"}]}, "zbar": {"found": []}}}]))

class TheTable(unittest.TestCase):
    def test_a_row_says_what_each_side_shows(self) -> None:
        port = {"reached": True, "decoded": {"zxing": {"found": [{"text": "tpub"}]}, "zbar": {"found": [{"text": "tpub"}]}, "agree": "agree"}, "geometry": {}}
        oracle = {"reached": False, "why": "Liquid only"}
        atlas = {"moments": [{"name": "m", "port": port, "oracle": oracle, "expectation": {"payload": "tpub"},
                              "port_verdict": {"verdict": "equal"}, "oracle_verdict": {"verdict": "not reached"}}]}
        row = tool.table(atlas).splitlines()[-1]
        self.assertIn("| `m` | `tpub` (4) | not reached | `tpub` (4) | equal | not reached | agree; — |", row)
        self.assertIn("**no code**", tool.shown({"reached": True, "decoded": {"zxing": {"found": []}, "zbar": {"found": []}}}))

@unittest.skipUnless(ZBAR, "zbarimg is not installed")
class TheEvidence(unittest.TestCase):
    def setUp(self) -> None:
        if not (EVIDENCE / "atlas.json").exists():
            self.skipTest("the evidence of the unit is not in this checkout")

    def test_the_pictures_say_what_the_atlas_says(self) -> None:
        from PIL import Image

        atlas = json.loads((EVIDENCE / "atlas.json").read_text())
        self.assertGreaterEqual(len(atlas["moments"]), 20)
        seen = 0
        for m in atlas["moments"]:
            for side in ("port", "oracle"):
                line = m.get(side)
                if not line or not line.get("reached"):
                    continue
                path = EVIDENCE / line["png"]["file"]
                self.assertTrue(path.exists(), f"{path.name} is named by the atlas and is not there")
                # every picture kept for the moment: the first, and the first of every other
                # payload of an animation
                readings = [line] + [frame for frame in line.get("frames") or [] if frame.get("png")]
                for reading in readings:
                    path = EVIDENCE / reading["png"]["file"]
                    self.assertTrue(path.exists(), f"{path.name} is named by the atlas and is not there")
                    decoded = tool.decode(Image.open(path).convert("RGB"), path)
                    self.assertEqual(reading["decoded"]["agree"], decoded["agree"], f"{path.name}: the decoders disagree with the atlas")
                    self.assertEqual([s["text"] for s in reading["decoded"]["zxing"]["found"]],
                                     [s["text"] for s in decoded["zxing"]["found"]], path.name)
                    seen += 1
        self.assertGreater(seen, 30)

    def test_the_code_of_the_single_key_is_the_vector_s_key(self) -> None:
        from PIL import Image

        path = EVIDENCE / "port-xpub.single.png"
        image = Image.open(path).convert("RGB")
        decoded = tool.decode(image, path)
        self.assertEqual("agree", decoded["agree"])
        self.assertEqual([journey.TEST_XPUB], [s["text"] for s in decoded["zxing"]["found"]])
        # 111 bytes need version 7 (45 modules) in level M with mask 0, as the encoder of the port says
        first = decoded["zxing"]["found"][0]
        self.assertEqual((first["version"], first["ec_level"], first["mask"]), ("7", "M", 0))
        seen = tool.measure(image, tool.qr_box("xpub"), decoded)
        self.assertEqual((seen["card"], seen["modules_a_side"], seen["module_px"]), ([80, 80, 400, 400], 45, 6.0))
        # the quiet zone of the layout is four modules, and the card is centred in the 320 px box
        self.assertEqual(seen["margin_px"], {"left": 25, "top": 25, "right": 25, "bottom": 25})

    def test_the_crop_of_the_card_is_read_too(self) -> None:
        from PIL import Image

        path = EVIDENCE / "port-address.0-card.png"
        crop = Image.open(path).convert("RGB")
        self.assertEqual(crop.size, (350, 350))
        decoded = tool.decode(crop, path)
        self.assertEqual("agree", decoded["agree"])
        self.assertEqual(["bitcoin:" + journey.TEST_ADDRESS], [s["text"] for s in decoded["zxing"]["found"]])
        # where no card is drawn, no crop is kept
        atlas = json.loads((EVIDENCE / "atlas.json").read_text())
        blank = [m["name"] for m in atlas["moments"] if (m.get("port") or {}).get("reached") and not (m["port"].get("geometry") or {}).get("card")]
        for name in blank:
            self.assertFalse((EVIDENCE / f"port-{name}-card.png").exists(), name)
        self.assertGreaterEqual(len(blank), 11)

@unittest.skipUnless(EMBIT_PYTHON and Path(EMBIT_PYTHON).exists(), "SPECTER_QR_EMBIT_PYTHON: no Python with the legacy's embit")
class TheExpectations(unittest.TestCase):
    def test_made_again_with_the_legacy_s_embit(self) -> None:
        embit_src = os.environ.get("SPECTER_QR_EMBIT_SRC")
        # the moment of a key the device made is left out: its words differ at every run
        request = {"moments": [{"name": m["name"], "expect": m["expect"]} for m in tool.moments()
                               if m["expect"] and m["name"] != "xpub.generated"],
                   "words": {"test12": journey.TEST_WORDS, "words24": journey.WORDS_24}, "embit_src": embit_src, "legacy_root": None}
        done = subprocess.run([EMBIT_PYTHON, str(HERE / "qr_expectations.py")], input=json.dumps(request), capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr[-2000:])
        made = json.loads(done.stdout)["moments"]
        committed = json.loads((EVIDENCE / "expectations.json").read_text())["moments"]
        for name, expectation in made.items():
            if name == "xpub.generated":
                continue  # the words of a key the device made differ at every run
            self.assertEqual({k: v for k, v in committed[name].items() if k != "from"},
                             {k: v for k, v in expectation.items() if k != "from"}, name)

if __name__ == "__main__":
    unittest.main()
