#!/usr/bin/env python3
"""What the harness waits for instead of sleeping: the end of a simulator, and its ports.

  .venv/bin/python tools/test_harness_waits.py

No simulator is needed: the processes are children of the test, and the ports are fakes.
"""
from __future__ import annotations

import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness import legacy_sim, rust_sim  # noqa: E402

NO_SUCH_PID = 4194303  # above every pid of Linux, so that a signal to it is refused and caught


class StopWaitsForTheEnd(unittest.TestCase):
    def simulator_with(self, *command: str) -> legacy_sim.LegacySim:
        sim = legacy_sim.LegacySim()
        sim.proc = subprocess.Popen(command, start_new_session=True)
        self.addCleanup(sim.proc.kill)
        return sim

    def test_one_that_ends_on_its_own_is_not_waited_for(self):
        sim = self.simulator_with("sleep", "0.05")
        time.sleep(0.08)
        began = time.monotonic()
        sim.stop()
        self.assertLess(time.monotonic() - began, 0.25)
        self.assertIsNotNone(sim.proc.poll())

    def test_one_that_does_not_end_gets_the_time_it_always_got_and_is_killed(self):
        sim = self.simulator_with("sleep", "5")
        began = time.monotonic()
        sim.stop()
        self.assertLess(time.monotonic() - began, 0.9)
        self.assertIsNotNone(sim.proc.poll())

    def test_stop_asks_the_process_every_five_milliseconds(self):
        sim = legacy_sim.LegacySim()
        sim.proc = mock.Mock(pid=NO_SUCH_PID)
        sim.proc.poll.side_effect = [None, None, 0]
        with mock.patch.object(legacy_sim.time, "sleep") as sleep:
            sim.stop()
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.005, 0.005])
        sim.proc.wait.assert_called_once_with(timeout=5)


class APortIsAskedOften(unittest.TestCase):
    def refused_twice_then_open(self, sim, module):
        sim.proc = mock.Mock(pid=NO_SUCH_PID)
        sim.proc.poll.return_value = None
        answers = [OSError("refused"), OSError("refused"), mock.MagicMock()]
        with mock.patch.object(module.time, "sleep") as sleep, \
                mock.patch.object(module.socket, "create_connection", side_effect=answers) as connect:
            sim._wait_port(1)
        self.assertEqual(connect.call_count, 3)
        return [call.args[0] for call in sleep.call_args_list]

    def test_the_legacy_simulator_every_ten_milliseconds(self):
        self.assertEqual(self.refused_twice_then_open(legacy_sim.LegacySim(), legacy_sim), [0.01, 0.01])

    def test_the_rust_simulator_every_five(self):
        self.assertEqual(self.refused_twice_then_open(rust_sim.RustSim(), rust_sim), [0.005, 0.005])


if __name__ == "__main__":
    unittest.main()
