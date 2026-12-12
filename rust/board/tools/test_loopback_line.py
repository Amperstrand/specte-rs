#!/usr/bin/env python3
"""What the loopback says of its console, and the fact it rests on.

  .venv/bin/python rust/board/tools/test_loopback_line.py

`!identity` says `"console": "sync"`. That is what `tools/run_stories.py --pacing events` asks
of a device before it judges a step on what the console said for it: a line is answered whole,
every screen of it and its acknowledgement, before the next line is read. So nothing a step is
judged on comes after the acknowledgement that ends the step, and a run waits for nothing.

The example is started for each test (`SPECTE_LOOPBACK` names one built for the host; without
it the example is built here, as `test_sdcard.py` does).
"""

from __future__ import annotations

import itertools
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from console import ANSWER_OF, LoopbackPort, event_of  # noqa: E402

# the time a read waits for a line before it says that none came: a synchronous console has
# written its answer, line after line, before the question after it is read
QUIET = 0.2


class TheConsoleIsSynchronous(unittest.TestCase):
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

    def opened(self) -> LoopbackPort:
        """A loopback read up to its first screen."""
        port = LoopbackPort("regtest", quiet_seconds=QUIET)
        self.addCleanup(port.close)
        first = None
        while first is None or first.get("event") != "screen":
            raw = port.readline()
            self.assertIsNotNone(raw, "the loopback said nothing of its first screen")
            first = event_of(raw) or first
        return port

    def answer(self, port: LoopbackPort, line: str) -> list[dict]:
        """The events that answer a line, up to the one that ends the answer."""
        port.send(line)
        want = ANSWER_OF.get(line.split(" ", 1)[0])
        said = []
        while True:
            raw = port.readline()
            self.assertIsNotNone(raw, f"the answer to {line} did not come")
            event = event_of(raw)
            if event is not None:
                said.append(event)
                if event.get("event") == "ack" or event.get("event") == want:
                    return said

    def test_the_identity_says_so(self) -> None:
        port = self.opened()
        self.assertEqual(self.answer(port, "!identity")[-1]["console"], "sync")

    def test_nothing_comes_after_the_answer_to_a_line(self) -> None:
        lines = ['{"cmd":"pin","value":"1234"}', '{"cmd":"pin","value":"1234"}', '{"cmd":"click","text":"Device settings"}',
                 '{"cmd":"screen"}', '{"cmd":"host","request":"fingerprint"}', "!status", "!fb"]
        port = self.opened()
        for line in lines:
            with self.subTest(line=line):
                self.answer(port, line)
                self.assertIsNone(port.readline(), "something came after the answer was over")

    def test_a_line_is_answered_whole_before_the_next_one_is_read(self) -> None:
        """Two lines written one after the other, before a word of the answer is read: the screen
        of the second comes after the acknowledgement of the first, so what was said for a command
        is found before the acknowledgement that ends it."""
        port = self.opened()
        port.send('{"cmd":"screen"}')
        port.send('{"cmd":"pin","value":"1234"}')
        said = [event_of(raw) for raw in itertools.takewhile(lambda raw: raw is not None, iter(port.readline, None))]
        self.assertEqual([(event["event"], event.get("cmd"), event.get("seq")) for event in said],
                         [("screen", None, 2), ("ack", "screen", 2), ("screen", None, 3), ("ack", "pin", 3)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
