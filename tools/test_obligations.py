#!/usr/bin/env python3
"""What tools/obligations.py says of a tree, said first of a tree made for the test.

  .venv/bin/python tools/test_obligations.py

The ledger is a generated status (#145). A category the tool stopped naming, a note it took
without asking the tree, an outcome of a run written by hand, or a generated file that is not
what the tree gives: each is an obligation nobody would see. So the first tests build the
ledger of a small tree made here, with one obligation of every category, and change one thing
at a time; the last ones hold the ledger of this repository to what `tools/coverage.py` counts
of the same replay, and to the files committed. Nothing here needs cargo, the network, a
bench or a board.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import obligations as ob  # noqa: E402
from coverage import hardware_transition, key  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402

JOURNAL = ("# recorded by hand for the test\nstory\tstep\tkind\tcall\twhat\trequest\n"
           "s.1\t1\tplaceholder\twallet_address\t\tshowaddr\n")
PING = [{"action": "host", "request": "ping"}]
ASK = [{"action": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0"}]
FIRMWARE = """struct S;
impl S {
    fn status(&mut self) -> J {
        json!({
            "sd": false,
            "card": true,
            "smartcard": true,
            "javacard": true,
            "storage": true,
            "touch": true,
        })
    }
    fn identity(&mut self) -> J {
        json!({
            "qr": true,
            "scanner": true,
            "qrcode": true,
            "flash": true,
        })
    }
}
"""
ONE_OF_EACH = {
    "invariant": "INV.one", "capability": "CAP.sd", "stand-in": "STANDIN.s.1", "host-command": "CMD.secret",
    "renderer": "UI.home.row.amount", "transition": "TRANS.boot.click.Start", "state": "STATE.away",
    "port-map-row": "PORT.states.away", "legacy-item": "LEGACY.gui.core.thing", "divergence": "DIV.one",
}


def put(root: Path, rel: str, data) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=1) + "\n", encoding="utf-8")


def flows(root: Path, transitions: list[dict], commands: list[dict] | None = None, states: dict | None = None) -> None:
    put(root, "spec/flows/main.json", {
        "states": states or {"boot": {"screen": "home"}, "away": {"screen": "home"}},
        "transitions": transitions,
        "commands": commands or [{"id": "ping", "request": "ping"}, {"id": "showaddr", "request": "showaddr"},
                                 {"id": "secret", "request": "hush:", "prefix": "hush:"}],
    })


def make(root: Path) -> None:
    """A tree with one obligation of every category."""
    put(root, "spec/theme.json", {})
    put(root, "spec/menus.json", {"menus": []})
    put(root, "spec/screens.json", {"screens": {"home": {"widgets": [{"type": "label", "role": "title"}, {"type": "label", "role": "amount"}],
                                                        "inputs": []}}})
    flows(root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"}])
    put(root, "spec/stories/one.json", {"stories": [{"id": "s.1", "title": "One", "steps": PING + ASK}]})
    put(root, "spec/legacy-map.json", {"areas": {"core": [
        {"id": "src/gui/core.py:thing", "status": "stubbed", "legacy": {"file": "src/gui/core.py", "line": 3},
         "open": ["it answers nothing"], "kind": "stubbed"}]}})
    put(root, "port/map.json", {"evidence": {"gate_run": "2026-01-01T00:00:00+00:00"},
                                "states": {"away": {"rust": "model", "ui": "home", "tests": [], "source": "spec/flows/main.json"}},
                                "menus": {},
                                "commands": {"ping": {"rust": "model", "ui": "home", "tests": ["s.1"], "source": "spec/flows/main.json"}}})
    put(root, "rust/model/tests/fallbacks.json", {"stories": {"s.1": 1}})
    put(root, "e/journal.tsv", JOURNAL)
    put(root, "e/commands.md", "| request | where | what | answer | how |\n|---|---|---|---|---|\n| `secret` | board | 1 | `x` | by the host |\n")
    put(root, "e/src.rs", "pub fn main() {}\n")
    put(root, "e/README.md", "# the record\n")
    put(root, "e/probe.json", {"binary": "the fixture's build", "binary_sha256": "ab" * 32, "SPECTER_WALLET": "real", "words": 12,
                               "answers": {"hush: abc": {"verdict": "ok", "answer": "quiet"}}})
    put(root, "docs/research/registry.json", {"follow_up": ["EXP-ONE"]})
    put(root, "rust/board/firmware/src/main.rs", FIRMWARE)
    put(root, "rust/model/src/lib.rs", "fn draw() {\n    let plain_row = 1;\n    let control_text = 1;\n}\n")
    put(root, "rust/model/src/crypto.rs", "// a command the spec gives no example for gets `success`: the rule of its table\n")
    put(root, "rust/model/src/menus.rs", "fn label_text() {\n    if let Some(written) = text.filter(|t| !t.contains(\"{{\")) {\n}\n")
    put(root, "python/specter_harness/keywords.py", "SIGNED-PSBT-PLACEHOLDER = \"!\"\n")
    put(root, "rust/crypto/src/lib.rs", "pub fn refused(reason: &str) {}\n")
    put(root, "port/ledger.json", {
        "$comment": "the tree made for the test",
        "journal": "e/journal.tsv",
        "command_table": "e/commands.md",
        "invariants": [{"id": "INV.one", "statement": "One thing holds.", "tier": "C", "executors": ["loopback"], "proof": "none",
                        "source": [{"file": "e/src.rs", "find": "pub fn main"}], "partial": "nothing tests it"}],
        "divergences": [{"id": "one", "between": ["the legacy", "the port"], "what": "They differ.", "closes_when": "They agree.",
                         "status": "open", "registry": "EXP-ONE", "evidence": []}],
        "runs": [], "journeys": [], "elsewhere": {}, "notes": {},
        "probes": [{"name": "the fixture's build, SPECTER_WALLET=real", "file": "e/probe.json", "words": 12, "how": "made for the test"}],
    })


def note(root: Path) -> dict:
    return json.loads((root / "port/ledger.json").read_text(encoding="utf-8"))


def save_note(root: Path, data: dict) -> None:
    put(root, "port/ledger.json", data)


def story(root: Path, steps: list[dict]) -> None:
    put(root, "spec/stories/one.json", {"stories": [{"id": "s.1", "title": "One", "steps": steps}]})


def journal(root: Path, *lines: tuple) -> None:
    """A journal by hand for the fixture: (step, kind, call, what, request) a line; `-`: no request of the host at that step."""
    put(root, "e/journal.tsv", "# recorded by hand for the test\nstory\tstep\tkind\tcall\twhat\trequest\n"
        + "".join("s.1\t%d\t%s\t%s\t%s\t%s\n" % line for line in lines))
    put(root, "rust/model/tests/fallbacks.json", {"stories": {"s.1": len({line[1:4] for line in lines})}})


def run_of(**more) -> dict:
    return dict(id="B-one", tier="B", wallet="real", commit="0123abcd", date="2026-01-02", on_main="`main` at `0123abcd`",
                executor="the simulator with the real wallet", suites=["one"], record="e/README.md", **more)


class ATreeMadeForTheTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        make(self.root)

    def refused(self, text: str) -> str:
        with self.assertRaises(ob.Refused) as caught:
            ob.build(self.root)
        self.assertIn(text, str(caught.exception))
        return str(caught.exception)

    def main(self, *args: str) -> tuple[int, str]:
        """What `tools/obligations.py --root <the tree> ...` prints and exits, heard here."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ob.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def test_one_obligation_of_every_category_and_each_named_in_the_page(self) -> None:
        ledger = ob.build(self.root)
        self.assertEqual(Counter(e["category"] for e in ledger["obligations"]), Counter(list(ob.CATEGORIES)))
        self.assertEqual({e["category"]: e["id"] for e in ledger["obligations"]}, ONE_OF_EACH)
        page = ob.render(ledger)
        for cat, oid in ONE_OF_EACH.items():
            self.assertIn(f"`{oid}`", page)
            self.assertIn(f"### {ob.CATEGORIES[cat]['label']}", page)
        self.assertIn("10 obligations are owed", page)
        cmd = {e["id"]: e for e in ledger["obligations"]}["CMD.secret"]
        self.assertEqual(cmd["command"], "secret")
        self.assertEqual(cmd["sent_by_hand"], ["e/commands.md:3 (by the host)"])
        self.assertEqual([dict(m) for m in cmd["measured_with_the_real_wallet"]],
                         [{"request": "hush: abc", "words": 12, "verdict": "ok", "answer": "quiet"}])
        self.assertIn("`hush: abc` ok `quiet` (12 words)", page)
        self.assertNotIn(str(self.root), page)
        n = note(self.root)
        n["probes"] = [{"name": "gone", "file": "e/no-probe.json", "words": 12, "how": "not there"}]
        save_note(self.root, n)
        self.refused("probe e/no-probe.json is not in the tree")
        self.assertEqual(dict(ledger["counts"]["by_category"]["stand-in"]), {"total": 1, "open": 1, "in_course": 0, "waived": 0})

    def test_a_waiver_says_why_and_who_and_the_page_names_it(self) -> None:
        n = note(self.root)
        n["notes"]["CMD.secret"] = {"status": "waived"}
        save_note(self.root, n)
        self.refused("a waiver says why, and who gave it")
        n["notes"]["CMD.secret"] = {"status": "waived", "reason": "the owner keeps it for later"}
        save_note(self.root, n)
        self.refused("a waiver says why, and who gave it")
        n["notes"]["CMD.secret"] = {"status": "waived", "reason": "the owner keeps it for later", "who": "the owner"}
        save_note(self.root, n)
        ledger = ob.build(self.root)
        by_id = {e["id"]: e for e in ledger["obligations"]}
        self.assertEqual(by_id["CMD.secret"]["status"], "waived")
        self.assertEqual(by_id["CMD.secret"]["waiver"], {"reason": "the owner keeps it for later", "who": "the owner"})
        self.assertEqual((ledger["counts"]["not_waived"], ledger["counts"]["waived"]), (9, 1))
        self.assertEqual([e["id"] for e in ledger["obligations"] if e["status"] != "waived"].count("CMD.secret"), 0)
        self.assertIn("Waived: `CMD.secret`: the owner keeps it for later (waived by the owner).", ob.render(ledger))

    def test_a_note_never_says_what_the_tree_does_not(self) -> None:
        n = note(self.root)
        n["notes"]["CMD.nothere"] = {"status": "in course", "who": "a lane"}
        save_note(self.root, n)
        self.refused("a note names 'CMD.nothere', an obligation the tree no longer gives")
        n["notes"].pop("CMD.nothere")
        n["notes"]["CMD.secret"] = {"status": "done"}
        save_note(self.root, n)
        self.refused("the tree still gives this obligation: it is not done")
        n["notes"]["CMD.secret"] = {"status": "in course"}
        save_note(self.root, n)
        self.refused("a claim says who")
        n["notes"]["CMD.secret"] = {"status": "in course", "who": "a lane", "issue": "#1"}
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(next(e for e in ledger["obligations"] if e["id"] == "CMD.secret")["status"], "in course")
        self.assertIn("In course: `CMD.secret` a lane (#1)", ob.render(ledger))

    def test_a_generated_file_never_names_the_checkout(self) -> None:
        n = note(self.root)
        n["divergences"][0]["what"] = f"the tree at {self.root / 'e/tests.rs'} says so"
        save_note(self.root, n)
        code, said = self.main("--write")
        self.assertEqual(code, 2)
        self.assertIn("names the checkout it was made in", said)
        written = self.root / ob.LEDGER
        self.assertTrue(not written.is_file() or str(self.root) not in written.read_text(encoding="utf-8"))
        # the path of another machine is no evidence either, wherever it is written
        n["divergences"][0]["what"] = "the tree at /home/someone/elsewhere/tests.rs says so"
        save_note(self.root, n)
        code, said = self.main("--write")
        self.assertEqual((code, "names an absolute path (/home/someone/elsewhere/tests.rs)" in said), (2, True))
        # a reference is a file of the tree, not a path of this machine and not two words standing for one
        n["divergences"][0]["what"] = "They differ."
        n["elsewhere"]["wallet_address"] = [str(self.root / "e/tests.rs") + ":2"]
        save_note(self.root, n)
        self.refused("a reference is a file of the tree")
        n["elsewhere"]["wallet_address"] = [{"file": "e/README.md", "find": "# the record"}]
        n["invariants"][0]["source"] = ["file", "find"]
        save_note(self.root, n)
        self.refused("cites 'file': a reference is a file of the tree")
        n["invariants"][0]["source"] = ["e/README.md"]
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["invariants"][0]["sources"], ["e/README.md"])

    def test_a_proof_is_a_test_the_file_has(self) -> None:
        put(self.root, "e/tests.rs", "fn not_a_test() {\n    let plain_row = 1;\n}\n\n#[test]\nfn the_value_is_judged() {\n    assert!(true);\n}\n")
        n = note(self.root)
        n["invariants"][0]["proof"] = [{"file": "e/tests.rs", "test": "not_a_test"}]
        save_note(self.root, n)
        self.refused("is there, but no #[test] stands above it")
        n["invariants"][0]["proof"] = [{"file": "e/tests.rs", "test": "no_such_test"}]
        save_note(self.root, n)
        self.refused("no test function `no_such_test`")
        n["invariants"][0]["proof"], n["invariants"][0]["partial"] = [{"file": "e/tests.rs", "test": "the_value_is_judged"}], ""
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertFalse(any(e["category"] == "invariant" for e in ledger["obligations"]))
        self.assertIn("e/tests.rs#test:the_value_is_judged", ob.render(ledger))
        # proven in part: what is proven is cited, and what stays is owed, in course
        n["invariants"][0]["partial"] = "Two differences stay."
        save_note(self.root, n)
        owed = [e for e in ob.build(self.root)["obligations"] if e["category"] == "invariant"]
        self.assertEqual([(e["id"], e["status"], e["partial"], e["evidence"][0]) for e in owed],
                         [("INV.one", "in course", "Two differences stay.", "e/tests.rs#test:the_value_is_judged")])
        page = ob.render(ob.build(self.root))
        self.assertIn("what stays of: One thing holds.", page)
        self.assertIn("e/tests.rs#test:the_value_is_judged", page)
        n["invariants"][0]["proof"] = []
        save_note(self.root, n)
        self.refused("invariant 'INV.one': its proof is a test the tree has, or `none`")
        n["invariants"][0]["proof"] = "none"
        # a divergence is not closed on a word alone
        n["divergences"][0]["status"] = "closed"
        save_note(self.root, n)
        self.refused("divergence 'one': a closed one says who closed it")
        n["divergences"][0]["closed_by"] = "the owner, on #9"
        save_note(self.root, n)
        self.refused("divergence 'one': a closed one says who closed it")
        n["divergences"][0]["evidence"] = [{"file": "e/src.rs", "find": "pub fn main"}]
        save_note(self.root, n)
        self.assertFalse(any(e["id"] == "DIV.one" for e in ob.build(self.root)["obligations"]))

    def test_who_judges_the_value_a_story_cannot_see(self) -> None:
        put(self.root, "e/tests.rs", "#[test]\nfn the_address_is_the_key_s() {\n    assert!(true);\n}\n")
        nowhere = ob.build(self.root)
        self.assertEqual(nowhere["stories"]["s.1"]["judged"], "nowhere")
        self.assertIn("**nowhere**", ob.render(nowhere))
        n = note(self.root)
        n["elsewhere"]["wallet_address"] = [{"file": "e/tests.rs", "test": "no_such_test"}]
        save_note(self.root, n)
        self.refused("no test function `no_such_test`")
        n["elsewhere"]["wallet_address"] = [{"file": "e/tests.rs", "test": "the_address_is_the_key_s"},
                                            {"journey": "recover", "check": "the_address_is_derived_here"}]
        save_note(self.root, n)
        self.refused("no journey run in the tree passes the check `the_address_is_derived_here` of `recover`")
        put(self.root, "e/journey.json", {"journeys": [{"name": "recover", "ok": True, "checks": {"the_address_is_derived_here": False}}]})
        n["journey_runs"] = [{"id": "D-j", "commit": "0123abcd", "record": "e/journey.json"}]
        save_note(self.root, n)
        self.refused("no journey run in the tree passes the check")
        put(self.root, "e/journey.json", {"journeys": [{"name": "recover", "ok": True, "checks": {"the_address_is_derived_here": True}}]})
        ledger = ob.build(self.root)
        row = ledger["stories"]["s.1"]
        self.assertEqual(row["judged"], "elsewhere")
        self.assertEqual(row["judged_elsewhere"]["wallet_address"], ["e/tests.rs#test:the_address_is_the_key_s",
                                                                     "journey `recover` on `0123abcd`: `the_address_is_derived_here`"])
        self.assertIn("elsewhere, an example of its kind", ob.render(ledger))
        story(self.root, PING + [{"action": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0", "expect": {"response": "bcrt1q"}}])
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["judged"], "the story")
        self.assertEqual(ledger["stories"]["s.1"]["compares"], ["showaddr"])
        self.assertEqual(ledger["stories"]["s.1"]["level"], ["value"])
        story(self.root, PING + [{"action": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0", "expect": {"response_regex": "bcrt1q\\w+"}}])
        ledger = ob.build(self.root)
        self.assertEqual((ledger["stories"]["s.1"]["level"], ledger["stories"]["s.1"]["judged"]), (["shape"], "the story, a shape of it"))
        self.assertIn("`wallet_address` by a shape only", ob.render(ledger))
        n["elsewhere"] = {}
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["judged"], "nowhere")
        story(self.root, PING + [{"action": "click", "label": "Go"}])  # the journal's step is no request of the host: nothing is compared
        journal(self.root, (1, "placeholder", "wallet_address", "", "-"))
        self.assertEqual(ob.build(self.root)["stories"]["s.1"]["level"], ["nothing"])
        story(self.root, PING + ASK + [{"action": "host", "request": "ping", "expect": {"response": "pong"}}])  # another step's
        journal(self.root, (1, "placeholder", "wallet_address", "", "showaddr"))
        self.assertEqual(ob.build(self.root)["stories"]["s.1"]["level"], ["nothing"])
        # at a step that is no request of the host nothing judges the answer the host is given, whatever the step expects
        story(self.root, PING + [{"action": "click", "label": "Go", "expect": {"response": "pong"}}])
        journal(self.root, (1, "recorded", "answer", "ping", "-"))
        self.assertEqual(ob.build(self.root)["stories"]["s.1"]["level"], ["nothing"])
        story(self.root, PING)  # the journal names a step the story has not
        self.refused("s.1: the journal names a step the story has not")

    def test_a_step_judges_a_stand_in_by_what_it_is(self) -> None:
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"}],
              [{"id": c, "request": c} for c in ("ping", "sign", "addwallet", "signmessage")])
        sign, add, message = ({"action": "host", "request": r} for r in ("sign cHNidP8", "addwallet Legacy", "signmessage m/84h/1h"))
        put(self.root, "e/tests.rs", "#[test]\nfn the_review_is_shown_whole() {\n    assert!(true);\n}\n")
        n = note(self.root)
        n["elsewhere"]["review"] = [{"file": "e/tests.rs", "test": "the_review_is_shown_whole"}]
        save_note(self.root, n)

        def stands(*lines: tuple) -> None:
            steps = json.loads((self.root / "spec/stories/one.json").read_text(encoding="utf-8"))["stories"][0]["steps"]
            asked = lambda step: steps[step]["request"].split(" ")[0] if step < len(steps) and steps[step].get("action") == "host" else "-"
            put(self.root, "e/journal.tsv", "# by hand\nstory\tstep\tkind\tcall\twhat\trequest\n"
                + "".join("s.1\t%d\t%s\t%s\t%s\t%s\n" % (line + (asked(line[0]),)) for line in lines))
            put(self.root, "rust/model/tests/fallbacks.json", {"stories": {"s.1": len({line[1:] for line in lines})}})

        def read() -> tuple:
            row = ob.build(self.root)["stories"]["s.1"]
            return row["level"], row["seen"], row["judged"], row["blind"]

        # the text of the review is the panel's; the answer of a flow the user left says nothing of it
        story(self.root, [dict(sign, expect={"screen": "transaction", "title_prefix": "Inputs:", "response": "error: User cancelled"})])
        stands((0, "recorded", "review", "psbt"))
        self.assertEqual(read(), (["shape"], ["shape"], "the story, a shape of it", []))
        # the signatures are the answer of `sign`, not the text of the review
        story(self.root, [dict(sign, expect={"screen": "transaction", "response_psbt_sigs_like": "cHNidP8/signed"})])
        stands((0, "recorded", "review", "psbt"), (0, "recorded", "sign", ""))
        self.assertEqual(read(), (["nothing", "signatures"], ["nothing", "signatures"], "elsewhere", []))
        # a wallet check is answered and shown: the stronger judges it
        story(self.root, [dict(add, expect={"title": 'Add wallet "Legacy"?', "response": "error: User cancelled"})])
        stands((0, "placeholder", "check_wallet", "Legacy"))
        self.assertEqual(read(), (["value"], ["value"], "the story", []))
        story(self.root, [dict(add, expect={"response": "success"})])
        self.assertEqual(read(), (["value"], ["value"], "the story", []))
        story(self.root, [dict(add, expect={"response": "error: User cancelled"})])
        self.assertEqual(read(), (["nothing"], ["nothing"], "nowhere", [["placeholder", "check_wallet", "Legacy"]]))
        # asked at two steps and judged at one: the least says how, the most is said beside, and it is not blind
        story(self.root, [dict(message, expect={"title": "Sign message?"}), dict(message, expect={"response": "error: User cancelled"})])
        stands((0, "placeholder", "show_message", "m/84h/1h"), (1, "placeholder", "show_message", "m/84h/1h"))
        self.assertEqual(read(), (["nothing"], ["value"], "nowhere", []))
        self.assertIn("`m/84h/1h` not at all (step 1; by value at step 0)", ob.render(ob.build(self.root)))
        # the address of a wallet: the stand-in draws the address and the line of the policy, never the title.
        # A step that looks at the title and the note sees nothing of it; one that expects a text of the screen does
        address = {"action": "click", "label": "Default"}
        story(self.root, [dict(address, expect={"screen": "wallet_address", "title_contains": "Default", "note": "Receiving address #0"})])
        stands((0, "placeholder", "wallet_address", "Default"))
        self.assertEqual(read(), (["nothing"], ["nothing"], "nowhere", [["placeholder", "wallet_address", "Default"]]))
        story(self.root, [dict(address, expect={"screen": "wallet_address", "message": "Native Segwit, single key"})])
        self.assertEqual(read(), (["value"], ["value"], "the story", []))
        # a click that expects nothing, then a step that only expects: the latter judges what the click asked,
        # and only by what it looks at
        story(self.root, [address, {"expect": {"screen": "wallet_address", "message": "Native Segwit, single key"}}])
        self.assertEqual(read(), (["value"], ["value"], "the story", []))
        story(self.root, [address, {"expect": {"screen": "wallet_address", "title_contains": "Default"}}])
        self.assertEqual(read(), (["nothing"], ["nothing"], "nowhere", [["placeholder", "wallet_address", "Default"]]))
        # a call this tool cannot read is refused, not guessed
        stands((0, "recorded", "mystery", ""))
        self.refused("a stand-in this tool does not read: mystery")

    def test_a_command_is_sent_when_a_story_asks_it_by_its_prefix(self) -> None:
        story(self.root, PING + ASK + [{"action": "host", "request": "hush: abc def"}])
        ledger = ob.build(self.root)
        self.assertFalse(any(e["category"] == "host-command" for e in ledger["obligations"]))
        beside = ledger["beside"]["host_commands"]
        self.assertEqual((beside["status"], beside["ledger"], beside["never_status"], beside["never_ledger"]), (2, 3, ["secret"], []))
        self.assertEqual(beside["by_prefix"], {"secret": "hush:"})
        self.assertIn("a story asks `secret` as `hush:`, the `prefix` of its row", ob.render(ledger))
        story(self.root, [{"action": "host", "request": "nobody home"}, {"action": "click", "label": "Go"}])
        journal(self.root, (0, "placeholder", "wallet_address", "", "nobody"))
        self.refused("a story sends a request whose first word names no row of the command table")

    def test_the_gate_s_answer_and_the_real_wallet_s_are_apart_and_a_row_says_when_no_story_asks_the_wallet(self) -> None:
        ledger = ob.build(self.root)
        owed = [e for e in ledger["obligations"] if e["category"] == "host-command"]
        self.assertEqual([(e["id"], e["answer_in_the_gate"], e["refused_by_the_real_wallet"]) for e in owed],
                         [("CMD.secret", "`success`, the rule of the table", "")])
        self.assertTrue(all("rust/model/src/crypto.rs#find=a command the spec gives no example for gets"
                           in e["evidence"][1] for e in owed))
        page = ob.render(ledger)
        self.assertIn("| id | command | answer in the gate | with the real wallet | needs | sent by hand on the board (report 5) |", page)
        row = ledger["port_map_rows"]["commands.ping"]
        self.assertEqual((row["port_map"], row["asked_of_the_wallet"]), ("done", False))
        self.assertIn("nothing: no story asks the wallet for it", page)
        self.assertIn("1 rows of the command table are `done` by stories that never ask the wallet for their answer (`commands.ping`)", page)
        # one gap under two ids is said once, under the count
        self.assertIn("1 of them is one gap under two ids: 1 owed for a state and for its row of the port map (`away`): "
                      "9 things are owed.", page)

    def test_a_command_the_real_wallet_refuses_is_answered_by_the_gate_and_said_to_be_refused(self) -> None:
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"}],
              [{"id": "ping", "request": "ping"}, {"id": "showaddr", "request": "showaddr"},
               {"id": "addasset", "request": "addasset"},
               {"id": "dumpasset", "request": "dumpasset", "example": {"request": "dumpasset", "response": "ok"}}])
        put(self.root, "rust/crypto/src/lib.rs", 'pub fn answer(c: &str) {\n    "addasset" | "dumpasset" => refused("not in this build"),\n}\n')
        ledger = ob.build(self.root)
        owed = {e["command"]: e for e in ledger["obligations"] if e["category"] == "host-command"}
        self.assertEqual({c: (e["kind"], e["answer_in_the_gate"], e["refused_by_the_real_wallet"]) for c, e in owed.items()},
                         {"addasset": ("unsupported", "`success`, the rule of the table", "not in this build"),
                          "dumpasset": ("unsupported", "the example of the spec", "not in this build")})
        self.assertTrue(all("rust#answer" in e["evidence"] for e in owed.values()))
        page = ob.render(ledger)
        self.assertIn("| `CMD.addasset` | no story sends `addasset` | `success`, the rule of the table | refuses it: not in this build |", page)
        self.assertIn("| `CMD.dumpasset` | no story sends `dumpasset` | the example of the spec | refuses it: not in this build |", page)

    def test_a_transition_and_an_input_are_cited_in_their_own_block_and_a_click_on_toggle_serves_a_toggle(self) -> None:
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"},
                          {"from": "away", "do": "click", "arg": "Start", "to": "boot"}])
        put(self.root, "spec/screens.json", {"screens": {"home": {"widgets": [], "inputs": ["toggle switch"]},
                                                         "other": {"widgets": [], "inputs": ["toggle switch"]}}})
        owed = {e["title"]: e["evidence"] for e in ob.build(self.root)["obligations"] if e["category"] == "transition"}
        froms = [i for i, line in enumerate((self.root / "spec/flows/main.json").read_text(encoding="utf-8").splitlines(), 1) if '"from": ' in line]
        self.assertEqual({t: w[0] for t, w in owed.items()}, {"a transition no story fires: `boot` click `Start` -> away": "spec#transition.boot.click.Start",
                                                             "a transition no story fires: `away` click `Start` -> boot": "spec#transition.away.click.Start"})
        inputs = {e["id"]: e["evidence"][1] for e in ob.build(self.root)["obligations"] if e["category"] == "renderer" and e.get("kind") == "input"}
        toggles = [i for i, line in enumerate((self.root / "spec/screens.json").read_text(encoding="utf-8").splitlines(), 1) if '"toggle switch"' in line]
        self.assertEqual(len(toggles), 2)
        # an input is cited by its own text, as the spec writes it (docs/source-refs.md): the id the index
        # keeps - a `toggle switch` of two templates is two inputs - never a slugged guess at it
        self.assertEqual(inputs, {"UI.home.input.toggle-switch": "spec/screens.json#input.home.toggle switch",
                                  "UI.other.input.toggle-switch": "spec/screens.json#input.other.toggle switch"})
        # the view model serves a toggle by a click on `toggle` too
        flows(self.root, [{"from": "boot", "do": "click", "arg": "toggle", "to": "away"}])
        self.assertEqual([e["id"] for e in ob.build(self.root)["obligations"] if e.get("kind") == "input"], ["UI.other.input.toggle-switch"])

    def test_a_label_row_written_as_it_is_shown_is_not_owed(self) -> None:
        # the view model draws a row the spec writes as it is shown (`Model::label_text`): nothing is
        # owed for it; a row with something to fill in, or one the screen marks optional, is owed still
        put(self.root, "spec/screens.json", {"screens": {"home": {"widgets": [
            {"type": "label", "role": "title"},
            {"type": "label", "role": "said", "text": "Use 24 words"},
            {"type": "label", "role": "filled", "text": "Policy: {{policy}}"},
            {"type": "label", "role": "maybe", "text": "Use SLIP-132", "optional": True},
            {"type": "label", "role": "bare"}], "inputs": []}}})
        owed = [e["id"] for e in ob.build(self.root)["obligations"] if e["category"] == "renderer"]
        self.assertEqual(owed, ["UI.home.row.filled", "UI.home.row.maybe", "UI.home.row.bare"])
        # the tree is asked for the line of the rule: without it nothing is taken as drawn
        put(self.root, "rust/model/src/menus.rs", "fn label_text() {}\n")
        with self.assertRaises(ob.Refused):
            ob.build(self.root)

    def test_a_label_row_repeated_over_the_controls_is_not_owed(self) -> None:
        # the view model draws a label row repeated over the controls of a state, once per control,
        # with the label or the hint the state lists for it: nothing is owed for it; a row of a label
        # that is not repeated is owed still
        put(self.root, "spec/screens.json", {"screens": {"setting": {"widgets": [
            {"type": "label", "role": "control_label", "text": "{{label}}", "repeat": "controls"},
            {"type": "label", "role": "control_hint", "text": "{{hint}}", "repeat": "controls"},
            {"type": "label", "role": "alone", "text": "{{hint}}"}], "inputs": []}}})
        owed = [e["id"] for e in ob.build(self.root)["obligations"] if e["category"] == "renderer"]
        self.assertEqual(owed, ["UI.setting.row.alone"])
        # the tree is asked for the line of the rule: without it nothing is taken as drawn
        put(self.root, "rust/model/src/lib.rs", "fn draw() {\n    let plain_row = 1;\n}\n")
        with self.assertRaises(ob.Refused):
            ob.build(self.root)
        with self.assertRaises(ob.Refused):
            ob.build(self.root)

    def test_the_tool_asks_itself_whether_it_can_read_back_what_it_cites(self) -> None:
        # a state with a dot of its own: the transition's key is cited as the spec writes it, not slugged
        flows(self.root, [{"from": "x.sd", "do": "click", "arg": "Back", "to": "boot"}])
        ledger = ob.build(self.root)
        self.assertEqual([e["evidence"] for e in ledger["obligations"] if e["category"] == "transition"],
                         [["spec#transition.x.sd.click.Back"]])
        # a citation the generator writes and its own resolver cannot read back: refused at the build
        real = ob.cite_anchor

        def nobody_can_read(root, rel, line, needle, symbols=None):
            return "rust#no-such-crate::no_such_fn"

        ob.cite_anchor = nobody_can_read
        try:
            with self.assertRaises(ob.Refused) as said:
                ob.build(self.root)
        finally:
            ob.cite_anchor = real
        self.assertIn("cannot read back", str(said.exception))
        self.assertIn("rust#no-such-crate::no_such_fn: missing", str(said.exception))

    def test_a_transition_that_needs_a_peripheral_is_found_in_each_of_its_fields(self) -> None:
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "sd.select_file"},
                          {"from": "x.sd", "do": "click", "arg": "Back", "to": "boot"},
                          {"from": "boot", "do": "click", "arg": "There", "to": "away"}])
        ledger = ob.build(self.root)
        needs = {e["title"]: (e.get("needs_peripheral"), e["waits_on"], e["tier"]) for e in ledger["obligations"] if e["category"] == "transition"}
        self.assertEqual(needs, {
            "a transition no story fires: `boot` click `Start` -> sd.select_file": ("an SD card", ["CAP.sd"], "A, D"),
            "a transition no story fires: `x.sd` click `Back` -> boot": ("an SD card", ["CAP.sd"], "A, D"),
            "a transition no story fires: `boot` click `There` -> away": (None, [], "A"),
        })
        self.assertEqual(ledger["beside"]["transitions"]["never_and_peripheral"], 2)

    def test_the_journal_s_step_is_checked_against_the_story(self) -> None:
        fake = self.root / "fake-bin"
        put(self.root, "fake-bin/cargo", "#!/bin/sh\nprintf 'test result: ok.\\nstand-in\\ts.1\\t1\\tplaceholder\\twallet_address\\t\\n'\n")
        (fake / "cargo").chmod(0o755)
        old = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        os.environ["PATH"] = f"{fake}{os.pathsep}{old}"
        ask = dict(ASK[0], expect={"response": "bcrt1q"})
        story(self.root, PING + [ask])
        put(self.root, "e/journal.tsv", ob.record_journal(self.root))
        self.assertEqual((self.root / "e/journal.tsv").read_text(encoding="utf-8").splitlines()[2], "s.1\t1\tplaceholder\twallet_address\t\tshowaddr")
        self.assertEqual(ob.build(self.root)["stories"]["s.1"]["level"], ["value"])
        # a host step put before another moves it under a journal that stayed: refused
        story(self.root, PING + [{"action": "host", "request": "sign abc"}] + ASK)
        self.refused("step 1 of s.1 asks `sign`, and the journal says `showaddr` was asked there: record the journal of this tree again")
        story(self.root, PING + [{"action": "click", "label": "Go"}])
        self.refused("step 1 of s.1 asks `no request`, and the journal says `showaddr` was asked there")
        story(self.root, PING + [ask])
        # a journal without the column of the request is of another format
        put(self.root, "e/journal.tsv", "# by hand\nstory\tstep\tkind\tcall\twhat\ts.1\t1\tplaceholder\twallet_address\t\n")
        self.refused("the journal begins with")
        put(self.root, "e/journal.tsv", "# by hand\nstory\tstep\tkind\tcall\twhat\trequest\ns.1\t1\tplaceholder\twallet_address\t\n")
        self.refused("a line of the journal has six columns")

    def test_a_story_the_fallbacks_keep_stand_ins_of_and_the_journal_does_not_is_refused(self) -> None:
        # `main` added a story that passes through three stand-ins (#153), and the journal was that of
        # the tree before it: refused by the story's name, with the command that takes the journal again
        put(self.root, "spec/stories/one.json", {"stories": [{"id": "s.1", "title": "One", "steps": PING + ASK},
                                                             {"id": "edge.xpub-repeat", "title": "Repeat", "steps": PING}]})
        put(self.root, "rust/model/tests/fallbacks.json", {"stories": {"s.1": 1, "edge.xpub-repeat": 3}})
        self.refused("edge.xpub-repeat: e/journal.tsv gives 0 stand-ins and rust/model/tests/fallbacks.json keeps 3: "
                     "record the journal of this tree again")

    def test_a_run_is_read_from_its_record_never_from_the_note(self) -> None:
        put(self.root, "e/b.json", {"$comment": "read", "generated": {"by_test": {"s.1": "PASS"}, "passed": 5, "failed": 0}})
        n = note(self.root)
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}])]
        save_note(self.root, n)
        self.refused("it says 5 passed, and judges 1 so")
        put(self.root, "e/b.json", {"$comment": "read", "generated": {"by_test": {"s.1": "PASS"}, "passed": 1, "failed": 0, "skipped": 40, "tests": 3,
                                                                        "devices_started": 1, "psbt_signatures_match": 0, "psbt_comparison_skipped": 0}})
        self.refused("it says 40 skipped, and judges 0 so")
        put(self.root, "e/b.json", {"$comment": "read", "generated": {"by_test": {"s.1": "PASS"}, "passed": 1, "failed": 0, "tests": 3,
                                                                        "devices_started": 1, "psbt_signatures_match": 0, "psbt_comparison_skipped": 0}})
        self.refused("it says 3 tests, and judges 1 so")
        put(self.root, "e/b.json", {"$comment": "read", "generated": {"by_test": {"s.1": "PASS"}, "passed": 1, "failed": 0,
                                                                        "devices_started": 1, "psbt_signatures_match": 0, "psbt_comparison_skipped": 0}})
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}], stories={"passed": "all"})]
        save_note(self.root, n)
        self.refused("its outcomes are read from its record; none is written by hand")
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}])]
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["B"], "pass")
        self.assertEqual(ledger["runs"][0]["passed"], ["s.1"])
        self.assertEqual(ledger["runs"][0]["read_from"], "its record")
        self.assertEqual([dict(c) for c in ledger["runs"][0]["counters"]],
                         [{"generated": {"passed": 1, "failed": 0, "devices_started": 1, "psbt_signatures_match": 0, "psbt_comparison_skipped": 0}}])
        self.assertEqual(ledger["tiers"]["B"], dict(ob.TIERS["B"], stories={"pass": 1}, run="B-one"))
        put(self.root, "spec/stories/one.json", {"stories": [{"id": "s.1", "title": "One", "steps": PING + ASK},
                                                             {"id": "s.2", "title": "Two", "steps": PING}]})
        ledger = ob.build(self.root)
        self.assertIsNone(ledger["stories"]["s.2"]["tiers"]["B"])
        self.assertEqual(ledger["runs"][0]["missing"], ["s.2"])
        self.assertNotIn("s.2", ledger["runs"][0]["passed"])
        put(self.root, "spec/stories/one.json", {"stories": [{"id": "s.1", "title": "One", "steps": PING + ASK}]})
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "by hand"}])]
        save_note(self.root, n)
        self.refused("a record is read by one of")
        put(self.root, "e/b.json", {"generated": {"by_test": {"s.9": "PASS"}}})
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}])]
        save_note(self.root, n)
        self.refused("a story the spec has not: the record is of another tree")
        put(self.root, "e/board.log", "noise\n" + json.dumps({"target": "serial", "suite": "one", "passed": 0, "failed": 1, "skipped": 0,
                                                               "stories": {"s.1": {"ok": False, "error": "the screen was another"}}}) + "\n")
        put(self.root, "e/card.log", json.dumps({"target": "serial", "suite": "one", "stories": {"s.1": {"ok": "skip", "reason": "no card"}}}) + "\n")
        n["runs"] = [dict(run_of(), tier="D", id="D-fail", results=[{"file": "e/board.log", "reader": "run_stories"}]),
                     dict(run_of(), tier="C", id="C-skip", results=[{"file": "e/card.log", "reader": "run_stories"}])]
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["C"], "skipped")
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["D"], "failed")
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["B"], None)
        said = {r["id"]: r for r in ledger["runs"]}
        self.assertEqual(said["C-skip"]["skipped"], {"s.1": "no card"})
        self.assertEqual(said["D-fail"]["failed"], ["s.1"])
        self.assertEqual([dict(c) for c in said["D-fail"]["counters"]], [{"one": {"passed": 0, "failed": 1, "skipped": 0}}])
        self.assertIn("1 FAILED", ob.render(ledger))
        page = ob.render(ledger)
        self.assertIn("skipped: `s.1` (no card)", page)
        self.assertIn("1 FAILED", page)
        n["runs"] = [dict(run_of(), results=[], stories={"passed": "all"})]
        save_note(self.root, n)
        self.refused("a run whose record is prose cites (`says`) the line of its result")
        n["runs"] = [dict(run_of(), results=[], stories={"passed": "all"},
                          says=[{"file": "e/README.md", "find": "# the record"}])]
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["runs"][0]["read_from"], "the note: its record is prose")
        self.assertEqual(ledger["runs"][0]["says"], ["e/README.md#find=# the record"])
        put(self.root, "e/board.log", "noise\n" + json.dumps({"target": "serial", "suite": "one", "passed": 1, "failed": 0, "skipped": 0,
                                                               "stories": {"s.1": {"ok": False, "error": "the screen was another"}}}) + "\n")
        n["runs"] = [run_of(results=[{"file": "e/board.log", "reader": "run_stories"}])]
        save_note(self.root, n)
        self.refused("it says 1 passed, and judges 0 so")
        n["runs"] = [dict(run_of(), tier="A")]
        save_note(self.root, n)
        self.refused("tier A is read from")

    def test_only_the_real_wallet_makes_a_pass_genuine_and_the_latest_run_is_of_the_latest_date(self) -> None:
        put(self.root, "e/b.json", {"$comment": "read", "generated": {"by_test": {"s.1": "PASS"}, "passed": 1, "failed": 0,
                                                                        "devices_started": 1, "psbt_signatures_match": 0, "psbt_comparison_skipped": 0}})
        story(self.root, PING + [{"action": "host", "request": "showaddr wpkh m/84h/1h/0h/0/0", "expect": {"response": "bcrt1q"}}])
        n = note(self.root)
        n["runs"] = [dict(run_of(results=[{"file": "e/b.json", "reader": "robot"}]), wallet="recorded")]
        save_note(self.root, n)
        self.assertEqual((ob.build(self.root)["stories"]["s.1"]["kind"], ob.build(self.root)["stories"]["s.1"]["tiers"]["B"]),
                         ("placeholder", "pass"))
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}])]
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["stories"]["s.1"]["kind"], "genuine")
        # the commit is the note's word, until a record of an image in the tree says it
        self.assertEqual(ob.build(self.root)["runs"][0]["commit_said_by"], "the note's word")
        self.assertIn("`0123abcd` (the note's word)", ob.render(ob.build(self.root)))
        put(self.root, "e/image.json", {"commit": "0123abcd" + "0" * 33, "crate": "specte-board", "image": {"sha256": "ab" * 32}})
        n["runs"][0]["image"] = "e/image.json"
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["runs"][0]["commit_said_by"], "an image record of the tree")
        self.assertIn("`0123abcd` (an image record of the tree)", ob.render(ob.build(self.root)))
        n["runs"][0]["commit"] = "0000000"
        save_note(self.root, n)
        self.refused("run 'B-one': no image of `0000000` in the tree has the bytes")
        del n["runs"][0]["wallet"]
        save_note(self.root, n)
        self.refused("run 'B-one': it lacks wallet")
        # two runs of a tier: the one of the latest date is the latest
        n["runs"] = [run_of(results=[{"file": "e/b.json", "reader": "robot"}]),
                     dict(run_of(), id="D-later", tier="D", date="2026-01-03", results=[{"file": "e/b.json", "reader": "robot"}]),
                     dict(run_of(), id="D-earlier", tier="D", date="2026-01-01", results=[{"file": "e/b.json", "reader": "robot"}])]
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["tiers"]["D"]["run"], "D-later")
        n["runs"].append(dict(run_of(), id="D-same-day", tier="D", date="2026-01-03", results=[{"file": "e/b.json", "reader": "robot"}]))
        save_note(self.root, n)
        self.refused("two runs of one tier on one day")

    def test_what_a_tier_skips_is_what_its_latest_run_skipped(self) -> None:
        put(self.root, "e/card-early.log", json.dumps({"target": "serial", "suite": "one", "passed": 0, "failed": 0, "skipped": 1,
                                                       "stories": {"s.1": {"ok": "skip", "reason": "no card"}}}) + "\n")
        put(self.root, "e/card-late.log", json.dumps({"target": "serial", "suite": "one", "passed": 1, "failed": 0, "skipped": 0,
                                                      "stories": {"s.1": {"ok": True}}}) + "\n")
        n = note(self.root)
        early = dict(run_of(), tier="C", id="C-early", date="2026-01-01", results=[{"file": "e/card-early.log", "reader": "run_stories"}])
        late = dict(run_of(), tier="C", id="C-late", date="2026-01-03", results=[{"file": "e/card-late.log", "reader": "run_stories"}])
        n["runs"] = [late, early]
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["C"], "pass")
        self.assertEqual(ledger["stories"]["s.1"]["skipped_for"], {})
        self.assertEqual(ledger["tiers"]["C"], dict(ob.TIERS["C"], stories={"pass": 1}, run="C-late"))
        said = {r["id"]: r for r in ledger["runs"]}
        self.assertEqual(said["C-early"]["skipped"], {"s.1": "no card"})
        self.assertEqual(said["C-late"]["passed"], ["s.1"])
        n["runs"] = [early]
        save_note(self.root, n)
        ledger = ob.build(self.root)
        self.assertEqual(ledger["stories"]["s.1"]["tiers"]["C"], "skipped")
        self.assertEqual(ledger["stories"]["s.1"]["skipped_for"], {"C": "no card"})

    def test_an_image_is_of_the_commit_its_record_names(self) -> None:
        put(self.root, "e/image.json", {"commit": "0123abcdffff", "crate": "specte-board", "image": {"bytes": 10, "crc32": "0x1", "sha256": "ab"}})
        n = note(self.root)
        n["images"] = [{"commit": "89abcde", "record": "e/image.json"}]
        save_note(self.root, n)
        self.refused("the record says it was built at 0123abc, not 89abcde")
        n["images"][0]["commit"] = "0123abcd"
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["images"][0]["bytes"], 10)

    def test_a_file_of_the_tree_that_is_not_json_is_refused_not_crashed(self) -> None:
        n = note(self.root)
        put(self.root, "port/ledger.json", "{\n")
        code, said = self.main("--check")
        self.assertEqual((code, "refused" in said and "port/ledger.json is not JSON" in said), (2, True))
        save_note(self.root, n)
        put(self.root, "port/map.json", "")
        code, said = self.main("--write")
        self.assertEqual((code, "refused" in said and "port/map.json is not JSON" in said), (2, True))

    def test_check_fails_when_the_generated_files_are_not_what_the_tree_gives(self) -> None:
        self.assertEqual(self.main("--write")[0], 0)
        self.assertEqual(self.main("--check")[0], 0)
        put(self.root, "e/journal.tsv", "# no stand-in any more\nstory\tstep\tkind\tcall\twhat\trequest\n")
        put(self.root, "rust/model/tests/fallbacks.json", {"stories": {"s.1": 0}})
        code, said = self.main("--check")
        self.assertEqual(code, 1)
        self.assertIn("not what the tree gives: port/obligations.json, docs/coordination/OBLIGATIONS.md", said)
        self.assertEqual(self.main("--write")[0], 0)
        self.assertEqual(self.main("--check")[0], 0)
        page = self.root / ob.DOC
        page.write_text(page.read_text(encoding="utf-8") + "edited by hand\n", encoding="utf-8")
        self.assertEqual(self.main("--check")[0], 1)

    def test_the_count_only_goes_down(self) -> None:
        self.assertEqual(self.main("--write")[0], 0)
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"},
                          {"from": "away", "do": "click", "arg": "Back", "to": "boot"}])
        code, said = self.main("--write")
        self.assertEqual(code, 1)
        self.assertIn("refused: 1 added for 0 closed: nothing is added without --accept-additions", said)
        self.assertNotIn("TRANS.away.click.Back", (self.root / ob.LEDGER).read_text(encoding="utf-8"))
        code, said = self.main("--write", "--accept-additions")
        self.assertEqual(code, 0)
        self.assertIn("against the committed ledger: 1 added, 0 closed", said)
        self.assertEqual(ob.build(self.root)["counts"]["not_waived"], 11)
        # a closure never hides an addition
        flows(self.root, [{"from": "boot", "do": "click", "arg": "Start", "to": "away"},
                          {"from": "away", "do": "click", "arg": "Back", "to": "boot"},
                          {"from": "boot", "do": "click", "arg": "Go", "to": "away"}])
        put(self.root, "spec/legacy-map.json", {"areas": {"core": []}})
        n = note(self.root)
        n["divergences"][0]["status"] = "closed"
        n["divergences"][0]["closed_by"] = "the owner"
        n["divergences"][0]["evidence"] = [{"file": "e/src.rs", "find": "pub fn main"}]
        save_note(self.root, n)
        code, said = self.main("--write")
        self.assertEqual((code, "refused: 1 added for 2 closed" in said), (1, True))
        # --list says what is owed after what --check says
        code, said = self.main("--list", "transition")
        self.assertEqual(code, 0)
        self.assertEqual([l.split("\t")[0] for l in said.splitlines() if "\t" in l],
                         ["TRANS.away.click.Back", "TRANS.boot.click.Go", "TRANS.boot.click.Start"])
        self.assertEqual(self.main("--check")[0], 1)   # the write above was refused: the committed ledger is not what the tree gives

    def test_a_follow_up_the_note_does_not_name_is_owed_and_a_divergence_cites_something(self) -> None:
        second = "EXP-TWO: another step, not yet a divergence"
        put(self.root, "docs/research/registry.json", {"follow_up": ["EXP-ONE", second]})
        lines = (self.root / "docs/research/registry.json").read_text(encoding="utf-8").splitlines()
        ledger = ob.build(self.root)
        owed = [e for e in ledger["obligations"] if e["category"] == "divergence"]
        self.assertEqual([e["id"] for e in owed], ["DIV.one", "DIV.unwritten." + hashlib.sha1(second.encode()).hexdigest()[:10]])
        self.assertEqual((owed[1]["title"], owed[1]["evidence"], owed[1]["acceptance"]),
                         (second, ["docs/research/registry.json#EXP-TWO"],
                          "an entry of port/ledger.json says what it is, between what, and when it closes"))
        self.assertIn(second, ob.render(ledger))
        self.assertEqual(ledger["divergences"][0]["evidence"], ["docs/research/registry.json#EXP-ONE"])
        n = note(self.root)
        n["divergences"].append({"id": "two", "between": ["a", "b"], "what": "They differ again.", "closes_when": "They agree.",
                                 "status": "open", "registry": "EXP-TWO: another step", "evidence": []})
        save_note(self.root, n)
        self.assertEqual([e["id"] for e in ob.build(self.root)["obligations"] if e["category"] == "divergence"], ["DIV.one", "DIV.two"])
        n["divergences"][0]["registry"], n["divergences"][0]["evidence"] = "", []
        save_note(self.root, n)
        self.refused("divergence 'one': it cites nothing")
        n["divergences"][0]["issue"] = "#9"
        save_note(self.root, n)
        self.assertEqual(ob.build(self.root)["divergences"][0]["evidence"], ["issue #9"])

    def test_a_line_of_the_card_is_judged_by_what_reads_the_card_never_by_the_story(self) -> None:
        """#196: `storage`, `storage.write` and `saved` are read; they are stand-ins; no step of a story judges
        them; a test of the tree does, named per call; and a line nothing judges is owed."""
        # a story that saves: its steps expect screens and answers, never a byte of the card
        save = [{"action": "click", "label": "Save to SD card", "expect": {"title": "Success", "message": "Mnemonic is saved as"}},
                {"action": "click", "label": "Close", "expect": {"title": "What do you want to derive?"}}]
        story(self.root, PING + save)
        put(self.root, "e/card.rs", "#[test]\nfn the_seam_on_fat() {\n    assert!(true);\n}\n")
        put(self.root, "e/test_card.py", "import unittest\n\n\nclass TheCard(unittest.TestCase):\n"
                                         "    def test_the_file_is_read_back(self):\n        self.assertTrue(True)\n")
        # the rule: whatever a step expects of the answer the host is given or of the panel, a line
        # of the card is compared by nothing
        step = {"action": "host", "request": "showaddr", "expect": {"response": "bcrt1q", "title": "Success", "message": "saved"}}
        self.assertEqual([ob.stand_rank(call, step) for call in ob.CARD_BY], [0, 0, 0])
        self.assertEqual([ob.stand_rank(call, {}) for call in ob.CARD_BY], [0, 0, 0])
        # the journal of a story that saves, as the crate prints it: the content of the file as the
        # wallet answered it, the card that says what it is, the write it took
        journal(self.root, (1, "recorded", "saved", "bip85 mnemonic", "-"), (1, "placeholder", "storage", "memory card", "-"),
                (1, "placeholder", "storage.write", "bip85-73c5da0a-mnemonic-12-1.txt", "-"))
        row = ob.build(self.root)["stories"]["s.1"]
        self.assertEqual((row["level"], row["seen"], row["judged"]), (["nothing"] * 3, ["nothing"] * 3, "nowhere"))
        # the class: the card and its write are placeholders; the content is recorded where the answers are
        self.assertEqual([ob.JOURNAL_KINDS[k] for k in ("placeholder", "recorded", "shaped", "rule")], ["placeholder", "recorded", "placeholder", "placeholder"])
        self.assertEqual(row["cannot_see"], [["placeholder", "storage", "memory card"], ["placeholder", "storage.write", "bip85-73c5da0a-mnemonic-12-1.txt"]])
        self.assertEqual(row["blind"], [["placeholder", "storage", "memory card"], ["placeholder", "storage.write", "bip85-73c5da0a-mnemonic-12-1.txt"]])
        # who judges: a test of the tree, in Rust or a method of a file of unittest, named per call
        n = note(self.root)
        n["elsewhere"].update({"saved": [{"file": "e/test_card.py", "test": "test_the_file_is_read_back"}],
                               "storage": [{"file": "e/card.rs", "test": "the_seam_on_fat"}],
                               "storage.write": [{"file": "e/card.rs", "test": "the_seam_on_fat"}, {"file": "e/test_card.py", "test": "test_the_file_is_read_back"}]})
        save_note(self.root, n)
        ledger = ob.build(self.root)
        row = ledger["stories"]["s.1"]
        self.assertEqual(row["judged"], "elsewhere")
        self.assertEqual(row["judged_elsewhere"], {
            "memory card": ["e/card.rs#test:the_seam_on_fat"],
            "bip85-73c5da0a-mnemonic-12-1.txt": ["e/card.rs#test:the_seam_on_fat",
                                                "py#e::test_card::TheCard::test_the_file_is_read_back"],
            "bip85 mnemonic": ["py#e::test_card::TheCard::test_the_file_is_read_back"]})
        page = ob.render(ledger)
        self.assertIn("`memory card` is a placeholder; `bip85-73c5da0a-mnemonic-12-1.txt` is a placeholder; `bip85 mnemonic` is a recorded", page)
        self.assertIn("elsewhere, an example of its kind", page)
        # the page says how a line of the card is compared, and only where a story rests on one
        self.assertIn("A stand-in that went to the card is compared by no step", page)
        journal(self.root, (1, "placeholder", "wallet_address", "", "-"))  # a story with no line of the card
        self.assertNotIn("went to the card", ob.render(ob.build(self.root)))  # the page is what it was
        journal(self.root, (1, "recorded", "saved", "bip85 mnemonic", "-"), (1, "placeholder", "storage", "memory card", "-"),
                (1, "placeholder", "storage.write", "bip85-73c5da0a-mnemonic-12-1.txt", "-"))
        # one line without a judge is owed: the story is nowhere for it
        n["elsewhere"]["storage"] = []
        save_note(self.root, n)
        row = ob.build(self.root)["stories"]["s.1"]
        self.assertEqual((row["judged"], row["nowhere"]), ("nowhere", ["memory card"]))
        self.assertIn("**nowhere**", ob.render(ob.build(self.root)))
        # a judge is a test the file has: a method of a class of TestCase, with its self
        put(self.root, "e/test_card.py", "def test_the_file_is_read_back():\n    assert True\n")
        self.refused("no test method `test_the_file_is_read_back`")
        n["elsewhere"].update({"saved": [], "storage": [{"file": "e/test_card.py", "test": "no_such_test"}]})
        save_note(self.root, n)
        self.refused("no test method `no_such_test`")
        # the class is the journal's to give: a write that says itself genuine is not a line of the journal
        journal(self.root, (1, "genuine", "storage.write", "Default.json", "-"))
        self.refused("the journal has a kind this tool does not read: genuine")
        # and a call of the card this tool does not read is refused, not guessed
        journal(self.root, (1, "placeholder", "storage.read", "Default.json", "-"))
        self.refused("a stand-in this tool does not read: storage.read")

    def test_the_journal_is_recorded_from_what_the_crate_prints(self) -> None:
        fake = self.root / "fake-bin"
        put(self.root, "fake-bin/cargo", "#!/bin/sh\nprintf 'test result: ok.\\nstand-in\\ts.1\\t3\\tplaceholder\\twallet_address\\t\\n'\n")
        (fake / "cargo").chmod(0o755)
        old = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        os.environ["PATH"] = f"{fake}{os.pathsep}{old}"
        text = ob.record_journal(self.root)
        self.assertEqual(text.splitlines()[1:], ["story\tstep\tkind\tcall\twhat\trequest", "s.1\t3\tplaceholder\twallet_address\t\t-"])
        self.assertEqual(len(text.splitlines()[2].split("\t")), 6)
        put(self.root, "fake-bin/cargo", "#!/bin/sh\nprintf 'test result: ok.\\nstand-in\\ts.1\\t1\\tplaceholder\\twallet_address\\t\\n'\n")
        self.assertEqual(ob.record_journal(self.root).splitlines()[2], "s.1\t1\tplaceholder\twallet_address\t\tshowaddr")
        self.assertTrue(text.startswith("# recorded "))
        # a line of the card is recorded like any other: its kind is the crate's (never `genuine`)
        put(self.root, "fake-bin/cargo", "#!/bin/sh\nprintf 'test result: ok.\\nstand-in\\ts.1\\t1\\tplaceholder\\twallet_address\\t\\n"
                                        "stand-in\\ts.1\\t1\\tplaceholder\\tstorage.write\\tDefault.json\\nstand-in\\ts.1\\t1\\trecorded\\tsaved\\twallet descriptor\\n'\n")
        self.assertEqual([line.split("\t")[2:] for line in ob.record_journal(self.root).splitlines()[2:]],
                         [["placeholder", "wallet_address", "", "showaddr"], ["placeholder", "storage.write", "Default.json", "showaddr"],
                          ["recorded", "saved", "wallet descriptor", "showaddr"]])
        put(self.root, "fake-bin/cargo", "#!/bin/sh\nprintf 'test result: ok.\\nstand-in\\ts.1\\t1\\tplaceholder\\twallet_address\\t\\n'\n")
        self.assertEqual(ob.read_journal(self.root / "e/journal.tsv"), {"s.1": {("placeholder", "wallet_address", "")}})
        self.assertEqual(ob.journal_steps(self.root / "e/journal.tsv"), {"s.1": {("placeholder", "wallet_address", ""): [1]}})
        (fake / "cargo").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        with self.assertRaises(ob.Refused):
            ob.record_journal(self.root)
        (fake / "cargo").write_text("#!/bin/sh\necho 'test result: ok.'\n", encoding="utf-8")
        with self.assertRaises(ob.Refused):
            ob.record_journal(self.root)


class TheRepository(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ledger = ob.build()
        cls.page = ob.render(cls.ledger)
        cls.coverage = json.loads(subprocess.run([sys.executable, str(HERE / "coverage.py"), "--json"],
                                                 capture_output=True, text=True, check=True).stdout)

    def owed(self, category: str) -> list:
        return [e for e in self.ledger["obligations"] if e["category"] == category and e["status"] != "waived"]

    def test_what_status_prints_of_the_replay_is_what_the_ledger_says(self) -> None:
        beside, cov = self.ledger["beside"], self.coverage
        self.assertEqual(beside["transitions"]["status_fired"], cov["transitions_fired"])
        self.assertEqual(beside["transitions"]["total"], cov["transitions_total"])
        self.assertEqual(beside["states"]["status"], cov["states_seen"])
        self.assertEqual(beside["states"]["total"], cov["states_total"])
        self.assertEqual(beside["host_commands"]["status"], cov["host_commands_exercised"])
        self.assertEqual(beside["host_commands"]["total"], cov["host_commands_total"])

    def test_the_difference_is_explained_and_the_counts_follow(self) -> None:
        beside = self.ledger["beside"]
        self.assertEqual(len(self.owed("transition")), beside["transitions"]["keys"] - beside["transitions"]["status_fired"])
        self.assertEqual(len(self.owed("state")),
                         beside["states"]["total"] - beside["states"]["status"] + len(beside["states"]["only_status"]) - len(beside["states"]["only_ledger"]))
        self.assertEqual(len(self.owed("host-command")), len(beside["host_commands"]["never_ledger"]))
        self.assertEqual(len(beside["host_commands"]["never_status"]) - len(beside["host_commands"]["never_ledger"]),
                         len(beside["host_commands"]["by_prefix"]))
        self.assertEqual(beside["host_commands"]["by_prefix"], {"backup": "bip39:"})
        spec = load_spec()
        hardware = {key(t) for t in spec["transitions"] if hardware_transition(t, spec["states"])}
        with_peripheral = [e for e in self.owed("transition") if e.get("needs_peripheral")]
        self.assertEqual(len(with_peripheral), beside["transitions"]["never_and_peripheral"])
        self.assertEqual(len(hardware), beside["transitions"]["peripheral"])
        self.assertGreater(len(beside["states"]["only_status"]), 0)
        self.assertIn(beside["states"]["only_status"][0], self.page)

    def test_every_obligation_every_story_and_every_row_is_in_the_page(self) -> None:
        owed = [e for e in self.ledger["obligations"] if e["status"] != "waived"]
        self.assertEqual(len(owed), self.ledger["counts"]["not_waived"])
        self.assertEqual(sum(n["open"] + n["in_course"] for n in self.ledger["counts"]["by_category"].values()), len(owed))
        for e in self.ledger["obligations"]:
            self.assertIn(f"`{e['id']}`", self.page)
        for sid in self.ledger["stories"]:
            self.assertIn(f"`{sid}`", self.page)
        for name in self.ledger["port_map_rows"]:
            self.assertIn(f"`{name}`", self.page)
        self.assertEqual(self.ledger["counts"]["port_map"]["rows"], len(self.ledger["port_map_rows"]))

    def test_no_run_vouches_for_a_story_its_record_does_not_judge(self) -> None:
        latest: dict[str, dict] = {}
        for run in self.ledger["runs"]:
            if run["tier"] not in latest or run["date"] > latest[run["tier"]]["date"]:
                latest[run["tier"]] = run
        for run in self.ledger["runs"]:
            judged = len(run["passed"]) + len(run["skipped"]) + len(run["failed"]) + len(run["missing"])
            self.assertEqual(judged, sum(1 for sid, r in self.ledger["stories"].items() if r["suite"] in run["suites"]), run["id"])
            self.assertNotIn("outcome", run)
            if run is not latest[run["tier"]]:
                continue
            for k in run["passed"]:
                self.assertEqual(self.ledger["stories"][k]["tiers"][run["tier"]], "pass", run["id"])
                self.assertNotIn(run["tier"], self.ledger["stories"][k]["skipped_for"], run["id"])
            for k in run["skipped"]:
                self.assertEqual(self.ledger["stories"][k]["tiers"][run["tier"]], "skipped", run["id"])
                self.assertEqual(self.ledger["stories"][k]["skipped_for"].get(run["tier"]), run["skipped"][k], run["id"])
        for k in "BCD":
            vouched = set(latest[k]["passed"]) if k in latest else set()
            self.assertEqual(self.ledger["tiers"][k]["run"], latest[k]["id"] if k in latest else "none recorded", k)
            self.assertEqual(self.ledger["tiers"][k]["stories"].get("pass", 0), len(vouched), k)

    def test_no_generated_file_names_the_checkout(self) -> None:
        self.assertNotIn(str(ob.ROOT), self.page)
        self.assertNotIn(str(ob.ROOT), json.dumps(self.ledger))
        self.assertTrue(all(not e["evidence"] or all(not x.startswith("/") for x in e["evidence"]) for e in self.ledger["obligations"]))

    def test_the_real_wallet_s_measured_answer_is_on_every_row_a_probe_asked(self) -> None:
        owed = [e for e in self.ledger["obligations"] if e["category"] == "host-command"]
        carried = {e["command"]: [m["verdict"] for m in e["measured_with_the_real_wallet"]] for e in owed if "measured_with_the_real_wallet" in e}
        asked = {n.split(" ")[0] for p in self.ledger["simulator"]["probes"] if p["wallet"] == "real" for n in p["answers"]}
        self.assertEqual(set(carried), asked & {e["command"] for e in owed})
        self.assertEqual(carried.get("showaddr"), ["ok", "ok"])
        self.assertIn("`slip77` not judged", self.page)

    def test_the_page_says_of_the_stories_what_the_ledger_says(self) -> None:
        stands = {e["story"]: e for e in self.owed("stand-in")}
        said = re.search(r"(\d+) stories pass at tier A through a stand-in beyond the key fixture: (\d+) in the gate and (\d+) in the "
                         r"nightly suite\. (\d+) of them through a placeholder no expectation of theirs can see", self.page)
        self.assertIsNotNone(said)
        total, gate, nightly, blind = map(int, said.groups())
        self.assertEqual(total, len(stands))
        self.assertEqual((gate, nightly), (sum(self.ledger["stories"][sid]["tiers"]["A"] == "pass" for sid in stands),
                                           sum(self.ledger["stories"][sid]["tiers"]["A"] is None for sid in stands)))
        self.assertEqual(blind, sum(bool(e["blind"]) for e in stands.values()))
        for sid, e in stands.items():
            self.assertTrue(all(ob.LEVEL[lv] <= ob.LEVEL[sv] for lv, sv in zip(e["level"], e["seen"])), sid)
            if e["blind"]:
                self.assertNotIn(e["judged"], ("the story", "the story, a shape of it"), sid)
            if e["judged"] == "the story":
                self.assertGreaterEqual(min(ob.LEVEL[lv] for lv in e["level"]), 2, sid)
        # a flow the user left compares nothing of the answer the host is given; the review is compared by its title
        sign = self.ledger["port_map_rows"]["commands.sign"]
        self.assertEqual((sign["own_answer_compared_by"], sign["own_answer_compared_by_shape"]), (["host.sign_confirm"], ["host.sign_cancel"]))

    def test_the_committed_ledger_and_page_are_what_the_tree_gives(self) -> None:
        for path, text in ob.texts(self.ledger).items():
            self.assertEqual((ob.ROOT / path).read_text(encoding="utf-8"), text, path)


if __name__ == "__main__":
    unittest.main()
