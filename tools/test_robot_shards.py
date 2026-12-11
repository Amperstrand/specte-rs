#!/usr/bin/env python3
"""What tools/robot_shards.py does, on small files written for the purpose and on a tiny suite
run by the real Robot with no device.

  .venv/bin/python tools/test_robot_shards.py

The files have what the real ones have: a Robot output whose tests start a device, with a
keyword and a message in each and a suite teardown; the traces a shard wrote; the log of a
gate. The suite the real Robot runs uses `Sleep`, `Log` and `Fail` of the standard library
only, so it needs no simulator, no network namespace and no hardware.
"""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import io
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from robot.errors import DataError  # noqa: E402

import manifest  # noqa: E402
import robot_shards as shards  # noqa: E402
import timings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ROBOT = str(ROOT / ".venv" / "bin" / "robot")
GEN = "Robot 7.5.1 (Python 3.12.3 on linux)"
T0 = "2026-12-10T20:18:28.170128"
SOURCE = "/checkout/tests/robot/generated/a.robot"
SUMMARY = re.compile(r"^\d+ tests, \d+ passed, (?:(\d+) skipped, )?\d+ failed$")


def moment(seconds: float) -> str:
    return (dt.datetime.fromisoformat(T0) + dt.timedelta(seconds=seconds)).isoformat()


def test(name: str, verdict="PASS", seconds=1.0, start=T0, device="spec") -> str:
    """A test as Robot writes one: the keywords with their messages, the status last."""
    return (f'<test id="s1-s1-t1" name="{name}" line="11">'
            f'<kw name="Start Device" owner="specter_harness.keywords.SpecterLibrary" type="SETUP">'
            f'<msg time="{start}" level="INFO">Starting device target={device} network=regtest</msg>'
            f'<status status="PASS" start="{start}" elapsed="0.100000"></status></kw>'
            f'<status status="{verdict}" start="{start}" elapsed="{seconds:.6f}"></status></test>')


def suite(name: str, inner: str, verdict="PASS", start=T0, seconds=3.0) -> str:
    return (f'<suite id="s1-s1" name="{name}" source="{SOURCE}"><doc>The stories of {name}.</doc>{inner}'
            f'<kw name="Stop Device" owner="specter_harness.keywords.SpecterLibrary" type="TEARDOWN">'
            f'<status status="PASS" start="{start}" elapsed="0.200000"></status></kw>'
            f'<status status="{verdict}" start="{start}" elapsed="{seconds:.6f}"></status></suite>')


def output(children: str, start=T0, seconds=10.0, generator=GEN, verdict="PASS") -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<robot generator="{generator}" generated="2026-12-10T20:18:28.169389" rpa="false" schemaversion="5">\n'
            f'<suite id="s1" name="Generated" source="/checkout/tests/robot/generated">{children}'
            f'<status status="{verdict}" start="{start}" elapsed="{seconds:.6f}"></status></suite>\n</robot>\n')


class Dealing(unittest.TestCase):
    def test_by_the_seconds_where_there_are_and_else_in_the_order_of_the_suites(self):
        dealt = shards.deal(["a", "b", "c", "d", "e"], 2, {"a": 10, "b": 9, "c": 8, "d": 7, "e": 1})
        self.assertEqual(dealt, [["a", "d", "e"], ["b", "c"]])   # 18 s and 17 s: the longest goes where the least is loaded
        self.assertEqual(shards.deal(list("abcdef"), 3), [["a", "d"], ["b", "e"], ["c", "f"]])
        # a test the last gate did not run counts for nothing: it goes where nothing is loaded
        self.assertEqual(shards.deal(["new", "old"], 2, {"old": 5.0}), [["old"], ["new"]])
        self.assertEqual(shards.deal([], 3), [])
        self.assertTrue(all(shards.deal(names, robots)) for robots in (1, 4) for names in (["a", "b"], ["a"], ["x"] * 30))

    def test_nothing_lost_nothing_twice_and_fewer_robots_when_fewer_tests(self):
        names = [f"story.{number:03d}" for number in range(40)]
        seconds = {name: (at * 7919 % 101) / 10 for at, name in enumerate(names)}
        for robots in (1, 2, 3, 4, 9):
            dealt = shards.deal(names, robots, seconds)
            flat = [name for group in dealt for name in group]
            self.assertEqual(sorted(flat), sorted(names))
            self.assertEqual(len(flat), len(set(flat)))
            self.assertEqual(len(dealt), min(robots, 4, len(names)))
        loads = [sum(seconds[name] for name in group) for group in shards.deal(names, 4, seconds)]
        self.assertLess(max(loads) - min(loads), max(seconds.values()))   # balanced to within one test
        self.assertEqual(shards.deal(["a", "b"], 4), [["a"], ["b"]])
        self.assertEqual(shards.deal(["a"], 4), [["a"]])
        self.assertEqual(shards.deal(["a", "b", "a"], 2), [["a"], ["b"]])   # a name twice in the sources is dealt once

    def test_what_robot_is_asked_matches_that_name_alone(self):
        from robot.model.filter import NamePatterns
        for name in ("crawl.001", "legacy[1] * menu? ]", "edge.007"):
            pattern = NamePatterns(shards.literal(name))
            self.assertTrue(pattern.match(name, f"Generated.{name}"), name)
            for other in (name + "x", name.replace("[", "("), name.replace("*", "+"), name.replace(".", "x")):
                if other != name:
                    self.assertFalse(pattern.match(other, f"Generated.{other}"), (name, other))
        self.assertEqual(shards.literal("a[1]*x?y]"), "a[[]1[]][*]x[?]y[]]")
        # the bare name is a pattern to Robot: `a[1]` is the two-character name `a1`
        self.assertTrue(NamePatterns("a[1]").match("a1", "Generated.a1"))
        self.assertFalse(NamePatterns(shards.literal("a[1]")).match("a1", "Generated.a1"))


class Sources(unittest.TestCase):
    def test_the_tests_of_the_sources_as_robot_reads_them_in_the_order_of_the_suites(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "B.robot").write_text(
                "*** Settings ***\nDocumentation     The second suite.\nLibrary           Collections\n\n"
                "*** Test Cases ***\ntwo.a\n    [Tags]    b\n    Log    1\n# a comment\ntwo.b\n    Log    2\n")
            (folder / "a.robot").write_text("*** Variables ***\n${X}    1\n\n*** Test Cases ***\none.a\n    Log    ${X}\n")
            (folder / "notes.txt").write_text("not a suite\n")
            (folder / "nested").mkdir()
            (folder / "nested" / "c.robot").write_text("*** Test Cases ***\nthree.a\n    Log    3\n")
            self.assertEqual(shards.tests_of([folder]), ["one.a", "two.a", "two.b"])
            self.assertEqual(shards.tests_of([folder / "a.robot"]), ["one.a"])
            self.assertEqual([path.name for path in shards.sources([folder])], ["a.robot", "B.robot"])
            with self.assertRaises(DataError):   # as Robot itself: a source that is not there
                shards.tests_of([folder / "missing.robot"])

    def test_the_seconds_of_an_output_that_was_there_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.xml"
            path.write_text(output(test("a", seconds=2.5) + test("b", seconds=0.25) + test("a", seconds=1.0), seconds=99))
            self.assertEqual(shards.seconds_of(path), {"a": 3.5, "b": 0.25})
            self.assertEqual(shards.seconds_of(Path(tmp) / "none.xml"), {})
            path.write_text("<robot><suite>")
            self.assertEqual(shards.seconds_of(path), {})


class Reading(unittest.TestCase):
    """Several outputs of Robot as one run, and the one output that stands for it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        a_first = suite("A", test("one.a", seconds=2.0), seconds=5.0)
        b_first = suite("B", test("two.a", "FAIL", 3.0) + test("two.c", seconds=1.0), "FAIL", seconds=4.0)
        self.a_second = suite("A", test("one.b", seconds=4.0, start=moment(1)), seconds=4.0, start=moment(1))
        self.b_second = suite("B", test("two.b", seconds=5.0, start=moment(1)), seconds=5.0, start=moment(1))
        self.first = self.shard("shard-0.xml", output(a_first + b_first, seconds=8.0))
        self.second = self.shard("shard-1.xml", output(self.a_second + self.b_second, start=moment(1), seconds=10.0))
        self.tests = ["one.a", "one.b", "two.a", "two.b", "two.c"]

    def shard(self, name: str, text: str) -> Path:
        path = self.folder / name
        path.write_text(text)
        return path

    def test_several_outputs_as_one_run(self):
        root, counts = shards.combine([self.first, self.second], self.tests)
        self.assertEqual(counts, {"tests": 5, "passed": 4, "failed": 1, "skipped": 0, "other": 0})
        self.assertEqual((root.get("shards"), root.get("generator"), root.get("rpa"), root.get("schemaversion")),
                         ("2", f"tools/robot_shards.py over {GEN}", "false", "5"))
        whole = root.find("suite")
        # the run began when the first Robot began and ended when the last one ended: T0 + 11 s
        self.assertEqual([whole.find("status").get(key) for key in ("status", "start", "elapsed")], ["FAIL", T0, "11.000000"])
        self.assertEqual([(node.get("id"), node.get("name")) for node in whole.findall("suite")], [("s1-s1", "A"), ("s1-s2", "B")])
        self.assertEqual([(node.get("id"), node.get("name")) for node in whole.iter("test")], [
            ("s1-s1-t1", "one.a"), ("s1-s1-t2", "one.b"), ("s1-s2-t1", "two.a"), ("s1-s2-t2", "two.b"), ("s1-s2-t3", "two.c")])
        first, second = whole.findall("suite")
        self.assertEqual([first.find("status").get(key) for key in ("status", "start", "elapsed")], ["PASS", T0, "5.000000"])
        self.assertEqual([second.find("status").get(key) for key in ("status", "start", "elapsed")], ["FAIL", T0, "6.000000"])
        # every test is the one its Robot wrote, keywords and messages with it (its id is the one
        # it has in the order of the tree); each suite keeps the teardown each Robot ran
        written = {node.get("name"): node for path in (self.first, self.second) for node in ET.parse(path).getroot().iter("test")}
        for node in whole.iter("test"):
            origin = copy.deepcopy(written[node.get("name")])
            origin.set("id", node.get("id"))
            self.assertEqual(ET.tostring(node), ET.tostring(origin), node.get("name"))
        self.assertEqual(len(first.findall("kw")), 2)
        self.assertEqual(first.find("doc").text, "The stories of A.")
        self.assertEqual(shards.summary(counts), "5 tests, 4 passed, 1 failed")

    def test_a_test_lost_run_twice_or_not_of_the_sources_is_refused(self):
        for name, said, other in (
                ("lost", "two.b", output(self.a_second, start=moment(1), seconds=4.0)),
                ("run twice", "one.a", output(self.a_second + test("one.a", seconds=9.0) + self.b_second, start=moment(1), seconds=10.0)),
                ("not in the sources", "three.a", output(self.a_second + test("three.a") + self.b_second, start=moment(1), seconds=10.0))):
            with self.assertRaises(shards.Refused) as refused:
                shards.combine([self.first, self.shard("other.xml", other)], self.tests)
            self.assertIn(name, str(refused.exception))
            self.assertIn(said, str(refused.exception))

    def test_an_output_that_is_none_is_refused(self):
        nothing = self.folder / "nowhere.xml"
        broken = self.shard("broken.xml", "<robot><suite>")
        bare = self.shard("bare.xml", "<robot><suite id='s1' name='Generated'><test id='t' name='one.a'/></suite></robot>")
        older = self.shard("older.xml", self.second.read_text().replace(GEN, "Robot 7.0.1 (Python 3.11.9 on linux)"))
        for paths, said in (([self.first, nothing], "nowhere.xml"), ([self.first, broken], "broken.xml"),
                            ([self.first, bare], "no suite with a status"), ([self.first, older], "one Robot")):
            with self.assertRaises(shards.Refused) as refused:
                shards.combine(paths, self.tests)
            self.assertIn(said, str(refused.exception))
        # a Robot that ran nothing of what it was dealt: the run is not whole
        with self.assertRaisesRegex(shards.Refused, "lost.*one.b"):
            shards.combine([self.first, self.shard("empty.xml", output("", seconds=0.0))], self.tests)

    def test_the_line_robot_prints_and_a_skip_is_never_a_pass(self):
        self.assertEqual(shards.summary({"tests": 72, "passed": 72, "failed": 0, "skipped": 0, "other": 0}),
                         "72 tests, 72 passed, 0 failed")
        self.assertEqual(shards.summary({"tests": 38, "passed": 35, "failed": 0, "skipped": 3, "other": 0}),
                         "38 tests, 35 passed, 3 skipped, 0 failed")
        skipped = self.shard("skipped.xml", output(test("one.a", "SKIP") + test("one.b", seconds=0.5, start=moment(1)), start=moment(1), seconds=0.5))
        rest = self.shard("rest.xml", output(test("two.a") + test("two.b") + test("two.c")))
        root, counts = shards.combine([skipped, rest], self.tests)
        self.assertEqual((counts["skipped"], root.find("suite").find("status").get("status")), (1, "PASS"))
        only = self.shard("only.xml", output(test("one.a", "SKIP")))
        alone, counts = shards.combine([only], ["one.a"])
        self.assertEqual((counts["passed"], counts["skipped"], alone.find("suite").find("status").get("status")), (0, 1, "SKIP"))

    def test_devices_started_with_another_executor_than_the_command_asks_for_are_refused(self):
        self.assertEqual(shards.executor_of(["robot", "--log", "NONE", "--variable", "SPECTER_TARGET:legacy_sim", "x"]), "legacy_sim")
        self.assertEqual(shards.executor_of(["robot", "--variable=SPECTER_TARGET:rust_sim", "x"]), "rust_sim")
        self.assertEqual(shards.executor_of(["robot", "-v", "SPECTER_TARGET:spec", "x"]), "spec")
        self.assertIsNone(shards.executor_of(["robot", "--variable", "OTHER:1", "x"]))
        self.assertIsNone(shards.executor_of(["robot", "--variable"]))
        self.assertIsNone(shards.executor_of(["robot", "x"]))
        with self.assertRaisesRegex(shards.Refused, "asks for devices of legacy_sim, and the Robots started: spec$"):
            shards.combine([self.first, self.second], self.tests, executor="legacy_sim")
        self.assertEqual(shards.combine([self.first, self.second], self.tests, executor="spec")[1]["tests"], 5)
        self.assertEqual(shards.combine([self.first, self.second], self.tests)[1]["tests"], 5)   # asked for nothing: nothing to hold
        mixed = self.shard("mixed.xml", output(test("one.a", device="spec") + test("one.b", device="legacy_sim")))
        rest = self.shard("rest.xml", output(test("two.a") + test("two.b") + test("two.c")))
        with self.assertRaisesRegex(shards.Refused, "several executors: legacy_sim, spec"):
            shards.combine([mixed, rest], self.tests)
        with self.assertRaisesRegex(shards.Refused, "several executors: legacy_sim, spec"):
            shards.combine([mixed, rest], self.tests, executor="spec")

    def test_the_traces_of_the_shards_go_under_the_output_that_stands_for_the_run(self):
        root, _ = shards.combine([self.first, self.second], self.tests)
        works = []
        for at, stories in ((0, ("one.a", "two.c")), (1, ("one.b",))):
            works.append(self.folder / "build/shards" / f"shard-{at}")
            for story in stories:
                path = works[-1] / "traces" / "legacy_sim" / f"{story}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('{"story": "%s"}' % story)
        out = self.folder / "build"
        shards.write(out, root, works)
        self.assertEqual(sorted(path.name for path in (out / "traces/legacy_sim").iterdir()), ["one.a.json", "one.b.json", "two.c.json"])
        self.assertEqual((out / "traces/legacy_sim/two.c.json").read_text(), '{"story": "two.c"}')
        self.assertFalse(any((work / "traces").exists() for work in works))
        self.assertEqual(ET.parse(out / "output.xml").getroot().get("shards"), "2")
        for work in works:   # the same trace from two shards
            (work / "traces/legacy_sim").mkdir(parents=True)
            (work / "traces/legacy_sim/one.a.json").write_text("twice")
        with self.assertRaisesRegex(shards.Refused, "one.a.json"):
            shards.write(out, root, works)


class Readers(unittest.TestCase):
    def test_the_manifest_and_the_timings_read_one_run_and_the_shards_are_not_read_twice(self):
        tests = [f"story.{number:03d}" for number in range(72)]
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "build"
            paths = []
            for at in range(4):
                names = tests[at::4]
                text = output("".join(test(name, seconds=0.5, device="legacy_sim") for name in names), start=moment(at), seconds=6.0)
                paths.append(build / "robot-legacy/shards" / f"shard-{at}.xml")
                paths[-1].parent.mkdir(parents=True, exist_ok=True)
                paths[-1].write_text(text)
                (build / "robot-legacy/shards" / f"shard-{at}.txt").write_text("18 tests, 18 passed, 0 failed\n")
                (build / "robot-legacy/shards" / f"shard-{at}").mkdir()
            root, _ = shards.combine(paths, tests)
            shards.write(build / "robot-legacy", root, [build / "robot-legacy/shards" / f"shard-{at}" for at in range(4)])
            (build / "gate.log").write_text(
                "gate run mode=all at=2026-12-10T20:18:27+01:00\n\n== Robot: target=spec\n72 tests, 72 passed, 0 failed\n\n"
                "== Robot: target=legacy_sim\n"
                "shard 0 of 4: 18 tests, 18 passed, 0 failed; exit 0; 6.0 s\nshard 1 of 4: 18 tests, 18 passed, 0 failed; exit 0; 6.0 s\n"
                "72 tests, 72 passed, 0 failed\n\n== gate result: PASS\n")
            (build / "robot-spec").mkdir()
            (build / "robot-spec/output.xml").write_text(output("".join(test(name) for name in tests), seconds=1.0))
            read = manifest.collect(build).manifest()
            legacy = next(entry for entry in read["suites"] if entry["name"] == "legacy_sim")
            self.assertEqual((legacy["tests"], legacy["passed"], legacy["failed"]), (72, 72, 0))
            self.assertEqual(sorted(source.split(":")[0] for source in legacy["from"]), ["gate.log", "robot-legacy/output.xml"])
            self.assertEqual((read["refused"], read["not_of_this_run"]), ([], []))
            run = timings.read_robot(build / "robot-legacy/output.xml")
            self.assertEqual((run["count"], run["failed"], run["robots"], run["seconds"]), (72, [], 4, 9.0))


class TheLeg(unittest.TestCase):
    """The command the gate runs, on the real Robot and a suite with no device."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "suite").mkdir()
        (self.folder / "suite" / "a.robot").write_text(
            "*** Test Cases ***\nslow.one\n    Sleep    0.3\nslow.two\n    [Teardown]    Log    done\n    Sleep    0.3\n")
        self.command = [ROBOT, "--log", "NONE", "--report", "NONE", "--pythonpath", "none"]

    def leg(self, out: Path, command=None, robots=2, last=None, executor=None) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = shards.run(robots, out, last, [str(self.folder / "suite")], command or self.command, executor)
        return code, said.getvalue()

    def ran(self, out: Path) -> list[str]:
        names = []
        for at in range(4):
            if (out / "shards" / f"shard-{at}.xml").is_file():
                names += [node.get("name") for node in ET.parse(out / "shards" / f"shard-{at}.xml").getroot().iter("test")]
        return sorted(names)

    def test_the_leg_passes_and_one_output_stands_for_the_run(self):
        out = self.folder / "out"
        code, said = self.leg(out)
        lines = said.rstrip("\n").split("\n")
        self.assertEqual((code, lines[-1]), (0, "2 tests, 2 passed, 0 failed"))
        self.assertEqual([line for line in lines if SUMMARY.match(line)], lines[-1:])   # Robot's line shape: the union's alone, and last
        self.assertEqual(self.ran(out), ["slow.one", "slow.two"])
        self.assertEqual(sorted(path.name for path in (out / "shards").iterdir()),
                         ["shard-0.txt", "shard-0.xml", "shard-1.txt", "shard-1.xml"])   # this suite writes nothing to its output directory
        self.assertEqual(ET.parse(out / "output.xml").getroot().get("shards"), "2")
        run = timings.read_robot(out / "output.xml")
        self.assertEqual((run["count"], run["failed"], run["robots"]), (2, [], 2))
        each = [timings.read_robot(out / "shards" / f"shard-{at}.xml") for at in (0, 1)]
        # the leg began when the first Robot began: a little longer than the longest shard, which began a little later
        self.assertEqual(run["start"], min(part["start"] for part in each))
        self.assertLessEqual(run["seconds"], max(part["seconds"] for part in each) + 1.0)
        self.assertGreaterEqual(run["seconds"], max(part["seconds"] for part in each))
        self.assertIn("in the order of the suites", said)
        # the second gate is dealt by the seconds the first one left
        code, said = self.leg(out, last=out / "output.xml")
        self.assertEqual((code, self.ran(out)), (0, ["slow.one", "slow.two"]))
        self.assertIn("by the seconds of the last gate", said)

    def test_a_relative_directory_is_taken_from_the_checkout_as_robot_does(self):
        # the gate names build/robot-legacy relative to the checkout, and Robot puts a relative
        # --output under its --outputdir: the first gate of #191 was red for it
        here = os.getcwd()
        os.chdir(self.folder)
        self.addCleanup(os.chdir, here)
        out = Path("build/robot-legacy")
        code, said = self.leg(out, last=out / "output.xml")
        self.assertEqual((code, said.rstrip("\n").split("\n")[-1]), (0, "2 tests, 2 passed, 0 failed"))
        self.assertEqual(self.ran(out), ["slow.one", "slow.two"])
        self.assertTrue((self.folder / out / "output.xml").is_file())
        self.assertFalse((self.folder / out / "shards/shard-0/build").exists())

    def test_a_failing_test_fails_the_leg(self):
        (self.folder / "suite" / "b.robot").write_text("*** Test Cases ***\nfast.one\n    Log    1\nbad.one\n    Fail    on purpose\n")
        out = self.folder / "out"
        code, said = self.leg(out)
        lines = said.rstrip("\n").split("\n")
        self.assertEqual((code, lines[-1]), (1, "4 tests, 3 passed, 1 failed"))
        self.assertEqual([line for line in lines if SUMMARY.match(line)], lines[-1:])
        self.assertIn("bad.one", said)
        self.assertEqual(timings.read_robot(out / "output.xml")["failed"], ["bad.one"])

    def test_a_robot_that_dies_or_one_that_does_not_run_what_it_was_dealt_is_no_pass(self):
        # a Robot killed before it writes its output: nothing stands for the run, and no line in Robot's shape is printed
        dying = ["bash", "-c", 'if [[ "$*" == *slow.one* ]]; then exit 137; fi; exec "$@"', "bash", *self.command]
        code, said = self.leg(self.folder / "dead", dying)
        lines = said.rstrip("\n").split("\n")
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if SUMMARY.match(line)], [])
        self.assertIn("shard-0.xml", lines[-1])
        self.assertFalse((self.folder / "dead" / "output.xml").exists())
        # a Robot asked for slow.two that drops the request runs the whole suite: the run is not whole
        lying = ["bash", "-c", 'while [[ $# -gt 0 ]]; do [[ $1 == --test && $2 == slow.two ]] && shift 2 || { args+=("$1"); shift; }; done; '
                 'exec "${args[@]}"', "bash", *self.command]
        code, said = self.leg(self.folder / "whole", lying)
        lines = said.rstrip("\n").split("\n")
        self.assertEqual((code, [line for line in lines if SUMMARY.match(line)]), (1, []))
        self.assertIn("run twice: slow.one", lines[-1])
        self.assertFalse((self.folder / "whole" / "output.xml").exists())

    def test_a_leg_whose_devices_are_not_the_ones_the_command_asks_for_is_no_pass(self):
        # a Robot started without its --variable answers from the spec model and passes in a second
        (self.folder / "suite" / "a.robot").write_text(
            "*** Test Cases ***\nsim.one\n    Log    Starting device target=sim network=regtest\n")
        for asked, code in (("SPECTER_TARGET:sim", 0), ("SPECTER_TARGET:legacy_sim", 1)):
            out = self.folder / f"out-{asked.split(':')[1]}"
            command, said = self.command + ["--variable", asked], io.StringIO()
            with contextlib.redirect_stdout(said):
                got = shards.run(2, out, None, [str(self.folder / "suite")], command)
            lines = said.getvalue().rstrip("\n").split("\n")
            self.assertEqual(got, code, lines)
            self.assertEqual([line for line in lines if SUMMARY.match(line)], lines[-1:] if code == 0 else [])
            if code:
                self.assertIn("the command asks for devices of legacy_sim, and the Robots started: sim", lines[-1])
                self.assertFalse((out / "output.xml").exists())
        # the leg of the gate names the executor it claims; a command that names none is held to it all the same
        self.assertEqual(self.leg(self.folder / "out-claimed", executor="legacy_sim")[0], 1)
        out = self.folder / "out-claimed-true"
        code, said = self.leg(out, executor="sim")
        self.assertEqual((code, said.rstrip("\n").split("\n")[-1]), (0, "1 tests, 1 passed, 0 failed"))
        self.assertTrue((out / "output.xml").is_file())

    def test_a_command_that_names_what_the_shards_name_is_refused_before_anything_runs(self):
        for option in (["--outputdir", "x"], ["--output", "y.xml"], ["--test", "slow.one"], ["-t", "slow.one"]):
            out = self.folder / "refused"
            code, said = self.leg(out, self.command[:1] + option + self.command[1:])
            self.assertEqual(code, 2)
            self.assertIn(option[0], said)
            self.assertFalse(out.exists())

    def test_a_signal_stops_the_robots_and_leaves_none_running(self):
        (self.folder / "suite" / "a.robot").write_text("*** Test Cases ***\nslow.one\n    Sleep    30\nslow.two\n    Sleep    30\n")
        out = self.folder / "out"
        tool = [sys.executable, str(ROOT / "tools" / "robot_shards.py"), "run", "--robots", "2", "--outputdir", str(out),
                str(self.folder / "suite"), "--", *self.command]
        running = []
        with (self.folder / "leg.log").open("w") as log:
            leg = subprocess.Popen(tool, stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(80):   # until both Robots are at their tests
                    time.sleep(0.25)
                    running = [line for line in subprocess.run(["pgrep", "-af", "robot"], capture_output=True, text=True).stdout.splitlines()
                               if str(out) in line and "robot_shards.py" not in line]
                    if len(running) >= 2 and all((out / "shards" / f"shard-{at}.txt").stat().st_size for at in (0, 1) if (out / "shards" / f"shard-{at}.txt").exists()):
                        break
                self.assertEqual(len(running), 2, (self.folder / "leg.log").read_text())
                leg.send_signal(signal.SIGTERM)
                self.assertLess(leg.wait(timeout=90), 3)
            finally:
                if leg.poll() is None:
                    leg.kill()
                    leg.wait()
        for _ in range(80):   # a Robot that was told to stop ends its teardowns; then nothing of the leg is left
            left = [line for line in subprocess.run(["pgrep", "-af", str(self.folder)], capture_output=True, text=True).stdout.splitlines()
                    if "pgrep" not in line]
            if not left:
                break
            time.sleep(0.25)
        self.assertEqual(left, [])
        self.assertFalse((out / "output.xml").exists())
        self.assertTrue((self.folder / "leg.log").read_text().rstrip().split("\n")[-1].startswith("robot_shards: stopped"))


if __name__ == "__main__":
    unittest.main()
