#!/usr/bin/env python3
"""Mutation baseline of `rust/model` under the tests of its crate (EXP-E, step 2; #61, #94).

  python3 tools/research/mutate_model.py enumerate [--files lib.rs crypto.rs page.rs] [--out FILE.json]
  python3 tools/research/mutate_model.py run --scratch DIR [--mutants FILE.json] [--jobs N] [--limit N]
  python3 tools/research/mutate_model.py others --scratch DIR [--mutants FILE.json] [--jobs N] [--limit N]
  python3 tools/research/mutate_model.py report --scratch DIR [--json OUT.json]
  python3 tools/research/mutate_model.py oreport --scratch DIR [--json OUT.json]
  python3 tools/research/mutate_model.py variants --scratch DIR --robot SUITE.robot [--jobs N] [--limit N]
  python3 tools/research/mutate_model.py vreport --scratch DIR [--json OUT.json]
  python3 tools/research/mutate_model.py standins --record OUT.json [OUT.json ...] [--mutants FILE.json] [--unnamed ROWS.json] [--out TABLE.md]

The method's fallback for a missing mutation tool (Q3): a hand-made mutant set, applied to a scratch
copy of `rust/`, judged by the tests of the crate itself.

- `enumerate` lists the mutants of the given files of `rust/model/src`: the comparisons (`==`, `!=`,
  `<`, `>`, `<=`, `>=`), the two logical operators, the two boolean literals and the removal of a
  `!`. Strings, characters, comments, attributes, raw strings, a `#[cfg(test)]` module and type
  positions are skipped (a `<` or `>` is a comparison only with whitespace on both sides; `&&` and
  `||` are logical only behind an operand).
- `run` copies `rust/` to `DIR/rust-src`, adds a story filter on an environment variable to the copy
  of `tests/stories.rs` (used only to name the story that fails or hangs first) and judges every
  mutant in its own build directory, N workers at a time, by the story replay
  (`cargo test -p specte-model --test stories`): build (a build error is `unviable`, a build that
  overruns its time `build-timeout`), run (exit 0 with the test passed is `alive`; the harness
  judging the test `FAILED` is `killed`, with the failing stories read from the assertion (a step
  that went otherwise, or a stand-in the journal of `tests/fallbacks.json` does not keep), or
   `no-story` where the assertion names none; over the time limit is `timeout`; a process that ends
   without the harness judging the test is `no-end`). A hang and a run that never was are never a
   kill. The journal the test prints is read: a killed row keeps, per story that names a
   stand-in, what it passed through and what the journal keeps, and the stand-ins of the
   story; a control row (the unmutated model, run with `--nocapture`, since a pass swallows
   what the test printed) keeps the journal of the unmutated model.
   Each worker judges the unmutated model before its first mutant and after its last one, and
   stops if it is not `alive`. Results are appended to `DIR/results.jsonl`; a second call judges the
   mutants that have no verdict, and those whose verdict says nothing of them (`--again`). The verdicts
   a stopped worker wrote before it stopped stand.
- `report` classifies every mutant: killed by a story of the gate suite, killed only by another
   story, killed with no story named, timeout, no end, build timeout, alive, unviable; counts per
  file and per operator; which stories kill what; and one row per kill that went through a
  stand-in (the stories a step of which went otherwise; none: the stand-in alone killed it; the
  stand-ins the story passed through on the mutant and not on the unmutated model), with the
  count by story.
- `others` takes the mutants a class of the story run leaves (`alive` by default) and runs every
  other test of the crate on each: the unit tests of the library and every integration test of
  `rust/model/tests` beside `stories`, each executable alone with one thread, then the doc tests
  (`cargo test -p specte-model --no-fail-fast`, without the stories). A test the first run left
  without a verdict is run alone to say whether it fails, hangs or dies. A kill is a test the
  harness judged `FAILED`; a hang (`timeout`), a run that never was (`no-end`) and a build error
  (`unviable`, `build-timeout`) are counted apart. Results go to `DIR/oresults.jsonl`.
- `oreport` writes one row per mutant taken: what was replaced, what the stories said of it, which
  tests ran, which was the first to fail (or none), and the counts by file and by operator.
- `variants` builds the loopback (`specte-device --example loopback`) for every mutant the gate
  stories leave alive (and once for the unmutated model, the control), serves it behind
  `rust/board/tools/loopback_console.py`, and runs a Robot suite written outside the repository on
  `serial` through `SPECTER_BOARD_CONSOLE`, from the scratch directory.
- `vreport` reads the variant runs: a variant kills a mutant when it `FAIL`s there, differs from its
  result on the unmutated model, and the original story still passes on the mutant. A variant that
  times out, or that never ran, is counted apart and kills nothing.
- `standins` reads the JSON a report or an oreport wrote and writes the table by story of the
  kills that went through a stand-in, with the stand-in named, and the line that says what the
  record keeps: an `oreport` as it was (before the rows were kept) keeps the count alone. With
  `--mutants`, the mutants of the tree of the record of which the record keeps no row are named
  by file and by function, and `--unnamed` writes their rows.

Nothing in the repository is written by the work of the tool: the scratch, the copies, the mutants,
the results and the runs of Robot live in `DIR`, and a scratch, an output of `enumerate` or a name
that resolves inside the checkout is refused before anything is written. Only `--json` writes where
it is told (a record under `docs/`). `rust/model`, `tools/gate.sh` and `python/specter_harness/`
are not changed. The copy keeps the head commit and a hash of `rust/model` (`DIR/base.json`); a copy
of another tree than the checkout's is refused.

Exit status: 0 when a mutant got a verdict, no worker stopped in the call and the record a report
reads holds no row of a stopped worker; 1 when a worker stopped (in the call, or in the record), no
mutant got a verdict, or there is no record to report; 2 when a path or a name was refused.

Tests: `tools/research/test_mutate_model.py`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUST = ROOT / "rust"
MODEL = RUST / "model"
SRC = MODEL / "src"
STORIES = "stories"
PACKAGE = "specte-model"
LOOPBACK_PACKAGE = "specte-device"
LOOPBACK_TARGET = "x86_64-unknown-linux-gnu"
LOOPBACK_REL = Path("target") / LOOPBACK_TARGET / "debug" / "examples" / "loopback"
BOARD_TOOLS = RUST / "board" / "tools"
CONSOLE_LOCK = threading.Lock()

# The crate's test, patched in the scratch copy only: one story when SPECTE_MUTANT_STORY is set.
ANCHOR = "        ran += 1;\n"
FILTER = (
    '        if let Ok(want) = std::env::var("SPECTE_MUTANT_STORY") {\n'
    "            if want != story.id {\n"
    "                continue;\n"
    "            }\n"
    "        }\n"
)
FAIL_LINE = re.compile(r"^  - (\S+) step \d+: ", re.M)
STANDIN_LINE = re.compile(r"^  - (\S+) passes through \d+ stand-ins", re.M)
# the two lines the journal writes of a story: what it passed through, and what it keeps
STANDIN_MORE = re.compile(r"^  - (\S+) passes through (\d+) stand-ins; tests/fallbacks\.json keeps (\d+)", re.M)
STANDIN_FEWER = re.compile(r"^  - (\S+) passes through (\d+) stand-ins now, fewer than the (\d+) in tests/fallbacks\.json", re.M)
# a line of the journal the test prints: the story, the step, the kind, the call of the wallet, what
# was asked for (`--nocapture` glues the first line to the one of the harness that names the test)
JOURNAL_LINE = re.compile(r"^(?:test .* \.\.\. )?stand-in\t(\S+)\t(\S+)\t(\S+)\t(\S+)\t(.*)$", re.M)
KILLED_BUILD = re.compile(r"signal: *\d+|SIGKILL|SIGTERM|out of memory", re.I)
# what a second call takes again: the outcomes that say nothing of the mutant
AGAIN = ["no-end", "build-timeout"]
TEST_LINE = re.compile(r"^test (.*) \.\.\. (ok|FAILED|ignored)\s*$")
LIST_LINE = re.compile(r"^(\S+): test$", re.M)
RESULT_LINE = re.compile(r"^test result: (ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored", re.M)
RUNNING_LINE = re.compile(r"^running (\d+) tests?")
# a verdict on a line of its own: what the harness prints after the output of a test run with --nocapture
ALONE_LINE = re.compile(r"^(ok|FAILED|ignored)(?: \(.*\))?\s*$")
IDENT = re.compile(r"[A-Za-z0-9_]")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUM = re.compile(r"\d[\w.]*")
RAW = re.compile(r'b?r(#*)"')
TEST_MOD = re.compile(r"#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*\{")
KEYWORDS = {
    "return", "if", "while", "let", "in", "else", "match", "do", "yield", "await", "as", "where",
    "impl", "dyn", "fn", "move", "ref", "mut", "const", "static", "for", "loop", "break", "continue",
}
BARE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]*\Z")
CONTROL = "control"
THE_RUN = "(the run)"
KILLED = ("killed-gate", "killed-other", "no-story")
CLASSES = [*KILLED, "timeout", "no-end", "alive", "build-timeout", "unviable"]
OTHER_CLASSES = ["failed", "timeout", "no-end", "alive", "build-timeout", "unviable"]
GATE_DEFAULT = [ROOT / "spec/stories/legacy_v1.json", ROOT / "spec/stories/recorded.json"]
BUILD_TIMEOUT = 1800
LIST_TIMEOUT = 120


class Refused(Exception):
    """A path or a name the tool refuses: the exit status is 2 and nothing was written."""


def outside_root(p: Path, what: str) -> Path:
    """`p` resolved; refused when it is the checkout or lies inside it, through a link too."""
    r = Path(p).resolve()
    root = ROOT.resolve()
    if r == root or root in r.parents:
        raise Refused(f"{what} {p} resolves to {r}, inside the repository: the tool writes nothing there, give a directory outside it")
    return r


def bare_file(name) -> str:
    """The name of a file of `rust/model/src`: a bare name, and a file that is there."""
    if not isinstance(name, str) or not BARE_NAME.match(name) or not (SRC / name).is_file():
        raise Refused(f"{name!r} is not the bare name of a file of {SRC}")
    return name


def first_line(text: str) -> str:
    """The first line of an error: the first that begins with `error`, else the first there is."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return next((ln for ln in lines if ln.startswith("error")), lines[0] if lines else "")


def build_class(err: str) -> str:
    """What a build that built nothing is: `build-timeout` over its time, `no-end` where the host
    killed it (its memory ran short: no verdict on the mutant, and a second call takes it again),
    else `unviable`."""
    if "build timeout" in err:
        return "build-timeout"
    if KILLED_BUILD.search(err):
        return "no-end"
    return "unviable"


def build_detail(err: str) -> str:
    """The first line of a build error (the first that says `error`), and the line that says the
    compiler was killed, if it was."""
    lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
    first = next((ln for ln in lines if ln.startswith("error")), lines[0] if lines else "")
    return " | ".join(dict.fromkeys([first] + [ln for ln in lines if KILLED_BUILD.search(ln)]))[:300]


# ----------------------------------------------------------------------------------------------
# enumerate
# ----------------------------------------------------------------------------------------------
def _end_of_string(src: str, i: int) -> int:
    """i is just after an opening double quote: the position after the closing one."""
    while i < len(src):
        if src[i] == "\\":
            i += 2
            continue
        if src[i] == '"':
            return i + 1
        i += 1
    return i


def _skip_comment(src: str, i: int) -> int:
    """i is on the first character of a comment: the position after it."""
    if src.startswith("//", i):
        j = src.find("\n", i)
        return len(src) if j < 0 else j
    depth = 1
    i += 2
    while i < len(src) and depth:
        if src.startswith("/*", i):
            depth += 1
            i += 2
        elif src.startswith("*/", i):
            depth -= 1
            i += 2
        else:
            i += 1
    return i


def _end_of_attribute(src: str, i: int) -> int:
    """i is on the '#' of an attribute: the position after the matching ']'."""
    j = src.find("[", i)
    if j < 0 or j > i + 3:
        return i + 1
    depth = 0
    while j < len(src):
        c = src[j]
        if c == '"':
            j = _end_of_string(src, j + 1)
            continue
        if c == "'" and j + 2 < len(src) and src[j + 2] == "'":
            j += 3
            continue
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return len(src)


def _end_of_block(src: str, i: int) -> int:
    """i is on an opening brace: the position after the matching one."""
    depth = 0
    while i < len(src):
        c = src[i]
        if src.startswith("//", i) or src.startswith("/*", i):
            i = _skip_comment(src, i)
            continue
        if c == '"':
            i = _end_of_string(src, i + 1)
            continue
        m = RAW.match(src, i)
        if m and not (i and IDENT.match(src[i - 1])):
            close = '"' + m.group(1)
            j = src.find(close, m.end())
            i = len(src) if j < 0 else j + len(close)
            continue
        if c == "'":
            if src.startswith("\\", i + 1):
                j = src.find("'", i + 2)
                i = i + 2 if j < 0 else j + 1
            elif i + 2 < len(src) and src[i + 2] == "'":
                i += 3
            else:
                i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(src)


def _prev(src: str, i: int) -> str:
    """the character before i that is not whitespace."""
    j = i - 1
    while j >= 0 and src[j] in " \t\r\n":
        j -= 1
    return src[j] if j >= 0 else ""


def _word_before(src: str, i: int) -> str:
    j = i
    while j > 0 and IDENT.match(src[j - 1]):
        j -= 1
    return src[j:i]


def scan(src: str):
    """Every mutation site outside strings, characters, comments and attributes:
    (start, end, replacement, operator)."""
    n = len(src)
    i = 0
    found = []
    while i < n:
        c = src[i]
        if src.startswith("//", i) or src.startswith("/*", i):
            i = _skip_comment(src, i)
            continue
        if c == '"':
            i = _end_of_string(src, i + 1)
            continue
        m = RAW.match(src, i)
        if m and not (i and IDENT.match(src[i - 1])):
            close = '"' + m.group(1)
            j = src.find(close, m.end())
            i = n if j < 0 else j + len(close)
            continue
        if c == "'":
            if src.startswith("\\", i + 1):
                j = src.find("'", i + 2)
                i = i + 2 if j < 0 else j + 1
            elif i + 2 < n and src[i + 2] == "'":
                i += 3
            else:
                i += 1  # a lifetime
            continue
        if c == "#":
            m = TEST_MOD.match(src, i)
            if m:
                i = _end_of_block(src, src.find("{", m.start()))
                continue
            if src.startswith("#[", i) or src.startswith("#!", i):
                i = _end_of_attribute(src, i)
                continue
        if c.isalpha() or c == "_":
            m = WORD.match(src, i)
            if m:  # always: c is a letter or an underscore
                w = m.group(0)
                if w == "true":
                    found.append((i, m.end(), "false", "true_to_false"))
                elif w == "false":
                    found.append((i, m.end(), "true", "false_to_true"))
                i = m.end()
            continue
        if c.isdigit():
            i = NUM.match(src, i).end()
            continue
        nxt = src[i + 1] if i + 1 < n else ""
        prev = _prev(src, i)
        ws_left = i == 0 or src[i - 1] in " \t\r\n"
        ws_right = nxt in " \t\r\n"
        ws_right2 = i + 2 < n and src[i + 2] in " \t\r\n"  # after a two-character operator
        if c == "=" and nxt == "=":
            found.append((i, i + 2, "!=", "eq_to_ne"))
            i += 2
            continue
        if c == "!" and nxt == "=":
            found.append((i, i + 2, "==", "ne_to_eq"))
            i += 2
            continue
        if c == "!":
            if prev != "#" and not IDENT.match(prev):
                found.append((i, i + 1, "", "not_removed"))
            i += 1
            continue
        if c == "<":
            if nxt == "=":
                if ws_left and ws_right2:
                    found.append((i, i + 2, "<", "le_to_lt"))
                i += 2
            elif nxt == "<":
                i += 3 if src.startswith("<<=", i) else 2
            elif nxt == "-":
                i += 2
            else:
                if ws_left and ws_right:
                    found.append((i, i + 1, ">=", "lt_to_ge"))
                i += 1
            continue
        if c == ">":
            if nxt == "=":
                if ws_left and ws_right2:
                    found.append((i, i + 2, ">", "ge_to_gt"))
                i += 2
            elif nxt == ">":
                i += 3 if src.startswith(">>=", i) else 2
            else:
                if ws_left and ws_right:
                    found.append((i, i + 1, "<=", "gt_to_le"))
                i += 1
            continue
        if c == "&" and nxt == "&":
            if (IDENT.match(prev) or prev in ")]?") and _word_before(src, i) not in KEYWORDS:
                found.append((i, i + 2, "||", "and_to_or"))
            i += 2
            continue
        if c == "|" and nxt == "|":
            if (IDENT.match(prev) or prev in ")]?") and _word_before(src, i) not in KEYWORDS:
                found.append((i, i + 2, "&&", "or_to_and"))
            i += 2
            continue
        i += 1
    return found


def cmd_enumerate(a: argparse.Namespace) -> int:
    out = []
    per_file = {}
    for name in a.files:
        bare_file(name)
        src = (SRC / name).read_text(encoding="utf-8")
        lines = src.splitlines()
        per_file[name] = {}
        for start, end, repl, kind in scan(src):
            line = src.count("\n", 0, start) + 1
            col = start - (src.rfind("\n", 0, start) + 1) + 1
            per_file[name][kind] = per_file[name].get(kind, 0) + 1
            out.append(
                {
                    "id": f"{name}:{line}:{col}:{kind}",
                    "file": name,
                    "line": line,
                    "col": col,
                    "kind": kind,
                    "orig": src[start:end],
                    "repl": repl,
                    "text": lines[line - 1].strip(),
                }
            )
    path = Path(a.out) if a.out else Path("mutants.json")
    outside_root(path, "the mutants list")
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)} mutants in {len(a.files)} files, written to {path}")
    for name in per_file:
        print(f"  {name}: {sum(per_file[name].values())} " + "  ".join(f"{k}={per_file[name][k]}" for k in sorted(per_file[name])))
    return 0


# ----------------------------------------------------------------------------------------------
# what the tool refuses, and the copy
# ----------------------------------------------------------------------------------------------
def check_scratch(S: Path) -> Path:
    """The scratch, resolved: outside the checkout, or refused."""
    return outside_root(S, "the scratch")


def model_hash() -> str:
    """sha256 of `rust/model` of the checkout: each path and its bytes."""
    h = hashlib.sha256()
    for p in sorted(MODEL.rglob("*")):
        if p.is_file() and "target" not in p.relative_to(MODEL).parts:
            h.update(str(p.relative_to(MODEL)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def base_of() -> dict:
    """The tree the copy is of: the head commit, whether `rust/model` differs from it, and its hash."""
    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=60).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""
    return {
        "commit": git("rev-parse", "HEAD") or "unknown",
        "model_dirty": bool(git("status", "--porcelain", "--", "rust/model")),
        "model_sha256": model_hash(),
    }


def prepare_sources(S: Path) -> dict:
    """The copy of `rust/` in `S/rust-src`, made once for one tree. `S/base.json` keeps the tree
    (the head commit and the hash of `rust/model`); a copy of another `rust/model` than the
    checkout's is refused (the head may have moved: a commit of anything else does not change the
    model the copy is of), and so is a copy that says of which tree it is not."""
    base = base_of()
    mark = S / "base.json"
    src_dir = S / "rust-src"
    if mark.exists():
        kept = json.loads(mark.read_text(encoding="utf-8"))
        if kept.get("model_sha256") != base["model_sha256"]:
            raise Refused(f"{src_dir} is a copy of {kept} and the checkout is {base}: use another scratch, or remove base.json, rust-src and the w* directories to take a new copy")
        return kept
    if src_dir.exists():
        raise Refused(f"{src_dir} is there without base.json: it is not known of which tree it is a copy; use another scratch")
    shutil.copytree(RUST, src_dir, ignore=shutil.ignore_patterns("target"))
    t = src_dir / "model" / "tests" / "stories.rs"
    text = t.read_text(encoding="utf-8")
    if text.count(ANCHOR) != 1:
        raise Refused("tests/stories.rs: the anchor of the story filter is not there exactly once")
    t.write_text(text.replace(ANCHOR, FILTER + ANCHOR), encoding="utf-8")
    mark.write_text(json.dumps(base, indent=1) + "\n", encoding="utf-8")
    return base


def load_mutants(a: argparse.Namespace) -> tuple[list[dict], dict]:
    """The mutants of the list and the pristine text of their files. Every file is a bare name of
    a file of `rust/model/src` (a mutant is written to the copy by that name alone), every id is a
    bare name (it names a directory of a run), and every site still holds what the list says."""
    mpath = a.mutants or a.scratch / "mutants.json"
    mutants = json.loads(Path(mpath).read_text(encoding="utf-8"))
    files = {bare_file(m["file"]): (SRC / m["file"]).read_text(encoding="utf-8") for m in mutants}
    for m in mutants:
        if not isinstance(m["id"], str) or not BARE_NAME.match(m["id"]):
            raise Refused(f"mutant id {m['id']!r} is not a bare name")
        if m["line"] < 1 or m["col"] < 1:
            raise Refused(f"{m['id']}: line and column count from 1")
        span(files[m["file"]], m)
    return mutants, files


# ----------------------------------------------------------------------------------------------
# run: the story replay on every mutant
# ----------------------------------------------------------------------------------------------
def read_jsonl(path: Path) -> list[dict]:
    """The rows of a results file; a last line that a stopped process left unfinished is not read."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = []
    for k, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            if k != len(lines) - 1:
                raise
            # the last line, a process that was stopped left unfinished: no verdict is read in it
    return rows


def cargo_env(w: Path, jobs: int) -> dict:
    return dict(
        os.environ,
        CARGO_TARGET_DIR=str(w / "target"),
        CARGO_TERM_COLOR="never",
        CARGO_BUILD_JOBS=str(jobs),
        CARGO_PROFILE_TEST_DEBUG="0",
    )


def build(cwd: Path, env: dict, args: list[str], package: str = PACKAGE):
    """cargo in `cwd`: (return code, {target: executable} of what it built and that runs, the last error or '')."""
    p = subprocess.run(
        ["cargo", *args, "-p", package, "--message-format=json"],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=BUILD_TIMEOUT,
    )
    exes, err = {}, ""
    for line in p.stdout.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("reason") == "compiler-artifact" and m.get("executable"):
            exes[m["target"]["name"]] = m["executable"]
        if m.get("reason") == "compiler-message" and m["message"].get("level") == "error" and not err:
            err = m["message"].get("rendered") or m["message"].get("message") or ""
    # no message of the compiler (the compiler was killed, or cargo itself gave up): its last lines
    return p.returncode, exes, err or "\n".join(p.stderr.splitlines()[-15:])


def run_test(exe: str, env: dict, timeout: int, story: str | None = None, journal: bool = False) -> dict:
    """The story replay run alone: outcome, the stories its assertion names (`failing`: a step
    that went otherwise; `standins`: a stand-in the journal of `tests/fallbacks.json` does not
    keep; `steps`: those of `failing` a step of which went otherwise), seconds and detail.
    `killed` only where the harness judged the test FAILED and the assertion names a story, in
    a line of either kind (more stand-ins than the journal keeps, or fewer); `no-story` where it
    judged it FAILED and none is named (the test panicked); `no-end` where the process ended
    without a verdict; `timeout`. The journal the test prints is read too: `counts` is {story:
    [what it passed through, what the journal keeps]} as the assertion names them, and `lines`
    {story: [[kind, call, what], ...]}, the same stand-in asked for again being one line, as the
    test counts it. A pass swallows what the test printed, so `journal` (the unmutated model)
    runs with `--nocapture`; a mutant runs as it always did: its output is captured, and the
    harness prints it with its failure."""
    e = dict(env)
    if story:
        e["SPECTE_MUTANT_STORY"] = story
    else:
        e.pop("SPECTE_MUTANT_STORY", None)
    t0 = time.time()
    rec = {"failing": [], "standins": [], "steps": [], "counts": {}, "lines": {}, "detail": ""}
    try:
        p = subprocess.run([exe, "--test-threads=1", *(["--nocapture"] if journal else [])], capture_output=True, text=True, timeout=timeout, env=e)
    except subprocess.TimeoutExpired:
        return dict(rec, outcome="timeout", seconds=time.time() - t0)
    out = p.stdout + p.stderr
    rec["seconds"] = time.time() - t0
    for m in JOURNAL_LINE.finditer(out):
        line = [m.group(3), m.group(4), m.group(5)]
        story = rec["lines"].setdefault(m.group(1), [])
        if line not in story:
            story.append(line)
    verdicts = verdicts_of(out)
    passed = [m for m in RESULT_LINE.finditer(out) if m.group(1) == "ok" and int(m.group(2)) > 0]
    if p.returncode == 0 and passed and not [v for v in verdicts.values() if v == "FAILED"]:
        return dict(rec, outcome="alive")
    if "panicked at" in out:
        rec["detail"] = " ".join(out[out.find("panicked at"):].split())[:300]
    if not any(v == "FAILED" for v in verdicts.values()):
        return dict(rec, outcome="no-end")
    failing = sorted({m.group(1) for m in FAIL_LINE.finditer(out)})
    standins = sorted({m.group(1) for m in STANDIN_LINE.finditer(out)})
    for pattern in (STANDIN_MORE, STANDIN_FEWER):
        rec["counts"].update({m.group(1): [int(m.group(2)), int(m.group(3))] for m in pattern.finditer(out)})
    if not failing and not standins:
        return dict(rec, outcome="no-story")
    return dict(rec, outcome="killed", failing=failing + [s for s in standins if s not in failing], standins=standins, steps=failing)


def first_not_alive(exe: str, env: dict, stories: list[str], timeout: int, most: int = 3) -> list[str]:
    """The first stories (at most `most`) that do not pass alone: the story filter of the scratch copy."""
    bad = []
    for sid in stories:
        got = run_test(exe, env, timeout, story=sid)
        if got["outcome"] != "alive":
            bad.append(sid + ("" if got["outcome"] == "killed" else f" ({got['outcome']})"))
            if len(bad) >= most:
                break
    return bad


def span(src: str, m: dict) -> tuple[int, int]:
    """The mutated characters: found from line and column and checked against the listed text."""
    start = sum(len(line) for line in src.splitlines(keepends=True)[: m["line"] - 1]) + m["col"] - 1
    end = start + len(m["orig"])
    if src[start:end] != m["orig"]:
        raise Refused(f"{m['id']}: {m['file']} no longer holds {m['orig']!r} at this line and column")
    return start, end


def apply_mutant(w: Path, files: dict, m: dict | None) -> None:
    for f, text in files.items():
        (w / "rust" / "model" / "src" / f).write_text(text, encoding="utf-8")
    if m is None:
        return
    s = files[m["file"]]
    start, end = span(s, m)
    p = w / "rust" / "model" / "src" / m["file"]
    p.write_text(s[:start] + m["repl"] + s[end:], encoding="utf-8")


def worker_dir(scratch: Path, idx: int, keep: bool) -> Path:
    w = scratch / f"w{idx}"
    if keep and (w / "rust" / "Cargo.toml").is_file() and (w / "target").is_dir():
        return w  # a resumed run reuses the warm build directory; only the mutated files are rewritten
    shutil.rmtree(w, ignore_errors=True)
    w.mkdir(parents=True)
    shutil.copytree(scratch / "rust-src", w / "rust")
    return w


def story_ids(rust_src: Path) -> list[str]:
    spec = json.loads((rust_src / "model" / "spec.json").read_text(encoding="utf-8"))
    return [s["id"] for s in spec["stories"]]


def is_control(ident: str) -> bool:
    """The id of a row of the controls (`control`, `control:w0:end`); a mutant of a file whose
    name begins with `control` is not one."""
    return ident == CONTROL or ident.startswith(CONTROL + ":")


def judged_rows(S: Path) -> list[dict]:
    """The rows of a results file that are mutants (the rows of the controls are not), the last
    row of each: a mutant taken again has the last word."""
    last: dict[str, dict] = {}
    for r in read_jsonl(S):
        if not is_control(r["id"]):
            last[r["id"]] = r
    return list(last.values())


def stopped_workers(path: Path) -> int:
    """The rows of the controls of a worker that stopped (they are not rows of mutants)."""
    return sum(1 for r in read_jsonl(path) if is_control(r["id"]) and r.get("outcome") == "abort")


def control_rows(path: Path) -> list[dict]:
    """The rows of the controls of a results file, as the report keeps them."""
    return [{k: r.get(k) for k in ("id", "outcome", "ran", "total")} for r in read_jsonl(path) if is_control(r["id"])]


def cmd_run(a: argparse.Namespace) -> int:
    S = check_scratch(a.scratch)
    S.mkdir(parents=True, exist_ok=True)
    base = prepare_sources(S)
    mutants, files = load_mutants(a)
    done = {r["id"] for r in judged_rows(S / "results.jsonl") if r["outcome"] not in a.again}
    todo = [m for m in mutants if m["id"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    queue = list(todo)
    stories = story_ids(S / "rust-src")
    lock = threading.Lock()
    stops = []
    out = open(S / "results.jsonl", "a", encoding="utf-8")

    def record(rec: dict) -> None:
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            print(f"[{time.strftime('%H:%M:%S')}] {rec['id']} {rec['outcome']} {rec.get('failing', [])[:3]}", flush=True)

    def stop(idx: int, when: str, rec: dict) -> None:
        stops.append(idx)
        record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": f"the unmutated model was not alive {when} in this worker: {rec['outcome']}"})

    def work(idx: int) -> None:
        w = worker_dir(S, idx, keep=False)
        env = cargo_env(w, a.build_jobs)

        def judge(m: dict | None) -> dict:
            apply_mutant(w, files, m)
            t0 = time.time()
            rec = {"id": CONTROL if m is None else m["id"], "file": "" if m is None else m["file"], "line": 0 if m is None else m["line"],
                   "col": 0 if m is None else m["col"], "kind": "" if m is None else m["kind"], "base": base["model_sha256"]}
            try:
                rc, exes, err = build(w / "rust", env, ["test", "--test", STORIES, "--no-run"])
            except subprocess.TimeoutExpired:
                rc, exes, err = 1, {}, "build timeout"
            rec["build_s"] = round(time.time() - t0, 1)
            if rc != 0 or STORIES not in exes:
                rec.update(outcome=build_class(err), detail=build_detail(err))
                return rec
            got = run_test(exes[STORIES], env, a.test_timeout, journal=m is None)
            rec["run_s"] = round(got["seconds"], 2)
            if got["outcome"] in ("timeout", "no-story", "no-end"):
                # a hang, a panic, a run without an end: name the first stories that do not pass alone
                rec["first_not_alive"] = first_not_alive(exes[STORIES], env, stories, a.story_timeout)
            rec.update(outcome=got["outcome"], failing=got["failing"], standins=got["standins"], steps=got["steps"], detail=got["detail"])
            if got["standins"]:
                # what each story named passed through on the mutant, and the counts the assertion gave
                rec["through"] = {s: {"counts": got["counts"].get(s), "lines": got["lines"].get(s, [])} for s in got["standins"]}
            if m is None and got["outcome"] == "alive":
                rec["journal"] = got["lines"]  # the stand-ins of the unmutated model, by story
            return rec

        rec = judge(None)
        record(rec)
        if rec["outcome"] != "alive":
            stop(idx, "at the start", rec)
            return
        while True:
            with lock:
                if not queue:
                    break
                m = queue.pop(0)
            record(judge(m))
        rec = judge(None)
        rec["id"] = f"{CONTROL}:w{idx}:end"
        record(rec)
        if rec["outcome"] != "alive":
            stop(idx, "at the end", rec)

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, range(a.jobs)))
    out.close()
    if stops:
        print(f"{len(stops)} worker(s) stopped; the mutants they judged before keep their verdict, those they did not reach have no row, and a second call takes those", file=sys.stderr)
        return 1
    return judged_or_not(judged_rows(S / "results.jsonl"), a.again, "no mutant was judged")


# ----------------------------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------------------------
def gate_ids(paths: list[Path]) -> set[str]:
    ids: set[str] = set()
    for p in paths:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        ids |= {s["id"] for s in d["stories"]}
    return ids


def classify(recs: list[dict], gate: set[str]) -> None:
    """The class of each row from its outcome. Rows of the tool as it was (no `col`, a build
    timeout filed as `unviable`, a kill that names no story) are classed by what they hold."""
    for r in recs:
        o = r["outcome"]
        if o == "alive":
            r["class"] = "alive"
        elif o in ("timeout", "no-end", "no-story", "build-timeout"):
            r["class"] = o
        elif o == "unviable":
            r["class"] = "build-timeout" if "build timeout" in r.get("detail", "") else "unviable"
        else:
            named = r.get("failing", [])
            r["class"] = "killed-gate" if set(named) & gate else "killed-other" if named else "no-story"


def mutants_path(a: argparse.Namespace) -> Path:
    return Path(a.mutants or a.scratch / "mutants.json")


def record_stopped(*paths: Path) -> int:
    """1 when a record the report read holds a row of a worker that stopped: it is not complete."""
    n = sum(stopped_workers(p) for p in paths)
    if n:
        print(f"{n} row(s) of a worker that stopped in {', '.join(p.name for p in paths)}: the record is not complete", file=sys.stderr)
        return 1
    return 0


# ----------------------------------------------------------------------------------------------
# the kills that went through a stand-in
# ----------------------------------------------------------------------------------------------
def unmutated_journal(S: Path) -> dict:
    """The stand-ins of the unmutated model by story, as the first control of the story run that
    printed them keeps them: {} where none did (a record made before the tool kept the journal)."""
    return next((r["journal"] for r in read_jsonl(S / "results.jsonl") if is_control(r["id"]) and r.get("journal")), {})


def standin_name(line) -> str:
    """A stand-in as the journal names it: its kind, the call of the wallet, what was asked for."""
    kind, asked, what = (list(line) + ["", "", ""])[:3]
    return " ".join(x for x in (kind, asked, " ".join(str(what).split())[:60]) if x)


def standin_kills(recs: list[dict], journal: dict | None = None, mutants: dict | None = None) -> list[dict]:
    """One row per mutant the stories killed through a stand-in, in the order of the files: the
    class, every story the assertion named (`failing`), those a step of which went otherwise
    (`steps`), those that passed through a number of stand-ins the journal does not keep
    (`standins`), and `alone`: no step of any story went otherwise, the stand-in killed it. Per
    story of `standins`, `through`: what it passed through and what the journal keeps (the two
    numbers of the assertion), and against the unmutated model the stand-ins `added` and `gone`,
    which are None unless the record keeps both the lines and the journal."""
    rows = []
    for r in recs:
        if not r.get("standins"):
            continue
        m = (mutants or {}).get(r["id"], {})
        standins = list(r["standins"])
        steps = r.get("steps", [s for s in r.get("failing", []) if s not in standins])
        through = {}
        for s in standins:
            t = (r.get("through") or {}).get(s) or {}
            lines, base = t.get("lines"), (journal.get(s, []) if journal else None)
            both = lines is not None and base is not None
            through[s] = {
                "went_through": (t.get("counts") or [None, None])[0],
                "keeps": (t.get("counts") or [None, None])[1],
                "added": [l for l in lines if l not in base] if both else None,
                "gone": [l for l in base if l not in lines] if both else None,
            }
        rows.append({"id": r["id"], "file": r.get("file", ""), "line": r.get("line", 0), "col": r.get("col"), "kind": r.get("kind", ""),
                      "orig": m.get("orig"), "repl": m.get("repl"), "text": m.get("text"), "function": function_of(r.get("file", ""), r.get("line", 0)),
                      "class": r.get("class", ""), "failing": r.get("failing") or [], "steps": steps, "standins": standins,
                     "alone": not steps, "through": through})
    return sorted(rows, key=lambda r: (r["file"], r["line"], r["col"] or 0, r["kind"]))


def standin_by_story(rows: list[dict]) -> dict:
    """The rows by the story that names the stand-in, the most kills first: `kills` through it;
    `no_step` of them name no step of a story; `alone` of them name it and nothing else; by
    class; `passed_through`: {what it passed through / what the journal keeps: kills}; `added`
    and `gone`: {the stand-in: kills}, where the record keeps them."""
    table: dict = {}
    for r in rows:
        for s in r["standins"]:
            d = table.setdefault(s, {"kills": 0, "no_step": 0, "alone": 0, "killed-gate": 0, "killed-other": 0,
                                     "passed_through": {}, "added": {}, "gone": {}})
            d["kills"] += 1
            d["no_step"] += int(r["alone"])
            d["alone"] += int(r["failing"] == [s])
            if r["class"] in d:
                d[r["class"]] += 1
            t = r["through"][s]
            if t["went_through"] is not None:
                key = f"{t['went_through']}/{t['keeps']}"
                d["passed_through"][key] = d["passed_through"].get(key, 0) + 1
            for key, lines in (("added", t["added"]), ("gone", t["gone"])):
                for l in lines or []:
                    d[key][standin_name(l)] = d[key].get(standin_name(l), 0) + 1
    return dict(sorted(table.items(), key=lambda kv: (-kv[1]["kills"], -kv[1]["alone"], kv[0])))


def standin_line(rows: list[dict]) -> str:
    """One line on the kills that went through a stand-in: how many, how many name no step of a
    story, how many stories they name."""
    return (f"kills through a stand-in: {len(rows)}; no step of a story otherwise: {sum(r['alone'] for r in rows)}; "
            f"stories named: {len({s for r in rows for s in r['standins']})}")


def standins_of(record: dict) -> dict:
    """What a record keeps of the kills that went through a stand-in: `rows` (one row per kill in
    a record written since the rows are kept; those of `by_class`, their lists cut at six, in a
    `report` as it was; none in an `oreport` as it was, which keeps the count alone), the `count`
    it gives, and the mutants killed under the stories by class. A record of another kind, which
    keeps no count of them, is refused (ValueError)."""
    if not any(k in record for k in ("kills_through_a_stand_in", "by_class", "story_kills_through_a_stand_in")):
        raise ValueError("no count of the kills through a stand-in in it: not a record of `report` or `oreport`")
    classes = record.get("classes") or (record.get("mutants") or {}).get("under_the_stories") or {}
    killed = {c: classes.get(c, 0) for c in KILLED}
    rows = record.get("kills_through_a_stand_in")
    keeps = "one row per kill"
    if not isinstance(rows, list):
        keeps = "the rows of `by_class`, their lists cut at six" if isinstance(record.get("by_class"), dict) else "none: the count alone"
        rows = []
        for c in KILLED:
            for r in ((record.get("by_class") or {}).get(c) or []):
                if r.get("standins"):
                    rows.append({**r, "class": c, "steps": [s for s in r.get("failing") or [] if s not in r["standins"]],
                                 "through": {s: {"went_through": None, "keeps": None, "added": None, "gone": None} for s in r["standins"]}})
    for r in rows:
        r["alone"] = not r["steps"]
    return {"killed": killed, "killed_total": sum(killed.values()), "keeps": keeps, "rows": rows,
            "count": record.get("story_kills_through_a_stand_in") if keeps.startswith("none") else len(rows), "by_story": standin_by_story(rows)}


def killed_without_a_row(record: dict, mutants: list[dict]) -> list[dict]:
    """The mutants of the list of which the record keeps no row: everything enumerated, less every
    row it keeps (under the stories, through a stand-in, or under every test) and its unviable.
    In an `oreport` as it was, which keeps the count alone, they are the mutants of which the
    stories gave no verdict that kept a row: the killed under the stories, and a timeout, a no-end
    or a build timeout where the record has any."""
    kept = {r["id"] for r in record.get("rows") or []} | {u["id"] for u in record.get("unviable") or []}
    kept |= {r["id"] for rows in (record.get("by_class") or {}).values() for r in rows or []}
    kept |= {r["id"] for r in record.get("kills_through_a_stand_in") or []}
    return [m for m in mutants if m["id"] not in kept]


def _tally(items: list, key) -> str:
    """`key(item) count` for each item, the most first."""
    n: dict = {}
    for it in items:
        n[key(it)] = n.get(key(it), 0) + 1
    return ", ".join(f"`{k}` {v}" for k, v in sorted(n.items(), key=lambda kv: (-kv[1], kv[0])))


def standin_markdown(name: str, got: dict, unnamed: list[dict] | None = None) -> str:
    """The table by story of the kills that went through a stand-in, from what one record keeps,
    with the line that says what the record keeps."""
    killed = ", ".join(f"{c} {n}" for c, n in got["killed"].items() if n)
    out = [f"Read from `{name}` by `tools/research/mutate_model.py standins`: {got['killed_total']} mutants killed under the stories ({killed}); "
           f"through a stand-in: {got['count']}; rows of them the record keeps: {len(got['rows'])} ({got['keeps']}).", "",
           "| story | kills through it | no step of a story otherwise | it alone | gate, other | passed through / the journal keeps | the stand-ins the kills added | the stand-ins the kills lost |",
           "|---|---|---|---|---|---|---|---|"]

    def counts(d: dict) -> str:
        return ", ".join(f"`{k.replace('|', chr(92) + '|')}` ×{v}" for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0])))

    for story, d in got["by_story"].items():
        out.append(f"| `{story.replace('|', chr(92) + '|')}` | {d['kills']} | {d['no_step']} | {d['alone']} | {d['killed-gate']}, {d['killed-other']} | "
                   f"{counts(d['passed_through'])} | {counts(d['added'])} | {counts(d['gone'])} |")
    if unnamed is not None:
        more = ([f"Of the mutants of the list given with `--mutants`, {len(unnamed)} have no row in the record: "
                 + _tally(unnamed, lambda m: m["file"]) + "; by function: " + _tally(unnamed, lambda m: function_of(m["file"], m["line"])) + "."]
                if unnamed else ["Of the mutants of the list given with `--mutants`, none is without a row in the record."])
        out += ["", *more]
    return "\n".join(out)


def cmd_standins(a: argparse.Namespace) -> int:
    """The table by story of the kills that went through a stand-in, one section per record the
    reports wrote; nothing is written inside the checkout."""
    if a.unnamed and (a.mutants is None or len(a.record) != 1):
        print("standins: --unnamed takes --mutants and one record", file=sys.stderr)
        return 2
    out = outside_root(a.out, "--out") if a.out else None
    unnamed = outside_root(a.unnamed, "--unnamed") if a.unnamed else None
    mutants = json.loads(Path(a.mutants).read_text(encoding="utf-8")) if a.mutants else None
    kept, records = [], []
    for p in a.record:
        r = json.loads(Path(p).read_text(encoding="utf-8"))
        try:
            kept.append(standins_of(r))
        except ValueError as e:
            print(f"standins: {Path(p).name}: {e}", file=sys.stderr)
            return 2
        records.append(r)
    text = "\n\n".join(standin_markdown(Path(p).name, got, killed_without_a_row(r, mutants) if mutants is not None else None)
                       for p, got, r in zip(a.record, kept, records)) + "\n"
    if unnamed:
        unnamed.write_text(json.dumps(killed_without_a_row(records[0], mutants), indent=1) + "\n", encoding="utf-8")
    if out:
        out.write_text(text, encoding="utf-8")
        print(f"written {out}")
    else:
        print(text, end="")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    S = a.scratch
    recs = judged_rows(S / "results.jsonl")
    if not recs:
        print(f"no record: {S / 'results.jsonl'} holds no mutant", file=sys.stderr)
        return 1
    gate = gate_ids(a.gate_stories)
    classify(recs, gate)
    mutants = {m["id"]: m for m in json.loads(mutants_path(a).read_text(encoding="utf-8"))}
    counts: dict = {}
    for r in recs:
        for key in ("all", r["file"], r["kind"], r["file"] + " " + r["kind"]):
            counts.setdefault(key, {})
            counts[key][r["class"]] = counts[key].get(r["class"], 0) + 1
    total = {c: sum(1 for r in recs if r["class"] == c) for c in CLASSES}
    print(f"{len(recs)} mutants judged; gate stories: {len(gate)}")
    print("  " + "  ".join(f"{c}={total[c]}" for c in CLASSES))
    for key in sorted(counts):
        print(f"  {key}: " + "  ".join(f"{c}={counts[key][c]}" for c in CLASSES if counts[key].get(c)))
    kills: dict = {}
    for r in recs:
        if r["class"] in ("killed-gate", "killed-other"):
            for s in r.get("failing", []):
                kills[s] = kills.get(s, 0) + 1
    alone = {}
    for r in recs:
        if r["class"] in ("killed-gate", "killed-other") and len(r.get("failing", [])) == 1:
            alone[r["failing"][0]] = alone.get(r["failing"][0], 0) + 1
    idle = sorted(s for s in gate if s not in kills)
    print(f"  gate stories that fail on no mutant: {len(idle)}")
    top = sorted(kills.items(), key=lambda kv: -kv[1])[:5]
    print("  most failing stories: " + ", ".join(f"{s}={k}" for s, k in top))
    sk = standin_kills(recs, unmutated_journal(S), mutants)
    print("  " + standin_line(sk))
    judged = {r["id"] for r in recs}
    if [i for i in mutants if i not in judged]:
        print(f"  {sum(1 for i in mutants if i not in judged)} mutant(s) of the list have no verdict here: {len(recs)} of {len(mutants)} do", file=sys.stderr)
    if a.json:
        a.json = outside_root(a.json, "--json")
        viable = len(recs) - total["unviable"] - total["build-timeout"]
        build_s = [r["build_s"] for r in recs if "build_s" in r]
        run_s = [r["run_s"] for r in recs if "run_s" in r]
        sources = {f: (SRC / f).read_text(encoding="utf-8").splitlines() for f in {r["file"] for r in recs}}

        def function_of(file: str, line: int) -> str:
            """the nearest `fn` above the line (by name only: two impls of one name are counted together)."""
            for k in range(min(line, len(sources[file])) - 1, -1, -1):
                m = re.search(r"\bfn (\w+)", sources[file][k])
                if m:
                    return m.group(1)
            return "(none)"

        per_function: dict = {}
        for r in recs:
            d = per_function.setdefault(function_of(r["file"], r["line"]), {})
            d[r["class"]] = d.get(r["class"], 0) + 1
        bands: dict = {}
        for r in recs:
            if r["class"] == "alive":
                b = bands.setdefault(r["file"], {})
                band = f"{(r['line'] - 1) // 200 * 200}-{(r['line'] - 1) // 200 * 200 + 199}"
                b[band] = b.get(band, 0) + 1
        bases = sorted({r.get("base", "") for r in recs})
        summary = {
            "base": json.loads((S / "base.json").read_text(encoding="utf-8")) if (S / "base.json").exists() else None,
            "bases_of_the_rows": [b for b in bases if b],
            "mutants_judged": len(recs),
            "gate_stories": len(gate),
            "classes": total,
            "mutation_score": {
                "gate_stories": round(total["killed-gate"] / max(1, viable), 4),
                "all_stories": round(sum(total[c] for c in KILLED) / max(1, viable), 4),
            },
            "per_function": dict(sorted(per_function.items(), key=lambda kv: (-kv[1].get("alive", 0), kv[0]))),
            "alive_by_band_of_200_lines": bands,
            "seconds": {
                "build_sum": round(sum(build_s), 1),
                "build_median": sorted(build_s)[len(build_s) // 2] if build_s else None,
                "run_sum": round(sum(run_s), 1),
                "run_median": sorted(run_s)[len(run_s) // 2] if run_s else None,
            },
            "counts": counts,
            "story_kills": dict(sorted(kills.items(), key=lambda kv: (-kv[1], kv[0]))),
            "kills_that_name_a_stand_in": sorted(r["id"] for r in recs if r.get("standins")),
            "kills_through_a_stand_in": sk,
            "kills_through_a_stand_in_by_story": standin_by_story(sk),
            "the_journal_of_the_unmutated_model": unmutated_journal(S),
            "gate_stories_killing_no_mutant": idle,
            "stories_the_only_killer": dict(sorted(alone.items(), key=lambda kv: (-kv[1], kv[0]))),
            "by_class": {
                c: [
                    {"id": r["id"], "file": r["file"], "line": r["line"], "kind": r["kind"],
                     "text": mutants.get(r["id"], {}).get("text"), "failing": r.get("failing", [])[:6], "standins": r.get("standins", [])[:6],
                     "first_not_alive": r.get("first_not_alive", [])[:3], "detail": " ".join(str(r.get("detail", "")).split())[:200]}
                    for r in sorted(recs, key=lambda r: (r["file"], r["line"], r.get("col", 0), r["kind"])) if r["class"] == c
                ]
                for c in CLASSES
            },
        }
        Path(a.json).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        print(f"written {a.json}")
    return record_stopped(S / "results.jsonl")


# ----------------------------------------------------------------------------------------------
# others: every other test of the crate on the mutants the stories leave
# ----------------------------------------------------------------------------------------------
def test_targets(rust_src: Path) -> list[str]:
    """The integration tests of the crate beside the stories, by target name."""
    return sorted(p.stem for p in (rust_src / "model" / "tests").glob("*.rs") if p.stem != STORIES)


def verdicts_of(out: str) -> dict[str, str]:
    """{test: verdict} as the harness printed them, read between `running` and its summary: the
    failures it prints again after the summary are no second verdict. Under `--nocapture` what the
    test printed is glued to the line that names it, and the verdict stands on a line of its own
    after that: it is read as the verdict of the test named before it."""
    res: dict[str, str] = {}
    named = ""
    in_run = False
    for line in out.splitlines():
        if in_run:
            m = TEST_LINE.match(line)
            if m:
                res[m.group(1)] = m.group(2)
                named = ""
                continue
            if line.startswith("test result:") or line.startswith("failures:"):
                in_run = False
            elif line.startswith("test ") and " ... " in line:
                named = line.split(" ... ", 1)[0][len("test "):]
            elif named and ALONE_LINE.match(line):
                res[named] = ALONE_LINE.match(line).group(1)
                named = ""
        elif RUNNING_LINE.match(line):
            in_run = True
    return res


def list_tests(exe: str, env: dict) -> list[str]:
    try:
        p = subprocess.run([exe, "--list"], capture_output=True, text=True, timeout=LIST_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return []
    return LIST_LINE.findall(p.stdout)


def run_binary(exe: str, env: dict, args: list[str], timeout: int) -> tuple[int | str, str]:
    """(return code, or `timeout`; the output) of one run of a test executable."""
    try:
        p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    return p.returncode, p.stdout + p.stderr


def alone_verdict(exe: str, env: dict, name: str, timeout: int) -> str:
    """What became of one test run alone: ok, FAILED, ignored, timeout, or no-end (a run that never was)."""
    rc, out = run_binary(exe, env, ["--exact", name, "--test-threads=1"], timeout)
    if rc == "timeout":
        return "timeout"
    return verdicts_of(out).get(name) or "no-end"


def judge_binary(exe: str, env: dict, timeout: int, alone: int) -> dict:
    """One test executable on one tree: every test and what became of it. A test the first run
    left without a verdict (the run hung, or died) is run alone to say which it is."""
    names = list_tests(exe, env)
    rc, out = run_binary(exe, env, ["--test-threads=1"], timeout)
    got = verdicts_of(out)
    rec = {"rc": rc, "failed": [], "timed_out": [], "no_end": [], "ignored": 0, "ran": 0}
    for name in names:
        v = got.get(name) or alone_verdict(exe, env, name, alone)
        # a test that failed ran; one that hung, never was, or is ignored ended as no test
        rec["ran"] += int(v in ("ok", "FAILED"))
        if v == "FAILED":
            rec["failed"].append(name)
        elif v == "timeout":
            rec["timed_out"].append(name)
        elif v == "no-end":
            rec["no_end"].append(name)
        elif v == "ignored":
            rec["ignored"] += 1
        elif v != "ok":
            rec["no_end"].append(name)
    rec["total"] = len(names)
    return rec


def judge_doc(cwd: Path, env: dict, timeout: int) -> dict:
    """The doc tests of the crate, as `judge_binary` gives a test executable."""
    rc, out = run_cargo(cwd, env, ["test", "--doc", "--no-fail-fast"], timeout)
    got = verdicts_of(out)
    rec = {"rc": rc, "failed": [], "timed_out": [], "no_end": [], "ignored": 0, "ran": 0, "total": 0}
    for name, v in got.items():
        rec["ran"] += int(v in ("ok", "FAILED"))
        if v == "FAILED":
            rec["failed"].append(name)
        elif v == "ignored":
            rec["ignored"] += 1
        elif v != "ok":
            rec["no_end"].append(name)
    rec["total"] = rec["ran"] + rec["ignored"] + len(rec["timed_out"]) + len(rec["no_end"])
    if rc not in (0, "timeout") and not got:
        rec.update(build="failed", detail=first_line(out)[:200])
    elif rc == "timeout":
        rec["timed_out"].append("(the doc tests)")
    return rec


def run_cargo(cwd: Path, env: dict, args: list[str], timeout: int) -> tuple[int | str, str]:
    try:
        p = subprocess.run(["cargo", *args, "-p", PACKAGE], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    return p.returncode, p.stdout + p.stderr


def cmd_others(a: argparse.Namespace) -> int:
    S = check_scratch(a.scratch)
    S.mkdir(parents=True, exist_ok=True)
    base = prepare_sources(S)
    mutants, files = load_mutants(a)
    src_dir = S / "rust-src"
    recs = judged_rows(S / "results.jsonl")
    if not recs:
        print(f"no record of the stories: run `run` on {S} first", file=sys.stderr)
        return 1
    classify(recs, gate_ids(a.gate_stories))
    under_stories = {r["id"]: r["class"] for r in recs}
    targets = test_targets(src_dir)
    taken = {r["id"] for r in judged_rows(S / "oresults.jsonl") if r["outcome"] not in a.again}
    cands = [m for m in mutants if under_stories.get(m["id"]) in a.classes and m["id"] not in taken]
    if a.limit:
        cands = cands[: a.limit]
    queue = list(cands)
    print(f"{len(cands)} mutants to run against every other test of the crate ({', '.join(['lib', *targets, 'doc'])}); {len(targets) + 2} test runs each", flush=True)
    lock = threading.Lock()
    stops = []
    out = open(S / "oresults.jsonl", "a", encoding="utf-8")

    def record(rec: dict) -> None:
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            print(f"[{time.strftime('%H:%M:%S')}] {rec['id']} {rec['outcome']} first={rec.get('first')} hung={len(rec.get('timed_out', []))} never={len(rec.get('never_ran', []))}", flush=True)

    expected = None  # the tests the unmutated model has, counted by its first run in each worker

    def work(idx: int) -> None:
        nonlocal expected
        w = worker_dir(S, idx, keep=False)
        env = cargo_env(w, a.build_jobs)
        args = ["test", "--no-run", "--no-fail-fast", "--lib"] + [x for t in targets for x in ("--test", t)]

        def judge(m: dict | None) -> dict:
            apply_mutant(w, files, m)
            t0 = time.time()
            rec = {"id": CONTROL if m is None else m["id"], "file": "" if m is None else m["file"], "line": 0 if m is None else m["line"],
                   "col": 0 if m is None else m["col"], "kind": "" if m is None else m["kind"],
                   "orig": "" if m is None else m["orig"], "repl": "" if m is None else m["repl"],
                   "under_stories": "" if m is None else under_stories.get(m["id"]), "base": base["model_sha256"]}
            try:
                rc, exes, err = build(w / "rust", env, args)
            except subprocess.TimeoutExpired:
                rc, exes, err = 1, {}, "build timeout"
            rec["build_s"] = round(time.time() - t0, 1)
            if rc != 0 or "specte_model" not in exes or any(t not in exes for t in targets):
                rec.update(build="failed", outcome=build_class(err), detail=build_detail(err))
                return rec
            rec["build"] = "ok"
            binaries = {"lib": judge_binary(exes["specte_model"], env, a.test_timeout, a.alone_timeout)}
            binaries.update({t: judge_binary(exes[t], env, a.test_timeout, a.alone_timeout) for t in targets})
            binaries["doc"] = judge_doc(w / "rust", env, a.test_timeout)
            failed = [f"{t}::{n}" for t, b in binaries.items() for n in b["failed"]]
            hung = [f"{t}::{n}" for t, b in binaries.items() for n in b["timed_out"]]
            never = [f"{t}::{n}" for t, b in binaries.items() for n in b["no_end"]]
            # a run that ended without its verdict while every test passes alone: nothing was judged there
            never += [f"{t}::(the run ended with {b['rc']}, and no test is left without a verdict)" for t, b in binaries.items()
                      if b["rc"] != 0 and not (b["failed"] or b["timed_out"] or b["no_end"]) and b.get("build") != "failed"]
            doc_failed = binaries["doc"].get("build") == "failed"
            if expected is not None and sum(b["total"] for b in binaries.values()) != expected:
                # the list of the tests is not the unmutated model's: tests are missing from the run
                never.append(f"(the run lists {sum(b['total'] for b in binaries.values())} tests; the unmutated model has {expected})")
            rec.update(
                outcome="failed" if failed else "timeout" if hung else "no-end" if never or doc_failed else "alive",
                ran=sum(b["ran"] for b in binaries.values()),
                total=sum(b["total"] for b in binaries.values()),
                ignored=sum(b["ignored"] for b in binaries.values()),
                failed=failed, first=failed[0] if failed else None, timed_out=hung, never_ran=never,
                binaries={t: b["rc"] for t, b in binaries.items()},
                run_s=round(time.time() - t0 - rec["build_s"], 2),
            )
            if doc_failed:
                rec["detail"] = "the doc tests did not build: " + binaries["doc"]["detail"]
            return rec

        rec = judge(None)
        record(rec)
        if rec["outcome"] != "alive":
            stops.append(idx)
            record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": f"the unmutated model was not alive at the start in this worker: {rec['outcome']}"})
            return
        with lock:
            expected = expected or rec["total"]
        while True:
            with lock:
                if not queue:
                    break
                m = queue.pop(0)
            record(judge(m))
        rec = judge(None)
        rec["id"] = f"{CONTROL}:w{idx}:end"
        record(rec)
        if rec["outcome"] != "alive":
            stops.append(idx)
            record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": f"the unmutated model was not alive at the end in this worker: {rec['outcome']}"})

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, range(a.jobs)))
    out.close()
    if stops:
        print(f"{len(stops)} worker(s) stopped; the mutants they judged before keep their verdict, those they did not reach have no row, and a second call takes those", file=sys.stderr)
        return 1
    return judged_or_not(judged_rows(S / "oresults.jsonl"), a.again, "no mutant was run against the other tests")


def judged_or_not(rows: list[dict], again: list[str], empty: str) -> int:
    """0 when a mutant got a verdict, 1 when none did: a run where every build was killed or hung
    over its time says nothing, and is not a success."""
    if not rows:
        print(empty, file=sys.stderr)
        return 1
    silent = [r for r in rows if r["outcome"] in again]
    if len(silent) == len(rows):
        print(f"no mutant got a verdict ({', '.join(sorted({r['outcome'] for r in silent}))}); a second call takes them again", file=sys.stderr)
        return 1
    if silent:
        print(f"{len(silent)} mutant(s) got no verdict ({', '.join(sorted({r['outcome'] for r in silent}))}); a second call takes them again", file=sys.stderr)
    return 0


_sources: dict = {}


def function_of(file: str, line: int) -> str:
    """the nearest `fn` above the line (by name only: two impls of one name are counted together);
    a file is read once."""
    path = str(SRC / file)
    if path not in _sources:
        _sources[path] = (SRC / file).read_text(encoding="utf-8").splitlines()
    lines = _sources[path]
    for k in range(min(line, len(lines)) - 1, -1, -1):
        m = re.search(r"\bfn (\w+)", lines[k])
        if m:
            return m.group(1)
    return "(none)"


def cmd_oreport(a: argparse.Namespace) -> int:
    S = a.scratch
    orows = judged_rows(S / "oresults.jsonl")
    if not orows:
        print(f"no record: {S / 'oresults.jsonl'} holds no mutant", file=sys.stderr)
        return 1
    recs = judged_rows(S / "results.jsonl")
    classify(recs, gate_ids(a.gate_stories))
    story_class = {r["id"]: r["class"] for r in recs}
    mutants = {m["id"]: m for m in json.loads(mutants_path(a).read_text(encoding="utf-8"))}
    control = next((r for r in read_jsonl(S / "oresults.jsonl") if r["id"] == CONTROL), None)
    rows = []
    for r in sorted(orows, key=lambda r: (r["file"], r["line"], r["col"], r["kind"])):
        m = mutants.get(r["id"], {})
        rows.append(
            {
                "id": r["id"], "file": r["file"], "line": r["line"], "col": r["col"], "kind": r["kind"],
                "orig": r.get("orig") or m.get("orig"), "repl": r.get("repl") or m.get("repl"), "text": m.get("text"),
                "function": function_of(r["file"], r["line"]),
                "under_stories": r.get("under_stories") or story_class.get(r["id"]),
                "under_every_test": r["outcome"],
                "tests_ran": r.get("ran"), "tests_total": r.get("total"), "tests_ignored": r.get("ignored"),
                "first_fail": r.get("first"), "failed": r.get("failed", []), "timed_out": r.get("timed_out", []),
                "never_ran": r.get("never_ran", []), "binaries": r.get("binaries"), "detail": " ".join(str(r.get("detail", "")).split())[:200],
                "seconds": {"build": r.get("build_s"), "run": r.get("run_s")},
            }
        )

    def tally(keys) -> dict:
        out: dict = {}
        for r in rows:
            for key in keys(r):
                d = out.setdefault(key, {})
                d[r["under_every_test"]] = d.get(r["under_every_test"], 0) + 1
        return out

    total = {c: sum(1 for r in rows if r["under_every_test"] == c) for c in OTHER_CLASSES}
    by_file = tally(lambda r: [r["file"]])
    by_kind = tally(lambda r: [r["kind"]])
    by_function = tally(lambda r: [r["function"]])
    killing: dict = {}
    only: dict = {}
    for r in rows:
        for t in r["failed"]:
            killing[t] = killing.get(t, 0) + 1
        if len(r["failed"]) == 1:
            only[r["failed"][0]] = only.get(r["failed"][0], 0) + 1
    story_total = {c: sum(1 for r in recs if r["class"] == c) for c in CLASSES}
    print(f"{len(rows)} mutants run against every other test of the crate; alive under everything: {total['alive']}; a test fails on {total['failed']}")
    print("  " + "  ".join(f"{c}={total[c]}" for c in OTHER_CLASSES))
    print(f"  tests of the crate beside the stories: {rows[0]['tests_total']} per mutant ({rows[0]['tests_ignored']} ignored); the unmutated model ran them all: {(control or {}).get('outcome')}")
    for f in sorted(by_file):
        print(f"  {f}: " + "  ".join(f"{c}={by_file[f][c]}" for c in OTHER_CLASSES if by_file[f].get(c)))
    top = sorted(killing.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    print("  tests that fail on the most mutants: " + ", ".join(f"{t}={k}" for t, k in top))
    sk = standin_kills(recs, unmutated_journal(S), mutants)
    print("  " + standin_line(sk))
    if a.json:
        a.json = outside_root(a.json, "--json")
        summary = {
            "base": json.loads((S / "base.json").read_text(encoding="utf-8")) if (S / "base.json").exists() else None,
            "bases_of_the_rows": sorted({r.get("base", "") for r in orows if r.get("base")}),
            "controls": {"under_the_stories": control_rows(S / "results.jsonl"), "under_every_test": control_rows(S / "oresults.jsonl")},
            "unviable": [
                {"id": r["id"], "file": r["file"], "line": r["line"], "col": r.get("col"),
                 "orig": mutants.get(r["id"], {}).get("orig"), "repl": mutants.get(r["id"], {}).get("repl"),
                 "detail": " ".join(str(r.get("detail", "")).split())[:200]}
                for r in sorted(recs, key=lambda r: (r["file"], r["line"], r.get("col", 0), r["kind"])) if r["class"] == "unviable"
            ],
            "story_kills_through_a_stand_in": len(sk),
            "kills_through_a_stand_in": sk,
            "kills_through_a_stand_in_by_story": standin_by_story(sk),
            "the_journal_of_the_unmutated_model": unmutated_journal(S),
            "mutants_of_the_list_without_a_verdict_under_the_stories": len(mutants) - len(recs),
            "unmutated_model": {"start": (control or {}).get("outcome"), "ran": (control or {}).get("ran"), "total": (control or {}).get("total")},
            "tests_beside_the_stories": {"total": (control or {}).get("total"), "ignored": (control or {}).get("ignored"), "binaries": list((rows[0].get("binaries") or {}).keys())},
            "mutants": {"enumerated": len(mutants), "under_the_stories": story_total, "taken": len(rows), "taken_from": sorted({r["under_stories"] for r in rows})},
            "under_every_test": total,
            "counts_by_file": by_file,
            "counts_by_operator": by_kind,
            "counts_by_function": dict(sorted(by_function.items(), key=lambda kv: (-kv[1].get("alive", 0), kv[0]))),
            "tests_that_fail": dict(sorted(killing.items(), key=lambda kv: (-kv[1], kv[0]))),
            "tests_the_only_one_failing": dict(sorted(only.items(), key=lambda kv: (-kv[1], kv[0]))),
            "seconds": {"build_sum": round(sum(r.get("build_s") or 0 for r in orows), 1), "run_sum": round(sum(r.get("run_s") or 0 for r in orows), 1)},
            "rows": rows,
        }
        Path(a.json).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        print(f"written {a.json}")
    return record_stopped(S / "results.jsonl", S / "oresults.jsonl")


# ----------------------------------------------------------------------------------------------
# variants
# ----------------------------------------------------------------------------------------------
def robot_status(outdir: Path) -> dict:
    """{test name: (status, first failing message)} of a Robot run."""
    xml = outdir / "output.xml"
    if not xml.exists():
        return {}
    out = {}
    for t in ET.parse(xml).iter("test"):
        st = t.find("status")
        status = st.get("status") if st is not None else "?"
        msg = ""
        for kw in t.iter("kw"):
            ks = kw.find("status")
            if ks is not None and ks.get("status") == "FAIL":
                m = kw.find("msg")
                if m is not None and m.text:
                    msg = m.text
                break
        out[t.get("name")] = (status, " ".join(msg.split())[:200])
    return out


def start_loopback(loopback_bin: Path, base_port: int = 7100) -> tuple:
    """Serve `loopback_bin` behind rust/board/tools/loopback_console.py; return (console, url)."""
    if str(BOARD_TOOLS) not in sys.path:
        sys.path.append(str(BOARD_TOOLS))
    import loopback_shard

    with CONSOLE_LOCK:
        return loopback_shard.start_console(loopback_bin, loopback_shard.free_port(base_port), True, None)


def stop_loopback(console) -> None:
    """Stop a console started by `start_loopback`."""
    if str(BOARD_TOOLS) not in sys.path:
        sys.path.append(str(BOARD_TOOLS))
    import loopback_shard

    loopback_shard.stop_console(console)


def robot_run(outdir: Path, loopback_bin: Path, suite: Path, test: str, timeout: int) -> dict:
    """A Robot run of `test` on the loopback (`SPECTER_TARGET:serial`). It runs in `outdir`: the
    harness writes its artifacts against the working directory, and nothing of that goes into the
    checkout."""
    outdir = Path(outdir)
    shutil.rmtree(outdir, ignore_errors=True)
    outdir.mkdir(parents=True)
    console, url = start_loopback(loopback_bin)
    try:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SPECTER_BOARD_CONSOLE=url)
        cmd = [
            str(ROOT / ".venv" / "bin" / "robot"), "--pythonpath", str(ROOT / "python"),
            "--log", "NONE", "--report", "NONE", "--outputdir", str(outdir), "--variable", "SPECTER_TARGET:serial",
            "--test", test, str(ROOT / "tests" / "robot" / "generated" / "legacy_v1.robot"), str(suite),
        ]
        t0 = time.time()
        try:
            subprocess.run(cmd, cwd=outdir, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {THE_RUN: ("TIMEOUT", ""), "_s": round(time.time() - t0, 1)}
        res = robot_status(outdir)
        res["_s"] = round(time.time() - t0, 1)
        return res
    finally:
        stop_loopback(console)


def cmd_variants(a: argparse.Namespace) -> int:
    S = check_scratch(a.scratch)
    S.mkdir(parents=True, exist_ok=True)
    prepare_sources(S)
    recs = judged_rows(S / "results.jsonl")
    gate = gate_ids(a.gate_stories)
    classify(recs, gate)
    by_id = {r["id"]: r for r in recs}
    mutants, files = load_mutants(a)
    cands = [m for m in mutants if by_id.get(m["id"], {}).get("class") in ("alive", "killed-other", "no-story", "timeout")]
    if a.limit:
        cands = cands[: a.limit]
    vpath = S / "vresults.jsonl"
    done = {r["id"] for r in read_jsonl(vpath)}
    queue = ([] if CONTROL in done else [None]) + [m for m in cands if m["id"] not in done]
    print(f"{len(cands)} mutants left alive by the gate stories; {len(queue)} to run", flush=True)
    lock = threading.Lock()
    stops = []
    out = open(vpath, "a", encoding="utf-8")

    def record(rec: dict) -> None:
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            bad = [k for k, v in (rec.get("tests") or {}).items() if k != "_s" and v[0] != "PASS"]
            print(f"[{time.strftime('%H:%M:%S')}] {rec['id']} build={rec.get('build_s')}s not passing={bad}", flush=True)

    def work(idx: int) -> None:
        w = worker_dir(S, idx, keep=True)
        env = cargo_env(w, a.build_jobs)
        while True:
            with lock:
                if not queue:
                    return
                m = queue.pop(0)
            apply_mutant(w, files, m)
            binary = w / LOOPBACK_REL
            if binary.exists():
                binary.unlink()
            t0 = time.time()
            try:
                rc, exes, err = build(
                    w / "rust" / "board", env,
                    ["build", "--example", "loopback", "--target", LOOPBACK_TARGET],
                    LOOPBACK_PACKAGE,
                )
            except subprocess.TimeoutExpired:
                rc, exes, err = 1, {}, "build timeout"
            rec = {
                "id": CONTROL if m is None else m["id"],
                "file": "" if m is None else m["file"],
                "line": 0 if m is None else m["line"],
                "kind": "" if m is None else m["kind"],
                "build_s": round(time.time() - t0, 1),
            }
            if rc != 0 or "loopback" not in exes or not binary.exists():
                rec.update(build="failed", detail=first_line(err))
            else:
                res = robot_run(S / "vout" / rec["id"].replace(":", "_"), binary, a.robot, a.test, a.robot_timeout)
                rec.update(build="ok", tests=res, robot_s=res.get("_s"))
            record(rec)
            if m is None and (rec.get("build") != "ok" or rec["tests"].get(a.original, ("?", ""))[0] != "PASS"):
                stops.append(idx)
                record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": f"the unmutated model did not pass the original story on loopback in this worker: build {rec.get('build')}, {rec.get('tests') or rec.get('detail')}"})
                return

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, range(a.jobs)))
    out.close()
    ran = [r for r in read_jsonl(vpath) if not is_control(r["id"]) and any(k != "_s" for k in r.get("tests", {}))]
    if stops:
        print(f"{len(stops)} worker(s) stopped", file=sys.stderr)
        return 1
    if not ran:
        print("no test ran", file=sys.stderr)
        return 1
    return 0


def cmd_vreport(a: argparse.Namespace) -> int:
    S = a.scratch
    recs = read_jsonl(S / "vresults.jsonl")
    base = next((r for r in recs if r["id"] == CONTROL), None)
    if base is None or base.get("build") != "ok":
        print("no control run of the unmutated model on the suite", file=sys.stderr)
        return 1
    bt = {k: v for k, v in base["tests"].items() if k != "_s"}
    runs = [r for r in recs if not is_control(r["id"])]
    if not runs:
        print(f"no record: {S / 'vresults.jsonl'} holds no mutant", file=sys.stderr)
        return 1
    variants = [k for k in bt if k != a.original]
    print("unmutated model: " + ", ".join(f"{k}={bt[k][0]}" for k in variants) + f"; original={bt.get(a.original, ('?',))[0]}")
    rows = []
    for r in runs:
        tests = r.get("tests") or {}
        # the whole run over its time: nothing in it ended, the original story included
        hung = tests.get(THE_RUN, ("", ""))[0] == "TIMEOUT"
        orig = "TIMEOUT" if hung else tests.get(a.original, ("NOT RUN", ""))[0]
        row = {"id": r["id"], "file": r["file"], "line": r["line"], "kind": r["kind"], "build": r.get("build"), "build_s": r.get("build_s"), "robot_s": r.get("robot_s"), "original": orig, "killed_by": [], "timed_out": [], "not_run": {}, "failed": {}}
        if r.get("build") == "ok":
            for v in variants:
                st, msg = ("TIMEOUT", "") if hung else tests.get(v, ("NOT RUN", ""))
                # the same failure as on the unmutated model is no kill (a list read from the file is not a tuple)
                differs = orig == "PASS" and (st, msg) != tuple(bt.get(v, ()))
                if st != "PASS" and (differs or orig != "PASS"):
                    row["failed"][v] = msg[:160]
                # a kill is a FAIL that the unmutated model does not give, while the original story passes;
                # a hang and a run that never was are counted apart and kill nothing
                if differs and st == "FAIL":
                    row["killed_by"].append(v)
                elif st == "TIMEOUT":
                    row["timed_out"].append(v)
                elif differs and st != "PASS":
                    row["not_run"][v] = st
        rows.append(row)
    any_kill = [r for r in rows if r["killed_by"]]
    new = [r for r in any_kill if set(r["killed_by"]) & set(a.count)]
    only_other = [r for r in any_kill if not set(r["killed_by"]) & set(a.count)]
    built = sum(1 for r in rows if r["build"] == "ok")
    print(f"{len(rows)} mutants taken; {built} built; the original story fails on {sum(1 for r in rows if r['build'] == 'ok' and r['original'] == 'FAIL')} of them")
    print(f"the original story times out on {sum(1 for r in rows if r['original'] == 'TIMEOUT')}, and never ran on {sum(1 for r in rows if r['original'] == 'NOT RUN')}")
    print(f"newly killed by a counted variant while the original story passes: {len(new)} (counted: {', '.join(a.count)})")
    print(f"killed only by a variant that is not counted: {len(only_other)}")
    print(f"a variant times out on {sum(1 for r in rows if r['timed_out'])}, and never ran on {sum(1 for r in rows if r['not_run'])}: no kill")
    per = {}
    for r in any_kill:
        for v in r["killed_by"]:
            per[v] = per.get(v, 0) + 1
    print("  per variant, counted or not: " + ", ".join(f"{k}={per.get(k, 0)}" for k in variants))
    if a.json:
        a.json = outside_root(a.json, "--json")
        rs = [r["robot_s"] for r in rows if "robot_s" in r]
        bs = [r["build_s"] for r in rows if "build_s" in r]
        Path(a.json).write_text(
            json.dumps(
                {
                    "baseline": bt,
                    "variants": variants,
                    "original": a.original,
                    "taken": len(rows),
                    "built": built,
                    "original_fails": sum(1 for r in rows if r["build"] == "ok" and r["original"] == "FAIL"),
                    "original_times_out": sum(1 for r in rows if r["original"] == "TIMEOUT"),
                    "original_never_ran": sum(1 for r in rows if r["original"] == "NOT RUN"),
                    "counted_variants": a.count,
                    "newly_killed": len(new),
                    "per_variant": per,
                    "killed_only_by_uncounted": [r["id"] for r in only_other],
                    "mutants_a_variant_times_out_on": [r["id"] for r in rows if r["timed_out"]],
                    "mutants_a_variant_never_ran_on": [r["id"] for r in rows if r["not_run"]],
                    "seconds": {"build_median": sorted(bs)[len(bs) // 2] if bs else None, "robot_median": sorted(rs)[len(rs) // 2] if rs else None, "robot_sum": round(sum(rs), 1)},
                    "rows": rows,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"written {a.json}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("enumerate")
    p.add_argument("--files", nargs="+", default=["lib.rs"])
    p.add_argument("--out", help="where to write the list; `mutants.json` of the working directory by default, and refused inside the repository")
    p.set_defaults(fn=cmd_enumerate)

    p = sub.add_parser("run")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--jobs", type=int, default=4, help="mutants judged at the same time, one build directory each")
    p.add_argument("--build-jobs", type=int, default=4)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--again", nargs="*", default=AGAIN, help="the outcomes a second call takes again: those that say nothing of the mutant")
    p.add_argument("--test-timeout", type=int, default=90)
    p.add_argument("--story-timeout", type=int, default=5)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("report")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--gate-stories", nargs="+", type=Path, default=GATE_DEFAULT)
    p.add_argument("--json", type=Path)
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("others")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--gate-stories", nargs="+", type=Path, default=GATE_DEFAULT)
    p.add_argument("--classes", nargs="+", default=["alive"], choices=["alive", "timeout", "no-end", "no-story", "killed-other", "killed-gate"],
                   help="the mutants taken, by their class under the stories")
    p.add_argument("--jobs", type=int, default=4, help="mutants run at the same time, one build directory each")
    p.add_argument("--build-jobs", type=int, default=4)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--again", nargs="*", default=AGAIN, help="the outcomes a second call takes again: those that say nothing of the mutant")
    p.add_argument("--test-timeout", type=int, default=60, help="seconds one test executable may take")
    p.add_argument("--alone-timeout", type=int, default=10, help="seconds one test may take when it is run alone")
    p.set_defaults(fn=cmd_others)

    p = sub.add_parser("oreport")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--gate-stories", nargs="+", type=Path, default=GATE_DEFAULT)
    p.add_argument("--json", type=Path)
    p.set_defaults(fn=cmd_oreport)

    p = sub.add_parser("variants")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--gate-stories", nargs="+", type=Path, default=GATE_DEFAULT)
    p.add_argument("--robot", type=Path, required=True, help="a Robot suite outside the repository")
    p.add_argument("--test", default="wallets.rename*", help="Robot --test pattern over both suites")
    p.add_argument("--original", default="wallets.rename")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--build-jobs", type=int, default=4)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--robot-timeout", type=int, default=600)
    p.set_defaults(fn=cmd_variants)

    p = sub.add_parser("vreport")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--original", default="wallets.rename")
    p.add_argument(
        "--count",
        nargs="+",
        default=["wallets.rename.drop_text", "wallets.rename.text_boundary", "wallets.rename.back_for_done"],
        help="the variants whose kills are counted: the three the legacy simulator accepted on 2026-12-07",
    )
    p.add_argument("--json", type=Path)
    p.set_defaults(fn=cmd_vreport)

    p = sub.add_parser("standins")
    p.add_argument("--record", type=Path, nargs="+", required=True, help="the JSON a report or an oreport wrote")
    p.add_argument("--mutants", type=Path, help="the list `enumerate` wrote for the tree of the record: the mutants of it of which the record keeps no row are named")
    p.add_argument("--unnamed", type=Path, help="with --mutants and one record: where to write the rows of those mutants; refused inside the repository")
    p.add_argument("--out", type=Path, help="where to write the table; the screen by default, and refused inside the repository")
    p.set_defaults(fn=cmd_standins)

    a = ap.parse_args()
    try:
        return a.fn(a)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
