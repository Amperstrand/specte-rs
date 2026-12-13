#!/usr/bin/env python3
"""Unit tests for loopback_shadow.py without starting a loopback.

  .venv/bin/python rust/board/tools/test_loopback_shadow.py

Covers every exit code (0 agree, 1 loopback failure, 2 verdict disagreement, 3 not a run with
nothing written), both gate sources (the output.xml of the two Robot executors of the gate and
port/map.json), the exact `; failed:` and `; differs:` output lines, and the line that names the
executors the loopback was compared with. The gate runs no leg of rust_sim since 2026-12-13: a
`robot-rust/output.xml` an earlier gate left is read no further, and an output of one of the two
missing is not a run.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loopback_shadow as shadow  # noqa: E402
import sdcard  # noqa: E402


def write_robot_xml(path: Path, tests: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        f'<test name="{name}"><status status="{status}"/></test>'
        for name, status in tests.items()
    )
    path.write_text(f"<robot><suite>{body}</suite></robot>\n", encoding="utf-8")


def write_gate_dir(root: Path, per_exec: dict[str, dict[str, str]]) -> None:
    for folder, _ in shadow.EXECUTORS:
        write_robot_xml(root / f"robot-{folder}" / "output.xml", per_exec[folder])


class TheVerdicts(unittest.TestCase):
    def _setup_env(self, tmp: Path) -> tuple[Path, Path, Path, Path]:
        loopback = tmp / "loopback"
        loopback.write_text("#!/bin/sh\n", encoding="utf-8")
        sd = tmp / "seed.img"
        sdcard.make(sd, 1)
        stories = tmp / "recorded.json"
        stories.write_text(json.dumps({"stories": [{"id": "s.001"}, {"id": "s.002"}]}), encoding="utf-8")
        out = tmp / "out"
        return loopback, sd, stories, out

    def test_exit_0_when_every_story_passes_and_agrees_with_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {
                "spec": {"s.001": "PASS", "s.002": "PASS"},
                "legacy": {"s.001": "PASS", "s.002": "PASS"},
            })
            judged = {
                "stories": {"s.001": {"ok": True}, "s.002": {"ok": True}},
                "passed": 2, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.2, [0])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            self.assertTrue((out / "result.json").is_file())
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["failures"], [])
            self.assertEqual(result["disagreements"], [])
            self.assertNotIn("; failed:", buf.getvalue())
            self.assertNotIn("; differs:", buf.getvalue())
            # the output names the executors it compared with: the two Robot executors of the gate
            self.assertEqual(buf.getvalue().splitlines()[0],
                             f"compared with: spec, legacy_sim "
                             f"(robot-spec/output.xml, robot-legacy/output.xml under {gate_dir})")
            self.assertEqual(result["compared_with"], ["spec", "legacy_sim"])
            self.assertEqual(result["gate_source"]["executors"], ["spec", "legacy_sim"])

    def test_exit_1_when_a_story_fails_on_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {
                "spec": {"s.001": "PASS", "s.002": "PASS"},
                "legacy": {"s.001": "PASS", "s.002": "PASS"},
            })
            judged = {
                "stories": {
                    "s.001": {"ok": True},
                    "s.002": {"ok": False, "failed_step": 3, "action": "tap", "errors": ["expected 'Settings'"]},
                },
                "passed": 1, "failed": 1, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.2, [1])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 1)
            self.assertIn("; failed: s.002: step 3 tap: expected 'Settings'", buf.getvalue())
            self.assertIn("; differs: s.002: gate pass on legacy_sim, spec, loopback fail", buf.getvalue())

    def test_exit_2_when_verdicts_disagree_without_loopback_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {
                "spec": {"s.001": "PASS", "s.002": "FAIL"},
                "legacy": {"s.001": "PASS", "s.002": "PASS"},
            })
            judged = {
                "stories": {"s.001": {"ok": True}, "s.002": {"ok": True}},
                "passed": 2, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [0])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 2)
            self.assertIn("; differs: s.002: gate fail on spec, loopback pass", buf.getvalue())
            self.assertNotIn("; failed:", buf.getvalue())

    def test_exit_2_when_loopback_skips_a_gate_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {
                "spec": {"s.001": "PASS", "s.002": "PASS"},
                "legacy": {"s.001": "PASS", "s.002": "PASS"},
            })
            judged = {
                "stories": {
                    "s.001": {"ok": True},
                    "s.002": {"ok": "skip", "skipped_at": 2, "reason": "needs sd"},
                },
                "passed": 1, "failed": 0, "skipped": 1, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [0])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 2)
            self.assertIn("; differs: s.002: gate pass on legacy_sim, spec, loopback skip", buf.getvalue())

    def test_port_map_fallback_works(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            port_map = tmp / "map.json"
            port_map.write_text(json.dumps({
                "evidence": {"gate_run": "2026-12-12T06:50:21+01:00"},
                "states": {"st.a": {"tests": ["s.001", "s.002"]}},
            }), encoding="utf-8")
            judged = {
                "stories": {"s.001": {"ok": True}, "s.002": {"ok": True}},
                "passed": 2, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [0])), \
                    contextlib.redirect_stdout(io.StringIO()):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--port-map", str(port_map), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(result["gate_source"]["source"], "port_map")
            self.assertEqual(result["compared_with"], ["spec", "legacy_sim"])

    def test_the_output_of_the_rust_sim_leg_is_read_no_further(self) -> None:
        """The gate runs no leg of rust_sim: what an earlier gate left under robot-rust/ is not a
        third verdict, whatever it says."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {
                "spec": {"s.001": "PASS", "s.002": "PASS"},
                "legacy": {"s.001": "PASS", "s.002": "PASS"},
            })
            write_robot_xml(gate_dir / "robot-rust" / "output.xml", {"s.001": "FAIL", "s.002": "FAIL"})
            self.assertEqual(shadow.missing_outputs(gate_dir), [])
            verdicts = shadow.read_gate_verdicts(gate_dir)
            self.assertEqual(verdicts, {"s.001": {"spec": "pass", "legacy_sim": "pass"},
                                        "s.002": {"spec": "pass", "legacy_sim": "pass"}})
            judged = {
                "stories": {"s.001": {"ok": True}, "s.002": {"ok": True}},
                "passed": 2, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.2, [0])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            self.assertNotIn("differs", buf.getvalue())
            self.assertNotIn("rust_sim", buf.getvalue())

    def test_one_of_the_two_outputs_missing_is_not_a_run(self) -> None:
        """The gate ran no leg of one of the two: nothing to compare with, nothing written, and
        the answer says which output is missing."""
        for folder, missing in (("spec", "robot-legacy/output.xml"), ("legacy", "robot-spec/output.xml")):
            with self.subTest(case=f"missing {missing}"), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                loopback, sd, stories, out = self._setup_env(tmp)
                gate_dir = tmp / "gate"
                write_robot_xml(gate_dir / f"robot-{folder}" / "output.xml", {"s.001": "PASS"})
                self.assertEqual(shadow.missing_outputs(gate_dir), [missing])
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = shadow.main([
                        "--loopback", str(loopback), "--sd", str(sd),
                        "--gate-dir", str(gate_dir), "--stories", str(stories), "--out", str(out),
                    ])
                self.assertEqual(rc, 3)
                self.assertFalse(out.exists())
                self.assertEqual(err.getvalue().strip(),
                                 f"not a run: gate output.xml missing under {gate_dir} ({missing}): "
                                 "the gate did not run on spec, legacy_sim")

    def test_a_story_the_loopback_fails_and_both_others_pass_is_a_difference(self) -> None:
        """What the step refuses: the gate passes a story on its two Robot executors and the
        loopback fails it. The exit code is that of the failure (1), and the line says that the
        gate passed it on both."""
        self.assertEqual(shadow.gate_overall({"spec": "pass", "legacy_sim": "pass"}), ("pass", ["legacy_sim", "spec"]))
        self.assertEqual(shadow.gate_overall({"spec": "pass", "legacy_sim": "fail"}), ("fail", ["legacy_sim"]))
        self.assertEqual(shadow.gate_overall({"spec": "pass"}), ("pass", ["spec"]))
        self.assertEqual(shadow.gate_overall({"spec": "pass", "legacy_sim": "skip"}), ("skip", ["legacy_sim"]))
        self.assertEqual(shadow.gate_overall({}), ("unknown", []))
        result = shadow.compare(
            [{"file": "recorded.json", "ids": ["s.002"], "judged": {"stories": {"s.002": {"ok": False}}}, "seconds": 1.0, "codes": [1]}],
            {"s.002": {"spec": "pass", "legacy_sim": "pass"}},
        )
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual([item["line"] for item in result["failures"]],
                         ["; failed: s.002: failed"])
        self.assertEqual([item["line"] for item in result["disagreements"]],
                         ["; differs: s.002: gate pass on legacy_sim, spec, loopback fail"])

    def test_exit_3_not_a_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {"spec": {}, "legacy": {}})

            cases = [
                ("missing loopback", ["--loopback", str(tmp / "no-bin"), "--sd", str(sd), "--gate-dir", str(gate_dir)]),
                ("missing card", ["--loopback", str(loopback), "--sd", str(tmp / "no.img"), "--gate-dir", str(gate_dir)]),
                ("missing gate xml", ["--loopback", str(loopback), "--sd", str(sd), "--gate-dir", str(tmp / "empty-gate")]),
                ("missing port map", ["--loopback", str(loopback), "--sd", str(sd), "--port-map", str(tmp / "no-map.json")]),
            ]
            for label, args in cases:
                with self.subTest(case=label), contextlib.redirect_stderr(io.StringIO()):
                    rc = shadow.main([*args, "--stories", str(stories), "--out", str(out)])
                    self.assertEqual(rc, 3)
                    self.assertFalse(out.exists(), f"{label} must not write anything")

    def test_no_gate_judges_the_stories_alone(self) -> None:
        """A tier no gate judged (the ladder of tools/specgen): nothing beside the run, and the exit status says what failed."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            judged = {
                "stories": {
                    "s.001": {"ok": True},
                    "s.002": {"ok": False, "failed_step": 3, "action": {"do": "click"}, "errors": ["expected 'Settings'"]},
                },
                "passed": 1, "failed": 1, "skipped": 0, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [1])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--no-gate", "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 1)
            self.assertIn("; failed: s.002: step 3 {'do': 'click'}: expected 'Settings'", buf.getvalue())
            self.assertNotIn("; differs:", buf.getvalue())
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(result["gate_source"], {"source": "none", "stories": 0})
            self.assertEqual(result["stories"]["s.001"], {"file": "recorded.json", "loopback": "pass", "loopback_reason": "",
                                                          "gate": None, "gate_executors": [], "agrees": None})

    def test_no_gate_exits_0_when_nothing_failed(self) -> None:
        """A story the loopback skipped is not a failure here: no gate says it passed there."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            judged = {
                "stories": {"s.001": {"ok": True}, "s.002": {"ok": "skip", "skipped_at": 2, "reason": "needs sd"}},
                "passed": 1, "failed": 0, "skipped": 1, "not_judged": 0, "pacing": ["events"],
            }
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [0])), \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--no-gate", "--stories", str(stories), "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(result["stories"]["s.002"]["loopback"], "skip")
            self.assertEqual(result["stories"]["s.002"]["loopback_reason"], "step 2 needs sd")

    def test_no_gate_goes_with_neither_a_gate_dir_nor_a_port_map(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            for beside in (["--gate-dir", str(tmp / "gate")], ["--port-map", str(tmp / "map.json")]):
                with self.subTest(beside=beside[0]), contextlib.redirect_stderr(io.StringIO()), \
                        mock.patch.object(shadow.ls, "run_suite", side_effect=AssertionError("a shard ran")):
                    with self.assertRaises(SystemExit) as ended:
                        shadow.main(["--loopback", str(loopback), "--sd", str(sd), "--no-gate", *beside,
                                     "--stories", str(stories), "--out", str(out)])
                    self.assertEqual(ended.exception.code, 2)
            self.assertFalse(out.exists())

    def test_only_runs_the_stories_named(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {"spec": {"s.001": "PASS"}, "rust": {"s.001": "PASS"}, "legacy": {"s.001": "PASS"}})
            judged = {"stories": {"s.001": {"ok": True}}, "passed": 1, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": ["events"]}
            buf = io.StringIO()
            with mock.patch.object(shadow.ls, "run_suite", return_value=(judged, 1.0, [0])) as ran, \
                    contextlib.redirect_stdout(buf):
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--only", "s.001", "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(ran.call_args.args[3], ["s.001"])
            self.assertEqual(list(json.loads((out / "result.json").read_text(encoding="utf-8"))["stories"]), ["s.001"])

    def test_only_naming_a_story_of_no_file_is_not_a_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            loopback, sd, stories, out = self._setup_env(tmp)
            gate_dir = tmp / "gate"
            write_gate_dir(gate_dir, {"spec": {}, "rust": {}, "legacy": {}})
            with mock.patch.object(shadow.ls, "run_suite", side_effect=AssertionError("a shard ran")), \
                    contextlib.redirect_stderr(io.StringIO()) as said:
                rc = shadow.main([
                    "--loopback", str(loopback), "--sd", str(sd),
                    "--gate-dir", str(gate_dir), "--stories", str(stories), "--only", "s.001", "gen.404", "--out", str(out),
                ])
            self.assertEqual(rc, 3)
            self.assertIn("not a run: --only names stories that are in none of the files: gen.404", said.getvalue())
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
