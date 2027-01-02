#!/usr/bin/env python3
"""Tests of the SeedSigner reference tools (tools/seedsigner): the copy is the one its README records, the seven
files compile and import by their path, the story generator gives the committed stories again, the two
inventories read the upstream at its pin, the reference executor runs the journeys of p0, the comparison
compares, and the three pages say where the tools are.

  .venv/bin/python tools/test_seedsigner_tools.py
  .venv/bin/python -m unittest -v tools/test_seedsigner_tools.py

No network, no cargo, and nothing written into the upstream tree: every Python started here runs with ``-B``
(no bytecode beside the tools, nor in the upstream it imports), and the executor's own files go under the
temporary directory of the test, which is the child's ``TMPDIR``.

What skips, with its reason:
- the upstream tree, where ``$SPECTE_UPSTREAM_ROOT/seedsigner/src`` (else
  ``~/.cache/specte-rs/upstreams/seedsigner/src``) is not there, and when ``SEEDSIGNER_UPSTREAM=0``;
- the Python of the upstream's requirements (its ``requirements.txt``): ``make_stories.py`` needs ``embit`` and
  Pillow, ``executor.py`` ``embit``, ``qrcode``, ``urtypes`` and Pillow (the hardware modules are mocked by the
  executor itself). They are looked for in ``SEEDSIGNER_PYTHON`` -- as ``SPECTER_QR_EMBIT_PYTHON`` names a
  Python for ``rust/board/tools/test_qr_evidence.py`` -- else in the interpreter of this test. Where one is
  missing the test skips and names the modules (NOT_RUN on this host): it never fails for a missing dependency,
  and never passes in silence;
- a count the README or docs/seedsigner.md states for the pin (the classes of the AST inventory, the Views of
  the upstream), where the checkout is a git checkout at another commit.

With the libraries present the executor's run of ``p0`` takes ten to thirty seconds (a journey that waits for
hardware takes its limit of fifteen). Without them the file is some eight seconds of a processor: the AST inventory
of the upstream once, and fifteen short processes. Its wall time is the host's load: fourteen to eighteen seconds
under a load of thirty, up to two minutes on eight cores that carried the builds of other lanes.
"""

from __future__ import annotations

import atexit
import base64
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # before a module is loaded by its path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOLS = HERE / "seedsigner"
README = TOOLS / "README.md"
STORIES = ROOT / "spec" / "seedsigner" / "stories"
PIN = "cffdf248151ed1b7fc1984c5ee3aa198db756e3c"
PYFILES = ("ssref/__init__.py", "ssref/executor.py", "ssref/compare.py", "ssref/make_stories.py",
           "scripts/inventory_seedsigner_ast.py", "scripts/inventory_workflows.py")
FILES = PYFILES + ("scripts/cargo-env.sh",)
STORY_FILES = ("p0.json", "p1.json", "p2.json", "fuzz.json")
KEYS = {"UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3"}
# What a tool that imports the upstream needs beyond the mocks it makes and the standard library (README, "What
# it needs").
NEEDS = {"ssref/make_stories.py": ("embit", "PIL"), "ssref/executor.py": ("embit", "qrcode", "urtypes", "PIL")}
# The modules run_story, _install_renderer and _install_screen_capture import after the bootstrap (executor.py).
CHAIN = ("seedsigner.controller", "seedsigner.gui.screens.screen", "seedsigner.models.settings",
         "seedsigner.models.settings_definition", "seedsigner.models.seed_storage", "seedsigner.gui.renderer",
         "seedsigner.gui.keyboard", "seedsigner.views.view")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQFBQEAABqADS54vDNAAAAAElFTkSuQmCC")  # a frame of one pixel
RECORDING = ("error", "frames", "keys_played", "name", "steps", "traceback", "upstream_commit")  # the keys of executor.py's JSON


def _by_file(rel: str):
    """A module of tools/seedsigner, loaded by its file and not by its name (``tools/`` has modules of its own on
    a test's path, and ``scripts/`` is no package): the way tools/test_wallets.py loads tools/wallets."""
    name = "seedsigner_tools_" + rel.removesuffix(".py").replace("/", "_")
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, TOOLS / rel)
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def python(py: str, *args: str) -> list[str]:
    """The command line of a Python that writes no bytecode."""
    return [py, "-B", *args]


def run(argv: list[str], cwd: Path | None = None, tmp: Path | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    """A command a test starts: nothing on its standard input, no bytecode written, and its temporary files under
    ``tmp`` where the test has one."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if tmp is not None:
        env["TMPDIR"] = str(tmp)
    return subprocess.run(argv, cwd=None if cwd is None else str(cwd), env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)


def upstream() -> Path:
    """The SeedSigner checkout on this host (its ``src/`` is what the executor runs); a skip where it is not read."""
    if os.environ.get("SEEDSIGNER_UPSTREAM", "1") == "0":
        raise unittest.SkipTest("SEEDSIGNER_UPSTREAM=0: the upstream tree is not read")
    base = os.environ.get("SPECTE_UPSTREAM_ROOT") or Path.home() / ".cache/specte-rs/upstreams"
    root = Path(base) / "seedsigner"
    if not (root / "src" / "seedsigner" / "controller.py").is_file():
        raise unittest.SkipTest(f"the upstream tree is not at {root / 'src'} (docs/wallets.md, How to run)")
    return root


_HEAD: dict[str, bool | None] = {}


def at_pin(root: Path) -> bool | None:
    """Whether the checkout is a git checkout at the pin; None where it is not a git checkout (an export), or
    where there is no git."""
    if str(root) not in _HEAD:
        done = run(["git", "-C", str(root), "rev-parse", "HEAD"]) if shutil.which("git") else None
        _HEAD[str(root)] = done is not None and done.returncode == 0 and done.stdout.strip() == PIN
        if done is None or done.returncode != 0:
            _HEAD[str(root)] = None
    return _HEAD[str(root)]


def not_at_pin(root: Path) -> unittest.SkipTest:
    return unittest.SkipTest(f"the checkout at {root} is not at the pin {PIN[:12]}: what is read there is not the pin's")


def interpreter() -> str:
    """The Python the tests that import the upstream run with; a skip where it is named and is not there."""
    py = os.environ.get("SEEDSIGNER_PYTHON") or sys.executable
    if py != sys.executable and not Path(py).exists():
        raise unittest.SkipTest(f"SEEDSIGNER_PYTHON: {py} is not there")
    return py


def lacking(py: str, modules: tuple[str, ...]) -> list[str]:
    """The modules ``py`` cannot import, tried in one process of its own (a module that is there and fails on import
    is not lacking: the run of the tool says it)."""
    code = f"import importlib, json\nmissing = []\nfor m in {modules!r}:\n    try:\n        importlib.import_module(m)\n    except ModuleNotFoundError:\n        missing.append(m)\nprint(json.dumps(missing))\n"
    done = run(python(py, "-c", code))
    if done.returncode != 0:
        raise AssertionError(f"{py} could not try {modules}:\n{done.stderr[-2000:]}")
    return json.loads(done.stdout)


def executor_lacks(py: str, src: Path) -> list[str]:
    """The module the executor's own imports stop at in ``py``, after its bootstrap, where that is a missing
    module; a failure of another kind is left to the run itself to say."""
    code = (f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {str(TOOLS)!r}); "
            f"import ssref.executor as ex; ex.bootstrap({str(src)!r})\nfor m in {CHAIN!r}:\n    __import__(m)\n")
    done = run(python(py, "-c", code))
    if done.returncode == 0:
        return []
    named = re.findall(r"No module named '([^']+)'", done.stderr)
    return [named[-1].split(".")[0]] if named else []


def not_run(py: str, modules: list[str]) -> unittest.SkipTest:
    return unittest.SkipTest(f"NOT_RUN on this host: {', '.join(modules)} in {py} "
                             "(SEEDSIGNER_PYTHON names a Python with the upstream's requirements.txt)")


def story_differences(name: str, committed: Path, made: Path) -> tuple[list[str], list[str]]:
    """What differs between a committed file of stories and the same file made again: the key sequences (a story
    on one side only, stories in another order, other keys, other seeds) and the rest (the description, other
    fields), each said with its file, its story and the counts."""
    a, b = (json.loads(p.read_text(encoding="utf-8")) for p in (committed, made))
    keys, other = [], []
    sa, sb = a["stories"], b["stories"]
    na, nb = [s["name"] for s in sa], [s["name"] for s in sb]
    if na != nb:
        keys.append(f"{name}: the committed stories are {na}; made again: {nb}")
    by_name = {s["name"]: s for s in sb}
    for s in sa:
        t = by_name.get(s["name"])
        if t is None:
            continue
        if s["keys"] != t["keys"]:
            at = next((i for i, (x, y) in enumerate(zip(s["keys"], t["keys"])) if x != y), min(len(s["keys"]), len(t["keys"])))
            keys.append(f"{name}, {s['name']}: {len(s['keys'])} keys committed and {len(t['keys'])} made; from #{at}: "
                        f"committed {s['keys'][at:at + 4]}, made {t['keys'][at:at + 4]}")
        if s.get("seeds") != t.get("seeds"):
            keys.append(f"{name}, {s['name']}: the story starts with other seeds")
        if {k: v for k, v in s.items() if k not in ("keys", "seeds")} != {k: v for k, v in t.items() if k not in ("keys", "seeds")}:
            other.append(f"{name}, {s['name']}: other fields")
    if {k: v for k, v in a.items() if k != "stories"} != {k: v for k, v in b.items() if k != "stories"}:
        other.append(f"{name}: another description, or other fields beside the stories")
    return keys, other


_AST: dict[str, tuple[Path, Path, subprocess.CompletedProcess]] = {}


def ast_inventory(root: Path) -> tuple[Path, Path, subprocess.CompletedProcess]:
    """The AST inventory of the upstream, made once in this process (eight seconds on a host under a load of
    thirty): its directory, the JSON, the command's end. The Markdown page is beside the JSON."""
    if str(root) not in _AST:
        tmp = Path(tempfile.mkdtemp())
        atexit.register(shutil.rmtree, tmp, True)
        out = tmp / "ast.json"
        done = run(python(sys.executable, str(TOOLS / "scripts/inventory_seedsigner_ast.py"), str(root), str(out), str(out.with_suffix(".md"))), tmp=tmp)
        _AST[str(root)] = (tmp, out, done)
    return _AST[str(root)]


class TheSevenFiles(unittest.TestCase):
    """The copy: byte for byte what its README records, compiling, importing by path, naming the one pin."""

    def test_the_readme_records_the_copy(self) -> None:
        rows = dict(re.findall(r"^\| `([\w/.-]+)` \| `([0-9a-f]{64})` \|$", README.read_text(encoding="utf-8"), re.M))
        self.assertEqual(sorted(rows), sorted(FILES), "the table of the README names the seven files")
        for rel in FILES:
            with self.subTest(file=rel):
                self.assertEqual(hashlib.sha256((TOOLS / rel).read_bytes()).hexdigest(), rows[rel],
                                 f"{rel} is not the copy the README records: a deliberate change updates its row there "
                                 "and says why under Known limits")

    def test_the_six_python_files_compile(self) -> None:
        for rel in PYFILES:
            with self.subTest(file=rel):
                compile((TOOLS / rel).read_bytes(), str(TOOLS / rel), "exec")

    def test_the_shell_file_compiles(self) -> None:
        if not shutil.which("bash"):
            self.skipTest("no bash here: the syntax of scripts/cargo-env.sh is not checked")
        done = run(["bash", "-n", str(TOOLS / "scripts/cargo-env.sh")])
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stderr)

    def test_they_import_by_their_path(self) -> None:
        for rel in PYFILES:
            with self.subTest(file=rel):
                module = _by_file(rel)
                self.assertEqual(Path(module.__file__), TOOLS / rel)
                if rel != "ssref/__init__.py":
                    self.assertTrue(callable(getattr(module, "main", None)), f"{rel} has a main")
        self.assertEqual([n for n in vars(_by_file("ssref/__init__.py")) if not n.startswith("__")], [], "ssref/__init__.py is empty")

    def test_one_pin_everywhere(self) -> None:
        named = {}
        for rel in PYFILES:
            found = set(re.findall(r"\b[0-9a-f]{40}\b", (TOOLS / rel).read_text(encoding="utf-8")))
            self.assertLessEqual(found, {PIN}, f"{rel} names another commit: {sorted(found - {PIN})}")
            if found:
                named[rel] = found
        self.assertEqual(named, {"ssref/executor.py": {PIN}, "ssref/compare.py": {PIN}}, "the two tools that name the pin")
        self.assertEqual(_by_file("ssref/executor.py").PINNED_COMMIT, PIN)
        self.assertIn(f"`{PIN}`", (ROOT / "docs/seedsigner.md").read_text(encoding="utf-8"), "docs/seedsigner.md names the pin")
        card = ROOT / "spec/catalogue/wallets.json"
        if card.is_file():  # the cards of the cross-wallet toolkit (docs/wallets.md)
            self.assertEqual(json.loads(card.read_text(encoding="utf-8"))["wallets"]["seedsigner"]["commit"], PIN, "the card of seedsigner")


class ThePages(unittest.TestCase):
    """The three pages that say where the tools are: docs/wallets.md, docs/seedsigner.md, docs/development.md."""

    def test_the_pages_name_the_tools(self) -> None:
        for page in ("docs/wallets.md", "docs/seedsigner.md", "docs/development.md"):
            with self.subTest(page=page):
                self.assertIn("tools/seedsigner/", (ROOT / page).read_text(encoding="utf-8"), f"{page} does not say where the tools are")
        wallets = (ROOT / "docs/wallets.md").read_text(encoding="utf-8")
        limits = wallets.split("\n## Limits", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("is not in the tree", limits, "docs/wallets.md, Limits: the SeedSigner reference tools are in the tree")
        self.assertRegex(wallets.split("\n## Next\n", 1)[1], r"(?m)^1\. .*`tools/seedsigner/`", "docs/wallets.md, Next 1: done, naming the path")


class TheCommittedStories(unittest.TestCase):
    """The stories of spec/seedsigner/stories as they are written, against what docs/seedsigner.md says of them:
    their shape, their number, and the thirty walks, which the seed and the rule the tool states give again with
    the standard library alone (the journeys need embit: TheStoriesMadeAgain)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.files = {name: json.loads((STORIES / name).read_text(encoding="utf-8")) for name in STORY_FILES}
        cls.page = (ROOT / "docs/seedsigner.md").read_text(encoding="utf-8")

    def test_their_shape(self) -> None:
        names = []
        for name, data in self.files.items():
            with self.subTest(file=name):
                self.assertEqual(sorted(data), ["description", "stories"], f"{name}: a description and the stories")
                for story in data["stories"]:
                    self.assertEqual(sorted(story), ["keys", "name", "seeds"] if "seeds" in story else ["keys", "name"], f"{name}: {story.get('name')}")
                    self.assertLessEqual(set(story["keys"]), KEYS, f"{name}: {story['name']} names a key that is no button")
                    if "seeds" in story:
                        self.assertIn(len(story["seeds"][0].split()), (12, 24), f"{name}: {story['name']} starts with a mnemonic")
                names += [s["name"] for s in data["stories"]]
        self.assertEqual(len(names), len(set(names)), "a story is named once in the four files")

    def test_their_number_is_the_page_s(self) -> None:
        said = re.search(r"\| stories \| (\d+) \((\d+) journeys, (\d+) random walks\) \|", self.page)
        self.assertIsNotNone(said, "docs/seedsigner.md says how many stories were compared")
        total = sum(len(d["stories"]) for d in self.files.values())
        walks = len(self.files["fuzz.json"]["stories"])
        self.assertEqual((int(said[1]), int(said[2]), int(said[3])), (total, total - walks, walks))

    def test_the_walks_are_what_their_seed_gives(self) -> None:
        """The rule of make_stories.py (``random walks from a fixed seed``): twenty-four walks from Home, six from a
        device with the test mnemonic loaded."""
        source = (TOOLS / "ssref/make_stories.py").read_text(encoding="utf-8")
        seed_in_tool = re.search(r"random\.Random\((\d+)\)", source)
        seed_in_page = re.search(r"from the seed `(\d+)`", self.page)
        self.assertIsNotNone(seed_in_tool, "make_stories.py seeds its generator with a literal")
        self.assertIsNotNone(seed_in_page, "docs/seedsigner.md names the seed of the walks")
        self.assertEqual(seed_in_tool[1], seed_in_page[1], "the seed of make_stories.py and the seed docs/seedsigner.md names")
        rng = random.Random(int(seed_in_tool[1]))
        pool = ["UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3"]  # make_stories.py, keys_pool
        walks = []
        for n in range(24):
            length = rng.choice([30, 60, 90])
            walks.append({"name": f"fuzz_{n:02}", "keys": [rng.choice(pool) for _ in range(length)]})
        for n in range(6):
            length = rng.choice([30, 60])
            walks.append({"name": f"fuzz_seed_{n:02}", "seeds": [_by_file("ssref/make_stories.py").TWELVE], "keys": [rng.choice(pool) for _ in range(length)]})
        self.assertEqual(self.files["fuzz.json"]["stories"], walks, "fuzz.json is not what its seed gives by the rule of make_stories.py")


class TheStoriesMadeAgain(unittest.TestCase):
    """make_stories.py, run as the README runs it, writes the four files of spec/seedsigner/stories again: the
    proof that the committed stories are what the tool gives. It fails on a difference in the key sequences (a
    story on one side only, another order, other keys, other seeds) and says which file, which story and how many
    keys; a difference of formatting alone passes and is printed."""

    def setUp(self) -> None:
        self.root = upstream()
        if at_pin(self.root) is False:
            raise not_at_pin(self.root)
        self.py = interpreter()
        lack = lacking(self.py, NEEDS["ssref/make_stories.py"])
        if lack:
            raise not_run(self.py, lack)

    def test_the_four_files_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            done = run(python(self.py, str(TOOLS / "ssref/make_stories.py"), "--upstream", str(self.root / "src"), "--out", str(out)), tmp=Path(tmp))
            self.assertEqual(done.returncode, 0, done.stderr[-3000:])
            self.assertEqual(sorted(p.name for p in out.iterdir()), sorted(STORY_FILES), done.stdout)
            same, keys, other = [], [], []
            for name in STORY_FILES:
                committed, made = STORIES / name, out / name
                if committed.read_bytes() == made.read_bytes():
                    same.append(name)
                    continue
                differing, rest = story_differences(name, committed, made)
                keys += differing
                other += rest
            print(f"\nstories byte for byte as committed: {', '.join(same) or 'none'}; differences that are not in the keys: {other or 'none'}")
            self.assertEqual(keys, [], "the keys of the committed stories are not what make_stories.py gives:\n" + "\n".join(keys))


class TheAstInventory(unittest.TestCase):
    """scripts/inventory_seedsigner_ast.py: the tree of the upstream read without importing it, with the keys and the
    counts its document states, and the counts the README states at the pin. It runs once in this process (it is the
    slowest thing here); that its output is the same each time needs no second run: its bytes are pinned by
    TheSevenFiles and its input is the upstream at the pin."""

    def setUp(self) -> None:
        self.root = upstream()
        self.tmp, self.ast, self.done = ast_inventory(self.root)
        self.data = json.loads(self.ast.read_text(encoding="utf-8"))

    def test_it_runs_and_says_what_it_documents(self) -> None:
        self.assertEqual(self.done.returncode, 0, self.done.stderr[-2000:])
        data = self.data
        self.assertTrue({"root", "files", "lines", "classes", "imports", "third_party_imports", "modules"} <= set(data), sorted(data))
        self.assertEqual((data["root"], data["files"], data["lines"]), (str(self.root), len(data["modules"]), sum(m["lines"] for m in data["modules"].values())))
        self.assertEqual(data["classes"], sum(len(m["classes"]) for m in data["modules"].values()))
        said = json.loads(self.done.stdout)
        self.assertEqual({k: said[k] for k in ("files", "lines", "classes")}, {k: data[k] for k in ("files", "lines", "classes")})
        self.assertIn(f"Files: {data['files']}  Lines: {data['lines']}  Classes: {data['classes']}", (self.tmp / "ast.md").read_text(encoding="utf-8"))

    def test_the_readme_counts_what_it_counts(self) -> None:
        if at_pin(self.root) is False:
            raise not_at_pin(self.root)
        said = re.search(r"(\d+) files, ([\d,]+) lines, (\d+) classes", README.read_text(encoding="utf-8"))
        self.assertIsNotNone(said, "the README states the counts of the inventory")
        data = self.data
        self.assertEqual((int(said[1]), int(said[2].replace(",", "")), int(said[3])), (data["files"], data["lines"], data["classes"]),
                         "the counts of the README are not what the inventory gives at the pin")


class TheWorkflowInventory(unittest.TestCase):
    """scripts/inventory_workflows.py: its command line; and a run on the crate of the frontend in this tree with
    no recording on either side (the recordings need the executor and the story runner of the device): every
    upstream View is then ``unverified`` or ``missing``, and their number is the inventory's and the page's."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def inventories(self) -> None:
        """What the tests but ``test_help`` need: the upstream, the crate in this tree, the AST inventory, two empty
        directories of recordings, and the run of the inventory over them."""
        self.root = upstream()
        if at_pin(self.root) is False:
            raise not_at_pin(self.root)
        self.crate = ROOT / "rust/board/seedsigner/src"
        if not ((self.crate / "view.rs").is_file() and (self.crate / "ui" / "mod.rs").is_file()):
            self.skipTest("the crate specte-seedsigner is not in this tree (rust/board/seedsigner/src)")
        self.ast = ast_inventory(self.root)[1]
        (self.tmp / "reference").mkdir()
        (self.tmp / "rust").mkdir()
        self.done = self.workflows("inventory")
        self.doc = json.loads((self.tmp / "inventory" / "workflows.json").read_text(encoding="utf-8"))

    def workflows(self, out: str) -> subprocess.CompletedProcess:
        return run(python(sys.executable, str(TOOLS / "scripts/inventory_workflows.py"), "--ast", str(self.ast), "--crate", str(self.crate),
                          "--reference", str(self.tmp / "reference"), "--rust", str(self.tmp / "rust"), "--out", str(self.tmp / out)), tmp=self.tmp)

    def test_help(self) -> None:
        done = run(python(sys.executable, str(TOOLS / "scripts/inventory_workflows.py"), "--help"))
        self.assertEqual(done.returncode, 0, done.stderr)
        for option in ("--ast", "--crate", "--reference", "--rust", "--out"):
            self.assertIn(option, done.stdout)

    def test_on_the_crate_with_no_recording(self) -> None:
        self.inventories()
        self.assertEqual(self.done.returncode, 0, self.done.stderr[-2000:])
        doc = self.doc
        self.assertEqual(sorted(doc), ["counts", "not_built", "rust_views", "upstream_views", "views"])
        classes = [c for m in json.loads(self.ast.read_text(encoding="utf-8"))["modules"].values() for c in m["classes"]]
        views = {c["name"] for c in classes if "View" in c["bases"]}
        self.assertEqual(doc["upstream_views"], len(views), "the upstream Views are the classes based on View")
        self.assertEqual(len(doc["views"]), doc["upstream_views"])
        counts = doc["counts"]
        self.assertEqual((counts["verified"], counts["diverges"]), (0, 0), "no recording was read: nothing is verified or diverges")
        self.assertGreater(counts["unverified"], 0, "the crate names no upstream View any more: the regular expressions of the inventory no longer read it")
        self.assertEqual(sum(counts.values()), doc["upstream_views"])
        self.assertEqual(sorted({(v["status"], tuple(v["stories"])) for v in doc["views"]}), [("missing", ()), ("unverified", ())])
        self.assertGreater(len(doc["not_built"]), 0)
        self.assertEqual(json.loads(self.done.stdout)["views"], doc["upstream_views"])
        page = (self.tmp / "inventory" / "workflows.md").read_text(encoding="utf-8")
        self.assertEqual(sum(1 for line in page.splitlines() if line.startswith("| `")), doc["upstream_views"])
        self.assertIn(f"Upstream Views: {doc['upstream_views']}; the frontend mirrors {doc['rust_views']} of them.", page)

    def test_twice_the_same(self) -> None:
        self.inventories()
        again = self.workflows("again")
        self.assertEqual(again.returncode, 0, again.stderr[-2000:])
        for name in ("workflows.json", "workflows.md"):
            self.assertEqual((self.tmp / "again" / name).read_bytes(), (self.tmp / "inventory" / name).read_bytes(), f"{name} is not the same twice")

    def test_the_page_says_how_many_views_the_inventory_counts(self) -> None:
        self.inventories()
        said = re.search(r"of the upstream's (\d+) Views", (ROOT / "docs/seedsigner.md").read_text(encoding="utf-8"))
        self.assertIsNotNone(said, "docs/seedsigner.md says how many Views the upstream has")
        self.assertEqual(int(said[1]), self.doc["upstream_views"], "the Views docs/seedsigner.md counts and the Views the inventory counts")


class TheExecutor(unittest.TestCase):
    """ssref/executor.py: its command line; ``--check-pin`` refuses another commit before anything is imported;
    and, where the Python has the upstream's requirements, a run of the journeys of p0 on the actual upstream."""

    def test_help(self) -> None:
        done = run(python(sys.executable, str(TOOLS / "ssref/executor.py"), "--help"))
        self.assertEqual(done.returncode, 0, done.stderr)
        for option in ("--upstream", "--stories", "--out", "--pin", "--check-pin"):
            self.assertIn(option, done.stdout)

    def test_check_pin_refuses_another_commit(self) -> None:
        root = upstream()
        if not shutil.which("git"):
            self.skipTest("no git here: --check-pin reads the commit of the checkout with git")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            done = run(python(sys.executable, str(TOOLS / "ssref/executor.py"), "--upstream", str(root / "src"), "--stories", str(STORIES / "p0.json"),
                              "--out", str(out), "--pin", "0" * 40, "--check-pin"), tmp=Path(tmp))
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn(f"not the pinned {'0' * 40}", done.stderr)
            self.assertFalse(out.exists(), "nothing is written where the pin is refused")

    def test_the_journeys_of_p0_on_the_upstream(self) -> None:
        root = upstream()
        if at_pin(root) is False:
            raise not_at_pin(root)
        py = interpreter()
        lack = lacking(py, NEEDS["ssref/executor.py"]) + executor_lacks(py, root / "src")
        if lack:
            self.skipTest(not_run(py, sorted(set(lack))))
        stories = json.loads((STORIES / "p0.json").read_text(encoding="utf-8"))["stories"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            argv = python(py, str(TOOLS / "ssref/executor.py"), "--upstream", str(root / "src"), "--stories", str(STORIES / "p0.json"), "--out", str(tmp / "out"))
            if (root / ".git").exists():
                argv.append("--check-pin")
            try:
                # The working directory is no git repository: the Version screen of the upstream reads git where the
                # process stands (README, Known limits).
                done = run(argv, cwd=tmp, tmp=tmp, timeout=240)
            except subprocess.TimeoutExpired as e:
                self.fail(f"the executor did not end in 240 s: {getattr(e, 'stdout', '')!r} {getattr(e, 'stderr', '')[-1500:]!r}")
            self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])
            self.assertEqual(sorted(p.name for p in (tmp / "out").glob("*.json")), sorted(f"{s['name']}.json" for s in stories), done.stdout)
            problems = []
            for story in stories:
                name = story["name"]
                data = json.loads((tmp / "out" / f"{name}.json").read_text(encoding="utf-8"))
                if sorted(data) != sorted(RECORDING):
                    problems.append(f"{name}: a recording has the keys {sorted(data)}, not {sorted(RECORDING)}")
                    continue
                if (data["name"], data["upstream_commit"]) != (name, PIN):
                    problems.append(f"{name}: the recording names {data['name']} at {data['upstream_commit']}")
                if data["keys_played"] != len(story["keys"]):
                    problems.append(f"{name}: played {data['keys_played']} of {len(story['keys'])} keys")
                if data["error"] is not None:
                    problems.append(f"{name}: error {data['error']}")
                steps = data["steps"]
                # One step per key that redrew the screen, from the first screen to the last key's: a key that redraws
                # nothing leaves no step (the press on the Version screen, seen under stand-ins).
                at = [s["keys_played"] for s in steps]
                if at != sorted(set(at)) or at[:1] != [0] or at[-1:] != [data["keys_played"]]:
                    problems.append(f"{name}: the steps stand at the keys {at}, not from 0 to the last key")
                for step in steps:
                    frame = tmp / "out" / str(step.get("frame"))
                    if not {"key", "keys_played", "view", "screen", "frame"} <= set(step) or not frame.is_file() or frame.read_bytes()[:8] != PNG[:8]:
                        problems.append(f"{name}: step at key {step.get('keys_played')} has no frame of its own")
            self.assertEqual(problems, [], "the journeys of p0 did not play to their end on this host:\n" + "\n".join(problems))


# Two recordings written here, in the two formats compare.py reads: the reference (executor.py: a step per key,
# read from the live Screen) and the Rust frontend (the story runner of the device: the screen, the buttons, a
# note). Story "s": Home, a move on Home, the keyboard of a mnemonic, a scan; the Rust side has no step for the move.
HOME = ["Scan", "Seeds", "Tools", "Settings"]
REFERENCE = [
    {"key": None, "keys_played": 0, "view": "MainMenuView", "screen": "MainMenuScreen", "title": "Home", "buttons": HOME,
     "top_nav": {"selected": True, "back": False, "power": True}, "selected_button": 0, "frame": "s-00.png"},
    {"key": "DOWN", "keys_played": 1, "view": "MainMenuView", "screen": "MainMenuScreen", "title": "Home", "buttons": HOME,
     "top_nav": {"selected": False, "back": False, "power": True}, "selected_button": 3, "frame": "s-01.png"},
    {"key": "PRESS", "keys_played": 2, "view": "SeedMnemonicEntryView", "screen": "SeedMnemonicEntryScreen", "title": "Enter Seed", "buttons": [],
     "top_nav": {"selected": True, "back": True, "power": False}, "possible_words": ["abandon", "able", "about"],
     "possible_alphabet": "abc", "letters_len": 1, "frame": "s-02.png"},
    {"key": "PRESS", "keys_played": 3, "view": "ScanView", "screen": "ScanScreen", "title": "Scan", "buttons": [], "frame": "s-03.png"},
]
RUST = [
    {"keys_played": 0, "screen": "MainMenuView", "title": "Home", "buttons": HOME, "top_nav": {"back": False, "power": True},
     "note": "focus=top", "keys": [], "labels": [], "frame": "s-00.png"},
    {"keys_played": 2, "screen": "SeedMnemonicEntryView", "title": "Enter Seed", "buttons": ["<top>"], "top_nav": {"back": True, "power": False},
     "note": "focus=top; 1 letters", "keys": ["c", "a", "b"], "labels": ["abandon", "able", "about"], "frame": "s-02.png"},
]


class TheComparison(unittest.TestCase):
    """ssref/compare.py: its command line; the rules of a step, as its document states them; and a report on two
    recordings written here (a stand-in: four steps, of which three are compared and one is the camera's)."""

    def test_help(self) -> None:
        done = run(python(sys.executable, str(TOOLS / "ssref/compare.py"), "--help"))
        self.assertEqual(done.returncode, 0, done.stderr)
        for option in ("--reference", "--rust", "--out", "--pinned"):
            self.assertIn(option, done.stdout)

    def test_the_rules_of_a_step(self) -> None:
        c = _by_file("ssref/compare.py")
        self.assertEqual(c.CAMERA_VIEWS, ("ScanView", "CameraConnectionErrorView"))
        # the same screen on both sides: Home with the top bar selected; the keyboard with "<top>" for no buttons
        self.assertEqual(c.compare_step(REFERENCE[0], RUST[0]), {"view": True, "title": True, "buttons": True, "top_nav": True, "focus": True})
        self.assertEqual(c.compare_step(REFERENCE[2], RUST[1]), {"view": True, "title": True, "buttons": True, "top_nav": True, "focus": True,
                                                                 "letters": True, "letters_len": True, "words": True})
        home_moved = dict(REFERENCE[1], title=" Home ")
        self.assertEqual(c.compare_step(home_moved, RUST[0]), {"view": True, "title": True, "buttons": True, "top_nav": True, "focus": False}, "the title is compared stripped; the focus is not")
        keyboard_other = dict(RUST[1], note="focus=top; 2 letters", keys=["a", "b", "d"], labels=["abandon"])
        self.assertEqual(c.compare_step(REFERENCE[2], keyboard_other), {"view": True, "title": True, "buttons": True, "top_nav": True, "focus": True,
                                                                        "letters": False, "letters_len": False, "words": False})
        self.assertEqual(c.focus_of({"top_nav": {"selected": True}, "selected_button": 3}, "reference"), "top")
        self.assertEqual(c.focus_of({"top_nav": {"selected": False}, "selected_button": 3}, "reference"), "3")
        self.assertEqual(c.focus_of({"top_nav": {"selected": False}}, "reference"), "-")
        self.assertEqual(c.focus_of({"note": "a focus=12 b"}, "rust"), "12")
        self.assertEqual(c.focus_of({"note": "no focus here"}, "rust"), "-")
        self.assertEqual(c.letters_of({"possible_alphabet": "cba"}, "reference"), "abc")
        self.assertEqual(c.letters_of({"keys": ["c", "b", "KEY1", "ab"]}, "rust"), "bc", "the keys of one letter")
        self.assertEqual((c.letters_len_of({"letters_len": 3}, "reference"), c.letters_len_of({}, "reference")), (3, 0))
        self.assertEqual((c.letters_len_of({"note": "x; 7 letters"}, "rust"), c.letters_len_of({"note": "nothing"}, "rust")), (7, 0))
        self.assertEqual((c.words_of({"possible_words": ["b", "a"]}, "reference"), c.words_of({"labels": ["x"]}, "rust"), c.words_of({}, "reference")), (["b", "a"], ["x"], []))
        self.assertEqual([c.needs_camera(r, u) for r, u in ((REFERENCE[3], None), ({"view": "CameraConnectionErrorView"}, None), (None, {"screen": "ScanView"}),
                                                           (REFERENCE[0], RUST[0]), (None, None))], [True, True, True, False, False])
        self.assertEqual(c.rows_of(REFERENCE, RUST), [(REFERENCE[0], RUST[0]), (REFERENCE[1], None), (REFERENCE[2], RUST[1]), (REFERENCE[3], None)])

    def test_a_report_on_two_recordings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for side, steps in (("reference", REFERENCE), ("rust", RUST)):
                (tmp / side).mkdir()
                for step in steps:
                    (tmp / side / step["frame"]).write_bytes(PNG)  # a stand-in: compare.py copies a frame and never reads it
                recording = {"name": "s", "upstream_commit": PIN, "keys_played": 3, "frames": len(steps), "error": None, "traceback": None, "steps": steps}
                self.assertEqual(sorted(recording), sorted(RECORDING))  # the keys of a recording of executor.py
                (tmp / side / "s.json").write_text(json.dumps(recording), encoding="utf-8")
            (tmp / "reference" / "t.json").write_text(json.dumps({"name": "t", "steps": []}), encoding="utf-8")  # on one side only: not compared, not listed

            def report(out: str) -> subprocess.CompletedProcess:
                return run(python(sys.executable, str(TOOLS / "ssref/compare.py"), "--reference", str(tmp / "reference"), "--rust", str(tmp / "rust"),
                                  "--out", str(tmp / out)), tmp=tmp)

            done = report("report")
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            self.assertEqual(json.loads(done.stdout), {"stories": 1, "steps": 3, "equal": 2, "divergent": 1, "not_compared": 1, "kinds": {"screen": 1}})
            summary = json.loads((tmp / "report" / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual((summary["pinned"], summary["stories"]), (PIN, [{"name": "s", "steps": 4, "divergent": 1}]))
            page = (tmp / "report" / "index.html").read_text(encoding="utf-8")
            for text in ("<h2 id='s'>s — 4 steps, <span class='bad'>1 divergent</span></h2>", "1 steps were not compared", "not compared: the camera",
                        "<span class='bad'>no step</span>", f"<code>{PIN}</code>"):
                self.assertIn(text, page)
            self.assertNotIn("id='t'", page)
            self.assertEqual(sorted(p.name for p in (tmp / "report" / "img").iterdir()), ["s-000-ref.png", "s-000-rust.png", "s-001-ref.png", "s-002-ref.png", "s-002-rust.png"])
            again = report("again")
            self.assertEqual(again.returncode, 0, again.stderr[-2000:])
            for name in ("index.html", "summary.json"):
                self.assertEqual((tmp / "again" / name).read_bytes(), (tmp / "report" / name).read_bytes(), f"{name} is not the same twice")


if __name__ == "__main__":
    unittest.main(verbosity=2)
