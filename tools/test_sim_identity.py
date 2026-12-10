#!/usr/bin/env python3
"""tools/sim_identity.py against a simulator that is not there. (#166)

  .venv/bin/python tools/test_sim_identity.py

The fake simulator is a script put where the harness looks for the binary, on a temporary
legacy root: it opens the port the harness connects to, answers its question as the firmware
does, and quits when asked. The real harness starts it, asks it and stops it. Nothing of the
firmware runs, and no port is used besides a free one. The tool is given one thing it does not
have in the gate: the port, and the wait for the QR port pointed at it (the real simulator
opens that port; the fake does not, and the harness would wait three seconds for it).
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import sim_identity  # noqa: E402
from specter_harness.legacy_sim import LegacySim  # noqa: E402

# what the spec of the checkout names, and what the firmware of 2026-12-10 names (a drift)
PIN = json.loads((TOOLS.parent / "spec" / "theme.json").read_text(encoding="utf-8"))["legacy_commit"]
COMMIT = "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"

# A simulator that is not there. It says where the application was loaded from and which commit
# git_info names, as the answer of trace_sim.py does, then acknowledges the command. It writes
# a mark when it runs, exits at start when told, and answers nothing when told.
FAKE = '''#!{python}
import json, os, socket, sys

s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(os.environ["FAKE_SIM_PORT"])))
s.listen(4)
if os.environ.get("FAKE_SIM_DIE"):
    sys.exit(3)
open(os.environ["FAKE_SIM_STARTED"], "w").write("ran")
while True:   # every connection: the harness opens one to ask whether the port is there, and closes it
    conn, _ = s.accept()
    buf = b""
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
        while b"\\n" in buf:
            line, buf = buf.split(b"\\n", 1)
            try:
                cmd = json.loads(line)
            except ValueError:
                continue
            if cmd.get("cmd") == "identity" and not os.environ.get("FAKE_SIM_MUTE"):
                code = os.environ.get("FAKE_SIM_CODE", "frozen")
                answer = {{"event": "identity", "code": code,
                          "specter": "frozen" if code == "frozen" else "/x/src/specter.py",
                          "commit": os.environ.get("FAKE_SIM_COMMIT", "{commit}"), "boot": {{}}, "sd": "absent"}}
                conn.sendall(json.dumps(answer).encode() + b"\\n")
                conn.sendall(json.dumps({{"event": "ack", "cmd": "identity", "ok": True}}).encode() + b"\\n")
            elif cmd.get("cmd") == "quit":
                conn.sendall(b'{{"event": "ack", "cmd": "quit", "ok": true}}\\n')
                conn.close()
                sys.exit(1)
'''


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TheIdentity(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="sim-identity-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "bin").mkdir()
        (self.root / "src").mkdir()
        (self.root / "src" / "specter.py").write_text("x = 1\n")
        self.binary = self.root / "bin" / "micropython_unix"
        self.started = self.root / "ran"          # the mark of the fake
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init")
        self.port = free_port()
        self.sims: list[LegacySim] = []
        patcher = mock.patch.object(sim_identity, "LegacySim", self.a_simulator)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def a_simulator(self) -> LegacySim:
        """The simulator the tool starts: as the harness makes it, on the port of the fake."""
        sim = LegacySim(gui_port=self.port)
        sim.qr_port = self.port
        self.sims.append(sim)
        return sim

    def put_binary(self, older_than: Path | None = None) -> None:
        self.binary.write_text(FAKE.format(python=sys.executable, commit=COMMIT))
        self.binary.chmod(0o755)
        if older_than is not None:   # built before that file was written
            old = older_than.stat().st_mtime - 10
            os.utime(self.binary, (old, old))

    def identify(self, **env: str) -> tuple[int, str]:
        """What the tool prints and how it ends, with the given environment of the simulator."""
        surroundings = {"SPECTER_LEGACY_ROOT": str(self.root), "FAKE_SIM_PORT": str(self.port),
                        "FAKE_SIM_STARTED": str(self.started), **env}
        out = io.StringIO()
        with mock.patch.dict(os.environ, surroundings):
            os.environ.pop("SPECTER_LEGACY_CODE", None) if "SPECTER_LEGACY_CODE" not in env else None
            try:
                with contextlib.redirect_stdout(out):
                    rc = sim_identity.main()
            finally:
                self.stop_all()
        return rc, out.getvalue()

    def stop_all(self) -> None:
        for sim in self.sims:
            try:
                sim.stop()
            except Exception:  # noqa: BLE001 - the state of a simulator that refused is not known
                pass
            if sim._workdir is not None:
                shutil.rmtree(sim._workdir, ignore_errors=True)
                sim._workdir = None
        self.assertTrue(all(s.proc is None or s.proc.poll() is not None for s in self.sims), "a simulator is left running")

    # what a run that passed says

    def test_the_file_and_the_firmware_are_named(self) -> None:
        self.put_binary()
        rc, out = self.identify()
        digest = hashlib.sha256(self.binary.read_bytes()).hexdigest()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"legacy simulator: {self.root} (frozen)", out)
        self.assertIn(f"binary: {self.binary}, {self.binary.stat().st_size} bytes, sha256 {digest}, built ", out)
        self.assertIn(f"firmware: {COMMIT}, the commit the frozen application names", out)
        self.assertIn(f"tree: head {self.git_head()}, src clean, frozen application current", out)
        self.assertEqual(out.count("\n"), 5, out)

    def test_the_commit_the_spec_names_is_compared_and_the_drift_does_not_fail(self) -> None:
        self.put_binary()
        rc, out = self.identify()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"spec names: {PIN} (spec/theme.json): drift", out)
        rc, out = self.identify(FAKE_SIM_COMMIT=PIN)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"spec names: {PIN} (spec/theme.json): agrees", out)

    def test_a_spec_that_names_nothing_is_said(self) -> None:
        self.put_binary()
        with mock.patch.object(sim_identity, "spec_names", return_value=""):
            rc, out = self.identify()
        self.assertEqual(rc, 0, out)
        self.assertIn("spec names: nothing that can be read (spec/theme.json): drift", out)

    # what ends the gate before a suite runs

    def test_a_simulator_that_loaded_the_application_from_the_tree_is_refused(self) -> None:
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_CODE="source")
        self.assertEqual(rc, 1, out)
        self.assertIn("refused:", out)
        self.assertIn("carries no frozen application", out)

    def test_a_binary_older_than_a_file_it_freezes_is_refused_before_anything_runs(self) -> None:
        newer = self.root / "src" / "git_info.py"
        newer.write_text("COMMIT = 'x'\n")
        self.put_binary(older_than=newer)
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"refused: newer than {self.binary}, so its frozen application is not what the tree builds: "
                      "src/git_info.py", out)
        self.assertFalse(self.started.exists(), "the simulator was started")

    def test_a_binary_that_is_not_there_is_refused(self) -> None:
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"refused: legacy simulator binary missing: {self.binary}", out)

    def test_a_simulator_that_exits_at_start_is_refused(self) -> None:
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_DIE="1")
        self.assertEqual(rc, 1, out)
        self.assertIn("refused: legacy simulator exited with code 3", out)

    def test_a_simulator_that_does_not_answer_is_refused(self) -> None:
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_MUTE="1")
        self.assertEqual(rc, 1, out)
        self.assertIn("refused: no ack for command {'cmd': 'identity'}", out)

    def test_the_source_tree_asked_for_by_the_environment_is_refused_before_anything_runs(self) -> None:
        self.put_binary()
        rc, out = self.identify(SPECTER_LEGACY_CODE="source")
        self.assertEqual(rc, 1, out)
        self.assertIn("refused: SPECTER_LEGACY_CODE says source, and the gate judges the frozen application", out)
        self.assertFalse(self.started.exists(), "the simulator was started")

    def test_an_application_that_names_no_commit_is_refused(self) -> None:
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_COMMIT="unknown")
        self.assertEqual(rc, 1, out)
        self.assertIn("refused: the frozen application names no commit (unknown)", out)

    def test_a_tree_with_uncommitted_changes_under_src_is_refused(self) -> None:
        self.put_binary()
        time.sleep(0.01)
        specter = self.root / "src" / "specter.py"
        specter.write_text("x = 2\n")                      # changed after the binary was built...
        old = self.binary.stat().st_mtime - 10
        os.utime(specter, (old, old))                      # ...and its time put back, as a stale binary would not show
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn("src modified, frozen application current", out)
        self.assertIn(f"refused: src/ of {self.root} is modified: what ran cannot be named by its commit", out)

    def test_a_tree_that_is_not_under_git_is_refused(self) -> None:
        self.put_binary()
        shutil.rmtree(self.root / ".git")
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn("tree: head unknown, src unknown, frozen application current", out)
        self.assertIn("refused: src/ of", out)

    def git_head(self) -> str:
        return subprocess.run(["git", "-C", str(self.root), "rev-parse", "--short=12", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()


class TheProgram(unittest.TestCase):
    def test_it_is_a_program_whose_status_is_the_answer(self) -> None:
        env = dict(os.environ, SPECTER_LEGACY_CODE="source", PYTHONPATH=os.pathsep.join(sys.path))
        p = subprocess.run([sys.executable, str(TOOLS / "sim_identity.py")], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("refused: SPECTER_LEGACY_CODE says source", p.stdout)


if __name__ == "__main__":
    unittest.main()
