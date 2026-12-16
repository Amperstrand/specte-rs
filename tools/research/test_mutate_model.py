#!/usr/bin/env python3
"""What tools/research/mutate_model.py refuses, counts and returns, on a fake cargo and fake test
executables (nothing is built, and no test of the crate runs here).

  .venv/bin/python tools/research/test_mutate_model.py

Each test is a rule of the tool (#61), and fails on the tool as it was before them:
`MUTATE_MODEL_UNDER_TEST=<the old file> .venv/bin/python tools/research/test_mutate_model.py`.
The fake cargo answers from `FAKE_CARGO` (`ok`, `error`, `error-on-mutant`, `hang`, `hang-on-mutant`,
`killed-on-mutant`: the host killed the compiler, `docfail`); the fake test executables answer from
`FAKE_MUT` once the sources of the worker differ from the checkout (`pass`, `fail`, `fail-story`,
`standin`, `panic`, `hang`, `crash`), and from `FAKE_CONTROL` on the unmutated model
(`FAKE_END_CONTROL` for its second run, the last). A fake Robot writes what the harness writes
against its working directory (`MUTATE_MODEL_PROBE/`). The stories executable that prints the
journal of the stand-ins is `FAKE_JOURNAL` (on a mutant, `FAKE_JOURNAL` gives what its kill
names: `standin`, `one`, `edge`, `step-and-standin`), and writes its arguments to `FAKE_ARGS`.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

if os.environ.get("MUTATE_MODEL_UNDER_TEST"):
    _spec = importlib.util.spec_from_file_location("mutate_model_under_test", os.environ["MUTATE_MODEL_UNDER_TEST"])
    mm = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(mm)
    mm.ROOT, mm.RUST, mm.SRC = REPO, REPO / "rust", REPO / "rust" / "model" / "src"
    mm.GATE_DEFAULT = [REPO / "spec/stories/legacy_v1.json", REPO / "spec/stories/recorded.json"]
else:
    import mutate_model as mm  # noqa: E402

PROBE = "MUTATE_MODEL_PROBE"

FAKE_CARGO = r'''#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
mode = os.environ.get("FAKE_CARGO", "ok")
w = os.path.dirname(os.environ.get("CARGO_TARGET_DIR", "/none/target"))
pristine = os.environ.get("FAKE_PRISTINE")
src = os.path.join(w, "rust", "model", "src")
def mutated():
    return any(os.path.isfile(os.path.join(src, f)) and open(os.path.join(src, f), "rb").read() != open(os.path.join(pristine, f), "rb").read()
               for f in os.listdir(pristine))
if mode == "error-on-mutant":
    mode = "error" if mutated() else "ok"
if mode == "hang-on-mutant":
    mode = "hang" if mutated() else "ok"
if mode == "killed-on-mutant":
    mode = "killed" if mutated() else "ok"
ERROR = {"reason": "compiler-message", "message": {"level": "error",
        "rendered": "error[E0308]: mismatched types\n --> rust/model/src/lib.rs:9:5\n  |\n9 |     let x: bool = 1;\n  |                 ^ expected `bool`, found integer\n"}}
if a[0] == "build":
    if mode == "error":
        print(json.dumps(ERROR)); sys.exit(101)
    out_dir = os.path.join(w, "target", "x86_64-unknown-linux-gnu", "debug", "examples")
    os.makedirs(out_dir, exist_ok=True)
    binary = os.path.join(out_dir, "loopback")
    open(binary, "w").write("#!/bin/sh\nexit 0\n"); os.chmod(binary, 0o755)
    print(json.dumps({"reason": "compiler-artifact", "profile": {"test": False}, "target": {"kind": ["example"], "name": "loopback"}, "executable": binary}))
    sys.exit(0)
if "--doc" in a:
    if mode == "docfail":
        print("error: could not document `specte-model`", file=sys.stderr); sys.exit(101)
    print("   Doc-tests specte_model\nrunning 0 tests\ntest result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s")
    sys.exit(0)
if mode == "error":
    print(json.dumps(ERROR)); sys.exit(101)
if mode == "killed":
    # the compiler died by the hand of the host, as cargo says it
    print("   Compiling specte-model v0.1.0\nerror: could not compile `specte-model` (lib test)\n\nCaused by:\n"
          "  process didn't exit successfully: `rustc --crate-name specte_model` (signal: 9, SIGKILL: kill)", file=sys.stderr)
    sys.exit(101)
if mode == "hang":
    time.sleep(60)
names = [a[i + 1] for i, x in enumerate(a) if x == "--test"] + (["specte_model"] if "--lib" in a else [])
for n in names:
    print(json.dumps({"reason": "compiler-artifact", "profile": {"test": True}, "target": {"name": n},
                      "executable": os.path.join(here, "exe-" + n)}))
sys.exit(0)
'''

FAKE_EXE = r'''#!/usr/bin/env python3
import json, os, sys, time
me = os.path.basename(sys.argv[0]).split("-", 1)[1]
args = sys.argv[1:]
w = os.path.dirname(os.environ.get("CARGO_TARGET_DIR", "/none/target"))
pristine = os.environ["FAKE_PRISTINE"]
src = os.path.join(w, "rust", "model", "src")
tests = {"stories": ["stories_replay_in_the_model"], "specte_model": ["lib_alpha", "lib_beta"],
         "crypto": ["crypto_alpha", "crypto_beta"], "session_authz": ["authz_alpha", "authz_beta"],
         "storage": ["storage_alpha", "storage_beta"], "ways_back": ["ways_back_alpha", "ways_back_beta"]}.get(me, [])
# `storage` and `ways_back` came with #172 and #190: they list their tests only under FAKE_EXTRA_TESTS,
# so the counts the other tests assert are those of the four executables they were written with
if me in ("storage", "ways_back") and not os.environ.get("FAKE_EXTRA_TESTS"):
    tests = []
victim = tests[-1] if tests else None
def mutated():
    for f in os.listdir(pristine):
        p = os.path.join(src, f)
        if os.path.isfile(p) and open(p, "rb").read() != open(os.path.join(pristine, f), "rb").read():
            return True
    return False
exact = args[args.index("--exact") + 1] if "--exact" in args else None
if mutated():
    mode = os.environ.get("FAKE_MUT", "pass")
else:
    # the controls are counted by the runs of whole executables (not the listings of their tests,
    # nor a test run alone): FAKE_PER_ROUND of them make one control
    mark = os.path.join(w, "controls")
    n = int(open(mark).read()) if os.path.exists(mark) else 0
    if tests and not exact and "--list" not in args:
        n += 1
        open(mark, "w").write(str(n))
    mode = os.environ.get("FAKE_CONTROL", "pass")
    if n > int(os.environ.get("FAKE_PER_ROUND", "1")):
        mode = os.environ.get("FAKE_END_CONTROL", mode)
story = os.environ.get("SPECTE_MUTANT_STORY")
if story and me == "stories":
    first = json.load(open(os.path.join(w, "rust", "model", "spec.json")))["stories"][0]["id"]
    bad = "crawl.010" if mode == "fail-story" else first
    if mode in ("fail", "fail-story", "panic", "standin") and story != bad:
        mode = "pass"
if "--list" in args:
    for t in tests:
        print(t + ": test")
    sys.exit(0)
run = [exact] if exact else tests
def verdict(t):
    if mode == "hang":
        return "hang" if t == victim else "ok"
    return "FAILED" if mode != "pass" and t == victim else "ok"
lines = ["running %d test%s" % (len(run), "" if len(run) == 1 else "s")]
res = []
for t in run:
    if mode == "crash" and t == victim:
        print("\n".join(lines)); sys.stdout.flush(); os.kill(os.getpid(), 9)
    v = verdict(t)
    if v == "hang":
        time.sleep(60)
    lines.append("test %s ... %s" % (t, v)); res.append((t, v))
print("\n".join(lines))
bad = [(t, v) for t, v in res if v == "FAILED"]
if bad:
    print("\nfailures:\n")
    for t, v in bad:
        body = ""
        if mode == "fail-story" and me == "stories":
            body = ('  - crawl.010 step 3: screen: expected "menu", model shows "alert"\n'
                    '  - crawl.011 step 4: button "Back" missing; model buttons ["OK"]\n')
        if mode == "standin" and me == "stories":
            body = ('1 story step(s) failed:\n'
                    '  - crawl.011 passes through 2 stand-ins; tests/fallbacks.json keeps 1\n')
        if mode == "panic":
            body = ("thread '%s' panicked at rust/model/src/lib.rs:100:20:\n"
                    "index out of bounds: the len is 8 but the index is 8" % t)
        print("---- %s stdout ----\n%s\n" % (t, body))
    print("failures:\n")
    for t, v in bad:
        print("    %s" % t)
print("\ntest result: %s. %d passed; %d failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s"
      % ("FAILED" if bad else "ok", len(res) - len(bad), len(bad)))
sys.exit(101 if bad else 0)
'''

ROBOT_TESTS = ["wallets.rename", "wallets.rename.drop_text"]

# The stories executable as the journal makes it: the stand-ins it prints, and what a kill that
# went through a stand-in says (more than the journal keeps, and fewer).
FAKE_JOURNAL = r'''#!/usr/bin/env python3
import os, sys
w = os.path.dirname(os.environ.get("CARGO_TARGET_DIR", "/none/target"))
pristine = os.environ["FAKE_PRISTINE"]
src = os.path.join(w, "rust", "model", "src")
mutated = any(os.path.isfile(os.path.join(src, f)) and open(os.path.join(src, f), "rb").read() != open(os.path.join(pristine, f), "rb").read()
              for f in os.listdir(pristine))
open(os.environ["FAKE_ARGS"], "a").write(" ".join(sys.argv[1:]) + "\n")
mode = os.environ.get("FAKE_JOURNAL", "standin")
JOURNAL = [("crawl.011", "setup", "recorded", "generate", ""), ("crawl.011", "2", "recorded", "answer", "xpub"),
           ("crawl.013", "2", "recorded", "generate", ""), ("crawl.013", "5", "placeholder", "wallet_address", "Default")]
MUTANT = {"standin": [("crawl.011", "setup", "recorded", "generate", ""), ("crawl.011", "2", "recorded", "answer", "xpub"),
                      ("crawl.011", "5", "placeholder", "wallet_address", "Default"), ("crawl.013", "2", "recorded", "generate", "")],
          "one": [("crawl.011", "setup", "recorded", "generate", ""), ("crawl.011", "2", "recorded", "answer", "xpub"),
                  ("crawl.011", "5", "placeholder", "wallet_address", "Default")],
          "edge": [("edge.007", "2", "recorded", "generate", "")],
          "step-and-standin": [("crawl.011", "setup", "recorded", "generate", ""), ("crawl.011", "2", "recorded", "answer", "xpub"),
                               ("crawl.011", "5", "placeholder", "wallet_address", "Default"), ("crawl.013", "2", "recorded", "generate", "")]}
LINES = {"standin": ["crawl.011 passes through 3 stand-ins; tests/fallbacks.json keeps 2",
                     "crawl.013 passes through 1 stand-ins now, fewer than the 2 in tests/fallbacks.json: lower it there"],
         "one": ["crawl.011 passes through 3 stand-ins; tests/fallbacks.json keeps 2"],
         "edge": ["edge.007 passes through 7 stand-ins; tests/fallbacks.json keeps 6"],
         "step-and-standin": ["crawl.011 passes through 3 stand-ins; tests/fallbacks.json keeps 2",
                              "crawl.013 passes through 1 stand-ins now, fewer than the 2 in tests/fallbacks.json: lower it there",
                              'crawl.010 step 3: screen: expected "menu", model shows "alert"',
                              'crawl.011 step 4: button "Back" missing; model buttons ["OK"]']}
print("running 1 test", flush=True)
nocapture = "--nocapture" in sys.argv[1:]
if not mutated:
    # the unmutated model runs with --nocapture, as the harness of 1.100.1 prints it: the journal
    # comes right after the name of the test, on the same line, and the verdict on a line of its own
    print("test stories_replay_in_the_model ... ", end="")
    for s, i, kind, asked, what in JOURNAL:
        print("stand-in\t%s\t%s\t%s\t%s\t%s" % (s, i, kind, asked, what))
    if mode != "control-fails":
        print("ok\n\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s")
        sys.exit(0)
    print("FAILED\n\nfailures:\n    stories_replay_in_the_model")
    print("test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s")
    print("thread 'stories_replay_in_the_model' panicked at model/tests/stories.rs:356:5:\n1 story step(s) failed:\n"
          "  - crawl.011 passes through 3 stand-ins; tests/fallbacks.json keeps 2", file=sys.stderr)
    sys.exit(101)
# a mutant: its output is captured, and the harness prints it under the failure; under --nocapture
# (which the tool must not give it) the output is glued to the line that names the test instead
if not nocapture:
    print("test stories_replay_in_the_model ... FAILED\n\nfailures:\n\n---- stories_replay_in_the_model stdout ----")
else:
    print("test stories_replay_in_the_model ... ", end="")
for s, i, kind, asked, what in MUTANT[mode]:
    print("stand-in\t%s\t%s\t%s\t%s\t%s" % (s, i, kind, asked, what))
print("stand-ins: 2 of 4 stories pass through one")
print(("FAILED" if nocapture else "") + "\n\nfailures:\n    stories_replay_in_the_model")
print("test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s")
print("thread 'stories_replay_in_the_model' panicked at model/tests/stories.rs:356:5:\n%d story step(s) failed:\n  - %s"
      % (len(LINES[mode]), "\n  - ".join(LINES[mode])), file=sys.stderr)
sys.exit(101)
'''


class Tool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.scratch = self.tmp / "scratch"
        fake = self.tmp / "bin"
        fake.mkdir()
        (fake / "cargo").write_text(FAKE_CARGO)
        targets = {"stories", "specte_model", *mm.test_targets(mm.RUST)}
        for target in sorted(targets):
            (fake / f"exe-{target}").write_text(FAKE_EXE)
        for p in fake.iterdir():
            p.chmod(0o755)
        patcher = mock.patch.dict(os.environ, os.environ.copy(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.set_env("PATH", f"{fake}{os.pathsep}{os.environ.get('PATH', '')}")
        self.set_env("FAKE_PRISTINE", str(mm.SRC))
        self.robot_plan: dict = {}
        self.robot_calls: list = []
        # what a tool without the rules leaves inside the checkout goes, and nothing else does
        self.preexisting = {name: (mm.ROOT / name).exists() for name in (PROBE, "mutants-refused.json", "mutants.json", "build/mutate-refused-inside", "build/mutate-refused-link")}
        self.build_was = (mm.ROOT / "build").exists()
        self.addCleanup(self.clean_checkout)

    def clean_checkout(self) -> None:
        for name, had in self.preexisting.items():
            p = mm.ROOT / name
            if had:
                continue
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        if not self.build_was:
            try:
                (mm.ROOT / "build").rmdir()
            except OSError:
                pass

    def set_env(self, key: str, value: str) -> None:
        os.environ[key] = value
        self.addCleanup(os.environ.pop, key, None)

    def tool(self, *argv) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        old = sys.argv
        sys.argv = ["mutate_model.py", *[str(x) for x in argv]]
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    rc = mm.main()
                except SystemExit as e:
                    rc = e.code
        finally:
            sys.argv = old
        return rc, out.getvalue(), err.getvalue()

    def mutants(self, count: int, file: str = "lib.rs", one_of_a_kind: bool = False) -> list[dict]:
        """`count` real sites of a file of the model, as `enumerate` lists them."""
        src = (mm.SRC / file).read_text(encoding="utf-8")
        rows = []
        for start, end, repl, kind in mm.scan(src):
            if one_of_a_kind and any(r["kind"] == kind for r in rows):
                continue
            line = src.count("\n", 0, start) + 1
            col = start - (src.rfind("\n", 0, start) + 1) + 1
            rows.append({"id": f"{file}:{line}:{col}:{kind}", "file": file, "line": line, "col": col, "kind": kind,
                         "orig": src[start:end], "repl": repl, "text": src.splitlines()[line - 1].strip()})
            if len(rows) == count:
                break
        return rows

    def write_mutants(self, rows: list[dict]) -> Path:
        path = self.tmp / "mutants.json"
        path.write_text(json.dumps(rows), encoding="utf-8")
        return path

    def write_results(self, rows: list[dict], name: str = "results.jsonl") -> None:
        self.scratch.mkdir(parents=True, exist_ok=True)
        (self.scratch / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    @staticmethod
    def row(m: dict, outcome: str, failing=()) -> dict:
        return {"id": m["id"], "file": m["file"], "line": m["line"], "kind": m["kind"], "outcome": outcome, "failing": list(failing)}

    @staticmethod
    def rows_of(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def the(self, path: Path, ident: str) -> dict:
        return next(r for r in self.rows_of(path) if r["id"] == ident)

    @contextlib.contextmanager
    def fake_subprocess(self, robot=None):
        """The tool's `subprocess`: cargo is the fake on the PATH, anything else is `robot`."""
        real = subprocess.run

        def run(cmd, *args, **kw):
            if Path(cmd[0]).name != "robot":
                return real(cmd, *args, **kw)  # cargo and git are what the PATH gives
            return robot(cmd, **kw)

        stub = types.SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired, CompletedProcess=subprocess.CompletedProcess)
        with mock.patch.object(mm, "subprocess", stub), \
                mock.patch.object(mm, "start_loopback", side_effect=lambda b, *a, **k: (mock.Mock(name=str(b)), "socket://127.0.0.1:7100")) as start_lb, \
                mock.patch.object(mm, "stop_loopback") as stop_lb:
            self.loopback_starts = start_lb
            self.loopback_stops = stop_lb
            yield

    def robot(self, cmd, cwd=None, env=None, timeout=None, **kw):
        """What the run of a Robot suite is: it writes what the harness writes against its working
        directory, then the statuses the plan gives the run (`TIMEOUT` is a hang)."""
        outdir = Path(cmd[cmd.index("--outputdir") + 1])
        statuses = self.robot_plan.get(outdir.name, {})
        self.robot_calls.append((list(cmd), cwd))
        (Path(cwd) / PROBE).mkdir(parents=True, exist_ok=True)
        (Path(cwd) / PROBE / "serial-board.log").write_text("the log of the loopback\n")
        if "TIMEOUT" in statuses.values():
            raise subprocess.TimeoutExpired(cmd, timeout)
        xml = '<robot generator="Robot 7.0"><suite name="X" id="s1">'
        for t in ROBOT_TESTS:
            if statuses.get(t) != "MISSING":  # a missing test is one the run never came to
                xml += f'<test id="t1" name="{t}"><status status="{statuses.get(t, "PASS")}"></status></test>'
        (outdir / "output.xml").write_text(xml + "</suite></robot>")
        return subprocess.CompletedProcess(cmd, 0, "", "")


class WritesNothingIntoTheCheckout(Tool):
    def test_a_robot_run_runs_outside_the_checkout(self):
        """#61 defect 1: Robot ran with the checkout as its working directory, and the harness
        wrote `artifacts/` there on every start of the simulator."""
        outdir = self.tmp / "vout" / "control"
        suite = self.tmp / "suite.robot"
        suite.write_text("*** Test Cases ***\n")
        with self.fake_subprocess(self.robot):
            res = mm.robot_run(outdir, self.tmp / "loopback", suite, "wallets.rename*", 10)
        cmd, cwd = self.robot_calls[0]
        self.assertEqual(Path(cwd), outdir, "Robot must run in the scratch, not in the checkout")
        self.assertFalse((mm.ROOT / PROBE).exists(), "what the run wrote is inside the checkout")
        self.assertEqual(cmd[cmd.index("--pythonpath") + 1], str(mm.ROOT / "python"), "the pythonpath must be absolute: it is read from another directory")
        self.assertIn("SPECTER_TARGET:serial", cmd)
        self.assertEqual(self.loopback_starts.call_count, 1)
        self.assertEqual(self.loopback_stops.call_count, 1)
        self.assertEqual(res["wallets.rename"], ("PASS", ""))

    def test_a_scratch_inside_the_checkout_is_refused(self):
        """#61 defect 2: no path was checked against the repository."""
        inside = mm.ROOT / "build" / "mutate-refused-inside"
        rc, _, err = self.tool("run", "--scratch", inside, "--jobs", "1")
        self.assertEqual((rc, inside.exists()), (2, False), err)
        link = self.tmp / "link"
        link.symlink_to(mm.ROOT / "build" / "mutate-refused-link", target_is_directory=True)
        rc, _, err = self.tool("run", "--scratch", link, "--jobs", "1")
        self.assertEqual((rc, (mm.ROOT / "build" / "mutate-refused-link").exists()), (2, False), "a link into the checkout is inside it")
        for sub in ("others", "variants"):
            rc, _, _ = self.tool(sub, "--scratch", inside, "--robot", "x.robot", "--jobs", "1")
            self.assertEqual(rc, 2, sub)

    def test_enumerate_writes_nothing_into_the_checkout(self):
        """#61 defect 2: `enumerate` wrote `mutants.json` into the root without `--out`."""
        out = mm.ROOT / "mutants-refused.json"
        rc, _, err = self.tool("enumerate", "--files", "page.rs", "--out", out)
        self.assertEqual((rc, out.exists()), (2, False), err)
        here = os.getcwd()
        os.chdir(mm.ROOT)
        try:
            rc, _, err = self.tool("enumerate", "--files", "page.rs")
        finally:
            os.chdir(here)
        self.assertEqual((rc, (mm.ROOT / "mutants.json").exists()), (2, False), "the default list goes into the working directory: refused when that is the checkout")
        rc, out_, _ = self.tool("enumerate", "--files", "page.rs", "--out", self.tmp / "m.json")
        self.assertEqual(rc, 0)
        self.assertIn("mutants in 1 file", out_)

    def test_a_report_is_not_written_into_the_checkout(self):
        """the path of `--json` was written where it was told, a source file included."""
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        orow = dict(self.row(m, "alive"), col=m["col"], orig=m["orig"], repl=m["repl"], under_stories="alive", ran=6, total=6, ignored=0,
                    first=None, failed=[], timed_out=[], never_ran=[])
        self.write_results([orow], "oresults.jsonl")
        passed = {t: ["PASS", ""] for t in ROBOT_TESTS}
        self.write_results([dict(self.row(m, "alive"), build="ok", tests=passed), {"id": "control", "build": "ok", "tests": passed}], "vresults.jsonl")
        out = mm.ROOT / "mutants-refused.json"
        for sub in ("report", "oreport", "vreport"):
            rc, _, err = self.tool(sub, "--scratch", self.scratch, "--mutants", path, "--json", out)
            self.assertEqual((rc, out.exists()), (2, False), f"{sub}: {err}")
        j = self.tmp / "o.json"
        rc, _, err = self.tool("oreport", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual((rc, j.exists()), (0, True), "the same report outside the checkout is written")

    def test_a_mutant_whose_file_or_id_is_not_a_bare_name_is_refused(self):
        """#61 defect 2: a file need not be a bare name (a mutant can be written outside the copy),
        and an id with `/` names a directory outside the run's."""
        m = self.mutants(1)[0]
        for field, value in (("file", "../tests/support/commands.rs"), ("file", "/etc/passwd"), ("id", "lib.rs/1/1:eq_to_ne")):
            bad = dict(m, **{field: value})
            path = self.tmp / "bad.json"
            path.write_text(json.dumps([bad]))
            rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
            self.assertEqual(rc, 2, f"{field}={value!r}: {err}")
            self.assertFalse((self.scratch / "results.jsonl").exists(), f"{field}={value!r} was run")

    def test_a_copy_of_another_tree_is_refused_and_the_base_is_in_the_rows(self):
        """#61 defect 7: a stale copy of the sources was reused without a check, and no commit of
        the base was in the results."""
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        base = json.loads((self.scratch / "base.json").read_text())
        self.assertEqual(len(base["commit"]), 40)
        self.assertEqual(len(base["model_sha256"]), 64)
        self.assertEqual(self.the(self.scratch / "results.jsonl", m["id"])["base"], base["model_sha256"], "each row says of which tree it is")
        (self.scratch / "base.json").write_text(json.dumps(dict(base, commit="f" * 40)))
        m2 = self.mutants(2)[1]
        path = self.write_mutants([m, m2])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual((rc, self.the(self.scratch / "results.jsonl", m2["id"])["base"]), (0, base["model_sha256"]), "the head moved on a commit of anything but the model: the copy is still of this model")
        (self.scratch / "base.json").write_text(json.dumps(dict(base, model_sha256="0" * 64)))
        before = (self.scratch / "results.jsonl").read_text()
        m3 = self.mutants(3)[2]
        path = self.write_mutants([m, m2, m3])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 2, "a copy of another `rust/model` than the checkout's must be refused")
        self.assertEqual((self.scratch / "results.jsonl").read_text(), before, "nothing was judged on the stale copy")


class StopsAreSeen(Tool):
    def run_one(self, *env: tuple[str, str]) -> tuple:
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        for k, v in env:
            self.set_env(k, v)
        return self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1", "--test-timeout", "1", "--story-timeout", "1")

    def test_the_exit_status_is_nonzero_when_a_worker_stopped(self):
        """#61 defect 3: `run` returned 0 when every worker stopped on the control."""
        rc, _, err = self.run_one(("FAKE_CONTROL", "hang"))
        self.assertEqual(rc, 1)
        self.assertIn("stopped", err)
        self.assertIn("keep their verdict", err, "the message says what a second call does: it takes the mutants without a verdict")
        self.assertTrue(any(r["outcome"] == "abort" for r in self.rows_of(self.scratch / "results.jsonl")))

    def test_the_exit_status_is_nonzero_when_no_test_ran(self):
        """#61 defect 3: 0 even when no test ran."""
        path = self.write_mutants([])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 1)
        self.assertIn("no mutant was judged", err)

    def test_the_unmutated_model_is_judged_again_at_the_end(self):
        """#61 defect 3: the control ran at the start only."""
        rc, _, err = self.run_one(("FAKE_END_CONTROL", "fail-story"))
        self.assertEqual(rc, 1, "a worker whose unmutated model fails after its mutants has stopped")
        self.assertEqual(self.the(self.scratch / "results.jsonl", "control:w0:end")["outcome"], "killed")

    def test_variants_exit_nonzero_when_no_test_ran(self):
        """#61 defect 3: `variants` returned None, so 0 even when no test ran."""
        one = self.mutants(1)[0]
        self.write_results([self.row(one, "alive")])
        suite = self.tmp / "suite.robot"
        suite.write_text("*** Test Cases ***\n")
        self.set_env("FAKE_CARGO", "error")
        with self.fake_subprocess(self.robot):
            rc, _, err = self.tool("variants", "--scratch", self.scratch, "--robot", suite, "--mutants", self.write_mutants([one]), "--jobs", "1")
        self.assertEqual(rc, 1)
        self.assertEqual(self.robot_calls, [], "nothing was built, so nothing ran")

    def test_the_reports_exit_nonzero_on_the_record_of_a_stopped_worker(self):
        """a record with the row of a worker that stopped is not complete: the reports write it and say so."""
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        abort = {"id": "control:w0", "outcome": "abort", "detail": "the unmutated model was not alive at the end in this worker: killed"}
        self.write_results([self.row(m, "alive"), abort])
        j = self.tmp / "r.json"
        rc, _, err = self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual((rc, j.exists(), json.loads(j.read_text())["mutants_judged"]), (1, True, 1), "written, and not a success")
        self.assertIn("not complete", err)
        orow = dict(self.row(m, "alive"), col=m["col"], orig=m["orig"], repl=m["repl"], under_stories="alive", ran=6, total=6, ignored=0, first=None, failed=[], timed_out=[], never_ran=[])
        self.write_results([orow, abort], "oresults.jsonl")
        j = self.tmp / "o.json"
        rc, _, err = self.tool("oreport", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual((rc, j.exists()), (1, True), err)
        self.assertIn("not complete", err)

    def test_a_mutant_of_a_file_called_control_is_a_mutant_and_an_unfinished_last_line_is_not_read(self):
        """only the rows of the controls are left out (`control`, `control:w0:end`), not a mutant of a
        file whose name begins with `control`; a last line a stopped process left unfinished is no row."""
        self.scratch.mkdir(parents=True)
        results = self.scratch / "results.jsonl"
        rows = [dict(self.row({"id": "control.rs:7:3:eq_to_ne", "file": "control.rs", "line": 7, "kind": "eq_to_ne"}, "alive"),
                     base="0" * 64), {"id": "control", "outcome": "alive"}, {"id": "control:w0:end", "outcome": "alive"}]
        results.write_text("".join(json.dumps(r) + "\n" for r in rows) + '{"id": "lib.rs:9:9:ne_to_eq", "file": "lib.rs", "outcome": "al')
        self.assertEqual([r["id"] for r in mm.judged_rows(results)], ["control.rs:7:3:eq_to_ne"])
        self.assertEqual([r["id"] for r in mm.control_rows(results)], ["control", "control:w0:end"])
        self.assertEqual((mm.stopped_workers(results), mm.record_stopped(results)), (0, 0))

    def test_the_reports_exit_nonzero_without_a_record(self):
        """#61 defect 3: `report` returned 0 on no record."""
        self.scratch.mkdir()
        rc, _, err = self.tool("report", "--scratch", self.scratch)
        self.assertEqual(rc, 1)
        self.assertIn("no record", err)
        vrows = [{"id": "control", "build": "ok", "tests": {t: ["PASS", ""] for t in ROBOT_TESTS}}]
        (self.scratch / "vresults.jsonl").write_text("".join(json.dumps(r) + "\n" for r in vrows))
        rc, _, err = self.tool("vreport", "--scratch", self.scratch)
        self.assertEqual(rc, 1)
        self.assertIn("no record", err)
        rc, _, _ = self.tool("oreport", "--scratch", self.scratch)
        self.assertEqual(rc, 1)


class AKillIsAFail(Tool):
    def story_run(self, mode: str, rc_wanted: int = 0) -> Path:
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        self.set_env("FAKE_MUT", mode)
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1", "--test-timeout", "1", "--story-timeout", "1")
        self.assertEqual(rc, rc_wanted, err)
        return path

    def test_a_story_that_fails_is_a_kill_and_names_the_story(self):
        path = self.story_run("fail-story")
        m = json.loads(path.read_text())[0]
        r = self.the(self.scratch / "results.jsonl", m["id"])
        self.assertEqual((r["outcome"], r["failing"][:2]), ("killed", ["crawl.010", "crawl.011"]))
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual(json.loads(j.read_text())["classes"]["killed-gate"], 1)

    def test_a_hang_is_not_a_kill(self):
        """#61 defect 4: a hang counted as a kill in the score under all the stories."""
        path = self.story_run("hang")
        m = json.loads(path.read_text())[0]
        self.assertEqual(self.the(self.scratch / "results.jsonl", m["id"])["outcome"], "timeout")
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        d = json.loads(j.read_text())
        self.assertEqual((d["classes"]["timeout"], d["mutation_score"]["all_stories"]), (1, 0.0))

    def test_a_run_that_never_was_is_not_a_kill(self):
        """#61 defect 4: a process that dies without the harness judging the test counted as a kill."""
        path = self.story_run("crash", rc_wanted=1)  # one mutant, and it got no verdict: not a success
        m = json.loads(path.read_text())[0]
        r = self.the(self.scratch / "results.jsonl", m["id"])
        self.assertEqual(r["outcome"], "no-end")
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        d = json.loads(j.read_text())
        self.assertEqual((d["classes"]["no-end"], d["classes"]["killed-other"], d["mutation_score"]["all_stories"]), (1, 0, 0.0))

    def test_a_kill_that_names_a_stand_in_is_a_kill_and_names_the_story(self):
        """a line of the stand-in journal names a story too: it is a kill by that story, not a
        kill with no story named."""
        path = self.story_run("standin")
        m = json.loads(path.read_text())[0]
        r = self.the(self.scratch / "results.jsonl", m["id"])
        self.assertEqual((r["outcome"], r["failing"], r["standins"]), ("killed", ["crawl.011"], ["crawl.011"]))
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        d = json.loads(j.read_text())
        self.assertEqual((d["classes"]["killed-gate"], d["classes"]["no-story"], d["kills_that_name_a_stand_in"]), (1, 0, [m["id"]]))

    def test_a_kill_that_names_no_story_is_its_own_class(self):
        """#61 defect 5: filed as killed by another story."""
        path = self.story_run("panic")
        m = json.loads(path.read_text())[0]
        self.assertEqual(self.the(self.scratch / "results.jsonl", m["id"])["outcome"], "no-story")
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        d = json.loads(j.read_text())
        self.assertEqual((d["classes"]["no-story"], d["classes"]["killed-other"], d["mutation_score"]["all_stories"]), (1, 0, 1.0))

    def test_a_build_the_host_killed_is_no_verdict_and_is_taken_again(self):
        """a compiler the host killed for its memory says nothing of the mutant: `no-end`, never
        `unviable`; the next call judges the mutant again, and its last row has the last word."""
        a = self.mutants(1)[0]
        path = self.write_mutants([a])
        self.set_env("FAKE_CARGO", "killed-on-mutant")
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 1, "no mutant got a verdict: the call is not a success")
        self.assertIn("no mutant got a verdict (no-end)", err)
        r = self.the(self.scratch / "results.jsonl", a["id"])
        self.assertEqual((r["outcome"], "SIGKILL" in r["detail"]), ("no-end", True))
        self.set_env("FAKE_CARGO", "ok")
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        j = self.tmp / "r.json"
        self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        d = json.loads(j.read_text())
        self.assertEqual((d["classes"]["alive"], d["classes"]["no-end"], d["mutants_judged"]), (1, 0, 1), "judged again, and one row counts")

    def test_the_report_keeps_the_killed_rows_and_the_first_line_of_a_build_error(self):
        """#61 defect 6: the killed rows and the build error were not in the JSON, and a build
        timeout was filed as unviable."""
        a, b, c = self.mutants(3)
        path = self.write_mutants([a, b])
        self.set_env("FAKE_CARGO", "error-on-mutant")
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        r = self.the(self.scratch / "results.jsonl", a["id"])
        self.assertEqual((r["outcome"], r["detail"]), ("unviable", "error[E0308]: mismatched types"))
        self.set_env("FAKE_CARGO", "hang-on-mutant")
        patcher = mock.patch.object(mm, "BUILD_TIMEOUT", 3, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        path = self.write_mutants([a, b, c])
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.the(self.scratch / "results.jsonl", c["id"])["outcome"], "build-timeout")
        # a killed row as `run` writes it beside them
        results = self.scratch / "results.jsonl"
        results.write_text(results.read_text() + json.dumps(dict(self.row(b, "killed", ["crawl.011"]), col=b["col"], build_s=0.1, run_s=0.1)) + "\n")
        j = self.tmp / "r.json"
        rc, out, err = self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual(rc, 0, err)
        d = json.loads(j.read_text())
        self.assertEqual([r["id"] for r in d["by_class"]["killed-gate"]], [b["id"]])
        self.assertEqual([r["id"] for r in d["by_class"]["unviable"]], [a["id"]])
        self.assertEqual(d["by_class"]["unviable"][0]["detail"], "error[E0308]: mismatched types")
        self.assertEqual((d["classes"]["build-timeout"], d["classes"]["unviable"]), (1, 1), "the row of b that was appended last has the last word")

    def test_a_variant_that_times_out_or_never_ran_kills_nothing(self):
        """#61 defect 4: in `vreport` a hang, or a run that never was, was a kill."""
        a, b = self.mutants(2)
        self.write_results([self.row(a, "alive"), self.row(b, "alive")])
        self.robot_plan = {a["id"].replace(":", "_"): {"(the run)": "TIMEOUT"},
                           b["id"].replace(":", "_"): {"wallets.rename.drop_text": "MISSING"}}
        suite = self.tmp / "suite.robot"
        suite.write_text("*** Test Cases ***\n")
        with self.fake_subprocess(self.robot):
            rc, out, err = self.tool("variants", "--scratch", self.scratch, "--robot", suite, "--mutants", self.write_mutants([a, b]), "--jobs", "1")
            self.assertEqual(rc, 0, err)
            self.assertEqual([Path(cwd) for _, cwd in self.robot_calls], [self.scratch / "vout" / n for n in ("control", a["id"].replace(":", "_"), b["id"].replace(":", "_"))])
            self.assertFalse((mm.ROOT / PROBE).exists())
            j = self.tmp / "v.json"
            rc, _, _ = self.tool("vreport", "--scratch", self.scratch, "--json", j)
        self.assertEqual(rc, 0)
        d = json.loads(j.read_text())
        self.assertEqual(d["newly_killed"], 0)
        self.assertEqual((d["mutants_a_variant_times_out_on"], d["mutants_a_variant_never_ran_on"]), ([a["id"]], [b["id"]]))
        self.assertEqual((d["per_variant"], d["original_times_out"], d["original_never_ran"]), ({}, 1, 0))


class EveryOtherTest(Tool):
    def others(self, mode: str, scratch: str = "scratch") -> tuple:
        """`others` on one alive mutant in a scratch of its own: (exit status, its row or None)."""
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        self.scratch = self.tmp / scratch
        self.write_results([self.row(m, "alive")])
        self.set_env("FAKE_MUT", mode)
        rc, _, err = self.tool("others", "--scratch", self.scratch, "--mutants", path, "--jobs", "1", "--test-timeout", "1", "--alone-timeout", "1")
        rows = [r for r in self.rows_of(self.scratch / "oresults.jsonl") if r["id"] == m["id"]]
        return rc, rows[0] if rows else None, err

    def test_every_other_test_runs_and_the_first_to_fail_is_named(self):
        rc, r, err = self.others("fail")
        self.assertEqual(rc, 0, err)
        self.assertEqual((r["outcome"], r["first"]), ("failed", "lib::lib_beta"))
        self.assertEqual(sorted(r["failed"]), ["crypto::crypto_beta", "lib::lib_beta", "session_authz::authz_beta"])
        self.assertEqual((r["ran"], r["total"]), (6, 6))
        self.assertEqual(r["under_stories"], "alive")

    def test_the_stories_are_not_run(self):
        rc, r, err = self.others("pass")
        self.assertEqual(rc, 0, err)
        self.assertEqual((r["outcome"], r["ran"], r["first"]), ("alive", 6, None))
        self.assertNotIn("stories", r["binaries"])

    def test_a_hang_and_a_lost_run_are_counted_apart(self):
        rc, r, err = self.others("hang")
        self.assertEqual((rc, r["outcome"]), (0, "timeout"))
        self.assertEqual(r["timed_out"], ["lib::lib_beta", "crypto::crypto_beta", "session_authz::authz_beta"])
        self.assertEqual((r["first"], r["ran"]), (None, 3))
        rc, r, err = self.others("crash", "scratch-crash")
        self.assertEqual((rc, r["outcome"]), (1, "no-end"), "the one mutant got no verdict: not a success")
        self.assertIn("no mutant got a verdict (no-end)", err)
        self.assertEqual((r["first"], r["never_ran"]), (None, ["lib::lib_beta", "crypto::crypto_beta", "session_authz::authz_beta"]))

    def test_a_build_error_and_a_build_that_hangs_are_apart(self):
        self.set_env("FAKE_CARGO", "error-on-mutant")
        rc, r, err = self.others("pass", "scratch-error")
        self.assertEqual((rc, r["build"], r["outcome"]), (0, "failed", "unviable"))
        self.assertEqual(r["detail"], "error[E0308]: mismatched types")
        self.set_env("FAKE_CARGO", "hang-on-mutant")
        patcher = mock.patch.object(mm, "BUILD_TIMEOUT", 3, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        rc, r, err = self.others("pass", "scratch-hang")
        self.assertEqual((rc, r["outcome"]), (1, "build-timeout"), "the one mutant got no verdict: not a success")

    def test_the_unmutated_model_is_judged_before_and_after(self):
        self.set_env("FAKE_CONTROL", "fail")
        rc, r, err = self.others("pass", "scratch-start")
        self.assertEqual((rc, r), (1, None))
        self.assertEqual([x["id"] for x in self.rows_of(self.scratch / "oresults.jsonl")], ["control", "control:w0"])
        os.environ.pop("FAKE_CONTROL", None)
        self.set_env("FAKE_PER_ROUND", "3")
        self.set_env("FAKE_END_CONTROL", "fail")
        rc, r, err = self.others("pass", "scratch-end")
        self.assertEqual(rc, 1, "the unmutated model fails after the mutants: the worker stopped")
        self.assertEqual(self.the(self.scratch / "oresults.jsonl", "control:w0:end")["outcome"], "failed")

    def test_oreport_gives_one_row_per_mutant(self):
        a, b = self.mutants(2, one_of_a_kind=True)
        self.write_results([self.row(a, "alive"), self.row(b, "alive")])
        orows = [
            dict(self.row(a, "failed"), col=a["col"], orig=a["orig"], repl=a["repl"], under_stories="alive", ran=6, total=6, ignored=0, first="lib::lib_beta", failed=["lib::lib_beta"], timed_out=[], never_ran=[]),
            dict(self.row(b, "alive"), col=b["col"], orig=b["orig"], repl=b["repl"], under_stories="alive", ran=6, total=6, ignored=0, first=None, failed=[], timed_out=[], never_ran=[]),
        ]
        (self.scratch / "oresults.jsonl").write_text("".join(json.dumps(r) + "\n" for r in orows))
        j = self.tmp / "o.json"
        rc, out, err = self.tool("oreport", "--scratch", self.scratch, "--mutants", self.write_mutants([a, b]), "--json", j)
        self.assertEqual(rc, 0, err)
        d = json.loads(j.read_text())
        self.assertEqual(d["under_every_test"], {"failed": 1, "timeout": 0, "no-end": 0, "alive": 1, "build-timeout": 0, "unviable": 0})
        self.assertEqual(d["counts_by_operator"], {a["kind"]: {"failed": 1}, b["kind"]: {"alive": 1}})
        self.assertEqual([(r["id"], r["first_fail"], r["tests_ran"]) for r in d["rows"]], [(a["id"], "lib::lib_beta", 6), (b["id"], None, 6)])
        self.assertIn("alive under everything: 1", out)

    def test_the_integration_tests_added_since_are_run_by_others(self):
        """#172 and #190 added `storage` and `ways_back` to the tests of the crate: `others` runs them."""
        self.set_env("FAKE_EXTRA_TESTS", "1")
        rc, r, err = self.others("fail", "scratch-extra")
        self.assertEqual((rc, r["outcome"]), (0, "failed"))
        self.assertEqual((r["ran"], r["total"]), (10, 10))
        self.assertIn("storage::storage_beta", r["failed"])
        self.assertIn("ways_back::ways_back_beta", r["failed"])


class KillsThroughAStandIn(Tool):
    """A kill that went through a stand-in: what the row, the reports and the table keep of it,
    and what a record that keeps the count alone says of itself."""

    def journal_run(self, mode: str, scratch: str = "scratch") -> tuple[dict, Path]:
        """`run` on one mutant, with the stories executable that prints the journal: (its row, the list of mutants)."""
        fake = Path(os.environ["PATH"].split(os.pathsep)[0])
        (fake / "exe-stories").write_text(FAKE_JOURNAL)
        (fake / "exe-stories").chmod(0o755)
        self.set_env("FAKE_ARGS", str(self.tmp / "args.txt"))
        m = self.mutants(1)[0]
        path = self.write_mutants([m])
        self.scratch = self.tmp / scratch
        self.set_env("FAKE_JOURNAL", mode)
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 0, err)
        return self.the(self.scratch / "results.jsonl", m["id"]), path

    def report(self, path: Path, name: str = "r.json") -> dict:
        j = self.tmp / name
        rc, out, err = self.tool("report", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual(rc, 0, err)
        self.report_out = out
        return json.loads(j.read_text())

    def test_the_unmutated_model_runs_with_its_journal_printed_and_the_controls_keep_it(self):
        """a pass swallows what the test printed, so the control alone runs with `--nocapture`. A
        mutant does not: under `--nocapture` the harness prints no line of verdict the tool reads
        (seen on a real kill, 2026-12-11), and the kill would be filed `no-end`."""
        r, _ = self.journal_run("standin")
        args = (self.tmp / "args.txt").read_text().splitlines()
        self.assertEqual(args, ["--test-threads=1 --nocapture", "--test-threads=1", "--test-threads=1 --nocapture"],
                         "the control, the mutant, the control at the end")
        self.assertEqual(r["outcome"], "killed")
        controls = [x for x in self.rows_of(self.scratch / "results.jsonl") if x["id"] != r["id"]]
        self.assertEqual([c["outcome"] for c in controls], ["alive", "alive"])
        self.assertEqual(controls[0]["journal"], {"crawl.011": [["recorded", "generate", ""], ["recorded", "answer", "xpub"]],
                                                  "crawl.013": [["recorded", "generate", ""], ["placeholder", "wallet_address", "Default"]]},
                         "the first line of the journal is glued to the line of the harness, and is read")

    def test_a_kill_through_a_stand_in_keeps_what_each_story_passed_through(self):
        """more stand-ins than the journal keeps, and fewer: both are read, with their two numbers."""
        r, path = self.journal_run("standin")
        self.assertEqual((r["outcome"], r["standins"], r["steps"], r["failing"]),
                         ("killed", ["crawl.011", "crawl.013"], [], ["crawl.011", "crawl.013"]))
        self.assertEqual(r["through"]["crawl.011"], {"counts": [3, 2], "lines": [["recorded", "generate", ""], ["recorded", "answer", "xpub"],
                                                                               ["placeholder", "wallet_address", "Default"]]})
        self.assertEqual(r["through"]["crawl.013"], {"counts": [1, 2], "lines": [["recorded", "generate", ""]]})
        self.report(path)
        rc, out, err = self.tool("standins", "--record", self.tmp / "r.json")
        self.assertEqual(rc, 0, err)
        self.assertIn("| `crawl.011` | 1 | 1 | 0 | 1, 0 | `3/2` ×1 | `placeholder wallet_address Default` ×1 |  |", out,
                      "no step of a story otherwise, and not it alone: two stories are named")
        self.assertIn("| `crawl.013` | 1 | 1 | 0 | 1, 0 | `1/2` ×1 |  | `placeholder wallet_address Default` ×1 |", out)

    def test_the_reports_keep_one_row_per_kill_through_a_stand_in_and_the_count_by_story(self):
        r, path = self.journal_run("step-and-standin")
        d = self.report(path)
        self.assertEqual((d["classes"]["killed-gate"], d["kills_that_name_a_stand_in"]), (1, [r["id"]]))
        self.assertEqual(len(d["kills_through_a_stand_in"]), 1)
        row = d["kills_through_a_stand_in"][0]
        self.assertEqual((row["id"], row["class"], row["failing"], row["steps"], row["standins"], row["alone"]),
                         (r["id"], "killed-gate", ["crawl.010", "crawl.011", "crawl.013"], ["crawl.010", "crawl.011"], ["crawl.011", "crawl.013"], False))
        self.assertEqual(row["through"]["crawl.011"], {"went_through": 3, "keeps": 2, "added": [["placeholder", "wallet_address", "Default"]], "gone": []})
        self.assertEqual(row["through"]["crawl.013"], {"went_through": 1, "keeps": 2, "added": [], "gone": [["placeholder", "wallet_address", "Default"]]})
        by_story = {
            "crawl.011": {"kills": 1, "no_step": 0, "alone": 0, "killed-gate": 1, "killed-other": 0,
                          "passed_through": {"3/2": 1}, "added": {"placeholder wallet_address Default": 1}, "gone": {}},
            "crawl.013": {"kills": 1, "no_step": 0, "alone": 0, "killed-gate": 1, "killed-other": 0,
                          "passed_through": {"1/2": 1}, "added": {}, "gone": {"placeholder wallet_address Default": 1}},
        }
        self.assertEqual(d["kills_through_a_stand_in_by_story"], by_story)
        self.assertEqual(d["the_journal_of_the_unmutated_model"]["crawl.013"], [["recorded", "generate", ""], ["placeholder", "wallet_address", "Default"]])
        m = self.mutants(1)[0]
        self.assertEqual((row["file"], row["line"], row["col"], row["kind"], row["orig"], row["repl"], row["text"], row["function"]),
                         (m["file"], m["line"], m["col"], m["kind"], m["orig"], m["repl"], m["text"], mm.function_of(m["file"], m["line"])))
        self.assertIn("kills through a stand-in: 1; no step of a story otherwise: 0; stories named: 2", self.report_out, "the line `report` prints")
        j = self.tmp / "r.json"
        rc, out, err = self.tool("standins", "--record", j)
        self.assertEqual(rc, 0, err)
        self.assertIn("1 mutants killed under the stories (killed-gate 1); through a stand-in: 1; rows of them the record keeps: 1 (one row per kill)", out)
        self.assertIn("| `crawl.011` | 1 | 0 | 0 | 1, 0 | `3/2` ×1 | `placeholder wallet_address Default` ×1 |  |", out)
        self.assertIn("| `crawl.013` | 1 | 0 | 0 | 1, 0 | `1/2` ×1 |  | `placeholder wallet_address Default` ×1 |", out)
        rc, out, err = self.tool("others", "--scratch", self.scratch, "--mutants", path, "--classes", "killed-gate", "--jobs", "1", "--test-timeout", "1", "--alone-timeout", "1")
        self.assertEqual(rc, 0, err)
        j = self.tmp / "o.json"
        rc, out, err = self.tool("oreport", "--scratch", self.scratch, "--mutants", path, "--json", j)
        self.assertEqual(rc, 0, err)
        d = json.loads(j.read_text())
        self.assertEqual((d["story_kills_through_a_stand_in"], d["kills_through_a_stand_in"], d["kills_through_a_stand_in_by_story"]), (1, [row], by_story))
        self.assertIn("kills through a stand-in: 1; no step of a story otherwise: 0; stories named: 2", out)
        rc, out, err = self.tool("standins", "--record", j, "--mutants", path)
        self.assertEqual((rc, "rows of them the record keeps: 1 (one row per kill)" in out, "none is without a row in the record" in out), (0, True, True), err)

    def test_a_kill_by_the_stand_in_alone_names_no_step_of_a_story(self):
        r, path = self.journal_run("one")
        self.assertEqual((r["failing"], r["steps"]), (["crawl.011"], []))
        d = self.report(path)
        s = d["kills_through_a_stand_in_by_story"]["crawl.011"]
        self.assertEqual((d["kills_through_a_stand_in"][0]["alone"], s["no_step"], s["alone"]), (True, 1, 1))
        rc, out, err = self.tool("standins", "--record", self.tmp / "r.json")
        self.assertEqual(rc, 0, err)
        self.assertIn("| `crawl.011` | 1 | 1 | 1 | 1, 0 | `3/2` ×1 | `placeholder wallet_address Default` ×1 |  |", out)

    def test_a_kill_through_a_stand_in_of_a_story_outside_the_gate_is_killed_other(self):
        r, path = self.journal_run("edge", "scratch-edge")
        d = self.report(path, "e.json")
        self.assertEqual((r["standins"], d["classes"]["killed-other"], d["kills_through_a_stand_in"][0]["class"]), (["edge.007"], 1, "killed-other"))

    def test_a_record_made_before_the_lines_were_kept_still_gives_its_rows(self):
        """the rows of a run made before: no line, no journal, no `steps`: the story is named, the stand-in is not."""
        a, b = self.mutants(2)
        path = self.write_mutants([a, b])
        self.write_results([{"id": "control", "outcome": "alive"},
                            dict(self.row(b, "killed", ["crawl.011", "crawl.013"]), standins=["crawl.011", "crawl.013"]),
                            dict(self.row(a, "killed", ["crawl.010", "crawl.013"]), standins=["crawl.013"])])
        d = self.report(path)
        nothing = {"went_through": None, "keeps": None, "added": None, "gone": None}
        self.assertEqual([(r["id"], r["alone"], r["through"]) for r in d["kills_through_a_stand_in"]],
                         [(a["id"], False, {"crawl.013": nothing}), (b["id"], True, {"crawl.011": nothing, "crawl.013": nothing})],
                         "in the order of the files")
        self.assertEqual(list(d["kills_through_a_stand_in_by_story"]), ["crawl.013", "crawl.011"], "the most kills first")
        self.assertEqual(d["the_journal_of_the_unmutated_model"], {})

    def test_a_record_that_keeps_the_count_alone_says_so_and_names_the_mutants_it_does_not(self):
        """an oreport as it was: one integer, no row of a kill."""
        a, b, c, d, e = self.mutants(5)
        record = self.tmp / "oreport.json"
        record.write_text(json.dumps({
            "story_kills_through_a_stand_in": 2, "rows": [dict(self.row(e, "alive"), under_stories="alive")], "unviable": [dict(self.row(d, "unviable"))],
            "mutants": {"under_the_stories": {"killed-gate": 1, "killed-other": 1, "no-story": 0, "timeout": 0, "no-end": 0, "alive": 1, "build-timeout": 0, "unviable": 0}}}))
        rc, out, err = self.tool("standins", "--record", record, "--mutants", self.write_mutants([a, b, c, d, e]))
        self.assertEqual(rc, 0, err)
        self.assertIn("2 mutants killed under the stories (killed-gate 1, killed-other 1); through a stand-in: 2; "
                      "rows of them the record keeps: 0 (none: the count alone)", out)
        self.assertIn("| story | kills through it |", out)
        self.assertNotIn("| `", out)
        functions = {x["id"]: mm.function_of(x["file"], x["line"]) for x in (a, b, c)}
        n: dict = {}
        for x in (a, b, c):
            n[functions[x["id"]]] = n.get(functions[x["id"]], 0) + 1
        expected = ", ".join(f"`{k}` {v}" for k, v in sorted(n.items(), key=lambda kv: (-kv[1], kv[0])))
        self.assertIn(f"3 have no row in the record: `lib.rs` 3; by function: {expected}.", out, "less the row of `e` and the unviable `d`")
        (self.tmp / "unnamed.json").unlink(missing_ok=True)
        rc, out, err = self.tool("standins", "--record", record, "--mutants", self.write_mutants([a, b, c, d, e]), "--unnamed", self.tmp / "unnamed.json")
        self.assertEqual(rc, 0, err)
        self.assertEqual([m["id"] for m in json.loads((self.tmp / "unnamed.json").read_text())], [a["id"], b["id"], c["id"]])
        rc, out, err = self.tool("standins", "--record", record, "--unnamed", self.tmp / "u.json")
        self.assertEqual((rc, "--unnamed takes --mutants and one record" in err, (self.tmp / "u.json").exists()), (2, True, False))
        rc, out, err = self.tool("standins", "--record", record, record, "--mutants", self.write_mutants([a]), "--unnamed", self.tmp / "u.json")
        self.assertEqual((rc, "--unnamed takes --mutants and one record" in err, (self.tmp / "u.json").exists()), (2, True, False))
        inside = mm.ROOT / "build" / "stand-ins.md"
        (self.tmp / "unnamed.json").unlink(missing_ok=True)
        rc, out, err = self.tool("standins", "--record", record, "--mutants", self.write_mutants([a]), "--unnamed", self.tmp / "unnamed.json", "--out", inside)
        self.assertEqual((rc, "refused" in err, inside.exists(), (self.tmp / "unnamed.json").exists()), (2, True, False, False),
                         "refused before anything is written")
        rc, out, err = self.tool("standins", "--record", record, "--mutants", self.write_mutants([a]), "--unnamed", mm.ROOT / "build" / "unnamed.json")
        self.assertEqual((rc, "refused" in err), (2, True), "--unnamed is refused inside the checkout")
        outside = self.tmp / "table.md"
        rc, out, err = self.tool("standins", "--record", record, "--out", outside)
        self.assertEqual((rc, outside.exists()), (0, True))
        nulls = self.tmp / "nulls.json"
        nulls.write_text(json.dumps({"story_kills_through_a_stand_in": 0, "rows": None, "unviable": None, "mutants": {"under_the_stories": None}}))
        rc, out, err = self.tool("standins", "--record", nulls, "--mutants", self.write_mutants([a]))
        self.assertEqual((rc, "through a stand-in: 0; rows of them the record keeps: 0 (none: the count alone)" in out, "1 have no row in the record" in out),
                         (0, True, True), err)
        other = self.tmp / "other.json"
        other.write_text(json.dumps({"variants": []}))
        rc, out, err = self.tool("standins", "--record", other)
        self.assertEqual((rc, "not a record of `report` or `oreport`" in err), (2, True), "a record of another kind is refused")

    def test_a_report_as_it_was_gives_the_rows_of_its_by_class(self):
        a = self.mutants(1)[0]
        record = self.tmp / "report.json"
        record.write_text(json.dumps({"classes": {"killed-gate": 1, "killed-other": 0, "no-story": 0},
                                      "by_class": {"killed-gate": [dict(self.row(a, "killed", ["crawl.010", "crawl.011|x"]), standins=["crawl.011|x"])]}}))
        rc, out, err = self.tool("standins", "--record", record)
        self.assertEqual(rc, 0, err)
        self.assertIn("rows of them the record keeps: 1 (the rows of `by_class`, their lists cut at six)", out)
        self.assertIn("| `crawl.011\\|x` | 1 | 0 | 0 | 1, 0 |  |  |  |", out, "a pipe in the name of a story breaks no cell")

    def test_an_oreport_made_since_keeps_the_rows_of_its_kills_through_a_stand_in(self):
        """a kill under the stories that no other test judged again has its row there, and nowhere else."""
        a, b = self.mutants(2)
        record = self.tmp / "oreport.json"
        record.write_text(json.dumps({"story_kills_through_a_stand_in": 1,
                                      "kills_through_a_stand_in": [dict(self.row(a, "killed", ["crawl.011"]), **{"class": "killed-gate"}, standins=["crawl.011"], steps=[],
                                                                     through={"crawl.011": {"went_through": None, "keeps": None, "added": None, "gone": None}})],
                                      "rows": [], "unviable": []}))
        rc, out, err = self.tool("standins", "--record", record, "--mutants", self.write_mutants([a, b]))
        self.assertEqual(rc, 0, err)
        self.assertIn("through a stand-in: 1; rows of them the record keeps: 1 (one row per kill)", out)
        self.assertIn("1 have no row in the record: `lib.rs` 1; by function: " + f"`{mm.function_of(b['file'], b['line'])}` 1.", out)

    def test_a_control_that_fails_under_nocapture_is_killed_with_its_stories_and_the_worker_stops(self):
        """under `--nocapture` the verdict stands on a line of its own: a red unmutated model is `killed`,
        with the stories that fail on it, as when its output is captured, and never `no-end`."""
        fake = Path(os.environ["PATH"].split(os.pathsep)[0])
        (fake / "exe-stories").write_text(FAKE_JOURNAL)
        (fake / "exe-stories").chmod(0o755)
        self.set_env("FAKE_ARGS", str(self.tmp / "args.txt"))
        path = self.write_mutants(self.mutants(1))
        self.scratch = self.tmp / "scratch"
        self.set_env("FAKE_JOURNAL", "control-fails")
        rc, _, err = self.tool("run", "--scratch", self.scratch, "--mutants", path, "--jobs", "1")
        self.assertEqual(rc, 1, "a worker whose unmutated model fails has stopped")
        control = self.the(self.scratch / "results.jsonl", "control")
        self.assertEqual((control["outcome"], control["failing"]), ("killed", ["crawl.011"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
