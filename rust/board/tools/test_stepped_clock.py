#!/usr/bin/env python3
"""A clock a line steps on the loopback: the frame of an animated code, read on demand.

  .venv/bin/python rust/board/tools/test_stepped_clock.py

The loopback started with `--clock=step` has a clock that stands still until a `tick` line
steps it (`Session::tick`; #299, carried onto the camera host of #296). So the frame of an
animated code is read on demand, `tick` then `!fb`, where the clock that runs on has the panel
move on between two reads.

The device is driven through its console alone, and what it shows is judged from the pixels
of the panel, read back with `!fb` and decoded by `zbarimg` where it is installed: nothing
here asks the model what it holds.

1. `!identity` says `"clock": "step"`.
2. The test mnemonic is recovered, and the PSBT of `fixtures/seven-payment.psbt.base64`
   (made by `rust/board/device/tests/qr_io.rs`: one input, seventeen outputs, so that its
   signature is a code in parts) comes in as a code of Text on the `qr` line. Confirm signs it
   with the real wallet, and the signed transaction is the code on the panel.
3. Read twice without a tick, the panel is the same bytes. Each `tick` of 500 ms is another
   part of the code, as its acknowledgement says and as the code on the panel says; after the
   last part the first is back, pixel for pixel.
4. A loopback whose clock runs on (`!identity` says `"clock": "wall"`) refuses `tick`, and the
   sequence does not move.

The words are the test mnemonic of the stories: never a real key. The example is started for
each test (`SPECTE_LOOPBACK` names one built for the host; without it the example is built
here, as `test_loopback_line.py` does).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
from console import LoopbackPort, event_of  # noqa: E402
from fb import decode as decode_frame, framebuffer, to_image  # noqa: E402

# the time a read waits for a line before it says that none came: a synchronous console has
# written its answer, line after line, before the question after it is read
QUIET = 0.2
# the PSBT of the journey, made by rust/board/device/tests/qr_io.rs, never by hand
FIXTURE = HERE / "fixtures" / "seven-payment.psbt.base64"
MADE = "SPECTE_FIXTURES=rust/board/tools/fixtures cargo host-test --test qr_io"
# how many characters of the code a part of Text carries
PART = 140
# the reader of the code on the panel: an independent one; said where it is not installed
ZBAR = shutil.which("zbarimg")


class AClockALineSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.built = os.environ.get("SPECTE_LOOPBACK")
        if cls.built is None:
            from loopback_console import build_loopback

            os.environ["SPECTE_LOOPBACK"] = build_loopback()[0]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.built is None:
            del os.environ["SPECTE_LOOPBACK"]

    def device(self, stepped: bool) -> journey.Device:
        """A loopback up to its first screen, its console log under a folder of the run. Where
        `SPECTE_STEPPED_OUT` names a folder, the folder is that one and it is kept: the
        pictures of the run are the evidence of an experiment."""
        port = LoopbackPort("regtest", quiet_seconds=QUIET, more=["--clock=step"] if stepped else [])
        kept = os.environ.get("SPECTE_STEPPED_OUT")
        out = Path(kept) if kept else Path(tempfile.mkdtemp(prefix="stepped-clock-"))
        out.mkdir(parents=True, exist_ok=True)
        if not kept:
            self.addCleanup(shutil.rmtree, out, True)
        device = journey.Device(port, out)

        def end() -> None:
            device.log.close()
            port.close()
            port.child.stdout.close()  # the pipe the device wrote to: closed here, or it warns

        self.addCleanup(end)
        while device.screen is None:
            raw = port.readline()
            self.assertIsNotNone(raw, "the loopback said nothing of its first screen")
            event = event_of(raw)
            if event is not None and event.get("event") == "screen":
                device.screen = event
        return device

    def signed_on_the_panel(self, device: journey.Device) -> int:
        """The key of the test mnemonic recovered, and the PSBT of the fixture signed: a code
        that came in by the camera leaves as the code on the panel. Said: how many parts came
        in."""
        journey.unlock_with(device, journey.TEST_WORDS)
        device.command(json.dumps({"cmd": "click", "text": "Scan QR code"}))
        self.assertEqual(device.screen.get("template"), "progress", device.screen)
        text = FIXTURE.read_text(encoding="utf-8").strip()
        base64.b64decode(text, validate=True)
        chunks = [text[at:at + PART] for at in range(0, len(text), PART)]
        total = len(chunks)
        self.assertGreater(total, 2, "the fixture is a code in parts")
        for at, chunk in enumerate(chunks):
            _, ack = device.ask(json.dumps({"cmd": "qr", "frame": f"p{at + 1}of{total} {chunk}"}))
            self.assertTrue(ack["ok"], ack)
            if at + 1 < total:
                self.assertEqual((ack.get("part"), ack.get("of")), (at + 1, total), ack)
            else:
                self.assertTrue(ack.get("complete"), ack)
        self.assertEqual(device.screen.get("template"), "transaction", device.screen)
        device.command(json.dumps({"cmd": "click", "text": "Confirm"}))
        self.assertEqual(
            (device.screen.get("template"), device.screen.get("title")),
            ("qr_alert", "Transaction is signed!"),
            device.screen,
        )
        return total

    def test_the_frame_of_an_animated_code_is_read_on_demand(self) -> None:
        if not FIXTURE.is_file():
            self.skipTest(f"{FIXTURE.name} is not made: {MADE}")
        device = self.device(stepped=True)
        identity = device.control("!identity")
        self.assertEqual(identity.get("clock"), "step", identity)
        came_in = self.signed_on_the_panel(device)

        frames: list[bytes] = []  # the panel, read after each step
        parts: list[int] = []  # the part of the code it showed then
        read: list[str | None] = []  # what the reader of the panel made of it

        def shot(part: int) -> bytes:
            header, dump, _ = framebuffer(device.port)
            frame = decode_frame(header, dump)
            picture = device.out / f"panel-{len(frames):02d}.png"
            to_image(header, frame).save(picture)
            frames.append(frame)
            parts.append(part)
            read.append(None if ZBAR is None else subprocess.run(
                [ZBAR, "--raw", "-q", str(picture)], capture_output=True, text=True).stdout.strip())
            return frame

        # the clock stands still: read again, the panel is the same
        first = shot(1)
        self.assertEqual(shot(1), first, "read twice without a tick, the panel changed")

        def tick() -> dict:
            _, ack = device.ask(json.dumps({"cmd": "tick", "ms": 500}))
            self.assertTrue(ack["ok"], ack)
            return ack

        # each tick is the next part of the code, as its acknowledgement says
        ack = tick()
        total = ack["of"]
        self.assertGreater(total, 1, ack)
        self.assertEqual(ack["part"], 2, ack)
        shot(2)
        for part in range(3, total + 1):
            self.assertEqual(tick()["part"], part)
            shot(part)
        # after the last part the first is back, pixel for pixel
        self.assertEqual(tick()["part"], 1, ack)
        self.assertEqual(shot(1), first, "the code does not start over where it began")

        # every part is a picture of its own, and the panel said the part of each
        one_turn = frames[1:1 + total]
        self.assertEqual(len(set(one_turn)), total, "two parts of the code drew the same panel")
        self.assertEqual(parts[1:1 + total], list(range(1, total + 1)))
        if ZBAR is None:
            print("zbarimg is not installed: the code on the panel was not read", file=sys.stderr)
            return
        said = read[1:1 + total]
        self.assertEqual([None if s is None else s.split(" ", 1)[0] for s in said],
                         [f"p{part}of{total}" for part in range(1, total + 1)], said)
        # the parts read from the panel are the signed transaction
        payload = "".join(s.split(" ", 1)[1] for s in said).encode("ascii")
        signed = base64.b64decode(payload, validate=True)
        self.assertTrue(signed.startswith(b"psbt\xff"), "not a PSBT")
        # what was measured, for the evidence of an experiment where the run is kept
        record = {
            "loopback": identity,
            "came_in": {"form": "text", "parts": came_in},
            "code_of_the_signed_transaction": {
                "form": "text",
                "parts": total,
                "frames_distinct": len(set(one_turn)),
                "read_by": "zbarimg" if ZBAR else None,
                "said": said,
                "signed_psbt_sha256": hashlib.sha256(signed).hexdigest(),
            },
            "ticks": [{"ms": 500, "part": part} for part in (2, *range(3, total + 1), 1)],
        }
        if os.environ.get("SPECTE_STEPPED_OUT"):
            (device.out / "result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    def test_a_loopback_whose_clock_runs_on_refuses_a_tick(self) -> None:
        device = self.device(stepped=False)
        identity = device.control("!identity")
        self.assertEqual(identity.get("clock"), "wall", identity)
        _, before = device.ask(json.dumps({"cmd": "screen"}))
        self.assertTrue(before["ok"], before)
        _, refused = device.ask(json.dumps({"cmd": "tick", "ms": 500}))
        self.assertFalse(refused["ok"], refused)
        self.assertIn("not one a line steps", refused.get("error", ""), refused)
        self.assertEqual(refused["seq"], before["seq"], "a tick refused moves nothing")
        for line in ({"cmd": "tick", "ms": 0}, {"cmd": "tick"}):
            _, refused = device.ask(json.dumps(line))
            self.assertFalse(refused["ok"], refused)
            self.assertIn("above zero", refused.get("error", ""), refused)


if __name__ == "__main__":
    unittest.main(verbosity=2)
