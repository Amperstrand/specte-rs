#!/usr/bin/env python3
"""What tools/timings.py reads, on small files written for the purpose.

  .venv/bin/python tools/test_timings.py

The files have what the real ones have: a Robot output with two stories, one of them failed
and one holding a keyword inside another; the `test result` lines of cargo; the first and the
last line of the gate's log; a record of the journeys on the board; the log of a story suite.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import timings  # noqa: E402

START = "2026-12-10T14:31:50.000000"


def keyword(name: str, seconds: float, held=()) -> str:
    inner = "".join(keyword(n, s) for n, s in held)
    return (f'<kw name="{name}" library="X"><status status="PASS" start="{START}" '
            f'elapsed="{seconds:.6f}"></status>{inner}</kw>')


def output(start: str, suite_seconds: float, stories) -> str:
    """A Robot output. `stories` is (name, verdict, seconds, [(keyword, seconds, held)])."""
    body = ""
    for name, verdict, seconds, keywords in stories:
        body += (f'<test id="t" name="{name}"><status status="{verdict}" start="{START}" '
                 f'elapsed="{seconds:.6f}"></status>' + "".join(keyword(*k) for k in keywords) + "</test>")
    return ('<robot generator="Robot 7.0"><suite name="Generated" id="s1">'
            f'<status status="PASS" start="{start}" elapsed="{suite_seconds:.6f}"></status>{body}</suite></robot>')


class Reads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.build = Path(tmp.name) / "build"
        self.build.mkdir()

    def write(self, name: str, text: str) -> Path:
        path = self.build / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_a_keyword_that_holds_others_counts_for_its_own_time(self):
        path = self.write("robot-spec/output.xml", output(START, 6.5, [
            ("one.story", "PASS", 2.5, [("Start Device", 0.3), ("Run Keywords", 2.2, [("Stop Device", 2.0)])]),
            ("two.story", "FAIL", 4.0, [("Click Button", 4.0)]),
        ]))
        run = timings.read_robot(path)
        self.assertEqual(run["seconds"], 6.5)
        self.assertEqual(run["start"], START)
        self.assertEqual(run["stories"], {"one.story": 2.5, "two.story": 4.0})
        self.assertEqual((run["count"], run["failed"]), (2, ["two.story"]))
        self.assertAlmostEqual(run["keywords"]["Run Keywords"], 0.2)
        self.assertAlmostEqual(run["keywords"]["Stop Device"], 2.0)
        self.assertAlmostEqual(sum(run["keywords"].values()), 6.5)  # the parts add up to the suite
        self.assertEqual(run["robots"], 1)

    def test_a_leg_on_several_robots_is_one_run(self):
        several = output(START, 25.1, [("a", "PASS", 20.0, [("Click Button", 5.0), ("Device Should Show", 15.0)])])
        path = self.write("robot-legacy/output.xml", several.replace(
            '<robot generator="Robot 7.0">', f'<robot generator="Robot 7.0" shards="4">'))
        run = timings.read_robot(path)
        self.assertEqual((run["robots"], run["seconds"], run["count"]), (4, 25.1, 1))
        gate = {"mode": "all", "at": START, "result": "PASS", "began": dt.datetime.fromisoformat(START),
                "executors": {"legacy_sim": run}, "cargo": None}
        lines = timings.report(gate, 5)
        self.assertTrue(lines[1].endswith("   1 stories, 0 failed,    25.10 s on 4 Robots at once   median 20.000 s"), lines[1])
        # the share of a keyword is of the sum of the stories (they ran at once), not of the leg
        self.assertIn("Device Should Show 15.0 s (75%)", lines[3])
        self.assertTrue(lines[0].endswith("PASS, about 25.1 s to the end of its last Robot suite"))

    def test_cargo_and_the_gate(self):
        self.write("gate-cargo-test.log", "noise\n"
                   "test result: ok. 11 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 17.64s\n"
                   "test result: ok. 2334 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.74s\n")
        cargo = timings.read_cargo(self.build / "gate-cargo-test.log")
        self.assertEqual([binary["passed"] for binary in cargo["binaries"]], [11, 2334])
        self.assertAlmostEqual(cargo["seconds"], 18.38)
        self.assertIsNone(timings.read_cargo(self.build / "elsewhere.log"))
        self.write("gate.log", "gate run mode=all at=2026-12-10T14:31:11+01:00\n\n== gate result: PASS\n")
        self.write("robot-spec/output.xml", output("2026-12-10T14:31:12.000000", 0.95, [("a", "PASS", 0.95, [])]))
        self.write("robot-legacy/output.xml", output("2026-12-10T14:31:43.175316", 6.44, [("b", "PASS", 6.44, [])]))
        # what a gate of an earlier tree left: the leg of rust_sim, which the gate no longer runs
        self.write("robot-rust/output.xml", output("2026-12-10T15:31:43.175316", 60.44, [("c", "PASS", 60.44, [])]))
        run = timings.load_run(self.build)
        self.assertEqual((run["mode"], run["result"], run["at"]), ("all", "PASS", "2026-12-10T14:31:11+01:00"))
        self.assertEqual(sorted(run["executors"]), ["legacy_sim", "spec"])
        # the last suite ends at 14:31:49.615316, 38.6 s after the first line of the gate: the
        # output of the leg that is gone would have said an hour later
        self.assertEqual(timings.gate_seconds(run["began"], run["executors"].values()), 38.6)
        self.assertEqual(timings.gate_seconds(run["began"], [None]), None)
        lines = timings.report(run, 5)
        self.assertTrue(lines[0].endswith("PASS, about 38.6 s to the end of its last Robot suite"))
        self.assertTrue(any(line.startswith("cargo test  ") and "15" not in line and "2 test binaries" in line for line in lines))
        self.assertFalse(any("rust_sim" in line for line in lines))
        self.assertNotIn("rust_sim", json.dumps(timings.make_record(run, timings.tree())))
        (self.build / "robot-legacy" / "output.xml").unlink()
        run = timings.load_run(self.build)
        self.assertIsNone(run["executors"]["legacy_sim"])
        self.assertTrue(any(line.startswith("legacy_sim") and line.endswith("no output in build/")
                            for line in timings.report(run, 5)))

    def test_without_a_gate_it_says_so(self):
        with self.assertRaises(ValueError):
            timings.load_run(self.build)
        self.write("gate.log", "not a gate log\n")
        with self.assertRaises(ValueError):
            timings.read_gate(self.build / "gate.log")


class Records(unittest.TestCase):
    OLD = {"at": "t1", "executors": {
        "legacy_sim": {"seconds": 100.0, "stories": {"a": 10.0, "b": 1.0, "c": 0.5, "gone": 2.0}},
        "rust_sim": {"seconds": 6.0, "stories": {"a": 1.0}}}}
    NEW = {"at": "t2", "executors": {
        "legacy_sim": {"seconds": 121.0, "stories": {"a": 12.5, "b": 1.1, "c": 1.2, "new": 3.0}},
        "spec": {"seconds": 1.0, "stories": {}}}}

    def test_what_moved_is_named_and_the_rest_is_not(self):
        lines, slower = timings.compare(self.OLD, self.NEW)
        self.assertEqual(slower, ["legacy_sim"])
        self.assertTrue(any("100.00 s ->   121.00 s   +21.0%" in line for line in lines))
        moved = [line for line in lines if line.startswith("stories slower by more than 20% and 0.5 s: 2")]
        self.assertEqual(len(moved), 1)
        self.assertIn("a on legacy_sim 10.00 s -> 12.50 s (+25%)", moved[0])
        self.assertIn("c on legacy_sim 0.50 s -> 1.20 s (+140%)", moved[0])
        self.assertNotIn(" b on ", moved[0])
        self.assertTrue(any(line == "stories faster by more than 20% and 0.5 s: 0" for line in lines))
        self.assertTrue(any(line == "stories new in this run: 1: new on legacy_sim" for line in lines))
        self.assertTrue(any(line == "stories not in this run: 1: gone on legacy_sim" for line in lines))
        self.assertTrue(any(line.startswith("spec ") and line.endswith(" is new in this run") for line in lines))
        self.assertTrue(any(line.startswith("rust_sim ") and line.endswith(" is not in this run") for line in lines))
        self.assertEqual(timings.compare(self.NEW, self.NEW)[0], [
            "legacy_sim    121.00 s ->   121.00 s   +0.0%", "spec            1.00 s ->     1.00 s   +0.0%",
            "stories slower by more than 20% and 0.5 s: 0", "stories faster by more than 20% and 0.5 s: 0",
            "stories new in this run: 0", "stories not in this run: 0"])

    def test_only_a_gate_that_passed_is_recorded_and_a_slow_one_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "build"
            (build / "robot-spec").mkdir(parents=True)
            saved, timings.BUILD = timings.BUILD, build
            self.addCleanup(setattr, timings, "BUILD", saved)
            gate, suite = build / "gate.log", build / "robot-spec" / "output.xml"
            book = Path(tmp) / "perf" / "timings.jsonl"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                gate.write_text("gate run mode=all at=2026-12-10T14:31:11+01:00\n== gate result: FAIL\n")
                suite.write_text(output("2026-12-10T14:31:12.000000", 1.0, [("a", "PASS", 1.0, [])]))
                self.assertEqual(timings.main(["--record", str(book)]), 2)
                gate.write_text("gate run mode=all at=2026-12-10T14:31:11+01:00\n== gate result: PASS\n")
                suite.write_text(output("2026-12-10T14:31:12.000000", 1.0, [("a", "FAIL", 1.0, [])]))
                self.assertEqual(timings.main(["--record", str(book)]), 2)
                self.assertFalse(book.exists())
                suite.write_text(output("2026-12-10T14:31:12.000000", 1.0, [("a", "PASS", 1.0, [])]))
                self.assertEqual(timings.main(["--record", str(book)]), 0)
                lines = book.read_text().splitlines()
                self.assertEqual(len(lines), 1)
                record = json.loads(lines[0])
                self.assertEqual(record["executors"], {"spec": {"seconds": 1.0, "stories": {"a": 1.0}}})
                self.assertEqual((record["gate_seconds"], record["mode"], record["at"]), (2.0, "all", "2026-12-10T14:31:11+01:00"))
                self.assertIn("commit", record)
                self.assertIn("dirty", record)
                suite.write_text(output("2026-12-10T14:31:12.000000", 2.0, [("a", "PASS", 2.0, [])]))
                self.assertEqual(timings.main(["--against", str(book), "--max-slower", "10"]), 1)
                self.assertEqual(timings.main(["--against", str(book), "--max-slower", "150"]), 0)
                self.assertEqual(timings.main(["--against", str(book)]), 0)  # a comparison alone never fails
                self.assertEqual(len(book.read_text().splitlines()), 1)  # nothing was added by a comparison

    def test_the_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            experiments = Path(tmp)
            (experiments / "a").mkdir()
            (experiments / "b").mkdir()

            def journeys(began, target, seconds, ok):
                return json.dumps({"began": began, "target": target, "identity": {"image": {"crc32": "0x1"}},
                                   "journeys": [{"name": "recover", "seconds": seconds, "ok": ok},
                                                {"name": "export", "seconds": 20, "ok": True}]})

            (experiments / "b" / "journey.json").write_text(journeys("2026-12-10T07:15:29Z", "rfc2217://small:1", 35.9, True))
            (experiments / "a" / "journey-loopback.json").write_text(journeys("2026-12-09T20:28:01Z", "loopback://", 35.7, False))
            (experiments / "a" / "not-a-record.json").write_text("[1, 2, 3]")
            runs = timings.board_runs(experiments)
            self.assertEqual([(run["began"][:10], run["kind"], run["image"]) for run in runs],
                             [("2026-12-09", "loopback", "0x1"), ("2026-12-10", "board", "0x1")])
            table = timings.board_table(runs)
            self.assertEqual(len(table), 4)
            self.assertIn("35.7!", table[2])
            self.assertIn("35.9 ", table[3])
            self.assertIn("   55.9", table[3])
            self.assertTrue(table[1].endswith("   recover     export   total"))

            (experiments / "b" / "edges.log").write_text(
                "board: no SD card\nedge.001  PASS 4/4 steps    4.8 s\n"
                "edge.002  SKIP 6/8 steps    7.8 s  step 6 needs an SD card\nedge.003 FAIL 1/2 steps    1.0 s\n")
            (experiments / "b" / "console.log").write_text("edge.001  PASS 4/4 steps    4.8 s\n")
            suites = timings.board_suites(experiments)
            self.assertEqual(len(suites), 1)
            self.assertEqual((suites[0]["pass"], suites[0]["skip"], suites[0]["fail"]), (1, 1, 1))
            self.assertAlmostEqual(suites[0]["seconds"], 13.6)
            self.assertTrue(timings.board_suite_lines(suites)[1].startswith("b/edges.log: 3 stories, 1 pass, 1 skipped, 1 failed, 13.6 s"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(timings.main(["--board"]), 0)


if __name__ == "__main__":
    unittest.main()
