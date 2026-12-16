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


if __name__ == "__main__":
    unittest.main()
