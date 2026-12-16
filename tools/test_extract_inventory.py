#!/usr/bin/env python3
"""Tests of the legacy inventory (tools/extract_inventory.py).

  .venv/bin/python tools/test_extract_inventory.py
  .venv/bin/python -m unittest -v tools/test_extract_inventory.py

They hold a small legacy tree, written here and committed in a temporary directory so that
it has a commit; the repository is not read. The tree gives what the tests hold it to: a
GUI call site is counted once, a byte string of a class is kept as text, every function
has an end line and a fingerprint, every string says what it is for, and `--check` tells
the committed files from what the tree gives.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import extract_inventory as X  # noqa: E402

APP = '''"""The base of every app."""


class BaseApp:
    name = None


class Screen:
    pass
'''

DEMO = '''"""Demo app."""
from .app import BaseApp


class Wallet:
    async def show(self, owner):
        return "Not shown either"


class App(BaseApp):
    """One app, with its prefix said as bytes, as the legacy's apps say it."""

    name = "demo"
    prefixes = [b"demo"]

    async def menu(self):
        """The menu of the app."""
        w = Wallet()
        await w.show(self)
        await self.gui.menu([(1, "Do it")], title="Pick one", note="A note")
        self.gui.error("Failed!")

    def helper(self, value=None):
        return "Not shown"

    def open(self):
        self.show_loader("Working...")
        return self.menu()


async def loose(self):
    """A function of the module."""
    await self.show(Alert(title="Broke", button_text="Retry"))
    await self.communicate("wallets", "listwallets")
    menu("Pick one")
    return "Not shown either"
'''

GUI = '''"""The GUI of the device."""


class AsyncGUI:
    async def menu(self, buttons, title="What do you want to do?", note=None):
        menu = Menu(buttons=buttons, title=title, note=note)
        return await menu.result()

    async def error(self, msg, popup=False):
        alert = Alert("Error!", msg, button_text="OK")
        return await alert.result()

    def show_loader(self, text=None, title=None):
        pass
'''

SCREEN = '''from .screen import Screen


class Alert(Screen):
    def __init__(self, title, message, button_text="OK", note=None):
        super().__init__()
'''

ENV = {"HOME": "/", "PATH": "/usr/bin:/bin", "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@nowhere",
       "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@nowhere", "GIT_CONFIG_GLOBAL": "/dev/null",
       "GIT_CONFIG_SYSTEM": "/dev/null"}


def commit(root: Path) -> str:
    git = ["git", "-C", str(root)]
    if not (root / ".git").exists():
        subprocess.run(git + ["init", "-q"], check=True, env=ENV)
    subprocess.run(git + ["add", "-A"], check=True, env=ENV)
    subprocess.run(git + ["-c", "user.name=test", "-c", "user.email=test@nowhere", "commit", "-q", "-m", "tree",
                          "--allow-empty"], check=True, env=ENV)
    return subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def line_of(text: str, snippet: str, nth: int = 1) -> int:
    """The line of the nth occurrence of a snippet in a text of the fixture."""
    at = -1
    for _ in range(nth):
        at = text.index(snippet, at + 1)
    return text[:at].count("\n") + 1


class Tree:
    """A legacy tree with a commit, in a temporary directory."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "src" / "apps").mkdir(parents=True)
        (root / "src" / "app.py").write_text(APP, encoding="utf-8")
        (root / "src" / "apps" / "demo.py").write_text(DEMO, encoding="utf-8")
        (root / "src" / "gui" / "screens").mkdir(parents=True)
        (root / "src" / "gui" / "async_gui.py").write_text(GUI, encoding="utf-8")
        (root / "src" / "gui" / "screens" / "alert.py").write_text(SCREEN, encoding="utf-8")
        (root / "src" / "__pycache__").mkdir()
        (root / "src" / "__pycache__" / "demo.pyc").write_bytes(b"not a module")
        self.commit()

    def commit(self) -> str:
        return commit(self.root)

    def module(self, inv: dict, path: str = "src/apps/demo.py") -> dict:
        return next(m for m in inv["modules"] if m["path"] == path)

    def class_of(self, inv: dict, name: str) -> dict:
        return next(c for c in self.module(inv)["classes"] if c["name"] == name)

    def method(self, inv: dict, name: str) -> dict:
        return next(mt for c in self.module(inv)["classes"] for mt in c["methods"] if mt["name"] == name)


class TheTree(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.legacy = Path(tmp.name) / "legacy"
        self.tree = Tree(self.legacy)
        self.given = X.build(self.legacy)
        self.inv = self.given["inventory"]

    def test_the_commit_of_the_tree_is_its_own(self) -> None:
        head = subprocess.run(["git", "-C", str(self.legacy), "rev-parse", "HEAD"], capture_output=True, text=True,
                              env=ENV).stdout.strip()
        self.assertEqual(self.inv["legacy_commit"], head)
        self.assertEqual(self.given["strings"]["legacy_commit"], head)

    def test_a_module_once_and_no_bytecode(self) -> None:
        self.assertEqual([m["path"] for m in self.inv["modules"]],
                         ["src/app.py", "src/apps/demo.py", "src/gui/async_gui.py", "src/gui/screens/alert.py"])
        self.assertEqual(self.inv["module_count"], 4)
        self.assertEqual(self.inv["function_count"], 9)

    def test_a_gui_call_is_counted_once_and_tells_its_kind(self) -> None:
        """The inventory said 442 sites of a tree of 221: each was in its function and once more in
        its module. Of the tree's 221 GUI calls, 42 only present a screen built at another call
        and 6 call another app -- and 11 were no GUI calls: methods of an app, a keystore or a
        screen that share a name with a method of the GUI (`self.manager.menu(...)`,
        `scr.show_loader(...)`, `w.show(...)`)."""
        self.assertEqual(self.inv["gui_call_count"], 8)
        self.assertEqual(self.inv["gui_calls_by_kind"], {"screen": 6, "presenting": 1, "cross-app": 1})
        l = lambda snippet: line_of(DEMO, snippet)  # noqa: E731
        self.assertEqual([(g["line"], g["kind"], g["call"]) for g in self.tree.module(self.inv)["gui_calls"]],
                         [(l("self.gui.menu"), "screen", "menu"), (l("self.gui.error"), "screen", "error"),
                          (l("self.show_loader"), "screen", "show_loader"), (l("Alert(title="), "screen", "Alert"),
                          (l("Alert(title="), "presenting", "show"), (l("self.communicate"), "cross-app", "communicate")],
                         "by line, each once")
        self.assertEqual(self.tree.method(self.inv, "helper")["gui_calls"], [])
        self.assertEqual([(g["line"], g["kind"], g["call"]) for g in self.tree.method(self.inv, "menu")["gui_calls"]],
                         [(l("self.gui.menu"), "screen", "menu"), (l("self.gui.error"), "screen", "error")])
        self.assertEqual([(g["line"], g["kind"]) for g in self.tree.method(self.inv, "open")["gui_calls"]],
                         [(l("self.show_loader"), "screen")], "self.menu() is the app's own menu, not a screen")
        gui = self.tree.module(self.inv, "src/gui/async_gui.py")
        self.assertEqual([(g["line"], g["kind"], g["call"], g["screen"]) for g in gui["gui_calls"]],
                         [(line_of(GUI, "Menu(buttons="), "screen", "Menu", "Menu"), (line_of(GUI, 'Alert("Error!"'), "screen", "Alert", "Alert")])

    def test_what_a_call_site_says(self) -> None:
        """A call's texts by what they are, with those the GUI layer gives itself: error(msg) opens
        an Alert titled "Error!" with the button "OK"."""
        menu, error, loader, broke, _, _ = self.tree.module(self.inv)["gui_calls"]
        self.assertEqual((loader["screen"], loader["texts"]), ("show_loader", {"text": "Working..."}),
                         "the root gives apps their show_loader: the loader is the GUI's")
        self.assertEqual(menu["texts"], {"buttons": ["Do it"], "title": "Pick one", "note": "A note"})
        self.assertEqual((error["call"], error["screen"], error["texts"]), ("error", "Alert", {"title": "Error!", "message": "Failed!", "buttons": ["OK"]}))
        self.assertEqual((broke["call"], broke["screen"], broke["texts"]), ("Alert", "Alert", {"title": "Broke", "buttons": ["Retry"]}))
        self.assertEqual((menu["source"], menu["kind"]), ("src/apps/demo.py:20", "screen"))

    def test_a_byte_string_of_a_class_is_kept_as_text(self) -> None:
        app = self.tree.class_of(self.inv, "App")
        self.assertEqual(app["attributes"], {"name": "demo", "prefixes": ["demo"]})
        base = next(c for m in self.inv["modules"] for c in m["classes"] if c["name"] == "BaseApp")
        self.assertEqual(base["attributes"], {"name": None})

    def test_every_function_and_class_has_an_end_line(self) -> None:
        l = lambda snippet, nth=1: line_of(DEMO, snippet, nth)  # noqa: E731
        self.assertEqual((self.tree.method(self.inv, "helper")["line"], self.tree.method(self.inv, "helper")["end"]),
                         (l("    def helper"), l('return "Not shown"\n')))
        self.assertEqual((self.tree.method(self.inv, "menu")["line"], self.tree.method(self.inv, "menu")["end"]),
                         (l("    async def menu"), l("self.gui.error")))
        self.assertEqual((self.tree.class_of(self.inv, "App")["line"], self.tree.class_of(self.inv, "App")["end"]),
                         (l("class App"), l("return self.menu()")))
        loose = self.tree.module(self.inv)["functions"][0]
        self.assertEqual((loose["line"], loose["end"]), (l("async def loose"), l("Not shown either", 2)))
        self.assertEqual(self.tree.module(self.inv)["lines"], len(DEMO.splitlines()))

    def test_every_function_has_a_fingerprint(self) -> None:
        sixteen = re.compile(r"^[0-9a-f]{16}$")
        for name in ("helper", "menu"):
            self.assertRegex(self.tree.method(self.inv, name)["fingerprint"], sixteen)
        self.assertRegex(self.tree.module(self.inv)["functions"][0]["fingerprint"], sixteen)
        self.assertNotEqual(self.tree.method(self.inv, "helper")["fingerprint"], self.tree.method(self.inv, "menu")["fingerprint"])
        self.assertRegex(self.tree.module(self.inv)["digest"], sixteen)
        self.assertNotEqual(self.tree.module(self.inv)["digest"], self.tree.module(self.inv, "src/app.py")["digest"])

    def test_the_fingerprint_follows_the_function_and_nothing_else(self) -> None:
        other = Path(self.legacy).with_name("other")
        shutil.copytree(self.legacy, other, ignore=shutil.ignore_patterns(".git"))
        (other / "src" / "apps" / "demo.py").write_text(DEMO.replace('return "Not shown"', 'value = "changed"\n        return "Not shown"'),
                                                         encoding="utf-8")   # one statement more in two functions
        commit(other)
        inv2 = X.build(other)["inventory"]
        tree2 = Tree.__new__(Tree)
        tree2.module = Tree.module.__get__(tree2)
        tree2.method = Tree.method.__get__(tree2)
        self.assertNotEqual(tree2.method(inv2, "helper")["fingerprint"], self.tree.method(self.inv, "helper")["fingerprint"])
        self.assertEqual(tree2.method(inv2, "menu")["fingerprint"], self.tree.method(self.inv, "menu")["fingerprint"])
        self.assertNotEqual(tree2.module(inv2)["digest"], self.tree.module(self.inv)["digest"])
        self.assertEqual(tree2.module(inv2, "src/app.py")["digest"], self.tree.module(self.inv, "src/app.py")["digest"])
        self.assertNotEqual(inv2["legacy_commit"], self.inv["legacy_commit"])


class TheStrings(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.legacy = Path(tmp.name) / "legacy"
        Tree(self.legacy)
        strings = X.build(self.legacy)["strings"]
        self.assertEqual(strings["count"], len(strings["strings"]))
        self.kinds = {(s["source"], s["text"]): s["kind"] for s in strings["strings"]}

    def test_every_string_says_what_it_is_for(self) -> None:
        self.assertEqual(self.kinds, {
            ("src/app.py:1", "The base of every app."): "doc",
            ("src/apps/demo.py:1", "Demo app."): "doc",
            ("src/apps/demo.py:7", "Not shown either"): "text",
            ("src/apps/demo.py:11", "One app, with its prefix said as bytes, as the legacy's apps say it."): "doc",
            ("src/apps/demo.py:17", "The menu of the app."): "doc",
            ("src/apps/demo.py:20", "Pick one"): "gui",
            ("src/apps/demo.py:20", "A note"): "gui",
            ("src/apps/demo.py:20", "Do it"): "gui",
            ("src/apps/demo.py:21", "Failed!"): "gui",
            ("src/apps/demo.py:24", "Not shown"): "text",
            ("src/apps/demo.py:27", "Working..."): "gui",
            ("src/apps/demo.py:32", "A function of the module."): "doc",
            ("src/apps/demo.py:33", "Broke"): "gui",
            ("src/apps/demo.py:33", "Retry"): "gui",
            ("src/apps/demo.py:35", "Pick one"): "text",
            ("src/apps/demo.py:36", "Not shown either"): "text",
            ("src/gui/async_gui.py:1", "The GUI of the device."): "doc",
            ("src/gui/async_gui.py:5", "What do you want to do?"): "text",
            ("src/gui/async_gui.py:10", "Error!"): "gui",
            ("src/gui/async_gui.py:10", "OK"): "gui",
        })

    def test_a_word_of_a_screen_is_a_text_however_short(self) -> None:
        """The old filter dropped every identifier: a button "Retry" and the "OK" of an alert were not texts."""
        self.assertEqual(self.kinds[("src/apps/demo.py:33", "Retry")], "gui")
        self.assertEqual(self.kinds[("src/gui/async_gui.py:10", "OK")], "gui")
        self.assertNotIn(("src/apps/demo.py:34", "wallets"), self.kinds, "the argument of a cross-app call is not a text")

    def test_a_tree_gives_the_same_file_twice(self) -> None:
        self.assertEqual(X.render(X.build(self.legacy)["strings"]), X.render(X.build(self.legacy)["strings"]))


class TheCheck(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.legacy = self.base / "legacy"
        self.tree = Tree(self.legacy)
        self.out = self.base / "spec" / "legacy"
        self.assertEqual(self.invoke([])[0], 0)

    def invoke(self, argv: list[str]) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = X.main(["--legacy-root", str(self.legacy), "--out", str(self.out), *argv])
        return rc, out.getvalue() + err.getvalue()

    def edit(self, name: str, change) -> None:
        path = self.out / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def test_what_the_tree_gives_passes(self) -> None:
        rc, said = self.invoke(["--check"])
        self.assertEqual(rc, 0, said)
        self.assertRegex(said, re.compile(r"^inventory: spec/legacy/inventory\.json is what the tree gives "
                                          r"\(4 modules, 9 functions/methods, 8 GUI calls \(6 open a screen\), commit [0-9a-f]{40}\)\n", re.M))
        self.assertRegex(said, re.compile(r"^strings: spec/legacy/strings\.json is what the tree gives \(20 strings\)", re.M))

    def test_a_root_written_by_hand_is_not_drift(self) -> None:
        """`legacy_root` is where the tree stood on one machine; it compares with nothing."""
        self.edit("inventory.json", lambda d: d.__setitem__("legacy_root", "/somewhere/else"))
        self.assertEqual(self.invoke(["--check"])[0], 0)

    def test_a_number_written_by_hand_is_drift(self) -> None:
        self.edit("inventory.json", lambda d: d.__setitem__("gui_call_count", 99))
        rc, said = self.invoke(["--check"])
        self.assertEqual((rc, "inventory: STALE spec/legacy/inventory.json" in said), (1, True))
        self.assertIn("gui_call_count: the tree gives 8, the file says 99", said)

    def test_a_function_of_the_tree_changed_is_drift(self) -> None:
        (self.legacy / "src" / "apps" / "demo.py").write_text(DEMO.replace("Failed!", "Refused!"), encoding="utf-8")
        self.tree.commit()
        rc, said = self.invoke(["--check"])
        self.assertEqual(rc, 1, said)
        self.assertRegex(said, re.compile(r"legacy_commit: the tree gives [0-9a-f]{40}, the file says [0-9a-f]{40}"))
        self.assertRegex(said, re.compile(r"src/apps/demo\.py:App\.menu: the text of the method differs "
                                          r"\(fingerprint [0-9a-f]{16} in the file, [0-9a-f]{16} in the tree\)"))
        self.assertRegex(said, re.compile(r"src/apps/demo\.py: digest, gui_calls differ"))
        self.assertIn("src/apps/demo.py:21 'Refused!'", said)
        self.assertIn("src/apps/demo.py:21 'Failed!'", said)
        self.invoke([])
        self.assertEqual(self.invoke(["--check"])[0], 0)

    def test_a_file_that_is_not_there_is_drift(self) -> None:
        (self.out / "strings.json").unlink()
        rc, said = self.invoke(["--check"])
        self.assertEqual((rc, said.count("STALE")), (1, 1))
        self.assertIn("strings: STALE spec/legacy/strings.json is not there", said)

    def test_a_module_gone_from_the_tree_is_drift(self) -> None:
        (self.legacy / "src" / "app.py").unlink()
        self.tree.commit()
        rc, said = self.invoke(["--check"])
        self.assertEqual((rc, "src/app.py: in the file, not in the tree" in said), (1, True))
        self.invoke([])
        self.assertEqual(self.invoke(["--check"])[0], 0)


if __name__ == "__main__":
    unittest.main()
