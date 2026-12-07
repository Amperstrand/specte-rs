#!/usr/bin/env python3
"""Known-answer tests for the transition identity analysis.

  .venv/bin/python tools/specgen/test_identity.py

Every test states a fact about spec/flows/*.json and checks that the tool
reports it; where possible the fact is also checked against the interpreter
itself, so the tool is tested against the thing it claims to describe.

Rows are named by what they are (where they start, where they go, what drives
them), not by their position in a file. The counts are facts of the tables as
they were at one commit (FACTS below): when the tables change, test_counts says
so. Re-derive the facts then and read every other test again against the new
tables; a test that no longer states a fact of the spec gets a new fact, not a
deletion.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import identity  # noqa: E402

import compile_spec  # noqa: E402
from specter_harness.spec import SpecError, SpecModel, eval_expr, load_spec  # noqa: E402

FACTS = {"commit": "f1bdc09", "rows": 272, "keys": 235, "fired": 124, "fired_keys": 119, "no_driver": 14}

SPEC = load_spec()
A = identity.analyse(SPEC)
ROWS = {r["id"]: r for r in A["rows"]}


def rows(**what):
    """The analysed rows whose fields (from, to, do, arg, when) equal `what`."""
    return [r for r in A["rows"] if all(r.get(k) == v for k, v in what.items())]


def one(**what):
    found = rows(**what)
    assert len(found) == 1, f"{what}: {len(found)} rows"
    return found[0]


def model_to(path, variables=None, start="menu.main"):
    m = SpecModel(SPEC, start=start, variables=variables)
    for a in path:
        m.act(a)
    return m


class Identity(unittest.TestCase):
    def test_counts(self):
        said = f"the tables changed since {FACTS['commit']}: re-derive FACTS (the docstring says how)"
        self.assertEqual(len(ROWS), FACTS["rows"], said)
        self.assertEqual(len({tuple(r["key"]) for r in A["rows"]}), FACTS["keys"], said)
        self.assertEqual(len(ROWS), len({r["id"] for r in A["rows"]}), "ids are unique")

    def test_fingerprint_follows_content(self):
        spec = load_spec()
        trs = common.load_transitions(spec)
        self.assertEqual(len({tr.fp for tr in trs}), len(ROWS))
        changed = load_spec()
        changed["transitions"][0]["to"] = "somewhere.else"
        self.assertNotEqual(common.load_transitions(changed)[0].fp, trs[0].fp)

    def test_symbolic_model_agrees_with_evaluator(self):
        self.assertEqual(identity.selfcheck(verbose=False), 0)

    def test_every_row_has_a_verdict(self):
        for r in A["rows"]:
            self.assertIn(r["driver"], ("click", "pin", "text", "mnemonic", "key", "auto", "none"))
            self.assertEqual(r["live"], not r["reasons"], r["id"])

    def test_stories_fire_more_definitions_than_keys(self):
        fired = [r for r in A["rows"] if r["fired"]]
        self.assertEqual(len(fired), FACTS["fired"])
        self.assertEqual(len({tuple(r["key"]) for r in fired}), FACTS["fired_keys"])
        credited = [k for k in {tuple(r["key"]) for r in A["rows"]}
                    if any(r["fired"] for r in A["rows"] if tuple(r["key"]) == k)
                    and any(not r["fired"] for r in A["rows"] if tuple(r["key"]) == k)]
        self.assertIn(("pin.enter", "pin", "wrong"), credited)


class DeadRows(unittest.TestCase):
    def test_done_on_wallet_name_screen_is_dead(self):
        """The guard names a variable with spaces; both parsers read `new` (not a variable) and drop the rest."""
        r = one(**{"from": "wallet.name_input", "do": "key"})
        self.assertEqual(r["from"], "wallet.name_input")
        self.assertEqual(r["reasons"], ["dead-guard"])
        self.assertEqual(compile_spec.compile_guard("new wallet name != ''"), ["var", "new"])

    def test_interpreter_agrees_the_done_key_has_no_transition(self):
        base = {"pin_set": True, "first_boot": False, "network": "regtest", "mnemonic_loaded": True,
                "wallets": [{"name": "Default"}]}
        m = model_to([{"do": "click", "label": "Master public keys"},
                      {"do": "click", "label": "Single key"},
                      {"do": "click", "label": "Create wallet"},
                      {"do": "click", "label": "Native Segwit"}], base)
        m.act({"do": "text", "value": "My wallet"})
        self.assertEqual(m.vars["new wallet name"], "My wallet")
        with self.assertRaises(SpecError):
            m.act({"do": "key", "value": "\uf00c Done"})
        self.assertEqual(m.state, "wallet.name_input")

    def test_identifiers_that_are_not_variables(self):
        save_as = rows(**{"from": "xpubs.save_format", "to": "error"})
        self.assertEqual(len(save_as), 4)
        for r in save_as + [one(**{"from": "wallet.export", "to": "error"}),
                            one(**{"from": "storage.flash", "to": "storage.name"}),
                            one(**{"from": "storage.name", "to": "prompt.file_exists"}),
                            one(**{"from": "storage.smartcard", "to": "prompt.card_overwrite"}),
                            one(**{"from": "wallet.export", "to": "prompt.overwrite_sd"})]:
            self.assertIn("dead-guard", r["reasons"], f"{r['id']} {r.get('when')}")
        self.assertIn("sd_absent", one(**{"from": "wallet.export", "to": "error"})["when"])
        self.assertEqual(one(**{"from": "storage.name", "to": "prompt.file_exists"})["when"], "file_exists")
        self.assertEqual(one(**{"from": "storage.smartcard", "to": "prompt.card_overwrite"})["when"], "card_data")
        lint = {(f["guard"], f["problem"].split(";")[0]) for f in A["lint"]}
        self.assertIn(("sd_absent", "identifier is not a variable"), lint)
        self.assertIn(("file_exists", "identifier is not a variable"), lint)

    def test_flags_nothing_sets(self):
        for r in [one(**{"from": "menu.main", "to": "sd.select_file"}),
                  one(**{"from": "prompt.sd_saved", "to": "menu.sd_qr_format"}),
                  one(**{"from": "prompt.sd_saved", "to": "alert.tx_signed"}),
                  one(**{"from": "prompt.sighash", "to": "$next", "do": "click", "when": "some inputs default"})]:
            self.assertIn("dead-guard", r["reasons"], f"{r['id']} {r.get('when')}")
        never = [f for f in A["lint"] if f["problem"] == "flag never set"]
        self.assertGreaterEqual(len(never), 8)

    def test_sd_file_row_is_shadowed_even_with_the_flag(self):
        """The mission's example: the guarded row sits behind an unconditional row with the same key."""
        dead = identity.analyse_dispatch(SPEC, common.load_transitions(SPEC), flags=identity.ALL_FLAGS,
                                         rendered=identity.rendered_all(SPEC))
        trs = common.load_transitions(SPEC)
        guarded = [tr for tr in trs if tr.t["from"] == "menu.main" and tr.t["to"] == "sd.select_file"]
        self.assertEqual(len(guarded), 1)
        rec = dead[guarded[0].index]
        self.assertTrue(rec["guard_sat"], "with the flag settable the guard can be true")
        self.assertFalse(rec["selectable"], "but an earlier row always matches first")
        shadow = [tr for tr in trs if any(tr.id in x["by"] for x in rec["shadow"])]
        self.assertEqual([tr.t["to"] for tr in shadow], ["alert.sd_no_files"])
        self.assertTrue(all(tr.t["from"] == "menu.main" and not tr.t.get("when") for tr in shadow))

    def test_rows_without_driver(self):
        nodriver = [r for r in A["rows"] if "no-driver" in r["reasons"]]
        self.assertEqual(len(nodriver), FACTS["no_driver"])
        self.assertEqual({r["do"] for r in nodriver}, {"toggle", "select", "scan"})

    def test_states_no_live_row_enters(self):
        incoming, roots = {}, identity.graph_states(SPEC)
        for r in A["rows"]:
            for tgt in (r["to"], r["push"]):
                if tgt and not str(tgt).startswith("$") and tgt != "error":
                    incoming.setdefault(tgt, []).append(r)
        for sid in ("sd.select_file", "prompt.file_exists", "prompt.overwrite_sd", "prompt.card_overwrite",
                    "menu.sd_qr_format", "alert.key_loaded"):
            self.assertFalse(any(x["live"] for x in incoming.get(sid, [])), sid)

    def test_live_head_room(self):
        head = [r for r in A["rows"] if r["live"] and not r["fired"] and not r["hardware"]]
        self.assertGreater(len(head), 60)
        self.assertEqual(ROWS["keys:15"]["from"], "derivation.input")
        self.assertIn("keys:15", {r["id"] for r in head})


class LiveRows(unittest.TestCase):
    def test_both_wrong_pin_rows_are_selectable(self):
        self.assertEqual(ROWS["core:9"]["to"], "alert.pin_error")
        self.assertEqual(ROWS["core:10"]["to"], "alert.critical_wipe")
        for rid, want in (("core:9", "2"), ("core:10", "0")):
            self.assertTrue(ROWS[rid]["selectable"], rid)
            self.assertEqual(ROWS[rid]["witness"]["attempts_left"], want, rid)

    def test_interpreter_takes_the_wipe_branch(self):
        m = SpecModel(SPEC, start="pin.enter", variables={"pin_set": True, "first_boot": False, "pin": "1234",
                                                           "attempts_left": 1})
        m.act({"do": "pin", "value": "9999"})
        self.assertEqual(m.state, "alert.critical_wipe")


class ModelParity(unittest.TestCase):
    def test_storage_media_guard_reads_differently(self):
        g = "true (only_if_exist=False)"
        node = compile_spec.compile_guard(g)
        self.assertIs(node[1], True)
        self.assertFalse(eval_expr(g, {}, {}))
        self.assertTrue(common.rust_eval(node, {}, {}))
        self.assertIn("the Python model and the Rust model disagree", {f["problem"] for f in A["lint"] if f["guard"] == g})

    def test_rust_transcription_equals_compiled_file(self):
        import json
        compiled = json.loads((common.ROOT / "rust" / "model" / "spec.json").read_text())
        self.assertEqual(len(compiled["transitions"]), len(ROWS))
        for t, c in zip(SPEC["transitions"], compiled["transitions"]):
            self.assertEqual(compile_spec.compile_guard(t.get("when")), c["when"], t["from"])


def load() -> unittest.TestSuite:
    return unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])


if __name__ == "__main__":
    unittest.main(verbosity=1)
