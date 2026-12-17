#!/usr/bin/env python3
"""Tests of what the legacy map attributes to an item of the legacy (tools/legacy_map.py).

  .venv/bin/python tools/test_legacy_map.py
  .venv/bin/python -m unittest -v tools/test_legacy_map.py

Five classes of the legacy firmware are named App (backup, bip85, compatibility, getrandom,
label). The map told a class by its name alone, so four of them were not items of the map,
and the rows of the spec that cite bip85.py and backup.py were counted for the label app
(#442). A class is told apart by its file and its name here, and a host command is an item's
by the line the spec cites and by the app the spec names, which is the `name` the class of
the legacy declares. The first tests hold a small inventory where two classes share a name;
the last ones, the tree of the repository as it is.
"""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import legacy_map  # noqa: E402


def method(name: str, line: int, gui: list | None = None) -> dict:
    return {"name": name, "line": line, "async": False, "args": ["self"], "doc": None, "gui_calls": gui or []}


def app(path: str, line: int, name: str | None, menu_line: int | None) -> dict:
    """One module of an inventory: a class App that descends from BaseApp, as the legacy's apps do."""
    methods = [method("__init__", line + 2)]
    if menu_line is not None:
        methods.append(method("menu", menu_line, [{"line": menu_line + 1, "call": "menu", "args": [], "source": f"{path}:{menu_line + 1}"}]))
    attributes = {"name": name, "prefixes": [None]} if name else {}
    return {"path": path, "lines": line + 40, "classes": [{"name": "App", "line": line, "bases": ["BaseApp"], "doc": None,
            "methods": methods, "attributes": attributes}], "functions": [], "gui_calls": []}


INVENTORY = {"legacy_commit": "0" * 40, "legacy_root": "/ nowhere", "module_count": 4, "function_count": 7, "gui_call_count": 1,
             "modules": [app("src/apps/first.py", 12, "first", 20), app("src/apps/second.py", 12, "second", 20),
                         app("src/apps/third.py", 30, None, None),
                         {"path": "src/gui/screens/alert.py", "lines": 27, "classes": [{"name": "Alert", "line": 5, "bases": ["Screen"],
                          "doc": None, "methods": [method("__init__", 6)], "attributes": {}}], "functions": [], "gui_calls": []}]}


class TwoClassesNamedApp(unittest.TestCase):
    def setUp(self) -> None:
        self.items, self.index = legacy_map.legacy_items(copy.deepcopy(INVENTORY))
        self.by_id = {it["id"]: it for it in self.items}

    def test_each_class_is_one_item_by_its_file_and_its_name(self) -> None:
        self.assertEqual({"src/apps/first.py:App", "src/apps/second.py:App", "src/apps/third.py:App",
                          "src/gui/screens/alert.py:Alert"},
                         {i for i, it in self.by_id.items() if it["kind"] in ("app", "screen")})
        self.assertEqual(self.by_id["src/apps/second.py:App"]["kind"], "app")
        self.assertEqual(self.by_id["src/gui/screens/alert.py:Alert"]["kind"], "screen")

    def test_the_menu_of_each_class_is_an_item(self) -> None:
        self.assertEqual({"src/apps/first.py:App.menu", "src/apps/second.py:App.menu"},
                         {i for i in self.by_id if self.by_id[i]["kind"] == "menu"})

    def test_a_citation_is_resolved_to_the_class_of_the_file_it_names(self) -> None:
        for path in ("src/apps/first.py", "src/apps/second.py"):
            cls, meth = legacy_map.resolve(f"{path}:25 (App.menu)", self.index)
            self.assertEqual((cls["file"], cls["name"], meth["name"]), (path, "App", "menu"))

    def test_a_citation_above_every_class_resolves_to_nothing(self) -> None:
        self.assertEqual(legacy_map.resolve("src/apps/first.py:3", self.index), (None, None))
        self.assertEqual(legacy_map.resolve("src/apps/nowhere.py:25", self.index), (None, None))

    def test_a_line_of_the_class_body_in_no_method_is_told_by_the_symbol_of_the_citation(self) -> None:
        cls, meth = legacy_map.resolve("src/apps/first.py:13 (App.menu)", self.index)
        self.assertEqual((cls["file"], cls["name"], meth["name"]), ("src/apps/first.py", "App", "menu"))
        self.assertEqual(legacy_map.resolve("src/apps/first.py:13", self.index)[1], None)

    def test_descendants_are_found_by_the_names_of_the_bases(self) -> None:
        self.assertEqual(legacy_map.descendants(self.index["classes"], "BaseApp"),
                         {"src/apps/first.py:App", "src/apps/second.py:App", "src/apps/third.py:App"})
        self.assertEqual(legacy_map.descendants(self.index["classes"], "Screen"), {"src/gui/screens/alert.py:Alert"})
        self.assertEqual(legacy_map.descendants(self.index["classes"], "Alert"), set())


class HostCommandsOfTheTree(unittest.TestCase):
    """The tree of the repository: what the map gives the apps of the legacy that are named App."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.map = legacy_map.build()
        cls.items = {it["id"]: it for it in cls.map["areas"]["ux"]}
        cls.inventory = json.loads((legacy_map.ROOT / "spec" / "legacy" / "inventory.json").read_text(encoding="utf-8"))

    def test_every_class_that_descends_from_screen_or_baseapp_is_one_item(self) -> None:
        classes = [f"{m['path']}:{c['name']}" for m in self.inventory["modules"] for c in m["classes"]]
        self.assertEqual(self.map["summary"]["by_kind"]["screen"]["total"] + self.map["summary"]["by_kind"]["app"]["total"],
                         self.map["legacy"]["screens"] + self.map["legacy"]["apps"])
        for item_id in ("src/apps/backup.py:App", "src/apps/bip85.py:App", "src/apps/compatibility.py:App",
                        "src/apps/getrandom.py:App", "src/apps/label.py:App", "src/apps/bip85.py:App.menu"):
            self.assertIn(item_id, self.items, "the legacy has it, the map must")
        self.assertEqual(len(classes), len({c for c in classes}), "no two classes of the legacy share a file and a name")

    def test_no_item_holds_a_row_that_cites_another_file(self) -> None:
        """A row of the spec is an item's through a citation: the file the citation names is the item's file."""
        spec = legacy_map.load_spec()
        rows = [(st.get("source", ""), sid) for sid, st in spec["states"].items()]
        rows += [(t.get("source", ""), f"{t['from']}: {t.get('do')} {t.get('arg')}") for t in spec["transitions"]]
        cited_files: dict[str, set[str]] = {}
        for citation, row in rows:
            m = legacy_map.CITATION.match(citation or "")
            if m:
                cited_files.setdefault(row, set()).add(m["path"])
        for item_id, item in self.items.items():
            if item["kind"] not in ("app", "screen"):
                continue
            for row in item["spec"]["states"] + item["spec"]["transitions"]:
                if row in cited_files:
                    self.assertIn(item["legacy"]["file"], cited_files[row],
                                  f"{item_id} holds {row}, which cites {sorted(cited_files[row])}")

    def test_the_rows_that_cite_bip85_are_the_bip85_app_s(self) -> None:
        bip85 = self.items["src/apps/bip85.py:App"]["spec"]["states"]
        self.assertIn("bip85.menu", bip85)
        self.assertIn("bip85.entropy", bip85)
        self.assertEqual(self.items["src/apps/bip85.py:App.menu"]["spec"]["states"], bip85)
        label = self.items["src/apps/label.py:App"]["spec"]
        self.assertEqual(label["states"], ["prompt.setlabel"])
        self.assertFalse(set(label["states"]) & set(bip85), "the label app holds no row of bip85")
        self.assertEqual(label["stories"], ["host.setlabel"])
        self.assertIn("prompt.backup", self.items["src/apps/backup.py:App"]["spec"]["states"])

    def test_a_host_command_is_attributed_by_the_app_the_spec_names(self) -> None:
        spec = legacy_map.load_spec()
        commands = {cid for cid, cmd in spec["commands"].items() if cmd.get("app") == "random"}
        self.assertEqual(commands, {"getrandom"})
        self.assertIn("getrandom", self.items["src/apps/getrandom.py:App"]["spec"]["commands"])
        self.assertEqual(self.items["src/apps/getrandom.py:App"]["spec"]["commands"], ["getrandom"])
        self.assertEqual(self.items["src/apps/label.py:App"]["spec"]["commands"], ["getlabel", "setlabel"])
        compat = self.items["src/apps/compatibility.py:App"]
        self.assertEqual(compat["spec"]["commands"], ["coldcard / specter / bluewallet exports"],
                         "its row cites no line, so the app it names is the only way to the class")
        self.assertEqual((compat["status"], compat["spec"]["stories"]), ("specified", []),
                         "specified by its command, which no story sends (tools/obligations.py: a host command no story sends)")
        self.assertEqual(self.items["src/apps/getrandom.py:App"]["spec"]["stories"], ["host.getrandom"])

    def test_the_app_that_no_row_of_the_port_map_proves_is_not_done(self) -> None:
        port_map = json.loads(legacy_map.PORT_MAP.read_text(encoding="utf-8"))
        for item_id, item in self.items.items():
            for table, row_id in [("states", s) for s in item["spec"]["states"]] + [("commands", c) for c in item["spec"]["commands"]]:
                self.assertIn(f"{table}:{row_id}", item["new"]["port_map"])
                self.assertEqual(item["new"]["port_map"][f"{table}:{row_id}"], legacy_map.row_status(port_map[table].get(row_id), set(item["spec"]["stories"]) | {"x"}))

    def test_every_command_is_one_app_s(self) -> None:
        held = Counter(c for it in self.items.values() if it["kind"] == "app" for c in it["spec"]["commands"])
        spec = legacy_map.load_spec()
        apps_of_spec = {cmd.get("app") for cmd in spec["commands"].values()}
        self.assertTrue(all(cid in spec["commands"] for cid in held))
        for cid, cmd in spec["commands"].items():
            if cmd.get("app") in apps_of_spec - {"(root)", "(root, cross-app only)", "wallets (liquid)"}:
                self.assertGreaterEqual(held[cid], 1, f"no app of the legacy is the item of the command {cid}")


def site(line: int, call: str, screen: str | None = "Alert", kind: str = "screen", texts: dict | None = None) -> dict:
    """One GUI call of an inventory, as tools/extract_inventory.py records it."""
    return {"line": line, "kind": kind, "call": call, "screen": screen, "texts": texts or {}, "source": f"src/{line}"}


def module(path: str, cls: str | None, bases: list, methods: list, functions: list | None = None) -> dict:
    classes = [{"name": cls, "line": 3, "bases": bases, "doc": None, "attributes": {}, "methods": methods}] if cls else []
    return {"path": path, "lines": 99, "classes": classes, "functions": functions or [], "gui_calls": []}


DEMO = "src/apps/demo.py"
GUI = "src/gui/async_gui.py"
LIQUID = "src/apps/wallets/liquid/manager.py"
SITES = {"modules": [
    module(DEMO, "App", ["BaseApp"], [
        method("menu", 10, [site(11, "menu", "Menu", texts={"title": "What do you want to do?"}),
                            site(12, "alert", texts={"title": "Error!", "message": "Failed!"}),
                            site(13, "show", None, "presenting"), site(14, "communicate", None, "cross-app")]),
        method("wipe", 20, [site(21, "Prompt", "Prompt", texts={"title": "Wipe the device?"}),
                            site(22, "show_loader", "show_loader", texts={"title": "Wiping the device..."})]),
        method("quiet", 30, [site(31, "alert", texts={"title": "Tada!"})])]),
    module(GUI, "AsyncGUI", [], [method("alert", 10, [site(11, "Alert")])]),
    module(LIQUID, "LWalletManager", ["BaseApp"], [method("menu", 10, [site(11, "menu", "Menu", texts={"title": "Liquid"})])]),
    module("src/specter.py", None, [], [], [method("standalone", 50, [site(51, "alert", texts={"title": "Hello", "message": "From a function"})])]),
]}


def cites(states=(), menus=(), templates=(), commands=(), transitions=()) -> dict:
    return {"state": list(states), "menu": list(menus), "template": list(templates), "command": list(commands),
            "transition": list(transitions)}


CITES = {(DEMO, "App", "menu"): cites(["demo.menu", "alert.failed"]),
         (DEMO, "App", "wipe"): cites(["prompt.wipe"]),
         (DEMO, "App", "quiet"): cites(menus=["settings.device"]),
         (GUI, "AsyncGUI", "alert"): cites(templates=["alert"]),
         (LIQUID, "LWalletManager", "menu"): cites(["liquid.menu"])}
STATES = {"demo.menu": {"title": "What do you want to do?", "note": None, "message": None, "buttons": ["One", "Close"]},
          "alert.failed": {"title": "Error!", "note": None, "message": "Failed!", "buttons": ["OK"]},
          "prompt.wipe": {"title": "Wipe?", "note": None, "message": None, "buttons": ["Yes", "No"]},
          "liquid.menu": {"title": "Liquid", "note": None, "message": None, "buttons": []},
          "placeholder": {"title": "{{error}}", "note": None, "message": None, "buttons": []}}
MENUS = {"demo.pick": {"title": "Select the key", "note": None, "items": []}}
STATES["pick.state"] = {"title": None, "note": None, "message": None, "buttons": [], "menu": "demo.pick"}
SPEC = {"states": STATES, "menus": {"menus": MENUS}}
STORIES = {"demo.menu": ["story.a"], "alert.failed": ["story.b"]}


class TheScreensOfTheLegacy(unittest.TestCase):
    """Of the 221 GUI calls of the legacy 173 open a screen. Each is one row of the map, with the
    spec states cited in the function it is in and the stories that show one of them."""

    def setUp(self) -> None:
        self.block = legacy_map.screen_rows(copy.deepcopy(SITES), copy.deepcopy(CITES), SPEC, STORIES)
        self.rows = {(r["file"], r["line"]): r for r in self.block["rows"]}

    def test_a_row_for_each_call_that_opens_a_screen_and_no_other(self) -> None:
        self.assertEqual(self.block["total"], 8)
        self.assertEqual(set(self.rows), {(DEMO, 11), (DEMO, 12), (DEMO, 21), (DEMO, 22), (DEMO, 31), (GUI, 11), (LIQUID, 11),
                                          ("src/specter.py", 51)})

    def test_what_a_row_says(self) -> None:
        r = self.rows[(DEMO, 12)]
        self.assertEqual((r["file"], r["line"], r["call"], r["screen"], r["in"]), (DEMO, 12, "alert", "Alert", f"{DEMO}:App.menu"))
        self.assertEqual(r["texts"], {"title": "Error!", "message": "Failed!"})
        self.assertEqual((r["states"], r["stories"], r["status"]), (["alert.failed", "demo.menu"], ["story.a", "story.b"], "reached"),
                         "the states are the ones cited in the function the call is in")
        self.assertEqual(self.rows[("src/specter.py", 51)]["in"], "src/specter.py:standalone")

    def test_the_status_of_each(self) -> None:
        self.assertEqual({k: r["status"] for k, r in self.rows.items()}, {
            (DEMO, 11): "reached", (DEMO, 12): "reached",
            (DEMO, 21): "specified", (DEMO, 22): "specified",     # cited by a state, no story shows it
            (DEMO, 31): "cited",                                  # the function is cited by a menu only
            (GUI, 11): "template",                                # the GUI layer's own implementation
            (LIQUID, 11): "out of scope",                         # Liquid, D14
            ("src/specter.py", 51): "uncited"})
        self.assertEqual(self.block["by_status"], {"reached": 2, "specified": 2, "cited": 1, "uncited": 1, "template": 1, "out of scope": 1})
        self.assertEqual(set(self.block["by_status"]), set(legacy_map.SCREEN_LEGEND))
        self.assertEqual(sum(self.block["by_status"].values()), self.block["total"])

    def test_the_loader_is_told_apart(self) -> None:
        self.assertEqual(self.block["loaders"]["total"], 1)
        self.assertEqual({s: n for s, n in self.block["loaders"]["by_status"].items() if n}, {"specified": 1})
        self.assertEqual(set(self.block["loaders"]["by_status"]), set(legacy_map.SCREEN_LEGEND))
        self.assertEqual(self.rows[(DEMO, 22)]["loader"], True)

    def test_the_texts_a_call_passes_against_the_states_of_its_function(self) -> None:
        verdict = {(DEMO, 11): True, (DEMO, 12): True, (DEMO, 21): False, (DEMO, 22): False, (DEMO, 31): None,
                   (GUI, 11): None, (LIQUID, 11): True, ("src/specter.py", 51): None}
        self.assertEqual({k: r["texts_match"] for k, r in self.rows.items()}, verdict)
        self.assertEqual(self.block["texts"], {"comparable": 5, "match": 3, "differ": 2, "not_comparable": 3})

    def test_the_texts_compare_without_case_whitespace_or_end_punctuation(self) -> None:
        self.assertEqual(legacy_map.norm("  Wipe   the Device? "), "wipe the device")
        self.assertEqual(legacy_map.norm("Error!"), legacy_map.norm("error !"))

    def test_a_placeholder_of_the_spec_agrees_with_any_text(self) -> None:
        block = legacy_map.screen_rows(copy.deepcopy(SITES), {(DEMO, "App", "quiet"): cites(["placeholder"])}, SPEC, {})
        row = next(r for r in block["rows"] if (r["file"], r["line"]) == (DEMO, 31))
        self.assertEqual((row["status"], row["texts_match"]), ("specified", True))

    def test_a_menu_state_shows_the_title_of_its_menu(self) -> None:
        """A menu state of the spec has no title of its own: the title and the note are its menu's."""
        self.assertEqual(legacy_map.shown_by("pick.state", SPEC), {"title": "Select the key"})
        self.assertEqual(legacy_map.shown_by("alert.failed", SPEC), {"title": "Error!", "message": "Failed!"})
        inv = copy.deepcopy(SITES)
        inv["modules"][0]["classes"][0]["methods"][2]["gui_calls"] = [
            {"line": 31, "kind": "screen", "call": "Menu", "screen": "Menu", "texts": {"title": "select the key"}, "source": ""}]
        block = legacy_map.screen_rows(inv, {(DEMO, "App", "quiet"): cites(["pick.state"])}, SPEC, {})
        row = next(r for r in block["rows"] if (r["file"], r["line"]) == (DEMO, 31))
        self.assertEqual((row["status"], row["texts_match"]), ("specified", True))
        by_menu = legacy_map.screen_rows(inv, {(DEMO, "App", "quiet"): cites(menus=["demo.pick"])}, SPEC, {})
        row = next(r for r in by_menu["rows"] if (r["file"], r["line"]) == (DEMO, 31))
        self.assertEqual((row["status"], row["texts_match"]), ("cited", True), "a menu of the function shows these words")

    def test_a_call_whose_texts_are_variables_is_not_compared(self) -> None:
        """Nothing to compare is not a match: it is not counted either way."""
        block = legacy_map.screen_rows(copy.deepcopy(SITES), {(DEMO, "App", "wipe"): cites(["prompt.wipe"])}, SPEC, {})
        row = next(r for r in block["rows"] if (r["file"], r["line"]) == (DEMO, 21))
        self.assertEqual((row["status"], row["texts_match"]), ("specified", False), "the words differ from the state's")
        plain = legacy_map.screen_rows(copy.deepcopy(SITES), {(GUI, "AsyncGUI", "alert"): cites(["prompt.wipe"])}, SPEC, {})
        self.assertIsNone(next(r for r in plain["rows"] if (r["file"], r["line"]) == (GUI, 11))["texts_match"])
        self.assertEqual(block["texts"], {"comparable": 2, "match": 0, "differ": 2, "not_comparable": 6})

    def test_on_the_tree_every_screen_of_the_legacy_is_a_row(self) -> None:
        m = legacy_map.build()
        inv = json.loads((legacy_map.ROOT / "spec" / "legacy" / "inventory.json").read_text(encoding="utf-8"))
        sites = [g for mod in inv["modules"] for g in mod["gui_calls"] if g["kind"] == "screen"]
        block = m["screens"]
        self.assertEqual(block["total"], len(sites))
        self.assertEqual(len(block["rows"]), len(sites))
        self.assertEqual(sum(block["by_status"].values()), block["total"])
        self.assertEqual(sum(block["loaders"]["by_status"].values()), block["loaders"]["total"])
        functions = {(mod["path"], c["name"], mt["name"]) for mod in inv["modules"] for c in mod["classes"] for mt in c["methods"]}
        functions |= {(mod["path"], None, f["name"]) for mod in inv["modules"] for f in mod["functions"]}
        for row in block["rows"]:
            path, _, rest = row["in"].rpartition(":")
            self.assertIn((path, *rest.rsplit(".", 1)) if "." in rest else (path, None, rest), functions, row["in"])
        self.assertNotIn("screens", m["summary"], "the totals are in the block; the summary stays as the ledger's lines are")


if __name__ == "__main__":
    unittest.main()
