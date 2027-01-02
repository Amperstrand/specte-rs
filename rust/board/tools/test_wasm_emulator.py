#!/usr/bin/env python3
"""The wasm module of the board (`specte-wasm`, the device application as a browser module)
and what builds, drives and packs it: the tree says what it says, the scripts refuse what is
not theirs, and against a built module the harnesses replay the whole suite.

  python3 rust/board/tools/test_wasm_emulator.py -v

The first classes read the tree and run the scripts on stand-ins: they need the tree and the
interpreter only. The last class needs the glue of the node target, which
`tools/wasm-emulator/build.sh` makes under `build/wasm-emulator/nodejs/` (or `SPECTE_WASM_GLUE`
names): with no glue there, each of its tests is skipped with the reason, and the file passes on
its other tests; with a glue there, the smoke test says `ALL OK`, the reader of the
expectations is proven on the module, and the suite replays every story of `spec/stories/*.json`
— the count read from the tree, never written here — with nothing said to be unread.
"""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD = HERE.parents[0]
ROOT = BOARD.parents[1]
TOOLS = ROOT / "tools" / "wasm-emulator"
STORIES = ROOT / "spec" / "stories"
BUILD = ROOT / "build" / "wasm-emulator"
GLUE = Path(os.environ.get("SPECTE_WASM_GLUE") or BUILD / "nodejs" / "specte_wasm.js")
WEB = BUILD / "web"

MARKERS = ("__WASM_B64__", "__STORIES_JSON__", "__GLUE_JS__", "__APP_JS__")
HARNESSES = ("harness/smoke.ts", "harness/stories.ts", "harness/trace.ts", "harness/expectations.ts",
             "harness/seedsigner.ts")


def stories_in_the_tree() -> int:
    """Every story of every file of the suite, counted where it lies."""
    count = 0
    for path in sorted(STORIES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        count += len(data.get("stories", []))
    return count


def seedsigner_stories_in_the_tree() -> int:
    """What harness/seedsigner.ts replays, counted where it lies: every story of p0, and the
    export of the xpub of p2 (the SUITES of the harness)."""
    seed = ROOT / "spec" / "seedsigner" / "stories"
    count = len(json.loads((seed / "p0.json").read_text(encoding="utf-8"))["stories"])
    count += sum(1 for story in json.loads((seed / "p2.json").read_text(encoding="utf-8"))["stories"]
                 if story["name"] == "p2_xpub_export")
    return count


def run(*args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    full = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    full.update(env or {})
    return subprocess.run(args, cwd=cwd or ROOT, env=full, capture_output=True, text=True, timeout=110)


def glue_env() -> dict:
    """The environment a harness runs under: with the glue where the tree keeps it, nothing
    (the harness's own default path is what is exercised); with `SPECTE_WASM_GLUE` from the
    caller, that."""
    return {} if not os.environ.get("SPECTE_WASM_GLUE") else {"SPECTE_WASM_GLUE": str(GLUE)}


def node_major_minor() -> tuple[int, int] | None:
    """The Node of the host: the harnesses are TypeScript it runs itself (22.18 or later)."""
    done = run("node", "--version")
    found = re.match(r"v(\d+)\.(\d+)", done.stdout)
    return (int(found.group(1)), int(found.group(2))) if found else None


class TheTree(unittest.TestCase):
    def test_the_crate_is_a_member_of_the_board_workspace(self) -> None:
        members = re.search(r"^members\s*=\s*\[(.*?)\]", (BOARD / "Cargo.toml").read_text(), re.S | re.M)
        self.assertIsNotNone(members)
        self.assertIn('"wasm"', members.group(1))
        self.assertIn('"expect"', members.group(1), "the reader of the expectations is a crate of the board workspace")
        self.assertTrue((BOARD / "wasm" / "src" / "lib.rs").is_file())

    def test_the_lock_carries_the_member_and_its_glue(self) -> None:
        lock = (BOARD / "Cargo.lock").read_text()
        for name in ("specte-wasm", "specte-expect", "wasm-bindgen", "js-sys", "web-sys"):
            self.assertIn(f'name = "{name}"', lock, f"the lock of the board has no {name}")

    def test_the_crate_links_the_device_application_and_no_example_of_it(self) -> None:
        """The same `Session` the window and the loopback run: the lib of the device crate, the
        model and the wallet in their firmware form, and nothing of the examples."""
        manifest = (BOARD / "wasm" / "Cargo.toml").read_text()
        self.assertIn('specte-device = { path = "../device" }', manifest)
        self.assertIn('specte-expect = { path = "../expect" }', manifest)
        self.assertIn('specte-crypto = { path = "../../crypto", default-features = false }', manifest)
        self.assertIn('specte-model = { workspace = true }', manifest)
        self.assertNotIn("[dev-dependencies]", manifest)
        self.assertIn('crate-type = ["cdylib", "rlib"]', manifest)
        source = (BOARD / "wasm" / "src" / "lib.rs").read_text()
        self.assertIn("#![forbid(unsafe_code)]", source)

    def test_the_reader_of_the_expectations_is_in_rust_once(self) -> None:
        """The twelve keys are read in `specte-expect`, and nowhere else but the Python judge:
        not in the device crate's tests by hand, not in the TypeScript. The story test of the
        device crate and the module both call it."""
        source = (BOARD / "expect" / "src" / "lib.rs").read_text()
        self.assertIn('pub const READ_KEYS: [&str; 12]', source)
        for key in ("buttons_exact", "note_prefix", "response_psbt_sigs_like", "response_regex", "title_prefix"):
            self.assertIn(f'"{key}"', source)
        self.assertNotIn("fn check(", (BOARD / "device" / "tests" / "stories.rs").read_text(), "the story test calls specte-expect::check")
        self.assertIn("specte_expect::check(", (BOARD / "wasm" / "src" / "lib.rs").read_text())
        self.assertIn("pub fn check_expectation(", (BOARD / "wasm" / "src" / "lib.rs").read_text())
        for name in ("web/app.ts", "web/jsqr.ts", "src/device.ts", "src/runner.ts", "src/module.ts", "src/node.ts") + HARNESSES:
            text = (TOOLS / name).read_text()
            self.assertNotRegex(text, r"READ_KEYS\b.*=|checkExpectation\s*=|function checkExpectation|UNREAD_KEYS", name)
            self.assertNotRegex(text, r"normalizeLabel|symbol_aliases\[", name)
        self.assertNotRegex((TOOLS / "package.json").read_text(), r"scure", "no PSBT is read in TypeScript")

    def test_the_target_is_not_in_the_pin(self) -> None:
        """The pin is the owner's (W3, D-79): the target is added to the toolchain by hand,
        and the build script says the command."""
        pin = (BOARD / "rust-toolchain.toml").read_text()
        self.assertNotIn("wasm32-unknown-unknown", pin)
        build = (TOOLS / "build.sh").read_text()
        self.assertIn("rustup target add $TARGET --toolchain $TOOLCHAIN", build)
        self.assertIn("--locked", build)

    def test_the_build_makes_the_types_and_the_page_is_checked_and_bundled(self) -> None:
        """wasm-bindgen writes the `.d.ts` of each glue; the page is TypeScript checked by
        `tsc --noEmit` under `strict` and bundled by esbuild after `npm ci`; the dependencies
        are pinned with a lockfile; node_modules is of no commit."""
        build = (TOOLS / "build.sh").read_text()
        self.assertNotIn("--no-typescript", build)
        self.assertIn("npm ci --no-audit --no-fund && npm run check && npm run build:web", build)
        package = json.loads((TOOLS / "package.json").read_text())
        self.assertEqual(package["private"], True)
        self.assertEqual(package["scripts"]["check"], "tsc --noEmit -p tsconfig.json")
        self.assertIn("--format=iife", package["scripts"]["build:web"])
        self.assertIn("esbuild", package["scripts"]["build:web"])
        self.assertIn("app.bundle.js", package["scripts"]["build:web"])
        self.assertEqual(package["dependencies"], {"jsqr": "1.4.0"})
        for group in ("dependencies", "devDependencies"):
            for name, version in package[group].items():
                self.assertRegex(version, r"^\d+\.\d+\.\d+$", f"{name} is pinned exactly")
        lock = json.loads((TOOLS / "package-lock.json").read_text())
        self.assertEqual(lock["packages"][""]["dependencies"], package["dependencies"])
        self.assertEqual(lock["packages"][""]["devDependencies"], package["devDependencies"])
        tsconfig = json.loads((TOOLS / "tsconfig.json").read_text())
        self.assertTrue(tsconfig["compilerOptions"]["strict"])
        self.assertTrue(tsconfig["compilerOptions"]["noEmit"])
        self.assertIn("../../build/wasm-emulator/web/specte_wasm.d.ts", tsconfig["include"], "the module's types are the generated ones")
        self.assertNotIn("noImplicitAny", tsconfig["compilerOptions"], "strict covers it")
        self.assertRegex((ROOT / ".gitignore").read_text(), r"(?m)^node_modules/$")

    def test_the_harnesses_and_the_page_know_the_tree_from_their_own_place(self) -> None:
        """No path of a host is written in them: the root and the glue are resolved from the
        file's own place, and the environment names another."""
        for name in HARNESSES:
            text = (TOOLS / name).read_text()
            self.assertNotRegex(text, r"/home/|/tmp/|/root/", name)
            self.assertIn("from '../src/", text, name)
        for name in ("src/node.ts", "src/runner.ts", "src/device.ts", "src/module.ts", "web/app.ts", "web/jsqr.ts",
                     "pack_emulator.py", "verify_browser.py", "verify_stories_browser.py", "webkit_on_hp.sh",
                     "build.sh", "web/template.html", "README.md", "tsconfig.json", "package.json"):
            self.assertNotRegex((TOOLS / name).read_text(), r"/home/|/tmp/|/root/|ai-legion|hp-tg01|x280|192\.168\.", name)
        node = (TOOLS / "src" / "node.ts").read_text()
        self.assertIn("import.meta.dirname", node, "the harnesses resolve the tree from where they are")
        self.assertIn("path.resolve(import.meta.dirname, '../../..')", node)
        self.assertIn("process.env.SPECTE_WASM_GLUE", node)
        self.assertIn("process.env.SPECTE_ROOT", node)
        self.assertEqual(node.count("as unknown as"), 0, "no cast where the module is loaded: isModule refuses what is not the module")

    def test_every_cast_in_the_typescript_is_one_the_pull_request_defends(self) -> None:
        """`strict` is the default: no `any` anywhere, and every cast (`as T`, `x as unknown as
        T`) reads JSON of a shape the TypeScript cannot know — the targets here are the
        defended ones, per file; a cast of another target, or one in another file, is red."""
        defended = {
            # what the module said on the wire, and the value it was asked of
            "src/module.ts": {"Record<string, unknown>", "{ event?: unknown }", "WireEvent"},
            # the codes the module answers as JSON
            "src/device.ts": {"{ codes?: unknown }", "QrCode[]"},
            # a story file read from the tree, as the packer and the Python harness read it
            "src/node.ts": {"StoryFile"},
            "harness/expectations.ts": {"Story", "string"},
            # the page's settings and its stories: JSON the browser kept, or the packer wrote;
            # the platform's barcode reader has no DOM type yet: the page asks the window for
            # its `BarcodeDetector` and takes jsQR where the answer is none (readQR)
            "web/app.ts": {"Record<string, unknown>", "Node", "Record<string, StoryFile>", "{ BarcodeDetector?: new (o?: { formats?: string[] }",
                           # the control of the frontend (a select) and the buttons of the Storage tab it turns off
                           "HTMLSelectElement", "HTMLButtonElement",
                           # the event a browser that installs web apps fires (`beforeinstallprompt`): the DOM has no type for it
                           "InstallPrompt"},
            # the recordings of the SeedSigner frontend (spec/seedsigner/recorded) and its story
            # files, read from the tree
            "harness/seedsigner.ts": {"Record<string, Recorded>", "SeedSignerStories"},
            # jsQR's types are an ES module written over a UMD library (web/jsqr.ts says it)
            "web/jsqr.ts": {"{ default: Decode }"},
        }
        cast = re.compile(r"\bas\s+(?:unknown\s+as\s+)?(const|Record<[^>\n]*>|[A-Za-z_]\w*(?:\[\])?|\{[^}\n]*\})")

        def code_of(text: str) -> str:
            """The file without its comments, its strings and its import lines: a cast is code,
            and the `as` of an import is a name."""
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            text = re.sub(r"//[^\n]*", "", text)
            text = re.sub(r"^\s*import\b[^;]*;|^\s*export\s*\{[^}]*\}\s*from\b[^;]*;", "", text, flags=re.M)
            return re.sub(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", "''", text)

        for name in tuple(defended) + ("src/runner.ts", "harness/smoke.ts", "harness/stories.ts", "harness/trace.ts"):
            text = (TOOLS / name).read_text()
            self.assertNotRegex(text, r":\s*any\b|<any>|\bas any\b", name)
            targets = {m.group(1) for m in cast.finditer(code_of(text))} - {"const"}
            self.assertEqual(targets, defended.get(name, set()), f"{name}: the casts are not the defended ones")

    def test_the_page_packs_from_markers_the_packer_fills(self) -> None:
        template = (TOOLS / "web" / "template.html").read_text()
        for marker in MARKERS:
            self.assertEqual(template.count(marker), 1, marker)
        self.assertNotIn("__JSQR_JS__", template, "jsQR comes through the page's bundle")
        app = (TOOLS / "web" / "app.ts").read_text()
        self.assertIn("await wasm_bindgen({ module_or_path:", app)
        self.assertIn("new Device(MOD", app)
        self.assertIn("runStory(MOD, dev, story", app, "the page's player is the runner, which judges by the module")

    def test_the_storage_of_the_page_is_namespaced_to_its_address_and_another_tab_is_said(self) -> None:
        """#615: every key of the page carries the directory of its address — a project page shares
        its origin with every other project page of the account, and a sibling reads and writes
        none of this page's; the keys of the page before are read once and moved; a `storage`
        event on the page's image shows a notice and replaces nothing under the visitor."""
        app = (TOOLS / "web" / "app.ts").read_text()
        uses = set(re.findall(r"localStorage\.(?:getItem|setItem|removeItem)\(\s*([A-Za-z_.]+)", app))
        self.assertEqual(uses, {"KEYS.settings", "KEYS.flash", "legacy", "key"}, "only the page's keys, and the old ones to move them")
        self.assertEqual(re.findall(r"indexedDB\.open\(([\w.]+)", app), ["KEYS.db", "KEYS.legacyDb"])
        self.assertEqual(re.findall(r"indexedDB\.deleteDatabase\(([\w.]+)", app), ["KEYS.legacyDb"])
        self.assertIn("const PAGE_DIR = location.pathname.replace(/[^/]*$/, '')", app, "the namespace is the directory of the page")
        self.assertIn("Store.migrateLegacyKeys();", app)
        self.assertIn("await Store.takeLegacyCard();", app)
        listener = app[app.index("window.addEventListener('storage'"):app.index("$('#stored-changed-reload')")]
        code = re.sub(r"//[^\n]*", "", re.sub(r"'(?:\\.|[^'\\])*'", "''", listener))  # its code: no strings, no comments
        for not_there in ("reload(", "showMain(", "makeMainDevice(", "startOver(", "bootFromStore(", "free("):
            self.assertNotIn(not_there, code, "the event replaces nothing: the visitor decides")
        self.assertEqual(app.count("location.reload()"), 1, "one reload, the notice's button")
        template = (TOOLS / "web" / "template.html").read_text()
        for must in ('namespaced to this page', 'Two tabs of this page write the same image', 'id="stored-changed"',
                     'id="stored-changed-reload"', 'id="stored-changed-keep"', 'never for real funds',
                     'not safe to use other than for testing', 'anything that runs on this origin can still read'):
            self.assertIn(must, template, must)

    def test_the_page_chooses_the_frontend_and_the_module_is_made_with_it(self) -> None:
        """The SeedSigner frontend is chosen in the page (`?frontend=seedsigner`, the control of
        the header), its device has the joystick and the three buttons on the page, the browser
        build is made with the feature, the deploy judges the frontend's own harness, and the
        frontend keeps nothing (the Storage tab says so, and its buttons are off); on its page
        a key before the first boot is no device's, no story of the Specter frontend is played,
        and the boot opens no store of the browser. The Krux frontend (`?frontend=krux`, since
        2027-01-01) is chosen and kept the same way: the rules are made by the frontends that
        keep nothing, named once."""
        page = (TOOLS / "web" / "template.html").read_text()
        for id_ in ("frontend", "joystick", "storage-note-seedsigner", "stories-off-note"):
            self.assertIn(f'id="{id_}"', page)
        self.assertIn('value="seedsigner"', page)
        self.assertIn('value="krux"', page, "the Krux frontend is a choice of the page")
        for key in ("UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3"):
            self.assertIn(f'data-key="{key}"', page)
        device = (TOOLS / "src" / "device.ts").read_text()
        self.assertIn("export function keepsNothing(frontend: Frontend): boolean", device, "the frontends that keep nothing are named once")
        self.assertIn("return frontend !== 'specter';", device, "the SeedSigner and Krux frontends keep nothing")
        self.assertIn("mod.Emulator.with_frontend(this.frontend,", device, "a frontend that keeps nothing is booted by its name")
        self.assertIn("history.replaceState", (TOOLS / "web" / "app.ts").read_text(), "the address keeps the choice")
        page_code = (TOOLS / "web" / "app.ts").read_text()
        self.assertIn("device && keepsNothing(device.frontend)", page_code, "a key before the first boot is no device's: the page does not throw")
        self.assertIn("if (storiesOff()) throw new Error(STORIES_OFF);", page_code, "no story of the Specter frontend is played on the SeedSigner or the Krux page")
        self.assertIn("keepsNothing(pageFrontend()) ? makeMainDevice() : await bootFromStore()", page_code, "the SeedSigner and Krux boots open no store of the browser")
        self.assertIn("blur();", page_code, "the control of the header gives up the focus with its choice")
        self.assertIn("b.disabled = storiesOff();", page_code, "a story's play is off under the SeedSigner and the Krux frontends")
        self.assertIn("function kruxKey(k: string): string | null", page_code, "the keyboard is the three keys of the Amigo under the Krux frontend")
        self.assertIn("!keepsNothing(this.frontend)) this.insertCard(opts.cardBlocks)", device, "the typed Device gives no card to a frontend that keeps nothing")
        build = (TOOLS / "build.sh").read_text()
        self.assertIn('FEATURES="${SPECTE_WASM_FEATURES-seedsigner,krux}"', build, "the browser build is made with the two features")
        self.assertIn('--features "$FEATURES"', build)
        manifest = (BOARD / "wasm" / "Cargo.toml").read_text()
        self.assertIn('seedsigner = ["dep:specte-seedsigner", "specte-device/seedsigner"]', manifest)
        self.assertIn('krux = ["dep:specte-krux", "specte-device/krux"]', manifest)
        workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text()
        self.assertIn("harness/seedsigner.ts", workflow)
        self.assertIn('grep -qx "${want} passed, 0 failed" build/wasm-emulator/seedsigner.txt', workflow)

    def test_the_recordings_of_the_seedsigner_frontend_are_what_its_harness_replays(self) -> None:
        """Every story harness/seedsigner.ts replays has its recording beside the stories, made
        by the device's own test (docs/development.md says the command), and no frame is in them."""
        recorded = ROOT / "spec" / "seedsigner" / "recorded"
        names = [story["name"] for story in json.loads((ROOT / "spec" / "seedsigner" / "stories" / "p0.json").read_text(encoding="utf-8"))["stories"]]
        names.append("p2_xpub_export")
        seen = 0
        for path in sorted(recorded.glob("*.json")):
            for name, story in json.loads(path.read_text(encoding="utf-8")).items():
                self.assertIn(name, names)
                seen += 1
                for step in story["steps"]:
                    self.assertNotIn("frame", step, "the recordings carry no frame")
                    for field in ("screen", "title", "buttons", "keys", "labels", "note", "message"):
                        self.assertIn(field, step)
        self.assertEqual(seen, len(names))

    def test_the_page_keeps_one_handle_for_its_console_and_its_live_test(self) -> None:
        """The bundle is one IIFE: nothing of the page is global unless it is put there. The
        classic page had `device` and `Store` as globals by the accident of a classic script, and
        the live-page driver reads them (`verify_live.py`); the typed page keeps them as one
        named handle, `window.specte`, and puts nothing else on the window."""
        app = (TOOLS / "web" / "app.ts").read_text()
        self.assertEqual(re.findall(r"\bwindow\.(\w+)\s*=[^=]", app), ["specte"])
        self.assertIn("interface Window", app, "the handle is typed: `declare global`")
        self.assertIn("get device(): Device | null", app, "`device` is read live: the page replaces it on a Reset")
        self.assertIn("store: Store", app)

    def test_the_device_mode_the_app_and_the_ways_of_a_phone(self) -> None:
        """The device mode (2026-12-31): the frame of each device around the panel — the glass,
        the board's strip with its RESET button and its light; the SeedSigner's case with the
        joystick and the three keys — entered by the header's button, kept in the settings,
        left by the strip, by Esc and by the browser's own way out of its fullscreen; the
        Fullscreen API, the orientation lock, the wake lock and the vibration are asked of the
        platform and nowhere assumed. The page links a manifest that says what it is, with
        icons the packer draws, so a visitor installs it as an app. On a phone the SeedSigner
        panel no longer stands beside its joystick, squeezed; the warning scrolls to its button
        where the screen is short."""
        page = (TOOLS / "web" / "template.html").read_text()
        app = (TOOLS / "web" / "app.ts").read_text()
        for id_ in ("btn-device", "device", "bezel", "bezel-label", "board", "btn-board-reset", "led", "btn-device-exit",
                    "btn-device-tools", "btn-device-fullscreen", "btn-install", "drawer-handle", "turn-hint"):
            self.assertEqual(page.count(f'id="{id_}"'), 1, id_)
        self.assertIn('<div id="research-banner" role="region" aria-label="research build" inert>', page,
                      "the strip of the device mode is the banner: behind the warning, its buttons are the page's")
        self.assertIn('id="device-controls"', page)
        self.assertIn('content="width=device-width, initial-scale=1, viewport-fit=cover"', page, "the page goes under the bars of a phone, and its style keeps to the safe areas")
        self.assertIn('rel="manifest" href="manifest.webmanifest"', page)
        self.assertIn('name="apple-mobile-web-app-capable" content="yes"', page)
        self.assertIn('rel="apple-touch-icon" href="apple-touch-icon.png"', page)
        self.assertIn("never for real funds", page[page.index('id="research-words"'):page.index('id="device-controls"')], "the strip keeps the warning")
        # the frame: the numbers of the style are the numbers of the page
        for css, js in (("--disco-w: 532; --disco-h: 956;", "specter: { w: 532, h: 956 }"),
                        ("--pill-w: 268; --pill-h: 408;", "seedsigner: { w: 268, h: 408 }")):
            self.assertIn(css, page)
            self.assertIn(js, app)
        for what in ("function fitDevice(): void", "Math.min(availW / frame.w, availH / frame.h)", "settings.device = on;",
                     "if (settings.device === true) setDeviceMode(true, false);", # a load enters the mode and asks no fullscreen: that needs a gesture
                     "if (!document.fullscreenElement && deviceModeOn()) setDeviceMode(false, false);", # the browser's way out is the mode's
                     "else if (e.key === 'Escape' && deviceModeOn()) {", "if (!document.documentElement.requestFullscreen || document.fullscreenElement) return;",
                     "screen.orientation.lock('portrait')", "navigator.wakeLock.request('screen')", "navigator.vibrate(8)",
                      "await document.documentElement.requestFullscreen({ navigationUI: 'hide' });",
                      # what the read of the first head found (ops #786): the sheet is a sheet from the first script;
                      # a hold of the wake lock owns the asks it made; a press's click is known by its time; the
                      # board's light goes out when the device stops; the parts of the frame follow its scale
                      "syncSheet(); // the drawer is a sheet on a narrow page from the first script",
                      "if (holdNo !== wakeHold) {", "performance.now() - pressed < 700",
                      "lightOut(); // the device is gone; Reset brings it back", "box.style.fontSize = (14 * s).toFixed(2) + 'px';",
                     "window.addEventListener('beforeinstallprompt'", "window.addEventListener('appinstalled'"):
            self.assertIn(what, app, what)
        for what in ("@media (max-width: 720px)", "grid-template-rows: minmax(0, 1fr) auto;", "body.sheet #drawer", "overflow: auto; /* a small phone's screen",
                     "env(safe-area-inset-bottom, 0px)", "touch-action: none;", "body.device-mode #page-header { display: none; }",
                     'id="btn-device" aria-pressed="false"', "overflow: hidden; /* a frame as short as a phone held sideways",
                     "matchMedia('(max-width: 1000px)').matches) document.body.classList.add('sheet');"):
            self.assertIn(what, page, what)
        # the two counts of the console: the page's keys are the page's own, the device mode among them
        self.assertIn("device: typeof o['device'] === 'boolean' ? o['device'] : undefined,", app)
        # the deploy checks the manifest it publishes
        workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text()
        self.assertIn('grep -q \'rel="manifest" href="manifest.webmanifest"\' build/wasm-emulator/site/index.html', workflow)
        self.assertIn("tools/wasm-emulator/pack_emulator.py --check --out build/wasm-emulator/site/index.html", workflow)


class ThePacker(unittest.TestCase):
    def pack(self, glue: Path, out: Path) -> subprocess.CompletedProcess:
        return run(sys.executable, str(TOOLS / "pack_emulator.py"), "--glue", str(glue), "--out", str(out))

    def stand_ins(self, where: Path) -> Path:
        glue = where / "web"
        glue.mkdir()
        (glue / "specte_wasm_bg.wasm").write_bytes(b"\0asm" + bytes(60))
        (glue / "specte_wasm.js").write_text('function wasm_bindgen() { return "specte_wasm_bg.wasm"; }\n</script>x\n')
        (glue / "app.bundle.js").write_text('/* the page and jsQR, bundled: a stand-in */\n;window.__specte_bundle = true;\n')
        return glue

    def test_it_refuses_a_glue_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = self.pack(Path(tmp) / "nowhere", Path(tmp) / "out.html")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("build.sh --web", done.stderr)

    def test_it_refuses_a_glue_without_the_page_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            (glue / "app.bundle.js").unlink()
            done = self.pack(glue, Path(tmp) / "out.html")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("app.bundle.js", done.stderr)
        self.assertIn("build.sh --web", done.stderr)

    def test_it_packs_every_story_of_the_suite_and_leaves_no_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            out = Path(tmp) / "out.html"
            done = self.pack(glue, out)
            self.assertEqual(done.returncode, 0, done.stderr)
            html = out.read_text()
        for marker in MARKERS:
            self.assertNotIn(marker, html, marker)
        packed = json.loads(re.search(r'<script id="specte-stories" type="application/json">(.*?)</script>',
                                      html, re.S).group(1).replace("<\\/", "</"))
        self.assertEqual(sum(len(d.get("stories", [])) for d in packed.values()), stories_in_the_tree())
        self.assertIn("specte_wasm_bg.wasm", html)  # the glue of the page, inlined
        self.assertIn("window.__specte_bundle = true", html)  # the bundle of the page, inlined
        self.assertIn("<\\/script>x", html)  # a script text cannot close the tag early
        # the warning of the research build is part of the page: the modal, the banner, and the page inert behind it
        for must in ('id="warn-modal"', 'id="research-banner"', 'id="page-header" inert', 'id="page-main" inert',
                     'id="stored-changed"', 'namespaced to this page'):
            self.assertIn(must, html, must)
        # the scripts come in the order the page needs: the glue, which defines wasm_bindgen, then the bundle
        self.assertLess(html.index("function wasm_bindgen"), html.index("window.__specte_bundle"))

    def test_it_writes_the_manifest_and_the_icons_beside_the_page(self) -> None:
        """The page links `manifest.webmanifest`: the packer writes it beside the page — an app
        that stands alone, upright, and says what it is (a research build, never for real
        funds) — with the icons it names (192 and 512 pixels, and a 512 that bleeds to its
        edges for a launcher that masks its icons) and the touch icon of an iPhone, each a PNG
        of its size drawn by the packer from the geometry of the page's favicon; `--check` says
        whether what is beside a page is the packer's."""
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            out = Path(tmp) / "site" / "out.html"
            done = self.pack(glue, out)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("manifest.webmanifest", done.stdout)
            self.assertIn("from __future__ import annotations", (TOOLS / "pack_emulator.py").read_text(),
                          "the packer's annotations are not evaluated: `X | None` needs Python 3.10 at runtime, 3.9 with the future import")
            manifest = json.loads((out.parent / "manifest.webmanifest").read_text(encoding="utf-8"))
            self.assertEqual((manifest["display"], manifest["orientation"], manifest["start_url"], manifest["scope"]),
                             ("standalone", "portrait", "./", "./"))
            for member in ("name", "short_name", "description"):
                self.assertIn("specte-rs", manifest[member])
            for member in ("name", "description"):
                self.assertIn("never for real funds", manifest[member])
            self.assertEqual({(i["src"], i["sizes"], i["purpose"]) for i in manifest["icons"]},
                             {("icon-192.png", "192x192", "any"), ("icon-512.png", "512x512", "any"),
                              ("icon-512-maskable.png", "512x512", "maskable")})
            html = out.read_text()
            self.assertIn('rel="manifest" href="manifest.webmanifest"', html)
            self.assertIn('rel="apple-touch-icon" href="apple-touch-icon.png"', html)
            for name, size in (("icon-192.png", 192), ("icon-512.png", 512), ("icon-512-maskable.png", 512), ("apple-touch-icon.png", 180)):
                data = (out.parent / name).read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", name)
                self.assertEqual(struct.unpack(">II", data[16:24]), (size, size), name)
            checked = run(sys.executable, str(TOOLS / "pack_emulator.py"), "--check", "--out", str(out))
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            (out.parent / "icon-192.png").write_bytes(b"not the icon")
            checked = run(sys.executable, str(TOOLS / "pack_emulator.py"), "--check", "--out", str(out))
            self.assertEqual(checked.returncode, 1)
            self.assertIn("icon-192.png", checked.stdout)

    @unittest.skipUnless(WEB.joinpath("app.bundle.js").exists(), f"no page bundle at {WEB}: build.sh --web makes it")
    def test_the_page_bundle_of_the_build_carries_the_warning_and_the_runner(self) -> None:
        """The real bundle (minified): the page refuses to run without the warning of the
        research build, and its player goes through the module's reader."""
        bundle = WEB.joinpath("app.bundle.js").read_text()
        self.assertIn("the warning of the research build is missing from the page", bundle)
        self.assertIn("check_expectation", bundle)
        self.assertIn("stopped answering", bundle)
        self.assertIn("jsQR", bundle)  # the library's name survives the minifier in its own banner
        self.assertIn("window.specte=", bundle)  # the page's one handle, through the minifier


@unittest.skipUnless(GLUE.exists(), f"no glue at {GLUE}: tools/wasm-emulator/build.sh makes it")
@unittest.skipUnless((node_major_minor() or (0, 0)) >= (22, 18), "node 22.18 or later runs the TypeScript of the harnesses")
class AgainstTheModule(unittest.TestCase):
    def test_the_smoke_test_says_all_ok(self) -> None:
        done = run("node", str(TOOLS / "harness" / "smoke.ts"), env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertTrue(done.stdout.rstrip().endswith("ALL OK"), done.stdout[-500:])

    def test_a_flash_of_the_wrong_size_is_refused_never_erased(self) -> None:
        """The keystore of a visitor is not replaced by an erased chip because a file, or a
        stored image, has another length: the module refuses it and says so."""
        script = (
            "const wasm = require(process.env.SPECTE_WASM_GLUE_TEST);"
            "const n = wasm.flash_size();"
            "if (!(n > 0) || n % 1024 !== 0) throw new Error('flash_size says ' + n);"
            "  for (const len of [n - 1, n + 1, 1000, 0]) {"
            "    let refused = false;"
            "    try { new wasm.Emulator('regtest', 'real', new Uint8Array(len), null, ''); }"
            "    catch (e) { refused = /nothing was erased/.test(String(e)); }"
            "    if (!refused) throw new Error('a flash of ' + len + ' bytes was taken');"
            "  }"
            "  const emu = new wasm.Emulator('regtest', 'real', new Uint8Array(n).fill(0xFF), null, ''); emu.free();"
            "  let card = false;"
            "  try { new wasm.Emulator('regtest', 'real', null, new Uint8Array(wasm.card_max_bytes() + 512), ''); } catch (e) { card = true; }"
            "  if (!card) throw new Error('an oversized card was taken');"
            "  console.log('OK ' + n);"
        )
        done = run("node", "-e", script, env={"SPECTE_WASM_GLUE_TEST": str(GLUE)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("OK "), done.stdout)

    def test_every_story_of_the_suite_replays_with_nothing_unread(self) -> None:
        began = time.monotonic()
        done = run("node", str(TOOLS / "harness" / "stories.ts"), env=glue_env())
        took = time.monotonic() - began
        self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-2000:])
        count = stories_in_the_tree()
        self.assertRegex(done.stdout.rstrip().splitlines()[-1], rf"^{count} passed, 0 failed$")
        self.assertNotIn("not read", done.stdout, "every expectation is read, by the module")
        self.assertNotIn("FAIL", done.stdout)
        print(f"\n  {count} stories in {took:.1f} s under node", file=sys.stderr)

    def test_the_seedsigner_frontend_boots_replays_its_stories_and_keeps_nothing(self) -> None:
        """On the module made with the feature: the SeedSigner frontend boots into a 240 by 240
        panel, replays its stories as the device application on the host recorded them, refuses
        a frontend it does not know and a storage it does not keep (a card is not put in it),
        and dumps no flash and no card. (A module made without the feature refuses the frontend
        with the device's own words, `SEEDSIGNER_NOT_BUILT`: no test builds the module a second
        time without the feature; the read of #650 on specte-rs says the run that holds it.)"""
        done = run("node", str(TOOLS / "harness" / "seedsigner.ts"), env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-2000:])
        want = seedsigner_stories_in_the_tree()
        self.assertRegex(done.stdout.rstrip().splitlines()[-1], rf"^{want} passed, 0 failed$")
        self.assertNotIn("FAIL", done.stdout)
        script = (
            "const wasm = require(process.env.SPECTE_WASM_GLUE_TEST);"
            "let refused = false;"
            "try { wasm.Emulator.with_frontend('nope', 'regtest', 'real', null, null, ''); } catch (e) { refused = /a frontend of specter, seedsigner or krux/.test(String(e)); }"
            "if (!refused) throw new Error('a frontend of another name was taken');"
            "const n = wasm.flash_size(); refused = false;"
            "try { wasm.Emulator.with_frontend('seedsigner', 'regtest', 'real', new Uint8Array(n).fill(0xFF), null, ''); } catch (e) { refused = /no keystore and no card/.test(String(e)); }"
            "if (!refused) throw new Error('a flash was taken for the SeedSigner frontend');"
            "const emu = wasm.Emulator.with_frontend('seedsigner', 'regtest', 'real', null, null, '');"
            "const size = Array.from(emu.size()); if (String(size) !== '240,240') throw new Error('the panel is ' + size);"
            "emu.opening(); const id = emu.identity(); if (!/\"frontend\":\"seedsigner\"/.test(id)) throw new Error(id);"
            "if (emu.flash_dump().length !== 0 || emu.card_dump().length !== 0) throw new Error('the SeedSigner frontend dumps a storage');"
            "refused = false; try { emu.insert_card(32); } catch (e) { refused = /have no card/.test(String(e)); } if (!refused) throw new Error('a card was put in the SeedSigner frontend');"
            "emu.remove_card();"
            "const op = emu.command(JSON.stringify({cmd:'button', value:'DOWN'})); if (op.lines().includes('\"ok\":false')) throw new Error('the joystick is refused'); op.free();"
            "emu.free(); console.log('OK ' + size.join('x'));"
        )
        done = run("node", "-e", script, env={"SPECTE_WASM_GLUE_TEST": str(GLUE)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("OK 240x240"), done.stdout)

    @unittest.skipUnless(os.environ.get("SPECTE_WASM_GLUE_NOFEATURE"),
                         "no module built without the feature is named: SPECTE_WASM_GLUE_NOFEATURE=<the nodejs/specte_wasm.js of SPECTE_WASM_FEATURES= SPECTE_WASM_OUT=DIR tools/wasm-emulator/build.sh --nodejs>")
    def test_a_module_made_without_the_feature_refuses_the_frontend_in_the_words_of_the_device(self) -> None:
        """The arm no build of the page makes twice: on a module built WITHOUT the feature
        `with_frontend('seedsigner')` is refused with `SEEDSIGNER_NOT_BUILT`, the device's own
        words (whatever the case or the spaces of the name), a name that is no frontend with the
        other words, and the Specter frontend boots there. Runs only where such a module is named
        (`SPECTE_WASM_GLUE_NOFEATURE`); skipped elsewhere, as a skip."""
        script = (
            "const wasm = require(process.env.SPECTE_WASM_GLUE_NOFEATURE);"
            "const words = /this build was not made with the SeedSigner frontend/;"
            "for (const name of ['seedsigner', 'SEEDSIGNER', ' SeedSigner ']) {"
            "  try { wasm.Emulator.with_frontend(name, 'regtest', 'real', null, null, ''); throw new Error(name + ' was taken'); }"
            "  catch (e) { if (!words.test(String(e))) throw new Error(name + ': ' + e); }"
            "}"
            "try { wasm.Emulator.with_frontend('nope', 'regtest', 'real', null, null, ''); throw new Error('nope was taken'); }"
            "catch (e) { if (!/a frontend of specter, seedsigner or krux/.test(String(e))) throw new Error('nope: ' + e); }"
            "const emu = new wasm.Emulator('regtest', 'real', null, null, ''); emu.opening();"
            "const id = emu.identity(); if (!/\"frontend\":\"specter-diy\"/.test(id)) throw new Error(id);"
            "const size = emu.size().join('x'); if (size !== '480x800') throw new Error('the panel is ' + size);"
            "emu.free(); console.log('OK ' + size);"
        )
        done = run("node", "-e", script, env={"SPECTE_WASM_GLUE_NOFEATURE": os.environ["SPECTE_WASM_GLUE_NOFEATURE"]})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("OK 480x800"), done.stdout)

    def test_the_twelfth_key_is_compared_on_the_module(self) -> None:
        """The story that checks signing passes by its signatures, and fails on another
        signature, on a placeholder and on a key nothing reads: said by the harness."""
        done = run("node", str(TOOLS / "harness" / "expectations.ts"), env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertTrue(done.stdout.rstrip().endswith("ALL OK"), done.stdout[-500:])
        self.assertIn("the story as it is: passes", done.stdout)
        for said in ("a vector with another signature: fails", "a vector that is a placeholder: fails", "a key nothing reads: fails"):
            self.assertIn(said, done.stdout)

    def test_a_story_traces_step_by_step(self) -> None:
        legacy = json.loads((STORIES / "legacy_v1.json").read_text(encoding="utf-8"))
        story = next(s for s in legacy["stories"] if s["id"] == "onboarding.recover")
        done = run("node", str(TOOLS / "harness" / "trace.ts"), f"legacy_v1.json#{story['id']}",
                   env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertIn("screen: menu", done.stdout)

    @unittest.skipUnless(WEB.joinpath("app.bundle.js").exists(), "no page bundle: build.sh --web makes it")
    def test_the_typescript_of_the_tree_type_checks_strictly(self) -> None:
        """`tsc --noEmit` under `strict`, against the types wasm-bindgen wrote: needs the
        dependencies (`npm ci` under tools/wasm-emulator) and the d.ts of the build."""
        done = run("npm", "run", "check", cwd=TOOLS)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
