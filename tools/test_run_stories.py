#!/usr/bin/env python3
"""The runner of the stories without a board and without a simulator: the screens are made up here.

  .venv/bin/python tools/test_run_stories.py

A device of this file answers the steps of a story with the screens a test gives it, at the times
the test gives them. With it the two defects of the board run of 2026-12-10 (#54) are reproduced,
a step without an action and a request of the host with a confirm, and the three suites are
replayed on the traces the board gave for them that day: their verdicts must not change.
"""
from __future__ import annotations

import json
import sys
import tarfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_stories as R  # noqa: E402
from specter_harness.device import StoryTrace  # noqa: E402
from specter_harness.spec import LEGACY_CLASS_TO_TEMPLATE, SYMBOL_ALIASES  # noqa: E402

CLASS_OF = {template: legacy for legacy, template in LEGACY_CLASS_TO_TEMPLATE.items()}
STORIES = ROOT / "spec" / "stories"
BOARD_RUN = ROOT / "docs" / "research" / "experiments" / "2026-12-10-m2-story-suites-on-the-board"


def same_screen(a: dict, b: dict) -> bool:
    """Two events tell of one screen, as the harness pairs the screens of two traces."""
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


class FakeDevice:
    """A device made up for a test: it answers each step that acts with what the test says.

    `answers` has one entry for each step of the story that acts, in the order of the story
    (`shows`, `answers_with`): the screens the device shows afterwards and when, in seconds after
    the step. An entry with `shown` changes the screen without telling the line, as the legacy
    firmware changes a screen in place; a step with no entry changes nothing. The clock of the
    device moves only while the runner waits for a screen, so a wait of 45 seconds costs no time.
    What is asked for again comes back with a new sequence number, as the port answers `screen`.
    `asked` is what the runner sent, `waits` the timeouts it waited with.
    """

    def __init__(self, first: dict, answers: list[dict] | None = None):
        self.trace = StoryTrace()
        self.usb = FakeHost()
        self.gui = self
        self.answers = list(answers or [])
        self.clock = 0.0
        self.seq = 1
        self.waits: list[float] = []
        self.asked: list[tuple] = []
        self.shown = {**first, "seq": 1}
        self._marker = None
        self._to_come: list[tuple[float, int, dict]] = []
        self._arrived: list[dict] = []

    def _act(self, kind: str, asked: tuple, **trace) -> None:
        self.asked.append(asked)
        self.trace.add_action(kind, **trace)
        self._marker = self.seq
        self._take()

    def _take(self) -> dict | None:
        entry = self.answers.pop(0) if self.answers else None
        if entry:
            if entry.get("shown"):
                self.shown = dict(entry["shown"])
            for n, (after, scr) in enumerate(entry.get("screens", [])):
                self._to_come.append((self.clock + after, n, scr))
        return entry

    def click(self, text: str, value=None) -> None:
        self._act("click", ("click", text), label=text)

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
        self.trace.add_action("host", request=data)
        self._marker = self.seq
        entry = self._take()
        return entry.get("answer", b"") if entry else b""

    def current_screen(self, timeout: float = 30.0) -> dict:
        self.seq += 1
        ev = {**self.shown, "seq": self.seq}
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
        self.assertEqual(verdict(res)[:2], (False, 0))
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

    def test_sign_cancelled_passes_on_the_screens_the_board_showed(self):
        step = host_stories()["host.sign_cancel"]["steps"][5]
        review = screen("transaction", "Inputs:\n0.00010000 tBTC\nfrom \"Default\"", buttons=["Cancel", "Confirm"], popup=True)
        res, d = self.play([step], [answers_with("error: User cancelled", review, MENU)])
        self.assertEqual(verdict(res), (True, 1))
        res, d = self.play([step], [answers_with("error: User cancelled", screen("transaction", "Outputs:", buttons=["Cancel", "Confirm"], popup=True), MENU)])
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


class AStepWithAnAction(unittest.TestCase):
    def test_is_judged_on_the_screen_it_leaves_not_on_one_on_the_way(self):
        click = {"action": "click", "label": "Generate new key", "expect": {"screen": "menu", "title": "What do you want to do?"}}
        progress = screen("progress", "Generating...")
        d = FakeDevice(PIN_AGAIN, [{"screens": [(0.0, progress), (10.0, MENU)]}])
        res = R.run_story(d, story_of(click))
        self.assertEqual((verdict(res), res.get("late_screens")), ((True, 1), 1))
        d = FakeDevice(PIN_AGAIN, [{"screens": [(0.0, MENU), (0.5, PHRASE)]}])
        res = R.run_story(d, story_of(click))
        self.assertEqual(verdict(res)[:2], (False, 0))


class TheThreeSuites(unittest.TestCase):
    FILES = {"recorded": ("recorded.json", 256), "edges": ("recorded_edges.json", 383), "wallet_types": ("wallet_types_v1.json", 32)}

    def test_their_steps_are_what_the_files_say(self):
        for suite, (name, total) in self.FILES.items():
            with self.subTest(suite=suite):
                stories = R.load_stories(suite, [])
                steps = [st for story in stories for st in story["steps"]]
                self.assertEqual(len(steps), total)
                self.assertEqual(R.count_steps(stories), {"look": 0, "host": 0, "action": total, "confirm": 0})
                self.assertEqual(sum("action" not in st for st in steps), 0)
                self.assertEqual(sum(st.get("action") == "host" for st in steps), 0)

    def test_legacy_v1_has_the_looks_and_the_confirms_the_issue_counts(self):
        stories = R.load_stories("recorded", [], STORIES / "legacy_v1.json")
        steps = [st for story in stories for st in story["steps"]]
        counted = R.count_steps(stories)
        self.assertEqual(counted, {"look": 91, "host": 26, "action": 212, "confirm": 11})
        self.assertEqual((sum("action" not in st for st in steps), sum(st.get("action") == "host" for st in steps),
                          sum(st.get("action") == "host" and "confirm" in st for st in steps)), (91, 26, 11))

    def test_replayed_on_the_traces_of_the_board_they_keep_its_verdicts(self):
        with tarfile.open(BOARD_RUN / "traces.tar.gz") as tar:
            for suite, (name, _) in self.FILES.items():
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


def replay(trace: list[dict]) -> tuple[dict, list[dict]]:
    """The first screen and the answers of a fake device from the trace of a story: what the device
    showed after each action, in the order of the actions."""
    first, answers = event_of(trace[0]), []
    for entry in trace[1:]:
        if entry.get("step") == "action":
            answers.append(shows())
        elif answers:
            answers[-1]["screens"].append((0.0, event_of(entry)))
    return first, answers


if __name__ == "__main__":
    unittest.main()
