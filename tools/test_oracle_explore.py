#!/usr/bin/env python3
"""The explorer of the oracles (``tools/wallets/oracles/explore.py``) on a fake oracle: a small
deterministic device that speaks the console protocol. No upstream, no network, no display.

    python3 tools/test_oracle_explore.py -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "wallets", "oracles"))

import explore  # noqa: E402

# A fake device on the protocol: a home menu, two pages, a row that crashes the application,
# a row that ends the run after its ack, a row that never answers, and a button the device
# does not have. A second mode moves one title after every boot: the drift.
FAKE = r'''
import json, sys, threading, time, os
DRIFT = os.environ.get("FAKE_DRIFT") == "1"
with open(os.environ["FAKE_BOOTS"], "a") as f: f.write("\n")
with open(os.environ["FAKE_BOOTS"]) as f: boots = len(f.readlines())
seq = [0]
state = {"where": "home", "focus": 0}
KEYS = {"PRESS", "KEY1", "KEY2"}

def screen():
    w = state["where"]
    out = {"event": "screen", "frontend": "fake", "state": "Fake." + w, "screen": w.title(), "title": "", "note": "", "message": "", "buttons": [], "popup": False}
    if w == "home":
        out["buttons"] = [{"text": "Alpha"}, {"text": "Beta"}, {"text": "Boom"}, {"text": "End"}, {"text": "Slow"}]
    elif w == "alpha":
        out["title"] = ("Alpha#%d" % boots) if DRIFT else "Alpha"
        out["buttons"] = [{"text": "Back"}]
    elif w == "beta":
        out["title"] = "Beta"; out["note"] = "focus=%d" % state["focus"]
        out["buttons"] = [{"text": "Back"}, {"text": "Deep"}]
    elif w == "deep":
        out["title"] = "Deep"; out["buttons"] = [{"text": "Back"}]
    return out

def say(ev):
    sys.stdout.write(json.dumps(ev) + "\n"); sys.stdout.flush()

def ack(cmd, ok, error=None):
    global seq
    seq[0] += 1
    say({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq[0]})

def on(cmd):
    k = cmd.get("cmd"); w = state["where"]
    if k == "button":
        v = cmd.get("value")
        if v not in KEYS:
            return ack(k, False, "`%s` is no button of the device" % v)
        if w == "beta":
            if v == "KEY1":
                state["focus"] = (state["focus"] + 1) % 3
            elif v == "KEY2":
                state["focus"] = (state["focus"] + 2) % 3
            elif v == "PRESS":
                state["where"] = "deep" if state["focus"] == 1 else "home"
        say(screen()); return ack(k, True)
    if k == "click":
        t = cmd.get("text")
        rows = [b["text"] for b in screen()["buttons"]]
        if t not in rows:
            return ack(k, False, "no row %s" % t)
        if w == "home":
            if t == "Alpha": state["where"] = "alpha"
            elif t == "Beta": state["where"] = "beta"; state["focus"] = 0
            elif t == "Boom": say({"event": "error", "where": "app", "error": "ZeroDivisionError: division by zero"}); return ack(k, False, "the application ended: ZeroDivisionError: division by zero")
            elif t == "End": say(screen()); ack(k, True); os._exit(0)
            elif t == "Slow": time.sleep(30)
        elif t == "Back":
            state["where"] = "home"
        elif t == "Deep":
            state["where"] = "deep"
        say(screen()); return ack(k, True)
    if k == "screen":
        say(screen()); return ack(k, True)
    ack(k, False, "unknown command")

say(screen())
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        cmd = json.loads(line)
    except ValueError:
        ack("?", False, "bad command: " + line[:40]); continue
    on(cmd)
'''


class Fake:
    def __init__(self, root: Path, drift: bool = False):
        self.script = root / ("fake_drift.py" if drift else "fake.py")
        self.script.write_text(FAKE, encoding="utf-8")
        self.boots = root / ("boots_drift.txt" if drift else "boots.txt")
        self.cmd = [sys.executable, str(self.script)]


class TestExplore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="test-oracle-explore-"))
        cls.fake = Fake(cls.root)
        cls.x = cls.explorer_static(cls.fake)
        cls.s = cls.x.run()
        cls.x.verify()

    @staticmethod
    def explorer_static(fake: Fake, **kw) -> explore.Explorer:
        env = {"FAKE_BOOTS": str(fake.boots), "FAKE_DRIFT": "1" if "drift" in fake.script.name else "0"}
        args = dict(depth=6, jobs=4, budget=120.0, timeout=2.0, max_states=200, max_edges=600, env=env)
        args.update(kw)
        return explore.Explorer(fake.cmd, [], ["PRESS", "KEY1", "KEY2"], **args)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def states_by_title(self, x: explore.Explorer) -> dict:
        return {"|".join([str(s["obs"].get("title") or s["obs"].get("state")), str(s["obs"].get("note") or "")]): s
                for s in x.states.values()}

    def test_every_state_is_reached_by_its_shortest_journey(self):
        x, s = self.x, self.s
        by = self.states_by_title(x)
        self.assertEqual(s["states"], 6, by)          # home, Alpha, Beta (focus 0, 1, 2), Deep
        self.assertEqual(by["Fake.home|"]["depth"], 0)
        self.assertEqual(by["Alpha|"]["depth"], 1)
        self.assertEqual(by["Beta|focus=0"]["depth"], 1)
        self.assertEqual(by["Beta|focus=1"]["depth"], 2)
        self.assertEqual(by["Beta|focus=2"]["depth"], 2)
        self.assertEqual(by["Deep|"]["depth"], 2)      # home, Beta, its row Deep
        self.assertEqual(by["Deep|"]["journey"], [{"cmd": "click", "text": "Beta"}, {"cmd": "click", "text": "Deep"}])
        self.assertEqual(len(by["Deep|"]["keys"]), 3)
        self.assertEqual(by["Beta|focus=1"]["journey"][-1], {"cmd": "button", "value": "KEY1"})

    def test_outcomes(self):
        x, s = self.x, self.s
        by = {e["outcome"]: e for e in x.edges}
        self.assertEqual(by["crash"]["input"], {"cmd": "click", "text": "Boom"})
        self.assertIn("ZeroDivisionError", by["crash"]["error"])
        self.assertEqual(by["ended"]["input"], {"cmd": "click", "text": "End"})
        self.assertEqual(by["timeout"]["input"], {"cmd": "click", "text": "Slow"})
        self.assertEqual(s["by_outcome"]["ok"], sum(1 for e in x.edges if e["outcome"] == "ok"))
        self.assertEqual(s["screens"], 4)          # home, Alpha, Beta (its three focus positions are one screen), Deep
        for e in x.edges:
            self.assertEqual(e["to"] is None, e["outcome"] not in ("ok", "ended"))

    def test_a_journey_that_ends_is_terminal_and_not_expanded(self):
        x, s = self.x, self.s
        # "End" answers and exits: no state is recorded past it, and the edge says ended
        self.assertFalse(any(st["obs"].get("title") == "After" for st in x.states.values()))
        self.assertEqual(s["terminal"], 0)

    def test_two_recordings_verify(self):
        x, s = self.x, self.x.summary()
        self.assertEqual(s["verified"], s["states"])
        self.assertEqual(s["drift_states"], 0)

    def test_drift_is_named(self):
        x = self.explorer_static(Fake(self.root, drift=True))
        x.run()
        x.verify()
        s = x.summary()
        self.assertGreater(s["drift_states"], 0)
        self.assertTrue(any("differs at step" in st["drift"] for st in x.states.values() if st.get("drift")))

    def test_the_files(self):
        x = self.x
        out = self.root / "out"
        s = x.write(out)
        graph = json.loads((out / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(graph["summary"]["states"], len(graph["states"]))
        rows = [json.loads(l) for l in (out / "journeys.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), s["states"])
        self.assertTrue(all(r["inputs"] is not None for r in rows))
        text = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("states: **", text)
        self.assertIn("Boom", text)

    def test_the_oracles_environment(self):
        """`--env NAME=VALUE` (repeatable) is the environment of every oracle process and is kept with the graph
        and the report; the command line of --cmd is run as it is given, so no `NAME=VALUE` word in it is read."""
        root = self.root / "env"
        root.mkdir()
        fake = Fake(root)
        common = [os.path.join(HERE, "wallets", "oracles", "explore.py"), "--out", str(root / "out"), "--depth", "2", "--jobs", "1",
                  "--budget", "60", "--timeout", "5", "--keys", "PRESS,KEY1", "--verify"]
        # the fake drifts only when ITS environment says so: the explorer's own says 0, --env says 1
        r = subprocess.run([sys.executable, *common, "--env", "FAKE_BOOTS=" + str(fake.boots), "--env", "FAKE_DRIFT=1", "--cmd", *fake.cmd],
                           capture_output=True, text=True, timeout=120, env={**os.environ, "FAKE_BOOTS": str(fake.boots), "FAKE_DRIFT": "0"})
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        graph = json.loads((root / "out" / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(graph["env"], {"FAKE_BOOTS": str(fake.boots), "FAKE_DRIFT": "1"})
        self.assertEqual(graph["cmd"], [str(c) for c in fake.cmd])
        self.assertGreater(graph["summary"]["drift_states"], 0)
        self.assertIn("FAKE_BOOTS=%s FAKE_DRIFT=1 %s" % (fake.boots, " ".join(str(c) for c in fake.cmd)),
                      (root / "out" / "report.md").read_text(encoding="utf-8"))
        # and an explorer that was given no variables keeps none with the graph
        explore.Explorer(fake.cmd, [], ["PRESS"], depth=1, jobs=1, budget=5.0, timeout=5.0, max_states=5, max_edges=5).write(root / "plain")
        self.assertNotIn("env", json.loads((root / "plain" / "graph.json").read_text(encoding="utf-8")))
        r = subprocess.run([sys.executable, *common, "--env", "NOVALUE", "--cmd", *fake.cmd], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--env takes NAME=VALUE, not `NOVALUE`", r.stderr)

    def test_console_refuses_and_skips_noise(self):
        fake = self.fake
        env = {**os.environ, "FAKE_BOOTS": str(fake.boots), "FAKE_DRIFT": "0"}
        c = explore.Console(fake.cmd, timeout=5.0, env=env)
        first = c.start()
        self.assertEqual(first["state"], "Fake.home")
        r = c.step({"cmd": "button", "value": "NOPE"})
        self.assertEqual((r["outcome"], r["error"]), ("refused", "`NOPE` is no button of the device"))
        r = c.step({"cmd": "nonsense"})
        self.assertEqual((r["outcome"], r["error"]), ("refused", "unknown command"))
        r = c.step({"cmd": "click", "text": "Alpha"})
        self.assertEqual((r["outcome"], r["obs"]["title"]), ("ok", "Alpha"))
        r = c.step({"cmd": "click", "text": "Back"})
        self.assertEqual(r["obs"]["state"], "Fake.home")
        r = c.step({"cmd": "click", "text": "End"})
        self.assertEqual(r["outcome"], "ended")
        self.assertFalse(c.alive)


if __name__ == "__main__":
    unittest.main()
