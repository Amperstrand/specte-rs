#!/usr/bin/env python3
"""The wasm module of the board (`specte-wasm`, the device application as a browser module)
and what packs and drives it: the tree says what it says, the scripts refuse what is not
theirs, and against a built module the harnesses replay the whole suite.

  .venv/bin/python rust/board/tools/test_wasm_emulator.py

The first classes read the tree and run the scripts on stand-ins: they need the tree and the
interpreter only. The last class needs the glue of the node target, which
`tools/wasm-emulator/build.sh` makes under `build/wasm-emulator/nodejs/` (or `SPECTE_WASM_GLUE`
names): with no glue there, each of its tests is skipped with the reason, and the file passes on
its other tests; with a glue there, the smoke test says `ALL OK` and the suite replays every
story of `spec/stories/*.json`, the count read from the tree, never written here.
"""

from __future__ import annotations

import json
import os
import re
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
JSQR = Path(os.environ.get("SPECTE_JSQR") or BUILD / "jsQR-1.4.0.js")

MARKERS = ("__WASM_B64__", "__STORIES_JSON__", "__JSQR_JS__", "__GLUE_JS__", "__APP_JS__")


def stories_in_the_tree() -> int:
    """Every story of every file of the suite, counted where it lies."""
    count = 0
    for path in sorted(STORIES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        count += len(data.get("stories", []))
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


class TheTree(unittest.TestCase):
    def test_the_crate_is_a_member_of_the_board_workspace(self) -> None:
        members = re.search(r"^members\s*=\s*\[(.*?)\]", (BOARD / "Cargo.toml").read_text(), re.S | re.M)
        self.assertIsNotNone(members)
        self.assertIn('"wasm"', members.group(1))
        self.assertTrue((BOARD / "wasm" / "src" / "lib.rs").is_file())

    def test_the_lock_carries_the_member_and_its_glue(self) -> None:
        lock = (BOARD / "Cargo.lock").read_text()
        for name in ("specte-wasm", "wasm-bindgen", "js-sys", "web-sys"):
            self.assertIn(f'name = "{name}"', lock, f"the lock of the board has no {name}")

    def test_the_crate_links_the_device_application_and_no_example_of_it(self) -> None:
        """The same `Session` the window and the loopback run: the lib of the device crate, the
        model and the wallet in their firmware form, and nothing of the examples."""
        manifest = (BOARD / "wasm" / "Cargo.toml").read_text()
        self.assertIn('specte-device = { path = "../device" }', manifest)
        self.assertIn('specte-crypto = { path = "../../crypto", default-features = false }', manifest)
        self.assertIn('specte-model = { workspace = true }', manifest)
        self.assertNotIn("[dev-dependencies]", manifest)
        self.assertIn('crate-type = ["cdylib", "rlib"]', manifest)
        source = (BOARD / "wasm" / "src" / "lib.rs").read_text()
        self.assertIn("#![forbid(unsafe_code)]", source)

    def test_the_target_is_not_in_the_pin(self) -> None:
        """The pin is the owner's (W3, D-79): the target is added to the toolchain by hand,
        and the build script says the command."""
        pin = (BOARD / "rust-toolchain.toml").read_text()
        self.assertNotIn("wasm32-unknown-unknown", pin)
        build = (TOOLS / "build.sh").read_text()
        self.assertIn("rustup target add $TARGET --toolchain $TOOLCHAIN", build)
        self.assertIn("--locked", build)

    def test_the_harnesses_and_the_page_know_the_tree_from_their_own_place(self) -> None:
        """No path of a host is written in them: the root and the glue are resolved from the
        file's own place, and the environment names another."""
        for name in ("harness/smoke.js", "harness/stories.js", "harness/trace.js"):
            text = (TOOLS / name).read_text()
            self.assertNotRegex(text, r"/home/|/tmp/|/root/", name)
            self.assertIn("path.resolve(__dirname", text, name)
            self.assertIn("process.env.SPECTE_WASM_GLUE", text, name)
        for name in ("harness/stories.js", "harness/trace.js"):
            self.assertIn("process.env.SPECTE_ROOT", (TOOLS / name).read_text(), name)
        for name in ("pack_emulator.py", "verify_browser.py", "verify_stories_browser.py",
                     "build.sh", "web/app.js", "web/template.html", "README.md"):
            self.assertNotRegex((TOOLS / name).read_text(), r"/home/|/tmp/|/root/|ai-legion|hp-tg01|x280|192\.168\.", name)

    def test_the_page_packs_from_markers_the_packer_fills(self) -> None:
        template = (TOOLS / "web" / "template.html").read_text()
        for marker in MARKERS:
            self.assertEqual(template.count(marker), 1, marker)
        self.assertIn("wasm_bindgen(", (TOOLS / "web" / "app.js").read_text())
        self.assertIn("wasm_bindgen.Emulator(", (TOOLS / "web" / "app.js").read_text())


class ThePacker(unittest.TestCase):
    def pack(self, glue: Path, jsqr: Path, out: Path) -> subprocess.CompletedProcess:
        return run(sys.executable, str(TOOLS / "pack_emulator.py"), "--glue", str(glue),
                   "--jsqr", str(jsqr), "--out", str(out))

    def stand_ins(self, where: Path) -> Path:
        glue = where / "web"
        glue.mkdir()
        (glue / "specte_wasm_bg.wasm").write_bytes(b"\0asm" + bytes(60))
        (glue / "specte_wasm.js").write_text('function wasm_bindgen() { return "specte_wasm_bg.wasm"; }\n</script>x\n')
        return glue

    def test_it_refuses_a_glue_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = self.pack(Path(tmp) / "nowhere", Path(tmp) / "no.js", Path(tmp) / "out.html")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("build.sh --web", done.stderr)

    def test_it_refuses_a_jsqr_that_is_not_the_pin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            jsqr = Path(tmp) / "jsqr.js"
            jsqr.write_text("// not the pin\n")
            done = self.pack(glue, jsqr, Path(tmp) / "out.html")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("not jsQR 1.4.0", done.stderr)

    def test_it_packs_every_story_of_the_suite_and_leaves_no_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            jsqr = Path(tmp) / "pin.js"
            jsqr.write_bytes(b"// jsQR 1.4.0, a stand-in for the test\n")
            out = Path(tmp) / "out.html"
            # the packer compares the digest of the file with its pin: the pin is set to the
            # stand-in's for this one run, so the test packs without the 400 KB of the real file
            script = (
                "import hashlib, importlib.util, sys\n"
                f"spec = importlib.util.spec_from_file_location('pack_emulator', {str(TOOLS / 'pack_emulator.py')!r})\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "m.JSQR_SHA256 = hashlib.sha256(open(sys.argv[3], 'rb').read()).hexdigest()\n"
                "sys.argv = ['pack_emulator.py', '--glue', sys.argv[1], '--jsqr', sys.argv[3], '--out', sys.argv[2]]\n"
                "sys.exit(m.main())\n"
            )
            done = run(sys.executable, "-c", script, str(glue), str(out), str(jsqr))
            self.assertEqual(done.returncode, 0, done.stderr)
            html = out.read_text()
        for marker in MARKERS:
            self.assertNotIn(marker, html, marker)
        packed = json.loads(re.search(r'<script id="specte-stories" type="application/json">(.*?)</script>',
                                      html, re.S).group(1).replace("<\\/", "</"))
        self.assertEqual(sum(len(d.get("stories", [])) for d in packed.values()), stories_in_the_tree())
        self.assertIn("specte_wasm_bg.wasm", html)  # the glue of the page, inlined
        self.assertIn("<\\/script>x", html)  # a script text cannot close the tag early
        # the warning of the research build is part of the page: the modal, the banner, and the page inert behind it
        for must in ('id="warn-modal"', 'id="research-banner"', 'id="page-header" inert', 'id="page-main" inert', "throw new Error('the warning of the research build is missing"):
            self.assertIn(must, html, must)

    @unittest.skipUnless(JSQR.exists(), f"no jsQR of the pin at {JSQR} (the packer fetches it once)")
    def test_the_jsqr_of_the_pin_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glue = self.stand_ins(Path(tmp))
            done = self.pack(glue, JSQR, Path(tmp) / "out.html")
        self.assertEqual(done.returncode, 0, done.stderr)


@unittest.skipUnless(GLUE.exists(), f"no glue at {GLUE}: tools/wasm-emulator/build.sh makes it")
class AgainstTheModule(unittest.TestCase):
    def test_the_smoke_test_says_all_ok(self) -> None:
        done = run("node", str(TOOLS / "harness" / "smoke.js"), env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertTrue(done.stdout.rstrip().endswith("ALL OK"), done.stdout[-500:])

    def test_a_flash_of_the_wrong_size_is_refused_never_erased(self) -> None:
        """The keystore of a visitor is not replaced by an erased chip because a file, or a
        stored image, has another length: the module refuses it and says so."""
        script = (
            "const wasm = require(process.env.SPECTE_WASM_GLUE_TEST);"
            "(async () => { await wasm;"
            "  const n = wasm.flash_size();"
            "  if (!(n > 0) || n % 1024 !== 0) throw new Error('flash_size says ' + n);"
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
            "})().catch(e => { console.error(String(e)); process.exit(1); });"
        )
        done = run("node", "-e", script, env={"SPECTE_WASM_GLUE_TEST": str(GLUE)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("OK "), done.stdout)

    def test_every_story_of_the_suite_replays(self) -> None:
        began = time.monotonic()
        done = run("node", str(TOOLS / "harness" / "stories.js"), env=glue_env())
        took = time.monotonic() - began
        self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-2000:])
        count = stories_in_the_tree()
        self.assertRegex(done.stdout.rstrip().splitlines()[-1], rf"^{count} passed, 0 failed$")
        print(f"\n  {count} stories in {took:.1f} s under node", file=sys.stderr)

    def test_a_story_traces_step_by_step(self) -> None:
        legacy = json.loads((STORIES / "legacy_v1.json").read_text(encoding="utf-8"))
        story = next(s for s in legacy["stories"] if s["id"] == "onboarding.recover")
        done = run("node", str(TOOLS / "harness" / "trace.js"), f"legacy_v1.json#{story['id']}",
                   env=glue_env())
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertIn("screen: menu", done.stdout)


if __name__ == "__main__":
    unittest.main()
