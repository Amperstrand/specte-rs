#!/usr/bin/env python3
"""Tests for what proves a story in tools/gen_port_map.py.

  .venv/bin/python -m unittest -v tools/test_gen_port_map.py
  .venv/bin/python tools/test_gen_port_map.py

The outputs under build/ are small files written for the test: a story proves a row when it
passed on the spec model, on the loopback and on legacy_sim, and rust_sim proves nothing.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_port_map  # noqa: E402


def robot(passing: list[str]) -> str:
    """The output.xml of a Robot run: every test named passes, the others are not there."""
    rows = "".join(f'<test name="{name}"><status status="PASS"></status></test>' for name in passing)
    return f"<robot>{rows}</robot>"


def loopback(verdicts: dict[str, str]) -> str:
    """The result.json of the step `Loopback:`: the verdict of the loopback for each story."""
    return json.dumps({"exit_code": 0, "stories": {sid: {"loopback": v} for sid, v in verdicts.items()}})


class GateResultsTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def gate_run(self, *, loopback_result: str | None = "on") -> dict[str, set[str]] | None:
        self.write("build/robot-spec/output.xml", robot(["a", "b", "c", "d"]))
        self.write("build/robot-rust/output.xml", robot(["a", "b", "c", "d"]))
        self.write("build/robot-legacy/output.xml", robot(["a", "b", "d"]))
        if loopback_result is not None:
            self.write("build/loopback-shadow/result.json",
                       loopback({"a": "pass", "b": "fail", "c": "pass", "d": "skip"}))
        with mock.patch.object(gen_port_map, "ROOT", self.root):
            return gen_port_map.gate_results()

    def test_a_story_passes_on_the_executors_it_passed_on(self) -> None:
        per = self.gate_run()
        self.assertEqual(per, {"a": {"spec", "loopback", "legacy_sim"}, "b": {"spec", "legacy_sim"},
                               "c": {"spec", "loopback"}, "d": {"spec", "legacy_sim"}})

    def test_rust_sim_proves_nothing(self) -> None:
        per = self.gate_run()
        self.assertTrue(all("rust_sim" not in ex for ex in per.values()))

    def test_without_the_result_of_the_loopback_nothing_is_proven(self) -> None:
        self.assertIsNone(self.gate_run(loopback_result=None))

    def test_without_a_robot_output_nothing_is_proven(self) -> None:
        self.gate_run()
        (self.root / "build/robot-legacy/output.xml").unlink()
        with mock.patch.object(gen_port_map, "ROOT", self.root):
            self.assertIsNone(gen_port_map.gate_results())


if __name__ == "__main__":
    unittest.main()
