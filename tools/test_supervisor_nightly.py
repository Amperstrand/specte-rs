#!/usr/bin/env python3
"""Unit tests for the nightly check in tools/supervisor.py (spec + loopback + the slow tests
of the tools, no rust_sim).

  .venv/bin/python -m unittest -v tools/test_supervisor_nightly.py
  .venv/bin/python tools/test_supervisor_nightly.py

Every subprocess is replaced with a mock: nothing starts a simulator, a loopback, cargo or gate.sh.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import supervisor as sup  # noqa: E402

GATE_PASS = "109 tests, 109 passed, 0 failed\n== gate result: PASS\n"
GATE_FAIL = "GATE FAILED: robot spec (109 tests, 108 passed, 1 failed)\n== gate result: FAIL\n"
NIGHTLY_SPEC_PASS = "Nightly :: Recorded Edges\n60 tests, 60 passed, 0 failed\n"
NIGHTLY_LOOPBACK_PASS = (
    "compared with: none (--no-gate)\n"
    "file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs\n"
    "-----------------------------------------------------------------------------------------------\n"
    "recorded_edges.json           59       59       0       0        0      0      0      0     8.0\n"
    "research.json                  1        1       0       0        0      0      0      0     0.4\n"
    "-----------------------------------------------------------------------------------------------\n"
    "TOTAL                         60       60       0       0        0      0      0      0     8.4\n"
    "total 8.4 s, exit 0\n"
)
NIGHTLY_LOOPBACK_FAIL = (
    "compared with: none (--no-gate)\n"
    "file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs\n"
    "-----------------------------------------------------------------------------------------------\n"
    "recorded_edges.json           59       58       0       1        0      0      0      0     8.0\n"
    "research.json                  1        1       0       0        0      0      0      0     0.4\n"
    "-----------------------------------------------------------------------------------------------\n"
    "TOTAL                         60       59       0       1        0      0      0      0     8.4\n"
    "; failed: edge.001: step 2 failed\n"
    "total 8.4 s, exit 1\n"
)
NIGHTLY_LOOPBACK_SKIP = (
    "compared with: none (--no-gate)\n"
    "file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs\n"
    "-----------------------------------------------------------------------------------------------\n"
    "TOTAL                         60       59       1       0        0      0      0      0     8.4\n"
)


NIGHTLY_TOOLS_PASS = "test_a (__main__.A.test_a) ... ok\n\n----------------------------------------------------------------------\nRan 20 tests in 2.0s\n\nOK\n"


def done(stdout: str = "", returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def is_a_tool_of_the_nightly(cmd: list[str]) -> bool:
    """A file of NIGHTLY_TOOLS, run alone and verbose, as _nightly_tools asks for it."""
    return len(cmd) == 3 and cmd[0] == ".venv/bin/python" and cmd[1] in sup.NIGHTLY_TOOLS and cmd[2] == "-v"


class NightlyGateTests(unittest.TestCase):
    def test_gate_runs_spec_and_loopback_nightly_and_never_rust_sim(self) -> None:
        calls: list[list[str]] = []
        envs: list[dict | None] = []

        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            calls.append(cmd)
            envs.append(env)
            if cmd == ["tools/gate.sh"]:
                return done(GATE_PASS, 0)
            if ".venv/bin/robot" in cmd:
                return done(NIGHTLY_SPEC_PASS, 0)
            if "rust/board/tools/sdcard.py" in cmd:
                return done("", 0)
            if "rust/board/tools/loopback_shadow.py" in cmd:
                return done(NIGHTLY_LOOPBACK_PASS, 0)
            if is_a_tool_of_the_nightly(cmd):
                return done(NIGHTLY_TOOLS_PASS, 0)
            raise AssertionError(f"unexpected command: {cmd}")

        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            lb = wt / "loopback"
            with mock.patch.object(sup, "sh", fake_sh), \
                    mock.patch.object(sup, "loopback_binary", return_value=lb), \
                    mock.patch.dict(os.environ, {}, clear=True):
                ok, summary, fails = sup.gate(wt)

        self.assertTrue(ok)
        self.assertEqual(fails, [])
        self.assertEqual(len(calls), 4 + len(sup.NIGHTLY_TOOLS))
        self.assertEqual(calls[0], ["tools/gate.sh"])
        self.assertEqual(calls[1], [
            ".venv/bin/robot", "--pythonpath", "python", "--log", "NONE", "--report", "NONE",
            "--outputdir", "build/robot-nightly-spec", "--variable", "SPECTER_TARGET:spec",
            "tests/robot/nightly",
        ])
        self.assertEqual(calls[2], [
            ".venv/bin/python", "rust/board/tools/sdcard.py", "make", "build/loopback-nightly/sd.img", "--size", "8",
        ])
        self.assertEqual(calls[3], [
            "tools/netns-exec", ".venv/bin/python", "rust/board/tools/loopback_shadow.py",
            "--loopback", str(lb), "--sd", "build/loopback-nightly/sd.img", "--no-gate",
            "--stories", "spec/stories/recorded_edges.json", "spec/stories/research.json",
            "--shards", "4", "--pacing", "events", "--out", "build/loopback-nightly",
        ])
        # the slow tests of the tools (#342): the list, each alone, with the loopback the gate built
        self.assertEqual(calls[4:], [[".venv/bin/python", name, "-v"] for name in sup.NIGHTLY_TOOLS])
        for env in envs[4:]:
            self.assertEqual(env["SPECTE_LOOPBACK"], str(lb))
            self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertIn("nightly spec: 60 tests, 60 passed, 0 failed", summary)
        self.assertIn("nightly loopback: 60 tests, 60 passed, 0 failed", summary)
        self.assertIn(f"nightly tools: {len(sup.NIGHTLY_TOOLS)} files, "
                      f"{20 * len(sup.NIGHTLY_TOOLS)} tests, {20 * len(sup.NIGHTLY_TOOLS)} passed", summary)
        all_args = " ".join(arg for cmd in calls for arg in cmd)
        self.assertNotIn("rust_sim", all_args)
        self.assertNotIn("specte-sim", all_args)

    def test_nightly_tools_are_the_slow_list_of_the_tools(self) -> None:
        """The nightly list and the list of the gate (tools/gate.sh) name files that exist, and no
        file twice: a test of the tools is the gate's or the nightly's (#342)."""
        repo = Path(__file__).resolve().parents[1]
        for name in sup.NIGHTLY_TOOLS:
            self.assertTrue((repo / name).is_file(), name)
            self.assertRegex(name, r"(^|/)test_[a-z_0-9]+\.py$")
        gate = (repo / "tools" / "gate.sh").read_text(encoding="utf-8")
        fast = re.findall(r'^\s+"((?:tools|rust/board/tools)/test_[a-z_0-9]+\.(?:py|sh))', gate, re.M)
        self.assertTrue(fast, "the gate names no list of the tests of the tools")
        self.assertEqual(sorted(set(fast) & set(sup.NIGHTLY_TOOLS)), [])
        for name in fast:
            self.assertTrue((repo / name).is_file(), name)

    def test_nightly_tools_refuse_false_greens_and_timeouts(self) -> None:
        # (label, what the first file of the list answers, what the summary says of it, the count
        # of the files that ran clean of the three: a file that ended badly or said nothing is not
        # one of them, a file that skipped or ran no test is)
        n = len(sup.NIGHTLY_TOOLS)
        clean = f"{n - 1} files, {20 * (n - 1)} tests, {20 * (n - 1)} passed"
        cases = [
            ("a test failed", done("Ran 20 tests in 2.0s\n\nFAILED (failures=1)\n", 1), "exit status 1", clean),
            ("a test skipped with exit 0", done("Ran 20 tests in 2.0s\n\nOK (skipped=1)\n", 0), "1 skipped",
             f"{n} files, {20 * n} tests, {20 * n - 1} passed"),
            ("no summary with exit 0", done("", 0), "no summary", clean),
            ("no test ran", done("Ran 0 tests in 0.000s\n\nOK\n", 0), "no test ran",
             f"{n} files, {20 * (n - 1)} tests, {20 * (n - 1)} passed"),
            ("timeout", subprocess.TimeoutExpired(cmd="test", timeout=900), "timed out", clean),
        ]
        for label, outcome, expected_text, counted in cases:
            with self.subTest(label):
                def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
                    if cmd == ["tools/gate.sh"]:
                        return done(GATE_PASS, 0)
                    if ".venv/bin/robot" in cmd:
                        return done(NIGHTLY_SPEC_PASS, 0)
                    if "rust/board/tools/sdcard.py" in cmd:
                        return done("", 0)
                    if "rust/board/tools/loopback_shadow.py" in cmd:
                        return done(NIGHTLY_LOOPBACK_PASS, 0)
                    if cmd[1] == sup.NIGHTLY_TOOLS[0]:
                        if isinstance(outcome, BaseException):
                            raise outcome
                        return outcome
                    if is_a_tool_of_the_nightly(cmd):
                        return done(NIGHTLY_TOOLS_PASS, 0)
                    raise AssertionError(f"unexpected command: {cmd}")

                with tempfile.TemporaryDirectory() as td:
                    wt = Path(td)
                    with mock.patch.object(sup, "sh", fake_sh), \
                            mock.patch.object(sup, "loopback_binary", return_value=wt / "loopback"), \
                            mock.patch.dict(os.environ, {}, clear=True):
                        ok, summary, fails = sup.gate(wt)

                self.assertFalse(ok)
                self.assertEqual(fails, ["nightly tools"])
                self.assertIn(f"nightly tools: {counted}", summary)
                self.assertIn(sup.NIGHTLY_TOOLS[0] + ": " + expected_text, summary)

    def test_nightly_tools_refuse_a_file_whose_verdict_line_says_failed_with_exit_0(self) -> None:
        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            if cmd == ["tools/gate.sh"]:
                return done(GATE_PASS, 0)
            if ".venv/bin/robot" in cmd:
                return done(NIGHTLY_SPEC_PASS, 0)
            if "rust/board/tools/sdcard.py" in cmd:
                return done("", 0)
            if "rust/board/tools/loopback_shadow.py" in cmd:
                return done(NIGHTLY_LOOPBACK_PASS, 0)
            if is_a_tool_of_the_nightly(cmd):
                return done("Ran 20 tests in 2.0s\n\nFAILED (failures=2, errors=1, skipped=3)\n", 0)
            raise AssertionError(f"unexpected command: {cmd}")

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(sup, "sh", fake_sh), \
                    mock.patch.object(sup, "loopback_binary", return_value=Path(td) / "loopback"):
                ok, summary, fails = sup.gate(Path(td))

        self.assertFalse(ok)
        self.assertEqual(fails, ["nightly tools"])
        self.assertIn(": 3 failed", summary)
        self.assertIn(": 3 skipped", summary)
        self.assertIn("nightly tools: 3 files, 60 tests, 42 passed", summary)

    def test_gate_fails_on_loopback_nonzero_exit(self) -> None:
        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            if cmd == ["tools/gate.sh"]:
                return done(GATE_PASS, 0)
            if ".venv/bin/robot" in cmd:
                return done(NIGHTLY_SPEC_PASS, 0)
            if "rust/board/tools/sdcard.py" in cmd:
                return done("", 0)
            if "rust/board/tools/loopback_shadow.py" in cmd:
                return done(NIGHTLY_LOOPBACK_FAIL, 1)
            raise AssertionError(f"unexpected command: {cmd}")

        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            with mock.patch.object(sup, "sh", fake_sh), \
                    mock.patch.object(sup, "loopback_binary", return_value=wt / "loopback"):
                ok, summary, fails = sup.gate(wt)

        self.assertFalse(ok)
        self.assertEqual(fails, ["nightly loopback"])
        self.assertIn("nightly loopback: 60 tests, 59 passed, 1 failed", summary)

    def test_gate_refuses_loopback_false_greens_and_timeout(self) -> None:
        cases = [
            ("skip with exit 0", done(NIGHTLY_LOOPBACK_SKIP, 0), "1 skipped"),
            ("fail with exit 0", done(NIGHTLY_LOOPBACK_FAIL, 0), "1 failed"),
            ("missing summary with exit 0", done("", 0), "no summary"),
            ("timeout", subprocess.TimeoutExpired(cmd="loopback", timeout=900), "timed out"),
        ]
        for label, lb_outcome, expected_text in cases:
            with self.subTest(label):
                def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
                    if cmd == ["tools/gate.sh"]:
                        return done(GATE_PASS, 0)
                    if ".venv/bin/robot" in cmd:
                        return done(NIGHTLY_SPEC_PASS, 0)
                    if "rust/board/tools/sdcard.py" in cmd:
                        return done("", 0)
                    if isinstance(lb_outcome, BaseException):
                        raise lb_outcome
                    return lb_outcome

                with tempfile.TemporaryDirectory() as td:
                    wt = Path(td)
                    with mock.patch.object(sup, "sh", fake_sh), \
                            mock.patch.object(sup, "loopback_binary", return_value=wt / "loopback"):
                        ok, summary, fails = sup.gate(wt)

                self.assertFalse(ok)
                self.assertEqual(fails, ["nightly loopback"])
                self.assertIn(expected_text, summary)

    def test_gate_fails_when_loopback_binary_missing(self) -> None:
        calls: list[list[str]] = []

        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            calls.append(cmd)
            if cmd == ["tools/gate.sh"]:
                return done(GATE_PASS, 0)
            if ".venv/bin/robot" in cmd:
                return done(NIGHTLY_SPEC_PASS, 0)
            raise AssertionError(f"should not run after missing loopback binary: {cmd}")

        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            with mock.patch.object(sup, "sh", fake_sh), \
                    mock.patch.object(sup, "loopback_binary", side_effect=RuntimeError("specte-device loopback binary not found in worktree")):
                ok, summary, fails = sup.gate(wt)

        self.assertFalse(ok)
        self.assertEqual(fails, ["nightly loopback"])
        self.assertIn("loopback binary not found", summary)
        self.assertEqual(len(calls), 2)

    def test_gate_fails_when_sdcard_make_fails(self) -> None:
        calls: list[list[str]] = []

        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            calls.append(cmd)
            if cmd == ["tools/gate.sh"]:
                return done(GATE_PASS, 0)
            if ".venv/bin/robot" in cmd:
                return done(NIGHTLY_SPEC_PASS, 0)
            if "rust/board/tools/sdcard.py" in cmd:
                return done("", 1, "mkfs.vfat failed")
            raise AssertionError(f"should not run after sdcard failure: {cmd}")

        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            with mock.patch.object(sup, "sh", fake_sh), \
                    mock.patch.object(sup, "loopback_binary", return_value=wt / "loopback"):
                ok, summary, fails = sup.gate(wt)

        self.assertFalse(ok)
        self.assertEqual(fails, ["nightly loopback"])
        self.assertIn("sdcard.py make rc=1", summary)
        self.assertEqual(len(calls), 3)

    def test_gate_fails_on_nightly_spec_failure(self) -> None:
        cases = [
            ("one test failed", done("60 tests, 59 passed, 1 failed\n", 1), "59 passed, 1 failed"),
            ("one test skipped with rc 0", done("60 tests, 59 passed, 0 failed, 1 skipped\n", 0), "1 skipped"),
            ("no summary", done("", 0), "no summary"),
            ("timeout", subprocess.TimeoutExpired(cmd="robot", timeout=300), "timed out"),
        ]
        for label, spec_outcome, expected_text in cases:
            with self.subTest(label):
                def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
                    if cmd == ["tools/gate.sh"]:
                        return done(GATE_PASS, 0)
                    if ".venv/bin/robot" in cmd:
                        if isinstance(spec_outcome, BaseException):
                            raise spec_outcome
                        return spec_outcome
                    if "rust/board/tools/sdcard.py" in cmd:
                        return done("", 0)
                    if "rust/board/tools/loopback_shadow.py" in cmd:
                        return done(NIGHTLY_LOOPBACK_PASS, 0)
                    raise AssertionError(f"unexpected command: {cmd}")

                with tempfile.TemporaryDirectory() as td:
                    wt = Path(td)
                    with mock.patch.object(sup, "sh", fake_sh), \
                            mock.patch.object(sup, "loopback_binary", return_value=wt / "loopback"):
                        ok, summary, fails = sup.gate(wt)

                self.assertFalse(ok)
                self.assertEqual(fails, ["nightly spec"])
                self.assertIn(expected_text, summary)

    def test_gate_skips_nightly_when_main_gate_fails(self) -> None:
        calls: list[list[str]] = []

        def fake_sh(cmd: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
            calls.append(cmd)
            return done(GATE_FAIL, 1)

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(sup, "sh", fake_sh):
                ok, _, fails = sup.gate(Path(td))

        self.assertFalse(ok)
        self.assertEqual(calls, [["tools/gate.sh"]])
        self.assertEqual(fails, ["robot spec (109 tests, 108 passed, 1 failed)"])


class LoopbackBinaryLookupTests(unittest.TestCase):
    def test_env_var_wins(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            named = Path(td) / "loopback"
            named.write_text("#!/bin/sh\n", encoding="utf-8")
            named.chmod(0o755)
            with mock.patch.dict(os.environ, {"SPECTER_LOOPBACK": str(named)}, clear=True), \
                    mock.patch.object(sup.subprocess, "run", side_effect=AssertionError("cargo should not be called")):
                self.assertEqual(sup.loopback_binary(Path(td)), named)

    def test_cargo_metadata_target_directory_beats_default(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            custom = wt / "custom-target" / sup.LOOPBACK_BIN
            custom.parent.mkdir(parents=True)
            custom.write_text("#!/bin/sh\n", encoding="utf-8")
            custom.chmod(0o755)
            default = wt / "rust" / "board" / "target" / sup.LOOPBACK_BIN
            default.parent.mkdir(parents=True)
            default.write_text("#!/bin/sh\n", encoding="utf-8")
            default.chmod(0o755)
            meta = done(json.dumps({"target_directory": str(wt / "custom-target")}), 0)
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(sup.subprocess, "run", return_value=meta):
                self.assertEqual(sup.loopback_binary(wt), custom)

    def test_falls_back_to_worktree_target_dir_and_raises_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(sup.subprocess, "run", side_effect=OSError("no cargo")):
                with self.assertRaises(RuntimeError):
                    sup.loopback_binary(wt)
                default = wt / "rust" / "board" / "target" / sup.LOOPBACK_BIN
                default.parent.mkdir(parents=True)
                default.write_text("#!/bin/sh\n", encoding="utf-8")
                default.chmod(0o755)
                self.assertEqual(sup.loopback_binary(wt), default)


class CloseoutAndProtectedListTests(unittest.TestCase):
    def test_closeout_lists_loopback_not_rust_sim(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "build" / "supervisor"
            with mock.patch.object(sup, "ROOT", root), mock.patch.object(sup, "OUT", out), \
                    mock.patch.object(sup, "read_ledger", return_value=[]), \
                    mock.patch.object(sup, "pending_units", return_value=[]), \
                    mock.patch.object(sup.subprocess, "run", return_value=done("abc1234 msg\n", 0)), \
                    mock.patch.object(sup, "log"):
                sup.closeout(types.SimpleNamespace(started="2026-12-13T00:00:00+00:00"), "test")
            text = (out / "closeout.md").read_text(encoding="utf-8")
        self.assertIn("(spec model, Rust model, loopback, legacy firmware)", text)
        self.assertNotIn("rust_sim", text)

    def test_protected_list_no_longer_names_rust_sim(self) -> None:
        """C3 (2026-12-13) removed the `rust_sim` target of the harness: the list names no file of it."""
        self.assertNotIn("python/specter_harness/rust_sim.py", sup.NEVER_TOUCH)
        self.assertFalse([p for p in sup.NEVER_TOUCH if "rust_sim" in p])

    def test_allowed_prefixes_no_longer_names_wireframes(self) -> None:
        """wireframes/ is retired from main (PR #372, #50 decision 7680190870 item 2)."""
        self.assertNotIn("wireframes/", sup.ALLOWED_PREFIXES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
