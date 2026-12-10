#!/usr/bin/env python3
"""What tools/oracle_identity.py says of the legacy oracle, on a small legacy tree and a
simulator that is asked nothing (its answer is given).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_identity.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oracle_identity  # noqa: E402

OTHER = "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"


class Tool(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="oracle-identity-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.legacy, self.tree = self.home / "legacy", self.home / "tree"
        self.legacy.mkdir()
        self.git("init", "-q")
        (self.legacy / "src").mkdir()
        (self.legacy / "src" / "main.py").write_text("print('the legacy application')\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "the legacy tree")
        self.binary = self.legacy / "bin" / "micropython_unix"
        self.binary.parent.mkdir()
        self.binary.write_bytes(b"the simulator binary")
        time.sleep(0.01)                    # built after every file it freezes
        (self.legacy / "src" / "main.py").touch()
        self.binary.touch()
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.legacy), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def run_tool(self, spec=None, model=None, application=None, code="frozen", frozen="current", src="clean",
                 binary=True, no_ask=False, legacy=None):
        """The tool on this tree: the spec's two files name `spec` and `model` (the legacy head by
        default), and the simulator, asked once, answers with `application`, `code`, `frozen` and `src`."""
        legacy = legacy or self.legacy
        self.head = self.git("rev-parse", "HEAD")
        spec = self.head if spec is None else spec
        model = spec if model is None else model
        for file, value in (("spec/theme.json", spec), ("rust/model/spec.json", model)):
            path = self.tree / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"legacy_commit": value}))
        if not binary:
            self.binary.unlink()
        if frozen == "stale":             # a file the binary freezes is newer than the binary
            os.utime(self.binary, (time.time() - 60, time.time() - 60))
            (legacy / "src" / "main.py").touch()
        if src == "modified":
            (legacy / "src" / "main.py").write_text("print('changed, and committed by nobody')\n")
        answer = {"code": code, "application": {"commit": self.head if application is None else application},
                  "tree": {"head": self.head[:12], "src": src, "frozen": frozen}, "binary": {"sha256": "0" * 64}}
        out = io.StringIO()
        with mock.patch.object(oracle_identity, "ask", return_value=answer) as asked:
            with contextlib.redirect_stdout(out):
                code_ = oracle_identity.main(["--legacy-root", str(legacy), "--tree", str(self.tree)]
                                             + (["--no-ask"] if no_ask else []))
        self.assertEqual(asked.call_count, 0 if no_ask else 1)
        return code_, out.getvalue().splitlines()

    def test_the_four_facts_agree(self):
        code, lines = self.run_tool()
        self.assertEqual(code, 0, lines)
        self.assertEqual([line.split(":")[0] for line in lines],
                         ["oracle.spec_names", "oracle.legacy_tree", "oracle.simulator_names", "oracle.binary", "oracle"])
        self.assertEqual(lines[0], f"oracle.spec_names: {self.head} (rust/model/spec.json, spec/theme.json)")
        self.assertEqual(lines[1], f"oracle.legacy_tree: {self.head} ({self.legacy}: src clean, frozen current)")
        self.assertEqual(lines[2], f"oracle.simulator_names: {self.head} (frozen application, asked of the simulator)")
        self.assertIn("oracle.binary: sha256 ", lines[3])
        self.assertIn(f"({self.binary}, {self.binary.stat().st_size} bytes, built ", lines[3])
        self.assertEqual(lines[4], "oracle: agree")

    def test_a_legacy_tree_at_another_commit_differs_and_is_named(self):
        code, lines = self.run_tool(spec=OTHER)
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], f"oracle: DIFFERS: the legacy tree is at {self.head[:7]} and the spec names "
                                    f"fa39eb7; the application the simulator runs names {self.head[:7]} and the spec "
                                    f"names fa39eb7")

    def test_an_application_that_names_another_commit_differs_and_is_named(self):
        code, lines = self.run_tool(application=OTHER)
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], f"oracle: DIFFERS: the application the simulator runs names fa39eb7 "
                                    f"and the spec names {self.head[:7]}")

    def test_a_spec_whose_two_files_name_two_commits_differs(self):
        code, lines = self.run_tool(model=OTHER)
        self.assertEqual(code, 1, lines)
        self.assertIn(f"oracle.spec_names: {OTHER} (rust/model/spec.json), {self.head} (spec/theme.json)", lines)
        self.assertEqual(lines[-1], f"oracle: DIFFERS: rust/model/spec.json names fa39eb7 and spec/theme.json names "
                                    f"{self.head[:7]}")

    def test_a_simulator_that_runs_the_tree_and_not_its_binary_differs(self):
        code, lines = self.run_tool(code="source")
        self.assertEqual(code, 1)
        self.assertIn("the simulator loaded specter from the tree, not from its binary", lines[-1])

    def test_a_binary_older_than_what_it_freezes_differs(self):
        code, lines = self.run_tool(frozen="stale")
        self.assertEqual(code, 1)
        self.assertIn("older than a file of", lines[-1])

    def test_a_tree_with_changes_no_commit_names_differs(self):
        code, lines = self.run_tool(src="modified")
        self.assertEqual(code, 1)
        self.assertIn("has changes under src/ that no commit names", lines[-1])

    def test_what_could_not_be_read_is_said_and_no_verdict_is_made_of_it(self):
        code, lines = self.run_tool(binary=False)
        self.assertEqual(code, 2, lines)
        self.assertIn(f"oracle.binary: could not be read (there is no {self.binary})", lines)
        self.assertTrue(lines[-1].startswith("oracle: could not be read: the simulator binary"), lines[-1])
        empty = self.home / "empty"
        empty.mkdir()
        code, lines = self.run_tool(legacy=empty)
        self.assertEqual(code, 2, lines)
        self.assertIn("oracle.legacy_tree: could not be read", lines[1])
        code, lines = self.run_tool(no_ask=True, spec="")
        self.assertEqual(code, 2, lines)
        self.assertIn("oracle.spec_names: could not be read (rust/model/spec.json, spec/theme.json name no commit in "
                      "rust/model/spec.json)", lines)
        self.assertTrue(lines[-1].startswith("oracle: could not be read: "), lines[-1])

    def test_not_asked_says_so_and_judges_what_was_read(self):
        code, lines = self.run_tool(no_ask=True)
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines[2], "oracle.simulator_names: not asked")
        self.assertEqual(lines[-1], "oracle: agree on what was read (the simulator was not asked)")
        code, lines = self.run_tool(no_ask=True, spec=OTHER)
        self.assertEqual((code, lines[-1].startswith("oracle: DIFFERS")), (1, True))

    def test_a_simulator_that_does_not_answer_is_not_a_pass(self):
        out = io.StringIO()
        (self.tree / "spec").mkdir(parents=True)
        (self.tree / "spec" / "theme.json").write_text(json.dumps({"legacy_commit": self.head}))
        (self.tree / "rust" / "model").mkdir(parents=True)
        (self.tree / "rust" / "model" / "spec.json").write_text(json.dumps({"legacy_commit": self.head}))
        with mock.patch.object(oracle_identity, "ask", side_effect=RuntimeError("the simulator did not start")):
            with contextlib.redirect_stdout(out):
                code = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.tree)])
        lines = out.getvalue().splitlines()
        self.assertEqual(code, 2, lines)
        self.assertIn("oracle.simulator_names: could not be read (the simulator: RuntimeError: the simulator did not start)",
                      lines)
        self.assertTrue(lines[-1].startswith("oracle: could not be read: "), lines[-1])


    def test_a_simulator_that_is_started_is_stopped_whatever_comes_of_the_question(self):
        import types
        started = []
        harness = types.ModuleType("specter_harness.legacy_sim")
        tree_state = __import__("specter_harness.legacy_sim", fromlist=["tree_state"]).tree_state

        class LegacySim:
            def __init__(self, legacy_root=None, code=None):
                started.append("start")

            def __enter__(self):
                return self

            def __exit__(self, *_):
                started.append("stop")

            @property
            def identity_info(self):
                raise RuntimeError("the simulator did not say")
        harness.LegacySim, harness.tree_state = LegacySim, tree_state
        with mock.patch.dict(sys.modules, {"specter_harness.legacy_sim": harness}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.home / "nowhere")])
        self.assertEqual((started, code), (["start", "stop"], 2))
        self.assertIn("oracle.simulator_names: could not be read (the simulator: RuntimeError: the simulator did not say)",
                      out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=0)
