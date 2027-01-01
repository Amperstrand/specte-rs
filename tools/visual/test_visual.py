#!/usr/bin/env python3
"""The visual differential testing, on what it can test without a capture: synthetic screens.

  .venv/bin/python tools/visual/test_visual.py           (unittest; no device, no network)

A screen is built here as the panel is: a background, a bar of state, lines of text as rows of
small rectangles, two buttons. The measures, the semantics, the classes, the mutations and the
photograph are held against it: what must be found is found, what must not be is not, and the
policy files are well formed. What a real device shows is for `tools/visual.py self-check`,
which runs the mutations on real captures."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from visual import metrics as M  # noqa: E402
from visual import mutate  # noqa: E402
from visual import capture as C  # noqa: E402
from visual import tree as T  # noqa: E402
from visual.cache import FactsCache, thresholds, tool_digest  # noqa: E402
from visual.classify import classify, findings  # noqa: E402
from visual.cluster import cluster, priorities, reconcile  # noqa: E402
from visual.compare import Comparer, phases, template_of  # noqa: E402
from visual.photo import find_panel, rectify, synthetic_photo  # noqa: E402
from visual.policy import KINDS, all_policies, load_accepted, load_policy, validate_accepted, validate_policy  # noqa: E402
from visual.semantics import (button_texts, critical, field_diff, field_unreported, key, moved_between,  # noqa: E402
                              qr_disagrees, same_content, semantic_diff, security_fields)

BG = (25, 36, 50)
WHITE = (229, 236, 242)
GREY = (80, 96, 114)
TEAL = (5, 165, 199)
ADDRESS = "bc1q7kavh87xxktj8dqhgm9qkd5uu6u0w96mgkvrxy"
ADDRESS_GROUP = "bcrt1q"                       # what every address of the regtest stories begins with


def screen(title_width: int = 120, title_height: int = 14, title_y: int = 30, buttons=(200, 300),
           bar=TEAL, fill=GREY, title=WHITE) -> np.ndarray:
    """A panel: a bar of state, a line of text (a row of characters), buttons, and a line of an
    address below the title."""
    img = np.full((800, 480, 3), BG, dtype=np.uint8)
    img[0:5, :] = bar
    for x in range(20, 20 + title_width, 10):
        img[title_y:title_y + title_height, x:x + 6] = title
    for y in range(60, 60 + 16, 9):
        for x in range(20, 20 + 300, 8):
            img[y:y + 6, x:x + 5] = WHITE
    for y in buttons:
        img[y:y + 70, 20:460] = fill
        img[y + 28:y + 40, 40:160] = WHITE
    return img


def snapshot(title="Send coins", note=None, message="", labels=None, buttons=("Back", "Send"), popup=False):
    return {"template": "menu", "screen": "Menu", "title": title, "note": note, "message": message,
            "labels": list(labels or []), "buttons": [{"text": b} for b in buttons], "popup": popup}


def facts(**over) -> dict:
    base = {"story": "t.1", "template": "menu", "template_a": "menu", "template_b": "menu",
            "capture_problems": {}, "missing": None, "action_error": {}, "repeat": {"available": False},
            "semantic": [], "field_diff": [], "qr": {"a": [], "b": [], "same": True},
            "pixel": {"changed_ratio": 0.0, "changed": 0, "ssim": 1.0, "max_channel_diff": 0, "excluded_ratio": 0.0},
            "layout": {"items": [], "counts": {"same": 3}}, "color": {"max_de": 0.0, "over": []},
            "legibility": {"a": {"text_contrast": 12.0}, "b": {"text_contrast": 11.0}}, "left_out": []}
    base.update(over)
    return base


class ThePolicy(unittest.TestCase):
    def test_every_policy_is_well_formed_and_decides_what_its_mode_decides(self):
        policies = list(all_policies())
        self.assertGreaterEqual(len(policies), 2)
        for policy in policies:
            self.assertEqual(validate_policy(policy.doc), [], policy.id)
            self.assertEqual(policy.id, policy.path.stem)
            for section in ("pixel", "layout", "color", "legibility"):
                keys = set(policy.get(f"{section}.decides"))
                self.assertLessEqual(keys, set(KINDS))
                self.assertTrue(keys)
                self.assertTrue(all(isinstance(v, bool) for v in policy.get(f"{section}.decides").values()))
            stranger = {**policy.doc, "pixel": {**policy.doc["pixel"], "budget": 1}}
            self.assertTrue(validate_policy(stranger), policy.id)        # a key nothing reads is refused
            self.assertNotIn("fingerprint", policy.get("security_critical_fields"))
        self.assertEqual(load_policy("optical-v1").decides("pixel", "optical"), True)
        self.assertFalse(load_policy().decides("pixel", "optical"))

    def test_pixels_do_not_decide_between_the_legacy_and_the_port(self):
        policy = load_policy()
        self.assertFalse(policy.decides("pixel", "legacy_vs_port"))
        for kind in ("port_vs_candidate", "same_implementation"):
            self.assertTrue(policy.decides("pixel", kind))
            self.assertTrue(policy.decides("layout", kind))
        self.assertTrue(policy.decides("layout", "legacy_vs_port"))
        self.assertTrue(policy.security_template("transaction"))
        self.assertFalse(policy.security_template("menu"))

    def test_accepted_divergences_file_validates_and_starts_empty_or_recorded(self):
        doc = json.loads((ROOT / "tools/visual/policy/accepted-divergences.json").read_text())
        self.assertEqual(validate_accepted(doc), [])
        for entry in doc["entries"]:
            self.assertTrue(entry["reference"] and entry["decided_by"] and entry["date"], entry["id"])


class TheSemantics(unittest.TestCase):
    def test_a_text_is_compared_without_its_spacing_and_its_marks(self):
        self.assertEqual(key("Policy: Native Segwit\nsingle key"), "Policy:NativeSegwitsinglekey")
        self.assertEqual(key("using #FF9A00 internal storage #"), "usinginternalstorage")
        self.assertEqual(key("bc1q7k avh87x xktj8d qhgm9q \nkd5uu6 u0w96m gkvrxy"), ADDRESS)
        self.assertEqual(key(None), "")

    def test_what_is_said_not_where_it_is_put(self):
        a = snapshot(note="using #FF9A00 internal storage #", labels=["Send coins", "Write it down."])
        b = snapshot(labels=["Write it down.", "using internal storage"])
        self.assertEqual(semantic_diff(a, b), [])
        c = snapshot(labels=["Write it down."])
        d = semantic_diff(a, c)
        self.assertEqual(d[0]["field"], "texts")
        self.assertEqual(d[0]["missing_on_b"], ["using internal storage"])

    def test_keys_of_a_keypad_are_not_controls(self):
        a = snapshot(buttons=("Next", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0"))
        self.assertEqual(button_texts(a), ["Next"])
        self.assertEqual(semantic_diff(a, snapshot(buttons=("Next",))), [])

    def test_a_control_not_there_is_found_and_an_order_is_not_where_it_is_drawn(self):
        a = snapshot(buttons=("Back", "Next", "Send"))
        b = snapshot(buttons=("Back", "Send"))
        d = semantic_diff(a, b)
        self.assertEqual(d[0]["field"], "buttons")
        self.assertEqual(d[0]["missing_on_b"], ["Next"])
        self.assertEqual(semantic_diff(a, snapshot(buttons=("Send", "Next", "Back")), order_matters=False), [])
        self.assertEqual(semantic_diff(a, snapshot(buttons=("Send", "Next", "Back")))[0]["field"], "button_order")

    def test_a_figure_that_differs_and_one_that_is_only_not_told(self):
        a = snapshot(note=f"Send 0.100 tBTC to {ADDRESS}")
        other = "bc1q3tavfax2rk26kc2d7lksw9k85l3jtpz3jccfse"
        b = snapshot(note=f"Send 0.100 tBTC to {other}")
        self.assertEqual(field_diff(a, b), [{"field": "address", "a": [ADDRESS], "b": [other]}])
        self.assertEqual(__import__("visual.semantics", fromlist=["addresses"]).addresses(
            "tobc1q7kavh87xxktj8dqhgm9qkd5uu6u0w96mgkvrxy,andbc1qqqqqqqq"), [ADDRESS])
        self.assertTrue(__import__("visual.semantics", fromlist=["bech32_ok"]).bech32_ok(ADDRESS))
        c = snapshot(note="Send 0.100 tBTC to bc1q7k avh87x xktj8d qhgm9q kd5uu6 u0w96m gkvrxy")
        self.assertEqual(field_diff(a, c), [])
        self.assertEqual(field_unreported(a, snapshot(note="Send"))[0]["field"], "address")
        self.assertEqual(field_unreported(a, b), [])

    def test_a_code_that_does_not_carry_the_address_written_beside_it(self):
        a = snapshot(note=f"Send to {ADDRESS}")
        self.assertEqual(qr_disagrees(a, [{"text": ADDRESS}]), [])
        self.assertEqual(qr_disagrees(a, [{"text": "bc1q3tavfax2rk26kc2d7lksw9k85l3jtpz3jccfse"}]), [ADDRESS])
        self.assertEqual(qr_disagrees(a, []), [])

    def test_the_same_words_punctuated_another_way_are_not_a_difference(self):
        one = snapshot(message="Policy: Native Segwit, single key")
        other = snapshot(message="Policy: Native Segwit\nsingle key")
        self.assertEqual([d["field"] for d in semantic_diff(one, other)], ["wording"])
        self.assertEqual(critical(one, other), [])
        self.assertTrue(same_content(one, other))
        self.assertEqual([d["field"] for d in semantic_diff(one, snapshot(message="Policy: Native Segwit, single key account"))], ["texts"])
        figure = [d["field"] for d in field_diff(snapshot(message="0.10000000 tBTC"), snapshot(message="0.1000000 tBTC"), fields=["amount"])]
        self.assertEqual(figure, ["amount"])                                  # a point is not punctuation

    def test_what_is_drawn_at_random_is_what_moved_between_two_captures(self):
        first = snapshot(note="Remember these words, they will stay the same on this device.", labels=["resist"])
        second = snapshot(note="Remember these words, they will stay the same on this device.", labels=["avoid"])
        self.assertEqual(moved_between(first, second), {"resist", "avoid"})
        self.assertEqual(moved_between(first, first), set())
        one = snapshot(note=f"Send to {ADDRESS}")
        two = snapshot(note="Send to bc1q3tavfax2rk26kc2d7lksw9k85l3jtpz3jccfse")
        self.assertEqual(moved_between(one, two), {key(one["note"]), key(two["note"]), ADDRESS,
                                                    "bc1q3tavfax2rk26kc2d7lksw9k85l3jtpz3jccfse"})
        self.assertEqual(moved_between(one, one), set())
        self.assertEqual(moved_between(one, None), set())


class TheMeasures(unittest.TestCase):
    def test_a_screen_is_found_as_blocks_and_lines(self):
        elements = M.elements(screen(), BG)
        kinds = sorted(e["kind"] for e in elements)
        self.assertEqual(kinds.count("block"), 2)
        self.assertGreaterEqual(kinds.count("ink"), 2)
        self.assertIn([20, 200, 460, 270], [e["bbox"] for e in elements if e["kind"] == "block"])
        self.assertEqual(tuple(int(c) for c in M.background(screen())), BG)

    def test_a_capture_that_cannot_be_compared(self):
        self.assertEqual(M.capture_problems(screen(), (480, 800)), [])
        self.assertTrue(M.capture_problems(screen()[:400], (480, 800)))
        self.assertTrue(M.capture_problems(np.zeros((480, 800, 3), dtype=np.uint8), (480, 800)))
        self.assertTrue(M.capture_problems(np.zeros((800, 480, 4), dtype=np.uint8), (480, 800)))

    def test_the_same_screen_twice_is_the_same(self):
        a = screen()
        changed, count, _ = M.perceptual_diff(a, a.copy())
        self.assertEqual(count, 0)
        self.assertEqual(M.ssim(a, a)[0], 1.0)
        self.assertEqual(M.max_channel_diff(a, a), 0)

    def test_a_button_at_another_place_and_a_title_in_another_size(self):
        a = screen()
        b = a.copy()
        b[200:270, 20:460] = BG
        b[200:270, 32:472] = GREY
        b[228:240, 52:172] = WHITE
        pairs = M.match_elements(M.elements(a, BG), M.elements(b, BG), 8, 0.10, 0.15)["pairs"]
        self.assertEqual([p["status"] for p in pairs].count("moved"), 1)
        c = screen(title_height=20, title_width=170)
        pairs = M.match_elements(M.elements(a, BG), M.elements(c, BG), 8, 0.10, 0.15)["pairs"]
        self.assertIn("font_size", [p["status"] for p in pairs])

    def test_colours_by_how_far_they_are(self):
        self.assertLess(M.delta_e([5, 165, 199], [5, 166, 200]), 1.0)
        self.assertGreater(M.delta_e([5, 165, 199], [0, 202, 241]), 5.0)
        self.assertGreater(M.delta_e([25, 36, 50], [255, 255, 255]), 50.0)
        compared = M.palette_compare(M.palette(screen(), 0.0, 200), M.palette(screen(bar=(0, 202, 241)), 0.0, 200))
        bar = next(c for c in compared if c["rgb"] == list(TEAL))
        self.assertEqual(bar["nearest"], [0, 202, 241])
        self.assertGreater(bar["de"], 5.0)

    def test_a_pixel_is_found_by_whole_pixels(self):
        a = screen()
        self.assertEqual(M.shift_between(a, M.shifted(a, 3, -2)), (2, -3))
        self.assertEqual(M.shift_between(a, a), (0, 0))
        back = M.shifted(M.shifted(a, 3, -2), -3, 2)
        self.assertTrue((back[10:790, 10:470] == a[10:790, 10:470]).all())


class TheClass(unittest.TestCase):
    def setUp(self):
        self.policy = load_policy()

    def cls(self, f, kind="legacy_vs_port", accepted=None):
        return classify(f, self.policy, kind, accepted)

    def test_the_order_of_what_matters(self):
        self.assertEqual(self.cls(facts(capture_problems={"a": ["2 colours only"]}))["class"], "INVALID_CAPTURE")
        self.assertEqual(self.cls(facts(missing="b"))["class"], "MISSING_SCREEN")
        self.assertEqual(self.cls(facts(action_error={"a": "TimeoutError: no screen"}))["class"], "FUNCTIONAL_DIFFERENCE")
        self.assertEqual(self.cls(facts(template_a="pin", template_b="menu"))["class"], "UNMATCHED_STATE")
        self.assertEqual(self.cls(facts(repeat={"available": True, "probe_changed": {"a": 1182, "b": 0}}))["class"],
                         "NONDETERMINISTIC_CAPTURE")
        caret = self.cls(facts(repeat={"available": True, "probe_changed": {"a": 62, "b": 0}}))
        self.assertEqual(caret["class"], "EXACT_MATCH")       # a caret is not the screen
        self.assertIn("self_moving_small", caret["codes"])
        self.assertEqual(self.cls(facts(field_diff=[{"field": "address", "a": ["x"], "b": ["y"]}]))["class"],
                         "SECURITY_CRITICAL_DIFFERENCE")
        self.assertEqual(self.cls(facts(template="pin", semantic=[{"field": "texts", "missing_on_b": ["Choose your PIN code"],
                                                                   "extra_on_b": ["Confirm your PIN code"], "title_differs": True, "message_differs": False}],
                                        critical=[{"field": "texts", "missing_on_b": ["Choose your PIN code"],
                                                   "extra_on_b": ["Confirm your PIN code"], "title_differs": True, "message_differs": False}]))["class"],
                         "SECURITY_CRITICAL_DIFFERENCE")
        self.assertEqual(self.cls(facts(template="pin", semantic=[{"field": "texts", "missing_on_b": ["using internal storage"],
                                                                   "extra_on_b": [], "title_differs": False, "message_differs": False}],
                                        critical=[]))["class"], "SEMANTIC_DIFFERENCE")
        self.assertEqual(self.cls(facts(semantic=[{"field": "buttons", "missing_on_b": ["Next"], "extra_on_b": []}]))["class"],
                         "SEMANTIC_DIFFERENCE")
        self.assertEqual(self.cls(facts(layout={"items": [{"status": "font_size"}], "counts": {"font_size": 1}}))["class"],
                         "LAYOUT_DIFFERENCE")
        self.assertEqual(self.cls(facts(color={"max_de": 10.1, "over": [{"rgb": TEAL, "fraction": 0.006, "de": 10.1}]}))["class"],
                         "COSMETIC_DIFFERENCE")
        self.assertEqual(self.cls(facts(pixel={"changed_ratio": 0.032, "changed": 12288, "ssim": 0.929,
                                              "max_channel_diff": 200, "excluded_ratio": 0.0}))["class"], "WITHIN_TOLERANCE")
        self.assertEqual(self.cls(facts())["class"], "EXACT_MATCH")

    def test_the_pixels_decide_only_where_the_policy_says_so(self):
        pixel = {"changed_ratio": 0.05, "changed": 19200, "ssim": 0.93, "max_channel_diff": 200, "excluded_ratio": 0.0}
        self.assertEqual(self.cls(facts(pixel=pixel), "legacy_vs_port")["class"], "WITHIN_TOLERANCE")
        self.assertEqual(self.cls(facts(pixel=pixel), "port_vs_candidate")["class"], "NEEDS_REVIEW")
        self.assertEqual(self.cls(facts(pixel=pixel, template="transaction"), "port_vs_candidate")["class"],
                         "SECURITY_CRITICAL_DIFFERENCE")

    def test_two_captures_of_one_implementation(self):
        self.assertEqual(self.cls(facts(), "same_implementation")["class"], "EXACT_MATCH")
        self.assertEqual(self.cls(facts(pixel={"changed_ratio": 0.01, "changed": 3840, "ssim": 0.99,
                                              "max_channel_diff": 200, "excluded_ratio": 0.0}), "same_implementation")["class"],
                         "NONDETERMINISTIC_CAPTURE")

    def test_text_that_does_not_stand_out_on_one_side_only(self):
        low = {"a": {"text_contrast": 3.6}, "b": {"text_contrast": 9.0}}
        self.assertEqual(self.cls(facts(legibility=low))["class"], "LAYOUT_DIFFERENCE")
        both = {"a": {"text_contrast": 2.09}, "b": {"text_contrast": 2.21}}
        r = self.cls(facts(legibility=both))
        self.assertEqual(r["class"], "EXACT_MATCH")      # the same in both: not a difference, and said
        self.assertIn("legibility_both", r["codes"])
        self.assertIn("legibility_both", [f["code"] for f in findings(facts(legibility=both), self.policy, "legacy_vs_port")])

    def test_nothing_is_accepted_without_a_decision(self):
        f = facts(layout={"items": [{"status": "font_size"}], "counts": {"font_size": 1}})
        self.assertEqual(self.cls(f)["class"], "LAYOUT_DIFFERENCE")
        self.assertEqual(self.cls(f, accepted=load_accepted())["class"], "LAYOUT_DIFFERENCE")
        entry = {"id": "font-of-the-port", "reference": "#1 in Amperstrand/specte-rs", "decided_by": "the owner",
                 "date": "2026-12-26", "reason": "the port's font is not the legacy's",
                 "match": {"kind": "legacy_vs_port", "reason_codes": ["font_size"], "classes": ["LAYOUT_DIFFERENCE"]}}
        self.assertEqual(validate_accepted({"schema": "specte-visual-accepted-divergences/1", "entries": [entry]}), [])
        self.assertTrue(validate_accepted({"schema": "specte-visual-accepted-divergences/1", "entries": [
            {**entry, "reference": "no issue named"}]}))
        r = self.cls(f, accepted=[entry])
        self.assertEqual(r["class"], "ACCEPTED_DIVERGENCE")
        self.assertEqual(r["was"], "LAYOUT_DIFFERENCE")
        self.assertEqual(r["accepted"]["id"], "font-of-the-port")
        self.assertEqual(self.cls(facts(color={"max_de": 10.0, "over": [{"rgb": TEAL, "fraction": 0.006, "de": 10.0}]}),
                                  accepted=[entry])["class"], "COSMETIC_DIFFERENCE")

    def test_a_security_critical_screen_stays_so_in_a_photograph(self):
        pixel = {"changed_ratio": 0.05, "changed": 19200, "ssim": 0.93, "max_channel_diff": 200, "excluded_ratio": 0.0}
        self.assertEqual(classify(facts(pixel=pixel, template="wallet_address"), load_policy("optical-v1"), "optical")["class"],
                         "SECURITY_CRITICAL_DIFFERENCE")
        within = {"changed_ratio": 0.01, "changed": 3840, "ssim": 0.95, "max_channel_diff": 200, "excluded_ratio": 0.0}
        self.assertEqual(classify(facts(pixel=within), load_policy("optical-v1"), "optical")["class"], "WITHIN_TOLERANCE")


class TheClusters(unittest.TestCase):
    def rec(self, story, step, cls, findings_, codes, template="menu"):
        return {"story": story, "step": step, "phase": "stable", "k": 0, "class": cls, "template": template,
                "findings": findings_, "codes": codes, "reasons": ["x"], "layout": {"items": []},
                "kind": "legacy_vs_port"}

    def test_findings_of_one_cause_are_one_cluster_and_the_priority_is_what_it_decided(self):
        font = {"measure": "layout", "code": "font_size", "detail": "font_size: [20,20,140,34] on a, [20,20,90,20] on b"}
        bar = {"measure": "color", "code": "color", "rgb": list(TEAL), "de": 10.1, "detail": "the bar"}
        records = [self.rec("a.1", 1, "LAYOUT_DIFFERENCE", [font, bar], ["font_size"]),
                   self.rec("a.2", 2, "LAYOUT_DIFFERENCE", [font, bar], ["font_size"]),
                   self.rec("b.1", 1, "COSMETIC_DIFFERENCE", [font, bar], ["color"])]
        clusters = reconcile(cluster(records, accepted=[]), sources=([], [], []))
        self.assertEqual(len(clusters), 2)
        top = clusters[0]
        self.assertEqual((top["code"], top["priority"], top["screens"], top["decided"]), ("font_size", 2, 3, 2))
        colour = clusters[1]
        self.assertEqual((colour["code"], colour["priority"], colour["decided"]), ("color", 3, 1))
        self.assertEqual(sorted(top["stories"]), ["a.1", "a.2", "b.1"])
        self.assertEqual([c["status"] for c in clusters], ["new", "new"])
        # a screen with many findings of one cause is one screen in the cluster
        many = [self.rec("a.1", 1, "LAYOUT_DIFFERENCE", [font] * 40, ["font_size"])]
        self.assertEqual(cluster(many, accepted=[])[0]["screens"], 1)

    def test_a_text_the_legacy_draws_and_the_port_does_not_is_of_priority_0_on_a_pin_screen(self):
        # 2026-12-26: the class said `tree_text_a` and the finding `text_only_on_a`; the finding
        # decided nothing as far as the cluster could tell, and 373 screens of PIN came out P3
        unsaid = {"measure": "tree", "code": "text_only_on_a", "role": "words", "text": "chuckle", "decides": True,
                  "detail": "a: a label (words) draws 'chuckle', which no element of the port draws"}
        records = [self.rec("a.1", 1, "SECURITY_CRITICAL_DIFFERENCE", [unsaid], ["text_only_on_a"], "pin")]
        top = cluster(records, accepted=[])[0]
        self.assertEqual((top["priority"], top["decided"]), (0, 1))

    def test_what_names_a_cluster_and_what_only_relates_to_it(self):
        font = {"measure": "layout", "code": "font_size", "detail": "x"}
        records = [self.rec("a.1", 1, "LAYOUT_DIFFERENCE", [font], ["font_size"]),
                   self.rec("a.2", 2, "LAYOUT_DIFFERENCE", [font], ["font_size"])]
        renderer = [{"id": "UI.menu.row.section", "category": "renderer", "status": "open",
                     "title": "a label row the view model never draws: `menu`, role `section`"}]
        clusters = reconcile(cluster(records, accepted=[]), sources=([], renderer, []))
        self.assertEqual([c["status"] for c in clusters], ["recorded, open"])
        self.assertEqual(clusters[0]["known"][0]["id"], "UI.menu.row.section")
        # an obligation of a divergence, or a story of the divergences, names a cluster when it
        # names half of its stories at least: one story of two does, one of a hundred does not
        div = [{"id": "DIV.one", "category": "divergence", "status": "open", "title": "about a.1", "story": "a.1"}]
        both = [{"id": "DIV.two", "category": "divergence", "status": "open", "title": "about both",
                 "stories": ["a.1", "a.2"]}]
        self.assertEqual(reconcile(cluster(records, accepted=[]), sources=([], div, []))[0]["status"], "recorded, open")
        self.assertEqual(reconcile(cluster(records, accepted=[]), sources=([], both, []))[0]["status"], "recorded, open")
        three = records + [self.rec("a.3", 3, "LAYOUT_DIFFERENCE", [font], ["font_size"])]
        self.assertEqual(reconcile(cluster(three, accepted=[]), sources=([], div, []))[0]["status"], "new")
        stories = [{"id": "a.1", "title": "t"}, {"id": "a.2", "title": "t"}]
        self.assertEqual(reconcile(cluster(records, accepted=[]), sources=([], [], stories))[0]["status"], "recorded, open")
        # a known divergence of behaviour and a stand-in are related, and accept nothing
        behaviour = [{"id": "path-radix", "state": "accepted", "when": {"tag": "path:radix"}, "reference": "#467"}]
        standin = [{"id": "STANDIN.a.1", "category": "stand-in", "status": "open", "title": "not seen"}]
        clusters = reconcile(cluster(records, accepted=[]), sources=(behaviour, standin, []))
        self.assertEqual(clusters[0]["status"], "new")
        self.assertEqual([r["id"] for r in clusters[0]["related"]], ["STANDIN.a.1"])

    def test_an_accepted_divergence_names_the_look_not_the_behaviour(self):
        font = {"measure": "layout", "code": "font_size", "detail": "x"}
        records = [self.rec("a.1", 1, "LAYOUT_DIFFERENCE", [font], ["font_size"])]
        entry = {"id": "font", "reference": "#9 in Amperstrand/specte-rs", "decided_by": "the owner", "date": "2026-12-26",
                 "reason": "r", "match": {"kind": "legacy_vs_port", "reason_codes": ["font_size"],
                                          "classes": ["LAYOUT_DIFFERENCE"]}}
        self.assertEqual(reconcile(cluster(records, accepted=[entry]))[0]["status"], "accepted")

    def test_a_difference_that_decided_nothing_is_p3(self):
        pixels = {"measure": "pixels", "code": "changed", "decides": False, "detail": "3% differ"}
        records = [self.rec("a.1", 1, "COSMETIC_DIFFERENCE", [pixels], ["color"])]
        self.assertEqual(cluster(records, accepted=[])[0]["priority"], 3)

    def test_every_record_has_the_fields_the_atlas_reads(self):
        f = {"story": "a.1", "template": "menu", "capture_problems": {}, "missing": None, "action_error": {},
             "repeat": {"available": False}, "semantic": [], "field_diff": [], "left_out": [],
             "qr": {"a": [], "b": [], "same": True},
             "pixel": {"changed_ratio": 0.0, "changed": 0, "ssim": 1.0, "max_channel_diff": 0, "excluded_ratio": 0.0},
             "layout": {"a": 1, "b": 1, "counts": {"same": 1}, "items": []}, "color": {"max_de": 0.0, "over": []},
             "legibility": {"a": {"text_contrast": 12.0}, "b": {"text_contrast": 11.0}}}
        comparer = Comparer.__new__(Comparer)          # what a worker has, without a run
        comparer.a, comparer.b, comparer.kind, comparer.policy = "x@r1", "y@r1", "legacy_vs_port", load_policy()
        rec = comparer.record({"id": "a.1", "title": "A story", "tags": []}, 1, None, None, "stable", 0, None, None,
                              f, classify(f, comparer.policy, "legacy_vs_port", []), None)
        for field in ("story", "title", "step", "phase", "template", "class", "reasons", "codes", "priority",
                      "findings", "triplet", "layout", "pixel", "a", "b", "accepted"):
            self.assertIn(field, rec)                   # the atlas and a packet read them without a default
        self.assertEqual(cluster([rec], accepted=[]), [])   # a record with no finding makes no cluster


class TheMutations(unittest.TestCase):
    def test_the_defects_are_in_the_pixels(self):
        img = screen()
        bg = BG
        elements = M.elements(img, bg)
        title = [e for e in elements if e["kind"] == "ink" and e["bbox"][1] == 30][0]
        erased = mutate.erase(img, title["bbox"], bg, "last")
        self.assertGreater(M.mask_fraction(M.changed_mask(img, erased)), 0.0)
        box = next(e for e in M.elements(erased, bg) if e["kind"] == "ink" and e["bbox"][1] == 30)
        self.assertLess(box["w"], title["w"])
        block = [e for e in elements if e["kind"] == "block" and e["bbox"][1] == 200][0]
        moved = mutate.shift(img, block["bbox"], bg, 12, 0)
        self.assertTrue((moved[200:270, 20:32] == BG).all())
        self.assertTrue((moved[210:220, 300:310] == GREY).all())
        self.assertTrue((mutate.recolor(img, block["bbox"], (149, 30, 45))[210:220, 300:310] == (149, 30, 45)).all())
        grown = mutate.scale(img, title["bbox"], 1.3)
        self.assertGreater(next(e for e in M.elements(grown, bg) if e["kind"] == "ink" and e["bbox"][1] == 30)["h"], title["h"])
        self.assertTrue((mutate.blank_element(img, block["bbox"], bg)[210:220, 300:310] == BG).all())
        long = mutate.overflow(img, title["bbox"], to_x=600)
        self.assertFalse((long[30:44, 470:480] == BG).all())
        self.assertEqual(list(mutate.swap_qr(img, "x").shape), list(img.shape))
        degraded = mutate.degrade(img, seed=1)
        self.assertEqual(degraded.shape, img.shape)
        self.assertGreater(M.mask_fraction(M.changed_mask(img, degraded, 1)), 0.9)

    def test_every_mutation_names_a_defect_and_the_class_it_must_get(self):
        for mutation in mutate.MUTATIONS:
            self.assertIn(mutation["expect"], ("INVALID_CAPTURE", "LAYOUT_DIFFERENCE", "COSMETIC_DIFFERENCE",
                                               "SEMANTIC_DIFFERENCE", "SECURITY_CRITICAL_DIFFERENCE"))
            self.assertTrue(mutation["defect"] and mutation["screen"] and mutation["apply"])


class ThePhotograph(unittest.TestCase):
    def test_the_panel_is_found_in_its_photograph_and_brought_back(self):
        for profile in ("near", "far"):
            params = __import__("visual.photo", fromlist=["PROFILES"]).PROFILES[profile]
            photo = synthetic_photo(screen(), seed=3, dx=17, dy=-23, **params)
            self.assertEqual(photo.shape, (int(1200 * params["zoom"]), int(720 * params["zoom"]), 3))
            box = find_panel(photo)
            self.assertIsNotNone(box, profile)
            fixed = rectify(photo)
            self.assertEqual(fixed.shape, (800, 480, 3))
            dx, dy = M.shift_between(screen(), fixed)
            self.assertLessEqual(abs(dx) + abs(dy), 6, profile)
            self.assertTrue(M.capture_problems(fixed, (480, 800)) == [])

    def test_what_the_photograph_costs_and_what_it_does_not(self):
        params = __import__("visual.photo", fromlist=["PROFILES"]).PROFILES["near"]
        a, b = rectify(synthetic_photo(screen(), seed=5, dx=9, **params)), rectify(synthetic_photo(screen(), seed=6, dy=-4, **params))
        dx, dy = M.shift_between(a, b)
        b = M.shifted(b, dy, dx)
        changed, count, _ = M.perceptual_diff(a, b, 0.20, True)
        ratio = count / (480 * 800)
        self.assertLess(ratio, 0.02, f"{ratio:.2%} of the pixels differ between two photographs of one screen")
        # on this screen of sharp edges that the lens blurs (real screens: the self-check measures them)
        self.assertGreater(M.ssim(a, b)[0], 0.5)


class TheSecondReader(unittest.TestCase):
    """What the second reader of 2026-12-26 found, each behind a test that fails without its fix."""

    def cls(self, f, kind="legacy_vs_port", policy=None):
        return classify(f, policy or load_policy(), kind, [])

    def test_the_priorities_a_command_names(self):
        self.assertEqual(priorities("0"), {0})
        self.assertEqual(priorities("0,2"), {0, 2})
        self.assertEqual(priorities("0-2"), {0, 1, 2})
        self.assertEqual(priorities(" 3 "), {3})

    def test_a_popup_the_host_asked_for_is_a_screen_of_its_own_kind(self):
        step = {"screen": "menu", "stable": {"screen": "Menu 'What do you want to do?'"}}
        self.assertEqual(template_of(step, {"screen": "TransactionScreen (popup) 'Inputs: 0.98 tBTC'"}), "transaction")
        self.assertEqual(template_of(step, {"screen": "Prompt (popup) 'Warning!'"}), "prompt")
        self.assertEqual(template_of(step, {"screen": "ConfirmWalletScreen (popup) ''"}), "wallet_confirm")
        self.assertEqual(template_of(step, {"screen": "x", "template": "xpub"}), "xpub")     # what the device says comes first
        self.assertEqual(template_of(step, {"screen": "SomethingElse (popup) ''"}), "menu")   # not known: the screen underneath
        self.assertEqual(template_of(step, step["stable"]), "menu")      # the screen at rest is still itself
        self.assertEqual(template_of({"screen": None}, {"screen": "x"}), None)      # nothing says what it is
        self.assertIsNone(template_of(None))

    def test_a_transaction_popup_is_security_critical_by_its_pixels(self):
        pixel = {"changed_ratio": 0.001, "changed": 384, "ssim": 0.999, "max_channel_diff": 200, "excluded_ratio": 0.0}
        f = {"story": "t.1", "template": "transaction", "template_a": "transaction", "template_b": "transaction",
             "capture_problems": {}, "missing": None, "action_error": {}, "repeat": {"available": False},
             "semantic": [], "field_diff": [], "qr": {"a": [], "b": [], "same": True}, "pixel": pixel,
             "layout": {"items": [], "counts": {"same": 3}}, "color": {"max_de": 0.0, "over": []},
             "legibility": {"a": {"text_contrast": 12.0}, "b": {"text_contrast": 11.0}}, "left_out": []}
        self.assertEqual(self.cls(f, "port_vs_candidate")["class"], "SECURITY_CRITICAL_DIFFERENCE")   # no budget there
        f["template"] = f["template_a"] = f["template_b"] = "menu"
        self.assertEqual(self.cls(f, "port_vs_candidate")["class"], "WITHIN_TOLERANCE")

    def test_a_frame_one_side_kept_is_no_screen_missing(self):
        both = [("stable", 0), ("transition", 0)]
        self.assertEqual(phases({"transition": {"png": "a"}}, {"transition": {"png": "b"}}), both)
        self.assertEqual(phases({"transition": {"png": "a"}}, {}), [("stable", 0)])
        self.assertEqual(phases({}, {}), [("stable", 0)])

    def test_the_security_fields_are_found_on_the_text_as_it_is_shown(self):
        def fields(*labels):
            return security_fields({"labels": list(labels), "buttons": []})
        found = fields(f"Send 0.100 tBTC to {ADDRESS}")
        self.assertEqual(found["amount"], ["0.100 tBTC"])
        self.assertEqual(found["address"], [ADDRESS])
        self.assertEqual(fields("Single Native Segwit m/84h/1h/1h")["path"], ["m/84h/1h/1h"])
        self.assertEqual(fields("m/84'/1'/0'")["path"], ["m/84'/1'/0'"])
        self.assertEqual(fields("Fee: 0.0001 tBTC")["fee"], ["Fee: 0.0001 tBTC"])
        for prefix in ("xpub", "tpub", "vpub", "Vpub", "upub", "zpub"):
            hit = fields(prefix + "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz123456789" * 2)["xpub"]
            self.assertEqual(len(hit), 1, prefix)
            self.assertTrue(hit[0].startswith(prefix), prefix)
        self.assertEqual(fields("Amount 0.5 tBTC")["amount"], ["0.5 tBTC"])
        self.assertEqual(fields("Fingerprint: 34F8A1B2"), {})        # not looked for, and not in the policy's list
        a, b = {"labels": ["Fee: 0.1 tBTC"], "buttons": []}, {"labels": ["Fee: 0.2 tBTC"], "buttons": []}
        self.assertEqual([d["field"] for d in field_diff(a, b)], ["amount", "fee"])   # a fee is an amount too
        self.assertEqual(field_diff(a, b, fields=["xpub"]), [])       # what the policy does not name is not reported

    def test_an_id_names_one_cluster(self):
        from visual import cluster as vc

        first = vc.cluster_id(("menu: a text shown on a and not on b", "SD CARD"))
        second = vc.cluster_id(("menu: a text shown on a and not on b", "NO FILES FOUND"))
        self.assertNotEqual(first, second)                      # two texts, two clusters, two ids
        self.assertIn("-sd-card-", first)
        self.assertTrue(vc.cluster_id(("ALERT",)).startswith("C-alert-"))     # small letters, not letters dropped
        finding = {"measure": "semantic", "code": "texts", "decides": True, "detail": "NO FILES FOUND",
                   "missing_on_b": ["NO FILES FOUND"]}
        records = [{"story": "a.1", "step": 1, "phase": "stable", "k": 0, "class": "SEMANTIC_DIFFERENCE",
                    "template": "menu", "findings": [finding], "codes": ["texts"], "reasons": ["x"],
                    "layout": {"items": []}, "kind": "legacy_vs_port"}]
        original, vc.cluster_id = vc.cluster_id, (lambda key: "C-same")
        try:
            with self.assertRaises(ValueError):                 # said, not presumed
                other = dict(records[0], story="a.2", step=2,
                             findings=[dict(finding, detail="SD CARD", missing_on_b=["SD CARD"])])
                vc.cluster(records + [other], accepted=[])
        finally:
            vc.cluster_id = original

class TheElements(unittest.TestCase):
    """The widgets the two sides instantiate, said in the words of the spec (tree.py)."""
    LEGACY_ALERT = [{"kind": "label", "role": "label", "box": [20, 20, 440, 31], "text": "Error!", "font": "roboto_28", "style": "title"},
                    {"kind": "page", "box": [0, 0, 480, 800]},
                    {"kind": "btn", "role": "button", "box": [20, 700, 440, 70]},
                    {"kind": "label", "role": "close_label", "box": [60, 722, 360, 24], "text": "Close", "font": "roboto_22"}]
    PORT_ALERT = [{"kind": "label", "box": [20, 20, 440, 31], "text": "Error!", "size": 28},
                  {"kind": "button", "box": [20, 700, 440, 70], "text": "OK", "enabled": True}]

    def test_the_elements_are_said_in_the_words_of_the_spec(self):
        described = C.legacy_tree({"screen": "alert", "widgets": [
            {"t": n["kind"], "role": n.get("role", ""), **{k: v for k, v in zip("xywh", n["box"])}, "text": n.get("text"),
             "font": n.get("font")} for n in self.LEGACY_ALERT]})
        a = T.normalize(described, "a", "alert")
        self.assertEqual([(n["type"], n["role"], n.get("size")) for n in a], [("label", "title", 28), ("btn", "close", 22)])
        b = T.normalize(self.PORT_ALERT, "b", "alert")
        self.assertEqual([(n["type"], n["role"], n.get("text")) for n in b], [("label", "title", "Error!"), ("btn", "close", "OK")])
        d = T.diff(self.LEGACY_ALERT, self.PORT_ALERT, "alert")
        self.assertEqual((d["only_a"], d["only_b"]), ([], []))
        close = next(m for m in d["matched"] if m["role"] == "close")
        self.assertEqual((close["text"], close["text_b"]), ("Close", "OK"))

    def test_a_text_drawn_by_a_widget_the_model_does_not_say(self):
        rows = [{"kind": "label", "box": [120, 560, 135, 24], "text": "Use 24 words", "font": "roboto_22"}]
        d = T.diff(rows, [], "mnemonic_new")
        said = T.unsaid(d, [])
        self.assertEqual([(u["side"], u["text"]) for u in said], [("a", "Use 24 words")])
        self.assertEqual(T.unsaid(d, [{"missing_on_b": ["Use 24 words"], "extra_on_b": []}]), [])   # the snapshots said it already
        keypad = T.diff([], [{"kind": "key", "box": [0, 220, 160, 120], "text": "5"}], "pin")
        self.assertEqual(T.unsaid(keypad, []), [])                 # a keypad is not a text

    def test_an_element_instantiated_and_not_seen_is_not_said(self):
        img = np.full((800, 480, 3), BG, dtype=np.uint8)
        self.assertFalse(T.shows_ink(img, [20, 215, 440, 30]))               # the words of a PIN screen before a digit
        self.assertFalse(T.shows_ink(None, [20, 215, 440, 30]))
        img[225:235, 100:200] = WHITE
        self.assertTrue(T.shows_ink(img, [20, 215, 440, 30]))
        self.assertFalse(T.shows_ink(img, [20, 215, 440, 10]))               # the line stands outside this box

    def test_a_table_on_one_side_and_its_rows_on_the_other_are_one_thing(self):
        table = [{"kind": "MnemonicTable", "box": [15, 101, 451, 419]}]
        rows = [{"kind": "label", "box": [20, 101 + 26 * i, 180, 26], "text": w} for i, w in enumerate(("glide", "category"))]
        d = T.diff(table, rows, "mnemonic_new")
        self.assertEqual((d["only_a"], d["only_b"], d["held"]), ([], [], 2))

    def test_an_element_at_two_places_is_said_and_a_word_twice_is_not(self):
        spec = {"a": T.spec_rows("wallet_address")}
        buttons = [{"kind": "button", "box": [20, 610, 440, 70], "text": "Settings"}, {"kind": "button", "box": [20, 700, 440, 70], "text": "Settings"}]
        self.assertEqual([p["text"] for p in T.diff([], buttons, "wallet_address")["twice_b"]], ["Settings"])
        words = [{"kind": "label", "box": [60, 283, 180, 26], "text": "exile"}, {"kind": "label", "box": [60, 309, 180, 26], "text": "exile"}]
        self.assertEqual(T.diff([], words, "mnemonic_new")["twice_b"], [])
        self.assertTrue(spec)

    def test_what_the_class_makes_of_the_elements(self):
        policy = load_policy()
        unsaid = [{"side": "a", "role": None, "type": "label", "box": [120, 560, 135, 24], "text": "Use 24 words", "field": None}]
        self.assertEqual(classify(facts(tree={"unsaid": unsaid}), policy, "legacy_vs_port")["class"], "SEMANTIC_DIFFERENCE")
        address = [dict(unsaid[0], text=f"pay to {ADDRESS}", field="address")]
        self.assertEqual(classify(facts(tree={"unsaid": address}), policy, "legacy_vs_port")["class"], "SECURITY_CRITICAL_DIFFERENCE")
        twice = {"matched": [], "only_a": [], "only_b": [], "twice_a": [], "unsaid": [],
                 "twice_b": [{"type": "btn", "text": "Settings", "boxes": [[20, 610, 440, 70], [20, 700, 440, 70]]}]}
        verdict = classify(facts(tree=twice), policy, "legacy_vs_port")
        self.assertEqual((verdict["class"], verdict["codes"]), ("FUNCTIONAL_DIFFERENCE", ["drawn_twice"]))
        self.assertEqual(classify(facts(tree=None), policy, "legacy_vs_port")["class"], "EXACT_MATCH")
        found = [f["measure"] for f in findings(dict(facts(tree=twice), codes=verdict["codes"]), policy, "legacy_vs_port")]
        self.assertEqual(found.count("tree"), 1)

    def test_a_defect_put_into_the_elements_of_a_real_screen_is_caught_and_a_harmless_one_is_not(self):
        """The mutations of the elements, held against the port's known defects (calibration.json)."""
        policy = load_policy()
        def tree_of(executor: str) -> list | None:
            path = mutate.BUILD / "captures" / executor / "t1" / "crawl.009" / "manifest.json"
            return json.loads(path.read_text())["steps"][7]["stable"].get("tree") if path.is_file() else None
        legacy, port = tree_of("legacy_sim"), tree_of("rust_renderer")
        if not legacy or not port:
            self.skipTest("no capture with elements under build/visual (take one: capture --all --run t1)")
        fact = T.diff(legacy, port, "wallet_address")
        said = T.unsaid(fact, [])
        self.assertTrue(any(u["side"] == "a" and ADDRESS_GROUP in key(u["text"]) for u in said))      # the address under its code
        self.assertTrue(fact["twice_b"])                                                            # a control at two places
        # the mutations: the port drawn as the legacy is (the row put back, one control) decides nothing
        healed = [{"kind": n["kind"], "box": n["box"], "text": n.get("text")} for n in port]
        healed.append({"kind": "label", "box": [20, 440, 440, 120], "text": next(u["text"] for u in said if u["side"] == "a")})
        twice, kept, seen = {t["text"] for t in fact["twice_b"]}, [], set()
        for n in healed:
            if n["text"] not in twice or n["text"] not in seen:
                kept.append(n)                                        # one of each control the port draws at two places
            seen.add(n["text"])
        mended = T.diff(legacy, kept, "wallet_address")
        self.assertFalse([u for u in T.unsaid(mended, []) if u["side"] == "a"])
        self.assertFalse(mended["twice_b"])
        # what the legacy does not tell of its own is not a defect of the port: said, and deciding nothing
        caption = {"matched": [], "only_a": [], "twice_a": [], "twice_b": [],
                   "only_b": [{"type": "label", "box": [40, 500, 330, 24], "text": "Show derivation path"}], "unsaid": []}
        caption["unsaid"] = T.unsaid(caption, [])
        verdict = classify(facts(tree=caption), policy, "legacy_vs_port")
        self.assertEqual(verdict["class"], "EXACT_MATCH")
        self.assertEqual([(f["code"], f["decides"]) for f in findings(dict(facts(tree=caption), codes=[]), policy, "legacy_vs_port")],
                         [("text_only_on_b", False)])
        # the same words said another way is not a difference either, on a screen where a difference is security-critical
        wording = facts(template="wallet_info", wording=[{"field": "wording", "a": ["Policy: a, b"], "b": ["Policy: a\nb"]}])
        self.assertEqual(classify(wording, policy, "legacy_vs_port")["class"], "EXACT_MATCH")
        self.assertEqual(findings(dict(wording, codes=[]), policy, "legacy_vs_port")[0]["decides"], False)
        # of a popup the elements are not those of the screen at rest: nothing is said of them
        popup = Comparer.__new__(Comparer).tree_fact({"host_screens": [{"tree": legacy}]}, {"host_screens": [{"tree": []}]}, "host", 0,
                                                     {"template": "wallet_address"})
        self.assertEqual((popup["unsaid"], popup["twice_b"]), ([], []))



    def test_two_controls_whose_role_fell_on_the_neighbour_are_paired_by_what_they_say(self):
        # the rows of the spec are where the port puts them; the legacy puts its controls where
        # the legacy puts them, so the role `save_sd` fell on 'Show as QR code' (2026-12-26:
        # 'Save to SD card (plaintext)' was said not drawn, and it is drawn)
        legacy = [{"kind": "btn", "text": t, "box": box} for t, box in
                  (("Show as QR code", [20, 510, 440, 70]), ("Save to SD card (plaintext)", [20, 590, 440, 70]), ("OK", [20, 700, 440, 70]))]
        port = [{"kind": "button", "text": t, "box": box} for t, box in
                (("Show as QR code", [20, 401, 440, 70]), ("Save to SD card (plaintext)", [20, 481, 440, 70]), ("OK", [20, 700, 440, 70]))]
        d = T.diff(legacy, port, "mnemonic_export")
        self.assertEqual((d["only_a"], d["only_b"]), ([], []))
        self.assertEqual(len(d["matched"]), 3)

class TheCache(unittest.TestCase):
    def test_the_digest_of_the_tool_covers_every_module_that_makes_a_fact(self):
        # 2026-12-26: tree.py made the elements and was not in the digest; a change to it left the old facts in place
        from visual import cache as vc
        self.assertEqual(vc.CODE, ("metrics.py", "semantics.py", "compare.py", "tree.py"))

    def test_the_key_names_the_inputs_and_nothing_volatile(self):
        cache = FactsCache(None)
        side = {"png": "a" * 64, "snapshot": {"title": "x"}, "screen": "alert"}
        one = cache.key("legacy_vs_port", "legacy_sim@r1", "rust_renderer@r1", thresholds({"a": 1, "why": "words"}), "stable", 0, side, side, None, None, [None, None], {})
        self.assertEqual(one, cache.key("legacy_vs_port", "legacy_sim@r1", "rust_renderer@r1", thresholds({"a": 1, "why": "other words"}), "stable", 0, side, side, None, None, [None, None], {}))
        self.assertNotEqual(one, cache.key("legacy_vs_port", "legacy_sim@r1", "rust_renderer@r1", thresholds({"a": 2}), "stable", 0, side, side, None, None, [None, None], {}))
        self.assertNotEqual(one, cache.key("legacy_vs_port", "legacy_sim@r1", "rust_renderer@r1", thresholds({"a": 1}), "stable", 0, dict(side, png="b" * 64), side, None, None, [None, None], {}))
        self.assertIsNone(cache.get(one))
        self.assertEqual(len(tool_digest()), 64)

    def test_an_image_of_the_cache_is_named_after_the_screen_that_reads_it(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "triplets" / "t.1").mkdir(parents=True)
            (out / "triplets" / "t.1" / "stable005.png").write_bytes(b"png")
            comparer = Comparer(out, "legacy_sim@r1", "rust_renderer@r1", "r2", load_policy(), "legacy_vs_port", True)
            named = comparer.triplet_file({"id": "t.1"}, 8, "stable", 0, "triplets/t.1/stable005.png")
            self.assertEqual(named, "triplets/t.1/stable008.png")
            self.assertEqual((out / named).read_bytes(), b"png")
            self.assertEqual(comparer.triplet_file({"id": "t.1"}, 5, "stable", 0, "triplets/t.1/stable005.png"),
                             "triplets/t.1/stable005.png")
            other = Comparer(out, "legacy_sim@r1", "rust_renderer@r1", "r2", load_policy(), "port_vs_candidate", True)
            self.assertEqual(other.triplet_rel({"id": "t.1"}, 5, "stable", 0).name,
                             "stable005__port_vs_candidate__legacy_sim_r1-rust_renderer_r1.png")


class TheSelection(unittest.TestCase):
    """What a later capture takes again (tools/visual.py)."""

    @staticmethod
    def cli():
        import importlib.util

        spec = importlib.util.spec_from_file_location("visual_cli", ROOT / "tools" / "visual.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def manifest(self, out: Path, inputs: dict | None) -> None:
        path = out / "captures" / "legacy_sim" / "r9" / "t.1"
        path.mkdir(parents=True, exist_ok=True)
        body = {"executor": "legacy_sim", "error": None, "steps": []}
        if inputs is not None:
            body["inputs"] = inputs
        (path / "manifest.json").write_text(json.dumps(body))

    def test_a_capture_stays_while_its_inputs_stand_and_a_kept_run_is_never_written(self):
        import tempfile

        cli = self.cli()
        story = {"id": "t.1", "fixture_sha256": "f" * 64}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertTrue(cli.needs_capture(out, "r9", "t.1", "legacy_sim"))            # never captured
            self.manifest(out, None)
            self.assertFalse(cli.needs_capture(out, "r9", "t.1", "legacy_sim", story))     # of before the inputs: read by its being whole
            self.manifest(out, dict(cli.capture_inputs("legacy_sim", story, None, None), simulator="gone"))
            self.assertFalse(cli.needs_capture(out, "r9", "t.1", "legacy_sim", story, None, None))   # the simulator is not known here
            self.manifest(out, {"driver": "another code", "story": story["fixture_sha256"]})
            self.assertTrue(cli.needs_capture(out, "r9", "t.1", "legacy_sim", story, None, None))    # the code that captures changed
            cli.keep_file(out, "legacy_sim", "r9").write_text("kept\n")
            self.assertFalse(cli.needs_capture(out, "r9", "t.1", "legacy_sim", story, None, None))   # kept
            with self.assertRaises(SystemExit):
                cli.needs_capture(out, "r9", "t.1", "legacy_sim", story, None, None, force=True)
            cli.keep_file(out, "legacy_sim", "r9").unlink()
            self.assertTrue(cli.needs_capture(out, "r9", "t.1", "legacy_sim", story, None, None, force=True))

    def test_the_impact_is_named_by_kinds_of_screen(self):
        import tempfile

        cli = self.cli()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            path = out / "captures" / "legacy_sim" / "r9" / "t.1"
            path.mkdir(parents=True)
            (path / "manifest.json").write_text(json.dumps({"steps": [{"screen": "alert"}, {"screen": "menu"}]}))
            self.assertEqual(cli.templates_of(out, "r9", "t.1", ["legacy_sim"]), {"alert", "menu"})
            with self.assertRaises(SystemExit):                       # the only impact named is by kinds of screen
                cli.parser().parse_args(["capture", "--impact", "states=x"])


class TheCausesAndWhatFollows(unittest.TestCase):
    """The causes, the calibration, the history and the package, on one screen whose answer is known:
    the PIN screen, where the legacy draws its anti-phishing word and the port does not."""

    def setUp(self):
        from visual.causes import Inventories, attribute

        unsaid = {"measure": "tree", "code": "text_only_on_a", "role": "words", "text": "chuckle", "decides": True,
                  "detail": "a: a label (words) draws 'chuckle', which no element of the port draws"}
        self.rec = {"story": "a.1", "step": 1, "phase": "stable", "k": 0, "class": "SECURITY_CRITICAL_DIFFERENCE",
                    "template": "pin", "findings": [unsaid], "codes": ["text_only_on_a"], "reasons": ["x"],
                    "layout": {"items": []}, "kind": "legacy_vs_port", "tree": {"unsaid": [dict(unsaid, side="a")]}}
        self.clusters = reconcile(cluster([self.rec]), sources=([], [], []))
        self.causes = attribute([self.rec], self.clusters, Inventories())
        self.by_key = {("a.1", 1, "stable", 0): self.rec}
        self.members = {c["id"]: {(m["story"], m["step"], m["phase"], m.get("k", 0)) for m in c["members"]} for c in self.clusters}

    def test_a_row_the_port_never_draws_is_one_cause_with_its_obligation_and_the_priority_of_its_class(self):
        one, = self.causes["causes"]
        self.assertEqual((one["kind"], one["priority"], one["triage"], one["where"]), ("row_not_drawn", 0, "fix", "port"))
        self.assertTrue(any(o.startswith("UI.pin.row.words") for o in one["obligations"]), one["obligations"])
        self.assertEqual(self.causes["summary"]["roots"], 1)

    def test_two_causes_of_one_cluster_list_only_their_own_clusters_as_the_map_says(self):
        """A layout cluster makes one cause per place. A second cluster that stands under only one of
        them is listed under that one alone, whichever cluster is read first: the causes of one cluster
        hold sets of their own, and what is listed is what the `cluster_cause` map says (review of #565, M-1)."""
        from visual.causes import Inventories, attribute

        def moved(story, template, *boxes):
            return {"story": story, "step": 1, "phase": "stable", "k": 0, "class": "LAYOUT_DIFFERENCE", "template": template,
                    "findings": [{"measure": "layout", "code": "moved", "decides": True, "detail": "a: a line of text at another place"}],
                    "codes": ["moved"], "reasons": ["x"], "kind": "legacy_vs_port",
                    "layout": {"items": [{"status": "moved", "a": {"bbox": list(box), "kind": "ink", "h": 30}} for box in boxes]}}

        top, low = [20, 20, 440, 30], [20, 700, 440, 30]
        records = [moved("a.1", "menu", top, low), moved("a.3", "menu", top, low),      # a line off at the top and one lower, on two screens
                   moved("a.2", "alert", top)]                                          # a line off at the top, on another template
        clusters = reconcile(cluster(records), sources=([], [], []))
        for order in (clusters, clusters[::-1]):
            doc = attribute(records, order, Inventories())
            by_subject = {c["subject"]: c for c in doc["causes"]}
            upper, lower = by_subject["moved:ink:0:full"], by_subject["moved:ink:1:full"]
            both, = [cid for cid, ids in doc["cluster_cause"].items() if upper["id"] in ids and lower["id"] in ids]
            upper_only, = [cid for cid, ids in doc["cluster_cause"].items() if upper["id"] in ids and lower["id"] not in ids]
            self.assertEqual((len(doc["causes"]), len(doc["cluster_cause"])), (2, 2))
            self.assertEqual((upper["clusters"], lower["clusters"]), (sorted([both, upper_only]), [both]))
            self.assertEqual((upper["templates"], lower["templates"]), (["alert", "menu"], ["menu"]))
            for cause in doc["causes"]:                   # what causes.json lists is what its cluster_cause map says
                self.assertEqual(cause["clusters"], sorted(cid for cid, ids in doc["cluster_cause"].items() if cause["id"] in ids), cause["subject"])

    def test_the_calibration_says_whether_the_known_is_found(self):
        from visual import calibrate as vc

        case = {"id": "c", "category": "port-defect", "why": "w",
                "expect": {"group": ["security"], "cause": {"kind": "row_not_drawn", "templates": ["pin"], "where": "port", "triage": "fix"}}}
        said = vc.judge(case, [self.rec], self.causes["causes"], self.members, self.by_key, {})
        self.assertEqual((said["status"], said["screens"]), ("passed", 1))
        another = {**case, "expect": {**case["expect"], "cause": {**case["expect"]["cause"], "kind": "font"}}}
        self.assertEqual(vc.judge(another, [self.rec], self.causes["causes"], self.members, self.by_key, {})["status"], "failed")
        of_the_legacy = {**case, "expect": {**case["expect"], "cause": {**case["expect"]["cause"], "where": "legacy"}}}
        self.assertEqual(vc.judge(of_the_legacy, [self.rec], self.causes["causes"], self.members, self.by_key, {})["status"], "failed")
        bare = {**case, "needs": "elements"}
        self.assertEqual(vc.judge(bare, [{k: v for k, v in self.rec.items() if k != "tree"}], [], self.members, {}, {})["status"], "skipped")

    def test_the_history_says_what_is_new_what_is_gone_and_what_moved(self):
        from visual import history as vh

        def entry(cause_rows, screens):
            causes = {"causes": cause_rows, "summary": {"roots": len(cause_rows)}}
            recs = [{**self.rec, "class": cls} for cls in (["SECURITY_CRITICAL_DIFFERENCE"] * screens + ["LAYOUT_DIFFERENCE"] * (10 - screens))]
            clusters = [dict(id=f"C-{c['id']}", measure="tree", code="text_only_on_a", title="pin: x", priority=0, members=[]) for c in cause_rows]
            return vh.entry(recs, causes, clusters, "results-x.jsonl", {"a": "legacy_sim@r1", "b": "rust_renderer@r1"}, {}, {"digest": "d"})

        def row(cid, n):
            return {"id": cid, "kind": "row_not_drawn", "title": f"pin {cid}", "priority": 0, "triage": "fix", "where": "port", "screens": n, "parent": None}

        before, now = entry([row("K-1", 5)], 5), entry([row("K-1", 3), row("K-2", 2)], 5)
        moved = vh.delta(before, now)
        self.assertEqual((moved["fixed_or_gone"], [c["id"] for c in moved["new"]], moved["persisting"], moved["persisting_smaller"]),
                         ([], ["K-2"], 1, ["K-1"]))
        self.assertEqual(moved["groups_moved"], {})
        again = vh.delta(before, entry([row("K-1", 5)], 9))
        self.assertEqual([k for k in again["groups_moved"]], ["security", "cosmetic"])
        self.assertTrue(vh.delta(None, before)["first"])

    def test_a_package_names_the_screen_the_rule_and_the_way_to_run_it_again(self):
        from visual import repro as vr
        from visual.causes import Inventories, attribute
        from visual.policy import load_policy

        rec = {**self.rec, "story": "crawl.009", "step": 2, "triplet": "nothing/here.png"}
        clusters = reconcile(cluster([rec]), sources=([], [], []))
        causes = attribute([rec], clusters, Inventories())
        pkg = vr.package(causes["causes"][0], [rec], Path("build/visual"), load_policy("framebuffer-v1"), Inventories(),
                         {"legacy_sim": "r1", "rust_renderer": "r1"})
        self.assertEqual((pkg["kind"], pkg["where"], pkg["priority"]), ("row_not_drawn", "port", 0))
        self.assertEqual((pkg["example"]["story"], pkg["example"]["step"]), ("crawl.009", 2))
        self.assertEqual(len(pkg["steps"]), 2)                           # the steps to the screen, and no more
        self.assertTrue(any(s["id"].startswith("UI.pin.row.words") for s in pkg["symbols"]))
        self.assertTrue(all("repro" in line for line in pkg["reproduce"][:1]))
        self.assertEqual(pkg["condition"]["role"], "words")

    def test_a_frame_sent_as_the_firmware_sends_it_comes_back_whole(self):
        import tempfile

        from PIL import Image

        from visual import framebuffer as vf
        from specter_harness.serial_board import decode_frame, frame_to_image

        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "s001.png"
            im = Image.new("RGB", (480, 800), (25, 36, 50))
            for y in range(100, 140):                                    # a bar, as a line of text would be
                for x in range(20, 460, 2):
                    im.putpixel((x, y), (229, 236, 242))
            im.save(png)
            header, frame = vf.as_frame(png)
            parts = vf.encode(frame)
            back = frame_to_image(header, decode_frame(header, parts)).convert("RGB")
            self.assertEqual(list(back.getdata()), list(im.getdata()))


if __name__ == "__main__":
    unittest.main()
