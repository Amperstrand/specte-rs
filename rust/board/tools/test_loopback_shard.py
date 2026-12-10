#!/usr/bin/env python3
"""The shard tool without a loopback: the parts that decide are judged here.

  .venv/bin/python rust/board/tools/test_loopback_shard.py

No device is started: the suites' files, the ports, the dealing of the ids and the union of
the shards are what the tests read, and one of them starts the console tool, which comes up
without a device, and stops it.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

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
        held = socket.socket()
        held.bind(("", 0))
        held.listen(1)
        busy = held.getsockname()[1]
        try:
            self.assertEqual(ls.free_port(busy), busy + 1)
        finally:
            held.close()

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
