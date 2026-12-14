#!/usr/bin/env python3
"""The loopback leg of the ladder (tools/specgen/verify_tier.py) without a loopback.

  .venv/bin/python tools/specgen/test_verify_tier.py

No loopback is started. The leg is asked for the commands it would run, with the runner of the
steps and the maker of the card replaced; the report is written from results made here in the
shape rust/board/tools/loopback_shadow.py writes (result.json), whose verdict of a story is
loopback_shadow.loopback_verdict.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_tier as vt  # noqa: E402

REPLAYABLE = ["gen.001", "gen.003", "gen.005"]
STORIES = [{"id": "gen.001", "tags": ["generated"]}, {"id": "gen.002", "tags": ["generated", "model-only"]},
           {"id": "gen.003", "tags": ["generated"]}, {"id": "gen.004", "tags": ["generated", "spec-only"]},
           {"id": "gen.005", "tags": ["generated"]}]
FAILED = "step 3 {'do': 'click', 'label': 'Settings'}: title: expected 'Settings', got 'Home'"
SKIPPED = "step 2 needs an SD card; the target reports none"


def judged(sid: str, status: str, reason: str = "") -> dict:
    """A story as result.json names it under "stories" when the tool ran with --no-gate."""
    return {"id": sid, "file": "generated.json", "loopback": status, "loopback_reason": reason,
            "gate": None, "gate_executors": [], "agrees": None}


def result(*stories: dict, codes: list[int] | None = None) -> dict:
    """What loopback_shadow.py writes to result.json for one story file."""
    return {"files": [{"file": "generated.json", "shard_codes": codes if codes is not None else [0, 1]}],
            "stories": {s["id"]: s for s in stories}, "exit_code": 1}


def report(leg: dict | None = None) -> dict:
    """A report of a clean ladder, with the loopback leg `leg` when there is one."""
    out = {"commit": "abc1234", "started": "18:00:00", "finished": "18:10:00", "verdict": "clean", "steps": {},
           "tier": {"stories": 5, "steps": 40, "buttons": "subset", "firmware-replayable": 3, "model-only": 1, "spec-only": 1},
           "validate": {"integrity_errors": "0", "stories_failed": "0", "stories": "5"}}
    if leg is not None:
        out["loopback"] = leg
    return out


def mixed() -> dict:
    """The counts of a run where one story passes, one is skipped and one fails."""
    return vt.loopback_count(REPLAYABLE, result(judged("gen.001", "pass"), judged("gen.003", "skip", SKIPPED),
                                                judged("gen.005", "fail", FAILED)), 1)


class TheRow(unittest.TestCase):
    """`| Loopback, firmware-replayable stories | N of M passed |`, and the table of what did not pass."""

    def test_the_row_says_how_many_passed(self) -> None:
        leg = mixed()
        self.assertEqual((leg["tests"], leg["passed"], leg["skipped"], leg["failed"], leg["not_judged"]), (3, 1, 1, 1, 0))
        self.assertIn("| Loopback, firmware-replayable stories | 1 of 3 passed |", vt.markdown(report(leg)))

    def test_the_table_names_the_story_the_step_and_the_reason(self) -> None:
        said = vt.markdown(report(mixed()))
        self.assertIn("## Loopback: 2 not passed", said)
        self.assertIn("| story | step | verdict | reason |", said)
        self.assertIn(f"| gen.003 | 2 | skip | {SKIPPED.removeprefix('step 2 ')} |", said)
        self.assertIn(f"| gen.005 | 3 | fail | {FAILED.removeprefix('step 3 ')} |", said)

    def test_a_run_where_every_story_passes_has_no_table(self) -> None:
        leg = vt.loopback_count(REPLAYABLE, result(*(judged(sid, "pass") for sid in REPLAYABLE)), 0)
        said = vt.markdown(report(leg))
        self.assertIn("| Loopback, firmware-replayable stories | 3 of 3 passed |", said)
        self.assertNotIn("## Loopback", said)

    def test_a_story_the_tool_does_not_name_was_not_judged(self) -> None:
        """A shard that ended without its summary: the tool's compare writes no verdict for the stories it held."""
        leg = vt.loopback_count(["gen.001", "gen.003"], result(judged("gen.001", "pass"), codes=[0, 124]), 1)
        self.assertEqual((leg["passed"], leg["not_judged"], leg["shard_exit_codes"]), (1, 1, [0, 124]))
        self.assertEqual(leg["not_passed"], [{"id": "gen.003", "status": "not_judged", "step": None, "reason": "not judged by the tool"}])

    def test_the_same_is_in_the_json(self) -> None:
        leg = mixed()
        self.assertEqual(json.loads(json.dumps(report(leg)))["loopback"]["not_passed"][1],
                         {"id": "gen.005", "status": "fail", "step": 3, "reason": FAILED.removeprefix("step 3 ")})

    def test_a_pipe_in_a_reason_does_not_break_the_table(self) -> None:
        leg = vt.loopback_count(["gen.001"], result(judged("gen.001", "fail", "step 1 {'do': 'pin'}: 'a|b'")), 1)
        self.assertIn(r"| gen.001 | 1 | fail | {'do': 'pin'}: 'a\|b' |", vt.markdown(report(leg)))


class TheStepOfAReason(unittest.TestCase):
    def test_the_step_the_story_stopped_at_and_what_was_expected(self) -> None:
        self.assertEqual(vt.step_and_reason(FAILED), {"step": 3, "reason": FAILED.removeprefix("step 3 ")})

    def test_a_skip_and_a_reason_without_a_step(self) -> None:
        self.assertEqual(vt.step_and_reason(SKIPPED), {"step": 2, "reason": SKIPPED.removeprefix("step 2 ")})
        self.assertEqual(vt.step_and_reason("missing from shard summary"), {"step": None, "reason": "missing from shard summary"})
        self.assertEqual(vt.step_and_reason("step 4 : the device did not answer"), {"step": 4, "reason": ": the device did not answer"})


class WhichStories(unittest.TestCase):
    def test_the_leg_takes_the_stories_the_robot_legs_run(self) -> None:
        """SELECTION: `--include generated --exclude spec-only --exclude model-only`."""
        self.assertEqual([s["id"] for s in STORIES if vt.replayable(s)], REPLAYABLE)


class TheBinary(unittest.TestCase):
    def test_the_one_the_environment_names_comes_first(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            named = Path(td) / "elsewhere" / "loopback"
            named.parent.mkdir()
            named.write_text("#!/bin/sh\n", encoding="utf-8")
            named.chmod(0o755)
            with mock.patch.object(vt, "cargo_target", return_value=Path("/built/nowhere")) as asked, \
                    mock.patch.dict(os.environ, {"SPECTER_LOOPBACK": str(named)}):
                self.assertEqual(vt.loopback_binary(), named)
            asked.assert_not_called()

    def test_else_the_one_cargo_built_last_in_its_target_directory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            built = Path(td) / "x86_64-unknown-linux-gnu" / "debug" / "examples" / "loopback"
            built.parent.mkdir(parents=True)
            built.write_text("#!/bin/sh\n", encoding="utf-8")
            built.chmod(0o755)
            with mock.patch.object(vt, "cargo_target", return_value=Path(td)), mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(vt.loopback_binary(), built)

    def test_without_a_binary_the_leg_is_reported_as_not_run(self) -> None:
        """No variable names one, nothing is built where cargo would build, cargo says nothing: as a Robot leg that cannot run, the report says so."""
        with tempfile.TemporaryDirectory() as td, mock.patch.object(vt, "ROOT", Path(td)), \
                mock.patch.object(vt, "cargo_target", return_value=None), mock.patch.dict(os.environ, {}, clear=True), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            leg = vt.loopback_report(Path(td), False)
        self.assertEqual(leg, {"error": mock.ANY})
        self.assertIn("specte-device loopback binary not found", leg["error"])
        self.assertIn(f"| Loopback, firmware-replayable stories | not run: {leg['error']} |", vt.markdown(report(leg)))
        self.assertNotIn("## Loopback", vt.markdown(report(leg)))
        self.assertEqual(said.getvalue(), "")

    def test_what_changed_since_the_binary_was_built(self) -> None:
        """A directory by its files in Rust (as for the simulator), a file by itself, what is not there by nothing."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ("crates/src/old.rs", "crates/src/new.rs", "crates/Cargo.toml", "Cargo.lock"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x", encoding="utf-8")
            binary = root / "loopback"
            binary.write_text("#!/bin/sh\n", encoding="utf-8")
            old, new = binary.stat().st_mtime - 60, binary.stat().st_mtime + 60
            os.utime(root / "crates/src/old.rs", (old, old))
            for name in ("crates/src/new.rs", "crates/Cargo.toml", "Cargo.lock"):
                os.utime(root / name, (new, new))
            with mock.patch.object(vt, "ROOT", root):
                self.assertEqual(vt.newer_than(binary, ["crates", "Cargo.lock", "nowhere", "crates/Cargo.toml"]),
                                 ["crates/src/new.rs", "Cargo.lock", "crates/Cargo.toml"])


class TheBuild(unittest.TestCase):
    COMMAND = ["cargo", "build", "-q", "--locked", "-p", "specte-device", "--example", "loopback", "--target", "x86_64-unknown-linux-gnu"]

    def build(self, rc: int) -> tuple[dict, list]:
        asked = []

        def run(name: str, cmd: list[str], out: Path, env: dict | None = None, cwd: Path = vt.ROOT) -> int:
            asked.append((name, cmd, env, cwd))
            return rc

        with mock.patch.object(vt, "run", run), mock.patch.object(vt.subprocess, "run", return_value=mock.Mock(returncode=1)), \
                mock.patch.object(vt, "cargo_target", return_value=None), \
                mock.patch.dict(os.environ, {"RUSTUP_TOOLCHAIN": "stable", "CARGO_BUILD_JOBS": "2"}, clear=True):
            leg = vt.loopback_report(Path("/out"), True)
        return leg, asked

    def test_the_build_is_the_command_of_the_gate(self) -> None:
        """In rust/board, `--locked`, for x86_64-unknown-linux-gnu, and without RUSTUP_TOOLCHAIN (tools/gate.sh, the step "Loopback:")."""
        _, asked = self.build(0)
        self.assertEqual(asked[0][:2], ("build-loopback", self.COMMAND))
        self.assertEqual(asked[0][3], vt.ROOT / "rust" / "board")
        self.assertNotIn("RUSTUP_TOOLCHAIN", asked[0][2])
        self.assertEqual(asked[0][2]["CARGO_BUILD_JOBS"], "2")

    def test_a_build_that_fails_leaves_the_leg_not_run(self) -> None:
        leg, asked = self.build(101)
        with mock.patch.object(vt, "cargo_target", side_effect=AssertionError("a binary was looked for after a failed build")):
            self.assertEqual(leg, {"error": "cargo build rc=101"})
        self.assertEqual(len(asked), 1)
        self.assertIn("| Loopback, firmware-replayable stories | not run: cargo build rc=101 |", vt.markdown(report(leg)))

    def test_without_the_flag_nothing_is_built(self) -> None:
        binary = mock.Mock()
        binary.stat.return_value.st_mtime = 0
        with mock.patch.object(vt, "run", side_effect=AssertionError("a build was started")), \
                mock.patch.object(vt, "loopback_binary", return_value=binary), \
                mock.patch.object(vt, "newer_than", return_value=[]) as newer:
            leg = vt.loopback_report(Path("/out"), False)
        self.assertEqual(leg["binary"], str(binary))
        newer.assert_called_once_with(binary, vt.LOOPBACK_SOURCES)


class TheLeg(unittest.TestCase):
    """The commands of the leg, with nothing started: as the gate's Loopback step runs its stories."""

    def leg(self, writes: bool, rc: int, last: str = "") -> tuple[dict, list, list]:
        asked = []

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            stale = out / "loopback" / "result.json"
            stale.parent.mkdir()
            stale.write_text(json.dumps(result(judged("gen.001", "pass"))), encoding="utf-8")

            def run(name: str, cmd: list[str], where: Path, env: dict | None = None, cwd: Path = vt.ROOT) -> int:
                asked.append(cmd)
                if name == "loopback":
                    if writes:
                        (where / "loopback" / "result.json").write_text(json.dumps(
                            result(judged("gen.001", "pass"), judged("gen.003", "skip", SKIPPED), judged("gen.005", "fail", FAILED))),
                            encoding="utf-8")
                    (where / "loopback.log").write_text(f"a line\n{last}\n", encoding="utf-8")
                return rc

            card = mock.Mock(return_value=mock.Mock(returncode=0, stderr=""))
            with mock.patch.object(vt, "run", run), mock.patch.object(vt.subprocess, "run", card):
                found = vt.loopback_leg(out, STORIES, Path("/built/loopback"))
            self.assertEqual(writes, stale.exists(), "the result of an earlier run must be gone unless the tool wrote one")
        return found, asked, card.call_args.args[0]

    def test_a_fresh_card_then_the_tool_of_the_gate_in_a_namespace_of_its_own(self) -> None:
        found, asked, card = self.leg(writes=True, rc=1)
        home = Path(asked[0][-1])
        self.assertEqual(home.name, "loopback")
        self.assertEqual(card, [vt.PY, "rust/board/tools/sdcard.py", "make", str(home / "card.img"), "--size", "8"])
        self.assertEqual(asked, [["tools/netns-exec", vt.PY, "rust/board/tools/loopback_shadow.py",
                                  "--loopback", "/built/loopback", "--sd", str(home / "card.img"), "--no-gate",
                                  "--stories", str(vt.TIER), "--only", *REPLAYABLE, "--shards", "4", "--pacing", "events",
                                  "--out", str(home)]])
        self.assertEqual((found["tests"], found["passed"], found["skipped"], found["failed"], found["rc"]), (3, 1, 1, 1, 1))

    def test_no_card_no_leg(self) -> None:
        with tempfile.TemporaryDirectory() as td, mock.patch.object(vt, "run", side_effect=AssertionError("the tool ran without a card")), \
                mock.patch.object(vt.subprocess, "run", return_value=mock.Mock(returncode=4, stderr="mkfs.vfat: not found")):
            found = vt.loopback_leg(Path(td), STORIES, Path("/built/loopback"))
        self.assertEqual(found, {"error": "no card image: sdcard.py make ended 4: mkfs.vfat: not found"})

    def test_a_tool_that_writes_nothing_leaves_the_leg_not_run(self) -> None:
        found, _, _ = self.leg(writes=False, rc=3, last="not a run: loopback missing: /built/loopback")
        self.assertEqual(found, {"error": "the tool ended 3 and wrote no result: not a run: loopback missing: /built/loopback"})

    def test_a_tier_with_nothing_to_replay_does_not_ask_for_the_tool(self) -> None:
        """A tier whose stories are all model-only or spec-only: nothing to run, and no command that says otherwise."""
        with mock.patch.object(vt, "run", side_effect=AssertionError("the tool was asked for")):
            self.assertEqual(vt.loopback_leg(Path("/out"), STORIES[1:2] + STORIES[3:4], Path("/built/loopback")),
                             {"error": "the tier has no firmware-replayable story"})


class TheLegInTheLadder(unittest.TestCase):
    def test_the_leg_runs_after_the_others_and_is_not_judged(self) -> None:
        rep = report({"binary": "/built/loopback", "built": "?", "sources_newer_than_the_binary": []})
        # four loopbacks, the default of the gate, whatever the environment of this
        # run says (a gate started with GATE_LOOPBACKS=2 runs this file too)
        with mock.patch.dict(os.environ, {"GATE_LOOPBACKS": "4"}):
            with mock.patch.object(vt, "loopback_leg", return_value=mixed()) as leg:
                vt.loopback_run(rep, Path("/out"), STORIES)
        leg.assert_called_once_with(Path("/out"), STORIES, Path("/built/loopback"), "4")
        self.assertEqual((rep["loopback"]["passed"], rep["steps"]["loopback"]["log"], rep["verdict"]), (1, "loopback.log", "clean"))

    def test_what_goes_wrong_in_the_leg_is_written_in_its_row(self) -> None:
        rep = report({"binary": "/built/loopback", "built": "?", "sources_newer_than_the_binary": []})
        with mock.patch.object(vt, "loopback_leg", side_effect=ValueError("a result that is not JSON")):
            vt.loopback_run(rep, Path("/out"), STORIES)
        self.assertIn("| Loopback, firmware-replayable stories | not run: ValueError: a result that is not JSON |", vt.markdown(rep))

    def test_a_leg_that_cannot_run_is_not_started(self) -> None:
        rep = report({"error": "specte-device loopback binary not found"})
        with mock.patch.object(vt, "loopback_leg", side_effect=AssertionError("the leg was started")):
            vt.loopback_run(rep, Path("/out"), STORIES)
        self.assertNotIn("loopback", rep["steps"])

    def test_the_ladder_that_ended_before_the_leg_says_so(self) -> None:
        rep = report({"binary": "/built/loopback", "built": "?", "sources_newer_than_the_binary": []})
        self.assertIn("| Loopback, firmware-replayable stories | not run: the ladder ended before this leg |", vt.markdown(rep))

    def test_the_report_names_the_binary_and_what_changed_since(self) -> None:
        rep = report({"binary": "/built/loopback", "built": "2026-12-13 17:57:02 UTC", "sources_newer_than_the_binary": ["rust/board/device/src/session.rs"]})
        said = vt.markdown(rep)
        self.assertIn("\n\nloopback: /built/loopback, built 2026-12-13 17:57:02 UTC; newer than the binary: rust/board/device/src/session.rs",
                      said)
        self.assertNotIn("simulator:", said)


class Skipped(unittest.TestCase):
    """`--skip loopback` leaves the leg out, as `--skip robot-legacy_sim` leaves a Robot leg out."""

    def test_the_flag_names_the_leg(self) -> None:
        self.assertEqual(vt.skipped("robot-legacy_sim, loopback"), {"robot-legacy_sim", "loopback"})

    def test_a_skipped_leg_is_not_asked_for_a_binary_and_is_not_in_the_report(self) -> None:
        rep = {"steps": {}}
        with mock.patch.object(vt, "loopback_report", side_effect=AssertionError("the binary of a skipped leg was looked for")):
            vt.loopback_start(rep, vt.skipped("robot-legacy_sim,loopback"), Path("/out"), True)
            vt.loopback_run(rep, Path("/out"), STORIES)
        self.assertNotIn("loopback", rep)
        self.assertNotIn("loopback", rep["steps"])
        self.assertNotIn("Loopback", vt.markdown(report()))

    def ladder(self, skip: str, asked: mock.Mock) -> tuple[int, dict, str]:
        """`main` as far as its first step, on a tree of the test's own: every command is answered
        without being run (nothing reaches git, cargo or a device), and the first step does not run."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tier = root / "elsewhere" / "tier.json"
            tier.parent.mkdir()
            tier.write_text(json.dumps({"stories": STORIES}), encoding="utf-8")
            said = mock.Mock(return_value=mock.Mock(stdout="", returncode=0))
            with mock.patch.object(vt, "ROOT", root), mock.patch.object(vt, "TIER", root / "spec" / "stories" / "generated.json"), \
                    mock.patch.object(vt, "loopback_report", asked), \
                    mock.patch.object(vt, "run", side_effect=RuntimeError("the first step")), \
                    mock.patch.object(vt.subprocess, "run", said), mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(sys, "argv", ["verify_tier.py", "--stories", str(tier), "--out", str(root / "out"), "--skip", skip]), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = vt.main()
            return (code, json.loads((root / "out" / "report.json").read_text(encoding="utf-8")),
                    (root / "out" / "report.md").read_text(encoding="utf-8"))

    def test_the_ladder_with_the_flag_leaves_the_leg_out(self) -> None:
        looked = mock.Mock(return_value={"error": "specte-device loopback binary not found"})
        code, rep, said = self.ladder("robot-legacy_sim,loopback", looked)
        self.assertEqual(code, 1)
        looked.assert_not_called()
        self.assertNotIn("loopback", rep)
        self.assertNotIn("Loopback", said)

    def test_the_ladder_without_the_flag_asks_whether_the_leg_can_run(self) -> None:
        looked = mock.Mock(return_value={"error": "specte-device loopback binary not found"})
        _, rep, said = self.ladder("", looked)
        looked.assert_called_once()
        self.assertEqual(rep["loopback"], {"error": "specte-device loopback binary not found"})
        self.assertIn("| Loopback, firmware-replayable stories | not run: specte-device loopback binary not found |", said)


class NoRustSim(unittest.TestCase):
    """The ladder runs spec, legacy_sim and the loopback; rust_sim is neither imported nor invoked."""

    def test_no_sim_report_or_rust_sim_import(self) -> None:
        self.assertFalse(hasattr(vt, "sim_report"))
        self.assertFalse(hasattr(vt, "SOURCES"))
        self.assertEqual(vt.ROBOT_TARGETS, ("spec", "legacy_sim"))
        tree = ast.parse(Path(vt.__file__).read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        self.assertFalse(any("rust_sim" in mod for mod in imports))
        self.assertNotIn("rust_sim", Path(vt.__file__).read_text(encoding="utf-8"))

    def test_cli_rejects_build_sim_and_skip_help_lists_current_legs(self) -> None:
        err = io.StringIO()
        with mock.patch.object(sys, "argv", ["verify_tier.py", "--build-sim"]), \
                contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            vt.main()
        self.assertNotEqual(cm.exception.code, 0)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"COLUMNS": "200"}), \
                mock.patch.object(sys, "argv", ["verify_tier.py", "--help"]), \
                contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            vt.main()
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("generate,robot-spec,robot-legacy_sim,loopback", out.getvalue())
        self.assertNotIn("rust_sim", out.getvalue())
        self.assertNotIn("--build-sim", out.getvalue())

    def test_ladder_runs_spec_legacy_sim_and_loopback_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tier = root / "elsewhere" / "tier.json"
            tier.parent.mkdir(parents=True)
            tier_stories = [{**s, "steps": []} for s in STORIES]
            tier.write_text(json.dumps({"stories": tier_stories}), encoding="utf-8")
            (root / "rust" / "model" / "tests").mkdir(parents=True)
            (root / "tools" / "specgen" / "rust").mkdir(parents=True)
            (root / "build" / "specgen").mkdir(parents=True)
            for name in vt.STAGED:
                (root / "tools" / "specgen" / "rust" / name).write_text("// test\n", encoding="utf-8")

            def fake_run(name: str, cmd: list[str], out: Path, env: dict | None = None, cwd: Path = vt.ROOT) -> int:
                if name == "validate":
                    (out / "validate.log").write_text("integrity errors: 0, stories failed: 0/5\n", encoding="utf-8")
                elif name == "rust":
                    (root / "build" / "specgen" / "rust-divergences.txt").write_text(
                        "5 stories, 40 steps, 0 refused actions, 0 differing\n", encoding="utf-8")
                    (root / "build" / "specgen" / "snapshot-parity.txt").write_text(
                        "5 stories, 45 snapshots, 0 refused actions, 0 differing fields in 0 stories\n"
                        "by field: none\n"
                        "during host requests: 0 frames, 0 differing fields in 0 stories\n", encoding="utf-8")
                return 0

            robot_cmds: list[list[str]] = []

            class FakeProc:
                def __init__(self, cmd: list[str], **kwargs) -> None:
                    robot_cmds.append(cmd)
                    outdir = Path(cmd[cmd.index("--outputdir") + 1])
                    outdir.mkdir(parents=True, exist_ok=True)
                    (outdir / "output.xml").write_text(
                        '<robot><suite><test name="gen.001"><status status="PASS"/></test></suite></robot>',
                        encoding="utf-8",
                    )

                def wait(self) -> int:
                    return 0

            git_ok = mock.Mock(return_value=mock.Mock(stdout="", returncode=0))
            lb_info = {"binary": "/built/loopback", "built": "2026-12-13 20:00:00 UTC", "sources_newer_than_the_binary": []}
            with mock.patch.object(vt, "ROOT", root), mock.patch.object(vt, "TIER", root / "spec" / "stories" / "generated.json"), \
                    mock.patch.object(vt, "run", fake_run), \
                    mock.patch.object(vt, "loopback_report", return_value=dict(lb_info)), \
                    mock.patch.object(vt, "loopback_leg", return_value=mixed()) as lb_leg, \
                    mock.patch.object(vt.subprocess, "run", git_ok), \
                    mock.patch.object(vt.subprocess, "Popen", FakeProc), \
                    mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(sys, "argv", ["verify_tier.py", "--stories", str(tier), "--out", str(root / "out")]), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = vt.main()

            rep = json.loads((root / "out" / "report.json").read_text(encoding="utf-8"))
            md = (root / "out" / "report.md").read_text(encoding="utf-8")
            self.assertEqual(code, 0)
            self.assertEqual(set(rep["robot"]), {"spec", "legacy_sim"})
            self.assertNotIn("rust_sim", rep["robot"])
            self.assertNotIn("sim", rep)
            self.assertEqual(len(robot_cmds), 2)
            self.assertFalse(any("rust_sim" in arg for cmd in robot_cmds for arg in cmd))
            lb_leg.assert_called_once()
            self.assertIn("| Robot spec, firmware-replayable stories | 1 of 1 passed |", md)
            self.assertIn("| Robot legacy_sim, firmware-replayable stories | 1 of 1 passed |", md)
            self.assertIn("| Loopback, firmware-replayable stories | 1 of 3 passed |", md)
            self.assertIn("loopback: /built/loopback, built 2026-12-13 20:00:00 UTC", md)
            self.assertNotIn("simulator:", md)
            self.assertNotIn("rust_sim", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
