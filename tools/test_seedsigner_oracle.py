#!/usr/bin/env python3
"""The SeedSigner oracle on the REAL upstream (``tools/wallets/oracles/seedsigner_oracle.py``),
when the environment names the checkout:

- the first screen is Home, and a second run gives a byte-identical first line;
- the landed stories of ``spec/seedsigner/stories/p0.json`` replayed as ``button`` commands
  give, at every step, the View class, the title, the focus and the rows of the Rust device's
  recording (``spec/seedsigner/recorded/p0.json``) — for the stories the device carries as far
  as the upstream does;
- a key is loaded by ``mnemonic`` (the upstream's own entry of the words) and the key's menu is
  reached;
- the letters of a passphrase typed on the keyboard are in no line of the protocol, on the
  keyboard nor on its review;
- the endings: the power-off screen ends the run (exit 0); a forced death of the application
  is the ``error`` event, an ``ok:false`` and exit 1;
- the refusals: an unknown key, an unknown command, a click on an absent row, a tap, a PIN.

    SPECTE_SEEDSIGNER_ROOT=<checkout> SPECTE_SEEDSIGNER_PYTHON=<venv>/bin/python \\
        PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_seedsigner_oracle.py -v

Without ``SPECTE_SEEDSIGNER_ROOT`` the tests on the upstream are skipped (the file is NOT in
``tools_tests`` of ``tools/gate.sh``: a lane runs it by hand with the environment); the unit
tests run with the interpreter of the repository alone. It needs the checkout of
SeedSigner/SeedSigner at its pin and an interpreter that carries what the upstream imports
(Pillow, embit, qrcode, pyzbar, urtypes: ``SPECTE_SEEDSIGNER_PYTHON``). No display is needed
at any point. One oracle a process, under ``timeout 170``.
"""

import argparse
import hashlib
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ORACLES = ROOT / "tools" / "wallets" / "oracles"
sys.path.insert(0, str(ORACLES))

import explore  # noqa: E402
import frames  # noqa: E402
import seedsigner_oracle as oracle  # noqa: E402

SEEDSIGNER = os.environ.get("SPECTE_SEEDSIGNER_ROOT")
PYTHON = os.environ.get("SPECTE_SEEDSIGNER_PYTHON")
STORIES = ROOT / "spec" / "seedsigner" / "stories" / "p0.json"
RECORDED = ROOT / "spec" / "seedsigner" / "recorded" / "p0.json"
# the stories of p0 the device carries as far as the upstream does, compared step by step
SAME_STORIES = ("p0_home", "p0_home_grid", "p0_power_options", "p0_seeds_menu", "p0_load_seed", "p0_back_stack", "p0_camera_error")
# ...and those where the device stops at its own "Work In Progress" screen: compared up to
# the first such step
UNTIL_NOT_IMPLEMENTED = ("p0_settings_menu", "p0_settings_advanced", "p0_tools")
TWELVE = "abandon " * 11 + "about"
FINGERPRINT = "73c5da0a"

why = None
if not SEEDSIGNER:
    why = "SPECTE_SEEDSIGNER_ROOT does not name the checkout of SeedSigner/SeedSigner"
elif not os.path.isfile(os.path.join(SEEDSIGNER, "src", "main.py")):
    why = "%s is no checkout of SeedSigner/SeedSigner" % SEEDSIGNER
elif not PYTHON or not os.path.isfile(PYTHON):
    why = "no interpreter with the upstream's dependencies: set SPECTE_SEEDSIGNER_PYTHON"


class Unit(unittest.TestCase):
    """What needs no upstream."""

    def test_labels_keep_the_draw_order_and_drop_icons_and_shadows(self):
        draws = [
            {"op": "text", "text": "Home"},
            {"op": "text", "text": "\ue910"},       # the power icon
            {"op": "rectangle", "args": [[0, 0, 240, 240]]},
            {"op": "text", "text": "Scan a QR code"},
            {"op": "text", "text": "Scan a QR code"},  # the shadow of the caption
            {"op": "text", "text": "Scan a QR code"},  # and once more
            {"op": "text", "text": " "},
        ]
        self.assertEqual(oracle.labels_of(draws), ["Home", "Scan a QR code"])

    def test_a_mnemonic_is_checked_before_anything_moves(self):
        live = oracle.LiveInput.__new__(oracle.LiveInput)
        self.assertEqual(live.words_of(TWELVE), TWELVE.split())
        with self.assertRaises(oracle.Refused) as caught:
            live.words_of("abandon " * 10 + "about")
        self.assertIn("12 or 24 words", str(caught.exception))

    def test_the_settings_option_reads_json_or_a_file(self):
        self.assertEqual(oracle.settings_of('{"locale": "en", "network": "T"}'), {"locale": "en", "network": "T"})
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"persistent_settings": "D"}, f)
            path = f.name
        self.addCleanup(os.remove, path)
        self.assertEqual(oracle.settings_of("@" + path), {"persistent_settings": "D"})
        with self.assertRaises(argparse.ArgumentTypeError):
            oracle.settings_of("[1]")

    def test_the_keys_of_the_device_and_the_test_mnemonic(self):
        self.assertEqual(oracle.BUTTONS, ("UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3"))
        self.assertEqual(len(oracle.TEST_MNEMONIC.split()), 12)
        self.assertTrue(oracle.is_icon("\ue910"))
        self.assertFalse(oracle.is_icon("ab\ue910"))


class Console:
    """The oracle as a process: the protocol lines in, the events out."""

    def __init__(self, out_dir, stderr_path, *options):
        cmd = [PYTHON, str(ORACLES / "seedsigner_oracle.py"), "regtest", "--frontend=seedsigner", "--seedsigner", SEEDSIGNER,
               "--out", out_dir, "--name", "live", "--run-dir", out_dir + ".run"] + list(options)
        self.out_dir = out_dir
        self.lines = []
        self.noise = []
        self.stderr_path = stderr_path
        self.stderr_file = open(stderr_path, "w")
        self.proc = subprocess.Popen(["timeout", "170"] + cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr_file,
                                     text=True, bufsize=1, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.events = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in self.proc.stdout:
            raw = raw.rstrip("\n")
            if not raw.startswith("{"):
                self.noise.append(raw)
                continue
            self.lines.append(raw)
            self.events.put(json.loads(raw))
        self.events.put(None)

    def until(self, kinds, timeout=150):
        """The events up to the first of `kinds` (the last one included)."""
        out, began = [], time.monotonic()
        while True:
            try:
                ev = self.events.get(timeout=max(0.1, timeout - (time.monotonic() - began)))
            except queue.Empty:
                raise AssertionError("no %s within %s s; had %r" % (kinds, timeout, out[-3:]))
            if ev is None:
                raise AssertionError("the oracle closed its console (exit %s); stderr: %s" % (self.proc.poll(), self.stderr_tail()))
            out.append(ev)
            if ev.get("event") in kinds:
                return out

    def first(self):
        return self.until(["screen"])[-1]

    def act(self, cmd):
        self.proc.stdin.write(json.dumps(cmd) + "\n")
        self.proc.stdin.flush()
        out = self.until(["ack"])
        return [e for e in out if e["event"] == "screen"], [e for e in out if e["event"] == "error"], out[-1]

    def keys(self, *names):
        out = []
        for name in names:
            screens, errors, ack = self.act({"cmd": "button", "value": name})
            assert ack["ok"], ack
            out.append(screens[-1])
        return out

    def stderr_tail(self):
        with open(self.stderr_path, encoding="utf-8", errors="replace") as f:
            return f.read()[-600:]

    def close(self):
        """EOF on its stdin: the oracle exits 0 at once; its pipes and files are closed."""
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:  # noqa: BLE001
            self.proc.kill()
        for handle in (self.proc.stdin, self.proc.stdout, self.stderr_file):
            try:
                handle.close()
            except Exception:  # noqa: BLE001
                pass
        return self.proc.returncode


def focus_of(note):
    """The focus part of a note: the device's own, or the oracle's after its headline."""
    return note.split(";focus=")[-1] if "focus=" in note else note


@unittest.skipIf(why is not None, why)
class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="seedsigner-oracle-"))

        def remove():
            import shutil

            shutil.rmtree(cls.dir, ignore_errors=True)

        cls.addClassCleanup(remove)
        with open(STORIES, encoding="utf-8") as f:
            cls.stories = json.load(f)["stories"]
        with open(RECORDED, encoding="utf-8") as f:
            cls.recorded = json.load(f)

    def console(self, *options):
        c = Console(str(self.dir / ("live%d" % len(list(self.dir.iterdir())))), str(self.dir / ("live%d.stderr" % len(list(self.dir.iterdir())))), *options)
        self.addCleanup(c.close)
        return c

    def test_the_first_screen_is_home_twice(self):
        first = self.console().first()
        self.assertEqual(first["event"], "screen")
        self.assertEqual(first["seq"], 0)
        self.assertEqual(first["frontend"], "seedsigner")
        self.assertEqual(first["screen"], "MainMenuView")
        self.assertEqual(first["state"], "MainMenuView.MainMenuScreen")
        self.assertEqual(first["title"], "Home")
        self.assertEqual(first["note"], "focus=0")
        self.assertEqual(first["buttons"], [{"text": t} for t in ["Scan", "Seeds", "Tools", "Settings"]])
        self.assertEqual(first["popup"], False)
        self.assertEqual(first["error"], None)
        self.assertEqual(sorted(first["oracle"]), ["draws", "draws_sha256", "focus", "items", "kind", "poll", "screen_class", "symbol", "t", "view", "widget"])
        again = self.console().first()
        self.assertEqual(json.dumps(again, separators=(",", ":")), json.dumps(first, separators=(",", ":")))
        self.assertEqual(hashlib.sha256(self.lines_of(again)).hexdigest(), hashlib.sha256(self.lines_of(first)).hexdigest())

    def lines_of(self, screen):
        return json.dumps(screen, separators=(",", ":")).encode()

    def test_the_landed_stories_give_the_screens_of_the_device(self):
        by_name = {s["name"]: s for s in self.stories}
        for name in SAME_STORIES + UNTIL_NOT_IMPLEMENTED:
            with self.subTest(story=name):
                c = self.console()
                got = [c.first()] + c.keys(*by_name[name]["keys"])
                c.close()
                for n, (want, have) in enumerate(zip(self.recorded[name]["steps"], got)):
                    if name in UNTIL_NOT_IMPLEMENTED and want["screen"] == "NotYetImplementedView":
                        break   # the device stops here; the upstream goes on (asserted below)
                    with self.subTest(story=name, step=n):
                        self.assertEqual(have["screen"], want["screen"], have["state"])
                        self.assertEqual(have["title"], want["title"])
                        self.assertEqual(focus_of(have["note"]), focus_of(want["note"]), have["note"])
                        rows = [b["text"] for b in have["buttons"] if "key" not in b]
                        if name in UNTIL_NOT_IMPLEMENTED:
                            # the device labels the two "New seed" rows by what their icons mean
                            self.assertEqual([r.replace(" (camera)", "").replace(" (dice)", "") for r in want["buttons"]], rows)
                        else:
                            self.assertEqual(rows, want["buttons"])
                if name in UNTIL_NOT_IMPLEMENTED:
                    self.assertNotEqual(got[n]["screen"], "NotYetImplementedView", "the upstream has the screen the device lacks")

    def test_a_key_is_loaded_by_the_entry_and_its_menu_is_reached(self):
        c = self.console()
        c.first()
        screens, errors, ack = c.act({"cmd": "mnemonic", "value": TWELVE})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(errors, [])
        self.assertEqual(screens[-1]["screen"], "SeedFinalizeView")
        self.assertEqual(screens[-1]["title"], "Finalize Seed")
        self.assertEqual(screens[-1]["message"], FINGERPRINT)
        self.assertEqual([b["text"] for b in screens[-1]["buttons"]], ["Done", "BIP-39 Passphrase"])
        screens, _, ack = c.act({"cmd": "click", "text": "Done"})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "SeedOptionsView")
        self.assertEqual(screens[-1]["title"], FINGERPRINT)
        self.assertEqual([b["text"] for b in screens[-1]["buttons"]][:2], ["Scan transaction", "Export xpub"])
        self.assertEqual(c.close(), 0)
        # an invalid phrase: the upstream's own screen rejects it, the command is refused there
        c = self.console()
        c.first()
        screens, _, ack = c.act({"cmd": "mnemonic", "value": "abandon " * 11 + "zoo"})
        self.assertFalse(ack["ok"], ack)
        self.assertIn("checksum failure", ack["error"])
        self.assertEqual(c.act({"cmd": "screen"})[0][-1]["screen"], "SeedMnemonicInvalidView")
        self.assertEqual(c.close(), 0)

    def test_the_letters_of_a_passphrase_are_in_no_line(self):
        c = self.console()
        c.first()
        c.act({"cmd": "mnemonic", "value": TWELVE})
        c.act({"cmd": "click", "text": "BIP-39 Passphrase"})
        notes = []
        for value in ("hunter2", " Xy"):
            screens, _, ack = c.act({"cmd": "type", "value": value})
            self.assertTrue(ack["ok"], ack)
            self.assertEqual(screens[-1]["screen"], "SeedAddPassphraseView")
            notes.append(screens[-1]["note"])
        self.assertEqual(notes, ["7 characters; page=123", "10 characters; page=abc"])
        screens, _, ack = c.act({"cmd": "click", "text": "Save"})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "SeedReviewPassphraseView")
        screens, _, ack = c.act({"cmd": "click", "text": "Done"})
        self.assertEqual(screens[-1]["screen"], "SeedOptionsView")
        self.assertNotEqual(screens[-1]["title"], FINGERPRINT)   # the passphrase changes it
        self.assertEqual(c.close(), 0)
        # no letter of the secret in any line the protocol wrote: only counts, and stars
        for line in c.lines:
            lowered = line.lower()
            for fragment in ("hunter", "er2", "xy"):
                self.assertNotIn(fragment, lowered, line[:200])
        masked = [e for e in map(json.loads, c.lines) if e.get("event") == "screen" and any("*" in t for t in e["labels"])]
        self.assertEqual(len(masked), 3, [e["state"] for e in masked])   # the keyboard twice, the review once

    def test_the_endings(self):
        # the power-off screen: the upstream waits for the user to unplug; the run ends there
        c = self.console()
        c.first()
        c.act({"cmd": "click", "text": "<top>"})
        screens, errors, ack = c.act({"cmd": "click", "text": "Power off"})
        self.assertEqual(errors, [])
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "PowerOffView")
        self.assertEqual(screens[-1]["title"], "Just Unplug It")
        self.assertEqual(screens[-1]["message"], "It is safe to disconnect power at any time.")
        self.assertEqual(c.proc.wait(timeout=20), 0)
        with open(os.path.join(c.out_dir, "live.json"), encoding="utf-8") as f:
            recording = json.load(f)
        self.assertEqual(recording["ended"], "finished")
        self.assertEqual([s["input"] for s in recording["steps"]], [{"k": "UP"}, {"k": "PRESS"}, {"k": "RIGHT"}, {"k": "PRESS"}])
        # the restart: the process would be replaced; the run ends on the "Restarting" screen
        c = self.console()
        c.first()
        c.act({"cmd": "click", "text": "<top>"})
        screens, errors, ack = c.act({"cmd": "click", "text": "Restart"})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "RestartView")
        self.assertEqual(screens[-1]["title"], "Restarting")
        self.assertEqual(c.proc.wait(timeout=20), 0)
        # a forced death of the application: the error event, the refusal, exit 1
        c = self.console("--crash-on", "PowerOptionsView")
        c.first()
        c.keys("UP")
        out = c.act({"cmd": "button", "value": "PRESS"})
        screens, errors, ack = out
        self.assertEqual([e["event"] for e in errors], ["error"])
        self.assertEqual(errors[0]["where"], "app")
        self.assertIn("forced", errors[0]["error"])
        self.assertFalse(ack["ok"])
        self.assertIn("the application ended", ack["error"])
        self.assertEqual(c.proc.wait(timeout=20), 1)

    def test_the_refusals(self):
        c = self.console()
        first = c.first()
        self.assertEqual(len(c.lines), 1)   # the first line is the first screen, and nothing came before
        screens, _, ack = c.act({"cmd": "button", "value": "KEY9"})
        self.assertEqual((screens, ack["ok"], ack["error"]), ([], False, "`KEY9` is no button of the device"))
        self.assertEqual(c.act({"cmd": "button", "value": "A"})[2]["error"], "`A` is no button of the device")
        self.assertEqual(c.act({"cmd": "frobnicate"})[2]["error"], "unknown command")
        self.assertEqual(c.act({"cmd": "click", "text": "Seeds!"})[2]["error"], "no row Seeds!")
        self.assertIn("no touch panel", c.act({"cmd": "tap", "x": 1, "y": 2})[2]["error"])
        self.assertIn("takes no PIN", c.act({"cmd": "pin", "value": "1234"})[2]["error"])
        self.assertIn("needs a keyboard", c.act({"cmd": "type", "value": "a"})[2]["error"])
        self.assertEqual(c.act({"cmd": "qr", "frame": "hello"})[2]["error"], "no scan is open")
        # the same state after all of it
        again = c.act({"cmd": "screen"})[0][-1]
        self.assertEqual((again["note"], again["oracle"]["draws"], again["oracle"]["draws_sha256"]),
                         (first["note"], first["oracle"]["draws"], first["oracle"]["draws_sha256"]))
        self.assertEqual(c.noise, [])
        self.assertEqual(c.close(), 0)

    def test_a_frame_of_the_camera_loads_a_key_in_a_scan(self):
        c = self.console()
        c.first()
        c.keys("PRESS")
        current = c.act({"cmd": "screen"})[0][-1]
        self.assertEqual((current["screen"], current["title"], current["note"]), ("ScanView", "Scan a QR code", ""))
        screens, _, ack = c.act({"cmd": "scan", "frame": TWELVE})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "SeedFinalizeView")
        self.assertEqual(screens[-1]["message"], FINGERPRINT)
        self.assertEqual(c.close(), 0)

    def test_two_transactions_are_two_states_on_the_overview(self):
        """The overview draws its amounts outside its components (the callout and the flow chart
        go to temp images), so `message` was empty there and F1-wpkh (fee 1 %) met F4-highfee
        (fee 30 000 of 100 000) in one state. `message` is now the page's own lines as it drew
        them, masked in the record: the two are two states and the high fee's row is `fee (!)`."""
        out = self.dir / "frames.json"
        corpus = frames.build([PYTHON, str(ORACLES / "seedsigner_oracle.py"), "regtest", "--frontend=seedsigner", "--seedsigner", SEEDSIGNER],
                              str(out))
        by = {f["id"]: f["text"] for f in corpus["frames"]}
        seen = {}
        for fid in ("F1-wpkh", "F4-highfee"):
            c = self.console()
            c.first()
            for cmd in ({"cmd": "mnemonic", "value": TWELVE}, {"cmd": "click", "text": "Done"}, {"cmd": "click", "text": "Scan transaction"},
                        {"cmd": "scan", "frame": by[fid]}):
                _, errors, ack = c.act(cmd)
                self.assertTrue(ack["ok"], (fid, cmd["cmd"], ack))
                self.assertEqual(errors, [])
            seen[fid] = c.act({"cmd": "screen"})[0][-1]
            self.assertEqual(c.close(), 0)
        for obs in seen.values():
            self.assertEqual((obs["screen"], obs["title"], obs["note"]), ("PSBTOverviewView", "Review Transaction", "focus=0"))
            lines = obs["message"].split("\n")
            self.assertEqual(lines[:2], [lines[0], " tSats"])            # the callout: the amount, then its unit
            self.assertIn("1 input", lines)                               # the chart: the inputs' column, the destination, the fee's row
            self.assertTrue(any(line.startswith("bcrt1") for line in lines), lines)
            self.assertTrue(set(lines) <= set(obs["labels"]))            # nothing but what the page drew, as the record masked it
            self.assertNotIn(obs["title"], lines)                         # the title and the button are reported as what they are
            self.assertTrue(all(line != b["text"] for b in obs["buttons"] for line in lines))
        normal, high = seen["F1-wpkh"]["message"].split("\n"), seen["F4-highfee"]["message"].split("\n")
        self.assertEqual(normal[-1], "fee")
        self.assertEqual(high[-1], "fee (!)")                             # the high fee names itself, as the upstream draws it
        self.assertNotEqual(normal[0], high[0])                           # 99,000 against 70,000: two spends
        self.assertNotEqual(explore.key_of(seen["F1-wpkh"]), explore.key_of(seen["F4-highfee"]))   # so: two states


if __name__ == "__main__":
    unittest.main()
