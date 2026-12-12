#!/usr/bin/env python3
"""The runner of the stories without a board and without a simulator: the screens are made up here.

  .venv/bin/python tools/test_run_stories.py

A device of this file answers the steps of a story with the screens a test gives it, at the times
the test gives them. With it the two defects of the board run of 2026-12-10 (#54) are reproduced,
a step without an action and a request of the host with a confirm; the answer of a `sign` is judged
by its signatures; and the three suites are replayed on the traces the board gave for them that
day: their verdicts must not change. The same device answers as a console that is synchronous
(`--pacing events`), and then the traces keep their verdicts with nothing waited for.
"""
from __future__ import annotations

import base64
import contextlib
import io
import itertools
import json
import queue
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_stories as R  # noqa: E402
import specter_harness.keywords as K  # noqa: E402
from specter_harness.device import StoryTrace  # noqa: E402
from specter_harness.serial_board import BoardUSB, SerialBoard  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES  # noqa: E402
from specter_harness.expectations import check_expectation  # noqa: E402
from specter_harness.spec_driver import PLACEHOLDER_SIGNED  # noqa: E402
from specter_harness.spec import LEGACY_CLASS_TO_TEMPLATE, SYMBOL_ALIASES  # noqa: E402

CLASS_OF = {template: legacy for legacy, template in LEGACY_CLASS_TO_TEMPLATE.items()}
STORIES = ROOT / "spec" / "stories"
BOARD_RUN = ROOT / "docs" / "research" / "experiments" / "2026-12-10-m2-story-suites-on-the-board"
LOOPBACK_RUN = ROOT / "docs" / "research" / "experiments" / "2026-12-10-stories-runner-look-and-confirm"
# the commit that landed the loopback run (#187): the stories it took are read there
LOOPBACK_AT = "023fd1e6c0b01992b1a11fd1d7a7762173674627"


def same_screen(a: dict, b: dict) -> bool:
    """Two snapshots tell of one screen, as the fake device is asked not to record the same twice."""
    return (all(a.get(k) == b.get(k) for k in ("screen", "popup", "title", "note"))
            and [b_.get("text") for b_ in a.get("buttons", [])] == [b_.get("text") for b_ in b.get("buttons", [])])


def event_of(entry: dict) -> dict:
    """The event a screen of a saved trace came from."""
    return {"event": "screen", "screen": entry["screen"], "template": LEGACY_CLASS_TO_TEMPLATE[entry["screen"]],
            "title": entry.get("title"), "note": entry.get("note"), "popup": entry.get("popup"),
            "buttons": [{"text": b} for b in entry.get("buttons", [])]}


def screen(template: str, title: str = "", note: str = "", buttons=(), popup: bool = False, **more) -> dict:
    """A screen as the port of the firmware sends it on its line."""
    return {"event": "screen", "screen": CLASS_OF.get(template, template), "template": template, "title": title,
            "note": note, "popup": popup, "buttons": [{"text": t} for t in buttons], **more}


def screen_like(expect: dict) -> dict:
    """A screen that satisfies an expectation of a story."""
    return screen(expect.get("screen", "menu"), title=expect.get("title", expect.get("title_prefix", "")),
                  note=expect.get("note", ""), message=expect.get("message", ""),
                  buttons=[SYMBOL_ALIASES.get(b, b) for b in expect.get("buttons_exact", expect.get("buttons", []))],
                  popup=expect.get("screen") == "prompt")


PIN_NEW = screen("pin", "Choose your PIN code", note="Remember these words,they will stay the same on this device.")
PIN_AGAIN = screen("pin", "Confirm your PIN code")
MENU = screen("menu", "What do you want to do?", buttons=["Generate new key", "Enter recovery phrase"])
PHRASE = screen("mnemonic_new", "Your recovery phrase:", note="Write it down and never show it to anybody.",
                buttons=[SYMBOL_ALIASES["<BACK>"], SYMBOL_ALIASES["<DONE>"]])
ADDRESS_0 = screen("wallet_address", "Default", note="Receiving address #0", buttons=[SYMBOL_ALIASES["<LEFT>"]])
ADDRESS_1 = screen("wallet_address", "Default", note="Receiving address #1", buttons=[SYMBOL_ALIASES["<LEFT>"]])
LABEL_FOO = screen("prompt", "\n\nSet device label to: Foo\n", buttons=["Cancel", "Confirm"], popup=True,
                   message="Current device label: Specter-DIY")


def shows(*screens: dict, after: float = 0.0) -> dict:
    """What the device shows after a step: the screens at once, or `after` seconds later."""
    return {"screens": [(after, s) for s in screens]}


def answers_with(answer: bytes | str, *screens: dict) -> dict:
    """A request of the host: its answer and the screens it went through."""
    return {"answer": answer.encode() if isinstance(answer, str) else answer, "screens": [(0.0, s) for s in screens]}


def host_stories() -> dict:
    return {s["id"]: s for s in R.load_stories("recorded", [], STORIES / "legacy_v1.json")}


def setlabel(confirm: bool = True) -> dict:
    """Step 6 of `host.setlabel`, the request `setlabel Foo`, with or without its confirm label."""
    step = dict(host_stories()["host.setlabel"]["steps"][6])
    if not confirm:
        step.pop("confirm")
    return step


class FakeHost:
    """The USB side of the fake device, as BoardUSB is: driven by the label the runner puts here."""

    label = "Confirm"


class SaidConsole:
    """The channel of a console that is synchronous, as the loopback of rust/board is on its line:
    what the device shows for a step is in `trace` before the step's command returns. It is not
    asked to wait: a wait fails the test, and `waits` counts them. `events` is the queue of the
    line, as BoardConsole has one."""

    def __init__(self) -> None:
        self.trace: list[dict] = []
        self.lock = threading.Lock()
        self.events: queue.Queue = queue.Queue()
        self.waits = 0

    def wait_screen(self, predicate=None, timeout=None, after_seq=None) -> dict | None:
        self.waits += 1
        raise AssertionError(f"a synchronous console was asked to wait {timeout} s")


class FakeBoard:
    """What BoardUSB needs of a SerialBoard: the channel of the console and its wait. A request of
    the host then goes through the code of the harness, over the queue of the fake device."""

    def __init__(self, device: "FakeDevice") -> None:
        self.device = device
        self.gui = device.gui
        self.gui.send_line = self.send_line  # what the console writes is what the device reads

    def send_line(self, line: str) -> None:
        self.device.answer_host(json.loads(line))

    _wait = SerialBoard._wait


class FakeDevice:
    """A device made up for a test: it answers each step that acts with what the test says.

    `answers` has one entry for each step of the story that acts, in the order of the story
    (`shows`, `answers_with`): the screens the device shows afterwards and when, in seconds after
    the step. An entry with `shown` changes the screen without telling the line, as the legacy
    firmware changes a screen in place; a step with no entry changes nothing. The clock of the
    device moves only while the runner waits for a screen, so a wait of 45 seconds costs no time.
    What is asked for again comes back with a new sequence number, as the port answers `screen`.
    `asked` is what the runner sent, `waits` the timeouts it waited with.

    `synchronous` makes it a console that is synchronous (SaidConsole): every screen of an answer
    is on the line before the step returns, whatever time the answer gave for it. With `board`
    too, a request of the host goes as BoardUSB.query sends it, over the queue of the line.
    """

    def __init__(self, first: dict, answers: list[dict] | None = None, synchronous: bool = False, board: bool = False):
        self.trace = StoryTrace()
        self.usb: FakeHost | BoardUSB = FakeHost()
        self.gui = self
        self.answers = list(answers or [])
        self.clock = 0.0
        self.seq = 1
        self.waits: list[float] = []
        self.asked: list[tuple] = []
        self.asks = 0
        self.shown = {**first, "seq": 1}
        self._marker = None
        self._to_come: list[tuple[float, int, dict]] = []
        self._arrived: list[dict] = []
        if synchronous:
            self.gui = SaidConsole()
            if board:
                self.usb = BoardUSB(FakeBoard(self), timeout=5.0)

    def _act(self, kind: str, asked: tuple, **trace) -> None:
        self.asked.append(asked)
        self.trace.add_action(kind, **trace)
        self._marker = self.seq
        self._take()

    def _take(self) -> dict | None:
        entry = self.answers.pop(0) if self.answers else None
        if entry and self.gui is self:
            if entry.get("shown"):
                self.shown = dict(entry["shown"])
            for n, (after, scr) in enumerate(entry.get("screens", [])):
                self._to_come.append((self.clock + after, n, scr))
        elif entry:
            for scr in ([entry["shown"]] if entry.get("shown") else []) + [scr for _, scr in entry.get("screens", [])]:
                self.say(scr)
        return entry

    def say(self, scr: dict) -> dict:
        """A screen on the line of a synchronous console: said at once, with the next sequence number."""
        self.seq += 1
        ev = {**scr, "seq": self.seq}
        self.shown = ev
        with self.gui.lock:
            self.gui.trace.append(ev)
        self.gui.events.put(ev)
        return ev

    def click(self, text: str, value=None) -> None:
        self._act("click", ("click", text), text=text)

    def press_key(self, key: str) -> None:
        self._act("key", ("key", key), value=key)

    def enter_pin(self, pin: str) -> None:
        self._act("pin", ("pin", pin), value=pin)

    def type_text(self, text: str) -> None:
        self._act("text", ("text", text), value=text)

    def enter_digits(self, digits: str) -> None:
        self._act("digits", ("digits", digits), value=digits)

    def enter_mnemonic(self, words: str) -> None:
        self._act("mnemonic", ("mnemonic", words), value=words)

    def host_query(self, data: str, before_response=None) -> bytes:
        self.asked.append(("host", data, self.usb.label))
        self._marker = self.seq
        if not isinstance(self.usb, FakeHost):
            resp = self.usb.query(data)
            self.trace.add_action("host", request=data, response=resp.decode("utf-8", "replace"))
            return resp
        self.trace.add_action("host", request=data)
        entry = self._take()
        return entry.get("answer", b"") if entry else b""

    def answer_host(self, cmd: dict) -> None:
        """The device's end of a request of the host, on a synchronous console: the screens of the
        request, its answer and its acknowledgement, in the order the loopback writes them. An
        answer with `refused` is acknowledged alone; one with `no_ack` is never acknowledged."""
        entry = self._take() or {}
        if entry.get("refused"):
            self.gui.events.put({"event": "ack", "cmd": "host", "ok": False, "error": entry["refused"], "seq": self.seq})
            return
        result = entry.get("answer", b"").decode("utf-8", "replace")
        self.gui.events.put({"event": "host", "seq": self.seq, "result": result})
        if not entry.get("no_ack"):
            self.gui.events.put({"event": "ack", "cmd": "host", "ok": True, "seq": self.seq})

    def current_screen(self, timeout: float = 30.0) -> dict:
        self.asks += 1
        if self.gui is self:
            self.seq += 1
            ev = {**self.shown, "seq": self.seq}
        else:
            ev = self.say(self.shown)  # the answer of `screen` is a screen on the line, as any other
        last = self.trace.steps[-1] if self.trace.steps else None
        if last is None or last.get("step") != "screen" or not same_screen(last, ev):
            self.trace.add_screen(ev)
        return ev

    def wait_screen(self, predicate=None, timeout=None, after_seq=None) -> dict | None:
        self.waits.append(timeout)
        deadline = self.clock + timeout
        while True:
            ready = [ev for ev in self._arrived if ev["seq"] > (after_seq or 0)]
            if ready:
                ev = min(ready, key=lambda e: e["seq"])
                self._arrived.remove(ev)
                return ev
            if not self._to_come or min(self._to_come)[0] > deadline:
                self.clock = deadline
                return None
            at, _, scr = min(self._to_come)
            self._to_come.remove((at, _, scr))
            self.clock, self.seq = max(self.clock, at), self.seq + 1
            ev = {**scr, "seq": self.seq}
            self._arrived.append(ev)
            self.shown = ev

    def _marker_after_action(self) -> int:
        marker, self._marker = self._marker, None
        return self.seq if marker is None else marker

    def close(self) -> None:
        pass


def verdict(res: dict) -> tuple:
    """How a story ended, as a test compares it: passed (so many steps), failed (at that step,
    with its errors), skipped (at that step), or not judged (and why)."""
    if res["ok"] is True:
        return (True, res["steps_passed"])
    if res["ok"] is False:
        return (False, res["failed_step"], res["errors"])
    if res["ok"] == "skip":
        return ("skip", res["skipped_at"])
    return (None, res.get("error"))


def story_of(*steps: dict) -> dict:
    return {"id": "made.up", "setup": {}, "steps": list(steps)}


LOOK_PIN = {"expect": {"screen": "pin", "title": "Confirm your PIN code"}}


class AStepWithoutAnAction(unittest.TestCase):
    def play(self, steps, first, answers, absent=None):
        d = FakeDevice(first, answers)
        return R.run_story(d, story_of(*steps), absent), d

    def test_passes_when_the_device_is_on_the_expected_screen(self):
        res, d = self.play([{"action": "pin", "value": "1234"}, LOOK_PIN], PIN_NEW, [shows(PIN_AGAIN)])
        self.assertEqual(verdict(res), (True, 2))

    def test_sends_nothing_to_the_device(self):
        res, d = self.play([{"action": "pin", "value": "1234"}, LOOK_PIN, LOOK_PIN], PIN_NEW, [shows(PIN_AGAIN)])
        self.assertEqual((verdict(res), d.asked), ((True, 3), [("pin", "1234")]))

    def test_fails_when_the_device_is_on_another_screen(self):
        res, d = self.play([{"action": "pin", "value": "1234"}, LOOK_PIN], PIN_NEW, [shows(MENU)])
        self.assertEqual(verdict(res)[:2], (False, 1))
        self.assertEqual(res["steps_passed"], 2)
        self.assertEqual(res["action"], {})
        self.assertTrue(res["errors"][0].startswith("screen: expected 'pin', device shows 'menu'"), res["errors"])
        self.assertIn("Menu", res["shown"])

    def test_the_first_step_of_a_story_can_be_a_look(self):
        look = {"expect": {"screen": "pin", "title": "Choose your PIN code", "note": "Remember these words,they will stay the same on this device."}}
        res, d = self.play([look], PIN_NEW, [])
        self.assertEqual((verdict(res), d.asked), ((True, 1), []))
        res, d = self.play([look], PIN_AGAIN, [])
        self.assertEqual((verdict(res)[:2], d.waits), ((False, 0), []))
        self.assertTrue(res["errors"][0].startswith("title: expected 'Choose your PIN code'"), res["errors"])

    def test_the_action_before_a_look_waits_for_the_screen_the_look_asserts(self):
        look = {"expect": {"screen": "mnemonic_new", "title": "Your recovery phrase:"}}
        res, d = self.play([{"action": "click", "label": "Generate new key"}, look], MENU, [{"screens": [(10.0, PHRASE)]}])
        self.assertEqual(verdict(res), (True, 2))
        self.assertEqual(d.waits, [R.LOAD_WAIT, 0.8], "the action waited for the screen as long as a step that expects it")

    def test_an_action_that_no_look_follows_waits_as_before(self):
        click = {"action": "click", "label": "Generate new key"}
        res, d = self.play([click, {"action": "click", "label": "Device settings", "expect": {"screen": "menu"}}],
                          MENU, [{"screens": [(10.0, PHRASE)]}, shows(MENU)])
        self.assertEqual((verdict(res), d.waits[0]), ((True, 2), R.FIRST_WAIT))
        res, d = self.play([click], MENU, [{"screens": [(10.0, PHRASE)]}])
        self.assertEqual((verdict(res), d.waits[0]), ((True, 1), R.FIRST_WAIT))

    def test_a_look_in_place_reads_the_screen_from_the_device_again(self):
        look = {"expect": {"screen": "wallet_address", "note": "Receiving address #1"}, "in_place": True}
        click = {"action": "click", "label": "<RIGHT>"}
        for answer, waits in ((shows(ADDRESS_1), [R.FIRST_WAIT, 0.8]), ({"shown": ADDRESS_1}, [R.FIRST_WAIT])):
            with self.subTest(answer=answer):
                res, d = self.play([click, look], ADDRESS_0, [answer])
                self.assertEqual(verdict(res), (True, 2))
                self.assertEqual(d.waits, waits)
        res, d = self.play([click, look], ADDRESS_0, [])
        self.assertEqual(verdict(res)[:2], (False, 1))
        self.assertTrue(res["errors"][0].startswith("note: expected 'Receiving address #1'"), res["errors"])

    def test_a_look_waits_for_a_screen_that_comes_late_as_one_step_did(self):
        look = {"expect": {"screen": "menu", "title": "What do you want to do?"}}
        progress = screen("progress", "Generating...")
        res, d = self.play([{"action": "click", "label": "Generate new key"}, look], PIN_AGAIN,
                          [{"screens": [(0.0, progress), (10.0, MENU)]}])
        self.assertEqual((verdict(res), res.get("late_screens")), ((True, 2), 1))
        self.assertEqual(d.waits, [R.LOAD_WAIT, 0.8, R.LOAD_WAIT])

    def test_a_story_of_legacy_v1_runs_to_its_end(self):
        story = host_stories()["onboarding.new_key"]
        looks = [st["expect"] for st in story["steps"] if st.get("action") is None]
        self.assertEqual(len(looks), 5)
        res = R.run_story(FakeDevice(PIN_NEW, [shows(screen_like(e)) for e in looks[1:]]), story)
        self.assertEqual(verdict(res), (True, 9))
        self.assertEqual(res["steps_total"], 9)

    def test_a_failing_look_waits_only_for_the_action_that_comes_just_before(self):
        look_menu = {"expect": {"screen": "menu", "title": "What do you want to do?"}}
        res, d = self.play([{"action": "pin", "value": "1234"}, LOOK_PIN], PIN_NEW, [shows(MENU)])
        self.assertEqual((verdict(res)[:2], d.waits), ((False, 1), [R.LOAD_WAIT, 0.8, R.LOAD_WAIT]),
                         "the action before waited for the screen the look asserts, and the look waits again")
        res, d = self.play([LOOK_PIN, look_menu], PIN_AGAIN, [])
        self.assertEqual((verdict(res)[:2], d.waits), ((False, 1), []), "nothing is loading: a look after a look")

    def test_a_look_is_never_skipped_for_a_missing_card(self):
        look = {"expect": {"screen": "menu"}}
        res, d = self.play([look, {"action": "click", "label": "Save to SD card"}, look], MENU, [shows(MENU)], absent=["sd"])
        self.assertEqual((verdict(res), d.asked), (("skip", 1), []))
        res, d = self.play([look, look], MENU, [], absent=["sd"])
        self.assertEqual(verdict(res), (True, 2))

    def test_a_look_that_expects_only_an_answer_does_not_make_the_action_wait(self):
        look = {"expect": {"response": "Foo"}}
        res, d = self.play([{"action": "click", "label": "Wallets"}, look], MENU, [shows(MENU)])
        self.assertEqual((verdict(res)[:2], d.waits[0]), ((False, 1), R.FIRST_WAIT), "the look itself fails: there is no answer")

    def test_a_step_with_an_expectation_of_its_own_keeps_its_wait_before_a_look(self):
        click = {"action": "click", "label": "Generate new key", "expect": {"screen": "menu"}}
        look = {"expect": {"screen": "mnemonic_new"}}
        res, d = self.play([click, look], MENU, [{"screens": [(10.0, PHRASE)]}])
        self.assertEqual((verdict(res), d.waits), ((True, 2), [R.FIRST_WAIT, R.LOAD_WAIT]))

    def test_a_look_adds_nothing_to_the_trace(self):
        story = story_of({"action": "pin", "value": "1234"}, LOOK_PIN)
        d = FakeDevice(PIN_NEW, [shows(PIN_AGAIN)])
        res = R.run_story(d, story)
        self.assertEqual((verdict(res), [st["step"] for st in d.trace.steps]), ((True, 2), ["screen", "action", "screen"]))

    def test_a_target_without_a_card_still_skips_at_the_step_that_needs_one(self):
        res, d = self.play([{"action": "click", "label": "Save to SD"}, {"expect": {"screen": "alert"}}], MENU,
                          [shows(MENU)], absent=["sd"])
        self.assertEqual((verdict(res), d.asked), (("skip", 0), []))


class ARequestOfTheHostWithAConfirm(unittest.TestCase):
    def play(self, steps, answers, first=MENU):
        d = FakeDevice(first, answers)
        return R.run_story(d, story_of(*steps)), d

    def test_passes_when_the_expected_screen_is_the_first_of_two(self):
        res, d = self.play([setlabel(), {"expect": {"screen": "menu"}}], [answers_with("Foo", LABEL_FOO, MENU)])
        self.assertEqual(verdict(res), (True, 2))
        self.assertEqual(d.asked, [("host", "setlabel Foo", "Confirm")])

    def test_fails_when_the_expected_screen_never_comes(self):
        res, d = self.play([setlabel()], [answers_with("Foo", MENU)])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertTrue(res["errors"][0].startswith("screen: expected 'prompt', device shows 'menu'"), res["errors"])
        other = screen("prompt", "\n\nSet device label to: Bar\n", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([setlabel()], [answers_with("Foo", other, MENU)])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertTrue(res["errors"][0].startswith("title: expected"), res["errors"])
        self.assertIn("Bar", res["shown"])

    def test_the_answer_is_still_judged(self):
        res, d = self.play([setlabel()], [answers_with("Bar", LABEL_FOO, MENU)])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertIn("response: expected 'Foo', got 'Bar'", res["errors"])

    def test_fails_when_the_device_still_shows_the_screen_that_offers_the_label(self):
        step = {"action": "host", "request": "setlabel Foo", "confirm": "Confirm", "expect": {"screen": "prompt"}}
        res, d = self.play([step], [shows(LABEL_FOO)])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertTrue(res["errors"][0].startswith("confirm 'Confirm': the device still shows"), res["errors"])

    def test_fails_when_no_screen_of_the_request_offers_the_label(self):
        step = {"action": "host", "request": "setlabel Foo", "confirm": "Abort", "expect": {"screen": "prompt"}}
        for answer in (shows(LABEL_FOO), answers_with("Foo", LABEL_FOO, MENU)):
            with self.subTest(answer=answer):
                res, d = self.play([step], [answer])
                self.assertEqual(verdict(res)[:2], (False, 0))
                self.assertTrue(res["errors"][0].startswith("confirm 'Abort': no screen of the request offers it"), res["errors"])

    def test_a_request_that_shows_no_screen_is_not_held_against_the_device(self):
        step = {"action": "host", "request": "getlabel", "confirm": "Confirm", "expect": {"response": "Specter-DIY"}}
        res, d = self.play([step], [answers_with("Specter-DIY", MENU)])
        self.assertEqual(verdict(res), (True, 1))

    def test_the_screen_under_a_request_is_not_one_of_its_own(self):
        ask = screen("prompt", "Lock the device?", buttons=["Cancel", "Confirm"], popup=True)
        step = {"action": "host", "request": "setlabel Foo", "confirm": "Cancel", "expect": {"response": "error: User cancelled"}}
        res, d = self.play([step], [answers_with("error: User cancelled", LABEL_FOO, ask)], first=ask)
        self.assertEqual(verdict(res), (True, 1))

    def test_the_label_of_the_story_is_what_the_device_gets(self):
        cancelled = {"action": "host", "request": "setlabel Bar", "confirm": "Cancel", "expect": {"response": "error: User cancelled"}}
        label_bar = screen("prompt", "\n\nSet device label to: Bar\n", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([setlabel(), cancelled], [answers_with("Foo", LABEL_FOO, MENU), answers_with("error: User cancelled", label_bar, MENU)])
        self.assertEqual(verdict(res), (True, 2))
        self.assertEqual(d.asked, [("host", "setlabel Foo", "Confirm"), ("host", "setlabel Bar", "Cancel")])

    def test_the_confirm_error_comes_first_when_the_screen_is_wrong_too(self):
        other = screen("prompt", "\n\nSet device label to: Bar\n", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([setlabel()], [shows(other)])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertTrue(res["errors"][0].startswith("confirm 'Confirm': the device still shows"), res["errors"])
        self.assertTrue(any(e.startswith("title: expected") for e in res["errors"]), res["errors"])

    def test_a_request_of_more_screens_than_one_observe_takes_is_judged_on_all_of_them(self):
        way = [screen("progress", f"Signing input {n}") for n in range(8)]
        res, d = self.play([setlabel()], [answers_with("Foo", *way, LABEL_FOO, MENU)])
        self.assertEqual((verdict(res), res.get("late_screens")), ((True, 1), 2), "the prompt and the menu under it")

    def test_a_request_that_shows_no_screen_is_not_waited_for(self):
        res, d = self.play([host_stories()["host.setlabel"]["steps"][5]], [answers_with("Specter-DIY")])
        self.assertEqual((verdict(res), d.waits), ((True, 1), [R.FIRST_WAIT]))

    def test_sign_cancelled_passes_on_the_transaction_screen_and_the_one_under(self):
        """Step 5 of `host.sign_cancel` as the board showed it on 2026-12-10: a transaction popup with
        Cancel and Confirm, then the menu it came from (the amount is masked in the board's trace)."""
        step = host_stories()["host.sign_cancel"]["steps"][5]
        review = screen("transaction", "Inputs:\n0.00010000 tBTC\nfrom \"Default\"", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([step], [answers_with("error: User cancelled", review, MENU)])
        self.assertEqual(verdict(res), (True, 1))
        outputs = screen("transaction", "Outputs:", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([step], [answers_with("error: User cancelled", outputs, MENU)])
        self.assertEqual(verdict(res)[:2], (False, 0))


class ARequestOfTheHostWithoutAConfirm(unittest.TestCase):
    def test_is_judged_on_its_answer_as_before(self):
        steps = [host_stories()["host.setlabel"]["steps"][i] for i in (4, 5, 7)]
        self.assertTrue(all("confirm" not in st for st in steps))
        d = FakeDevice(MENU, [answers_with("error: Device label cannot be empty", MENU), answers_with("Specter-DIY", MENU),
                              answers_with("Foo", MENU)])
        res = R.run_story(d, story_of(*steps))
        self.assertEqual(verdict(res), (True, 3))
        self.assertEqual(d.asked, [("host", "setlabel", "Confirm"), ("host", "getlabel", "Confirm"), ("host", "getlabel", "Confirm")],
                         "the device gets the default label, as before")

    def test_fails_when_the_answer_differs_as_before(self):
        d = FakeDevice(MENU, [answers_with("Bar", MENU)])
        res = R.run_story(d, story_of(host_stories()["host.setlabel"]["steps"][5]))
        self.assertEqual(verdict(res), (False, 0, ["response: expected 'Specter-DIY', got 'Bar'"]))

    def test_is_judged_on_the_screens_of_its_request_as_one_with_a_confirm(self):
        for answer, ok in ((answers_with("Foo", LABEL_FOO, MENU), True), (answers_with("Foo", MENU), False)):
            with self.subTest(answer=answer["screens"]):
                d = FakeDevice(MENU, [answer])
                res = R.run_story(d, story_of(setlabel(confirm=False)))
                self.assertEqual(verdict(res)[:2], (True, 1) if ok else (False, 0))


def sign_step() -> dict:
    """Step 5 of `host.sign_confirm`: the request `sign`, with its confirm label and the PSBT whose
    signatures the answer has to carry."""
    return host_stories()["host.sign_confirm"]["steps"][5]


REVIEW = screen("transaction", "Inputs:\n0.00010000 tBTC\nfrom \"Default\"", buttons=["Cancel", "Confirm"], popup=True)
# what the port answered that request on the loopback of 2026-12-10, with the real wallet: the PSBT with more in it
# than the one of the story, signed with the same signature (the test material of the stories, nothing real)
PORT_ANSWER = (
    "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YF"
    "AAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgIDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6VHMEQCIA3/NHbkTs3IqOYj0P0W04ZVx869rZqhWiB0dUjjBx0/AiAxlMEyDS5JiJOqJzhrZRUkGIm0H44SJEcZsdSy"
    "WtDTRgEiBgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pRhzxdoKVAAAgAEAAIAAAACAAQAAAAAAAAAAIgIDOtrv8Bg4e/Uodc/QqC/yloDwQuFQEMtbcWspdnNmmDYYc8XaClQAAIABAACAAAAAgAEAAAACAAAAAAA="
)


class TheAnswerOfASign(unittest.TestCase):
    """`response_psbt_sigs_like`: what a story expects of the answer of a `sign`. check_expectation does not
    read it: the runner judges it as the Robot keyword does, on the partial signatures of the PSBT. They are
    read here by a stand-in for the reader of the harness; the last two tests use that reader itself, where
    the legacy tree is on the machine."""
    READ = {
        sign_step()["expect"]["response_psbt_sigs_like"]: {"035d49ec": "3044020122"},
        "the PSBT of the story, written as the port writes it": {"035d49ec": "3044020122"},
        "a PSBT signed for another input": {"035d49ec": "3044020199"},
    }

    def read(self, psbt: str) -> dict:
        """The stand-in reader: the signatures of the PSBTs it knows, the error of the harness's for another."""
        if psbt not in self.READ:
            raise AssertionError(f"cannot compare PSBT signatures: embit not importable (not a PSBT: {psbt[:16]!r})")
        return dict(self.READ[psbt])

    def play(self, answer, screens=(REVIEW, MENU)):
        with mock.patch.object(K, "_psbt_signatures", self.read):
            d = FakeDevice(MENU, [answers_with(answer, *screens)])
            return R.run_story(d, story_of(sign_step())), d

    def real(self) -> dict | None:
        """What the reader of the harness makes of the PSBT of the story; None where it cannot (no legacy tree)."""
        try:
            return K._psbt_signatures(sign_step()["expect"]["response_psbt_sigs_like"])
        except AssertionError:
            return None

    def test_passes_when_the_signatures_are_those_of_the_story_however_the_psbt_is_written(self):
        res, d = self.play("the PSBT of the story, written as the port writes it")
        self.assertEqual((verdict(res), d.asked), ((True, 1), [("host", sign_step()["request"], "Confirm")]))

    def test_passes_when_the_answer_is_the_psbt_of_the_story(self):
        self.assertEqual(verdict(self.play(sign_step()["expect"]["response_psbt_sigs_like"])[0]), (True, 1))

    def test_fails_when_a_signature_is_not_one_of_the_story(self):
        res, _ = self.play("a PSBT signed for another input")
        self.assertEqual(verdict(res), (False, 0, [f"{R.PSBT_LIKE}: the partial signatures of the answer differ from those of the story"]))

    def test_fails_when_the_answer_is_no_signed_psbt(self):
        for answer in (b"NOT A PSBT AT ALL", b"", "error: Device is locked"):
            with self.subTest(answer=answer):
                res, _ = self.play(answer)
                self.assertEqual(verdict(res)[:2], (False, 0))
                self.assertTrue(res["errors"][0].startswith("response_psbt_sigs_like: cannot compare the signatures"), res["errors"])

    def test_the_placeholder_of_the_spec_model_is_not_judged_as_the_keyword_does_not_judge_it(self):
        self.assertEqual(verdict(self.play(PLACEHOLDER_SIGNED)[0]), (True, 1))

    def test_the_screen_is_judged_with_the_signatures(self):
        res, _ = self.play("the PSBT of the story, written as the port writes it", screens=(MENU,))
        self.assertEqual(verdict(res), (False, 0, ["screen: expected 'transaction', device shows 'menu' ('Menu')"]))

    def test_with_the_reader_of_the_harness_the_answer_of_the_port_signs_as_the_story_expects(self):
        if self.real() is None:
            self.skipTest("the legacy tree (embit) is not on this machine")
        d = FakeDevice(MENU, [answers_with(PORT_ANSWER, REVIEW, MENU)])
        self.assertEqual(verdict(R.run_story(d, story_of(sign_step()))), (True, 1))

    def test_and_a_signature_that_differs_by_one_byte_fails(self):
        if self.real() is None:
            self.skipTest("the legacy tree (embit) is not on this machine")
        raw = bytearray(base64.b64decode(PORT_ANSWER))
        signature = bytes.fromhex(next(iter(self.real().values())))
        end = raw.find(signature)
        self.assertGreaterEqual(end, 0, "the signature of the story is in the answer of the port")
        raw[end + len(signature) - 1] = 0x81  # the sighash flag byte after the DER: another signature
        d = FakeDevice(MENU, [answers_with(base64.b64encode(bytes(raw)), REVIEW, MENU)])
        res = R.run_story(d, story_of(sign_step()))
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertEqual(res["errors"][0], "response_psbt_sigs_like: the partial signatures of the answer differ from those of the story")


@unittest.skipUnless((LOOPBACK_RUN / "loopback.legacy_v1.traces.tar.gz").exists(),
                     f"the traces of the loopback run are not under {LOOPBACK_RUN}")
class TheLoopbackRunOfLegacyV1(unittest.TestCase):
    """The 24 stories of legacy_v1 on the traces of the run of 2026-12-10 that the fix made on the
    loopback, the evidence of #187: replayed here, they give the verdicts of that run, story for
    story.

    Replayed as the run took them: the stories are read as the file was at the commit that landed
    the run, not as the file is. A story gains steps after a run (`host.signmessage` gained two
    with #241), and the traces of the run say nothing of the steps that came after."""

    def load(self):
        log = (LOOPBACK_RUN / "loopback.legacy_v1.after.log").read_text()
        run = json.loads([line for line in log.splitlines() if line.startswith('{"target":')][-1])
        tar = tarfile.open(LOOPBACK_RUN / "loopback.legacy_v1.traces.tar.gz")
        shown = subprocess.run(["git", "show", f"{LOOPBACK_AT}:spec/stories/legacy_v1.json"],
                               cwd=ROOT, capture_output=True, text=True)
        if shown.returncode != 0:
            tar.close()
            self.skipTest(f"the commit {LOOPBACK_AT[:7]}, which landed the run, is not in this checkout")
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as kept:
            kept.write(shown.stdout)
            kept.flush()
            stories = R.load_stories("recorded", [], Path(kept.name))
        # the run holds the 24 stories legacy_v1.json had on 2026-12-10, and the tar holds their traces alone
        return run, tar, [s for s in stories if s["id"] in run["stories"]]

    def test_every_story_the_run_took_is_still_in_the_file(self):
        """The evidence keeps saying of the file what it said: no story it ran was dropped since."""
        run, tar, _ = self.load()
        now = {s["id"] for s in R.load_stories("recorded", [], STORIES / "legacy_v1.json")}
        tar.close()
        self.assertEqual(sorted(set(run["stories"]) - now), [])

    def test_replayed_on_its_traces_the_run_keeps_its_verdicts(self):
        run, tar, stories = self.load()
        self.assertEqual((run["passed"], run["failed"], run["skipped"], run["not_judged"]), (24, 0, 0, 0))
        absent = ["sd"] if run["board"]["sd"] is False else None
        for story in stories:
            with self.subTest(story=story["id"]):
                trace = json.load(tar.extractfile(f"traces/{story['id']}.serial.json"))["steps"]
                res = R.run_story(FakeDevice(*replay(trace, story)), story, absent)
                self.assertEqual(verdict(res), (True, len(story["steps"])), res)
        tar.close()

    def test_replayed_in_events_pacing_the_run_keeps_its_verdicts_too(self):
        """On a console that is synchronous, with the requests of the host over the queue of the
        line: 26 steps of the host among them, 11 with a confirm label."""
        run, tar, stories = self.load()
        absent = ["sd"] if run["board"]["sd"] is False else None
        hosts = 0
        for story in stories:
            with self.subTest(story=story["id"]):
                trace = json.load(tar.extractfile(f"traces/{story['id']}.serial.json"))["steps"]
                d = FakeDevice(*replay(trace, story), synchronous=True, board=True)
                res = R.run_story(d, story, absent, R.EVENTS)
                self.assertEqual(verdict(res), (True, len(story["steps"])), res)
                self.assertEqual(d.gui.waits, 0)
                hosts += sum(st.get("action") == "host" for st in story["steps"])
        tar.close()
        self.assertEqual(hosts, 26)

    def test_every_request_with_a_confirm_ends_on_the_screen_it_started_from(self):
        """The fact of the device the confirm rule rests on, read from the traces: the device runs the
        whole request itself, shows its screens, and when the request is over the screen that was
        under it is back."""
        _, tar, stories = self.load()
        seen = 0
        for story in stories:
            trace = json.load(tar.extractfile(f"traces/{story['id']}.serial.json"))["steps"]
            acting = iter(st for st in story["steps"] if st.get("action") is not None)
            screens, waiting = [], None  # the screens since the last action; a request of a confirm label, not over yet

            def settled():
                """A request of a confirm label is over: it showed a screen of its own, and the screen that was
                under it is back."""
                nonlocal seen
                if waiting is None:
                    return
                seen += 1
                name = f"{story['id']}: {waiting[0][:30]}"
                self.assertGreaterEqual(len(screens), 2, name + ": a screen of the request, then one under it")
                self.assertTrue(R.same_screen(waiting[1], event_of(screens[-1])), name)

            for entry in trace:
                if entry.get("step") != "action":
                    screens.append(entry)
                    continue
                settled()
                step = next(acting)
                waiting = ((step["request"], event_of(screens[-1]))
                           if step["action"] == "host" and "confirm" in step else None)
                screens = []
            settled()
        tar.close()
        self.assertEqual(seen, 11)
    def test_is_judged_on_the_screen_it_leaves_not_on_one_on_the_way(self):
        click = {"action": "click", "label": "Generate new key", "expect": {"screen": "menu", "title": "What do you want to do?"}}
        progress = screen("progress", "Generating...")
        d = FakeDevice(PIN_AGAIN, [{"screens": [(0.0, progress), (10.0, MENU)]}])
        res = R.run_story(d, story_of(click))
        self.assertEqual((verdict(res), res.get("late_screens")), ((True, 1), 1))
        d = FakeDevice(PIN_AGAIN, [{"screens": [(0.0, MENU), (0.5, PHRASE)]}])
        res = R.run_story(d, story_of(click))
        self.assertEqual(verdict(res)[:2], (False, 0))


class AConsoleThatIsSynchronous(unittest.TestCase):
    """`--pacing events`, on a console whose !identity says it is synchronous: a step is judged on
    what the console said for it, as the default judges it on what it waited for, and nothing is
    waited for. The requests of the host go through BoardUSB.query itself, over the queue of the
    line, as they do on a board."""

    def play(self, steps, first, answers, absent=None):
        d = FakeDevice(first, answers, synchronous=True, board=True)
        return R.run_story(d, story_of(*steps), absent, R.EVENTS), d

    def test_a_step_is_judged_on_what_the_console_said_and_nothing_is_waited_for(self):
        res, d = self.play([{"action": "pin", "value": "1234"}, LOOK_PIN], PIN_NEW, [shows(PIN_AGAIN)])
        self.assertEqual(verdict(res), (True, 2))
        self.assertEqual((d.gui.waits, d.clock), (0, 0.0))

    def test_the_trace_is_the_one_the_waits_give(self):
        steps = [{"action": "pin", "value": "1234"}, LOOK_PIN, LOOK_PIN]
        waited = FakeDevice(PIN_NEW, [shows(PIN_AGAIN)])
        said = FakeDevice(PIN_NEW, [shows(PIN_AGAIN)], synchronous=True)
        self.assertEqual(verdict(R.run_story(waited, story_of(*steps))), (True, 3))
        self.assertEqual(verdict(R.run_story(said, story_of(*steps), pacing=R.EVENTS)), (True, 3))
        self.assertEqual(said.trace.steps, waited.trace.steps)
        self.assertEqual((waited.waits, waited.clock), ([R.LOAD_WAIT, 0.8], 0.8), "the default waited")
        self.assertEqual((said.gui.waits, said.clock), (0, 0.0), "the events did not")

    def test_a_screen_a_board_shows_ten_seconds_later_is_shown_with_the_answer(self):
        look = {"expect": {"screen": "menu", "title": "What do you want to do?"}}
        progress = screen("progress", "Generating...")
        res, d = self.play([{"action": "click", "label": "Generate new key"}, look], PIN_AGAIN,
                           [{"screens": [(0.0, progress), (10.0, MENU)]}])
        self.assertEqual(verdict(res), (True, 2))
        self.assertEqual((res.get("late_screens"), d.gui.waits), (None, 0))

    def test_the_screen_the_action_leaves_is_the_one_judged(self):
        click = {"action": "click", "label": "Generate new key", "expect": {"screen": "menu", "title": "What do you want to do?"}}
        res, _ = self.play([click], PIN_AGAIN, [{"screens": [(0.0, MENU), (0.0, PHRASE)]}])
        self.assertEqual((verdict(res)[:2], res.get("late_screens")), ((False, 0), None))
        self.assertTrue(res["errors"][0].startswith("screen: expected 'menu', device shows 'mnemonic_new'"), res["errors"])

    def test_an_action_that_shows_no_screen_has_the_screen_asked_for(self):
        click = {"action": "click", "label": "Device settings", "expect": {"screen": "pin"}}
        res, d = self.play([click, click], PIN_AGAIN, [])
        self.assertEqual((verdict(res), d.asks), ((True, 2), 3), "the first screen, and one for each action")

    def test_a_screen_changed_in_place_is_on_the_line(self):
        look = {"expect": {"screen": "wallet_address", "note": "Receiving address #1"}, "in_place": True}
        click = {"action": "click", "label": "<RIGHT>"}
        res, d = self.play([click, look], ADDRESS_0, [{"shown": ADDRESS_1}])
        self.assertEqual((verdict(res), d.asks), ((True, 2), 1))

    def test_a_request_of_the_host_is_judged_on_its_screens_and_its_answer(self):
        res, d = self.play([setlabel(), {"expect": {"screen": "menu"}}], MENU, [answers_with("Foo", LABEL_FOO, MENU)])
        self.assertEqual((verdict(res), d.asked), ((True, 2), [("host", "setlabel Foo", "Confirm")]))

    def test_a_request_that_shows_no_screen_is_not_held_against_the_device(self):
        step = {"action": "host", "request": "getlabel", "confirm": "Confirm", "expect": {"response": "Specter-DIY"}}
        res, d = self.play([step], MENU, [answers_with("Specter-DIY")])
        self.assertEqual((verdict(res), d.asks), ((True, 1), 2))

    def test_the_acknowledgement_of_a_request_does_not_end_the_next_one(self):
        getlabel = {"action": "host", "request": "getlabel", "confirm": "Confirm", "expect": {"response": "Specter-DIY"}}
        answers = [answers_with("Foo", LABEL_FOO, MENU), answers_with("Specter-DIY", MENU)]
        res, _ = self.play([setlabel(), getlabel], MENU, answers)
        self.assertEqual(verdict(res), (True, 2))
        with mock.patch.object(R, "settled", lambda device, timeout: None):
            res, _ = self.play([setlabel(), getlabel], MENU, answers)
        self.assertEqual(verdict(res)[:2], (False, 1), "the acknowledgement of the first request ended the second")
        self.assertIn("response: expected 'Specter-DIY', got ''", res["errors"])

    def test_a_request_the_device_refuses_is_answered_with_nothing_and_waits_for_none(self):
        began = time.monotonic()
        res, d = self.play([setlabel()], MENU, [{"refused": "a request of the host is waiting for the user"}])
        self.assertEqual(verdict(res)[:2], (False, 0))
        self.assertIs(d.usb.last_ack["ok"], False)
        self.assertLess(time.monotonic() - began, R.SETTLE_WAIT)

    def test_a_request_whose_acknowledgement_never_comes_is_not_judged(self):
        answer = {"answer": b"Foo", "screens": [(0.0, LABEL_FOO), (0.0, MENU)], "no_ack": True}
        with mock.patch.object(R, "SETTLE_WAIT", 0.05):
            res, _ = self.play([setlabel()], MENU, [answer])
        self.assertEqual(verdict(res), (None, "TimeoutError: the console did not acknowledge the request of the host within 0 s"))

    def test_a_request_of_more_screens_than_one_observe_takes_is_judged_on_all_of_them(self):
        way = [screen("progress", f"Signing input {n}") for n in range(8)]
        res, _ = self.play([setlabel()], MENU, [answers_with("Foo", *way, LABEL_FOO, MENU)])
        self.assertEqual((verdict(res), res.get("late_screens")), ((True, 1), 2), "the prompt and the menu under it")

    @unittest.skipUnless(BOARD_RUN.exists(), f"the traces of the board run are not under {BOARD_RUN}")
    def test_replayed_on_the_traces_of_the_board_the_suites_keep_their_verdicts(self):
        with tarfile.open(BOARD_RUN / "traces.tar.gz") as tar:
            for suite in TheThreeSuites.FILES:
                with self.subTest(suite=suite):
                    log = (BOARD_RUN / f"{suite}.log").read_text()
                    board = json.loads([line for line in log.splitlines() if line.startswith('{"target":')][-1])
                    absent = ["sd"] if board["board"]["sd"] is False else None
                    for story in R.load_stories(suite, []):
                        sid = story["id"]
                        trace = json.load(tar.extractfile(f"{suite}/traces/{sid}.serial.json"))["steps"]
                        d = FakeDevice(*replay(trace), synchronous=True)
                        res = R.run_story(d, story, absent, R.EVENTS)
                        self.assertEqual(verdict(res), verdict(board["stories"][sid]),
                                         f"{sid}: the board said {board['stories'][sid]}, the replay says {res}")
                        self.assertEqual(d.gui.waits, 0)


class TheThreeSuites(unittest.TestCase):
    FILES = {"recorded": 256, "edges": 383, "wallet_types": 32}

    def test_their_steps_are_what_the_files_say(self):
        for suite, total in self.FILES.items():
            with self.subTest(suite=suite):
                stories = R.load_stories(suite, [])
                steps = [st for story in stories for st in story["steps"]]
                self.assertEqual(len(steps), total)
                self.assertEqual(R.count_steps(stories), {"look": 0, "host": 0, "action": total, "confirm": 0})
                self.assertEqual(sum("action" not in st for st in steps), 0)
                self.assertEqual(sum(st.get("action") == "host" for st in steps), 0)

    def test_legacy_v1_has_the_looks_and_the_confirms_the_issue_counts(self):
        # the issue counted 91 looks, 26 host steps, 212 actions and 11 confirms; the file is
        # written by hand and stories come after it (the signature of the master public key, the
        # confirmation of a wallet, the key deleted on flash), each with its own: so the file has
        # at least what the issue counted, and what it counts is what its steps are
        stories = R.load_stories("recorded", [], STORIES / "legacy_v1.json")
        steps = [st for story in stories for st in story["steps"]]
        counted = R.count_steps(stories)
        for kind, least in {"look": 91, "host": 26, "action": 212, "confirm": 11}.items():
            self.assertGreaterEqual(counted[kind], least, kind)
        self.assertEqual(sum("action" not in st for st in steps), counted["look"])
        self.assertEqual(sum(st.get("action") == "host" for st in steps), counted["host"])
        self.assertEqual(sum(st.get("action") == "host" and "confirm" in st for st in steps), counted["confirm"])

    @unittest.skipUnless(BOARD_RUN.exists(), f"the traces of the board run are not under {BOARD_RUN}")
    def test_replayed_on_the_traces_of_the_board_they_keep_its_verdicts(self):
        with tarfile.open(BOARD_RUN / "traces.tar.gz") as tar:
            for suite in self.FILES:
                with self.subTest(suite=suite):
                    log = (BOARD_RUN / f"{suite}.log").read_text()
                    board = json.loads([line for line in log.splitlines() if line.startswith('{"target":')][-1])
                    absent = ["sd"] if board["board"]["sd"] is False else None
                    stories = R.load_stories(suite, [])
                    self.assertEqual(len(stories), len(board["stories"]))
                    for story in stories:
                        sid = story["id"]
                        trace = json.load(tar.extractfile(f"{suite}/traces/{sid}.serial.json"))["steps"]
                        d = FakeDevice(*replay(trace))
                        res = R.run_story(d, story, absent)
                        was = board["stories"][sid]
                        self.assertEqual(verdict(res), verdict(was), f"{sid}: the board said {was}, the replay says {res}")
                    verdicts = [s["ok"] for s in board["stories"].values()]
                    self.assertEqual((verdicts.count(True), verdicts.count("skip"), verdicts.count(False), verdicts.count(None)),
                                     (board["passed"], board["skipped"], board["failed"], board["not_judged"]))
                    self.assertEqual((board["failed"], board["not_judged"]), (0, 0))


class ThePacingIsRefusedWhereItCannotHold(unittest.TestCase):
    """`--pacing events` on anything but a console whose !identity says it is synchronous: nothing
    runs, and the exit code is 2. No console is opened here: the session of a serial target is
    one that answers !identity and !status from what the test says."""

    BOARD = {"event": "identity", "board": "STM32F469I-DISCO", "spec": "fa39eb7", "sd": False}
    STORY = {"id": "made.up", "setup": {}, "steps": [{"action": "pin", "value": "1234"}, LOOK_PIN]}

    def main(self, argv: list[str], identity: dict = BOARD):
        class Session:
            def __init__(self, *options, **named):
                self._backend = self

            def read_identity(self) -> dict:
                return dict(identity)

            def status(self) -> dict:
                return {"sd": identity.get("sd")}

            def close(self) -> None:
                pass

        devices = []
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "stories.json").write_text(json.dumps({"stories": [self.STORY]}))
            args = ["run_stories.py", "--stories", str(Path(tmp) / "stories.json"), "--out", tmp, *argv]
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(sys, "argv", args), \
                    mock.patch("specter_harness.device.DeviceSession", side_effect=Session) as session, \
                    mock.patch.object(R, "new_session", lambda *a, **k: devices.append(
                        FakeDevice(PIN_NEW, [shows(PIN_AGAIN)], synchronous=True)) or devices[-1]), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = R.main()
            said = [line for line in out.getvalue().splitlines() if line.startswith('{"target":')]
        return code, out.getvalue(), err.getvalue(), session.call_count, devices, (json.loads(said[-1]) if said else None)

    def test_without_the_serial_target_nothing_is_opened(self):
        code, _, err, opened, devices, _ = self.main(["--pacing", "events"])
        self.assertEqual((code, opened, devices), (2, 0, []))
        self.assertIn("--pacing events is refused, nothing ran, the exit code is 2", err)

    def test_on_a_console_that_does_not_say_it_is_synchronous_no_story_runs(self):
        for identity in (self.BOARD, {**self.BOARD, "console": "async"}):
            with self.subTest(console=identity.get("console")):
                code, out, _, opened, devices, summary = self.main(
                    ["--target", "serial", "--console", "socket://127.0.0.1:1", "--spec", "fa39eb7", "--wipe", "--pacing", "events"],
                    identity)
                self.assertEqual((code, opened, devices), (2, 1, []), "the identity was read; no story ran")
                self.assertEqual((summary["pacing"], summary["verdict"], summary["stories"]),
                                 ("events", "the console is not said to be synchronous: nothing ran", {}))
                self.assertIn("nothing ran, the exit code is 2", out)

    def test_on_a_console_that_says_it_is_synchronous_the_stories_run_without_a_wait(self):
        code, _, _, opened, devices, summary = self.main(
            ["--target", "serial", "--console", "socket://127.0.0.1:1", "--spec", "fa39eb7", "--wipe", "--pacing", "events"],
            {**self.BOARD, "console": "sync"})
        self.assertEqual((code, opened, summary["pacing"], summary["passed"]), (0, 1, "events", 1),
                         "one session: the one that read the identity")
        self.assertEqual((verdict(summary["stories"]["made.up"]), devices[0].gui.waits), ((True, 2), 0))


def replay(trace: list[dict], story: dict | None = None) -> tuple[dict, list[dict]]:
    """The first screen and the answers of a fake device from the trace of a story: what the device
    showed after each action, in the order of the actions.

    Given the story too, what the trace cannot stand in for is taken from it: a request of the host
    is answered as its step expects (answer_of); a screen the trace keeps masked gets what the story
    expects of it, field by field (told); and the screen a finished request ends on is the one it
    started from, as on the device. Without the story the trace has to say it all."""
    first, groups = trace[0], []  # the screen the story starts on; [an action, the screens after it]
    for entry in trace[1:]:
        if entry.get("step") == "action":
            groups.append([entry, []])
        elif groups:
            groups[-1][1].append(entry)
        else:
            first = entry
    if story is None:
        answers = []
        for _, entries in groups:
            answers.append(shows())
            answers[-1]["screens"].extend((0.0, event_of(e)) for e in entries)
        return event_of(first), answers
    shown = event_of(first)
    opening = list(itertools.takewhile(lambda st: st.get("action") is None, story["steps"]))
    if opening:
        shown = told(shown, join(R.screen_part(st["expect"]) for st in opening))
    start, answers = shown, []
    for step, goal, (_, entries) in zip(acting_steps(story), goals_of(story), groups):
        events = [event_of(e) for e in entries] or [shown]
        if R.same_screen(shown, events[-1]):
            events[-1] = shown
        answer = {}
        goal, under = goal  # what the looks after a request expect of the screen it ends on
        if step["action"] == "host":
            at = 0 if len(events) > 1 else None  # a screen of the request, when it showed one
            answer["answer"] = answer_of(step)
        else:
            at, under = len(events) - 1, {}
        if goal and at is not None and check_expectation(events[at], goal):
            events[at] = told(events[at], goal)
        if under and check_expectation(events[-1], under):
            events[-1].update(told(events[-1], under))  # in place: it is the screen the next request starts from
        answers.append({"screens": list(zip([0.0] * len(events), events)), **answer})
        shown = events[-1]
    return start, answers
FIELDS = {"screen": "template", "buttons": "buttons", "buttons_exact": "buttons"}


def told(event: dict, expect: dict) -> dict:
    """The screen of a trace with what the story expects of it: each field the expectation names is
    the expectation's (the trace keeps some texts masked), the rest stays as the device showed it."""
    out = dict(event)
    for key, value in expect.items():
        field = FIELDS.get(key, key.split("_")[0])  # title_contains names a title, note a note
        out[field] = [{"text": SYMBOL_ALIASES.get(t, t)} for t in value] if field == "buttons" else value
    return out


def join(parts) -> dict:
    """Expectations of one screen, in one."""
    return dict(pair for part in parts for pair in part.items())


def acting_steps(story: dict) -> list[dict]:
    return [st for st in story["steps"] if st.get("action") is not None]


def looks_after(steps: list[dict], i: int) -> list[dict]:
    """The looks that follow the step at `i` without an action between: they look at one screen."""
    return list(itertools.takewhile(lambda st: st.get("action") is None, steps[i + 1:]))


def goals_of(story: dict) -> list[dict]:
    """For each step that acts: what the story expects of the screen its action leaves, and what a
    request also expects of its own screens. An action is judged, and so are the looks that follow
    it, on the screen it leaves: the expectations are one. A request shows screens of its own before
    it ends on the screen it started from: the looks after it see that one, its own expectation sees
    the screens of the request."""
    goals, steps = [], story["steps"]
    for i, step in enumerate(steps):
        if step.get("action") is None:
            continue
        own = [R.screen_part(step.get("expect") or {})]
        after = [R.screen_part(st["expect"]) for st in looks_after(steps, i)]
        goals.append((join(own + after), join(after)) if step["action"] == "host" else (join(own + after), {}))
    return goals


def answer_of(step: dict) -> bytes:
    """What the fake device answers a request when a trace is replayed: what the story expects of that
    answer, its value, the PSBT of the story, or a string of the shape it asks. The trace keeps the
    answer masked."""
    expect = step["expect"]
    if "response" in expect:
        return expect["response"].encode()
    if "response_psbt_sigs_like" in expect:
        return expect["response_psbt_sigs_like"].encode()
    return shaped(expect["response_regex"]).encode()


def shaped(regex: str) -> str:
    """A string of the shape a regex asks when it asks for one class of characters, so many times
    (`^[A-Za-z0-9+/=]{88}$`): `A`, that many times."""
    return "A" * int(re.search(r"\{(\d+)\}", regex)[1])


if __name__ == "__main__":
    unittest.main()
