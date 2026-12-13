#!/usr/bin/env python3
"""Known-answer tests for the alert of an error (#194).

  .venv/bin/python tools/specgen/test_errors.py

`Specter.handle_exception` (src/specter.py:125-154) shows an alert for an error: the name of the
error for its title and its text for its message when the legacy expects it, `Error!` and the
traceback otherwise; the button is OK, and OK answers `setup`, after which the main loop runs the
current menu again (src/specter.py:204-219): the init menu while no key is loaded, the main menu,
or the settings menu once one of its items is done. The screens that were up are gone.

The state is the spec's (`error`, spec/flows/core.json): a row enters it with the name of the
error and its text in its `error`, and three rows out say where OK goes. The ways held here are
the legacy simulator's own output (recorded_ways.json, recorded on 2026-12-11 by
docs/research/experiments/2026-12-11-ledger-and-error-alert/record_errors.py); the same file is
replayed in the Rust model by rust/model/tests/errors.rs. They are not a suite of spec/stories:
the Robot suites run every story on every executor, and only the legacy simulator can be without
a card (SPECTER_LEGACY_SD=absent), so the ways that need none are replayed in the two models
with the variable of their setup.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import validate_spec as V  # noqa: E402  (the replay of the stories by the gate)
from specter_harness.spec import SpecModel, load_spec, menu_buttons, normalize_label  # noqa: E402

RECORDED = ROOT / "docs/research/experiments/2026-12-11-ledger-and-error-alert/errors/recorded_ways.json"
WAYS = json.loads(RECORDED.read_text())["ways"]


def click(label):
    return {"do": "click", "label": label}


def story(way):
    """A recorded way as the gate's replay reads a story: its setup and its steps."""
    return {"id": way["id"], "setup": way["setup"], "steps": way["steps"]}


def model_of(way):
    return SpecModel(load_spec(), start=way["setup"]["state"], variables=dict(way["setup"]["vars"], test_mnemonic=True))


def walk(model, steps, upto=None):
    """The steps of a way up to `upto`; the screen the last one came to."""
    for st in steps[:upto]:
        if st["action"] == "pin":
            model.act_pin(st["value"])
        elif st["action"] == "click":
            model.act(click(st["label"]))
        else:
            raise AssertionError(f"the way has a step the models do not read: {st}")
    return model.trace[-1]


def alert_step(way):
    """The index of the alert in a way, and its expectation; None where the way has none."""
    for i, st in enumerate(way["steps"]):
        if st.get("expect", {}).get("screen") == "alert":
            return i, st
    return None


def alert_state(way_id):
    """The state the spec gives the alert of a way: `alert.sd_no_files` for the file of the card
    that does not match (a state of its own, recorded before), `error` for the rest."""
    return "alert.sd_no_files" if way_id.startswith("errors.sd_file_with_no_matching_file") else "error"


# where a way ends once OK is tapped: the state, and the stack under it
END = {
    "errors.mnemonic_saved_without_a_card_in_the_settings": ("settings", ["menu.main"]),
    "errors.sd_file_without_a_key_without_a_card": ("menu.init", []),
    "errors.sd_file_with_no_matching_file_without_a_key": ("menu.init", []),
    # the tap the legacy refuses is no step: the way stops on the menu that has the button
    "errors.wallet_saved_without_a_card": ("wallet.export", ["menu.main", "wallets.list"]),
}
MAIN_MENU = ("menu.main", [])

# (the screen the row starts from, what it reads, the button, the name, the text)
ROWS = (
    ("xpub.show", {"sd_absent": True, "mnemonic_loaded": True}, "\uf0c7 Save to SD", "Error!",
     "Something unexpected happened...\n\nTraceback (most recent call last):\n"),
    ("xpubs.save_format", {"sd_absent": True, "mnemonic_loaded": True, "xpubs.export": "account"},
     "Specter-DIY (plaintext)", "Application error", "Please insert SD card"),
    ("mnemonic.export", {"sd_absent": True, "mnemonic_loaded": True}, "Save to SD card (plaintext)", "Keystore error", "SD card is not present"),
    ("menu.main", {"sd_absent": True, "mnemonic_loaded": True}, "Open SD card file", "Host error", "SD card is not inserted"),
    ("import.source", {"sd_absent": True}, "Open SD card file", "Host error", "SD card is not inserted"),
    ("storage.flash", {"mnemonic_loaded": False}, "Save key", "Keystore error", "Recovery phrase is not loaded"),
    # the legacy keeps this button inactive without a card and a tap does nothing (recorded
    # 2026-12-11, the way `errors.wallet_saved_without_a_card`): the model takes the tap. That is
    # a finding of its own, not what is held here
    ("wallet.export", {"sd_absent": True, "mnemonic_loaded": True}, "Save to SD card", "Wallet error", "SD card is not present"),
)


def enter_error(start, variables, button):
    model = SpecModel(load_spec(), start=start, variables=dict(variables, network="regtest"))
    model.act(click(button))
    assert model.state == "error", f"the row into `error` is taken from {start}"
    return model


def rows_into_error(spec, start, button):
    return [t for t in spec["transitions"] if t["from"] == start and t.get("to") == "error"
            and normalize_label(t.get("arg")) == normalize_label(button)]


class TheRecordedWaysInTheSpecModel(unittest.TestCase):
    def test_every_recorded_way_replays_with_the_replay_of_the_gate(self):
        spec = load_spec()
        self.assertEqual(len(WAYS), 9)
        for way in WAYS:
            with self.subTest(way=way["id"]):
                self.assertEqual(V.replay(spec, story(way)), [])

    def test_the_alert_shows_its_name_its_text_and_ok(self):
        with_an_alert = 0
        for way in WAYS:
            at = alert_step(way)
            if at is None:
                continue
            with_an_alert += 1
            i, st = at
            model = model_of(way)
            snap = walk(model, way["steps"], upto=i + 1)
            self.assertEqual(model.state, alert_state(way["id"]), way["id"])
            self.assertEqual((snap["template"], snap["title"], snap["message"]),
                             (st["expect"]["screen"], st["expect"]["title"], st["expect"]["message"]), way["id"])
            self.assertEqual([b["text"] for b in snap["buttons"]], ["OK"], f"{way['id']}: OK, and no Back")
            self.assertNotIn("dyn.error", model.states)
        self.assertEqual(with_an_alert, 8)

    def test_ok_goes_where_the_legacy_goes(self):
        for way in WAYS:
            model = model_of(way)
            walk(model, way["steps"])
            self.assertEqual((model.state, model.stack), END.get(way["id"], MAIN_MENU), way["id"])

    def test_under_the_alert_the_screens_the_tap_came_through(self):
        # it is the way out that forgets them: the alert leaves what was up where it was
        for way_id, under in (("errors.xpub_saved_without_a_card", ["menu.main", "xpubs.menu"]),
                              ("errors.xpubs_saved_without_a_card", ["menu.main"]),
                              ("errors.mnemonic_saved_without_a_card", ["menu.main", "settings"]),
                              ("errors.sd_file_without_a_key_without_a_card", ["menu.init"])):
            way = next(w for w in WAYS if w["id"] == way_id)
            model = model_of(way)
            walk(model, way["steps"], upto=alert_step(way)[0] + 1)
            self.assertEqual((model.state, model.stack), ("error", under), way_id)


class TheRowsIntoError(unittest.TestCase):
    def test_every_row_a_tap_can_take_shows_the_name_the_text_and_ok(self):
        spec = load_spec()
        for start, variables, button, name, text in ROWS:
            with self.subTest(row=[start, button]):
                (row,) = rows_into_error(spec, start, button)
                model = enter_error(start, variables, button)
                snap = model.trace[-1]
                self.assertEqual(snap["template"], "alert")
                self.assertEqual(snap["title"], name, "the name of the error is the title")
                self.assertEqual([b["text"] for b in snap["buttons"]], ["OK"], "OK, and no Back")
                row_name, _, row_text = row["error"].partition(": ")
                self.assertEqual((row_name, snap["message"]), (name, row_text), "the model shows what the row carries")
                if text.endswith("Traceback (most recent call last):\n"):
                    self.assertTrue(row_text.startswith(text), "the traceback of the legacy")
                else:
                    self.assertEqual(row_text, text, "the text of the error")
                self.assertNotIn("dyn.error", model.states)

    def test_without_a_key_ok_returns_to_the_init_menu(self):
        model = enter_error("storage.flash", {"mnemonic_loaded": False}, "Save key")
        model.stack = ["settings", "storage.flash"]
        snap = model.act(click("OK"))
        self.assertEqual((model.state, model.stack), ("menu.init", []), "whatever was under is gone")
        self.assertEqual((snap["template"], snap["title"]), ("menu", "What do you want to do?"))

    def test_with_a_key_ok_returns_to_the_main_menu(self):
        model = enter_error("mnemonic.export", {"sd_absent": True, "mnemonic_loaded": True}, "Save to SD card (plaintext)")
        model.stack = ["menu.main", "settings"]
        model.act(click("OK"))
        self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_ok_returns_to_the_settings_when_it_is_the_current_menu(self):
        model = enter_error("mnemonic.export", {"sd_absent": True, "mnemonic_loaded": True, "settings.is_current": True},
                            "Save to SD card (plaintext)")
        model.stack = ["menu.main", "settings"]
        model.act(click("OK"))
        self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]), "the settings menu, over the main menu")

    def test_an_unexpected_error_shows_error_bang_on_the_panel(self):
        model = SpecModel(load_spec(), start="menu.main", variables={"mnemonic_loaded": True, "network": "regtest"})
        model._enter("error", {"$error": "Unknown error: SD card is not inserted"})
        snap = model.trace[-1]
        self.assertEqual((snap["template"], snap["title"], snap["message"]),
                         ("alert", "Error!", "Something unexpected happened...\n\nSD card is not inserted"))
        model._enter("error", {"$error": "Host error: SD card is not inserted"})
        snap = model.trace[-1]
        self.assertEqual((snap["template"], snap["title"], snap["message"]),
                         ("alert", "Host error", "SD card is not inserted"))


class TheRuleOfTheFlowTables(unittest.TestCase):
    """The rule, read from the flow tables: a row added later is judged with the others."""

    def test_the_state_error(self):
        st = load_spec()["states"]["error"]
        self.assertEqual((st["screen"], st["title"], st["message"], st["buttons"]),
                         ("alert", "{{error_title}}", "{{error_message}}", ["OK"]))

    def test_the_three_rows_out(self):
        out = [t for t in load_spec()["transitions"] if t["from"] == "error"]
        self.assertEqual([(t["do"], t.get("arg"), t.get("when"), t.get("to"), t.get("push")) for t in out], [
            ("click", "OK", "not mnemonic_loaded", "menu.init", None),
            ("click", "OK", "mnemonic_loaded and not settings.is_current", "menu.main", None),
            ("click", "OK", "mnemonic_loaded and settings.is_current", "settings", "menu.main"),
        ])
        for t in out:
            self.assertEqual(t.get("set"), {"stack": "clear"}, f"{t['to']}: the screens that were up are gone")

    def test_every_row_into_error_carries_a_name_and_a_text(self):
        into = [t for t in load_spec()["transitions"] if t.get("to") == "error"]
        self.assertGreater(len(into), len(ROWS))
        for t in into:
            self.assertIn(": ", t.get("error") or "", f"`{t['from']}`: the name of the error, `: `, its text")

    def test_the_texts_are_what_the_legacy_showed(self):
        spec = load_spec()
        checked = 0
        for way in WAYS:
            at = alert_step(way)
            if at is None or alert_state(way["id"]) != "error":
                continue
            i, st = at
            model = model_of(way)
            walk(model, way["steps"], upto=i)
            (row,) = rows_into_error(spec, model.state, st["label"])
            e = st["expect"]
            self.assertEqual(row["error"], f"{e['title']}: {e['message']}", way["id"])
            checked += 1
        self.assertEqual(checked, 6, "six of the ways come to `error`")

    def test_a_row_that_needs_no_card_comes_before_the_one_that_needs_none(self):
        # the first row whose guard holds is the one taken: a guarded row after the unguarded one
        # of the same button would never fire
        spec = load_spec()
        for start, button in (("menu.main", "Open SD card file"), ("import.source", "Open SD card file"),
                              ("mnemonic.export", "Save to SD card (plaintext)"), ("xpub.show", "\uf0c7 Save to SD")):
            same = [t for t in spec["transitions"] if t["from"] == start and normalize_label(t.get("arg")) == normalize_label(button)]
            first = next(k for k, t in enumerate(same) if t.get("to") == "error")
            self.assertEqual(same[first].get("when"), "sd_absent", (start, button))
            self.assertTrue(all(t.get("when") for t in same[:first]), (start, button, same[:first]))


class TheButtonTheLegacyKeepsInactive(unittest.TestCase):
    """The way `errors.wallet_saved_without_a_card`: the legacy greys the button of the save out
    without a card, and the simulator refuses the tap (`button has no action`). What is held here
    is the screen; the tap, which this model takes where a finger does nothing, is a finding."""

    def way(self):
        return next(w for w in WAYS if w["id"] == "errors.wallet_saved_without_a_card")

    def test_the_way_to_the_menu_replays(self):
        way = self.way()
        self.assertEqual(V.replay(load_spec(), story(way)), [])

    def test_the_button_is_inactive_as_on_the_legacy(self):
        way = self.way()
        model = model_of(way)
        walk(model, way["steps"])
        self.assertEqual(model.state, "wallet.export")
        shown = [(normalize_label(b["text"]), not b["enabled"]) for b in menu_buttons(model.spec["menus"]["menus"]["wallet.export"], model.vars)]
        self.assertEqual(shown, [(normalize_label(text), inactive) for text, inactive in way["refused"]["buttons"]])
        self.assertEqual([text for text, inactive in shown if inactive], [normalize_label(way["refused"]["label"])])


if __name__ == "__main__":
    unittest.main(verbosity=2)
