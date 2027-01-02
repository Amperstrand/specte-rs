#!/usr/bin/env python3
"""The hypothesis edges of the explorer (``tools/wallets/oracles/{explore,hypotheses,frames}.py``) on a
fake oracle: a small deterministic device that speaks the console protocol, opens a scan, reads a frame.
No upstream, no network, no display.

    python3 tools/test_oracle_hypotheses.py -v

With the upstreams at hand, the real corpus is built and asked of the upstream's own code:

    SPECTE_KRUX_ROOT=<checkout> SPECTE_KRUX_PYTHON=<venv>/bin/python \\
    SPECTE_SEEDSIGNER_ROOT=<checkout> SPECTE_SEEDSIGNER_PYTHON=<venv>/bin/python \\
    python3 tools/test_oracle_hypotheses.py -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLES = os.path.join(HERE, "wallets", "oracles")
sys.path.insert(0, ORACLES)

import explore  # noqa: E402
import frames  # noqa: E402
import hypotheses  # noqa: E402

# A fake device on the protocol: a home menu with a row that opens a scan and a row that opens a
# seed loader; a scan takes ONE frame (the good one → a review page, garbage → an error page,
# anything else → the scan stays); a loader takes a mnemonic. Every command as RECEIVED is
# written to a file, so that a test can see exactly what reached the oracle.
FAKE = r'''
import json, os, sys
state = {"where": "home"}
GOOD, GARBAGE = os.environ["FAKE_GOOD"], os.environ["FAKE_GARBAGE"]
seq = [0]

def screen():
    w = state["where"]
    out = {"event": "screen", "frontend": "fake", "screen": w.title(), "legacy_class": w.title(), "template": "fake." + w,
           "state": "Fake." + w, "title": "", "note": "", "message": "", "labels": [w], "buttons": [], "keys": [],
           "popup": False, "error": None,
           "oracle": {"symbol": "Fake." + w, "widget": None, "focus": None, "items": [], "draws": 0, "draws_sha256": "0", "poll": "block"}}
    if w == "home":
        out["buttons"] = [{"text": "Scanner"}, {"text": "Loader"}]
    elif w == "scan":
        out["note"] = "scan open"
        out["oracle"].update(poll="camera", widget="QRCodeCapture", symbol="krux.pages.qr_capture.QRCodeCapture.qr_capture_loop")
    elif w == "loader":
        out["buttons"] = [{"text": "Standard"}, {"text": "QR Code"}]
        out["oracle"].update(items=["Standard", "QR Code"], symbol="krux.pages.mnemonic_loader.MnemonicLoader.load_key/Menu.run_loop")
    elif w == "review":
        out["title"] = "Review"; out["message"] = "Inputs (1)"
    elif w == "error":
        out["title"] = "Error"; out["error"] = "invalid PSBT"; out["oracle"]["error"] = "invalid PSBT"
    return out

def say(ev):
    sys.stdout.write(json.dumps(ev) + "\n"); sys.stdout.flush()

def ack(cmd, ok, error=None):
    seq[0] += 1
    say({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq[0]})

def on(cmd):
    with open(os.environ["FAKE_RECEIVED"], "a") as f:
        f.write(json.dumps(cmd) + "\n")
    k = cmd.get("cmd"); w = state["where"]
    if k == "screen":
        return ack(k, True)
    if k == "button":
        if cmd.get("value") not in ("PRESS", "KEY1", "KEY2"):
            return ack(k, False, "`%s` is no button of the device" % cmd.get("value"))
        return ack(k, True)
    if k == "click":
        t = cmd.get("text"); rows = [b["text"] for b in screen()["buttons"]]
        if t not in rows:
            return ack(k, False, "no row %s" % t)
        if t == "Scanner": state["where"] = "scan"
        elif t == "Loader": state["where"] = "loader"
        say(screen()); return ack(k, True)
    if k in ("qr", "scan"):
        if w != "scan":
            return ack(k, False, "no scan is open")
        if cmd.get("frame") == GOOD: state["where"] = "review"
        elif cmd.get("frame") == GARBAGE: state["where"] = "error"
        say(screen()); return ack(k, True)
    if k == "mnemonic":
        if w != "loader":
            return ack(k, False, "mnemonic: the upstream is not where a mnemonic is entered")
        state["where"] = "home"
        say(screen()); return ack(k, True)
    ack(k, False, "unknown command")

say(screen())
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        on(json.loads(line))
    except ValueError:
        ack("?", False, "bad command: " + line[:40])
'''

CORPUS_FRAMES = [
    {"id": "F1-wpkh", "text": "cHNidP8B-the-good-psbt", "kind": "psbt", "about": "a", "network": "testnet"},
    {"id": "F7-seedqr", "text": "0000000000000003", "kind": "seedqr", "about": "b", "network": "testnet"},
    {"id": "F6-policy", "text": "wsh(sortedmulti(2,x,y))", "kind": "policy", "about": "c", "network": "testnet"},
    {"id": "F8-signmessage", "text": "signmessage m/84h/1h/0h/0/0 ascii:x", "kind": "signmessage", "about": "d", "network": "testnet"},
    {"id": "F3-garbage", "text": "cHNidP8B not a psbt: garbage", "kind": "garbage", "about": "e", "network": "testnet"},
    {"id": "F2-other", "text": "cHNidP8B-another-key", "kind": "psbt-other", "about": "f", "network": "testnet"},
    {"id": "F9-words", "text": "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about", "kind": "mnemonic", "about": "g", "network": "testnet"},
    {"id": "F9-words-other", "text": "zoo zoo vote", "kind": "mnemonic", "about": "h", "network": "testnet"},
]


def corpus() -> dict:
    c = {"wallet": "krux", "network": "testnet", "frames": [dict(f) for f in CORPUS_FRAMES], "checks": {}, "embit": {"path": "fake", "version": "0"}}
    c["sha256"] = frames.sha256_of(c["frames"])
    return c


class Fake:
    def __init__(self, root: Path):
        self.script = root / "fake_hyp.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.received = root / "received.jsonl"
        self.cmd = [sys.executable, str(self.script), "regtest", "--frontend=krux"]
        self.env = {"FAKE_GOOD": CORPUS_FRAMES[0]["text"], "FAKE_GARBAGE": CORPUS_FRAMES[4]["text"], "FAKE_RECEIVED": str(self.received)}

    def received_cmds(self) -> list[dict]:
        if not self.received.exists():
            return []
        return [json.loads(l) for l in self.received.read_text(encoding="utf-8").splitlines() if l.strip()]


def explorer(fake: Fake, c: dict, per_state: int = 6, **kw) -> explore.Explorer:
    args = dict(depth=2, jobs=1, budget=120.0, timeout=5.0, max_states=200, max_edges=600, env=fake.env)
    args.update(kw)
    return explore.Explorer(fake.cmd, [], ["PRESS"], extra=hypotheses.load("krux", c, per_state), frames=c, **args)


def scan_obs(fake: Fake) -> dict:
    c = explore.Console(fake.cmd, timeout=5.0, env=fake.env)
    c.start()
    r = c.step({"cmd": "click", "text": "Scanner"})
    c.close()
    return r["obs"]


class TestHypotheses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="test-oracle-hypotheses-"))
        cls.fake = Fake(cls.root)
        cls.c = corpus()
        cls.scan = scan_obs(cls.fake)
        cls.x = explorer(cls.fake, cls.c)
        cls.s = cls.x.run()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def hyp_edges(self, x: explore.Explorer) -> list[dict]:
        return [e for e in x.edges if e.get("why")]

    def test_why_is_recorded_and_stripped(self):
        x, s = self.x, self.s
        es = self.hyp_edges(x)
        self.assertEqual(len(es), len(hypotheses.ORDER["generic"]) + 2)   # one scan state, every frame; the loader's two
        by_id = {f["id"]: f for f in self.c["frames"]}
        for e in es:
            self.assertIn(e["why"], by_id)
            self.assertNotIn("_why", e["input"])                           # stripped before the oracle saw it
            self.assertEqual(set(e["input"]), {"cmd", "frame"} if e["input"]["cmd"] == "scan" else {"cmd", "value"})
            self.assertEqual(e["input"].get("frame", e["input"].get("value")), by_id[e["why"]]["text"])
        for cmd in self.fake.received_cmds():
            self.assertNotIn("_why", cmd)                                   # nothing named _why ever reached the oracle
        scan = [e for e in es if e["input"]["cmd"] == "scan"]
        self.assertEqual([e["why"] for e in scan], list(hypotheses.ORDER["generic"]))
        self.assertEqual({e["outcome"] for e in scan}, {"ok"})              # the fake takes every frame
        good = next(e for e in scan if e["why"] == "F1-wpkh")
        self.assertEqual(x.states[good["to"]]["obs"]["title"], "Review")    # and the journey to it replays the frame
        self.assertEqual(x.states[good["to"]]["journey"], [{"cmd": "click", "text": "Scanner"}, {"cmd": "scan", "frame": CORPUS_FRAMES[0]["text"]}])
        bad = next(e for e in scan if e["why"] == "F3-garbage")
        self.assertEqual(x.states[bad["to"]]["obs"]["error"], "invalid PSBT")

    def test_the_hook_wants_the_state(self):
        extra = hypotheses.load("krux", self.c)
        self.assertTrue(getattr(extra, "takes_state", False))
        self.assertTrue(hypotheses.scan_open(self.scan))
        home = {"event": "screen", "frontend": "fake", "buttons": [{"text": "Scanner"}], "oracle": {"poll": "block"}}
        self.assertEqual(extra(home), [])

    def test_frames_per_state(self):
        c = self.c
        for n in (0, 2, 3):
            x = explorer(self.fake, c, per_state=n, depth=2)   # the scan is one row away: it is expanded at depth 1
            x.run()
            scan = [e for e in self.hyp_edges(x) if e["input"]["cmd"] == "scan"]
            self.assertEqual([e["why"] for e in scan], list(hypotheses.ORDER["generic"])[:n], n)

    def test_a_state_without_a_scan_offers_none(self):
        extra = hypotheses.load("krux", self.c)
        menu = {"buttons": [{"text": "Alpha"}], "oracle": {"symbol": "krux.pages.home_pages.home.Home/Menu.run_loop", "poll": "non-block", "items": ["Alpha"]}}
        self.assertEqual(extra(menu), [])
        loader = {"buttons": [{"text": "QR Code"}], "oracle": {"symbol": "krux.pages.mnemonic_loader.MnemonicLoader.load_key/Menu.run_loop", "poll": "non-block", "items": ["Standard", "QR Code"]}}
        self.assertEqual([(c["cmd"], c["_why"], c["value"]) for c in extra(loader)],
                         [("mnemonic", "F9-words", CORPUS_FRAMES[6]["text"]), ("mnemonic", "F9-words-other", CORPUS_FRAMES[7]["text"])])
        ss_loader = {"buttons": [{"text": "Scan a SeedQR"}], "oracle": {"symbol": "LoadSeedView.ButtonListScreen.wait", "poll": "block", "items": ["Scan a SeedQR", "Enter 12-word seed"]}}
        self.assertEqual([c["_why"] for c in extra(ss_loader)], ["F9-words", "F9-words-other"])
        # a passphrase scan is offered nothing: what it reads becomes a secret of the wallet
        self.assertEqual(extra(self.scan, {"journey": [{"cmd": "click", "text": "Scan BIP39 Passphrase"}]}), [])

    def test_the_kind_of_a_scan(self):
        k = lambda journey: hypotheses.scan_kind(self.scan, {"journey": journey})  # noqa: E731
        self.assertEqual(k([]), "generic")
        self.assertEqual(k([{"cmd": "click", "text": "Sign"}, {"cmd": "click", "text": "PSBT"}, {"cmd": "click", "text": "Load from camera"}]), "psbt")
        self.assertEqual(k([{"cmd": "click", "text": "Wallet"}, {"cmd": "click", "text": "Wallet Descriptor"}]), "policy")
        self.assertEqual(k([{"cmd": "click", "text": "Seeds"}, {"cmd": "click", "text": "Load a seed"}, {"cmd": "click", "text": "Scan a SeedQR"}]), "seed")
        self.assertEqual(k([{"cmd": "click", "text": "Done"}, {"cmd": "click", "text": "Scan transaction"}]), "psbt")
        # SeedSigner names its scans: the view wins over the journey
        self.assertEqual(hypotheses.scan_kind({"oracle": {"symbol": "ScanSeedQRView.ScanScreen.scan"}}, {"journey": [{"cmd": "click", "text": "Scan transaction"}]}), "seed")
        self.assertEqual(hypotheses.scan_kind({"oracle": {"symbol": "ScanView.ScanScreen.scan"}}, None), "generic")

    def test_summary_and_files(self):
        x, s = self.x, self.s
        self.assertEqual(s["hypotheses"]["sha256"], self.c["sha256"])
        self.assertEqual(s["hypotheses"]["ids"], [f["id"] for f in self.c["frames"]])
        self.assertEqual(s["hypotheses"]["edges"], len(self.hyp_edges(x)))
        self.assertEqual(s["hypotheses"]["by_frame"]["F3-garbage"], {"ok": 1, "refused": 0, "ended": 0, "closed": 0, "timeout": 0, "crash": 0, "drift": 0})
        out = self.root / "out"
        x.write(out)
        graph = json.loads((out / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(graph["hypotheses"]["ids"], s["hypotheses"]["ids"])
        self.assertEqual(graph["hypotheses"]["sha256"], s["hypotheses"]["sha256"])
        self.assertNotIn("frames", graph["hypotheses"])
        kept = json.loads((out / "frames.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["frames"], self.c["frames"])
        self.assertIn("## Hypothesis edges", (out / "report.md").read_text(encoding="utf-8"))

    def test_the_setup_counts_as_the_journey_to_a_scan(self):
        # a scan the setup opened has an empty journey: its kind is read from the setup's own rows
        def explorer_of(setup):
            x = explore.Explorer(self.fake.cmd, setup, [], depth=1, jobs=1, budget=60.0, timeout=5.0, max_states=50, max_edges=100,
                                 env=self.fake.env, extra=hypotheses.load("krux", self.c, 6), frames=self.c)
            return x._extra({"raw": self.scan, "journey": [], "keys": []})

        have = {f["id"] for f in CORPUS_FRAMES}
        order = lambda kind: [w for w in hypotheses.ORDER[kind] if w in have]  # noqa: E731 — the fake corpus holds six frames
        self.assertEqual([c["_why"] for c in explorer_of([])], order("generic"))
        to_the_psbt_scan = [{"cmd": "click", "text": "Go"}, {"cmd": "click", "text": "Sign"}, {"cmd": "click", "text": "PSBT"},
                            {"cmd": "click", "text": "Load from camera"}]
        self.assertEqual([c["_why"] for c in explorer_of(to_the_psbt_scan)], order("psbt"))
        # a state's own journey is read after the setup, and wins (the nearer row names the scan)
        def with_journey(x, journey):
            return x._extra({"raw": self.scan, "journey": journey, "keys": []})
        x = explore.Explorer(self.fake.cmd, to_the_psbt_scan, [], depth=1, jobs=1, budget=60.0, timeout=5.0, max_states=50,
                             max_edges=100, env=self.fake.env, extra=hypotheses.load("krux", self.c, 6), frames=self.c)
        self.assertEqual([c["_why"] for c in with_journey(x, [{"cmd": "click", "text": "Message"}])], order("message"))

    def test_without_hypotheses_nothing_changes(self):
        x = explore.Explorer(self.fake.cmd, [], ["PRESS"], depth=1, jobs=1, budget=60.0, timeout=5.0, max_states=50, max_edges=100, env=self.fake.env)
        s = x.run()
        self.assertNotIn("hypotheses", s)
        self.assertFalse(any(e.get("why") for e in x.edges))
        self.assertFalse([e for e in x.edges if e["input"].get("cmd") == "scan"])

    def test_main_with_a_prepared_corpus(self):
        out = self.root / "main-out"
        f = self.root / "corpus.json"
        f.write_text(json.dumps(self.c), encoding="utf-8")
        cmd = [sys.executable, os.path.join(ORACLES, "explore.py"), "--out", str(out), "--depth", "2", "--jobs", "1", "--keys", "PRESS",
               "--hypotheses", "--frames", str(f), "--frames-per-state", "2", "--cmd", *self.fake.cmd]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env={**os.environ, **self.fake.env})
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s["hypotheses"]["frames"], len(self.c["frames"]))
        self.assertEqual(s["hypotheses"]["sha256"], self.c["sha256"])
        self.assertEqual(s["hypotheses"]["edges"], 2 + 2)
        self.assertIn('"per_state": 2', r.stderr)
        self.assertTrue((out / "frames.json").is_file())

    def test_the_builder_refuses_what_it_must(self):
        with self.assertRaises(SystemExit) as m:
            frames.build([sys.executable, "x.py", "main", "--frontend=krux", "--krux", "/nonexistent"], self.root / "never.json")
        self.assertIn("testnet and regtest only", str(m.exception))
        with self.assertRaises(SystemExit) as m:
            frames.build([sys.executable, "x.py", "regtest"], self.root / "never.json")
        self.assertIn("does not name a wallet", str(m.exception))
        with self.assertRaises(SystemExit) as m:
            frames.build([sys.executable, "x.py", "regtest", "--frontend=krux"], self.root / "never.json")
        self.assertIn("does not name the checkout", str(m.exception))
        self.assertFalse((self.root / "never.json").exists())
        self.assertEqual(frames.wallet_of(self.fake.cmd), "krux")
        self.assertEqual(frames.checkout_of([*"x.py --frontend=seedsigner --seedsigner=/a/b".split()], "seedsigner"), "/a/b")
        self.assertEqual(frames.network_of(self.fake.cmd), "regtest")


KRUX = os.environ.get("SPECTE_KRUX_ROOT") and os.environ.get("SPECTE_KRUX_PYTHON")
SS = os.environ.get("SPECTE_SEEDSIGNER_ROOT") and os.environ.get("SPECTE_SEEDSIGNER_PYTHON")


# what the oracle's camera makes of each frame, read back by the decoder its upstream uses
CAMERA_CHECK = {
    "krux": '''
import json, sys
sys.path.insert(0, __ORACLES__)
from krux_oracle import qr_frame
from pyzbar import pyzbar
corpus = json.load(open(sys.argv[1]))
bad = [f["id"] for f in corpus["frames"]
       if next((d.data for d in pyzbar.decode(qr_frame(f["text"]))), None) != want(f)]
print(json.dumps(bad))
''',
    "seedsigner": '''
import json, sys
sys.path.insert(0, __ROOT__ + "/src")
sys.path.insert(0, __ORACLES__)
from seedsigner_oracle import qr_image
from seedsigner.models.decode_qr import DecodeQR
corpus = json.load(open(sys.argv[1]))
bad = [f["id"] for f in corpus["frames"] if DecodeQR.extract_qr_data(qr_image(f["text"])) != want(f)]
print(json.dumps(bad))
''',
}
WANT = '''
def want(f):
    return bytes.fromhex(f["text"][4:]) if f["text"].startswith("hex:") else f["text"].encode()
'''


def camera_check(wallet: str, root: str, python: str, corpus: dict) -> list:
    """The frames the oracle's camera does not give back whole, under the upstream's decoder
    (Krux: the simulator's sensor mock, pyzbar; SeedSigner: its own ``DecodeQR.extract_qr_data``)."""
    import tempfile

    script = WANT + CAMERA_CHECK[wallet].replace("__ORACLES__", repr(ORACLES)).replace("__ROOT__", repr(root))
    with tempfile.TemporaryDirectory(prefix="wb08-camera-") as tmp:
        path = os.path.join(tmp, "corpus.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(corpus, f)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "SDL_VIDEODRIVER": "dummy"}
        if wallet == "krux":
            env["PYTHONPATH"] = os.path.join(root, "src") + os.pathsep + os.path.join(root, "simulator")
        r = subprocess.run([python, "-c", script, path], capture_output=True, text=True, timeout=280, env=env, cwd=tmp)
        if r.returncode != 0:
            raise AssertionError("the camera check did not run: " + (r.stderr or r.stdout)[-1200:])
        return json.loads(r.stdout.strip().splitlines()[-1])


def emit(wallet: str, root: str, python: str) -> dict:
    r = subprocess.run([python, os.path.join(ORACLES, "frames.py"), "emit", "--wallet", wallet, "--checkout", root],
                       capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if r.returncode != 0:
        raise AssertionError("emit failed: " + (r.stderr or r.stdout)[-800:])
    return json.loads(r.stdout)


class TestRealCorpus(unittest.TestCase):
    """The real corpus, built by the upstream's own interpreter from its checkout: the same
    bytes twice, and known-good through the upstream's own decoder and parser before any batch."""

    @unittest.skipUnless(KRUX, "needs SPECTE_KRUX_ROOT and SPECTE_KRUX_PYTHON")
    def test_krux_is_deterministic_and_known_good(self):
        a = emit("krux", os.environ["SPECTE_KRUX_ROOT"], os.environ["SPECTE_KRUX_PYTHON"])
        b = emit("krux", os.environ["SPECTE_KRUX_ROOT"], os.environ["SPECTE_KRUX_PYTHON"])
        self.assertEqual(frames.sha256_of(a["frames"]), frames.sha256_of(b["frames"]))
        self.assertEqual(a["checks"], b["checks"])
        self.assertEqual(frames.canonical(a["frames"]), frames.canonical(b["frames"]))
        self.assertEqual(a["embit"]["path"], "vendor/embit")            # the pin, not whatever the venv installed
        self.assertEqual(a["fingerprints"], {"loaded key": "73c5da0a", "other key": "244c267a"})
        c = a["checks"]
        self.assertIn("PSBTSigner ok", c["F1-wpkh"]["with the loaded key"])
        self.assertIn("1 signature", c["F1-wpkh"]["with the loaded key"])   # its own parser reads it, its key signs it
        self.assertIn("cannot sign", c["F2-other"]["with the loaded key"])  # another key's PSBT: nothing to sign
        self.assertIn("invalid PSBT", c["F3-garbage"]["with the loaded key"])
        self.assertIn("invalid PSBT", c["F5-truncated"]["with the loaded key"])
        self.assertIn("unverified amounts True", c["F4-unverified"]["with the loaded key"])
        self.assertIn("ok", c["F6-policy"]["parse_wallet"])
        for f in a["frames"]:                                             # no frame carries a secret: public vectors and public keys only
            self.assertNotIn("xprv", f["text"])
            self.assertNotIn("tprv", f["text"])

    @unittest.skipUnless(SS, "needs SPECTE_SEEDSIGNER_ROOT and SPECTE_SEEDSIGNER_PYTHON")
    def test_seedsigner_is_deterministic_and_known_good(self):
        a = emit("seedsigner", os.environ["SPECTE_SEEDSIGNER_ROOT"], os.environ["SPECTE_SEEDSIGNER_PYTHON"])
        b = emit("seedsigner", os.environ["SPECTE_SEEDSIGNER_ROOT"], os.environ["SPECTE_SEEDSIGNER_PYTHON"])
        self.assertEqual(frames.sha256_of(a["frames"]), frames.sha256_of(b["frames"]))
        self.assertEqual(a["checks"], b["checks"])
        c = a["checks"]
        self.assertEqual(c["F1-wpkh"]["detect_segment_type"], "psbt__base64")
        self.assertIn("PSBTParser ok", c["F1-wpkh"]["with the loaded key"])
        self.assertIn("PSBTSeedCannotSignError", c["F2-other"]["with the loaded key"])
        self.assertEqual(c["F3-garbage"]["detect_segment_type"], "invalid")
        self.assertEqual(c["F5-truncated"]["detect_segment_type"], "invalid")
        self.assertIn("high_fee", c["F4-highfee"]["with the loaded key"])
        self.assertIn("PSBTMissingInputUtxoError", c["F4-no-utxo"]["with the loaded key"])
        self.assertEqual(c["F6-policy"]["detect_segment_type"], "wallet__generic")
        self.assertEqual(c["F7-compact"]["detect_segment_type"], "seed__compactseedqr")

    @unittest.skipUnless(KRUX, "needs SPECTE_KRUX_ROOT and SPECTE_KRUX_PYTHON")
    def test_krux_camera_reads_every_frame(self):
        bad = camera_check("krux", os.environ["SPECTE_KRUX_ROOT"], os.environ["SPECTE_KRUX_PYTHON"],
                           emit("krux", os.environ["SPECTE_KRUX_ROOT"], os.environ["SPECTE_KRUX_PYTHON"]))
        self.assertEqual(bad, [])   # the simulator's sensor mock decodes the oracle's frame with pyzbar

    @unittest.skipUnless(SS, "needs SPECTE_SEEDSIGNER_ROOT and SPECTE_SEEDSIGNER_PYTHON")
    def test_seedsigner_camera_reads_every_frame(self):
        bad = camera_check("seedsigner", os.environ["SPECTE_SEEDSIGNER_ROOT"], os.environ["SPECTE_SEEDSIGNER_PYTHON"],
                           emit("seedsigner", os.environ["SPECTE_SEEDSIGNER_ROOT"], os.environ["SPECTE_SEEDSIGNER_PYTHON"]))
        self.assertEqual(bad, [])   # the upstream's own DecodeQR.extract_qr_data reads the oracle's frame

    @unittest.skipUnless(KRUX and SS, "needs both upstreams")
    def test_the_two_wallets_share_every_frame_but_the_compact_one(self):
        a = emit("krux", os.environ["SPECTE_KRUX_ROOT"], os.environ["SPECTE_KRUX_PYTHON"])
        b = emit("seedsigner", os.environ["SPECTE_SEEDSIGNER_ROOT"], os.environ["SPECTE_SEEDSIGNER_PYTHON"])
        fa = {f["id"]: f["text"] for f in a["frames"]}
        fb = {f["id"]: f["text"] for f in b["frames"]}
        self.assertEqual(sorted(fb), sorted([*fa, "F7-compact"]))
        self.assertEqual({k: v for k, v in fb.items() if k != "F7-compact"}, fa)


if __name__ == "__main__":
    unittest.main(verbosity=2)
