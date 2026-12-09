#!/usr/bin/env python3
"""Mutation baseline of `rust/model` under the story suites (EXP-E, step 2).

  python3 tools/research/mutate_model.py enumerate [--files lib.rs crypto.rs] [--out FILE.json]
  python3 tools/research/mutate_model.py run --scratch DIR [--mutants FILE.json] [--jobs N] [--limit N]
  python3 tools/research/mutate_model.py report --scratch DIR [--json OUT.json]
  python3 tools/research/mutate_model.py variants --scratch DIR --robot SUITE.robot [--jobs N] [--limit N]
  python3 tools/research/mutate_model.py vreport --scratch DIR [--json OUT.json]

The method's fallback for a missing mutation tool (Q3): a hand-made mutant set, applied to a scratch
copy of `rust/`, judged by the crate's own story replay (`cargo test -p specte-model --test stories`:
every story of spec/stories with each expectation checked).

- `enumerate` lists the mutants of the given files of `rust/model/src`: the comparisons (`==`, `!=`,
  `<`, `>`, `<=`, `>=`), the two logical operators, the two boolean literals and the removal of a
  `!`. Strings, characters, comments, attributes, raw strings, a `#[cfg(test)]` module and type
  positions are skipped (a `<` or `>` is a comparison only with whitespace on both sides; `&&` and
  `||` are logical only behind an operand).
- `run` copies `rust/` to `DIR/rust-src`, adds a story filter on an environment variable to the copy
  of `tests/stories.rs` (used only to name the story that fails or hangs first) and judges every
  mutant in its own build directory, N workers at a time: build (a build error is `unviable`), run
  (exit 0 is `alive`, any other end is `killed`, with the failing stories read from the assertion;
  over the time limit is `timeout`). Each worker first judges the unmutated model as its control and
  stops if it is not `alive`. Results are appended to `DIR/results.jsonl`; a second call resumes.
- `report` classifies every mutant: killed by a story of the gate suite, killed only by another
  story, alive, timeout, unviable; counts per file and per operator; which stories kill what.
- `variants` builds `specte-sim` for every mutant the gate stories leave alive (and once for the
  unmutated model, the control) and runs a Robot suite written outside the repository on `rust_sim`
  through `SPECTER_RUST_SIM`, in a private network namespace per run.
- `vreport` reads the variant runs: a variant kills a mutant when its result differs from its result
  on the unmutated model while the original story still passes on the mutant.

Nothing in the repository is written: the mutants, the copies and the results live in `DIR` (scratch,
outside the repository); the sources in the checkout are read only. `rust/model`, `tools/gate.sh` and
`python/specter_harness/` are not changed.
"""
from __future__ import annotations

import argparse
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
SRC = RUST / "model" / "src"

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
IDENT = re.compile(r"[A-Za-z0-9_]")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUM = re.compile(r"\d[\w.]*")
RAW = re.compile(r'b?r(#*)"')
TEST_MOD = re.compile(r"#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*\{")
KEYWORDS = {
    "return", "if", "while", "let", "in", "else", "match", "do", "yield", "await", "as", "where",
    "impl", "dyn", "fn", "move", "ref", "mut", "const", "static", "for", "loop", "break", "continue",
}
CONTROL = "control"
CLASSES = ["killed-gate", "killed-other", "timeout", "alive", "unviable"]
GATE_DEFAULT = [ROOT / "spec/stories/legacy_v1.json", ROOT / "spec/stories/recorded.json"]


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
            if src.startswith("#[", i) or src.startswith("#![", i):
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
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)} mutants in {len(a.files)} files, written to {path}")
    for name in per_file:
        print(f"  {name}: {sum(per_file[name].values())} " + "  ".join(f"{k}={per_file[name][k]}" for k in sorted(per_file[name])))
    return 0


# ----------------------------------------------------------------------------------------------
# run
# ----------------------------------------------------------------------------------------------
def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def cargo_env(w: Path, jobs: int) -> dict:
    return dict(
        os.environ,
        CARGO_TARGET_DIR=str(w / "target"),
        CARGO_TERM_COLOR="never",
        CARGO_BUILD_JOBS=str(jobs),
        CARGO_PROFILE_TEST_DEBUG="0",
    )


def build(cwd: Path, env: dict, args: list[str], package: str, target: str, test: bool):
    """cargo build of one binary: (return code, executable or None, the last error or '')."""
    p = subprocess.run(
        ["cargo", *args, "-p", package, "--message-format=json"],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    exe, err = None, ""
    for line in p.stdout.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("reason") == "compiler-artifact":
            if m["target"]["name"] == target and bool(m.get("profile", {}).get("test")) == test:
                exe = m.get("executable")
        if m.get("reason") == "compiler-message" and m["message"].get("level") == "error" and not err:
            err = m["message"].get("rendered") or m["message"].get("message") or ""
    return p.returncode, exe, (err or p.stderr)[-400:]


def run_test(exe: str, env: dict, timeout: int, story: str | None = None):
    e = dict(env)
    if story:
        e["SPECTE_MUTANT_STORY"] = story
    else:
        e.pop("SPECTE_MUTANT_STORY", None)
    t0 = time.time()
    try:
        p = subprocess.run([exe, "--test-threads=1"], capture_output=True, text=True, timeout=timeout, env=e)
    except subprocess.TimeoutExpired:
        return "timeout", [], time.time() - t0, ""
    out = p.stdout + p.stderr
    if p.returncode == 0:
        return "alive", [], time.time() - t0, ""
    failing = sorted({m.group(1) for m in FAIL_LINE.finditer(out)})
    detail = ""
    if not failing:
        k = out.find("panicked at")
        detail = out[k:] if k >= 0 else out
    return "killed", failing, time.time() - t0, detail


def first_not_alive(exe: str, env: dict, stories: list[str], timeout: int, most: int = 3) -> list[str]:
    """The first stories (at most `most`) that do not pass alone: the story filter of the scratch copy."""
    bad = []
    for sid in stories:
        o, _, _, _ = run_test(exe, env, timeout, story=sid)
        if o != "alive":
            bad.append(sid + ("" if o == "killed" else " (no end)"))
            if len(bad) >= most:
                break
    return bad


def span(src: str, m: dict) -> tuple[int, int]:
    """The mutated characters: found from line and column and checked against the listed text."""
    start = sum(len(line) for line in src.splitlines(keepends=True)[: m["line"] - 1]) + m["col"] - 1
    end = start + len(m["orig"])
    if src[start:end] != m["orig"]:
        sys.exit(f"{m['id']}: {m['file']} no longer holds {m['orig']!r} at this line and column")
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


def prepare_sources(S: Path) -> Path:
    src_dir = S / "rust-src"
    if not src_dir.exists():
        shutil.copytree(RUST, src_dir, ignore=shutil.ignore_patterns("target"))
        t = src_dir / "model" / "tests" / "stories.rs"
        text = t.read_text(encoding="utf-8")
        if text.count(ANCHOR) != 1:
            sys.exit("tests/stories.rs: the anchor of the story filter is not there exactly once")
        t.write_text(text.replace(ANCHOR, FILTER + ANCHOR), encoding="utf-8")
        if (src_dir / "model" / "spec.json").read_bytes() != (RUST / "model" / "spec.json").read_bytes():
            sys.exit("the scratch copy of spec.json differs from the checkout")
    return src_dir


def load_mutants(a: argparse.Namespace) -> tuple[list[dict], dict]:
    mpath = a.mutants or a.scratch / "mutants.json"
    mutants = json.loads(Path(mpath).read_text(encoding="utf-8"))
    files = {f: (SRC / f).read_text(encoding="utf-8") for f in sorted({m["file"] for m in mutants})}
    return mutants, files


def cmd_run(a: argparse.Namespace) -> int:
    S = a.scratch
    S.mkdir(parents=True, exist_ok=True)
    src_dir = prepare_sources(S)
    mutants, files = load_mutants(a)
    done = {r["id"] for r in read_jsonl(S / "results.jsonl")}
    todo = [m for m in mutants if m["id"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    queue = list(todo)
    stories = story_ids(src_dir)
    lock = threading.Lock()
    out = open(S / "results.jsonl", "a", encoding="utf-8")

    def record(rec: dict) -> None:
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            print(f"[{time.strftime('%H:%M:%S')}] {rec['id']} {rec['outcome']} {rec.get('failing', [])[:3]}", flush=True)

    def work(idx: int) -> None:
        w = worker_dir(S, idx, keep=False)
        env = cargo_env(w, a.build_jobs)

        def judge(m: dict | None) -> dict:
            apply_mutant(w, files, m)
            t0 = time.time()
            rec = {"id": CONTROL if m is None else m["id"], "file": "" if m is None else m["file"], "line": 0 if m is None else m["line"], "kind": "" if m is None else m["kind"]}
            try:
                rc, exe, err = build(w / "rust", env, ["test", "--test", "stories", "--no-run"], "specte-model", "stories", True)
            except subprocess.TimeoutExpired:
                rc, exe, err = 1, None, "build timeout"
            rec["build_s"] = round(time.time() - t0, 1)
            if rc != 0 or not exe:
                rec.update(outcome="unviable", detail=" ".join(err.split())[:300])
                return rec
            outcome, failing, run_s, detail = run_test(exe, env, a.test_timeout)
            rec["run_s"] = round(run_s, 2)
            if outcome == "timeout" or not failing:
                # a hang, or a panic elsewhere than the assertion: name the first stories that do not pass
                rec["first_not_alive"] = first_not_alive(exe, env, stories, a.story_timeout)
            rec.update(outcome=outcome, failing=failing, detail=" ".join(detail.split())[:300])
            return rec

        rec = judge(None)
        record(rec)
        if rec["outcome"] != "alive":
            record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": "the unmutated model did not pass its stories in this worker"})
            return
        while True:
            with lock:
                if not queue:
                    return
                m = queue.pop(0)
            record(judge(m))

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, range(a.jobs)))
    return 0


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
    for r in recs:
        if r["outcome"] == "alive":
            r["class"] = "alive"
        elif r["outcome"] == "timeout":
            r["class"] = "timeout"
        elif r["outcome"] == "unviable":
            r["class"] = "unviable"
        else:
            r["class"] = "killed-gate" if set(r.get("failing", [])) & gate else "killed-other"


def judged(a: argparse.Namespace) -> tuple[list[dict], set[str], dict]:
    S = a.scratch
    recs = [r for r in read_jsonl(S / "results.jsonl") if not r["id"].startswith(CONTROL)]
    gate = gate_ids(a.gate_stories)
    classify(recs, gate)
    mutants = {m["id"]: m for m in json.loads((a.mutants or S / "mutants.json").read_text(encoding="utf-8"))}
    return recs, gate, mutants


def cmd_report(a: argparse.Namespace) -> int:
    recs, gate, mutants = judged(a)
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
    if a.json:
        viable = len(recs) - total["unviable"]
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
        summary = {
            "mutants_judged": len(recs),
            "gate_stories": len(gate),
            "classes": total,
            "mutation_score": {
                "gate_stories": round(total["killed-gate"] / max(1, viable), 4),
                "all_stories": round(1 - total["alive"] / max(1, viable), 4),
            },
            "per_function": dict(sorted(per_function.items(), key=lambda kv: (-kv[1].get("alive", 0), kv[0]))),
            "seconds": {
                "build_sum": round(sum(build_s), 1),
                "build_median": sorted(build_s)[len(build_s) // 2] if build_s else None,
                "run_sum": round(sum(run_s), 1),
                "run_median": sorted(run_s)[len(run_s) // 2] if run_s else None,
            },
            "counts": counts,
            "story_kills": dict(sorted(kills.items(), key=lambda kv: (-kv[1], kv[0]))),
            "gate_stories_killing_no_mutant": idle,
            "stories_the_only_killer": dict(sorted(alone.items(), key=lambda kv: (-kv[1], kv[0]))),
            "by_class": {
                c: [
                    {"id": r["id"], "line": r["line"], "kind": r["kind"], "text": mutants.get(r["id"], {}).get("text"), "failing": r.get("failing", [])[:6], "first_not_alive": r.get("first_not_alive", [])[:3]}
                    for r in sorted(recs, key=lambda r: (r["file"], r["line"], r["col"] if "col" in r else r["id"], r["kind"])) if r["class"] == c
                ]
                for c in ("alive", "killed-other", "timeout", "unviable")
            },
        }
        Path(a.json).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        print(f"written {a.json}")
    return 0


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


def robot_run(outdir: Path, sim_bin: Path, suite: Path, test: str, timeout: int) -> dict:
    shutil.rmtree(outdir, ignore_errors=True)
    outdir.mkdir(parents=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SPECTER_RUST_SIM=str(sim_bin))
    cmd = [
        str(ROOT / "tools" / "netns-exec"), str(ROOT / ".venv" / "bin" / "robot"), "--pythonpath", "python",
        "--log", "NONE", "--report", "NONE", "--outputdir", str(outdir), "--variable", "SPECTER_TARGET:rust_sim",
        "--test", test, str(ROOT / "tests" / "robot" / "generated" / "legacy_v1.robot"), str(suite),
    ]
    t0 = time.time()
    try:
        subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"(the run)": ("TIMEOUT", ""), "_s": round(time.time() - t0, 1)}
    res = robot_status(outdir)
    res["_s"] = round(time.time() - t0, 1)
    return res


def cmd_variants(a: argparse.Namespace) -> None:
    S = a.scratch
    S.mkdir(parents=True, exist_ok=True)
    prepare_sources(S)
    recs = [r for r in read_jsonl(S / "results.jsonl") if not r["id"].startswith(CONTROL)]
    gate = gate_ids(a.gate_stories)
    classify(recs, gate)
    by_id = {r["id"]: r for r in recs}
    mutants, files = load_mutants(a)
    cands = [m for m in mutants if by_id.get(m["id"], {}).get("class") in ("alive", "killed-other", "timeout")]
    if a.limit:
        cands = cands[: a.limit]
    done = {r["id"] for r in read_jsonl(S / "vresults.jsonl")}
    queue = ([] if CONTROL in done else [None]) + [m for m in cands if m["id"] not in done]
    print(f"{len(cands)} mutants left alive by the gate stories; {len(queue)} to run", flush=True)
    lock = threading.Lock()
    out = open(S / "vresults.jsonl", "a", encoding="utf-8")

    def record(rec: dict) -> None:
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            bad = [k for k, v in rec.get("tests", {}).items() if k != "_s" and v[0] != "PASS"]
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
            binary = w / "target" / "debug" / "specte-sim"
            if binary.exists():
                binary.unlink()
            t0 = time.time()
            try:
                rc, exe, err = build(w / "rust", env, ["build"], "specte-sim", "specte-sim", False)
            except subprocess.TimeoutExpired:
                rc, exe, err = 1, None, "build timeout"
            rec = {
                "id": CONTROL if m is None else m["id"],
                "file": "" if m is None else m["file"],
                "line": 0 if m is None else m["line"],
                "kind": "" if m is None else m["kind"],
                "build_s": round(time.time() - t0, 1),
            }
            if rc != 0 or not exe or not binary.exists():
                rec.update(build="failed", detail=" ".join(err.split())[:300])
            else:
                res = robot_run(S / "vout" / rec["id"].replace(":", "_"), binary, a.robot, a.test, a.robot_timeout)
                rec.update(build="ok", tests=res, robot_s=res.get("_s"))
            record(rec)
            if m is None and (rec.get("build") != "ok" or rec["tests"].get(a.original, ("?", ""))[0] != "PASS"):
                record({"id": f"{CONTROL}:w{idx}", "outcome": "abort", "detail": "the unmutated model did not pass the original story on rust_sim in this worker", "tests": rec.get("tests")})
                return

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, range(a.jobs)))


def cmd_vreport(a: argparse.Namespace) -> int:
    S = a.scratch
    recs = read_jsonl(S / "vresults.jsonl")
    base = next((r for r in recs if r["id"] == CONTROL), None)
    if base is None or base.get("build") != "ok":
        sys.exit("no control run of the unmutated model on the suite")
    bt = {k: v for k, v in base["tests"].items() if k != "_s"}
    runs = [r for r in recs if not r["id"].startswith(CONTROL)]
    variants = [k for k in bt if k != a.original]
    print("unmutated model: " + ", ".join(f"{k}={bt[k][0]}" for k in variants) + f"; original={bt.get(a.original, ('?',))[0]}")
    rows = []
    for r in runs:
        tests = r.get("tests", {})
        orig = tests.get(a.original, ("NOT RUN", ""))[0]
        row = {"id": r["id"], "file": r["file"], "line": r["line"], "kind": r["kind"], "build": r.get("build"), "build_s": r.get("build_s"), "robot_s": r.get("robot_s"), "original": orig, "killed_by": [], "failed": {}}
        if r.get("build") == "ok":
            for v in variants:
                st, msg = tests.get(v, ("NOT RUN", ""))
                # the same failure as on the unmutated model is no kill (a list read from the file is not a tuple)
                differs = orig == "PASS" and (st, msg) != tuple(bt.get(v, ()))
                if st != "PASS" and (differs or orig != "PASS"):
                    row["failed"][v] = msg[:160]
                if differs:
                    row["killed_by"].append(v)
        rows.append(row)
    any_kill = [r for r in rows if r["killed_by"]]
    new = [r for r in any_kill if set(r["killed_by"]) & set(a.count)]
    only_other = [r for r in any_kill if not set(r["killed_by"]) & set(a.count)]
    built = sum(1 for r in rows if r["build"] == "ok")
    print(f"{len(rows)} mutants taken; {built} built; the original story does not pass on {sum(1 for r in rows if r['build'] == 'ok' and r['original'] != 'PASS')} of them")
    print(f"newly killed by a counted variant while the original story passes: {len(new)} (counted: {', '.join(a.count)})")
    print(f"killed only by a variant that is not counted: {len(only_other)}")
    per = {}
    for r in any_kill:
        for v in r["killed_by"]:
            per[v] = per.get(v, 0) + 1
    print("  per variant, counted or not: " + ", ".join(f"{k}={per.get(k, 0)}" for k in variants))
    if a.json:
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
                    "original_fails": sum(1 for r in rows if r["build"] == "ok" and r["original"] != "PASS"),
                    "counted_variants": a.count,
                    "newly_killed": len(new),
                    "per_variant": per,
                    "killed_only_by_uncounted": [r["id"] for r in only_other],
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
    p.add_argument("--out")
    p.set_defaults(fn=cmd_enumerate)

    p = sub.add_parser("run")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--jobs", type=int, default=4, help="mutants judged at the same time, one build directory each")
    p.add_argument("--build-jobs", type=int, default=4)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--test-timeout", type=int, default=90)
    p.add_argument("--story-timeout", type=int, default=5)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("report")
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--mutants", type=Path)
    p.add_argument("--gate-stories", nargs="+", type=Path, default=GATE_DEFAULT)
    p.add_argument("--json", type=Path)
    p.set_defaults(fn=cmd_report)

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

    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
