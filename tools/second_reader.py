#!/usr/bin/env python3
"""Read-only second-reader checklist and static diff audit for sensitive PRs.

  .venv/bin/python tools/second_reader.py --base <rev> --head <rev> [--cwd DIR]
  .venv/bin/python tools/second_reader.py --pr <N> [--repo OWNER/REPO]

Classifies changed files (rust/wallet/, rust/crypto/, rust/board/firmware/,
rust/board/device/, rust/qr-encode/, Cargo.toml, Cargo.lock, D1 files), scans added lines in sensitive Rust paths
for review triggers, checks for new crate dependencies and Cargo.lock changes,
verifies test presence alongside sensitive production changes, and emits a
concise Markdown review checklist ready to paste as a PR comment.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

SENSITIVE_PREFIXES = (
    "rust/wallet/",
    "rust/crypto/",
    "rust/board/firmware/",
    "rust/board/device/",
    "rust/qr-encode/",
)

D1_EXACT = frozenset({
    "tools/gate.sh",
    "tools/supervisor.py",
    "tools/status.py",
    "tools/validate_spec.py",
    "tools/compile_spec.py",
    "tools/gen_robot.py",
    "tools/obligations.py",
})
D1_PREFIXES = ("python/specter_harness/",)

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")
DIFF_GIT_RE = re.compile(r'^diff --git (?:"a/(.+)"|a/(.+)) (?:"b/(.+)"|b/(.+))$')
TOML_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
TOML_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_-]+)\s*=")
LOCK_NAME_RE = re.compile(r'^\s*name\s*=\s*"([^"]+)"')
TEST_ATTR_RE = re.compile(r"#\[\s*(?:core::prelude::v1::)?test\b")
CFG_TEST_RE = re.compile(r"#\[\s*cfg\s*\(\s*test\s*\)\s*\]")

RUST_TRIGGERS: tuple[tuple[str, str, re.Pattern[str], bool], ...] = (
    ("unsafe", "`unsafe` in sensitive Rust", re.compile(r"\bunsafe\b"), True),
    ("unwrap", "`unwrap(` in sensitive Rust", re.compile(r"\bunwrap\s*\("), False),
    ("expect", "`expect(` in sensitive Rust", re.compile(r"\bexpect\s*\("), False),
    ("panic", "`panic!(` in sensitive Rust", re.compile(r"\bpanic!\s*[\(\[\{]"), False),
    ("todo", "`todo!(` in sensitive Rust", re.compile(r"\btodo!\s*[\(\[\{]"), False),
    ("unimplemented", "`unimplemented!(` in sensitive Rust", re.compile(r"\bunimplemented!\s*[\(\[\{]"), False),
    ("cfg_feature", "`#[cfg(feature` in sensitive Rust", re.compile(r"#\[\s*cfg\s*\([^]]*\bfeature\b"), True),
)


@dataclass
class FileDiff:
    path: str
    old_path: str | None = None
    status: str = "modified"
    added_lines: list[tuple[int, str]] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)
    hunk_headers: dict[int, str] = field(default_factory=dict)
    line_sections: dict[int, str] = field(default_factory=dict)
    additions: int = 0
    deletions: int = 0


def is_d1_file(path: str) -> bool:
    if path in D1_EXACT:
        return True
    return any(path == p.rstrip("/") or path.startswith(p) for p in D1_PREFIXES)


def sensitive_area(path: str) -> str | None:
    for prefix in SENSITIVE_PREFIXES:
        if path.startswith(prefix):
            return prefix
    return None


def is_test_path(path: str) -> bool:
    parts = Path(path).parts
    name = Path(path).name
    if "tests" in parts:
        return True
    if path.startswith("spec/stories/"):
        return True
    if name.endswith("_test.rs") or name == "tests.rs":
        return True
    if name.startswith("test_") and Path(path).suffix in {".py", ".sh", ".rs"}:
        return True
    return False


def strip_line_comment(line: str) -> str:
    stripped = line.lstrip()
    if stripped.startswith(("//", "/*", "*")):
        return ""
    in_string = False
    escaped = False
    i = 0
    while i < len(line):
        ch = line[i]
        if escaped:
            escaped = False
        elif ch == "\\" and in_string:
            escaped = True
        elif not in_string and line[i:i + 3] == "'\"'":
            i += 3
            continue
        elif ch == '"':
            in_string = not in_string
        elif not in_string and ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            return line[:i]
        i += 1
    return line


def parse_unified_diff(diff_text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    new_line = 0
    current_section = ""

    for raw in diff_text.splitlines():
        m = DIFF_GIT_RE.match(raw)
        if m:
            old_p = m.group(1) or m.group(2)
            new_p = m.group(3) or m.group(4)
            current = FileDiff(path=new_p, old_path=old_p)
            files.append(current)
            new_line = 0
            current_section = ""
            continue
        if current is None:
            continue
        if raw.startswith("new file mode"):
            current.status = "added"
            continue
        if raw.startswith("deleted file mode"):
            current.status = "deleted"
            continue
        if raw.startswith("rename from "):
            current.status = "renamed"
            current.old_path = raw[len("rename from "):].strip().strip('"')
            continue
        if raw.startswith("rename to "):
            current.path = raw[len("rename to "):].strip().strip('"')
            continue
        if raw.startswith("--- ") or raw.startswith("+++ "):
            if raw == "--- /dev/null":
                current.status = "added"
            elif raw == "+++ /dev/null":
                current.status = "deleted"
            continue
        hm = HUNK_RE.match(raw)
        if hm:
            new_line = int(hm.group(3))
            ctx = hm.group(5).strip()
            if ctx:
                current.hunk_headers[new_line] = ctx
                sm = TOML_SECTION_RE.match(ctx)
                if sm:
                    current_section = sm.group(1).strip()
            continue
        if new_line == 0:
            continue
        if raw.startswith("+"):
            text = raw[1:]
            sm = TOML_SECTION_RE.match(text)
            if sm:
                current_section = sm.group(1).strip()
            if current_section:
                current.line_sections[new_line] = current_section
            current.added_lines.append((new_line, text))
            current.additions += 1
            new_line += 1
        elif raw.startswith("-"):
            current.removed_lines.append(raw[1:])
            current.deletions += 1
        elif raw.startswith(" "):
            sm = TOML_SECTION_RE.match(raw[1:])
            if sm:
                current_section = sm.group(1).strip()
            new_line += 1

    return files


def cfg_test_lines_in_source(source: str) -> set[int]:
    test_lines: set[int] = set()
    lines = source.splitlines()
    i = 0
    while i < len(lines):
        if CFG_TEST_RE.search(strip_line_comment(lines[i])):
            test_lines.add(i + 1)
            j = i + 1
            depth = 0
            seen_brace = False
            while j < len(lines):
                code = strip_line_comment(lines[j])
                test_lines.add(j + 1)
                for ch in code:
                    if ch == "{":
                        depth += 1
                        seen_brace = True
                    elif ch == "}":
                        depth -= 1
                if seen_brace and depth <= 0:
                    break
                if not seen_brace and ";" in code:
                    break
                j += 1
            i = j + 1
        else:
            i += 1
    return test_lines


def cfg_test_lines_from_diff(fdiff: FileDiff) -> set[int]:
    test_lines: set[int] = set()
    in_cfg_test = False
    depth = 0
    seen_brace = False
    for lineno, text in fdiff.added_lines:
        code = strip_line_comment(text)
        if CFG_TEST_RE.search(code):
            in_cfg_test = True
            depth = 0
            seen_brace = False
            test_lines.add(lineno)
            continue
        if in_cfg_test:
            test_lines.add(lineno)
            for ch in code:
                if ch == "{":
                    depth += 1
                    seen_brace = True
                elif ch == "}":
                    depth -= 1
            if (seen_brace and depth <= 0) or (not seen_brace and ";" in code):
                in_cfg_test = False
    return test_lines


def extract_cargo_deps(toml_text: str) -> dict[tuple[str, str], object]:
    deps: dict[tuple[str, str], object] = {}
    if not toml_text.strip():
        return deps
    try:
        data = tomllib.loads(toml_text)
    except tomllib.TOMLDecodeError:
        return deps
    for section in ("dependencies", "dev-dependencies", "build-dependencies"):
        table = data.get(section)
        if isinstance(table, dict):
            for name, spec in table.items():
                deps[(section, name)] = spec
    ws = data.get("workspace")
    if isinstance(ws, dict) and isinstance(ws.get("dependencies"), dict):
        for name, spec in ws["dependencies"].items():
            deps[("workspace.dependencies", name)] = spec
    targets = data.get("target")
    if isinstance(targets, dict):
        for cfg, tbl in targets.items():
            if not isinstance(tbl, dict):
                continue
            for section in ("dependencies", "dev-dependencies", "build-dependencies"):
                sub = tbl.get(section)
                if isinstance(sub, dict):
                    for name, spec in sub.items():
                        deps[(f"target.{cfg}.{section}", name)] = spec
    return deps


def find_dep_line(head_text: str, section: str, crate_name: str, added_lines: list[tuple[int, str]]) -> int:
    added_map = {lineno: text for lineno, text in added_lines}
    target_subtable = f"{section}.{crate_name}"
    current_section = ""
    key_re = re.compile(rf"^\s*{re.escape(crate_name)}\s*=")
    for lineno, raw in enumerate(head_text.splitlines(), 1):
        sm = TOML_SECTION_RE.match(raw)
        if sm:
            current_section = sm.group(1).strip()
            if current_section == target_subtable or current_section.replace("'", "").replace('"', "") == target_subtable:
                return lineno
            continue
        if (current_section == section or current_section.replace("'", "").replace('"', "") == section) and key_re.match(raw):
            return lineno
    for lineno, text in added_map.items():
        if key_re.match(text):
            return lineno
    return added_lines[0][0] if added_lines else 1


def is_dep_section(section: str) -> bool:
    clean = section.replace("'", "").replace('"', "")
    parts = clean.split(".")
    return any(p in ("dependencies", "dev-dependencies", "build-dependencies") for p in parts)


def new_deps_from_diff(fdiff: FileDiff) -> list[dict]:
    found: list[dict] = []
    seen: set[tuple[str, str]] = set()
    removed_keys = {km.group(1) for line in fdiff.removed_lines if (km := TOML_KEY_RE.match(line))}
    for lineno, text in fdiff.added_lines:
        section = fdiff.line_sections.get(lineno, "")
        sm = TOML_SECTION_RE.match(text)
        if sm:
            section = sm.group(1).strip()
            parts = section.replace("'", "").replace('"', "").split(".")
            for idx, part in enumerate(parts):
                if part in ("dependencies", "dev-dependencies", "build-dependencies") and idx + 1 < len(parts):
                    crate = parts[idx + 1]
                    sec_name = ".".join(parts[:idx + 1])
                    if (sec_name, crate) not in seen:
                        seen.add((sec_name, crate))
                        found.append({"file": fdiff.path, "line": lineno, "crate": crate, "section": sec_name})
            continue
        if is_dep_section(section):
            km = TOML_KEY_RE.match(text)
            if km:
                crate = km.group(1)
                if crate in removed_keys:
                    continue
                if (section, crate) not in seen:
                    seen.add((section, crate))
                    found.append({"file": fdiff.path, "line": lineno, "crate": crate, "section": section})
    return found


def run_cmd(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def git_blob(git_bin: str, cwd: Path, rev: str, path: str) -> str | None:
    res = run_cmd([git_bin, "show", f"{rev}:{path}"], cwd=cwd)
    return res.stdout if res.returncode == 0 else None


def resolve_git_diff(git_bin: str, cwd: Path, base: str, head: str) -> tuple[str, str]:
    mb = run_cmd([git_bin, "merge-base", base, head], cwd=cwd)
    if mb.returncode == 0 and mb.stdout.strip():
        compare_base = mb.stdout.strip()
        diff_range = f"{compare_base}..{head}"
    else:
        compare_base = base
        diff_range = f"{base}..{head}"
    res = run_cmd([git_bin, "diff", "--no-color", "--no-ext-diff", "-U3", diff_range], cwd=cwd)
    if res.returncode != 0:
        raise RuntimeError(f"git diff {diff_range} failed: {(res.stderr or res.stdout).strip()}")
    return res.stdout, compare_base


def audit(
    diff_text: str,
    *,
    label: str,
    blob_reader=None,
) -> dict:
    files = parse_unified_diff(diff_text)

    classified: dict[str, list[str]] = {prefix: [] for prefix in SENSITIVE_PREFIXES}
    classified.update({
        "Cargo.toml": [],
        "Cargo.lock": [],
        "D1": [],
        "other": [],
    })
    sensitive_prod_files: list[str] = []
    test_files_changed: list[str] = []
    inline_tests_added = 0

    for fdiff in files:
        matched_any = False
        area = sensitive_area(fdiff.path)
        if area:
            classified[area].append(fdiff.path)
            matched_any = True
            if fdiff.path.endswith(".rs") and not is_test_path(fdiff.path):
                sensitive_prod_files.append(fdiff.path)
        if Path(fdiff.path).name == "Cargo.toml":
            classified["Cargo.toml"].append(fdiff.path)
            matched_any = True
        if Path(fdiff.path).name == "Cargo.lock":
            classified["Cargo.lock"].append(fdiff.path)
            matched_any = True
        if is_d1_file(fdiff.path):
            classified["D1"].append(fdiff.path)
            matched_any = True
        if not matched_any:
            classified["other"].append(fdiff.path)
        if is_test_path(fdiff.path):
            test_files_changed.append(fdiff.path)
        elif fdiff.path.endswith(".rs"):
            for _, text in fdiff.added_lines:
                if TEST_ATTR_RE.search(strip_line_comment(text)):
                    inline_tests_added += 1

    trigger_hits: dict[str, list[dict]] = {key: [] for key, _, _, _ in RUST_TRIGGERS}
    skipped_test_hits: dict[str, int] = {}

    for fdiff in files:
        if not fdiff.path.endswith(".rs") or not sensitive_area(fdiff.path):
            continue
        file_is_test = is_test_path(fdiff.path)
        cfg_test_lines: set[int] = set()
        if not file_is_test:
            head_src = blob_reader("head", fdiff.path) if blob_reader is not None else None
            if head_src is not None:
                cfg_test_lines = cfg_test_lines_in_source(head_src)
            else:
                cfg_test_lines = cfg_test_lines_from_diff(fdiff)

        for lineno, text in fdiff.added_lines:
            code = strip_line_comment(text)
            if not code.strip():
                continue
            in_test = file_is_test or (lineno in cfg_test_lines)
            for key, _, pattern, include_in_tests in RUST_TRIGGERS:
                if pattern.search(code):
                    if in_test and not include_in_tests:
                        skipped_test_hits[key] = skipped_test_hits.get(key, 0) + 1
                        continue
                    trigger_hits[key].append({
                        "file": fdiff.path,
                        "line": lineno,
                        "snippet": text.strip()[:120],
                        "in_test": in_test,
                    })

    new_deps: list[dict] = []
    for fdiff in files:
        if Path(fdiff.path).name != "Cargo.toml":
            continue
        if blob_reader is not None:
            base_text = "" if fdiff.status == "added" else (blob_reader("base", fdiff.old_path or fdiff.path) or "")
            head_text = "" if fdiff.status == "deleted" else (blob_reader("head", fdiff.path) or "")
            base_deps = extract_cargo_deps(base_text)
            head_deps = extract_cargo_deps(head_text)
            for (section, crate), _ in sorted(head_deps.items()):
                if (section, crate) not in base_deps:
                    line = find_dep_line(head_text, section, crate, fdiff.added_lines)
                    new_deps.append({"file": fdiff.path, "line": line, "crate": crate, "section": section})
        else:
            new_deps.extend(new_deps_from_diff(fdiff))

    cargo_lock_changes: list[dict] = []
    for fdiff in files:
        if Path(fdiff.path).name != "Cargo.lock":
            continue
        added_pkgs = sorted({m.group(1) for _, line in fdiff.added_lines if (m := LOCK_NAME_RE.match(line))})
        removed_pkgs = sorted({m.group(1) for line in fdiff.removed_lines if (m := LOCK_NAME_RE.match(line))})
        cargo_lock_changes.append({
            "file": fdiff.path,
            "additions": fdiff.additions,
            "deletions": fdiff.deletions,
            "added_packages": added_pkgs,
            "removed_packages": removed_pkgs,
        })

    sensitive_touched = any(classified[p] for p in SENSITIVE_PREFIXES)
    missing_tests = bool(sensitive_prod_files) and not test_files_changed and inline_tests_added == 0

    return {
        "label": label,
        "files_changed": len(files),
        "second_reader_required": sensitive_touched,
        "classified": classified,
        "triggers": trigger_hits,
        "skipped_test_hits": skipped_test_hits,
        "new_dependencies": new_deps,
        "cargo_lock_changes": cargo_lock_changes,
        "d1_files": classified["D1"],
        "sensitive_prod_files": sensitive_prod_files,
        "test_files_changed": test_files_changed,
        "inline_tests_added": inline_tests_added,
        "missing_tests": missing_tests,
    }


def render_markdown(report: dict) -> str:
    lines: list[str] = []
    lines.append(f"## Second-reader checklist ({report['label']})")
    lines.append("")

    parts: list[str] = []
    for area in SENSITIVE_PREFIXES:
        count = len(report["classified"][area])
        if count:
            parts.append(f"`{area}` ({count})")
    if report["classified"]["Cargo.toml"]:
        parts.append(f"`Cargo.toml` ({len(report['classified']['Cargo.toml'])})")
    if report["classified"]["Cargo.lock"]:
        parts.append(f"`Cargo.lock` ({len(report['classified']['Cargo.lock'])})")
    if report["d1_files"]:
        parts.append(f"**D1** ({len(report['d1_files'])})")
    scope_detail = ", ".join(parts) if parts else "no sensitive/manifest/D1 paths"
    lines.append(f"- **Files changed:** {report['files_changed']} ({scope_detail})")
    lines.append(f"- **Second-reader required:** {'YES' if report['second_reader_required'] else 'NO'}")

    triggered: list[str] = []
    clean: list[str] = []

    if report["d1_files"]:
        block = [f"- [ ] **D1 files touched** ({len(report['d1_files'])} — requires owner word):"]
        for path in report["d1_files"]:
            block.append(f"  - `{path}`")
        triggered.append("\n".join(block))
    else:
        clean.append("- [x] D1 files — none touched")

    for key, title, _, _ in RUST_TRIGGERS:
        hits = report["triggers"][key]
        if hits:
            block = [f"- [ ] **{title}** ({len(hits)} hit{'s' if len(hits) != 1 else ''}):"]
            for hit in hits:
                tag = " (test)" if hit["in_test"] else ""
                block.append(f"  - `{hit['file']}:{hit['line']}`{tag}: `{hit['snippet']}`")
            triggered.append("\n".join(block))
        else:
            skipped = report["skipped_test_hits"].get(key, 0)
            note = f" ({skipped} in test code ignored)" if skipped else ""
            clean.append(f"- [x] {title} — 0 hits{note}")

    if report["new_dependencies"]:
        block = [f"- [ ] **New crate dependencies in `Cargo.toml`** ({len(report['new_dependencies'])}):"]
        for dep in report["new_dependencies"]:
            block.append(f"  - `{dep['file']}:{dep['line']}`: `{dep['crate']}` in `[{dep['section']}]`")
        triggered.append("\n".join(block))
    else:
        clean.append("- [x] New crate dependencies in `Cargo.toml` — none added")

    if report["cargo_lock_changes"]:
        block = [f"- [ ] **Changes to `Cargo.lock`** ({len(report['cargo_lock_changes'])} file{'s' if len(report['cargo_lock_changes']) != 1 else ''}):"]
        for item in report["cargo_lock_changes"]:
            pkg_note = ""
            if item["added_packages"]:
                shown = ", ".join(item["added_packages"][:5])
                more = f" (+{len(item['added_packages']) - 5} more)" if len(item["added_packages"]) > 5 else ""
                pkg_note = f"; added packages: {shown}{more}"
            block.append(f"  - `{item['file']}` (+{item['additions']}/-{item['deletions']} lines{pkg_note})")
        triggered.append("\n".join(block))
    else:
        clean.append("- [x] Changes to `Cargo.lock` — none")

    if report["missing_tests"]:
        block = [f"- [ ] **Tests alongside sensitive production changes** — missing ({len(report['sensitive_prod_files'])} production file{'s' if len(report['sensitive_prod_files']) != 1 else ''} changed, no test file or `#[test]` added):"]
        for path in report["sensitive_prod_files"]:
            block.append(f"  - `{path}`")
        triggered.append("\n".join(block))
    elif report["sensitive_prod_files"]:
        evidence: list[str] = []
        if report["test_files_changed"]:
            evidence.append(", ".join(f"`{p}`" for p in report["test_files_changed"][:4]))
        if report["inline_tests_added"]:
            evidence.append(f"{report['inline_tests_added']} inline `#[test]`")
        clean.append(f"- [x] Tests alongside sensitive production changes — present ({'; '.join(evidence)})")
    else:
        clean.append("- [x] Tests alongside sensitive production changes — n/a (no sensitive production `.rs` changed)")

    lines.append("")
    lines.append("### Triggered checks")
    if triggered:
        lines.extend(triggered)
    else:
        lines.append("_None — all static checks clean._")

    lines.append("")
    lines.append("### Clean checks")
    lines.extend(clean)
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only second-reader checklist and static diff audit for sensitive PRs."
    )
    parser.add_argument("--base", help="Base git revision (offline mode, requires --head)")
    parser.add_argument("--head", help="Head git revision (offline mode, requires --base)")
    parser.add_argument("--pr", type=int, help="GitHub pull request number (uses gh)")
    parser.add_argument("--repo", default=os.environ.get("SPECTE_REPO", "Amperstrand/specte-rs"),
                        help="GitHub repository for --pr (default: SPECTE_REPO or Amperstrand/specte-rs)")
    parser.add_argument("--cwd", type=Path, default=Path("."),
                        help="Git checkout directory for --base/--head (default: current directory)")
    parser.add_argument("--json", action="store_true", help="Emit JSON report instead of Markdown")
    parser.add_argument("--out", type=Path, help="Write report to FILE instead of stdout")
    args = parser.parse_args(argv)

    git_bin = os.environ.get("GIT_BIN", "git")
    gh_bin = os.environ.get("GH_BIN", "gh")

    if args.pr is not None and (args.base or args.head):
        parser.error("use either --pr or --base/--head, not both")
    if args.pr is None and not (args.base and args.head):
        parser.error("specify --base <rev> --head <rev>, or --pr <N>")

    try:
        if args.pr is not None:
            meta_res = run_cmd([gh_bin, "pr", "view", str(args.pr), "-R", args.repo,
                                "--json", "number,title,baseRefName,headRefName,headRefOid"])
            if meta_res.returncode != 0:
                raise RuntimeError(f"gh pr view #{args.pr} failed: {(meta_res.stderr or meta_res.stdout).strip()}")
            meta = json.loads(meta_res.stdout)
            diff_res = run_cmd([gh_bin, "pr", "diff", str(args.pr), "-R", args.repo])
            if diff_res.returncode != 0:
                raise RuntimeError(f"gh pr diff #{args.pr} failed: {(diff_res.stderr or diff_res.stdout).strip()}")
            short_head = str(meta.get("headRefOid", ""))[:12]
            label = f"PR #{args.pr}" + (f" `{short_head}`" if short_head else "")
            report = audit(diff_res.stdout, label=label, blob_reader=None)
        else:
            cwd = args.cwd.resolve()
            diff_text, compare_base = resolve_git_diff(git_bin, cwd, args.base, args.head)
            label = f"`{args.base}..{args.head}`"

            def reader(side: str, path: str) -> str | None:
                rev = compare_base if side == "base" else args.head
                return git_blob(git_bin, cwd, rev, path)

            report = audit(diff_text, label=label, blob_reader=reader)
    except (RuntimeError, ValueError, OSError) as err:
        print(f"second_reader: {err}", file=sys.stderr)
        return 2

    output = (json.dumps(report, indent=2) + "\n") if args.json else render_markdown(report)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
