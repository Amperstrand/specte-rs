#!/usr/bin/env python3
"""The lanes of this repository on this host, generated from live state (never hand-written).

  python3 tools/lanes.py                                   # the status, as markdown
  python3 tools/lanes.py --no-fetch                        # the same, from the refs as they are
  python3 tools/lanes.py --write docs/coordination/STATUS.md   # the same, into that file

One line per worktree: its branch, how far it is ahead of and behind origin/main, how many
files are modified or uncommitted, when it was last touched. Then the branches without a
worktree, the branches on the remote, and the open pull requests (`gh` when it is logged in).
At the end the flags a coordinator acts on: uncommitted work that has been sitting for hours,
a branch that carries commits nobody has pushed or offered as a pull request.

Reads git and the working trees. Writes only the file `--write` names, and the remote-tracking
refs when it fetches. It starts no process in any worktree and judges nothing.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STALE_HOURS = 6


def git(*args: str, cwd: Path = ROOT) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def counts(cwd: Path) -> tuple[int, int]:
    lines = [l for l in git("status", "--porcelain", cwd=cwd).splitlines() if l.strip()]
    return len([l for l in lines if not l.startswith("??")]), len([l for l in lines if l.startswith("??")])


def last_touched(cwd: Path, paths: list[str]) -> float | None:
    newest = None
    for rel in paths:
        p = cwd / rel.rstrip("/ ")
        try:
            m = max((f.lstat().st_mtime for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()), default=None)
        except OSError:
            m = None
        if m and (newest is None or m > newest):
            newest = m
    return newest


def dirty_paths(cwd: Path) -> list[str]:
    return [l[3:].strip() for l in git("status", "--porcelain", cwd=cwd).splitlines() if l.strip()]


def pr_heads() -> set[str]:
    """Head branches of the open pull requests (empty when `gh` is not usable)."""
    try:
        r = subprocess.run(["gh", "pr", "list", "--state", "open", "--json", "headRefName"],
                           cwd=ROOT, capture_output=True, text=True, timeout=30)
        return {p["headRefName"] for p in json.loads(r.stdout or "[]")} if r.returncode == 0 else set()
    except Exception:
        return set()


def age(t: float | None) -> str:
    if t is None:
        return "-"
    h = (time.time() - t) / 3600
    return "%.0f min" % (h * 60) if h < 1 else "%.1f h" % h


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write")
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args()
    if not a.no_fetch:
        git("fetch", "origin", "-q", "--prune")

    out: list[str] = []
    now = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    head = git("log", "--oneline", "-1", "origin/main").strip()
    out += ["# Lanes, generated from live state", "",
            f"Written by `tools/lanes.py` at {now}. `origin/main` is `{head}`. Not hand-edited.", ""]
    flags: list[str] = []

    out += ["## Worktrees", "", "| worktree | branch | ahead / behind `origin/main` | modified / untracked | last touched | last commit |",
            "|---|---|---|---|---|---|"]
    blocks = [b for b in git("worktree", "list", "--porcelain").split("\n\n") if b.strip()]
    names = set()
    for b in blocks:
        info: dict[str, str] = {}
        for l in b.splitlines():
            if l.strip():
                k, _, v = l.partition(" ")
                info[k] = v
        path = Path(info.get("worktree", ""))
        if not path.is_dir():
            continue
        branch = info.get("branch", "detached").replace("refs/heads/", "")
        names.add(branch)
        ab = git("rev-list", "--left-right", "--count", "HEAD...origin/main", cwd=path).split()
        ahead, behind = (ab[0], ab[1]) if len(ab) == 2 else ("?", "?")
        mod, unt = counts(path)
        commit = git("log", "-1", "--format=%ct%x09%s", cwd=path).rstrip("\n").split("\t", 1)
        when = time.strftime("%m-%d %H:%MZ", time.gmtime(int(commit[0]))) if commit and commit[0].isdigit() else "?"
        touched = last_touched(path, dirty_paths(path))
        out.append(f"| `{path.name}` | `{branch}` | {ahead} / {behind} | {mod} / {unt} | {age(touched)} ago | {when} {commit[1][:60] if len(commit) > 1 else ''} |")
        remote = git("ls-remote", "--heads", "origin", branch).strip() if branch not in ("main", "detached") else ""
        if ahead not in ("0", "?") and branch not in ("main", "detached") and not remote and branch not in pr_heads():
            flags.append(f"`{path.name}` is on `{branch}`, {ahead} ahead of `origin/main`; the branch is not on the remote and has no pull request.")
        if mod or unt:
            if touched and time.time() - touched > STALE_HOURS * 3600:
                flags.append(f"`{path.name}` (`{branch}`) holds {mod + unt} uncommitted files, last touched {age(touched)} ago.")

    out += ["", "## Local branches without a worktree", ""]
    rows = []
    for l in git("for-each-ref", "refs/heads", "--format=%(refname:short)%09%(objectname:short)%09%(upstream:short)%09%(upstream:track)").splitlines():
        name, sha, up, track = (l.split("\t") + ["", "", "", ""])[:4]
        if name in names:
            continue
        ab = git("rev-list", "--left-right", "--count", f"{name}...origin/main").split()
        ahead, behind = (ab[0], ab[1]) if len(ab) == 2 else ("?", "?")
        rows.append(f"| `{name}` | `{sha}` | {up or '-'} {track} | {ahead} / {behind} |")
        if ahead not in ("0", "?") and name != "main":
            flags.append(f"local branch `{name}` is {ahead} ahead of `origin/main` and has no worktree.")
    out += (["| branch | tip | upstream | ahead / behind |", "|---|---|---|---|"] + rows) if rows else ["none"]

    out += ["", "## Branches on the remote", ""]
    heads = [l.split("\t")[1].replace("refs/heads/", "") for l in git("ls-remote", "--heads", "origin").splitlines() if "\t" in l]
    prs: list[dict] = []
    try:
        r = subprocess.run(["gh", "pr", "list", "--state", "open", "--json", "number,headRefName,title,updatedAt"],
                           cwd=ROOT, capture_output=True, text=True, timeout=30)
        if r.returncode == 0:
            prs = json.loads(r.stdout or "[]")
    except Exception:
        prs = []
    with_pr = {p["headRefName"]: p for p in prs}
    rows = []
    for h in sorted(heads):
        if h == "main":
            continue
        ab = git("rev-list", "--left-right", "--count", f"origin/{h}...origin/main").split()
        ahead, behind = (ab[0], ab[1]) if len(ab) == 2 else ("?", "?")
        pr = with_pr.get(h)
        rows.append(f"| `{h}` | {ahead} / {behind} | " + (f"#{pr['number']}" if pr else "no pull request") + " |")
        if not pr and ahead not in ("0", "?"):
            flags.append(f"`origin/{h}` is {ahead} ahead of `origin/main` with no pull request.")
    out += (["| branch | ahead / behind | pull request |", "|---|---|---|"] + rows) if rows else ["none"]

    out += ["", "## Open pull requests", ""]
    if prs:
        out += ["| PR | branch | updated | title |", "|---|---|---|---|"]
        out += [f"| #{p['number']} | `{p['headRefName']}` | {p['updatedAt'][:16]} | {p['title'][:70]} |" for p in prs]
    else:
        out.append("none")

    out += ["", "## Flags", ""]
    out += [f"- {f}" for f in flags] or ["none."]
    out.append("")
    text = "\n".join(out)
    if a.write:
        Path(a.write).write_text(text, encoding="utf-8")
        print(f"wrote {a.write} ({len(out)} lines, {len(flags)} flags)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
