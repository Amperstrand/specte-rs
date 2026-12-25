#!/usr/bin/env python3
"""Tests for tools/regen.py.

  .venv/bin/python -m unittest -v tools/test_regen.py
  .venv/bin/python tools/test_regen.py
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import regen  # noqa: E402
import rendered  # noqa: E402


def write_gate_evidence(
    root: Path,
    folders: tuple[str, ...] = ("spec", "legacy"),
    loopback: bool = True,
) -> None:
    """What a gate run leaves under build/: the Robot outputs of its two executors (the spec model
    and the legacy simulator) and the result of the loopback."""
    for folder in folders:
        path = root / "build" / f"robot-{folder}" / "output.xml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<robot></robot>\n", encoding="utf-8")
    if loopback:
        path = root / "build" / "loopback-shadow" / "result.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"exit_code": 0, "stories": {}}), encoding="utf-8")


class RegenTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_cli(
        self,
        argv: list[str],
        *,
        outcomes: dict[tuple[str, ...], regen.RunResult] | None = None,
    ) -> tuple[int, str, str, list[list[str]]]:
        called: list[list[str]] = []
        outcomes = outcomes or {}

        def fake_runner(cmd: list[str], cwd: Path) -> regen.RunResult:
            self.assertEqual(cwd, self.root.resolve())
            called.append(cmd)
            key = tuple(cmd[1:])
            return outcomes.get(key, regen.RunResult(0))

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = regen.main(["--root", str(self.root), *argv], runner=fake_runner)
        return rc, out.getvalue(), err.getvalue(), called

    def test_canonical_chain_order_string(self) -> None:
        self.assertEqual(
            regen.CHAIN_ORDER,
            "spec -> rendered -> robot -> gate run -> port map -> legacy map -> obligations",
        )

    def test_write_with_gate_evidence_runs_full_canonical_order(self) -> None:
        write_gate_evidence(self.root)
        rc, out, err, called = self.run_cli(["--write"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(err, "")
        self.assertEqual(
            [cmd[1:] for cmd in called],
            [
                ["tools/compile_spec.py"],
                ["tools/rendered.py", "--write"],
                ["tools/gen_robot.py"],
                ["tools/gen_port_map.py"],
                ["tools/legacy_map.py", "--write"],
                ["tools/obligations.py", "--write"],
                ["tools/compile_spec.py", "--check"],
                ["tools/rendered.py", "--check"],
                ["tools/gen_robot.py", "--check"],
                ["tools/port_map.py", "--check"],
                ["tools/gen_port_map.py", "--check"],
                ["tools/legacy_map.py", "--check"],
                ["tools/obligations.py", "--check"],
                ["tools/host_session_matrix.py", "--check"],
            ],
        )
        self.assertIn("regen: OK (8 checks passed", out)
        self.assertNotIn("--accept-additions", [arg for cmd in called for arg in cmd])

    def test_write_without_gate_evidence_skips_port_map_with_notice(self) -> None:
        rc, out, err, called = self.run_cli(["--write"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(
            [cmd[1:] for cmd in called],
            [
                ["tools/compile_spec.py"],
                ["tools/rendered.py", "--write"],
                ["tools/gen_robot.py"],
                ["tools/legacy_map.py", "--write"],
                ["tools/obligations.py", "--write"],
                ["tools/compile_spec.py", "--check"],
                ["tools/rendered.py", "--check"],
                ["tools/gen_robot.py", "--check"],
                ["tools/port_map.py", "--check"],
                ["tools/legacy_map.py", "--check"],
                ["tools/obligations.py", "--check"],
                ["tools/host_session_matrix.py", "--check"],
            ],
        )
        self.assertIn("skipping tools/gen_port_map.py", out)
        self.assertIn("tools/gate.sh all", out)
        self.assertIn("port/map.json", out)

    def test_require_port_map_refuses_when_gate_evidence_missing(self) -> None:
        write_gate_evidence(self.root, folders=("spec",))
        rc, out, err, called = self.run_cli(["--write", "--require-port-map"])
        self.assertEqual(rc, 2)
        self.assertEqual(called, [])
        self.assertIn("build/robot-legacy/output.xml", err)
        self.assertNotIn("robot-rust", err)
        self.assertIn("tools/gate.sh all", err)
        self.assertEqual((out + err).count(regen.CHAIN_ORDER), 1)

    def test_require_port_map_refuses_when_the_loopback_result_is_missing(self) -> None:
        write_gate_evidence(self.root, loopback=False)
        rc, out, err, called = self.run_cli(["--write", "--require-port-map"])
        self.assertEqual(rc, 2)
        self.assertEqual(called, [])
        self.assertIn("build/loopback-shadow/result.json", err)
        self.assertIn("tools/gate.sh all", err)

    def test_check_require_port_map_refuses_when_gate_evidence_missing(self) -> None:
        rc, out, err, called = self.run_cli(["--check", "--require-port-map"])
        self.assertEqual(rc, 2)
        self.assertEqual(called, [])
        self.assertIn("tools/gate.sh all", err)
        self.assertEqual((out + err).count(regen.CHAIN_ORDER), 1)

    def test_skip_port_map_skips_even_when_gate_evidence_present(self) -> None:
        write_gate_evidence(self.root)
        rc, out, err, called = self.run_cli(["--write", "--skip-port-map"])
        self.assertEqual(rc, 0, err)
        scripts = [cmd[1] for cmd in called]
        self.assertNotIn("tools/gen_port_map.py", scripts)
        self.assertIn("--skip-port-map", out)

    def test_obligations_refusal_propagates_without_accept_additions(self) -> None:
        reason = (
            "obligations: refused: 2 added for 0 closed: nothing is added without "
            "--accept-additions, whatever was closed.\n  + STATE.new\n"
        )
        rc, out, err, called = self.run_cli(
            ["--write"],
            outcomes={
                ("tools/obligations.py", "--write"): regen.RunResult(1, stderr=reason),
            },
        )
        self.assertEqual(rc, 1)
        self.assertEqual(
            [cmd[1:] for cmd in called],
            [
                ["tools/compile_spec.py"],
                ["tools/rendered.py", "--write"],
                ["tools/gen_robot.py"],
                ["tools/legacy_map.py", "--write"],
                ["tools/obligations.py", "--write"],
            ],
        )
        self.assertIn("2 added for 0 closed", err)
        self.assertIn("--accept-additions", err)
        self.assertEqual((out + err).count(regen.CHAIN_ORDER), 1)

    def test_obligations_journal_refusal_hints_journal(self) -> None:
        reason = "obligations: refused: record the journal of this tree again (--journal)\n"
        rc, out, err, _ = self.run_cli(
            ["--write"],
            outcomes={
                ("tools/obligations.py", "--write"): regen.RunResult(2, stderr=reason),
            },
        )
        self.assertEqual(rc, 2)
        self.assertIn("--journal", err)
        self.assertNotIn("re-run with --accept-additions", err)
        self.assertEqual((out + err).count(regen.CHAIN_ORDER), 1)

    def test_journal_and_accept_additions_forwarding(self) -> None:
        rc, out, err, called = self.run_cli(["--write", "--journal"])
        self.assertEqual(rc, 0, err)
        self.assertIn(["tools/obligations.py", "--journal", "--write"], [c[1:] for c in called])
        self.assertNotIn("--accept-additions", [arg for cmd in called for arg in cmd])
        self.assertIn("--journal enabled", out)

        rc, _, err, called = self.run_cli(["--write", "--accept-additions"])
        self.assertEqual(rc, 0, err)
        self.assertIn(["tools/obligations.py", "--write", "--accept-additions"], [c[1:] for c in called])

        rc, _, err, called = self.run_cli(["--write", "--journal", "--accept-additions"])
        self.assertEqual(rc, 0, err)
        self.assertIn(
            ["tools/obligations.py", "--journal", "--write", "--accept-additions"],
            [c[1:] for c in called],
        )

    def test_write_only_flags_rejected_in_check_mode(self) -> None:
        for flag in ("--journal", "--accept-additions"):
            with self.subTest(flag=flag):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as ctx:
                        regen.parse_args(["--check", flag])
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn("requires --write", err.getvalue())

    def test_check_mode_runs_every_link_and_prints_order_once_on_failure(self) -> None:
        rc, out, err, called = self.run_cli(
            [],
            outcomes={
                ("tools/legacy_map.py", "--check"): regen.RunResult(1, stdout="STALE: spec/legacy-map.json\n"),
                ("tools/obligations.py", "--check"): regen.RunResult(1, stderr="obligations: not what the tree gives\n"),
            },
        )
        self.assertEqual(rc, 1)
        self.assertEqual(
            [cmd[1:] for cmd in called],
            [
                ["tools/compile_spec.py", "--check"],
                ["tools/rendered.py", "--check"],
                ["tools/gen_robot.py", "--check"],
                ["tools/port_map.py", "--check"],
                ["tools/legacy_map.py", "--check"],
                ["tools/obligations.py", "--check"],
                ["tools/host_session_matrix.py", "--check"],
            ],
        )
        self.assertIn("legacy map (exit 1)", err)
        self.assertIn("obligations (exit 1)", err)
        self.assertEqual((out + err).count(regen.CHAIN_ORDER), 1)

    def test_dry_run_prints_commands_without_executing(self) -> None:
        write_gate_evidence(self.root)
        rc, out, err, called = self.run_cli(["--dry-run", "--write", "--journal"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(called, [])
        self.assertIn(f"chain: {regen.CHAIN_ORDER}", out)
        self.assertIn("tools/compile_spec.py", out)
        self.assertIn("tools/gen_port_map.py", out)
        self.assertIn("tools/obligations.py --journal --write", out)
        self.assertIn("tools/host_session_matrix.py --check", out)

    def test_prefers_repo_venv_python_when_present(self) -> None:
        self.assertEqual(regen.resolve_python(self.root), sys.executable)
        venv_py = self.root / ".venv" / "bin" / "python"
        venv_py.parent.mkdir(parents=True, exist_ok=True)
        venv_py.write_text("", encoding="utf-8")
        self.assertEqual(regen.resolve_python(self.root), str(venv_py))
        self.assertEqual(regen.display_python(str(venv_py), self.root), ".venv/bin/python")

    def test_check_against_real_repo_checkout(self) -> None:
        """The chain against the checkout this file is in: it judges the tree, not the run of a
        gate in the same worktree. tools/gen_port_map.py --check, the one link that reads what a
        gate leaves under build/, is left out (--skip-port-map), so that a red leg of the device
        is the gate's own line and not a failure of the tools (#512); the links that read the
        tree all still run."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = regen.main(["--check", "--skip-port-map"])
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        # what the chain checked, not a fixed count: the links of the chain, and never
        # tools/gen_port_map.py, wherever this file runs: the port map against the outputs of a
        # gate under build/ is the gate's own step "port map rows are what this gate run proves"
        said = re.search(r"^regen: OK \((\d+) checks passed; chain: (.+)\)$", out.getvalue(), re.M)
        self.assertIsNotNone(said, out.getvalue())
        self.assertGreaterEqual(int(said.group(1)), len([link for link in regen.CHAIN if link.in_summary]))
        self.assertEqual(said.group(2), regen.CHAIN_ORDER)
        self.assertNotIn("tools/gen_port_map.py", out.getvalue())


class RenderedToolTest(unittest.TestCase):
    """tools/rendered.py, the link of the chain that calls cargo (D20)."""

    def test_check_runs_the_tests_that_compare_and_write_the_one_that_writes(self) -> None:
        check, write = rendered.command(write=False), rendered.command(write=True)
        self.assertEqual(write, [*check, "--", "--ignored", "write_the_file"])
        self.assertEqual(check[-2:], ["--test", "rendered"])
        # the host target, as `cargo host-test` in rust/board and the gate name it
        self.assertEqual(check[check.index("--target") + 1], "x86_64-unknown-linux-gnu")
        self.assertEqual(check[check.index("-p") + 1], "specte-render")

    def test_cargo_runs_in_rust_board_and_its_exit_status_is_the_answer(self) -> None:
        for code in (0, 1, 101):
            for mode in ("--check", "--write"):
                with self.subTest(code=code, mode=mode), \
                        mock.patch.object(rendered.subprocess, "run", return_value=mock.Mock(returncode=code)) as run, \
                        contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(rendered.main([mode]), code)
                    self.assertEqual(run.call_args.args[0], rendered.command(mode == "--write"))
                    self.assertEqual(run.call_args.kwargs["cwd"], rendered.BOARD)
                    self.assertEqual("FAILED" in err.getvalue(), code != 0)


if __name__ == "__main__":
    unittest.main()
