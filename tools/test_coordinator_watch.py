#!/usr/bin/env python3
"""The coordinator's watchdog without a pane, a store or hermes' terminal manager.

  python3 tools/test_coordinator_watch.py

A fake pane answers as the coordinator's did on 2026-12-10; a fake clock moves; nothing is
sent anywhere. The tests pin the rules that keep the tool safe: it leaves a working
coordinator alone, it prompts only a stopped one, never more than three times, and it ends
when the coordinator works again.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import coordinator_watch as cw  # noqa: E402

QUIET = "  /root/rewrite   ctrl+p commands   * OpenCode 1.19.3"
STOPPED_ON_THE_PLAN = "Usage limit reached for 5 hour\n" + QUIET
STOPPED_ON_THE_RATE = "Rate limit reached for requests [retrying in 1s attempt #9]\n" + QUIET
RESET_LINE = "Your limit will reset at 2026-12-10T13:05:00Z\n" + QUIET


class Bench:
    """The pane, the store and the clock, as the tool sees them."""

    def __init__(self, status: str | None = "working", tail: str = QUIET) -> None:
        self.status: str | None = status
        self.tail = tail
        self.newest: int | None | object = None
        self.sent: list[str] = []
        self.lines: list[str] = []
        self.now = 1_000_000.0

    def watch(self, **options) -> cw.Watch:
        bench = self
        settings: dict = dict(retry=1200, patience=90, period=60)
        settings.update(options)
        return cw.Watch(
            "w16:p41",
            status=lambda pane: bench.status,
            tail=lambda pane: bench.tail,
            latest=lambda: bench.newest if isinstance(bench.newest, int) else None,
            send=lambda pane, text: bench.sent.append(text),
            note=bench.lines.append,
            clock=lambda: bench.now,
            pause=lambda seconds: setattr(bench, "now", bench.now + seconds),
            **settings,
        )


class TheReading(unittest.TestCase):
    def test_a_working_coordinator_is_left_alone(self) -> None:
        bench = Bench(status="working", tail=STOPPED_ON_THE_PLAN)
        self.assertEqual(bench.watch().tick(), "alive")
        self.assertEqual(bench.sent, [])

    def test_a_stop_on_the_usage_limit_is_seen_once(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch()
        self.assertEqual(watch.tick(), "refused")
        self.assertEqual(watch.kind, "usage")
        self.assertEqual(bench.sent, [])

    def test_an_old_refusal_far_up_the_pane_is_not_a_stop(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN + "\n".join(["task completed"] * 8))
        self.assertEqual(bench.watch().tick(), "stopped")

    def test_a_pane_without_an_agent_says_so(self) -> None:
        bench = Bench()
        bench.status = None
        self.assertEqual(bench.watch().tick(), "pane-missing")


class ThePrompt(unittest.TestCase):
    def moved(self, bench: Bench, seconds: int = 200) -> None:
        bench.newest = int((bench.now + seconds) * 1000)

    def test_another_session_moving_prompts_at_once(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch()
        watch.tick()
        self.moved(bench)
        self.assertEqual(watch.tick(), "prompted")
        self.assertEqual(len(bench.sent), 1)
        self.assertNotIn("merged", bench.sent[0])
        self.assertIn("asserting nothing about state", bench.sent[0])

    def test_without_a_signal_the_usage_limit_waits_a_retry(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch()
        watch.tick()
        self.assertEqual(watch.tick(), "waiting")
        bench.now += 1199
        self.assertEqual(watch.tick(), "waiting")
        bench.now += 2
        self.assertEqual(watch.tick(), "prompted")

    def test_a_stop_on_the_request_rate_waits_for_a_signal(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_RATE)
        watch = bench.watch()
        watch.tick()
        bench.now += 3 * 1200
        self.assertEqual(watch.tick(), "waiting")
        self.assertEqual(bench.sent, [])
        self.moved(bench)
        self.assertEqual(watch.tick(), "prompted")

    def test_the_reset_line_on_the_pane_decides_the_time(self) -> None:
        bench = Bench(status="idle", tail=RESET_LINE)
        bench.now = cw.when("2026-12-10T13:00:00Z")
        watch = bench.watch()
        watch.tick()
        self.assertEqual(watch.reset_at, cw.when("2026-12-10T13:05:00Z"))
        bench.now = cw.when("2026-12-10T13:05:30Z")
        self.assertEqual(watch.tick(), "waiting")
        bench.now = cw.when("2026-12-10T13:06:31Z")
        self.assertEqual(watch.tick(), "prompted")

    def test_no_more_than_three_prompts(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch(max_prompts=3)
        watch.tick()
        for _ in range(3):
            bench.now += 1200
            self.assertEqual(watch.tick(), "prompted")
        bench.now += 5 * 1200
        self.assertEqual(watch.tick(), "gave-up")
        self.assertEqual(len(bench.sent), 3)

    def test_a_dry_run_sends_nothing(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch(dry_run=True)
        watch.tick()
        self.moved(bench)
        self.assertEqual(watch.tick(), "prompted")
        self.assertEqual(bench.sent, [])

    def test_a_store_that_cannot_be_read_is_no_signal(self) -> None:
        self.assertIsNone(cw.latest_update_ms("file:/nonexistent-nowhere/opencode.db?mode=ro"))
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        bench.newest = None
        watch = bench.watch()
        watch.tick()
        bench.now += 1300
        self.assertEqual(watch.tick(), "prompted")


class TheWatch(unittest.TestCase):
    def test_it_ends_when_the_coordinator_works_again(self) -> None:
        bench = Bench(status="idle", tail=STOPPED_ON_THE_PLAN)
        watch = bench.watch()
        events = []
        real_tick = watch.tick
        ticking = {"count": 0}

        def tick() -> str:
            event = real_tick()
            events.append(event)
            ticking["count"] += 1
            if event == "prompted":
                bench.status, bench.tail = "working", QUIET
            return event

        watch.tick = tick
        code = watch.watch(cw.when("2026-12-11T00:00:00Z"))
        self.assertEqual(code, 0)
        self.assertEqual(events[-2:], ["prompted", "alive"])
        self.assertEqual(len(bench.sent), 1)

    def test_a_coordinator_that_never_stopped_is_never_prompted(self) -> None:
        bench = Bench()
        watch = bench.watch(period=600)
        watch.pause = lambda seconds: setattr(bench, "now", cw.when("2026-12-10T20:00:01Z"))
        self.assertEqual(watch.watch(cw.when("2026-12-10T20:00:00Z")), 1)
        self.assertEqual(bench.sent, [])


class TheCensus(unittest.TestCase):
    def test_only_the_opencode_panes_are_listed_and_a_stopped_one_says_on_what(self) -> None:
        panes = [
            {"agent": "opencode", "pane_id": "w16:p41", "agent_status": "working", "cwd": "/a"},
            {"agent": "opencode", "pane_id": "w16:p42", "agent_status": "idle", "cwd": "/b"},
            {"agent": "hermes", "pane_id": "w16:p43", "agent_status": "idle", "cwd": "/c"},
        ]
        tails = {"w16:p42": STOPPED_ON_THE_PLAN}
        rows, counted = cw.census(panes, tail_of_pane=lambda pane: tails.get(pane, QUIET))
        self.assertEqual([row["pane"] for row in rows], ["w16:p41", "w16:p42"])
        self.assertNotIn("stopped_on", rows[0])
        self.assertEqual(rows[1]["stopped_on"], "usage")
        self.assertEqual(counted, {"working/-": 1, "idle/usage": 1})

    def test_a_pane_that_only_waits_is_not_a_stop(self) -> None:
        panes = [{"agent": "opencode", "pane_id": "w16:p9", "agent_status": "idle", "cwd": "/a"}]
        _, counted = cw.census(panes, tail_of_pane=lambda pane: QUIET)
        self.assertEqual(counted, {"idle/-": 1})

    def test_the_listing_is_read_from_the_terminal_manager(self) -> None:
        real = cw.run
        cw.run = lambda command, timeout=30: '{"result": {"agents": [{"agent": "opencode", "pane_id": "w1:p1"}]}}'  # type: ignore[assignment]
        try:
            self.assertEqual(cw.listing()[0]["pane_id"], "w1:p1")
        finally:
            cw.run = real  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main(verbosity=2)
