#!/usr/bin/env python3
"""The Krux oracle on the REAL upstream (``tools/wallets/oracles/krux_oracle.py``), when the
environment names the checkout: the six inputs of the story ``p0_login_menu_round`` sent as
``button`` commands give, at every step, ``labels`` equal to the ``text`` draws of the
recording the story mode of ``tools/krux/ref.py`` makes of the same steps; a second run
gives byte-identical ``screen`` lines; the story mode still writes the recording it
wrote before the scaffold was factored out (sha256 of the file); and the storage of a run
is the run's own (``Storage``: two oracles of one checkout at once, the checkout not
written, a private storage removed at exit, four at once identical, the settings written
being the ones the device runs).

    SPECTE_KRUX_ROOT=<checkout> SPECTE_KRUX_PYTHON=<venv>/bin/python \\
        PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_krux_oracle.py -v

Without ``SPECTE_KRUX_ROOT`` every test is skipped (the gate asks nothing of it: the file is
NOT in ``tools_tests`` of ``tools/gate.sh``; a lane runs it by hand with the environment).
It needs the checkout of selfcustody/krux at its pin with its submodules, an interpreter
that carries what the simulator's mocks import (``SPECTE_KRUX_PYTHON``, or
``<checkout>/.venv/bin/python``), and a display: Xvfb (without ``DISPLAY`` this file starts the
oracle under ``xvfb-run -a``), or none at all when ``SDL_VIDEODRIVER=dummy`` is in the
environment (an image without X: the screens are the same, 2027-01-02). One oracle a process,
under ``timeout 170``: 9 tests in 15.9 s (measured 2027-01-02T04:08Z on x280).
"""
import hashlib
import json
import os
import queue
import re
import shutil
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
KRUX = os.environ.get("SPECTE_KRUX_ROOT")
PYTHON = os.environ.get("SPECTE_KRUX_PYTHON") or (os.path.join(KRUX, ".venv", "bin", "python") if KRUX else None)
STORY = ROOT / "spec" / "krux" / "stories" / "p0.json"
# the recording of `p0_login_menu_round` by the reference executor as it was before the
# scaffold was factored out of `tools/krux/ref.py` (2027-01-01, ref.py 537338b8…, upstream
# v26.11.0 659df8d): the refactor must not change one byte of it
BASELINE = "84152e54109f1cae82e32ce63e064a254083f15d3c97a31e6a2380b987f6bb8c"
STEPS = ["PRESS", "KEY1", "KEY1", "KEY1", "KEY1", "KEY1"]  # BUTTON_A, then BUTTON_B five times

why = None
if not KRUX:
    why = "SPECTE_KRUX_ROOT does not name the checkout of selfcustody/krux"
elif not os.path.isfile(os.path.join(KRUX, "src", "boot.py")):
    why = "%s is no checkout of selfcustody/krux" % KRUX
elif not PYTHON or not os.path.isfile(PYTHON):
    why = "no interpreter with the simulator's dependencies: set SPECTE_KRUX_PYTHON"


class Console:
    """The oracle as a process: the protocol lines in, the events out. `extra` adds the
    oracle's own options after the ones every run has; `env` adds to (a value None: takes
    from) the environment the oracle runs in."""

    def __init__(self, out_dir, stderr_path, extra=(), env=None):
        cmd = [PYTHON, str(ORACLES / "krux_oracle.py"), "regtest", "--frontend=krux", "--krux", KRUX, "--out", out_dir, "--name", "live", *extra]
        if not os.environ.get("DISPLAY") and not os.environ.get("SDL_VIDEODRIVER"):
            cmd = ["xvfb-run", "-a"] + cmd  # no display and no SDL driver named: Xvfb; with SDL_VIDEODRIVER=dummy the oracle needs no X
        cmd = ["timeout", "170"] + cmd
        run_env = dict(os.environ)
        for key, value in (env or {}).items():
            if value is None:
                run_env.pop(key, None)
            else:
                run_env[key] = str(value)
        self.stderr_path = stderr_path
        self.noise = []
        self.stderr_file = open(stderr_path, "w")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr_file, text=True, bufsize=1, env=run_env)
        self.events = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in self.proc.stdout:
            raw = raw.rstrip("\n")
            if not raw.startswith("{"):
                self.noise.append(raw)
                continue
            self.events.put(json.loads(raw))
        self.events.put(None)

    def until(self, kinds, timeout=120):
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

    def act(self, cmd):
        self.proc.stdin.write(json.dumps(cmd) + "\n")
        self.proc.stdin.flush()
        out = self.until(["ack"])
        return [e for e in out if e["event"] == "screen"], out[-1]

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


@unittest.skipIf(why is not None, why)
class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="krux-oracle-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        # the story mode: the recording of the same steps
        story_dir = cls.dir / "story"
        run = subprocess.run([PYTHON, str(ROOT / "tools" / "krux" / "ref.py"), "--krux", KRUX, "--story", str(STORY),
                              "--name", "p0_login_menu_round", "--out", str(story_dir)],
                             capture_output=True, text=True, timeout=170,
                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        assert run.returncode == 0, run.stderr[-600:]
        cls.recording = (story_dir / "p0_login_menu_round.json").read_bytes()
        cls.steps = json.loads(cls.recording)["steps"]
        # the live oracle, once
        cls.console = Console(str(cls.dir / "live"), str(cls.dir / "live.stderr"))
        cls.first = cls.console.until(["screen"])[-1]
        cls.live = []
        for name in STEPS:
            cls.live.append(cls.console.act({"cmd": "button", "value": name}))
        cls.code = cls.console.close()

    def test_the_story_mode_writes_the_baseline(self):
        self.assertEqual(hashlib.sha256(self.recording).hexdigest(), BASELINE)
        recorded = json.loads(self.recording)
        self.assertEqual(sorted(recorded), ["device", "steps", "story", "upstream"])
        self.assertEqual([s["input"] for s in recorded["steps"]], [{"k": "BUTTON_A"}] + [{"k": "BUTTON_B"}] * 5)

    def test_the_six_buttons_give_the_labels_of_the_story(self):
        self.assertEqual(self.first["event"], "screen")
        self.assertEqual(self.first["seq"], 0)
        self.assertEqual(self.first["frontend"], "krux")
        self.assertEqual(self.first["labels"], ["Load Mnemonic", "New Mnemonic", "Settings", "Tools", "About"])
        self.assertEqual(self.first["buttons"], [{"text": t} for t in ["Load Mnemonic", "New Mnemonic", "Settings", "Tools", "About"]])
        self.assertEqual(len(self.live), 6)
        for n, (screens, ack) in enumerate(self.live):
            step = self.steps[n]
            texts = [d["text"] for d in step["draws"] if d["op"] == "text"]
            with self.subTest(step=n + 1):
                self.assertEqual(ack["event"], "ack")
                self.assertTrue(ack["ok"], ack)
                self.assertEqual(ack["seq"], n + 1)
                self.assertEqual(len(screens), 1)
                self.assertEqual(screens[0]["labels"], texts)
                self.assertEqual(screens[0]["oracle"]["draws"], len(step["draws"]))
                self.assertEqual(screens[0]["event"], "screen")
                self.assertEqual(screens[0]["seq"], n + 1)
        # the round: the cursor wakes on the first press, then moves, and wraps
        for (screens, _), focus in zip(self.live, [0, 1, 2, 3, 4, 0]):
            self.assertTrue(screens[0]["note"].startswith("focus=%d " % focus), screens[0]["note"])
        self.assertEqual(self.code, 0)

    def test_two_runs_give_identical_screen_lines(self):
        again = Console(str(self.dir / "live2"), str(self.dir / "live2.stderr"))
        self.addCleanup(again.close)
        lines = [json.dumps(again.until(["screen"])[-1], separators=(",", ":"))]
        for name in STEPS:
            screens, ack = again.act({"cmd": "button", "value": name})
            self.assertTrue(ack["ok"], ack)
            lines.append(json.dumps(screens[0], separators=(",", ":")))
        first = [json.dumps(self.first, separators=(",", ":"))] + [json.dumps(s[0], separators=(",", ":")) for s, _ in self.live]
        self.assertEqual(lines, first)
        self.assertEqual(hashlib.sha256("\n".join(lines).encode()).hexdigest(), hashlib.sha256("\n".join(first).encode()).hexdigest())

    def test_stdout_carries_the_protocol_alone(self):
        # the banner of pygame and the prints of the upstream went to stderr, not to stdout
        self.assertEqual(self.console.noise, [])
        tail = self.console.stderr_tail()
        self.assertIn("pygame", tail)


def storage_state(path):
    """What a folder of the checkout holds: None when there is none, else its entries with
    their times and sizes (the storage the scaffold used to write into the checkout)."""
    if not os.path.isdir(path):
        return None
    return sorted((name, os.lstat(os.path.join(path, name)).st_mtime_ns, os.lstat(os.path.join(path, name)).st_size) for name in os.listdir(path))


def version_of(krux):
    """The upstream's VERSION (`src/krux/metadata.py`), what acknowledges its disclaimer."""
    with open(os.path.join(krux, "src", "krux", "metadata.py"), encoding="utf-8") as f:
        return re.search(r'^VERSION = "(.*)"$', f.read(), re.M).group(1)


LOGIN_MENU = ["Load Mnemonic", "New Mnemonic", "Settings", "Tools", "About"]


@unittest.skipIf(why is not None, why)
class Storage(unittest.TestCase):
    """The storage of an oracle is its own. Until 2027-01-02 every oracle unpacked its `sd`
    and its `flash` into the checkout's own `simulator/` folder and wiped them at its boot:
    eight explorers at once overwrote each other's disclaimer and settings (19 bad boots of
    3,089 in the first batch on the HP: a device that came up on its disclaimer page or with
    the default settings, and 5 that died before their first screen)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="krux-oracle-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        cls.before = {name: storage_state(os.path.join(KRUX, "simulator", name)) for name in ("sd", "flash")}

    def test_two_oracles_of_one_checkout_each_keep_their_own_storage(self):
        # one checkout, two oracles started at once: the first still has its disclaimer to
        # acknowledge, the second has acknowledged it. Each reads its disclaimer seconds
        # after writing it (all of boot.py's imports lie between): a shared file would hand
        # both of them the one written last
        mine, yours = self.dir / "mine", self.dir / "yours"
        a = Console(str(self.dir / "a.out"), str(self.dir / "a.stderr"), ["--acknowledged", "false"], {"SPECTE_KRUX_STORAGE": str(mine)})
        b = Console(str(self.dir / "b.out"), str(self.dir / "b.stderr"), [], {"SPECTE_KRUX_STORAGE": str(yours)})
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        first_a = a.until(["screen"])[-1]
        first_b = b.until(["screen"])[-1]
        self.assertEqual(first_a["screen"], "Disclaimer.show")
        self.assertEqual(first_b["screen"], "Menu.run_loop")
        self.assertEqual(first_b["buttons"], [{"text": t} for t in LOGIN_MENU])
        # the files each one wrote are the ones it asked for, after both have booted
        version = version_of(KRUX)
        self.assertEqual((mine / "simulator" / "flash" / "disclaimer").read_text(encoding="utf-8"), "")
        self.assertEqual((yours / "simulator" / "flash" / "disclaimer").read_text(encoding="utf-8"), version)
        for base in (mine, yours):
            with open(base / "simulator" / "sd" / "settings.json", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["settings"]["wallet"]["network"], "test")
        # and each takes its own next step: the disclaimer's own menu, the login menu's Settings
        screens, ack = a.act({"cmd": "button", "value": "PRESS"})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual([b["text"] for b in screens[-1]["buttons"]], ["I understand", "Shutdown"])
        screens, ack = b.act({"cmd": "click", "text": "Settings"})
        self.assertTrue(ack["ok"], ack)
        rows = [b["text"] for b in screens[-1]["buttons"]]
        self.assertEqual((rows[0], rows[-1]), ("Default Wallet", "< Back"))

    def test_the_checkout_is_not_written(self):
        # neither `simulator/sd` nor `simulator/flash` of the checkout changed while the
        # oracles of this file ran
        after = {name: storage_state(os.path.join(KRUX, "simulator", name)) for name in ("sd", "flash")}
        self.assertEqual(after, self.before)

    def test_a_private_storage_is_removed_when_the_oracle_exits(self):
        tmp = self.dir / "tmp"
        tmp.mkdir()
        c = Console(str(self.dir / "c.out"), str(self.dir / "c.stderr"), [], {"TMPDIR": str(tmp), "SPECTE_KRUX_STORAGE": None})
        self.addCleanup(c.close)
        first = c.until(["screen"])[-1]
        self.assertEqual(first["buttons"], [{"text": t} for t in LOGIN_MENU])
        bases = list(tmp.iterdir())
        self.assertEqual(len(bases), 1, bases)   # its own, while it runs
        self.assertTrue((bases[0] / "simulator" / "sd" / "settings.json").is_file())
        self.assertEqual(c.close(), 0)
        self.assertEqual(list(tmp.iterdir()), [])

    def test_the_settings_written_are_the_ones_the_device_runs(self):
        # `regtest` writes `wallet.network = test`; the upstream reads its settings once,
        # where a mock of its simulator imports them — before the file is written, until
        # 2027-01-02: then it ran on its defaults. The key menu says the network: the title
        # is the one the first batch on the HP recorded (Testnet, m/84h/1h/0h; the glyph and
        # the arrow are followed by a thin space, U+2009). That batch also holds one key
        # menu that says Mainnet: a boot that read no settings
        phrase = " ".join(["abandon"] * 11 + ["about"])
        c = Console(str(self.dir / "d.out"), str(self.dir / "d.stderr"))
        self.addCleanup(c.close)
        c.until(["screen"])
        for cmd in ({"cmd": "button", "value": "PRESS"}, {"cmd": "button", "value": "PRESS"}, {"cmd": "mnemonic", "value": phrase}):
            screens, ack = c.act(cmd)
            self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["screen"], "MnemonicEditor.edit")
        screens, ack = c.act({"cmd": "click", "text": "Go"})
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(screens[-1]["title"], "\u229a\u200973c5da0a\nTestnet\nSingle-sig\n\u21b3\u2009m/84h/1h/0h\nNo Passphrase")
        self.assertEqual([b["text"] for b in screens[-1]["buttons"]], ["Load Wallet", "Passphrase", "Customize", "< Back"])

    def test_four_oracles_at_once_give_the_same_journey(self):
        # a journey of three inputs, four times at once: the protocol lines are identical
        journey = [{"cmd": "click", "text": "Settings"}, {"cmd": "button", "value": "KEY1"}, {"cmd": "click", "text": "< Back"}]
        oracles = []
        for n in range(4):
            c = Console(str(self.dir / ("p%d.out" % n)), str(self.dir / ("p%d.stderr" % n)))
            self.addCleanup(c.close)
            oracles.append(c)
        runs = []
        for c in oracles:
            lines = [json.dumps(c.until(["screen"])[-1], sort_keys=True)]
            for cmd in journey:
                screens, ack = c.act(cmd)
                self.assertTrue(ack["ok"], ack)
                lines.append(json.dumps(screens[-1], sort_keys=True))
            runs.append(lines)
        self.assertEqual(len(runs[0]), 4)   # the first screen and three answers
        for lines in runs[1:]:
            self.assertEqual(lines, runs[0])


if __name__ == "__main__":
    unittest.main()
