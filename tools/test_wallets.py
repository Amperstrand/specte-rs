#!/usr/bin/env python3
"""Tests of the cross-wallet toolkit (tools/wallets): the catalogue (its schema, its ids, its validation,
its drift), the AST core (pytree), the rules the profiles share, the three profiles on the upstream trees,
the exploration engine on a device held in memory, the cards and the taps with the traces of the tree, and
the evidence join.

  .venv/bin/python tools/test_wallets.py
  .venv/bin/python -m unittest -v tools/test_wallets.py

The tests of the profiles build each wallet's catalogue from the tree this host keeps under
``~/.cache/specte-rs/upstreams/<wallet>`` (read only): they skip where a tree is not there and when
``WALLETS_UPSTREAMS=0``. Each catalogue is built twice, the builds in parallel processes; on an idle
host that is most of the half a minute the file takes.

Five tests state facts the first draft of the toolkit did not give (the docstring of each says where):
an option is read in the class that owns the method before any other, a story step carries its own
expectation, a handler a page inherits from a base is found, the pin in ``tools/krux/gen_stories.py``
is compared although a parenthesis follows it, and a default written as an f-string is read.
"""

from __future__ import annotations

import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "wallets"))

import catalogue  # noqa: E402
import engine  # noqa: E402
import inventory  # noqa: E402
import pytree  # noqa: E402
import run  # noqa: E402
import report  # noqa: E402
import taps  # noqa: E402
from engine import Action, Budget, Card, Explorer, Graph, Journey, Obs, Tap, TapError, norm_label  # noqa: E402
from profiles import common  # noqa: E402


def _by_file(name: str):
    """A module of tools/wallets, loaded by its file (not by name: ``tools/`` has a ``coverage.py``
    and a ``run.py`` of its own, and a test puts the tools on ``sys.path``)."""
    spec = importlib.util.spec_from_file_location(f"wallets_{name}", HERE / "wallets" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


coverage = _by_file("evidence")   # tools/wallets/evidence.py: the tree has a tools/coverage.py of its own
WALLETS = ("specter-diy", "seedsigner", "krux")


def upstream(wallet: str) -> Path:
    """The upstream tree of a wallet on this host; a skip where it is not read."""
    if os.environ.get("WALLETS_UPSTREAMS", "1") == "0":
        raise unittest.SkipTest("WALLETS_UPSTREAMS=0: the upstream trees are not read")
    try:
        return inventory.upstream_root(wallet)
    except inventory.UpstreamMissing as e:
        raise unittest.SkipTest(str(e)) from None


def _build(wallet: str) -> dict:
    """In a process of its own: the catalogue of a wallet from the tree this host keeps."""
    return inventory.build(wallet, inventory.upstream_root(wallet), catalogue.load_cards())


def built_twice(wallets: tuple[str, ...]) -> tuple[dict[str, dict], dict[str, dict]]:
    """The catalogue of each wallet, built twice, by wallet (the slowest wallet first). The builds run in
    parallel processes where a process can be forked: one build of a tree is 7 to 12 s on an idle host."""
    jobs = [*wallets, *wallets]
    try:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
        with ProcessPoolExecutor(max_workers=min(len(jobs), 6, cpus), mp_context=multiprocessing.get_context("fork")) as pool:
            builds = list(pool.map(_build, jobs))
    except (OSError, ValueError):    # no process can be forked here: the same builds, one after the other
        builds = [_build(wallet) for wallet in jobs]
    n = len(wallets)
    return dict(zip(wallets, builds[:n])), dict(zip(wallets, builds[n:]))


def line_of(text: str, snippet: str) -> int:
    at = text.index(snippet)
    return text[:at].count("\n") + 1


def expr(text: str) -> ast.AST:
    return ast.parse(text, mode="eval").body


def constant(node: ast.AST, value) -> ast.Constant:
    """The first constant of a tree that holds ``value``."""
    return next(n for n in ast.walk(node) if isinstance(n, ast.Constant) and n.value == value)


DEMO_CARD = {"repository": "https://github.com/example/demo", "commit": "a" * 40, "tag": None, "license": "MIT",
             "language": "Python", "ui_toolkit": "none", "inputs": ["touch"], "display": "128x64", "host_links": [], "sources": "src"}


def demo_cards(**card) -> dict:
    """The cards file of one wallet ``demo``, as ``validate_cards`` wants it."""
    return {"schema": catalogue.CARDS_SCHEMA, "wallets": {"demo": {**DEMO_CARD, "profile": "demo", "pin_named_in": ["docs/demo.md"], **card}}}


def demo_catalogue() -> dict:
    """A well-formed catalogue by hand: one module, symbol, view, control, transition, capability, setting,
    security record and strings group."""
    cat = catalogue.new_catalogue("demo", DEMO_CARD, "made by hand in tools/test_wallets.py")
    cat["modules"] = [{"path": "src/pages.py", "lines": 9, "digest": "0" * 16}]
    cat["symbols"] = [{"id": "sym:src/pages.py#Home", "kind": "class", "path": "src/pages.py", "qualname": "Home", "line": 1, "end": 8,
                       "fingerprint": "1" * 16, "args": [], "bases": ["Page"], "doc": "", "calls": []}]
    cat["views"] = [{"id": "view:Home", "kind": "page", "symbol": "sym:src/pages.py#Home", "path": "src/pages.py", "line": 1, "end": 8,
                     "fingerprint": "1" * 16, "bases": ["Page"], "doc": "", "titles": [], "entry_points": ["run"],
                     "controls": ["ctl:Home:refresh"]}]
    cat["controls"] = [{"id": "ctl:Home:refresh", "view": "view:Home", "label": "Refresh", "line": 3, "handler": None, "enabled": True,
                        "fingerprint": "2" * 16}]
    cat["transitions"] = [{"id": catalogue.tr_id("src/pages.py", "view:Home", "ctl:Home:refresh", "stay"), "from": "view:Home",
                           "action": "ctl:Home:refresh", "to": "stay", "label": "Refresh", "effect": "returns MENU_CONTINUE",
                           "conditions": [], "path": "src/pages.py", "lines": [3]}]
    cat["capabilities"] = [{"id": catalogue.cap_id(["Refresh"]), "label": "Refresh", "control": "ctl:Home:refresh", "view": "view:Home",
                            "menu_path": ["Refresh"], "line": 3}]
    cat["settings"] = [{"id": "set:theme", "namespace": "Settings", "name": "theme", "path": "src/pages.py", "line": 4, "default": "dark",
                        "choices": [], "fingerprint": "3" * 16}]
    cat["security"] = [{"id": catalogue.sec_id("src/pages.py", 2, "pin"), "kind": "pin", "rule": "pin-named", "path": "src/pages.py",
                        "line": 2, "symbol": "sym:src/pages.py#Home", "texts": [], "status": "candidate", "fingerprint": "4" * 16}]
    cat["strings"] = [{"path": "src/pages.py", "strings": [[3, "button", "Refresh"], [5, "title", "Home"]]}]
    catalogue.recount(cat)
    return cat


class FakeTap(Tap):
    """A device in memory: the buttons each of its screens shows, where a click leads, the labels it
    refuses and those it dies on. It boots showing a PIN screen, then its resting screen; a click that the
    screen does not offer is refused."""

    wallet = "fake"

    def __init__(self, screens: dict[str, list[str]], moves: dict[tuple[str, str], str], refused=(), dies_on=(), looks=None, blind=False):
        self.screens, self.moves, self.looks = screens, moves, looks or {}
        self.refused, self.dies_on, self.blind = set(refused), set(dies_on), blind
        self.current: str | None = None
        self.boot_observations: list[Obs] = []
        self.acts: list[Action] = []       # every action played, the refused ones too

    def show(self, screen: str) -> Obs:
        fields = {"screen": screen, "title": screen, "buttons": [{"text": t} for t in self.screens[screen]]}
        fields.update(self.looks.get(screen, {}))
        return Obs(raw={"screen": screen}, **fields)

    @property
    def alive(self) -> bool:
        return self.current is not None

    def reset(self, setup: str | None = None) -> Obs:
        self.current = "A"
        self.boot_observations = [self.show("PIN"), self.show("A")]
        return self.boot_observations[-1]

    def act(self, action: Action) -> Obs:
        self.acts.append(action)
        if self.current is None:
            raise TapError("the device is off")
        here, label = self.current, action.label
        if label in self.dies_on:
            self.current = None
            raise TapError(f"the device died on {label}")
        if label in self.refused:
            raise TapError(f"refused: {label}")
        if (here, label) not in self.moves:
            raise TapError(f"no {label} on {here}")
        self.current = self.moves[(here, label)]
        return self.show(self.current)

    def observe(self) -> Obs | None:
        if self.blind or self.current is None:
            return None
        return self.show(self.current)


# the device of the tests of the engine: A is the resting screen; Lock lands on the PIN screen of the boot;
# Bad is refused; Back returns to the screen above
SCREENS = {"A": ["B", "C", "Lock"], "B": ["Back", "D"], "C": ["Back", "Bad"], "D": ["Back"], "PIN": []}
MOVES = {("A", "B"): "B", ("A", "C"): "C", ("A", "Lock"): "PIN", ("B", "Back"): "A", ("B", "D"): "D", ("C", "Back"): "A",
         ("D", "Back"): "B"}


def the_device(**kw) -> FakeTap:
    kw.setdefault("refused", ("Bad",))
    return FakeTap(SCREENS, MOVES, **kw)


# --------------------------------------------------------------------------- catalogue
class TheIds(unittest.TestCase):
    def test_slug(self) -> None:
        self.assertEqual(catalogue.slug("Backup Mnemonic"), "backup-mnemonic")
        self.assertEqual(catalogue.slug("  Calc 12th/24th word!!  "), "calc-12th-24th-word")
        self.assertEqual(catalogue.slug("< Back"), "back")
        self.assertEqual(catalogue.slug("Mnemonic XOR"), "mnemonic-xor")
        self.assertEqual(catalogue.slug("Über seed"), "ber-seed", "nothing but ASCII letters and digits is kept")
        self.assertEqual((catalogue.slug(""), catalogue.slug("--")), ("x", "x"))

    def test_the_id_of_a_record_of_each_collection(self) -> None:
        self.assertEqual(catalogue.sym_id("src/a.py", "App.menu"), "sym:src/a.py#App.menu")
        self.assertEqual(catalogue.view_id("Home"), "view:Home")
        self.assertEqual(catalogue.ctl_id("view:Home", "Backup Mnemonic"), "ctl:Home:backup-mnemonic")
        self.assertEqual(catalogue.ctl_id("Home", "Sign"), "ctl:Home:sign", "a view named without its prefix")
        self.assertEqual(catalogue.ctl_id("view:Home", "Sign", 1), "ctl:Home:sign", "the first of a name carries no suffix")
        self.assertEqual(catalogue.ctl_id("view:Home", "Sign", 2), "ctl:Home:sign#2")
        self.assertEqual(catalogue.cap_id(["Home", "Extended Public Key"]), "cap:home/extended-public-key")
        self.assertEqual(catalogue.sec_id("src/krux/pages/login.py", 12, "pin"), "sec:src-krux-pages-login.py#12:pin")

    def test_a_transition_id_survives_a_shift_of_lines(self) -> None:
        """``tr_id`` hashes the file, the two views and the action; the lines are kept apart from it, in ``lines``."""
        one = catalogue.tr_id("src/a.py", "view:Home", "ctl:Home:go", "view:Sub")
        self.assertRegex(one, r"^tr:[0-9a-f]{8}$")
        self.assertEqual(one, "tr:" + hashlib.sha256(b"src/a.py|view:Home|ctl:Home:go|view:Sub").hexdigest()[:8])
        self.assertNotEqual(one, catalogue.tr_id("src/a.py", "view:Home", "ctl:Home:go", "view:Other"))
        self.assertNotEqual(one, catalogue.tr_id("src/b.py", "view:Home", "ctl:Home:go", "view:Sub"))
        filed = demo_catalogue()["transitions"][0]
        moved = {**filed, "lines": [3, 17, 40]}
        self.assertEqual(catalogue.tr_id(moved["path"], moved["from"], moved["action"], moved["to"]), filed["id"])
        self.assertEqual(catalogue.content_hash(moved), catalogue.content_hash(filed), "and a record that moved is the same record")


class TheCards(unittest.TestCase):
    def test_the_cards_of_the_tree_validate(self) -> None:
        cards = catalogue.load_cards()
        self.assertEqual(list(cards["wallets"]), list(WALLETS))
        self.assertEqual(catalogue.validate_cards(cards), [])
        self.assertEqual({w: c["profile"] for w, c in cards["wallets"].items()}, {"specter-diy": "specter", "seedsigner": "seedsigner", "krux": "krux"})
        self.assertEqual(catalogue.validate_cards({"schema": catalogue.CARDS_SCHEMA, "wallets": {}}), ["cards: no wallets"])

    def test_a_card_with_a_bad_commit_is_reported_and_not_loaded(self) -> None:
        cards = copy.deepcopy(catalogue.load_cards())
        cards["wallets"]["krux"]["commit"] = "659df8d"
        self.assertEqual(catalogue.validate_cards(cards), ["cards: krux: commit is not a 40-hex sha"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wallets.json"
            path.write_text(json.dumps(cards), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                catalogue.load_cards(path)
            self.assertEqual(str(caught.exception), "the cards file does not validate: cards: krux: commit is not a 40-hex sha")
        self.assertEqual(catalogue.load_cards(), catalogue.load_cards(catalogue.CARDS_FILE))

    def test_what_else_the_cards_are_held_to(self) -> None:
        bad = copy.deepcopy(catalogue.load_cards())
        bad["schema"] = "wallet-cards/2"
        del bad["wallets"]["seedsigner"]["license"]
        bad["wallets"]["krux"]["repository"] = "git@github.com:selfcustody/krux.git"
        bad["wallets"]["Specter"] = {**bad["wallets"]["specter-diy"], "pin_named_in": []}
        self.assertEqual(catalogue.validate_cards(bad), [
            "cards: schema is 'wallet-cards/2', not 'wallet-cards/1'",
            "cards: seedsigner has no license",
            "cards: krux: repository is not an https github url",
            "cards: 'Specter' is not a wallet id",
            "cards: two wallets share the profile specter",
            "cards: Specter: no place names its pin",
        ])


class ANewCatalogue(unittest.TestCase):
    def test_the_envelope_before_the_profile_fills_it(self) -> None:
        cat = catalogue.new_catalogue("demo", DEMO_CARD, "why")
        self.assertEqual(list(cat), ["$comment", "schema", "wallet", "upstream", "counts", *catalogue.COLLECTIONS])
        self.assertEqual((cat["$comment"], cat["schema"], cat["wallet"]), ("why", catalogue.SCHEMA, "demo"))
        self.assertEqual(cat["upstream"], {k: DEMO_CARD[k] for k in ("repository", "commit", "tag", "license", "language", "ui_toolkit",
                                                                      "inputs", "display", "host_links", "sources")})
        self.assertEqual(catalogue.recount(cat), {name: 0 for name in catalogue.COUNTED})
        cat["views"] += [{"id": "view:Home"}, {"id": "view:Sub"}]
        cat["strings"] = [{"path": "src/a.py", "strings": [[1, "title", "A"], [2, "message", "B"]]}, {"path": "src/b.py", "strings": []}]
        cat["notes"] = ["not a collection that is counted"]
        self.assertEqual(catalogue.recount(cat), {"modules": 0, "symbols": 0, "views": 2, "controls": 0, "transitions": 0, "capabilities": 0,
                                                  "settings": 0, "security": 0, "strings": 2})
        self.assertEqual(catalogue.count_strings(demo_catalogue()), 2)


class TheValidation(unittest.TestCase):
    """``validate`` reports by stages: a count or an id that is wrong is said before a record is checked against
    another, so each test changes one thing and, where that is not the point, counts the records again."""

    def problems(self, change) -> list[str]:
        cat = demo_catalogue()
        change(cat)
        catalogue.recount(cat)
        return catalogue.validate(cat, demo_cards())

    def test_a_well_formed_catalogue_has_nothing_wrong(self) -> None:
        self.assertEqual(catalogue.validate(demo_catalogue(), demo_cards()), [])
        self.assertEqual(catalogue.validate(demo_catalogue()), [], "the cards are optional")

    def test_a_bad_schema(self) -> None:
        self.assertEqual(self.problems(lambda c: c.__setitem__("schema", "wallet-catalogue/2")),
                         ["schema is 'wallet-catalogue/2', not 'wallet-catalogue/1'"])

    def test_a_count_that_disagrees_with_the_records(self) -> None:
        cat = demo_catalogue()
        cat["counts"].update(views=2, strings=0)
        cat["controls"].append(copy.deepcopy(cat["controls"][0]))
        self.assertEqual(catalogue.validate(cat, demo_cards()), [
            "counts.views says 2, the file has 1", "counts.controls says 1, the file has 2", "counts.strings says 0, the file has 2",
            "controls: id ctl:Home:refresh appears 2 times"])
        cat = demo_catalogue()
        cat["counts"] = {}
        self.assertEqual(len(catalogue.validate(cat, demo_cards())), len(catalogue.COUNTED))
        cat = demo_catalogue()
        del cat["strings"]
        self.assertEqual(catalogue.validate(cat, demo_cards()), ["collection strings is missing"])

    def test_a_duplicate_id(self) -> None:
        self.assertEqual(self.problems(lambda c: c["controls"].append(copy.deepcopy(c["controls"][0]))),
                         ["controls: id ctl:Home:refresh appears 2 times"])
        self.assertEqual(self.problems(lambda c: c["views"].append({"id": "ctl:Home:refresh"})),
                         ["views: a record has no id of its own ('ctl:Home:refresh')"])

    def test_a_control_whose_view_does_not_exist(self) -> None:
        self.assertEqual(self.problems(lambda c: c["controls"][0].__setitem__("view", "view:Nowhere")),
                         ["ctl:Home:refresh: view view:Nowhere does not exist"])
        self.assertEqual(self.problems(lambda c: c["controls"][0].__setitem__("handler", "sym:src/pages.py#Nope")),
                         ["ctl:Home:refresh: handler sym:src/pages.py#Nope does not exist"])
        self.assertEqual(self.problems(lambda c: c["controls"][0].__setitem__("label", 7)), ["ctl:Home:refresh: label is not a string"])
        self.assertEqual(self.problems(lambda c: c["controls"][0].__setitem__("fingerprint", "nothex")), ["ctl:Home:refresh: fingerprint is not 16 hex"])
        self.assertEqual(self.problems(lambda c: c["views"][0].__setitem__("symbol", "sym:src/pages.py#Nope")),
                         ["view:Home: symbol sym:src/pages.py#Nope does not exist"])
        self.assertEqual(self.problems(lambda c: c["controls"][0].__setitem__("handler", "dynamic:lambda")), [],
                         "a handler the AST could not follow says so")

    def test_a_transition_to_an_unknown_target(self) -> None:
        tid = demo_catalogue()["transitions"][0]["id"]
        self.assertEqual(self.problems(lambda c: c["transitions"][0].__setitem__("to", "view:Nowhere")),
                         [f"{tid}: to 'view:Nowhere' is neither a view nor a special target"])
        self.assertEqual(self.problems(lambda c: c["transitions"][0].__setitem__("from", "view:Nowhere")),
                         [f"{tid}: from view:Nowhere is neither a view nor boot"])
        self.assertEqual(self.problems(lambda c: c["transitions"][0].__setitem__("action", "ctl:Home:nope")),
                         [f"{tid}: action ctl:Home:nope does not exist"])
        self.assertEqual(self.problems(lambda c: c["transitions"][0].__setitem__("action", "")), [f"{tid}: action is empty"])
        self.assertEqual(self.problems(lambda c: c["transitions"][0].update({"from": "boot", "action": "start", "to": "back"})), [],
                         "boot is a source, back a target, and an action may be no control")

    def test_a_capability_whose_id_is_not_that_of_its_menu_path(self) -> None:
        self.assertEqual(self.problems(lambda c: c["capabilities"][0].__setitem__("menu_path", ["Home", "Refresh"])),
                         ["cap:refresh: its id is not the id of its menu_path"])
        self.assertEqual(self.problems(lambda c: c["capabilities"][0].__setitem__("control", "ctl:Home:nope")),
                         ["cap:refresh: control ctl:Home:nope does not exist"])
        self.assertEqual(self.problems(lambda c: c["capabilities"][0].__setitem__("menu_path", "Refresh")),
                         ["cap:refresh: menu_path is not a list of labels"])

    def test_a_security_record_that_is_not_a_candidate(self) -> None:
        self.assertEqual(self.problems(lambda c: c["security"][0].__setitem__("status", "reviewed")),
                         ["sec:src-pages.py#2:pin: status is 'reviewed'; an inventory writes 'candidate' only"])
        self.assertEqual(self.problems(lambda c: c["security"][0].__setitem__("rule", "")), ["sec:src-pages.py#2:pin: no rule named"])

    def test_malformed_strings(self) -> None:
        self.assertEqual(self.problems(lambda c: c["strings"].append({"path": 3, "strings": "x"})),
                         ["strings: a malformed group {'path': 3, 'strings': 'x'}"])
        self.assertEqual(self.problems(lambda c: c["strings"][0]["strings"].append([3, "title"])), ["strings: a malformed row [3, 'title']"])

    def test_the_pin_is_checked_against_the_card(self) -> None:
        cat = demo_catalogue()
        self.assertEqual(catalogue.validate(cat, demo_cards(commit="b" * 40)),
                         [f"upstream pin drift: the catalogue names {'a' * 40}, the card {'b' * 40}"])
        self.assertEqual(catalogue.validate(cat, demo_cards(tag="v2", license="GPL")),
                         ["upstream.tag is None, the card says 'v2'", "upstream.license is 'MIT', the card says 'GPL'"])
        self.assertEqual(catalogue.validate(cat, {"wallets": {}}), ["wallet 'demo' has no card"])


class TheDrift(unittest.TestCase):
    def test_added_removed_and_changed_by_content(self) -> None:
        old = demo_catalogue()
        new = copy.deepcopy(old)
        new["controls"].append({"id": "ctl:Home:go", "view": "view:Home", "label": "Go", "line": 5, "handler": None, "enabled": True, "fingerprint": "5" * 16})
        del new["settings"][0]
        new["views"][0]["titles"] = ["Home page"]
        new["security"][0]["texts"].append("Never type your seed")
        d = catalogue.diff(old, new)
        self.assertEqual(set(d), {"symbols", "views", "controls", "transitions", "capabilities", "settings", "security"}, "the modules and the strings are not diffed")
        self.assertFalse(catalogue.diff_is_empty(d))
        self.assertEqual({name: part for name, part in d.items() if not catalogue.diff_is_empty({name: part})}, {
            "views": {"added": [], "removed": [], "changed": ["view:Home"]},
            "controls": {"added": ["ctl:Home:go"], "removed": [], "changed": []},
            "settings": {"added": [], "removed": ["set:theme"], "changed": []},
            "security": {"added": [], "removed": [], "changed": ["sec:src-pages.py#2:pin"]},
        })

    def test_a_record_that_only_moved_is_not_changed(self) -> None:
        old = demo_catalogue()
        new = copy.deepcopy(old)
        for name in ("symbols", "views", "controls", "capabilities", "settings", "security"):
            for rec in new[name]:
                rec["line"] += 7
        new["views"][0]["end"] += 7
        new["transitions"][0]["lines"] = [3, 99]
        new["strings"][0]["strings"][0][0] = 99
        self.assertTrue(catalogue.diff_is_empty(catalogue.diff(old, new)))
        self.assertNotEqual(old["views"][0]["line"], new["views"][0]["line"])
        new["controls"][0]["label_alternatives"] = ["Reload"]
        self.assertEqual(catalogue.diff(old, new)["controls"], {"added": [], "removed": [], "changed": ["ctl:Home:refresh"]})

    def test_the_hash_of_a_record_does_not_depend_on_the_order_of_its_keys(self) -> None:
        rec = demo_catalogue()["controls"][0]
        self.assertRegex(catalogue.content_hash(rec), r"^[0-9a-f]{16}$")
        self.assertEqual(catalogue.content_hash(dict(reversed(list(rec.items())))), catalogue.content_hash(rec))


class TheFile(unittest.TestCase):
    def test_one_record_on_one_line_and_the_file_reads_back(self) -> None:
        text = catalogue.dumps(demo_catalogue())
        self.assertTrue(text.startswith("{\n") and text.endswith("\n"))
        self.assertEqual([line for line in text.split("\n") if line.startswith('  {"id": "ctl:')],
                         ['  {"id": "ctl:Home:refresh", "view": "view:Home", "label": "Refresh", "line": 3, "handler": null, "enabled": true, '
                          '"fingerprint": "2222222222222222"}'])
        self.assertEqual(json.loads(text), demo_catalogue())

    def test_the_committed_files_are_in_that_form(self) -> None:
        for wallet in WALLETS:
            text = catalogue.catalogue_path(wallet).read_text(encoding="utf-8")
            data = json.loads(text)
            self.assertEqual(catalogue.dumps(data), text, wallet)
            self.assertEqual([line for line in text.split("\n") if line.startswith('  {"path": "') and '"strings": [' in line],
                             ["  " + json.dumps(g, ensure_ascii=False) + ("," if i < len(data["strings"]) - 1 else "")
                              for i, g in enumerate(data["strings"])], wallet)

    def test_dump_writes_where_it_is_told(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "demo.json"
            catalogue.dump(path, demo_catalogue())
            self.assertEqual(path.read_text(encoding="utf-8"), catalogue.dumps(demo_catalogue()))


class ThePins(unittest.TestCase):
    def test_every_place_in_the_tree_names_the_pin_of_its_wallet(self) -> None:
        cards = catalogue.load_cards()
        self.assertEqual(catalogue.check_pins(cards), [])
        named = catalogue.pins_named_elsewhere()
        self.assertEqual(sorted(named), sorted(WALLETS))
        for wallet, places in named.items():
            self.assertEqual({c for _, c in places}, {cards["wallets"][wallet]["commit"]}, wallet)
        self.assertEqual([where for where, _ in named["specter-diy"]], ["spec/legacy/inventory.json:legacy_commit"])
        self.assertEqual([where for where, _ in named["seedsigner"]], ["docs/seedsigner.md (first 40-hex)"])
        self.assertEqual(named["krux"], [("tools/krux/gen_stories.py:UPSTREAM", cards["wallets"]["krux"]["commit"]),
                                         ("docs/krux-inventory.json:upstream", cards["wallets"]["krux"]["commit"]),
                                         ("docs/krux.md (first 40-hex)", cards["wallets"]["krux"]["commit"])])

    def test_the_pin_that_generates_the_stories_of_krux_is_compared(self) -> None:
        """Fails on the tree as it is. ``tools/krux/gen_stories.py:37`` says ``UPSTREAM = "selfcustody/krux
        v26.11.0 (659df8d3…)"`` and the card names that line as a place of the pin, but the reader wants the
        40 hex right before the closing quote (catalogue.py:327): the place is never read, and a pin that
        drifts there passes ``check --pins``."""
        krux = catalogue.load_cards()["wallets"]["krux"]["commit"]
        self.assertIn(("tools/krux/gen_stories.py:UPSTREAM", krux), catalogue.pins_named_elsewhere()["krux"])

    def test_a_tree_that_names_a_pin_elsewhere(self) -> None:
        cards = catalogue.load_cards()
        specter, krux = cards["wallets"]["specter-diy"]["commit"], cards["wallets"]["krux"]["commit"]
        one = {"wallets": {"specter-diy": cards["wallets"]["specter-diy"]}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(catalogue.check_pins(one, root), ["specter-diy: no other place in the tree names its pin"])
            (root / "spec" / "legacy").mkdir(parents=True)
            inv = root / "spec" / "legacy" / "inventory.json"
            inv.write_text(json.dumps({"legacy_commit": specter}), encoding="utf-8")
            self.assertEqual(catalogue.check_pins(one, root), [], "the pin the inventory names is the card's")
            inv.write_text(json.dumps({"legacy_commit": "0" * 40}), encoding="utf-8")
            self.assertEqual(catalogue.check_pins(one, root),
                             [f"specter-diy: spec/legacy/inventory.json:legacy_commit names {'0' * 40}, the card {specter}"])
            # the three places of Krux and the page of SeedSigner
            (root / "tools" / "krux").mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "tools" / "krux" / "gen_stories.py").write_text(f'UPSTREAM = "selfcustody/krux {krux}"\n', encoding="utf-8")   # the 40 hex ends the string: the one form the reader takes
            (root / "docs" / "krux-inventory.json").write_text(json.dumps({"upstream": "https://github.com/selfcustody/krux/tree/" + krux}), encoding="utf-8")
            (root / "docs" / "krux.md").write_text(f"# Krux\n\nRead at `{krux}`.\n", encoding="utf-8")
            (root / "docs" / "seedsigner.md").write_text("# SeedSigner\n\nNo pin in this page.\n", encoding="utf-8")
            self.assertEqual(catalogue.pins_named_elsewhere(root)["krux"],
                             [("tools/krux/gen_stories.py:UPSTREAM", krux), ("docs/krux-inventory.json:upstream", krux), ("docs/krux.md (first 40-hex)", krux)])
            self.assertEqual(catalogue.check_pins(cards, root), [
                f"specter-diy: spec/legacy/inventory.json:legacy_commit names {'0' * 40}, the card {specter}",
                "seedsigner: no other place in the tree names its pin"])
            inv.write_text(json.dumps({"legacy_commit": specter}), encoding="utf-8")
            self.assertEqual(catalogue.check_pins(cards, root), ["seedsigner: no other place in the tree names its pin"])


# --------------------------------------------------------------------------- pytree
MODULE = '''"""A module of the tests."""

LIMIT = 3
GREETING = "Hello"
MODES = ["fast", "slow"]
PAIR = ("a", "b")
NOT_LITERAL = make("x")
NEGATIVE = -1


def loose(flag):
    """Loose words of a function."""
    text = "Not shown"

    def inner():
        pass
    return text


class Theme:
    NAME = "dark"
    LEVEL = 1
    OTHER = 2
    dpi: int = 96

    def __init__(self):
        self.x = 1

    @property
    def value(self):
        """The value."""
        return 1

    @value.setter
    def value(self, v):
        pass

    def show(self, title="Home"):
        items = [title]
        items += ["More"]
        self.parts = items
        return Menu(self, items)
'''

CALLS = ast.parse("""
self.gui.menu(buttons=[('Go', self.go)], title=t('Pick one'), note=note)
self.gui.error("Boom!", popup=True)
alert("Failed!")
x = "Loose"


class C(metaclass="M"):
    pass
""")


class TheLiteral(unittest.TestCase):
    def read(self, text: str, **kw):
        return pytree.literal(expr(text), **kw)

    def test_what_is_read_without_running_it(self) -> None:
        self.assertEqual(self.read("'x'"), "x")
        self.assertEqual(self.read("7"), 7)
        self.assertIs(self.read("None"), None)
        self.assertIs(self.read("False"), False)
        self.assertEqual(self.read("t('Pick one')"), "Pick one")
        self.assertEqual(self.read("_('Pick one')"), "Pick one")
        self.assertEqual(self.read("translate('Pick one')"), "Pick one")
        self.assertEqual(self.read("[1, 'a', True]"), [1, "a", True])
        self.assertEqual(self.read("('a', 'b')"), ("a", "b"))
        self.assertEqual(self.read("[]"), [])
        self.assertEqual(self.read("{1, 2}"), [1, 2], "a set is read as its items")
        self.assertEqual(self.read("f'plain'"), "plain")
        self.assertEqual(self.read("t(Theme.NAME)", constants={"Theme.NAME": "dark"}), "dark", "a translation of a constant")

    def test_an_addition_of_what_is_read(self) -> None:
        self.assertEqual(self.read("'a' + 'b'"), "ab")
        self.assertEqual(self.read("1 + 2"), 3)
        self.assertEqual(self.read("[1] + [2]"), [1, 2])
        self.assertEqual(self.read("'a' + 1"), pytree.UNRESOLVED)
        self.assertEqual(self.read("'a' + unknown"), pytree.UNRESOLVED)
        self.assertEqual(self.read("LIMIT + 1", scope={"LIMIT": ast.Constant(value=3)}), 4)

    def test_a_name_of_the_scope(self) -> None:
        self.assertEqual(pytree.literal(expr("items"), scope={"items": expr("[1, 2]")}), [1, 2])
        self.assertEqual(pytree.literal(expr("a"), scope={"a": expr("b"), "b": ast.Constant(value="v")}), "v", "a name bound to a name")
        self.assertIs(pytree.literal(expr("items"), scope={}), pytree.UNRESOLVED)
        self.assertIs(pytree.literal(expr("items")), pytree.UNRESOLVED, "no scope: no names")
        loop = ast.Name(id="loop", ctx=ast.Load())
        self.assertIs(pytree.literal(expr("loop"), scope={"loop": loop}), pytree.UNRESOLVED, "a scope that refers to itself ends; it does not loop")
        self.assertIs(pytree.literal(ast.Constant(value="x"), depth=7), pytree.UNRESOLVED, "seven levels deep nothing more is read")

    def test_a_constant_of_a_module(self) -> None:
        constants = {"Theme.NAME": "dark", "cfg.LIMIT": 3}
        self.assertEqual(pytree.literal(expr("Theme.NAME"), constants=constants), "dark")
        self.assertEqual(pytree.literal(expr("cfg.LIMIT"), constants=constants), 3)
        self.assertIs(pytree.literal(expr("Theme.NAME")), pytree.UNRESOLVED, "no constants: no attribute is read")
        self.assertIs(pytree.literal(expr("Theme.OTHER"), constants=constants), pytree.UNRESOLVED)

    def test_what_is_not_read(self) -> None:
        for text in ("make('x')", "'x'.format(1)", "obj.format(1)", "t('a', 'b')", "t('a', lang='en')", "{'a': 1}", "MENU[0]", "'a' if x else 'b'", "x > 1"):
            self.assertIs(self.read(text), pytree.UNRESOLVED, text)
        self.assertIs(pytree.literal(expr("_('x')"), translators=("t",)), pytree.UNRESOLVED, "the translators are the wallet's")
        self.assertIs(pytree.literal(expr("[1, make('x')]")), pytree.UNRESOLVED, "a list is read whole or not at all")
        self.assertIs(pytree.literal(None), pytree.UNRESOLVED)

    def test_an_f_string_whose_fields_are_literals_is_read(self) -> None:
        """Fails on the tree as it is: ``literal`` hands each ``FormattedValue`` of a joined string to itself
        (pytree.py:189) and no branch reads one, so an f-string with a field is UNRESOLVED, however simple."""
        self.assertEqual(self.read("f'Hello {name}!'", scope={"name": ast.Constant(value="Ada")}), "Hello Ada!")
        self.assertEqual(self.read("f'{1}'"), "1")


class TheAssignmentsAndConstants(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = pytree.Module("src/demo.py", MODULE, ast.parse(MODULE))
        pytree.symbols_of(self.mod)        # it keeps the node of each symbol on the module

    def node(self, qualname: str) -> ast.AST:
        return self.mod.nodes[catalogue.sym_id("src/demo.py", qualname)]

    def test_the_names_a_function_binds(self) -> None:
        a = pytree.assignments_in(self.node("loose"))
        self.assertEqual(list(a), ["text"], "a nested def binds nothing the profile reads")
        self.assertEqual(pytree.literal(a["text"]), "Not shown")
        fn = ast.parse("def f():\n    x = 1\n    self.y = 2\n    d['k'] = 3\n    z: int = 4\n").body[0]
        self.assertEqual(sorted(pytree.assignments_in(fn)), ["x", "z"], "a name is bound; an attribute or a subscript is not")
        fn = ast.parse("def f():\n    x = y = [1]\n").body[0]
        a = pytree.assignments_in(fn)
        self.assertEqual((sorted(a), a["x"] is a["y"]), (["x", "y"], True))

    def test_the_last_assignment_is_the_one_read(self) -> None:
        fn = ast.parse("def f():\n    x = 1\n    x = 2\n").body[0]
        self.assertEqual(pytree.literal(pytree.assignments_in(fn)["x"]), 2)
        fn = ast.parse("def f():\n    n = 1\n    n -= 1\n").body[0]
        self.assertEqual(pytree.literal(pytree.assignments_in(fn)["n"]), 1, "only += is followed")

    def test_an_addition_is_what_it_had_and_what_it_adds(self) -> None:
        a = pytree.assignments_in(self.node("Theme.show"))
        self.assertEqual(list(a), ["items"], "self.parts is not a name")
        self.assertEqual(ast.unparse(a["items"]), "[title] + ['More']")
        self.assertEqual(pytree.literal(a["items"], scope={"title": ast.Constant(value="Home")}), ["Home", "More"])
        fn = ast.parse("def f():\n    total += 1\n").body[0]
        self.assertEqual(ast.unparse(pytree.assignments_in(fn)["total"]), "None + 1")
        self.assertIs(pytree.literal(pytree.assignments_in(fn)["total"]), pytree.UNRESOLVED, "what it had is unknown")

    def test_the_constants_of_a_module(self) -> None:
        c = pytree.module_constants(self.mod.tree)
        self.assertEqual({k: v for k, v in c.items() if not k.rsplit(".", 1)[-1].isdigit()}, {
            "LIMIT": 3, "GREETING": "Hello", "MODES": ["fast", "slow"], "PAIR": ("a", "b"), "NEGATIVE": -1,
            "Theme.NAME": "dark", "Theme.LEVEL": 1, "Theme.OTHER": 2, "Theme.dpi": 96})
        self.assertEqual(pytree.module_constants(None), {})
        self.assertEqual(pytree.literal(expr("-1")), -1, "a negative literal is read")
        self.assertEqual(pytree.literal(expr("NEGATIVE"), constants=c), -1, "a negative constant of the module")


class TheSymbolsOfAModule(unittest.TestCase):
    def setUp(self) -> None:
        self.tree = ast.parse(MODULE)
        self.mod = pytree.Module("src/demo.py", MODULE, self.tree)
        self.syms = pytree.symbols_of(self.mod)

    def test_the_modules_of_a_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "sub").mkdir(parents=True)
            (root / "src" / "__pycache__").mkdir()
            for rel, text in (("src/b.py", "x = 1\n"), ("src/sub/a.py", "def f(:\n"), ("src/__pycache__/b.py", "x = 2\n"), ("src/skipme.py", "x = 3\n")):
                (root / rel).write_text(text, encoding="utf-8")
            mods = pytree.read_modules(root, "src", exclude=["src/skip*.py"])
            self.assertEqual([m.path for m in mods], ["src/b.py", "src/sub/a.py"])
            self.assertEqual((mods[0].lines, mods[0].error, mods[0].digest, pytree.module_constants(mods[0].tree)), (1, None, pytree.Module("x", "x = 1\n", None).digest, {"x": 1}))
            self.assertEqual((mods[1].source, mods[1].tree), ("", None), "MicroPython is not always CPython's grammar: the file is kept, with its error")
            self.assertRegex(mods[1].error, r"^SyntaxError: ")
            self.assertEqual(pytree.symbols_of(mods[1]), [])

    def test_a_class_its_methods_and_a_function(self) -> None:
        self.assertEqual([(s["qualname"], s["kind"]) for s in self.syms], [
            ("loose", "function"), ("Theme", "class"), ("Theme.__init__", "method"), ("Theme.value", "method"), ("Theme.value~2", "method"),
            ("Theme.show", "method")])
        self.assertEqual([s["id"] for s in self.syms][:2], ["sym:src/demo.py#loose", "sym:src/demo.py#Theme"])
        l = lambda snippet: line_of(MODULE, snippet)  # noqa: E731
        theme, show = self.syms[1], self.syms[5]
        self.assertEqual((theme["line"], theme["end"], theme["path"], theme["bases"], theme["args"], theme["doc"], theme["calls"]),
                         (l("class Theme"), l("        return Menu(self, items)"), "src/demo.py", [], [], "", ["Menu"]))
        self.assertEqual((show["args"], show["calls"], show["doc"], show["line"]), (["self", "title"], ["Menu"], "", l("    def show")))
        self.assertEqual((self.syms[3]["doc"], self.syms[4]["doc"]), ("The value.", ""))
        self.assertEqual(len({s["fingerprint"] for s in self.syms}), len(self.syms))
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", s["fingerprint"]) for s in self.syms))
        node = self.mod.nodes[theme["id"]]
        self.assertEqual((isinstance(node, ast.ClassDef), node.name), (True, "Theme"))

    def test_a_fingerprint_follows_the_text_and_the_line_follows_the_tree(self) -> None:
        text = "\n\n\n" + MODULE
        moved = pytree.symbols_of(pytree.Module("src/demo.py", text, ast.parse(text)))
        self.assertEqual([s["fingerprint"] for s in moved], [s["fingerprint"] for s in self.syms])
        self.assertEqual([s["line"] for s in moved], [s["line"] + 3 for s in self.syms])

    def test_the_symbol_a_line_is_in(self) -> None:
        bys = pytree.by_path(self.syms)
        self.assertEqual(list(bys), ["src/demo.py"])
        at = lambda snippet: pytree.enclosing_in(bys["src/demo.py"], line_of(MODULE, snippet))  # noqa: E731
        self.assertEqual(at("def loose"), "sym:src/demo.py#loose")
        self.assertEqual(at("    return text"), "sym:src/demo.py#loose")
        self.assertEqual(at("class Theme"), "sym:src/demo.py#Theme")
        self.assertEqual(at('    NAME = "dark"'), "sym:src/demo.py#Theme", "the body of a class, outside its methods")
        self.assertEqual(at("        return Menu(self, items)"), "sym:src/demo.py#Theme.show")
        self.assertEqual(at("        return 1"), "sym:src/demo.py#Theme.value")
        self.assertEqual(at("        self.x = 1"), "sym:src/demo.py#Theme.__init__")
        self.assertIsNone(at("LIMIT = 3"))
        self.assertEqual((pytree.enclosing_in(bys["src/demo.py"], 0), pytree.enclosing_in(bys["src/demo.py"], 999), pytree.enclosing_in([], 3)),
                         (None, None, None))


class TheCalls(unittest.TestCase):
    def test_the_name_of_a_call(self) -> None:
        self.assertEqual(pytree.call_name(expr("Menu(ctx, items)")), "Menu")
        self.assertEqual(pytree.call_name(expr("self.gui.menu(buttons)")), "menu")
        self.assertEqual(pytree.call_name(expr("ctx.display.haha(1)")), "haha")
        self.assertIsNone(pytree.call_name(expr("(lambda: 0)()")), "a call of what has no name")
        self.assertIsNone(pytree.call_name(expr("Menu")))
        self.assertIsNone(pytree.call_name(ast.Constant(value="Menu")))

    def test_the_call_a_node_is_in_and_the_keyword_it_is_the_value_of(self) -> None:
        par = pytree.parents(CALLS)
        self.assertEqual(pytree.call_context(constant(CALLS, "Pick one"), par), ("t", None), "the nearest call of a translated label is the translation")
        self.assertEqual(pytree.call_context(constant(CALLS, "Go"), par), ("menu", None), "an item of a list is the value of no keyword")
        self.assertEqual(pytree.call_context(constant(CALLS, "Boom!"), par), ("error", None))
        self.assertEqual(pytree.call_context(constant(CALLS, True), par), ("error", "popup"))
        self.assertEqual(pytree.call_context(constant(CALLS, "Failed!"), par), ("alert", None))
        self.assertEqual(pytree.call_context(constant(CALLS, "Loose"), par), (None, None))
        self.assertEqual(pytree.call_context(constant(CALLS, "M"), par), (None, "metaclass"), "the keyword of a class is in no call")
        note = next(n for n in ast.walk(CALLS) if isinstance(n, ast.Name) and n.id == "note")
        items = next(n for n in ast.walk(CALLS) if isinstance(n, ast.List))
        go = next(n for n in ast.walk(CALLS) if isinstance(n, ast.Attribute) and n.attr == "go")
        self.assertEqual((pytree.call_context(note, par), pytree.call_context(items, par), pytree.call_context(go, par)),
                         (("menu", "note"), ("menu", "buttons"), ("menu", None)))
        self.assertEqual((pytree.keyword_of(items, par), pytree.keyword_of(go, par)), ("buttons", None))


# --------------------------------------------------------------------------- the rules the profiles share
class TheSharedRules(unittest.TestCase):
    @staticmethod
    def menus():
        views = {v: {"id": v} for v in ("view:Home", "view:Sub", "view:Deep", "view:Island", "view:Empty")}
        controls = [{"id": catalogue.ctl_id(v, label), "view": v, "label": label, "line": 1} for v, label in (
            ("view:Home", "Go"), ("view:Home", "Skip"), ("view:Sub", "Run"), ("view:Deep", "Dig"), ("view:Island", "Alone"))]
        transitions = [
            {"from": "view:Home", "to": "view:Sub", "label": "Go"},
            {"from": "view:Home", "to": "view:Deep", "label": "Skip"},
            {"from": "view:Sub", "to": "view:Deep", "label": "Run"},
            {"from": "view:Sub", "to": "view:Home", "label": "Back"},     # the way back makes no path longer
            {"from": "view:Deep", "to": "exit", "label": "Quit"},         # not a view
            {"from": "view:Deep", "to": "back"},                          # the system Back has no label: not an edge of a menu
        ]
        return views, common.controls_by_view(controls), common.edges_by_from(transitions)

    def test_menu_paths_from_a_root_and_without_one(self) -> None:
        views, controls_of, edges = self.menus()
        self.assertEqual(sorted(edges), ["view:Deep", "view:Home", "view:Sub"])
        self.assertEqual(common.edges_by_from([]), {})
        caps = common.menu_paths(views, controls_of, edges, ["view:Home", "view:Nope"])
        self.assertEqual([(c["id"], c["menu_path"], c.get("unrooted", False)) for c in caps], [
            ("cap:island/alone", ["(Island)", "Alone"], True),
            ("cap:go", ["Go"], False),
            ("cap:go/run", ["Go", "Run"], False),
            ("cap:skip", ["Skip"], False),
            ("cap:skip/dig", ["Skip", "Dig"], False),       # the shortest path: not Go, Run, Dig
        ])
        self.assertEqual([(c["control"], c["view"], c["label"]) for c in (caps[0], caps[1], caps[4])],
                         [("ctl:Island:alone", "view:Island", "Alone"), ("ctl:Home:go", "view:Home", "Go"), ("ctl:Deep:dig", "view:Deep", "Dig")])
        self.assertEqual([(c["id"], c["menu_path"]) for c in common.menu_paths(views, controls_of, edges, ["Home"])], [
            ("cap:deep/dig", ["(Deep)", "Dig"]), ("cap:home/go", ["(Home)", "Go"]), ("cap:home/skip", ["(Home)", "Skip"]),
            ("cap:island/alone", ["(Island)", "Alone"]), ("cap:sub/run", ["(Sub)", "Run"])], "a root is named as a view id, or it is no root")

    def test_the_class_of_a_literal(self) -> None:
        kind = lambda text, call=None, keyword=None, **kw: common.kind_of_string(  # noqa: E731
            text, call, keyword, kw.get("in_doc", False), kw.get("menus", set()), kw.get("buttons", set()))
        self.assertEqual(kind("Pick one", "Menu", "title"), "title")
        self.assertEqual(kind("Pick one!", "Menu", "note"), "message")
        self.assertEqual(kind("Do it", "menu", menus={"menu"}), "menu")
        self.assertEqual(kind("Retry", "ButtonOption", buttons={"ButtonOption"}), "button")
        self.assertEqual(kind("Are you sure?"), "prompt")
        self.assertEqual(kind("Working on it..."), "message")
        self.assertIsNone(kind("The menu of the app.", "Menu", "title", in_doc=True), "a docstring is nothing a user reads")
        self.assertIsNone(kind("are you sure?"), "lower case is nothing by itself")
        self.assertIsNone(kind("Done"), "nor is one word")
        for text in ("Device %s failed", "Address: {addr}", "logger.info: ok", "src/apps/demo.py", "home_screen", "USB", "1234", "", "x" * 201,
                     "Two\nlines", "has__two"):
            self.assertIsNone(kind(text, "Alert", "message"), text)

    def test_a_security_candidate_is_where_a_rule_fires(self) -> None:
        def sym(qualname, line, path="src/a.py"):
            return {"id": f"sym:{path}#{qualname}", "qualname": qualname, "path": path, "line": line, "fingerprint": "f" * 16}
        symbols = [sym("Home.enter_pin", 3), sym("Home.pinned_key", 4), sym("sign_psbt", 9), sym("Home.verify_address", 12)]
        views = [{"id": "view:W", "path": "src/v.py", "line": 20, "bases": ["WarningView", "View"], "symbol": "sym:src/v.py#W", "fingerprint": "e" * 16},
                 {"id": "view:Plain", "path": "src/v.py", "line": 40, "bases": ["View"], "symbol": "sym:src/v.py#Plain", "fingerprint": "e" * 16}]
        strings = [{"path": "src/a.py", "strings": [[6, "message", "Be careful: this cannot be undone"], [7, "i18n", "never type your seed"],
                                                     [8, "warning", "anyone can see this"]]}]
        out = common.security_candidates(symbols, views, strings, lambda path, line: f"sym:{path}#Home" if line < 10 else None)
        self.assertEqual([(r["id"], r["kind"], r["rule"], r["symbol"]) for r in out], [
            ("sec:src-a.py#3:pin", "pin", "pin-named", "sym:src/a.py#Home.enter_pin"),
            ("sec:src-a.py#6:warning-text", "warning-text", "warning-text", "sym:src/a.py#Home"),
            ("sec:src-a.py#8:warning-text", "warning-text", "warning-text", "sym:src/a.py#Home"),
            ("sec:src-a.py#9:signing", "signing", "signing", "sym:src/a.py#sign_psbt"),
            ("sec:src-a.py#12:review", "review", "review-verify", "sym:src/a.py#Home.verify_address"),
            ("sec:src-v.py#20:warning", "warning", "warning-screen", "sym:src/v.py#W")])
        self.assertEqual([(r["texts"], r["fingerprint"], r["status"]) for r in (out[0], out[1], out[5])],
                         [([], "f" * 16, "candidate"), (["Be careful: this cannot be undone"], hashlib.sha256(b"Be careful: this cannot be undone").hexdigest()[:16], "candidate"),
                          ([], "e" * 16, "candidate")], "a rule on a literal is fingerprinted by its texts")
        self.assertEqual(common.security_candidates(symbols[:1], [], [{"path": "src/a.py", "strings": [[7, "i18n", "never type your seed"]]}], sym),
                         [out[0]], "a string that is not a text of the kinds the rule reads fires nothing")

    def test_the_strings_are_grouped_by_module(self) -> None:
        flat = [{"text": "B", "path": "src/b.py", "line": 2, "kind": "title"}, {"text": "A", "path": "src/a.py", "line": 5, "kind": "menu"},
                {"text": "Z", "path": "src/a.py", "line": 5, "kind": "button"}]
        grouped = common.group_strings(flat)
        self.assertEqual(grouped, [{"path": "src/a.py", "strings": [[5, "menu", "A"], [5, "button", "Z"]]}, {"path": "src/b.py", "strings": [[2, "title", "B"]]}])
        self.assertEqual(list(common.iter_strings(grouped)), [flat[1], flat[2], flat[0]])


# --------------------------------------------------------------------------- inventory
class TheIdentityOfATree(unittest.TestCase):
    def test_what_a_tree_is_without_a_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "sub").mkdir(parents=True)
            (root / "src" / "__pycache__").mkdir()
            for rel, text in (("src/b.py", "x = 1\n"), ("src/notes.txt", "read too\n"), ("src/sub/a.py", "y = 2\n"), ("src/__pycache__/b.py", "x = 3\n")):
                (root / rel).write_text(text, encoding="utf-8")
            (root / "src" / "old.pyc").write_bytes(b"x")

            def digest(rels):
                h = hashlib.sha256()
                for rel in rels:
                    h.update(rel.encode())
                    h.update(b"\0")
                    h.update(hashlib.sha256((root / rel).read_bytes()).digest())
                return h.hexdigest()[:16]
            files = ["src/b.py", "src/notes.txt", "src/sub/a.py"]       # the bytecode and its cache are not the tree
            self.assertEqual(inventory.tree_identity(root, "src"), {"tree_digest": digest(files), "tree_files": 3, "git_head": None, "git_clean": None})
            (root / "src" / "new.py").write_text("z = 3\n", encoding="utf-8")
            self.assertEqual(inventory.tree_identity(root, "src"),
                             {"tree_digest": digest(["src/b.py", "src/new.py", "src/notes.txt", "src/sub/a.py"]), "tree_files": 4, "git_head": None, "git_clean": None})
            self.assertNotEqual(inventory.tree_identity(root, "src")["tree_digest"], digest(files))

    def test_a_tree_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"SPECTE_UPSTREAM_ROOT": tmp}):
            with self.assertRaises(inventory.UpstreamMissing) as caught:
                inventory.upstream_root("krux")
            self.assertTrue(str(caught.exception).startswith("the upstream of krux is not at "))
            (Path(tmp) / "krux" / "src").mkdir(parents=True)
            self.assertEqual((inventory.upstream_root("krux"), inventory.upstream_root("krux", tmp)), (Path(tmp) / "krux",) * 2)


# --------------------------------------------------------------------------- the profiles on their trees
class TheProfilesOnTheirTrees(unittest.TestCase):
    """Each profile over the upstream tree of this host, at the pin of its card."""

    @classmethod
    def setUpClass(cls):
        cls.roots = {wallet: upstream(wallet) for wallet in WALLETS}
        cls.cards = catalogue.load_cards()
        cls.built, cls.again = built_twice(("seedsigner", "krux", "specter-diy"))

    def test_each_catalogue_validates(self) -> None:
        for wallet in WALLETS:
            self.assertEqual(catalogue.validate(self.built[wallet], self.cards), [], wallet)
            self.assertEqual(catalogue.validate(self.again[wallet], self.cards), [], wallet)

    def test_building_twice_gives_the_same_catalogue(self) -> None:
        for wallet in WALLETS:
            one, two = self.built[wallet], self.again[wallet]
            self.assertEqual(one["counts"], two["counts"], wallet)
            self.assertEqual(one["upstream"]["tree_digest"], two["upstream"]["tree_digest"], wallet)
            self.assertTrue(catalogue.diff_is_empty(catalogue.diff(one, two)), wallet)
            self.assertEqual(json.dumps(one, sort_keys=True), json.dumps(two, sort_keys=True), wallet)

    def test_the_committed_catalogue_is_what_the_tree_gives(self) -> None:
        for wallet in WALLETS:
            cat, filed = self.built[wallet], catalogue.load(wallet)
            self.assertEqual(cat["upstream"]["commit"], self.cards["wallets"][wallet]["commit"])
            self.assertEqual((cat["counts"], cat["upstream"]["tree_digest"], cat["upstream"]["tree_files"]),
                             (filed["counts"], filed["upstream"]["tree_digest"], filed["upstream"]["tree_files"]), wallet)
            self.assertTrue(catalogue.diff_is_empty(catalogue.diff(filed, cat)), wallet)
            self.assertEqual(json.dumps(cat, sort_keys=True), json.dumps(filed, sort_keys=True), wallet)

    def test_check_says_the_catalogue_on_the_tree_is_what_the_tree_gives(self) -> None:
        with mock.patch.object(inventory, "build", lambda wallet, root, cards=None: self.built[wallet]):    # built in setUpClass
            for wallet in WALLETS:
                self.assertEqual(inventory.check(wallet, self.roots[wallet], self.cards), (True, []), wallet)

    def test_check_names_what_moved(self) -> None:
        filed = copy.deepcopy(self.built["krux"])
        filed["controls"].append({"id": "ctl:Home:test-only", "view": "view:Home", "label": "Only in the file", "line": 1, "handler": None,
                                  "enabled": True, "fingerprint": "a" * 16})
        moved = filed["views"][0]["id"]
        filed["views"][0]["titles"] = ["Something else"]
        catalogue.recount(filed)
        fresh = copy.deepcopy(self.built["krux"])
        fresh["upstream"].update(tree_digest="0" * 16)
        said = {"tree_digest": "0" * 16, "tree_files": 88, "git_head": "0" * 40, "git_clean": False}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(catalogue, ROOT=Path(tmp), CATALOGUE_DIR=Path(tmp) / "spec" / "catalogue"), \
                mock.patch.object(inventory, "build", lambda wallet, root, cards=None: copy.deepcopy(fresh)), \
                mock.patch.object(inventory, "tree_identity", lambda root, sources: dict(said)):
            self.assertEqual(inventory.check("krux", self.roots["krux"], self.cards), (False, ["krux: no catalogue at spec/catalogue/krux.json"]))
            path = inventory.write(filed)
            self.assertEqual((path, path.read_text(encoding="utf-8")), (Path(tmp) / "spec" / "catalogue" / "krux.json", catalogue.dumps(filed)))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), filed)
            ok, lines = inventory.check("krux", self.roots["krux"], self.cards)
        self.assertFalse(ok)
        self.assertEqual(lines, [
            f"krux: the checkout is at {'0' * 40}, the card names {self.cards['wallets']['krux']['commit']}",
            "krux: the checkout has uncommitted changes",
            "krux: counts is not what the tree gives",          # the whole file (the collections with ids: by id below)
            f"krux: upstream is not what the tree gives: {self.built['krux']['upstream']['tree_digest']} -> {'0' * 16}",
            f"krux: views changed: {moved}",
            "krux: controls removed: ctl:Home:test-only",       # what the file has and the tree gives no more
        ])

    def test_inventory_writes_and_checks_through_the_command(self) -> None:
        said = io.StringIO()
        counts = ", ".join(f"{k} {v}" for k, v in self.built["krux"]["counts"].items())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(catalogue, ROOT=Path(tmp), CATALOGUE_DIR=Path(tmp) / "spec" / "catalogue"), \
                mock.patch.object(inventory, "build", lambda wallet, root, cards=None: copy.deepcopy(self.built[wallet])), \
                contextlib.redirect_stdout(said):
            self.assertEqual(run.main(["inventory", "--wallet", "krux"]), 0)
            self.assertEqual(run.main(["inventory", "--wallet", "krux", "--write"]), 0)
            self.assertEqual(run.main(["inventory", "--wallet", "krux", "--check"]), 0)
            self.assertEqual(run.main(["inventory", "--wallet", "krux", "--upstream-root", str(Path(tmp) / "nowhere")]), 1)
        lines = said.getvalue().split("\n")
        self.assertEqual(lines[0], f"krux: {self.built['krux']['upstream']['tree_digest']} {counts} (--write to write it)")
        self.assertRegex(lines[1], rf"^krux: wrote spec/catalogue/krux\.json \(\d+ bytes\) in \d+\.\ds: {counts}$")
        self.assertEqual(lines[2], "krux: the catalogue is what the tree gives")
        self.assertTrue(lines[3].startswith("the upstream of krux is not at "))
        self.assertEqual(lines[4:], [""])

    def test_krux_reads_its_pages_and_its_settings(self) -> None:
        cat = self.built["krux"]
        ctl = {c["id"]: c for c in cat["controls"]}
        home = next(v for v in cat["views"] if v["id"] == "view:Home")
        self.assertEqual((home["kind"], home["path"], home["symbol"]),
                         ("page", "src/krux/pages/home_pages/home.py", "sym:src/krux/pages/home_pages/home.py#Home"))
        labels = [ctl[c]["label"] for c in home["controls"]]
        self.assertEqual(labels[:2], ["Backup Mnemonic", "Extended Public Key"])
        self.assertIn("Sign", labels)
        self.assertGreater(sum(1 for s in cat["settings"] if s["id"].startswith("set:")), 50)
        self.assertTrue(all(s["namespace"] and s["name"] and "default" in s and "choices" in s for s in cat["settings"]))
        # the top-level script: a chain of pages from boot
        self.assertEqual([(t["from"], t["action"], t["to"]) for t in cat["transitions"] if t["path"] == "src/boot.py"], [
            ("boot", "start", "view:TCCodeVerification"), ("view:TCCodeVerification", "next", "view:Disclaimer"),
            ("view:Disclaimer", "next", "view:Login"), ("view:Login", "next", "view:Home")])
        self.assertIn(("Extended Public Key", "view:PubkeyView"), {(t["label"], t["to"]) for t in cat["transitions"] if t["from"] == "view:Home"})

    def test_seedsigner_reads_its_views(self) -> None:
        cat = self.built["seedsigner"]
        ctl = {c["id"]: c for c in cat["controls"]}
        view = {v["id"]: v for v in cat["views"]}
        menu = view["view:MainMenuView"]
        self.assertEqual((menu["path"], menu["line"], menu["titles"], menu["entry_points"], menu["bases"]),
                         ("src/seedsigner/views/view.py", 191, ["Home"], ["run"], ["View"]))
        self.assertEqual(len(menu["controls"]), 4)
        self.assertEqual([ctl[c]["label"] for c in menu["controls"][1:]], ["Seeds", "Tools", "Settings"])
        self.assertEqual(menu["controls"][1:], ["ctl:MainMenuView:" + catalogue.slug(l) for l in ("Seeds", "Tools", "Settings")])
        twice = [c for c in view["view:ToolsMenuView"]["controls"] if ctl[c]["label"] == "New seed"]
        self.assertEqual(twice, ["ctl:ToolsMenuView:new-seed", "ctl:ToolsMenuView:new-seed#2"])
        self.assertNotEqual(ctl[twice[0]]["fingerprint"], ctl[twice[1]]["fingerprint"], "IMAGE and DICE are two options of one label (tools_views.py:22-23)")
        tr = [t for t in cat["transitions"] if t["from"] == "view:MainMenuView" and t["to"] == "view:ToolsMenuView"]
        self.assertEqual([(t["label"], t["action"]) for t in tr], [("Tools", "ctl:MainMenuView:tools")])
        self.assertEqual(tr[0]["conditions"], ["not (button_data[selected_menu_num] == self.SCAN)",
                                               "not (button_data[selected_menu_num] == self.SEEDS)", "button_data[selected_menu_num] == self.TOOLS"])
        self.assertTrue(all(catalogue.tr_id(t["path"], t["from"], t["action"], t["to"]) == t["id"] for t in cat["transitions"]))
        locale = next(s for s in cat["settings"] if s["id"] == "set:LOCALE")
        self.assertEqual((locale["namespace"], locale["name"], locale["path"]),
                         ("settings", "LOCALE", "src/seedsigner/models/settings_definition.py"))
        self.assertEqual(sorted(locale), ["choices", "default", "fingerprint", "id", "label", "line", "name", "namespace", "path", "type", "visibility"])

    def test_specter_diy_restates_what_the_inventory_gives_and_reads_the_calls(self) -> None:
        cat = self.built["specter-diy"]
        self.assertEqual(len(cat["views"]), 163)
        for v in cat["views"]:
            path, _, line = v["id"][5:].rpartition("#")
            self.assertEqual((v["path"], str(v["line"]), v["end"], v["kind"]), (path, line, v["line"], "screen-call"), v["id"])
        prompt = next(v for v in cat["views"] if v["id"] == "view:src/apps/backup.py#26")
        self.assertEqual((prompt["bases"], prompt["titles"], prompt["doc"], prompt["symbol"]),
                         (["Prompt"], ["Load this mnemonic to memory?"], "Prompt opens Prompt", "sym:src/apps/backup.py#App.process_host_command"))
        self.assertEqual(len(cat["notes"]), 1)
        self.assertTrue(cat["notes"][0].startswith("The flow model of this repository (spec/flows/*.json) says what the device does between its screens"))
        # the profile does not replace the inventory of the legacy: its views are the call sites that open a screen, its strings its strings
        inv = json.loads((ROOT / "spec" / "legacy" / "inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(v["id"][5:].replace("#", ":") for v in cat["views"]), sorted(g["source"] for m in inv["modules"] for g in m["gui_calls"] if g["kind"] == "screen"))
        self.assertEqual(cat["counts"]["strings"], len(json.loads((ROOT / "spec" / "legacy" / "strings.json").read_text(encoding="utf-8"))["strings"]))
        # the modules are those of the inventory with their digest; a tree of this host may lack a file the oracle's has
        by_path = {m["path"]: m for m in inv["modules"]}
        self.assertLessEqual(len(cat["modules"]), len(by_path))
        self.assertEqual([(m["path"], m["lines"], m["digest"]) for m in cat["modules"]], [(p, by_path[p]["lines"], by_path[p]["digest"]) for p in sorted(by_path) if p in {m["path"] for m in cat["modules"]}])
        trigger = cat["settings"][0]
        self.assertEqual((cat["settings"][1:], {k: trigger[k] for k in ("id", "namespace", "name", "path", "line", "default", "choices")}),
                         ([], {"id": "set:QRSCANNER_TRIGGER", "namespace": "config_default", "name": "QRSCANNER_TRIGGER", "path": "src/config_default.py",
                               "line": 23, "default": "D2", "choices": []}))

    def test_the_main_menu_of_seedsigner_is_scan_seeds_tools_settings(self) -> None:
        """Fails on the tree as it is. ``MainMenuView.SCAN = ButtonOption("Scan")`` (view.py:192), but the
        profile maps a bare option name to the label of the first class that defines one so named
        (profiles/seedsigner.py:142) and reads ``self.SCAN`` through that map (line 72): the label is the
        ``SCAN`` of ``SeedTranscribeSeedQRConfirmQRPromptView`` (seed_views.py:1596), "Confirm SeedQR".
        DISCARD, DONE, EDIT, LOAD and SKIP are read the same way in eight other views."""
        ctl = {c["id"]: c for c in self.built["seedsigner"]["controls"]}
        menu = next(v for v in self.built["seedsigner"]["views"] if v["id"] == "view:MainMenuView")
        self.assertEqual([ctl[c]["label"] for c in menu["controls"]], ["Scan", "Seeds", "Tools", "Settings"])

    def test_an_item_whose_handler_comes_from_the_base_page_is_enabled(self) -> None:
        """The Home of Krux offers ``Shutdown`` with ``self.shutdown``, a method of ``Page``
        (src/krux/pages/__init__.py:569): the handler is looked up in the bases of the page, so the
        item is enabled and has its transitions (to ``exit`` and to ``stay``)."""
        ctl = {c["id"]: c for c in self.built["krux"]["controls"]}
        self.assertEqual((ctl["ctl:Home:shutdown"]["handler"], ctl["ctl:Home:shutdown"]["enabled"]),
                         ("sym:src/krux/pages/__init__.py#Page.shutdown", True))
        self.assertIn(("Shutdown", "exit"), {(t["label"], t["to"]) for t in self.built["krux"]["transitions"] if t["from"] == "view:Home"})


# --------------------------------------------------------------------------- the engine
class TheAction(unittest.TestCase):
    def test_an_action_is_its_key_its_line_and_its_step(self) -> None:
        click, tap, pin, host = Action("click", label="Tools"), Action("tap", None, None, (10, 20)), Action("pin", "1234"), Action("host", "getlabel", "Confirm")
        self.assertEqual([a.key() for a in (click, tap, pin, host)],
                         ['["click", "Tools", null, []]', '["tap", null, null, [10, 20]]', '["pin", null, "1234", []]', '["host", "Confirm", "getlabel", []]'])
        self.assertEqual([a.cmd() for a in (click, tap, pin, host)],
                         [{"cmd": "click", "text": "Tools"}, {"cmd": "tap", "x": 10, "y": 20}, {"cmd": "pin", "value": "1234"}, {"cmd": "host", "request": "getlabel", "confirm": "Confirm"}])
        self.assertEqual([a.step() for a in (click, tap, pin, host)],
                         [{"action": "click", "label": "Tools"}, {"action": "tap", "args": [10, 20]}, {"action": "pin", "value": "1234"},
                          {"action": "host", "label": "Confirm", "value": "getlabel"}])
        self.assertEqual([str(a) for a in (click, tap, pin)], ["Tools", "tap:None", "pin:1234"])

    def test_an_action_is_made_again_from_its_step_or_its_key(self) -> None:
        self.assertEqual(Action.from_step({"action": "click", "label": "Tools"}), Action("click", label="Tools"))
        self.assertEqual(Action.from_step({"do": "button", "value": "PRESS"}), Action("button", "PRESS"))
        self.assertEqual(Action.from_step({"do": "tap", "args": [10, 20]}), Action("tap", None, None, (10, 20)))
        self.assertEqual(Action.from_step({"do": "tap"}), Action("tap"))
        self.assertEqual(Action.from_step({"label": "Tools"}), Action("click", label="Tools"), "no kind of action is a click")
        for a in (Action("click", label="Tools"), Action("tap", None, None, (10, 20)), Action("pin", "1234"), Action("host", "getlabel", "Confirm"),
                  Action("button", "PRESS"), Action("digits", "1"), Action("mnemonic", "abandon " * 11 + "about")):
            self.assertEqual(Action.from_step(a.step()), a)
            do, label, value, args = json.loads(a.key())
            self.assertEqual(Action(do, value, label, tuple(args)), a)

    def test_an_action_cannot_change_and_is_its_own_key(self) -> None:
        click = Action("click", label="Tools")
        with self.assertRaises(FrozenInstanceError):
            click.label = "Seeds"
        self.assertEqual(len({click, Action("click", label="Tools"), Action("click", value="Tools"), Action("button", "PRESS"), Action("tap", None, None, (1, 2))}),
                         4, "a click by its label, a click by a value and a button are three actions")
        self.assertEqual((engine.edge_key("k", click), engine.Edge("k", click, "j", None).key()), ('k ["click", "Tools", null, []]',) * 2)


class TheObservation(unittest.TestCase):
    def test_the_controls_of_a_screen(self) -> None:
        ev = {"screen": "M", "title": "Pick", "buttons": [{"text": "1", "key": "1"}, {"text": "2", "ina": True}, {"text": "OK"}, {"text": "OK"}, {"text": "", "key": "x"}, {"text": 7}],
              "labels": ["Only a label"], "popup": True, "error": False}
        obs = Obs.from_event(ev)
        self.assertEqual(obs.controls(), ["OK"], "a key glyph and an inactive button are not controls; the labels are not read")
        self.assertEqual((obs.screen, obs.title, obs.popup, obs.error, obs.labels, obs.raw), ("M", "Pick", True, False, ["Only a label"], ev))
        self.assertEqual((Obs(raw={}).controls(), Obs(raw={}, labels=["Scan", "Seeds"]).controls()), ([], []))
        self.assertEqual(Obs(raw={}, buttons=[{"text": "A"}, {"text": "A"}, {"text": " B "}]).controls(), ["A", " B "], "a label is kept as written")
        self.assertEqual((Obs(screen="M", title="Pick").show(), Obs(screen="M", title="Pick", popup=True).show()), ("M 'Pick'", "M +popup 'Pick'"))

    def test_what_tells_two_observations_apart(self) -> None:
        self.assertTrue(Obs.from_event({}).same(Obs(raw={"x": 1}, buttons=[{"text": "1", "key": "1"}], labels=["l"], error=True)),
                        "neither the raw event, nor a key glyph, nor a label")
        self.assertFalse(Obs(title="One").same(Obs(title="Two")))
        self.assertEqual([engine.mismatch(Obs(**a), Obs(**b)) for a, b in (
            ({"screen": "A"}, {"screen": "B"}), ({"title": "A"}, {"title": "B"}), ({"note": "1"}, {"note": "2"}))], ["screen", "title", "note"])
        self.assertEqual(engine.mismatch(Obs(buttons=[{"text": "A"}]), Obs(buttons=[{"text": "A"}, {"text": "B"}])), "buttons")
        self.assertIsNone(engine.mismatch(Obs(note=" 1 "), Obs(note="1")), "the ends of a text are no difference")
        self.assertIsNone(engine.mismatch(Obs(buttons=[{"text": "A"}, {"text": "1", "key": "1"}]), Obs(buttons=[{"text": "A"}])), "a key glyph is not a control")
        self.assertIsNone(engine.mismatch(Obs(screen="A"), Obs(screen="A")))

    def test_a_label_is_compared_without_case_or_the_arrow_of_a_menu(self) -> None:
        self.assertEqual([norm_label(x) for x in ("< Back", "«Back  ", "‹ CANCEL", "BACK", None, "", "  <  < Exit ")],
                         ["back", "back", "cancel", "back", "", "", "exit"])


def small_catalogue(transitions=()) -> dict:
    """A catalogue that names the screens of the device as its views; its view A lists a control the device never shows."""
    views = {"A": ["B", "C", "Ghost"], "B": ["D", "Back"], "C": ["Bad"], "Z": ["Far"]}
    controls = [{"id": catalogue.ctl_id(f"view:{v}", label), "view": f"view:{v}", "label": label} for v, labels in views.items() for label in labels]
    return {"views": [{"id": f"view:{v}", "controls": [c["id"] for c in controls if c["view"] == f"view:{v}"]} for v in views],
            "controls": controls, "transitions": list(transitions)}


class TheExplorerOnADeviceInMemory(unittest.TestCase):
    """The engine on the device of ``SCREENS``: the resting screen A and its two branches B and C, D under B,
    a control the device refuses (Bad) and one that locks it (Lock)."""

    def setUp(self) -> None:
        self.card = Card()
        self.key = self.card.key
        self.tap = the_device()
        self.ex = Explorer(self.tap, self.card, Budget(sessions=2))
        self.g = self.ex.explore()

    def k(self, screen: str) -> str:
        return self.key(self.tap.show(screen))

    def edge(self, frm: str, label: str) -> engine.Edge:
        return self.g.edges[engine.edge_key(self.k(frm), Action("click", label=label))]

    def test_it_reaches_every_screen_and_takes_every_action_once(self) -> None:
        self.assertEqual([a.label for a in self.tap.acts], ["B", "D", "Back", "Back", "C", "Bad", "Back", "Lock"])
        self.assertEqual([n.obs.screen for n in self.g.nodes.values()], ["A", "B", "D", "C", "PIN"], "every screen, the one of the boot included")
        self.assertEqual([n.order for n in self.g.nodes.values()], list(range(5)))
        offered = {(self.k(s), label) for s, buttons in SCREENS.items() for label in buttons}
        self.assertEqual({(e.frm, e.action.label) for e in self.g.edges.values()}, offered)
        self.assertEqual((len(self.tap.acts), len(offered)), (8, 8), "nothing was pressed twice: the second session found nothing left")

    def test_the_ordinary_controls_of_a_screen_come_before_what_is_back(self) -> None:
        self.assertEqual([a.label for a in self.tap.acts][:4], ["B", "D", "Back", "Back"], "on B: D, then Back; on D: Back")
        self.assertEqual([(cls, a.label) for cls, a in self.card.candidates(self.tap.show("B"))], [(3, "Back"), (2, "D")])

    def test_the_session_ends_on_the_screen_of_the_boot(self) -> None:
        tap = the_device()
        g = Explorer(tap, self.card, Budget(sessions=1)).explore()
        self.assertEqual((tap.current, g.sessions, g.resets, tap.alive), ("PIN", 1, 1, True), "the device is locked, not dead")
        self.assertEqual([a.label for a in tap.acts], ["B", "D", "Back", "Back", "C", "Bad", "Back", "Lock"])
        lock = self.edge("A", "Lock")
        self.assertEqual((lock.to, lock.error), (self.k("PIN"), None))
        self.assertEqual(self.g.out_edges(lock.to), [], "nothing can be done on the PIN screen")
        self.assertEqual(self.ex.graphs, {None: self.g})
        summary = self.g.summary()
        self.assertEqual({k: summary[k] for k in ("wallet", "setup", "sessions", "steps", "nodes", "edges", "edges_to_new", "dead_ends", "errors", "resets",
                                                  "catalogue_views_seen")},
                         {"wallet": "?", "setup": None, "sessions": 2, "steps": 8, "nodes": 5, "edges": 8, "edges_to_new": 7, "dead_ends": 1, "errors": 1,
                          "resets": 1, "catalogue_views_seen": 0})

    def test_a_refused_action_is_an_edge_to_nowhere_and_the_session_goes_on(self) -> None:
        bad = self.edge("C", "Bad")
        self.assertEqual((bad.to, bad.obs, bad.error), (None, None, "refused: Bad"))
        self.assertEqual([a.label for a in self.tap.acts][4:], ["C", "Bad", "Back", "Lock"], "still on C: the next candidate of the screen is tried")
        self.assertEqual(self.tap.observe().screen, "A", "the second session reset the device; it answers still")
        tap = the_device(blind=True)
        g = Explorer(tap, self.card, Budget(sessions=1)).explore()
        self.assertEqual([a.label for a in tap.acts], ["B", "D", "Back", "Back", "C", "Bad"], "a tap that cannot say where it is after a refusal ends the session there")
        self.assertEqual((g.errors, g.resets), (1, 0))

    def test_a_tap_that_dies_on_an_action_ends_the_session(self) -> None:
        tap = the_device(dies_on=("Lock",))
        g = Explorer(tap, self.card, Budget(sessions=2)).explore()
        self.assertEqual([a.label for a in tap.acts], ["B", "D", "Back", "Back", "C", "Bad", "Back", "Lock"])
        lock = g.edges[engine.edge_key(self.k("A"), Action("click", label="Lock"))]
        self.assertEqual((lock.to, lock.error), (None, "the device died on Lock"))
        self.assertEqual(sorted(n.obs.screen for n in g.nodes.values()), ["A", "B", "C", "D"])
        self.assertEqual((g.sessions, g.resets, g.errors), (2, 0, 2), "the next session boots it again")

    def test_a_tap_that_does_not_boot(self) -> None:
        class NoDevice(FakeTap):
            def reset(self, setup=None):
                raise TapError("no device answers")
        g = Explorer(NoDevice(SCREENS, MOVES), self.card, Budget(sessions=3)).explore()
        self.assertEqual((g.sessions, g.errors, list(g.nodes), self.ex.journeys(g), self.ex.journey_to(g, "x")), (0, 1, [], [], None))

    def test_the_budgets_bound_the_exploration(self) -> None:
        tap = the_device()
        g = Explorer(tap, self.card, Budget(steps=3, sessions=1)).explore()
        self.assertEqual(([a.label for a in tap.acts], g.steps), (["B", "D", "Back"], 3))
        tap = the_device()
        Explorer(tap, self.card, Budget(depth=2, sessions=1)).explore()
        self.assertEqual([a.label for a in tap.acts], ["B", "D"], "two moves from the resting screen: the depth is spent")
        g = Explorer(the_device(), self.card, Budget(steps=0, sessions=1)).explore()
        self.assertEqual((g.sessions, list(g.nodes)), (0, []))

    def test_a_later_session_walks_back_through_what_it_knows(self) -> None:
        screens = {"A": ["B", "Lock"], "B": ["Lock", "D"], "D": ["Back"], "PIN": []}
        moves = {("A", "B"): "B", ("A", "Lock"): "PIN", ("B", "Lock"): "PIN", ("B", "D"): "D", ("D", "Back"): "B"}
        tap = FakeTap(screens, moves)
        g = Explorer(tap, self.card, Budget(sessions=3)).explore()
        self.assertEqual([a.label for a in tap.acts], ["B", "Lock", "Lock", "B", "D", "Back"],
                         "the first session ends on the lock under B, the second on the lock of A, and the third presses B again to reach what is left")
        self.assertEqual((g.sessions, g.resets, g.steps, len(g.edges)), (3, 2, 6, 5), "the walk back presses B again: no new edge")

    def test_the_journeys_are_the_shortest_paths_and_one_per_edge_beside_them(self) -> None:
        journeys = self.ex.journeys(self.g)
        self.assertEqual([(j.kind, j.reaches, [a.label for a in j.actions]) for j in journeys], [
            ("shortest", self.k("A"), []), ("shortest", self.k("B"), ["B"]), ("shortest", self.k("D"), ["B", "D"]), ("shortest", self.k("C"), ["C"]),
            ("shortest", self.k("PIN"), ["Lock"]), ("edge", self.k("B"), ["B", "D", "Back"]), ("edge", self.k("A"), ["B", "Back"]), ("edge", self.k("A"), ["C", "Back"])])
        to_d = self.ex.journey_to(self.g, self.k("D"))
        self.assertEqual((len(to_d), [o.screen for o in to_d.obs], to_d.show(), to_d.reaches, to_d.setup), (2, ["B", "D"], "B > D", self.k("D"), None))
        self.assertEqual(to_d.steps(), [{"action": {"action": "click", "label": "B"}, "screen": "B", "title": "B", "buttons": ["Back", "D"]},
                                        {"action": {"action": "click", "label": "D"}, "screen": "D", "title": "D", "buttons": ["Back"]}])
        self.assertIsNone(self.ex.journey_to(self.g, "no such node"))
        self.assertIsNone(self.ex.journey_to(Graph("fake"), self.k("A")), "a graph without nodes")

    def test_the_error_journeys_are_what_the_card_calls_an_error_path(self) -> None:
        self.assertEqual(self.ex.error_journeys(self.g), [], "nothing here is an error path for the card")
        card = Card()
        card.error_words = ("pin",)
        self.assertEqual([[a.label for a in j.actions] for j in Explorer(self.tap, card).error_journeys(self.g)], [["Lock"]])

    def test_hypotheses_the_catalogue_against_what_was_explored(self) -> None:
        self.assertEqual(self.ex.hypotheses(self.g), [], "no catalogue: nothing to say")
        ex = Explorer(the_device(), Card(small_catalogue()))
        g = ex.explore()
        h = {x["control"]: x for x in ex.hypotheses(g)}
        self.assertEqual({k: v["verdict"] for k, v in h.items()}, {
            "ctl:A:b": "exercised", "ctl:A:c": "exercised", "ctl:A:ghost": "absent", "ctl:B:d": "exercised", "ctl:B:back": "exercised",
            "ctl:C:bad": "dead", "ctl:Z:far": "view-unreached"})
        self.assertEqual(h["ctl:A:b"], {"control": "ctl:A:b", "view": "view:A", "label": "B", "verdict": "exercised", "leads_to": [self.k("B")]})
        self.assertEqual(h["ctl:A:ghost"], {"control": "ctl:A:ghost", "view": "view:A", "label": "Ghost", "verdict": "absent",
                                            "why": "the view was shown without this control", "enabled": None})
        self.assertEqual(h["ctl:Z:far"], {"control": "ctl:Z:far", "view": "view:Z", "label": "Far", "verdict": "view-unreached"})
        self.assertEqual((g.seen_views(), g.summary()["catalogue_views_seen"]), ({"view:A", "view:B", "view:C"}, 3))
        never = Card(small_catalogue())
        never.never = ("D",)
        ex = Explorer(the_device(), never)
        self.assertEqual({x["control"]: x["verdict"] for x in ex.hypotheses(ex.explore())}["ctl:B:d"], "offered-not-taken")

    def test_what_a_screen_shows_of_the_catalogue(self) -> None:
        card = Card(small_catalogue())
        self.assertEqual(card.recognizes(self.tap.show("B")), ["view:B"], "by the name of its screen")
        self.assertEqual(card.recognizes(Obs(screen="X", buttons=[{"text": "Back"}, {"text": "D"}])), ["view:B"], "by its controls when the executor names screens its own way")
        self.assertEqual(card.recognizes(Obs(screen="X", buttons=[{"text": "D"}])), [], "one control is no view")
        self.assertEqual(card.recognizes(self.tap.show("A")), ["view:A"], "by name, although the device shows Lock where the catalogue says Ghost")
        self.assertEqual(Card().recognizes(self.tap.show("B")), [])

    def test_what_the_catalogue_says_leads_to_a_view_not_seen_is_tried_first(self) -> None:
        card = Card(small_catalogue([{"id": "tr:00000000", "from": "view:A", "action": "ctl:A:c", "to": "view:C", "label": "C"}]))
        press_c = Action("click", label="C")
        self.assertTrue(card.unseen_through(self.tap.show("A"), press_c, {"view:A"}))
        self.assertFalse(card.unseen_through(self.tap.show("A"), press_c, {"view:A", "view:C"}), "once the view is in the graph")
        self.assertFalse(card.unseen_through(self.tap.show("A"), Action("click", label="B"), set()), "the catalogue says nothing of B")
        self.assertFalse(Card().unseen_through(self.tap.show("A"), press_c, set()))
        tap = the_device()
        Explorer(tap, card, Budget(sessions=1)).explore()
        self.assertEqual([a.label for a in tap.acts], ["C", "Bad", "Back", "B", "D", "Back", "Back", "Lock"], "C before B")

    def test_the_classes_of_what_a_user_can_do(self) -> None:
        obs = Obs(screen="M", buttons=[{"text": "Go"}, {"text": "< Back"}, {"text": "Reboot now"}, {"text": "No"}, {"text": "Close"}])
        self.assertEqual(self.card.candidates(obs), [(2, Action("click", label="Go")), (3, Action("click", label="< Back")), (4, Action("click", label="Reboot now")),
                                                     (3, Action("click", label="No")), (3, Action("click", label="Close"))])
        self.card.never = ("GO",)
        self.assertEqual([a.label for _, a in self.card.candidates(obs)], ["< Back", "Reboot now", "No", "Close"], "never asked for, in either case")
        self.assertTrue(self.card.is_terminal(Action("click", label="Device reset")), "a word of the label is enough")
        self.assertTrue(self.card.is_back(Action("click", label="«BACK"), Obs()))
        self.assertFalse(self.card.is_back(Action("button", "PRESS"), Obs()))
        self.assertEqual((self.card.is_key({"key": "<DEL>"}), self.card.is_key({"text": "Back"})), (True, False))
        self.assertEqual((self.card.is_error_path(Obs(note="Invalid PIN!")), self.card.is_error_path(Obs(title="Enter PIN")), self.card.is_reset(Obs())),
                         (True, False, False))

    def test_the_walks_are_seeded(self) -> None:
        one, again, two = self.ex.walks(seed=1), self.ex.walks(seed=1), self.ex.walks(seed=2)
        self.assertEqual([j.actions for j in one], [j.actions for j in again])
        self.assertNotEqual([j.actions for j in one], [j.actions for j in two])
        self.assertEqual([len(one), len(two)], [10, 10])
        for j in one + two:
            self.assertEqual((j.kind, len(j.obs)), ("walk", len(j.actions)))
            self.assertLessEqual(len(j), 40)
            cur = self.k("A")
            for a, o in zip(j.actions, j.obs):       # a walk never leaves the graph the exploration built
                self.assertIn(engine.edge_key(cur, a), self.g.edges)
                cur = self.key(o)
            self.assertEqual(cur, j.reaches)

    def test_two_devices_that_differ_on_one_screen(self) -> None:
        shortest = [j for j in self.ex.journeys(self.g) if j.kind == "shortest"]
        for look, kind in (({"title": "Dee"}, "title"), ({"buttons": [{"text": "Back"}, {"text": "More"}]}, "buttons"), ({"screen": "Dee"}, "screen"),
                           ({"note": "low battery"}, "note")):
            with self.subTest(kind=kind):
                a, b = the_device(), the_device(looks={"D": look})
                findings = engine.differential(self.card, a, b, shortest)
                self.assertEqual([(f.kind, f.step, [x.label for x in f.journey.actions], f.a.screen, f.b.screen) for f in findings],
                                 [(kind, 1, ["B", "D"], "D", look.get("screen", "D"))])
        self.assertEqual(engine.differential(self.card, the_device(), the_device(), self.ex.journeys(self.g)), [])
        self.assertEqual(engine.differential(self.card, the_device(), the_device(looks={"D": {"title": " D "}}), shortest), [], "the ends of a text are no difference")
        self.assertEqual(engine.differential(self.card, the_device(), the_device(dies_on=("B",)), shortest), [], "a journey one device cannot play is no finding")

    def test_a_finding_is_shrunk_to_fewer_actions_that_still_show_it(self) -> None:
        a, b = the_device(), the_device(looks={"D": {"title": "Dee"}})
        through = next(j for j in self.ex.journeys(self.g) if j.kind == "edge" and j.reaches == self.k("B"))
        self.assertEqual([x.label for x in through.actions], ["B", "D", "Back"])
        shrunk = engine.shrink(self.card, a, b, through, "title")
        self.assertEqual(([x.label for x in shrunk.actions], shrunk.kind, shrunk.reaches, shrunk.obs), (["B", "D"], "shrunk", self.k("D"), [a.show("B"), a.show("D")]))
        self.assertLessEqual(len(shrunk), len(through))
        ra, rb = engine.replay(a, None, shrunk.actions), engine.replay(b, None, shrunk.actions)
        self.assertEqual([engine.mismatch(x, y) for x, y in zip(ra, rb)], [None, "title"])
        to_d = next(j for j in self.ex.journeys(self.g) if j.kind == "shortest" and j.reaches == self.k("D"))
        self.assertEqual([x.label for x in engine.shrink(self.card, a, b, to_d, "title").actions], ["B", "D"], "nothing to take out")


class ATraceAsAGraph(unittest.TestCase):
    def test_a_recording_is_a_graph(self) -> None:
        card = Card({"views": [{"id": "view:MainMenuView"}], "controls": [], "transitions": []})
        k = card.key
        home = Obs(screen="MainMenuView", title="Home", buttons=[{"text": "Scan"}, {"text": "Seeds"}])
        moved = Obs(screen="MainMenuView", title="Home", note="focus=1", buttons=[{"text": "Scan"}, {"text": "Seeds"}])
        seeds = Obs(screen="LoadSeedView", title="Load a Seed", buttons=[{"text": "Scan a SeedQR"}])
        steps = [(Action("button", "RIGHT"), moved), (Action("button", "PRESS"), seeds), (Action("button", "DOWN"), None), (Action("button", "LEFT"), home)]
        g = engine.graph_from_trace(card, "p0", steps, setup="home", boot=home, origin="spec/seedsigner/recorded/p0.json")
        self.assertEqual((g.wallet, g.setup, g.sessions, g.steps, len(g.nodes), len(g.edges)), ("?", "home", 1, 4, 3, 4))
        self.assertEqual([n.obs for n in g.nodes.values()], [home, moved, seeds], "a screen the recording comes back to is one node")
        self.assertEqual([(e.frm, e.action, e.to, e.error) for e in g.edges.values()], [
            (k(home), Action("button", "RIGHT"), k(moved), None), (k(moved), Action("button", "PRESS"), k(seeds), None),
            (k(seeds), Action("button", "DOWN"), None, "not observed"), (k(seeds), Action("button", "LEFT"), k(home), None)],
                         "a step without an observation is an edge to nowhere from the last screen observed")
        self.assertEqual((g.seen_views(), g.summary()["dead_ends"]), ({"view:MainMenuView"}, 1))
        bare = engine.graph_from_trace(card, "p9", [(Action("button", "DOWN"), None), (Action("button", "PRESS"), seeds)], origin="x")
        self.assertEqual((list(bare.nodes), list(bare.edges), bare.steps), ([k(seeds)], [], 2), "no boot: the first observation is the root")

    def test_many_recordings_are_one_graph(self) -> None:
        card = Card()
        k = card.key
        a, b, c = Obs(screen="A"), Obs(screen="B"), Obs(screen="C")
        one = engine.graph_from_trace(card, "one", [(Action("button", "PRESS"), b), (Action("button", "DOWN"), None)], boot=a)
        two = engine.graph_from_trace(card, "two", [(Action("button", "PRESS"), b)], boot=a)
        three = engine.graph_from_trace(card, "three", [(Action("button", "UP"), c)], boot=b)
        g = engine.merge_graphs([one, two, three], "krux")
        self.assertEqual((g.wallet, g.sessions, g.steps, [n.obs.screen for n in g.nodes.values()], [n.order for n in g.nodes.values()]),
                         ("krux", 3, 4, ["A", "B", "C"], [0, 1, 2]))
        self.assertEqual(sorted(g.edges), sorted([*one.edges, engine.edge_key(k(b), Action("button", "UP"))]), "the edge two recorded is kept once")
        self.assertEqual(g.out_edges(k(a)), [g.edges[engine.edge_key(k(a), Action("button", "PRESS"))]])
        self.assertEqual(engine.merge_graphs([], "x").summary()["nodes"], 0)


class TheStoryFormats(unittest.TestCase):
    def setUp(self) -> None:
        self.journey = Journey("home", [Action("button", "PRESS"), Action("button", "KEY1"), Action("pin", "1234"), Action("click", label="Tools"), Action("click", label="Back")],
                               [Obs(screen="Home"), Obs(screen="Home", note="focus=1"), Obs(screen="PIN"), Obs(screen="Tools", title="Tools", buttons=[{"text": "Back"}]), Obs(screen="Home")])

    def test_a_journey_for_seedsigner_and_for_krux(self) -> None:
        self.assertEqual(engine.to_seedsigner_story("gen.1", self.journey), {"name": "gen.1", "keys": ["PRESS", "KEY1", "TOOLS", "BACK"]})
        self.assertEqual(engine.to_seedsigner_story("g", Journey(None, [Action("pin", "1234"), Action("text", "x")], [])), {"name": "g", "keys": []})
        self.assertEqual(engine.to_krux_story("gen.1", self.journey), {"name": "gen.1", "acknowledged": True, "steps": [{"k": "PRESS"}, {"k": "KEY1"}]})
        self.assertEqual(engine.to_krux_story("g", self.journey, acknowledged=False), {"name": "g", "acknowledged": False, "steps": [{"k": "PRESS"}, {"k": "KEY1"}]})

    def test_a_journey_for_specter(self) -> None:
        self.assertEqual(engine.to_specter_story("gen.1", "A journey", self.journey, {"state": "boot"}), {
            "id": "gen.1", "title": "A journey", "tags": ["generated"], "setup": {"state": "boot"}, "steps": [
                {"action": "button", "value": "PRESS", "expect": {"screen": "Home"}},
                {"action": "button", "value": "KEY1", "expect": {"screen": "Home"}},
                {"action": "pin", "value": "1234", "expect": {"screen": "PIN"}},
                {"action": "click", "label": "Tools", "expect": {"screen": "Tools", "title": "Tools", "buttons": ["Back"]}},
                {"action": "click", "label": "Back", "expect": {"screen": "Home"}}]})
        self.assertEqual(engine.to_specter_story("g", "t", Journey(None, [Action("pin", "1")] * 3, [Obs()]), {})["steps"],
                         [{"action": "pin", "value": "1", "expect": {}}], "a step for each observation the journey has")
        self.assertEqual((len(self.journey), self.journey.show()), (5, "button:PRESS > button:KEY1 > pin:1234 > Tools > Back"))


# --------------------------------------------------------------------------- the cards and the taps
class TheCardsOfTheWallets(unittest.TestCase):
    def test_krux_boots_through_its_disclaimer(self) -> None:
        card = taps.KruxCard()
        self.assertEqual(list(card.setups), ["disclaimer", "login", "home"])
        self.assertEqual([a.do for a in card.setups["home"]], ["button", "button", "mnemonic"], "two PRESS, then the mnemonic of the tests")
        self.assertEqual((card.setups["disclaimer"], card.setups["home"][:2], card.setups["home"][2]), ([], card.setups["login"], Action("mnemonic", taps.PHRASE)))
        self.assertEqual(taps.KruxCard(phrase="x y z").setups["home"][2], Action("mnemonic", "x y z"))
        self.assertEqual(taps.card_for("krux", load=False, phrase="x y z").phrase, "x y z")

    def test_specter_offers_the_wrong_pin_before_the_right_one(self) -> None:
        card = taps.SpecterCard(stories=[])
        for screen in ("PINScreen", "PinScreen", "pin", "the PINScreen of the device"):
            self.assertEqual(card.candidates(Obs(screen=screen)), [(1, Action("pin", "9999")), (2, Action("pin", "1234"))])
        self.assertEqual(card.candidates(Obs(screen="Menu")), [], "no button: nothing to click")
        self.assertEqual(card.candidates(Obs(screen="RecoverMnemonicScreen")), [(2, Action("mnemonic", taps.PHRASE))])
        digits = Obs(screen="InputScreen", buttons=[{"text": d, "key": True} for d in "1234567890"])
        self.assertEqual(card.candidates(digits), [(2, Action("digits", "1"))], "a keypad is driven whole: its keys are not pressed one by one")
        letters = Obs(screen="TextInput", buttons=[{"text": c, "key": True} for c in "abc"] + [{"text": "⏎ Done", "key": True}])
        self.assertEqual(card.candidates(letters), [(2, Action("text", "crawl")), (2, Action("key", "<DONE>"))])
        back = Obs(screen="TextInput", buttons=[{"text": "⏫ Back", "key": True}] + [{"text": d, "key": True} for d in "321"])
        self.assertEqual(card.candidates(back), [(3, Action("key", "<BACK>"))])

    def test_seedsigner_offers_the_press_and_the_click_of_each_label(self) -> None:
        keys = [(3, Action("button", k)) for k in ("LEFT", "RIGHT", "KEY1", "KEY2", "KEY3")]
        self.assertEqual(taps.SeedSignerCard().candidates(Obs(screen="MainMenuView", buttons=[{"text": "Scan"}, {"text": "Seeds"}, {"text": "Back"}])), [
            (2, Action("button", "PRESS")), (3, Action("button", "DOWN")), (3, Action("button", "UP")),
            (2, Action("click", label="Scan")), (2, Action("click", label="Seeds")), (3, Action("click", label="Back")), *keys])
        self.assertEqual(taps.SeedSignerCard().candidates(Obs()), [(2, Action("button", "PRESS")), (3, Action("button", "DOWN")), (3, Action("button", "UP")), *keys])
        self.assertEqual([cls for cls, a in taps.SeedSignerCard().candidates(Obs(buttons=[{"text": "Power off"}])) if a.do == "click"], [4])
        self.assertEqual(taps.SeedSignerCard().setups, {"home": []})
        self.assertEqual(taps.KruxCard().candidates(Obs(buttons=[{"text": "Sign"}])), [(2, Action("button", "PRESS")), (2, Action("click", label="Sign"))]
                         + [(3, Action("button", k)) for k in ("KEY1", "KEY2", "KEY3", "LONG_A", "LONG_B", "LONG_C")])

    def test_the_setups_of_the_stories_of_specter(self) -> None:
        stories = [{"id": "a", "setup": {"state": "boot", "vars": {"x": 1}}}, {"id": "b", "setup": {"state": "boot", "vars": {"x": 1}}}, {"id": "c"},
                   {"id": "d", "setup": {"state": "menu"}}]
        rows = [{"file": "src/apps/demo.py", "line": 11, "states": ["demo.menu", "alert.failed"]}]
        card = taps.SpecterCard(stories=stories, legacy_map={"screens": {"rows": rows}})
        self.assertEqual(card.state_setups, {"setup:0": ("boot", {"x": 1}), "setup:1": ("boot", {}), "setup:2": ("menu", {})})
        self.assertEqual(card.setup_table, {"setup:0": {"state": "boot", "vars": {"x": 1}, "stories": ["a", "b"]},
                                            "setup:1": {"state": "boot", "vars": {}, "stories": ["c"]}, "setup:2": {"state": "menu", "vars": {}, "stories": ["d"]}})
        self.assertEqual(card.recognizes(Obs(raw={"state": "demo.menu"})), ["view:src/apps/demo.py#11"], "a state of the spec is the call site behind it")
        self.assertEqual(taps.SpecterCard(stories=stories).recognizes(Obs(raw={"state": "demo.menu"})), [])
        self.assertEqual(card.setups, {"boot": [], "menu": [Action("pin", "1234")] * 2})

    def test_a_long_token_is_not_an_identity(self) -> None:
        self.assertEqual((taps.mask("xpub " + "a" * 30), taps.mask("short"), taps.mask(None)), ("xpub <key>", "short", None))
        for cls in (taps.SpecterCard, taps.KruxCard):
            card = cls()
            self.assertEqual(card.key(Obs(screen="X", title="xpub " + "a" * 30)), card.key(Obs(screen="X", title="xpub " + "b" * 30)))
            self.assertNotEqual(card.key(Obs(screen="X", title="xpub " + "a" * 30)), card.key(Obs(screen="X", title="ypub " + "a" * 30)))

    def test_the_card_of_a_wallet_carries_its_catalogue(self) -> None:
        self.assertEqual(sorted(taps.CARDS), sorted(WALLETS))
        for wallet in WALLETS:
            card, bare = taps.card_for(wallet), taps.card_for(wallet, load=False)
            self.assertIs(type(card), taps.CARDS[wallet])
            self.assertEqual((card.wallet, card.cat["wallet"], bare.wallet, bare.cat), (wallet, wallet, wallet, None))
        with self.assertRaises(KeyError):
            taps.card_for("nosuch")

    def test_the_command_of_the_loopback(self) -> None:
        with mock.patch.dict(os.environ, {"SPECTE_LOOPBACK": "/bin/loopback"}):
            self.assertEqual(taps.loopback_command("krux"), ["/bin/loopback", "regtest", "--frontend=krux"])
            self.assertEqual(taps.loopback_command("krux", binary="/bin/other", network="signet"), ["/bin/other", "signet", "--frontend=krux"])
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(TapError):
                taps.loopback_command("krux")


class ARecording(unittest.TestCase):
    def test_a_recording_replays_its_steps_and_no_other(self) -> None:
        moved, seeds, boot = Obs(screen="MainMenuView", note="focus=1"), Obs(screen="SeedsMenuView"), Obs(screen="MainMenuView", note="focus=0")
        tap = taps.RecordingTap(taps.SeedSignerCard(), "p9", [(Action("button", "RIGHT"), moved), (Action("button", "PRESS"), None), (Action("click", label="Back"), seeds)],
                                setup="home", boot=boot, origin="spec/x.json")
        self.assertEqual((tap.wallet, tap.alive, tap.name, tap.origin), ("seedsigner", False, "p9", "spec/x.json"))
        self.assertEqual(tap.reset(), boot)
        self.assertTrue(tap.alive)
        self.assertEqual(tap.act(Action("button", "RIGHT")), moved)
        self.assertEqual(tap.act(Action("button", "PRESS")), Obs(), "a step recorded without what it showed gives an empty observation")
        with self.assertRaises(TapError) as refused:
            tap.act(Action("button", "UP"))
        self.assertEqual(str(refused.exception), "the recording p9 has Back at step 3, not button:UP")
        self.assertEqual(tap.act(Action("click", label="Back")), seeds, "the refusal moved nothing")
        self.assertFalse(tap.alive)
        with self.assertRaises(TapError) as spent:
            tap.act(Action("click", label="Back"))
        self.assertEqual(str(spent.exception), "the recording p9 is spent")
        tap.reset("another setup")
        self.assertTrue(tap.alive, "a recording has the one setup it was given; the argument changes nothing")
        journey = tap.journey()
        self.assertEqual((journey.actions, journey.obs, journey.kind, journey.reaches),
                         ([Action("button", "RIGHT"), Action("button", "PRESS"), Action("click", label="Back")], [moved, seeds], "recorded", None))
        self.assertEqual(taps.RecordingTap(taps.SeedSignerCard(), "empty", []).reset(), Obs())


class TheTracesOfTheTree(unittest.TestCase):
    """The loaders over the stories and the recordings the tree holds."""

    @classmethod
    def setUpClass(cls):
        cls.root = ROOT
        cls.specter = taps.specter_traces(taps.card_for("specter-diy", load=False), cls.root)
        cls.seedsigner = taps.seedsigner_traces(taps.card_for("seedsigner", load=False), cls.root)
        cls.krux = taps.krux_traces(taps.card_for("krux", load=False), cls.root)

    def stories(self, folder: str) -> list[tuple[str, dict]]:
        out = []
        for f in sorted((self.root / folder).glob("*.json")):
            out += [(str(f.relative_to(self.root)), st) for st in json.loads(f.read_text(encoding="utf-8"))["stories"]]
        return out

    def test_every_story_of_specter_is_a_trace(self) -> None:
        tr = self.specter
        self.assertEqual(len(tr), 170)
        self.assertEqual(len({t.name for t in tr}), 170, "a story id names its trace")
        self.assertEqual({t.wallet for t in tr}, {"specter-diy"})
        by = {t.name: t for t in tr}
        for origin, st in self.stories("spec/stories"):
            self.assertEqual((by[st["id"]].origin, by[st["id"]].setup), (origin, st.get("setup", {}).get("state")))
            self.assertEqual([a for a, _ in by[st["id"]].steps], [a for a in (taps._specter_step(s) for s in st["steps"]) if a is not None])
        self.assertEqual([a for a, _ in by["divergence.bip85_bytes_refused"].steps][:3], [Action("pin", "1234")] * 2 + [Action("click", label="Generate new key")])
        getrandom = by["host.getrandom"]
        self.assertEqual([(a, o.screen) for a, o in getrandom.steps], [
            (Action("pin", "1234"), None), (Action("pin", "1234"), None), (Action("click", label="Generate new key"), None), (Action("click", label="<DONE>"), None),
            (Action("host", "getrandom -1", "Confirm"), None), (Action("host", "getrandom 1001", "Confirm"), None)], "a host request shows no screen")

    def test_an_expectation_written_as_a_step_of_its_own_is_what_the_trace_shows(self) -> None:
        pairs = lambda st: [i for i, (s, n) in enumerate(zip(st["steps"], st["steps"][1:]))  # noqa: E731
                            if "action" in s and "action" not in n and (n.get("expect") or {}).get("screen")]
        origin, story = next((origin, st) for origin, st in self.stories("spec/stories") if pairs(st))
        self.assertTrue(origin.endswith("legacy_v1.json"))
        i = pairs(story)[0]
        step, expected = story["steps"][i]["action"], story["steps"][i + 1]["expect"]
        trace = next(t for t in self.specter if t.name == story["id"] and t.origin == origin)
        nth = sum(1 for s in story["steps"][:i] if taps._specter_step(s) is not None)
        action, shown = trace.steps[nth]
        self.assertEqual((action, shown.screen, shown.title, shown.popup, shown.raw),
                         (taps._specter_step(story["steps"][i]), expected["screen"], expected.get("title"), bool(expected.get("popup")), {"expect": expected}))
        self.assertEqual([b["text"] for b in shown.buttons], expected.get("buttons") or expected.get("buttons_exact") or [])

    def test_what_a_step_expects_is_what_the_trace_shows(self) -> None:
        """Fails on the tree as it is. Eight of the nine files of ``spec/stories`` write the action and what it
        expects in one step (``{"action": …, "expect": …}``: 1168 of the 1552 steps); ``specter_traces`` reads an
        expectation only as a step of its own (taps.py:442), so every other step of the trace shows nothing."""
        bip85 = next(t for t in self.specter if t.name == "divergence.bip85_bytes_refused")
        self.assertEqual([(o.screen, o.title) for _, o in bip85.steps[:3]],
                         [("pin", "Confirm your PIN code"), ("menu", "What do you want to do?"), ("mnemonic_new", "Your recovery phrase:")])

    def test_the_stories_and_the_recordings_of_seedsigner(self) -> None:
        stories = [t for t in self.seedsigner if t.origin.startswith("spec/seedsigner/stories/")]
        recorded = [t for t in self.seedsigner if t.origin.startswith("spec/seedsigner/recorded/")]
        self.assertEqual((len(self.seedsigner), len(stories), len(recorded)), (70, 59, 11))
        self.assertTrue(all(o is None for t in stories for _, o in t.steps), "a story of keys says nothing of the screens")
        for origin, st in self.stories("spec/seedsigner/stories"):
            t = next(t for t in stories if t.origin == origin and t.name == st["name"])
            self.assertEqual((t.steps, t.setup), ([(Action("button", k), None) for k in st.get("keys", [])], "home" if st.get("settings") else None))
        self.assertEqual(sum(1 for t in recorded if t.steps), 10, "one recording has no key: it is spent from the start")
        self.assertEqual(sorted({t.origin for t in recorded}), ["spec/seedsigner/recorded/p0.json", "spec/seedsigner/recorded/p2_xpub_export.json"])
        home = next(t for t in recorded if t.name == "p0_home")
        self.assertEqual((home.steps, home.alive, home.boot_obs.screen), ([], False, "MainMenuView"), "the boot screen is the recording's first entry")
        back = next(t for t in recorded if t.name == "p0_back_stack")
        menu = ["Scan", "Seeds", "Tools", "Settings"]
        self.assertEqual((back.setup, back.boot_obs.screen, back.boot_obs.controls(), back.boot_obs.note), ("home", "MainMenuView", menu, "focus=0"))
        first, shown = back.steps[0]
        self.assertEqual((first, shown.screen, shown.controls(), shown.note), (Action("button", "RIGHT"), "MainMenuView", menu, "focus=1"))
        self.assertTrue(all(o is not None for t in recorded if t.steps for _, o in t.steps))

    def test_the_stories_of_krux_are_keys(self) -> None:
        tr = self.krux
        self.assertEqual(len(tr), 117)
        self.assertEqual({(a.do, o) for t in tr for a, o in t.steps}, {("button", None)})
        self.assertEqual(sorted({t.setup for t in tr}), ["disclaimer", "login"])
        for origin, st in self.stories("spec/krux/stories"):
            t = next(t for t in tr if t.origin == origin and t.name == st["name"])
            self.assertEqual(([a.value for a, _ in t.steps], t.setup),
                             ([s["k"] for s in st["steps"] if "k" in s], "disclaimer" if st.get("acknowledged") is False else "login"))
        first = tr[0]
        self.assertEqual((first.name, first.wallet, [a.value for a, _ in first.steps]), ("p0_login_menu_round", "krux", ["BUTTON_A"] + ["BUTTON_B"] * 5))

    def test_recordings_of_krux_when_a_directory_is_given(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp)
            (rec / "r1.json").write_text(json.dumps({"steps": [
                {"input": {"k": "PRESS"}, "snapshot": {"screen": "Disclaimer", "title": "OK?", "buttons": ["OK"]}},
                {"input": {"tap": [1, 2]}, "snapshot": {"screen": "Login"}}]}), encoding="utf-8")
            (rec / "empty.json").write_text(json.dumps({"steps": []}), encoding="utf-8")
            tr = taps.krux_traces(taps.card_for("krux", load=False), self.root, recordings=rec)
            self.assertEqual(len(tr), 118, "the stories, then one trace per recording with a step")
            r1 = tr[-1]
            self.assertEqual((r1.name, r1.setup, r1.boot_obs), ("r1", "disclaimer", None))
            self.assertEqual([(a, o.screen, o.title, o.controls()) for a, o in r1.steps],
                             [(Action("button", "PRESS"), "Disclaimer", "OK?", ["OK"]), (Action("tap", None, None, (1, 2)), "Login", None, [])])
        again = taps.traces_for("krux", taps.card_for("krux", load=False), self.root)
        self.assertEqual([(t.name, t.origin, t.steps) for t in again], [(t.name, t.origin, t.steps) for t in self.krux])


class TheFocus(unittest.TestCase):
    def test_the_option_a_list_has_the_focus_on(self) -> None:
        def obs(note=None, buttons=(("Scan", None), ("Seeds", None), ("Tools", None))):
            return Obs(note=note, buttons=[{"text": t, "key": k} if k else {"text": t} for t, k in buttons])
        self.assertEqual([coverage.focused_label(o) for o in (obs("focus=0"), obs("focus=2"), obs("focus=1 of 3"))], ["Scan", "Tools", "Seeds"])
        self.assertEqual([coverage.focused_label(o) for o in (obs("focus=9"), obs(), Obs(note="focus=1"))], ["Scan", "Scan", None],
                         "a focus beyond the list is the first option; no note of one: the first; no option: nothing")
        self.assertEqual(coverage.focused_label(obs("focus=1", (("1", "1"), ("Scan", None), ("Seeds", None)))), "Seeds", "the focus counts the controls, not the keys")
        self.assertIsNone(coverage.focused_label(SimpleNamespace(note="focus=1")))


# --------------------------------------------------------------------------- the evidence
class TheDivergencesOfAPage(unittest.TestCase):
    DOC = """# Krux

1. **Before the section**: the section did not start.

## Known divergences

What differs is written here.
1. **Fee rate**: the device fixes its fee. A boundary that is not compared.
2. **BIP85**: not built.
3. Plain words open an item whose text goes on
   on the line below, indented.
- a bullet is not an item
### Next section
1. **After the next heading**: is not read.
#### Known divergences
9. **Deeper heading**: read the same way.
"""

    def test_the_bold_names_of_the_numbered_items_of_the_section(self) -> None:
        self.assertEqual(coverage.divergences_of_doc(self.DOC), [
            ("Fee rate", "Fee rate: the device fixes its fee. A boundary that is not compared."),
            ("BIP85", "BIP85: not built."),
            ("Plain words open an item whose text goes on", "Plain words open an item whose text goes on on the line below, indented."),
            ("Deeper heading", "Deeper heading: read the same way.")])

    def test_nothing_outside_the_section(self) -> None:
        self.assertEqual(coverage.divergences_of_doc("1. **Before**.\n## Another page\n1. **Still before**.\n"), [])
        self.assertEqual(coverage.divergences_of_doc("### Known divergences\n"), [])
        self.assertEqual(coverage.divergences_of_doc("## Known Divergences\n1. **Capital letters**: the heading is matched as written.\n"), [])
        self.assertEqual(coverage.divergences_of_doc("###  Known divergences\n1. No bold name here.\n"), [("No bold name here", "No bold name here.")])
        long = " ".join(["word"] * 30)
        self.assertEqual(coverage.divergences_of_doc("### Known divergences\n1. " + long + ".\n"), [(long[:60], long + ".")])


class TheEvidence(unittest.TestCase):
    """The evidence of each wallet from what the tree holds: no upstream is read (the catalogue is the committed file)."""

    @classmethod
    def setUpClass(cls):
        cls.cards = catalogue.load_cards()
        cls.ev = {wallet: coverage.Evidence(wallet).build() for wallet in WALLETS}

    def test_every_verdict_and_the_totals(self) -> None:
        for wallet in WALLETS:
            ev, cat, card = self.ev[wallet], catalogue.load(wallet), self.cards["wallets"][wallet]
            with self.subTest(wallet=wallet):
                self.assertEqual((ev["schema"], ev["kind"], ev["wallet"], ev["upstream"]), (catalogue.SCHEMA, "evidence", wallet, {"commit": card["commit"]}))
                self.assertEqual(list(ev["summary"]), list(coverage.COLLECTIONS_OF_INTEREST))
                ids = {name: [r["id"] for r in cat[name]] for name in coverage.COLLECTIONS_OF_INTEREST}
                for name, s in ev["summary"].items():
                    verdicts = [ev["reach"].get(rid, {}).get("verdict", "unreached") for rid in ids[name]]
                    self.assertEqual(s, {"total": len(ids[name]), **{v: verdicts.count(v) for v in ("exercised", "named", "unreached")}}, name)
                self.assertTrue(set(ev["reach"]) <= {rid for name in ids for rid in ids[name]}, "nothing is reached that the catalogue does not have")
                self.assertEqual(list(ev["reach"]), sorted(ev["reach"]))
                for rid, rec in ev["reach"].items():
                    self.assertEqual(sorted(rec), ["basis", "executors", "stories", "verdict"])
                    self.assertIn(rec["verdict"], ("exercised", "named"))
                    self.assertTrue(rec["executors"])

    def test_the_corpus_of_the_tree(self) -> None:
        ev = self.ev
        self.assertEqual([ev[w]["corpus"]["stories"] for w in WALLETS], [170, 70, 117])
        self.assertEqual([ev[w]["corpus"]["with_observations"] for w in ("seedsigner", "krux")], [10, 0])
        self.assertEqual((ev["krux"]["corpus"]["nodes"], ev["krux"]["corpus"]["edges"]), (0, 0), "keys alone join nothing")
        self.assertGreater(ev["seedsigner"]["corpus"]["nodes"], 0)
        self.assertEqual(ev["seedsigner"]["corpus"]["steps"], sum(len(t.steps) for t in taps.seedsigner_traces(taps.card_for("seedsigner", load=False), ROOT)))
        roles = {(i["path"], i["role"]) for i in ev["specter-diy"]["inputs"]}
        self.assertIn(("port/ledger.json", "the ledger of the port: its divergences"), roles)
        self.assertIn(("spec/legacy-map.json", "legacy map: GUI call sites and the stories that reach them"), roles)
        self.assertIn(("docs/krux-inventory.json", "the Krux campaign's inventory (the frontend's menus, its recordings)"), {(i["path"], i["role"]) for i in ev["krux"]["inputs"]})
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", i["sha256"]) and i["records"] >= 0 for e in ev.values() for i in e["inputs"]))

    def test_the_divergences_of_specter_diy_come_from_the_ledger(self) -> None:
        d = self.ev["specter-diy"]["divergences"]
        ledger = json.loads((ROOT / "port" / "ledger.json").read_text(encoding="utf-8"))["divergences"]
        self.assertEqual(d, {"ledger": "port/ledger.json", "total": len(ledger),
                            "intentional": [x["id"] for x in ledger if x.get("kind") == "decision"],
                            "open_findings": [x["id"] for x in ledger if x.get("kind") == "finding" and x.get("status") == "open"],
                            "named": [], "not_compared": [], "not_built": []})
        self.assertIn("not-in-this-build", d["intentional"])
        self.assertTrue(d["open_findings"])

    def test_the_divergences_of_the_two_others_come_from_their_pages(self) -> None:
        for wallet, named, not_built in (("seedsigner", "The backup test", None), ("krux", "Networks", "The grid modes of the QR view")):
            d = self.ev[wallet]["divergences"]
            names = [name for name, _ in coverage.divergences_of_doc((ROOT / "docs" / f"{wallet}.md").read_text(encoding="utf-8"))]
            with self.subTest(wallet=wallet):
                self.assertEqual(d["ledger"], f"docs/{wallet}.md (Known divergences)")
                self.assertEqual(d["total"], len(names))
                self.assertEqual((d["intentional"], d["open_findings"]), ([], []), "a page never calls a divergence intentional")
                self.assertEqual(sorted(d["named"] + d["not_compared"] + d["not_built"]), sorted(names), "each one is in one class")
                self.assertIn(named, d["named"])
                self.assertTrue(d["not_built"])
                if not_built:
                    self.assertIn(not_built, d["not_built"])

    def test_specter_diy_is_joined_by_the_legacy_map(self) -> None:
        ev = self.ev["specter-diy"]
        self.assertEqual({r["verdict"] for r in ev["reach"].values()}, {"exercised"}, "nothing is named for Specter-DIY: the legacy map reaches, or it does not")
        executors = {e for r in ev["reach"].values() for e in r["executors"]}
        self.assertLessEqual(executors, {"recording", "legacy_sim, spec (the suites of the gate)", "legacy_sim, spec"})
        self.assertIn("legacy_sim, spec (the suites of the gate)", executors)
        rows = json.loads((ROOT / "spec" / "legacy-map.json").read_text(encoding="utf-8"))["screens"]["rows"]
        views = {v["id"] for v in catalogue.load("specter-diy")["views"]}
        by_story = [row for row in rows if row.get("stories") and f"view:{row['file']}#{row['line']}" in views]
        self.assertTrue(by_story)
        for row in by_story:
            rec = ev["reach"][f"view:{row['file']}#{row['line']}"]
            self.assertEqual((rec["verdict"], rec["executors"][0], sorted(rec["stories"])), ("exercised", "legacy_sim, spec (the suites of the gate)", sorted(set(row["stories"]))))

    def test_seedsigner_is_joined_by_what_the_recordings_showed(self) -> None:
        ev = self.ev["seedsigner"]
        self.assertEqual({r["verdict"] for r in ev["reach"].values()}, {"exercised"})
        recorded_names = {t.name for t in taps.seedsigner_traces(taps.card_for("seedsigner")) if any(o is not None for _, o in t.steps)}
        self.assertTrue(all(r["executors"] == ["recording"] and r["stories"] and set(r["stories"]) <= recorded_names for r in ev["reach"].values()),
                        "what reaches is a recording, by its name; a story of keys alone reaches nothing")
        self.assertEqual((ev["reach"]["view:MainMenuView"]["verdict"], ev["reach"]["view:MainMenuView"]["basis"]), ("exercised", ["shown"]))
        seeds = ev["reach"]["ctl:MainMenuView:seeds"]
        self.assertEqual((seeds["verdict"], seeds["basis"], seeds["executors"]), ("exercised", ["pressed"], ["recording"]),
                         "the press of the joystick on Seeds, the focus on it")
        self.assertIn("p0_back_stack", seeds["stories"])
        self.assertEqual(ev["reach"]["cap:seeds"]["verdict"], "exercised", "a capability is reached with its control")
        reached = {rid for rid, r in ev["reach"].items() if r["verdict"] == "exercised"}
        self.assertEqual(ev["summary"]["capabilities"]["exercised"], sum(1 for c in catalogue.load("seedsigner")["capabilities"] if c["id"] in reached))

    def test_krux_is_joined_by_file_and_labels_with_the_inventory_of_its_campaign(self) -> None:
        """The inventory of the Krux campaign is joined by the source file of a menu and by its labels: a label
        taken in one menu is not credited to a control of the same label in another file (the first draft
        credited ``view:Bip85`` with a "QR Code" taken in the backup menu)."""
        ev, cat = self.ev["krux"], catalogue.load("krux")
        menus = json.loads((ROOT / "docs" / "krux-inventory.json").read_text(encoding="utf-8"))["menus"]
        by_id = {c["id"]: c for c in cat["controls"]}
        pressed = [rid for rid, r in ev["reach"].items() if rid.startswith("ctl:") and r["verdict"] == "exercised"]
        self.assertTrue(pressed)
        for rid in pressed:
            ctl = by_id[rid]
            files = {m["source"].split(":")[0] for m in menus for i in m.get("items", []) if i.get("label") == ctl["label"]}
            self.assertIn(ctl["menu"][5:].split("#")[0], files, (rid, ctl["label"]))
            rec = ev["reach"][rid]
            self.assertTrue(rec["stories"] and all(e.startswith("rust") for e in rec["executors"]), rec)
            self.assertEqual(rec["basis"], ["pressed"])
        for rid, rec in ev["reach"].items():
            if rid.startswith("view:") and rec["verdict"] == "exercised":
                self.assertEqual((rec["basis"], all(e.startswith("rust") for e in rec["executors"])), (["shown"], True), rid)
        named = {rid for rid, r in ev["reach"].items() if r["verdict"] == "named"}
        controls = {rid for rid in named if rid.startswith("ctl:")}
        self.assertTrue(controls)
        self.assertEqual((ev["summary"]["controls"]["named"], ev["summary"]["capabilities"]["named"]),
                         (len(controls), sum(1 for c in cat["capabilities"] if c["control"] in controls)))

    def test_a_verdict_is_kept_at_its_best(self) -> None:
        ev = coverage.Evidence("krux")
        control = next(c["id"] for c in ev.cat["controls"] if any(cap["control"] == c["id"] for cap in ev.cat["capabilities"]))
        cap = next(c["id"] for c in ev.cat["capabilities"] if c["control"] == control)
        for story, executor, verdict in (("s1", "sim", "named"), ("s2", "rust", "exercised"), ("s3", "bench", "unreached"), ("s1", "sim", "exercised")):
            ev.mark(control, story, executor, verdict)
        record = {"stories": ["s1", "s2", "s3"], "executors": ["sim", "rust", "bench"], "verdict": "exercised", "basis": []}
        self.assertEqual(ev.reach[control], record)
        self.assertEqual(ev.reach[cap], record, "a capability is reached with its control")
        ev.input(ROOT / "port" / "ledger.json", "why", 3)
        ev.input(ROOT / "nowhere.json", "why", 3)
        self.assertEqual(ev.inputs, [{"path": "port/ledger.json", "sha256": hashlib.sha256((ROOT / "port" / "ledger.json").read_bytes()).hexdigest()[:16], "role": "why", "records": 3}])


# --------------------------------------------------------------------------- the commands and the report
class TheCommandsOnTheTree(unittest.TestCase):
    """``run.py check``, ``run.py coverage --check`` and ``report.build`` over the committed cards, catalogues and
    evidence: no upstream is read."""

    @classmethod
    def setUpClass(cls):
        cls.cards = catalogue.load_cards()

    def say(self, argv: list[str]) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = run.main(argv)
        return rc, out.getvalue()

    def test_check_and_coverage_check(self) -> None:
        self.assertEqual(self.say(["check"]), (0, "catalogues and evidence: OK\n"))
        self.assertEqual(self.say(["check", "--pins"]), (0, "catalogues and evidence: OK\n"))
        self.assertEqual(self.say(["coverage", "--check", "--all"]), (0, "".join(f"{w}: the evidence is what the tree gives\n" for w in WALLETS)))
        rc, said = self.say(["coverage", "--wallet", "krux"])
        self.assertEqual(rc, 0)
        self.assertRegex(said, r"^krux: views \d+/\d+/\d+ of \d+, controls \d+/\d+/\d+ of \d+, capabilities \d+/\d+/\d+ of \d+ \(--write to write it\)\n$")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(catalogue.main([]), 0)
        self.assertEqual(out.getvalue(), "catalogues: OK\n")

    def test_what_validate_evidence_reports(self) -> None:
        ev = json.loads(coverage.path_of("krux").read_text(encoding="utf-8"))
        self.assertEqual(run.validate_evidence(ev, self.cards), [])
        named = next(rid for rid, r in ev["reach"].items() if r["verdict"] == "named")
        bad = copy.deepcopy(ev)
        bad["kind"], bad["upstream"]["commit"] = "catalogue", "0" * 40
        bad["reach"]["ctl:Nope:x"] = {"stories": [], "executors": [], "verdict": "verified"}
        bad["reach"][named]["verdict"] = "verified"
        self.assertEqual(sorted(run.validate_evidence(bad, self.cards)), sorted([
            "evidence krux: schema/kind is 'wallet-catalogue/1'/'catalogue'",
            f"evidence krux: names the pin {'0' * 40}, the card {self.cards['wallets']['krux']['commit']}",
            f"evidence krux: {named} has the verdict 'verified'",
            "evidence krux: reaches ctl:Nope:x, which the catalogue does not have",
            "evidence krux: ctl:Nope:x has the verdict 'verified'"]))
        self.assertEqual(run.validate_evidence({"wallet": "nosuch"}, self.cards), ["evidence nosuch: schema/kind is None/None", "evidence: unknown wallet nosuch"])

    def test_the_report_is_read_from_the_files(self) -> None:
        text = report.build(self.cards)
        self.assertIn("| wallet | upstream | pin | licence | language | toolkit | inputs |", text)
        krux, specter = self.cards["wallets"]["krux"], self.cards["wallets"]["specter-diy"]
        self.assertIn(f"| krux | `selfcustody/krux` | `{krux['commit'][:12]}` (v26.11.0) | MIT |", text)
        self.assertIn(f"| specter-diy | `cryptoadvance/specter-diy` | `{specter['commit'][:12]}` | MIT |", text)
        counts = [catalogue.load(w)["counts"]["views"] for w in WALLETS]
        self.assertIn("| views: screens, pages, views | " + " | ".join(map(str, counts)) + " |", text)
        cells = []
        for w in WALLETS:
            s = json.loads(coverage.path_of(w).read_text(encoding="utf-8"))["summary"]["controls"]
            cells.append(f"{s['exercised']} / {s['named']} / {s['unreached']} of {s['total']}")
        self.assertIn("| controls exercised / named / unreached | " + " | ".join(cells) + " |", text)
        with tempfile.TemporaryDirectory() as tmp:
            path = report.write(Path(tmp) / "nested" / "report.md", text)
            self.assertEqual(path.read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
