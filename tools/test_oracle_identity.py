#!/usr/bin/env python3
"""What tools/oracle_identity.py says of the legacy oracle, on a small legacy tree and a
simulator that is asked nothing (its answer is given to the tool).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_identity.py
"""
import contextlib
import hashlib
import importlib
import io
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oracle_identity  # noqa: E402

OTHER = "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"
CLEAN = "src, manifests and f469-disco clean, frozen current"


class Tool(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="oracle-identity-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.legacy, self.tree = self.home / "legacy", self.home / "tree"
        self.legacy.mkdir()
        self.git("init", "-q")
        (self.legacy / "src").mkdir()
        (self.legacy / "src" / "main.py").write_text("print('the legacy application')\n")
        (self.legacy / "manifests").mkdir()
        (self.legacy / "manifests" / "release.py").write_text("version = '1'\n")
        (self.legacy / "f469-disco").mkdir()
        self.git("add", ".")
        self.git("commit", "-q", "-m", "the legacy tree")
        self.binary = self.legacy / "bin" / "micropython_unix"
        self.binary.parent.mkdir()
        self.binary.write_bytes(b"the simulator binary")
        time.sleep(0.01)                    # built after every file it freezes
        (self.legacy / "src" / "main.py").touch()
        self.binary.touch()
        self.head = self.git("rev-parse", "HEAD")
        self.digest = hashlib.sha256(b"the simulator binary").hexdigest()

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.legacy), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def run_tool(self, spec=None, model=None, application=None, code="frozen", frozen="current", binary=True,
                 no_ask=False, legacy=None, digest=None, env=None):
        """The tool on this tree. The spec's two files name `spec` and `model` (the legacy head by
        default); the simulator, asked once, answers with `application`, `code` and `digest`."""
        legacy = self.legacy if legacy is None else legacy
        spec = self.head if spec is None else spec
        model = spec if model is None else model
        for file, value in (("spec/theme.json", spec), ("rust/model/spec.json", model)):
            path = self.tree / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value if isinstance(value, (dict, list)) else {"legacy_commit": value}))
        if frozen == "stale":             # a file the binary freezes is newer than the binary
            os.utime(self.binary, (time.time() - 60, time.time() - 60))
            (self.legacy / "src" / "main.py").touch()
        if not binary:
            self.binary.unlink()
        answer = {"code": code, "application": {"commit": self.head if application is None else application},
                  "binary": {"sha256": self.digest if digest is None else digest}}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env or {}):
            with mock.patch.object(oracle_identity, "ask", return_value=answer) as asked:
                with contextlib.redirect_stdout(out):
                    status = oracle_identity.main(["--legacy-root", str(legacy), "--tree", str(self.tree)]
                                                  + (["--no-ask"] if no_ask else []))
        if not no_ask:
            self.assertEqual(asked.call_args.args[-1], code)            # the suite would run with this code
        return status, out.getvalue().splitlines()

    def test_the_four_facts_agree(self):
        status, lines = self.run_tool()
        self.assertEqual(status, 0, lines)
        self.assertEqual([line.split(":")[0] for line in lines],
                         ["oracle.spec_names", "oracle.legacy_tree", "oracle.simulator_names", "oracle.binary", "oracle"])
        self.assertEqual(lines[0], f"oracle.spec_names: {self.head} (rust/model/spec.json, spec/theme.json)")
        self.assertEqual(lines[1], f"oracle.legacy_tree: {self.head} ({self.legacy}: {CLEAN})")
        self.assertEqual(lines[2], f"oracle.simulator_names: {self.head} (frozen application, asked of the simulator)")
        self.assertEqual(lines[3], f"oracle.binary: sha256 {self.digest} ({self.binary}, {self.binary.stat().st_size} "
                                   f"bytes, built {time.strftime('%Y-%m-%d %H:%M', time.localtime(self.binary.stat().st_mtime))})")
        self.assertEqual(lines[4], "oracle: agree")

    def test_a_legacy_tree_at_another_commit_differs_and_is_named(self):
        status, lines = self.run_tool(spec=OTHER, application=OTHER)
        self.assertEqual(status, 1)
        self.assertEqual(lines[-1], f"oracle: DIFFERS: the legacy tree is at {self.head[:7]} and the spec names fa39eb7; "
                                    f"the legacy tree has no commit fa39eb7f9787: the spec names one it does not hold")

    def test_an_application_that_names_another_commit_differs_and_is_named(self):
        status, lines = self.run_tool(application=OTHER)
        self.assertEqual(status, 1)
        self.assertEqual(lines[-1], "oracle: DIFFERS: the application the simulator runs names fa39eb7 and the spec "
                                    f"names {self.head[:7]}")

    def test_two_commits_that_differ_after_the_seventh_character_are_told_apart(self):
        other = list(self.head)
        at = next(index for index in range(7, 40) if other[index] != "0")
        other[at] = "0"
        status, lines = self.run_tool(application="".join(other))
        self.assertEqual((status, lines[-1]), (1, f"oracle: DIFFERS: the application the simulator runs names "
                                                 f"{''.join(other)[:at + 1]} and the spec names {self.head[:at + 1]}"))

    def test_a_short_id_is_the_commit_it_names_and_no_longer_string_is(self):
        alike = oracle_identity.alike
        self.assertTrue(alike(self.head, self.head[:7]))
        self.assertTrue(alike(self.head[:12], self.head))
        self.assertTrue(alike("a" * 64, "a" * 64))
        self.assertFalse(alike(self.head, self.head[:6]))            # shorter than git's shortest
        self.assertFalse(alike(self.head, self.head + "0"))          # longer than a commit
        self.assertFalse(alike(self.head, "z" * 40))                 # not hexadecimal
        self.assertFalse(alike(self.head, None))

    def test_a_spec_whose_two_files_name_two_commits_differs(self):
        status, lines = self.run_tool(model=OTHER)
        self.assertEqual(status, 1, lines)
        self.assertIn(f"oracle.spec_names: {OTHER} (rust/model/spec.json), {self.head} (spec/theme.json)", lines)
        self.assertEqual(lines[-1], f"oracle: DIFFERS: rust/model/spec.json names fa39eb7 and spec/theme.json names "
                                    f"{self.head[:7]}")

    def test_changes_under_what_the_build_freezes_are_a_difference_whatever_the_directory(self):
        for file, path in (("src/changed.py", "src/changed.py"), ("manifests/changed.py", "manifests/changed.py"),
                           ("f469-disco/libs/changed.py", "f469-disco/"), ("src/main.py", "src/main.py")):
            with self.subTest(file=file):
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-qfd", "--", "src", "manifests", "f469-disco")
                (self.legacy / file).parent.mkdir(parents=True, exist_ok=True)
                (self.legacy / file).write_text("changed = True\n")     # a file of the commit: ` M`, modified
                self.binary.touch()        # built again from the changed tree
                status, lines = self.run_tool()
                self.assertEqual(status, 1, lines)
                self.assertNotIn("older than a file", lines[-1])
                self.assertEqual(lines[1], f"oracle.legacy_tree: {self.head} ({self.legacy}: src, manifests and "
                                           f"f469-disco changed, frozen current)")
                self.assertIn("has changes under src, manifests and f469-disco that the commit does not name: "
                              + path, lines[-1])

    def test_a_simulator_that_runs_the_tree_and_not_its_binary_is_a_difference(self):
        status, lines = self.run_tool(code="source", env={"SPECTER_LEGACY_CODE": "source"})
        self.assertEqual(status, 1, lines)
        self.assertIn("the legacy suite would run the application of the tree, not the one frozen into the binary "
                      "(SPECTER_LEGACY_CODE=source)", lines[-1])
        self.assertIn("(source application, asked of the simulator)", lines[2])

    def test_the_simulator_is_asked_with_the_code_the_suite_would_run(self):
        real = importlib.import_module("specter_harness.legacy_sim")
        for env, made, status in (({}, ["frozen"], 2), ({"SPECTER_LEGACY_CODE": "source"}, ["source"], 1)):
            with self.subTest(env=env):
                started = []
                harness = types.ModuleType("specter_harness.legacy_sim")

                class LegacySim:
                    def __init__(self, legacy_root=None, code=None):
                        started.append(code)

                    def start(self):
                        raise RuntimeError("not started in a test")

                    def stop(self):
                        pass

                harness.LegacySim = LegacySim
                for name in ("default_code", "default_legacy_root", "newer_sources"):
                    setattr(harness, name, getattr(real, name))
                with mock.patch.dict(os.environ, env), \
                        mock.patch.dict(sys.modules, {"specter_harness.legacy_sim": harness}):
                    with contextlib.redirect_stdout(io.StringIO()):
                        status_ = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.tree)])
                self.assertEqual((started, status), (made, status_))

    def test_a_binary_older_than_what_it_freezes_differs(self):
        status, lines = self.run_tool(frozen="stale")
        self.assertEqual(status, 1)
        self.assertIn(", frozen stale)", lines[1])
        self.assertIn("the binary is older than a file of", lines[-1])

    def test_a_binary_that_is_not_the_one_the_simulator_ran_is_a_difference(self):
        status, lines = self.run_tool(digest="f" * 64)
        self.assertEqual(status, 1, lines)
        self.assertIn(f"the simulator ran the binary of digest {'f' * 12} and the file is {self.digest[:12]}: it "
                      "changed under the question", lines[-1])

    def test_what_could_not_be_read_is_said_and_no_verdict_is_made_of_it(self):
        status, lines = self.run_tool(binary=False)
        self.assertEqual(status, 2, lines)
        self.assertIn(f"oracle.binary: could not be read (there is no {self.binary})", lines)
        self.assertEqual(lines[-1], "oracle: could not be read: the simulator binary")
        self.binary.write_bytes(b"the simulator binary")
        empty = self.home / "empty"
        empty.mkdir()
        status, lines = self.run_tool(legacy=empty)
        self.assertEqual(status, 2, lines)
        self.assertIn(f"oracle.legacy_tree: could not be read ({empty} is no git tree, or git did not answer)", lines)
        corrupt = self.home / "corrupt"
        shutil.copytree(self.legacy, corrupt)
        (corrupt / ".git" / "index").write_bytes(b"not an index")     # rev-parse answers, status does not
        status, lines = self.run_tool(legacy=corrupt)
        self.assertEqual(status, 2, lines)
        self.assertIn("is no git tree, or git did not answer)", lines[1])
        self.assertNotIn("clean", lines[1])

    def test_a_spec_file_that_is_no_object_names_no_commit(self):
        for value in ([], 8, {"legacy": "8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf"}, {"legacy_commit": ["x"]}):
            with self.subTest(value=value):
                status, lines = self.run_tool(spec=value, model=value)
                self.assertEqual(status, 2, lines)
                self.assertIn("oracle.spec_names: could not be read (rust/model/spec.json and spec/theme.json name "
                              "no legacy commit)", lines)

    def test_the_spec_file_that_names_no_commit_is_the_one_named(self):
        status, lines = self.run_tool(model="")
        self.assertEqual(status, 2, lines)
        self.assertIn("oracle.spec_names: could not be read (rust/model/spec.json names no legacy commit)", lines)

    def test_a_difference_is_said_before_what_could_not_be_read(self):
        status, lines = self.run_tool(binary=False, spec=OTHER, application=OTHER)
        self.assertEqual(status, 1, lines)
        self.assertTrue(lines[-1].startswith("oracle: DIFFERS: the legacy tree is at"), lines[-1])

    def test_not_asked_says_so_and_judges_what_was_read(self):
        status, lines = self.run_tool(no_ask=True)
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[2], "oracle.simulator_names: not asked")
        self.assertEqual(lines[-1], "oracle: agree on what was read (the simulator was not asked)")
        status, lines = self.run_tool(no_ask=True, spec=OTHER)
        self.assertEqual((status, lines[-1].startswith("oracle: DIFFERS: the legacy tree is at")), (1, True))

    def test_a_simulator_that_does_not_answer_is_no_pass_and_its_error_keeps_one_line(self):
        self.run_tool(no_ask=True)          # writes the spec's two files
        out = io.StringIO()
        with mock.patch.object(oracle_identity, "ask",
                               side_effect=RuntimeError("legacy simulator exited with code 127\n")):
            with contextlib.redirect_stdout(out):
                status = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.tree)])
        lines = out.getvalue().splitlines()
        self.assertEqual(status, 2, lines)
        self.assertEqual(len(lines), 5)
        self.assertIn("oracle.simulator_names: could not be read (the simulator: RuntimeError: legacy simulator "
                      "exited with code 127)", lines)
        self.assertEqual(lines[-1], "oracle: could not be read: the commit the application the simulator runs names")

    def test_a_simulator_that_is_started_is_stopped_whatever_comes_of_the_question(self):
        real = importlib.import_module("specter_harness.legacy_sim")
        for outcome in (RuntimeError("the simulator did not say"), SystemExit(143)):     # the second: a timeout
            with self.subTest(outcome=type(outcome).__name__):
                started = []
                harness = types.ModuleType("specter_harness.legacy_sim")

                class LegacySim:
                    def __init__(self, legacy_root=None, code=None):
                        pass

                    def start(self):
                        started.append("start")
                        raise outcome

                    def stop(self):
                        started.append("stop")

                harness.LegacySim, harness.tree_state = LegacySim, real.tree_state
                harness.default_code, harness.default_legacy_root = real.default_code, real.default_legacy_root
                harness.newer_sources = real.newer_sources
                with mock.patch.dict(sys.modules, {"specter_harness.legacy_sim": harness}):
                    out = io.StringIO()
                    status = None
                    with contextlib.redirect_stdout(out):
                        try:
                            status = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree",
                                                           str(self.tree / "none")])
                        except SystemExit:
                            self.assertIsInstance(outcome, SystemExit)
                    if isinstance(outcome, RuntimeError):
                        self.assertEqual(status, 2, out.getvalue())
                self.assertEqual(started[-2:], ["start", "stop"])

    def test_a_simulator_that_names_no_commit_is_unreadable_and_cannot_agree(self):
        self.run_tool(no_ask=True)
        for bad_commit in (None, "", 42):
            with self.subTest(commit=bad_commit):
                answer = {"code": "frozen", "application": {"commit": bad_commit},
                          "binary": {"sha256": self.digest}}
                out = io.StringIO()
                with mock.patch.object(oracle_identity, "ask", return_value=answer):
                    with contextlib.redirect_stdout(out):
                        status = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.tree)])
                lines = out.getvalue().splitlines()
                self.assertEqual(status, 2, lines)
                self.assertIn("oracle.simulator_names: could not be read (the simulator named no commit)", lines)
                self.assertEqual(lines[-1], "oracle: could not be read: the commit the application the simulator runs names")

    def test_a_simulator_that_names_unknown_commit_differs(self):
        status, lines = self.run_tool(application="unknown")
        self.assertEqual(status, 1, lines)
        self.assertIn("oracle.simulator_names: unknown (frozen application, asked of the simulator)", lines)
        self.assertTrue(lines[-1].startswith("oracle: DIFFERS:"), lines[-1])


FAKE_SIM = '''#!{python}
import json, os, socket, sys

# A simulator that dies at its start dies before it listens: nothing can connect to it, and
# what the harness reports is its exit and nothing else.
if os.environ.get("FAKE_SIM_DIE"):
    sys.exit(3)
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(os.environ["FAKE_SIM_PORT"])))
s.listen(4)
open(os.environ["FAKE_SIM_STARTED"], "w").write("ran")
while True:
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
            if cmd.get("cmd") == "identity":
                if not os.environ.get("FAKE_SIM_NO_IDENTITY"):
                    code = os.environ.get("FAKE_SIM_CODE", "frozen")
                    commit = None if os.environ.get("FAKE_SIM_NONE_COMMIT") else os.environ.get("FAKE_SIM_COMMIT", "{commit}")
                    answer = {{"event": "identity", "code": code,
                              "specter": "frozen" if code == "frozen" else "/x/src/specter.py",
                              "commit": commit, "boot": {{}}, "sd": "absent"}}
                    conn.sendall(json.dumps(answer).encode() + b"\\n")
                conn.sendall(json.dumps({{"event": "ack", "cmd": "identity", "ok": True}}).encode() + b"\\n")
            elif cmd.get("cmd") == "quit":
                conn.sendall(b'{{"event": "ack", "cmd": "quit", "ok": true}}\\n')
                conn.close()
                sys.exit(0)
'''


def free_port() -> int:
    """A local port for the fake simulator of one case, outside the range the kernel hands out
    to the connections of this host (ip_local_port_range): no connection takes it between this
    question and the bind of the simulator. One that is taken is not returned."""
    try:
        low, high = (int(word) for word in Path("/proc/sys/net/ipv4/ip_local_port_range").read_text().split()[:2])
    except (OSError, ValueError):
        low, high = 32768, 60999
    span = (1024, low) if low > 2048 else (high + 1, 65536)
    for _ in range(100):
        port = random.randrange(*span)
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("0.0.0.0", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no local port free for a fake simulator between {span[0]} and {span[1] - 1}")


class RealHarness(unittest.TestCase):
    """End-to-end checks of tools/oracle_identity.py through the real LegacySim harness
    against a fake simulator script on a free local port (carried from #166 / #215)."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="oracle-real-harness-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.legacy, self.tree = self.home / "legacy", self.home / "tree"
        (self.legacy / "bin").mkdir(parents=True)
        (self.legacy / "src").mkdir()
        (self.legacy / "src" / "specter.py").write_text("x = 1\n")
        (self.legacy / "manifests").mkdir()
        (self.legacy / "f469-disco").mkdir()
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        self.head = self.git("rev-parse", "HEAD")
        self.binary = self.legacy / "bin" / "micropython_unix"
        self.started = self.legacy / "ran"
        self.port = free_port()
        self.sims = []
        self.write_pins(self.head)

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.legacy), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def write_pins(self, commit: str):
        for rel in ("spec/theme.json", "rust/model/spec.json"):
            path = self.tree / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"legacy_commit": commit}))

    def put_binary(self, older_than: Path | None = None):
        self.binary.write_text(FAKE_SIM.format(python=sys.executable, commit=self.head))
        self.binary.chmod(0o755)
        if older_than is not None:
            old = older_than.stat().st_mtime - 10
            os.utime(self.binary, (old, old))

    def identify(self, **env):
        real_mod = importlib.import_module("specter_harness.legacy_sim")
        real_cls = real_mod.LegacySim
        port = self.port
        sims = self.sims

        class LocalPortSim(real_cls):
            def __init__(self, *args, **kwargs):
                kwargs["gui_port"] = port
                super().__init__(*args, **kwargs)
                self.qr_port = port
                sims.append(self)

        surroundings = {"FAKE_SIM_PORT": str(self.port), "FAKE_SIM_STARTED": str(self.started), **env}
        out = io.StringIO()
        with mock.patch.dict(os.environ, surroundings):
            if "SPECTER_LEGACY_CODE" not in env:
                os.environ.pop("SPECTER_LEGACY_CODE", None)
            with mock.patch.object(real_mod, "LegacySim", LocalPortSim):
                try:
                    with contextlib.redirect_stdout(out):
                        rc = oracle_identity.main(["--legacy-root", str(self.legacy), "--tree", str(self.tree)])
                finally:
                    for sim in self.sims:
                        try:
                            sim.stop()
                        except Exception:
                            pass
                    self.assertTrue(all(s.proc is None or s.proc.poll() is not None for s in self.sims),
                                    "a simulator is left running")
        return rc, out.getvalue()

    def test_real_harness_agrees_and_names_file_digest_and_commit(self):
        self.put_binary()
        rc, out = self.identify()
        digest = hashlib.sha256(self.binary.read_bytes()).hexdigest()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"oracle.simulator_names: {self.head} (frozen application, asked of the simulator)", out)
        self.assertIn(f"oracle.binary: sha256 {digest} ({self.binary}, {self.binary.stat().st_size} bytes, built ", out)
        self.assertTrue(out.strip().endswith("oracle: agree"), out)

    def test_real_harness_drift_from_spec_fails(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_COMMIT=OTHER)
        self.assertEqual(rc, 1, out)
        self.assertIn("oracle: DIFFERS:", out)

    def test_real_harness_source_code_loaded_is_refused(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_CODE="source")
        self.assertEqual(rc, 2, out)
        self.assertIn("carries no frozen application", out)

    def test_real_harness_stale_binary_is_refused_before_start(self):
        newer = self.legacy / "src" / "git_info.py"
        newer.write_text("COMMIT = 'x'\n")
        self.put_binary(older_than=newer)
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn("older than a file", out)
        self.assertFalse(self.started.exists(), "the simulator was started despite stale binary")

    def test_real_harness_missing_binary_is_refused(self):
        rc, out = self.identify()
        self.assertEqual(rc, 2, out)
        self.assertIn(f"legacy simulator binary missing: {self.binary}", out)

    def test_real_harness_simulator_exiting_at_start_is_refused(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_DIE="1")
        self.assertEqual(rc, 2, out)
        self.assertIn("legacy simulator exited with code 3", out)

    def test_real_harness_simulator_without_identity_event_is_refused(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_NO_IDENTITY="1")
        self.assertEqual(rc, 2, out)
        self.assertIn("did not say where it loaded the application from", out)

    def test_real_harness_source_env_is_refused(self):
        self.put_binary()
        rc, out = self.identify(SPECTER_LEGACY_CODE="source")
        self.assertEqual(rc, 1, out)
        self.assertIn("SPECTER_LEGACY_CODE=source", out)

    def test_real_harness_unknown_commit_is_refused(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_COMMIT="unknown")
        self.assertEqual(rc, 1, out)
        self.assertIn("oracle: DIFFERS:", out)

    def test_real_harness_none_commit_is_refused(self):
        self.put_binary()
        rc, out = self.identify(FAKE_SIM_NONE_COMMIT="1")
        self.assertEqual(rc, 2, out)
        self.assertIn("the simulator named no commit", out)

    def test_real_harness_uncommitted_src_with_backdated_mtime_is_refused(self):
        self.put_binary()
        specter = self.legacy / "src" / "specter.py"
        specter.write_text("x = 2\n")
        old = self.binary.stat().st_mtime - 10
        os.utime(specter, (old, old))
        rc, out = self.identify()
        self.assertEqual(rc, 1, out)
        self.assertIn("has changes under src, manifests and f469-disco", out)

    def test_real_harness_non_git_tree_is_refused(self):
        self.put_binary()
        shutil.rmtree(self.legacy / ".git")
        rc, out = self.identify()
        self.assertEqual(rc, 2, out)
        self.assertIn("is no git tree", out)

    def test_program_cli_status_is_the_answer(self):
        self.put_binary()
        cmd = [sys.executable, str(Path(__file__).resolve().parent / "oracle_identity.py"),
               "--no-ask", "--legacy-root", str(self.legacy), "--tree", str(self.tree)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("oracle: agree on what was read", p.stdout)
        self.write_pins(OTHER)
        p = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("oracle: DIFFERS:", p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=0)
