#!/usr/bin/env python3
"""The Robot library of the trusted reader, where no device is needed: what it keeps of a run.

Run: `.venv/bin/python rust/board/tools/test_trusted_reader_library.py -v`
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import trusted_reader as tr  # noqa: E402


class TheLogsOfARun(unittest.TestCase):
    """The simulator of a run writes its log while the relay to it starts: that log stands."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="trusted-reader-lib-")
        self.addCleanup(tmp.cleanup)
        self.library = tr.TrustedReaderLibrary(out=tmp.name)
        self.addCleanup(self.library.stop_everything)
        tool = Path(tmp.name) / "tool"   # satochip-tool, as the relay is asked of it
        tool.write_text("#!/bin/bash\necho serving\nexec sleep 120\n")
        tool.chmod(0o755)
        patcher = mock.patch.object(tr, "TOOL", str(tool))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_log_of_the_simulator_stands_while_the_relay_starts(self) -> None:
        log = self.library.out / "simulator.log"
        with log.open("a") as simulator:   # the JVM of this run holds the file open
            simulator.write("the applet is installed\n")
            simulator.flush()
            self.library._serve(["--sim", "127.0.0.1:1"])
            self.assertTrue(log.exists(), "the log of the running simulator was removed")
            simulator.write("an APDU failed\n")   # said after the relay started
            simulator.flush()
        kept = log.read_text()
        self.assertIn("the applet is installed", kept)
        self.assertIn("an APDU failed", kept, "what the simulator said once the relay served is lost")
        self.assertIn("serving", (self.library.out / "relay.log").read_text())

    def test_the_log_of_the_simulator_is_cleared_before_its_jvm_starts(self) -> None:
        log = self.library.out / "simulator.log"
        log.write_text("a line of an earlier run\n")
        given: dict = {}

        def popen(args, **kwargs):
            given["log at the start of the JVM"] = log.read_text()
            return mock.Mock(poll=mock.Mock(return_value=None))

        with mock.patch.object(tr.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(tr, "_listening", return_value=True), \
                mock.patch.object(tr.TrustedReaderLibrary, "_serve"), \
                mock.patch.object(tr.TrustedReaderLibrary, "_tool", return_value=""), \
                mock.patch.object(tr.TrustedReaderLibrary, "card_status", return_value=""):
            self.library.start_simulator_card("0.14-0.2")
        self.assertEqual(given.get("log at the start of the JVM"), "", "a line of an earlier run is in the log of this one")


if __name__ == "__main__":
    unittest.main()
