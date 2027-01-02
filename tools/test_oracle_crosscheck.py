#!/usr/bin/env python3
"""The cross-check of live graphs against a catalogue (``tools/wallets/oracles/crosscheck.py``)
on a FAKE catalogue and FAKE graphs: no upstream, no oracle, nothing of leg 1's tree. What is
checked: the classes and their counts (exercised, reached-unverified, named, unreached,
live-only); the keys a state is matched by (the rows, an exact symbol, nothing); the evidence
file in the shape of ``tools/wallets/evidence.py`` (the verdicts in its vocabulary, every id in
the catalogue, what the template names kept); exit 2 on a catalogue or a graph of an unknown
shape, with a message that names what was missing.

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_crosscheck.py

It needs the interpreter of the repository and nothing else: it belongs in ``tools_tests`` of
``tools/gate.sh`` (alphabetically after ``tools/test_oracle_console.py``).
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "wallets" / "oracles"))
import crosscheck  # noqa: E402

FP = "0" * 16
LOGIN, PAGES = "src/pages/login.py", "src/pages/__init__.py"


def sym(path, qual, kind, line):
    return {"id": f"sym:{path}#{qual}", "kind": kind, "path": path, "qualname": qual, "line": line, "end": line + 2, "fingerprint": FP}


def ctl(view, slug, label, line, handler="dynamic:lambda"):
    return {"id": f"ctl:{view}:{slug}", "view": f"view:{view}", "label": label, "line": line, "handler": handler, "enabled": True,
            "menu": f"menu:{LOGIN}#{line}", "fingerprint": FP}


# three views (Login, Tools, Settings), two controls of Login, one capability, one transition
CATALOGUE = {
    "$comment": "fake", "schema": "wallet-catalogue/1", "wallet": "fake",
    "upstream": {"repository": "https://github.com/example/fake", "commit": "0" * 40, "tag": "v0", "sources": "src", "tree_digest": FP},
    "counts": {},
    "modules": [{"path": LOGIN, "lines": 9, "digest": FP}, {"path": PAGES, "lines": 9, "digest": FP}],
    "symbols": [sym(LOGIN, "Login", "class", 1), sym(LOGIN, "Login.load", "method", 2), sym(PAGES, "Page.run", "method", 4),
                sym(PAGES, "Menu.run_loop", "method", 6), sym("src/pages/tools.py", "Tools", "class", 1),
                sym("src/pages/tools.py", "Tools.menu", "method", 2), sym("src/pages/settings.py", "Settings", "class", 1)],
    "views": [
        {"id": "view:Login", "kind": "page", "symbol": f"sym:{LOGIN}#Login", "path": LOGIN, "controls": ["ctl:Login:load-mnemonic", "ctl:Login:new-mnemonic"]},
        {"id": "view:Tools", "kind": "page", "symbol": "sym:src/pages/tools.py#Tools", "path": "src/pages/tools.py", "controls": []},
        {"id": "view:Settings", "kind": "page", "symbol": "sym:src/pages/settings.py#Settings", "path": "src/pages/settings.py", "controls": []},
    ],
    "controls": [ctl("Login", "load-mnemonic", "Load Mnemonic", 5, handler=f"sym:{LOGIN}#Login.load"), ctl("Login", "new-mnemonic", "New Mnemonic", 5)],
    "transitions": [{"id": "tr:0000aaaa", "from": "view:Login", "action": "ctl:Login:load-mnemonic", "to": "view:Tools", "label": "Load Mnemonic",
                     "effect": "opens Tools", "conditions": [], "path": LOGIN, "lines": [5]}],
    "capabilities": [{"id": "cap:load-mnemonic", "label": "Load Mnemonic", "control": "ctl:Login:load-mnemonic", "view": "view:Login",
                      "menu_path": ["Load Mnemonic"], "line": 5}],
    "settings": [], "security": [], "strings": [],
}
TEMPLATE = {"schema": "wallet-catalogue/1", "kind": "evidence", "wallet": "fake", "upstream": {"commit": "0" * 40},
            "summary": {"views": {"total": 3, "exercised": 1, "named": 1, "unreached": 1}, "controls": {"total": 2, "exercised": 1, "named": 0, "unreached": 1}},
            "reach": {"view:Login": {"stories": ["p0_login"], "executors": ["a story"], "verdict": "exercised", "basis": ["pressed"]},
                      "view:Settings": {"stories": [], "executors": ["an inventory"], "verdict": "named", "basis": ["inventory"]}},
            "divergences": {"ledger": None, "total": 0}}


def state(sid, key, st, screen, symbol, buttons, depth, verified):
    """A state as explore.py records it (brief())."""
    return {"id": sid, "key": key, "depth": depth, "verified": verified,
            "obs": {"frontend": "fake", "screen": screen, "legacy_class": screen, "state": st, "title": "", "note": "focus=0", "message": "",
                    "labels": list(buttons), "buttons": list(buttons), "oracle": {"symbol": symbol, "widget": "Menu", "focus": 0, "draws": 3}}}


def write_graph(root: Path, name: str, states, edges):
    d = root / name
    d.mkdir()
    (d / "graph.json").write_text(json.dumps({"cmd": ["fake"], "setup": [], "keys": ["PRESS"], "states": states, "edges": edges,
                                               "drift": [], "summary": {"states": len(states)}}))
    with open(d / "journeys.jsonl", "w") as f:
        for s in states:
            f.write(json.dumps({"id": s["id"], "depth": s["depth"], "setup": [], "inputs": [{"cmd": "click", "text": "x"}] * s["depth"],
                                "keys": [], "verified": s["verified"], "title": "", "state": s["obs"]["state"], "symbol": s["obs"]["oracle"]["symbol"]}) + "\n")
    return d / "graph.json"


class Crosscheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "cat").mkdir()
        self.cat_path = self.root / "cat" / "fake.json"
        self.cat_path.write_text(json.dumps(CATALOGUE))
        self.tpl_path = self.root / "cat" / "evidence" / "fake.json"
        self.tpl_path.parent.mkdir()
        self.tpl_path.write_text(json.dumps(TEMPLATE))
        a0 = state("a0" * 8, '["login"]', "Page.run/Menu.run_loop", "Menu.run_loop", "pages.Page.run", ["Load Mnemonic", "New Mnemonic", "< Back"], 0, True)
        a1 = state("a1" * 8, '["tools"]', "Tools.menu/Menu.run_loop", "Menu.run_loop", "pages.tools.Tools.menu", ["Tools A", "< Back"], 1, False)
        a2 = state("a2" * 8, '["other"]', "Other.page/Menu.run_loop", "Menu.run_loop", "pages.other.Other.page", ["X", "< Back"], 1, True)
        edge = lambda to: {"from": "a0" * 8, "input": {"cmd": "click", "text": "x" if to == "a2" * 8 else "Load Mnemonic"}, "outcome": "ok", "to": to, "error": None}  # noqa: E731
        self.g1 = write_graph(self.root, "fake-one", [a0, a1, a2], [edge("a1" * 8), edge("a2" * 8)])
        b0 = state("b0" * 8, '["login"]', "Page.run/Menu.run_loop", "Menu.run_loop", "pages.Page.run", ["Load Mnemonic", "New Mnemonic", "< Back"], 2, False)
        self.g2 = write_graph(self.root, "fake-two", [b0], [])
        self.out = self.root / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *extra):
        argv = ["--wallet", "fake", "--catalogue", str(self.cat_path), "--out", str(self.out), "--executor", "the fake oracle", *extra]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(err):
            code = crosscheck.main(argv)
        return code, out.getvalue(), err.getvalue()

    def classes(self):
        return {k: {r["id"]: r["class"] for r in v} for k, v in json.loads((self.out / "crosscheck.json").read_text())["records"].items()}

    def test_classes_and_counts(self):
        code, out, _ = self.run_tool("--graph", str(self.g1), "--graph", str(self.g2), "--evidence-template", str(self.tpl_path))
        self.assertEqual(code, 0, out)
        counts = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(counts["states"], 3)                          # a0/b0 share a key: one state, two setups
        self.assertEqual(counts["verified_states"], 2)                 # the login state (verified in setup one) and the live-only one
        self.assertEqual(counts["match"], {"view": 0, "symbol": 1, "enclosing": 0, "class": 0, "labels": 1, "none": 1})
        self.assertEqual(counts["classes"], {"exercised": 4, "reached-unverified": 2, "named": 1, "unreached": 0})
        self.assertEqual(counts["live_only"], {"states": 1, "symbols": 0, "controls": 2, "transitions": 0})   # "Tools A", "X": rows no view has
        self.assertEqual(counts["per_kind"]["views"], {"total": 3, "exercised": 1, "reached-unverified": 1, "named": 1, "unreached": 0})
        c = self.classes()
        self.assertEqual(c["views"], {"view:Login": "exercised", "view:Tools": "reached-unverified", "view:Settings": "named"})
        self.assertEqual(c["controls"], {"ctl:Login:load-mnemonic": "exercised", "ctl:Login:new-mnemonic": "exercised"})
        self.assertEqual(c["capabilities"], {"cap:load-mnemonic": "exercised"})
        self.assertEqual(c["transitions"], {"tr:0000aaaa": "reached-unverified"})   # its destination was not verified
        res = json.loads((self.out / "crosscheck.json").read_text())
        login = next(r for r in res["records"]["views"] if r["id"] == "view:Login")
        self.assertEqual(login["match"], {"strength": "labels", "view_via": "labels", "symbol_via": "exact"})
        ctl = next(r for r in res["records"]["controls"] if r["id"] == "ctl:Login:load-mnemonic")
        self.assertEqual(ctl["basis"], ["offered", "pressed"])
        settings = next(r for r in res["records"]["views"] if r["id"] == "view:Settings")
        self.assertEqual(settings["named_by"]["verdict"], "named")
        self.assertEqual(res["summary"]["states"]["by_setup"], {"one": 3, "two": 1})
        self.assertTrue((self.out / "crosscheck.md").exists())

    def test_the_evidence_file_has_the_shape_of_leg_one(self):
        code, _, _ = self.run_tool("--graph", str(self.g1), "--evidence-template", str(self.tpl_path))
        self.assertEqual(code, 0)
        ev = json.loads((self.out / "evidence-fake.live.json").read_text())
        for key in ("$comment", "schema", "kind", "wallet", "upstream", "inputs", "corpus", "summary", "reach", "divergences"):
            self.assertIn(key, ev)
        self.assertEqual((ev["schema"], ev["kind"], ev["wallet"]), ("wallet-catalogue/1", "evidence", "fake"))
        self.assertEqual(ev["upstream"], {"commit": "0" * 40})
        ids = {r["id"] for k in ("views", "controls", "capabilities", "transitions") for r in CATALOGUE[k]}
        self.assertTrue(set(ev["reach"]) <= ids)
        self.assertTrue(all(r["verdict"] in ("exercised", "named", "unreached") for r in ev["reach"].values()))
        # the union: what the template reached stays, the live run is added
        login = ev["reach"]["view:Login"]
        self.assertEqual(login["verdict"], "exercised")
        self.assertEqual(login["executors"], ["a story", "the fake oracle"])
        self.assertEqual(login["stories"][:1], ["p0_login"])
        self.assertTrue(login["stories"][1].startswith("live:one:"))
        self.assertIn("live-verified", login["basis"])
        self.assertEqual(ev["reach"]["view:Tools"]["basis"][:2], ["live-reached", "live:shown"])
        self.assertEqual(ev["reach"]["view:Settings"]["verdict"], "named")
        self.assertEqual(ev["summary"]["views"], {"total": 3, "exercised": 2, "named": 1, "unreached": 0})
        self.assertEqual(ev["divergences"], {"ledger": None, "total": 0})
        self.assertEqual(ev["corpus"]["nodes"], 3)

    def test_without_a_template_nothing_is_named_and_no_evidence_file(self):
        code, out, _ = self.run_tool("--graph", str(self.g1), "--evidence-template", str(self.root / "cat" / "evidence" / "none.json"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.strip().splitlines()[-1])["classes"], {"exercised": 4, "reached-unverified": 2, "named": 0, "unreached": 1})
        self.assertFalse((self.out / "evidence-fake.live.json").exists())

    def test_an_unknown_catalogue_shape_exits_2_and_names_what_is_missing(self):
        (self.root / "cat" / "odd.json").write_text(json.dumps({"foo": 1, "views": "not a list"}))
        argv = ["--wallet", "fake", "--catalogue", str(self.root / "cat" / "odd.json"), "--out", str(self.out), "--graph", str(self.g1)]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = crosscheck.main(argv)
        self.assertEqual(code, 2)
        for word in ("views", "symbols", "controls", "wallet", "wallet-catalogue/1"):
            self.assertIn(word, err.getvalue())

    def test_a_catalogue_without_ids_is_read_by_its_keys(self):
        cat = json.loads(json.dumps(CATALOGUE))
        for coll in ("views", "controls", "transitions", "capabilities"):
            for r in cat[coll]:
                r.pop("id", None)
        cat["schema"] = "wallet-catalogue/2"
        for v in cat["views"]:
            v["name"] = v["symbol"].rsplit("#", 1)[-1]
        self.cat_path.write_text(json.dumps(cat))
        code, out, _ = self.run_tool("--graph", str(self.g1))
        self.assertEqual(code, 0, out)
        shape = json.loads((self.out / "crosscheck.json").read_text())["catalogue"]["shape"]
        self.assertIn("by its keys", shape["known"])

    def test_a_graph_of_another_shape_exits_2(self):
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"states": [{"id": "x"}], "edges": []}))
        code, _, err = self.run_tool("--graph", str(bad))
        self.assertEqual(code, 2)
        self.assertIn("not a graph of explore.py", err)


if __name__ == "__main__":
    unittest.main()
