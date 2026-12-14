#!/usr/bin/env python3
"""The shard tool without a loopback: the parts that decide are judged here.

  .venv/bin/python rust/board/tools/test_loopback_shard.py

No device is started: the suites' files, the ports, the dealing of the ids and the union of
the shards are what the tests read, and one of them starts the console tool, which comes up
without a device, and stops it.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loopback_shard as ls  # noqa: E402

# the shape of the line with which the story tool ends a run (tools/run_stories.py): one line of JSON
FIRST = {"target": "serial", "stories": {"crawl.001": {"ok": True, "steps_passed": 3, "steps_total": 3, "seconds": 4.0}},
         "passed": 1, "failed": 0, "skipped": 0, "not_judged": 0}
SUMMARY = "some step passed\n" + json.dumps(FIRST) + "\n"


class TheShards(unittest.TestCase):
    def test_without_times_the_ids_are_dealt_in_their_order(self) -> None:
        shards = ls.shards_of(["a", "b", "c", "d", "e"], 2)
        self.assertEqual(shards, [["a", "c", "e"], ["b", "d"]])

    def test_with_times_the_longest_story_goes_to_the_least_loaded_shard(self) -> None:
        seconds = {"a": 10, "b": 8, "c": 6, "d": 6}
        shards = ls.shards_of(list("abcd"), 2, seconds)
        # a (10) takes a shard of its own; d joins it only once the other shard is heavier
        self.assertEqual(sorted(shards[0]), ["a", "d"])
        self.assertEqual(sorted(shards[1]), ["b", "c"])
        self.assertEqual([sum(seconds[name] for name in shard) for shard in shards], [16, 14])

    def test_more_shards_than_ids_gives_empty_shards_and_none_is_lost(self) -> None:
        shards = ls.shards_of(["only"], 4)
        self.assertEqual([shard for shard in shards if shard], [["only"]])

    def test_the_ids_of_a_suite_are_read_in_its_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "suite.json"
            path.write_text(json.dumps({"stories": [{"id": "one"}, {"id": "two"}]}))
            self.assertEqual(ls.story_ids(path), ["one", "two"])


class ThePortsAndTheConsole(unittest.TestCase):
    def test_a_free_port_binds(self) -> None:
        port = ls.free_port(7200)
        with socket.socket() as probe:
            probe.bind(("", port))
        self.assertGreaterEqual(port, 7200)

    def test_no_port_makes_it_say_so(self) -> None:
        for _ in range(20):
            with contextlib.closing(socket.socket()) as held:
                held.bind(("", 0))
                held.listen(1)
                busy = held.getsockname()[1]
                with contextlib.closing(socket.socket()) as probe:
                    try:
                        probe.bind(("", busy + 1))
                    except (OSError, OverflowError):
                        continue
                self.assertEqual(ls.free_port(busy), busy + 1)
                return
        self.skipTest("the host had no port whose next one is free, in 20 tries")

    def test_a_console_that_ends_before_its_url_is_an_error(self) -> None:
        read, write = os.pipe()
        os.close(write)  # the end of its output at once
        gone = os.fdopen(read, "r")

        class Gone:
            stdout = gone

            def poll(self) -> int:
                return 1

            def terminate(self) -> None:
                return None

        real = ls.subprocess.Popen
        ls.subprocess.Popen = lambda *args, **options: Gone()  # type: ignore[assignment]
        try:
            with self.assertRaises(RuntimeError):
                ls.start_console(Path("/nonexistent/loopback"), 7250, False)
        finally:
            ls.subprocess.Popen = real  # type: ignore[assignment]
            gone.close()

    def test_the_console_tool_comes_up_and_stops_cleanly(self) -> None:
        # the real console tool: it prints its URL before any device is started, and Ctrl-C ends it
        console, url = ls.start_console(Path("/nonexistent/loopback"), 7390, False)
        self.assertTrue(url.startswith("socket://"))
        self.assertIsNone(console.poll())
        ls.stop_console(console)
        self.assertIsNotNone(console.poll())


class TheUnion(unittest.TestCase):
    def test_the_summary_is_the_last_line_of_json(self) -> None:
        found = ls.summary_of(SUMMARY)
        assert found is not None
        self.assertEqual(found, FIRST)
        self.assertIsNone(ls.summary_of("nothing here\n"))

    def test_the_union_has_every_story_once_and_the_counts_added(self) -> None:
        second = {"stories": {"edge.001": {"ok": False, "seconds": 9.0}}, "passed": 0, "failed": 1, "skipped": 1,
                  "not_judged": 0}
        both = ls.merge([FIRST, second])
        self.assertEqual(sorted(both["stories"]), ["crawl.001", "edge.001"])
        self.assertEqual((both["passed"], both["failed"], both["skipped"], both["not_judged"]), (1, 1, 1, 0))

    def test_no_summary_at_all_is_an_empty_union(self) -> None:
        both = ls.merge([])
        self.assertEqual((both["stories"], both["passed"], both["failed"]), ({}, 0, 0))


class ThePacing(unittest.TestCase):
    """The pacing the shards are asked for, and the one the union says they ran with: the story
    tool's own word in each shard's summary, not the argument."""

    def suite(self, said: dict[int, str], pacing: str) -> tuple[dict, list[list[str]]]:
        """Two shards whose runs end at once; the run of shard `n` says it ran with `said[n]`."""
        commands = []

        class Run:
            def __init__(self, command: list[str], log, at: int) -> None:
                commands.append(command)
                log.write("a step passed\n" + json.dumps({**FIRST, "pacing": said.get(at, "quiet")}) + "\n")

            def wait(self, timeout: float | None = None) -> int:
                return 0

        def popen(command: list[str], **options) -> Run:
            return Run(command, options["stdout"], len(commands))

        console = mock.Mock(**{"poll.return_value": 0})
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ls, "start_console", lambda *args: (console, "socket://127.0.0.1:7300")), \
                mock.patch.object(ls, "free_port", lambda start: start), \
                mock.patch.object(ls.subprocess, "Popen", popen):
            judged, _, codes = ls.run_suite(Path("/built/loopback"), "recorded", "fa39eb7", ["a", "b"], 2, False,
                                            Path(tmp), 7200, None, pacing)
        return judged, commands, codes

    def test_every_shard_is_asked_for_the_pacing_and_the_union_says_it(self) -> None:
        judged, commands, codes = self.suite({0: "events", 1: "events"}, "events")
        self.assertEqual([command[command.index("--pacing") + 1] for command in commands], ["events", "events"])
        self.assertEqual((judged["pacing"], judged["passed"], codes), (["events"], 2, [0, 0]))

    def test_the_union_names_both_when_a_shard_ran_with_another(self) -> None:
        judged, _, _ = self.suite({0: "quiet", 1: "events"}, "events")
        self.assertEqual(judged["pacing"], ["events", "quiet"])

    def test_a_summary_that_does_not_say_ran_the_default(self) -> None:
        judged, commands, _ = self.suite({}, "quiet")
        self.assertEqual(([command[command.index("--pacing") + 1] for command in commands], judged["pacing"]),
                         (["quiet", "quiet"], ["quiet"]))

    def test_the_flag_reaches_the_suites(self) -> None:
        for flags, pacing in (([], "quiet"), (["--pacing", "events"], "events")):
            with self.subTest(pacing=pacing), tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.object(ls, "ROOT", Path(tmp)), mock.patch.object(ls, "SUITES", {"recorded": "recorded.json"}), \
                    mock.patch.object(ls, "run_suite", return_value=(
                        {"stories": {}, "passed": 0, "failed": 0, "skipped": 0, "not_judged": 0, "pacing": [pacing]}, 0.0, [])) as run:
                (Path(tmp) / "spec" / "stories").mkdir(parents=True)
                (Path(tmp) / "spec" / "stories" / "recorded.json").write_text(json.dumps({"stories": []}))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(ls.main(["--loopback", "/built/loopback", "--spec", "fa39eb7", "--suite", "recorded",
                                              "--out", tmp, *flags]), 0)
                self.assertEqual(run.call_args.args[-1], pacing)


class TheCardAndTheFiles(unittest.TestCase):
    def test_sd_and_stories_reach_the_console_and_the_story_tool(self) -> None:
        started: list[tuple] = []
        commands: list[list[str]] = []

        class Run:
            def __init__(self, command: list[str], log) -> None:
                commands.append(command)
                log.write(SUMMARY)

            def wait(self, timeout: float | None = None) -> int:
                return 0

        console = mock.Mock(**{"poll.return_value": 0})

        def fake_start(loopback, port, real, sd=None):
            started.append((loopback, port, real, sd))
            return console, f"socket://127.0.0.1:{port}"

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ls, "start_console", fake_start), \
                mock.patch.object(ls, "free_port", lambda start: start), \
                mock.patch.object(ls.subprocess, "Popen", lambda cmd, **kw: Run(cmd, kw["stdout"])):
            sd = Path(tmp) / "seed.img"
            story_file = Path(tmp) / "ways_back_v1.json"
            judged, _, codes = ls.run_suite(Path("/built/loopback"), "ways_back_v1", "fa39eb7", ["wb.001"], 1, True,
                                            Path(tmp) / "out", 7251, None, "events", sd=sd, stories=story_file)
        self.assertEqual(codes, [0])
        self.assertEqual(judged["passed"], 1)
        self.assertEqual(started, [(Path("/built/loopback"), 7251, True, sd)])
        self.assertIn("--stories", commands[0])
        self.assertEqual(commands[0][commands[0].index("--stories") + 1], str(story_file))
        self.assertNotIn("--suite", commands[0])

    def test_main_accepts_stories_and_sd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ls, "run_suite", return_value=(
                    {"stories": {"wb.001": {"ok": True, "seconds": 1.0}}, "passed": 1, "failed": 0,
                     "skipped": 0, "not_judged": 0, "pacing": ["events"]}, 0.5, [0])) as run:
            story_file = Path(tmp) / "ways_back_v1.json"
            story_file.write_text(json.dumps({"stories": [{"id": "wb.001"}]}))
            sd = Path(tmp) / "seed.img"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = ls.main(["--loopback", "/built/loopback", "--spec", "fa39eb7", "--stories", str(story_file),
                              "--sd", str(sd), "--pacing", "events", "--out", tmp])
        self.assertEqual(rc, 0)
        self.assertEqual(run.call_args.kwargs["sd"], sd)
        self.assertEqual(run.call_args.kwargs["stories"], story_file)


if __name__ == "__main__":
    unittest.main(verbosity=2)
