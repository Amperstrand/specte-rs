#!/usr/bin/env python3
"""The lanes of this repository on this host, generated from live state (never hand-written).

  python3 tools/lanes.py                                   # the status, as markdown
  python3 tools/lanes.py --no-fetch                        # the same, from the refs as they are: no `git` command asks the remote; `gh` still is
  python3 tools/lanes.py --write docs/coordination/STATUS.md   # the same, into that file

One line per worktree: its branch, how far it is ahead of and behind origin/main, how many
files are modified or uncommitted, when it was last touched. Then the branches without a
worktree, the branches on the remote, and the open pull requests (`gh` when it is logged in).
Under `--no-fetch` no `git` command asks the remote (`gh` still is): the branches on it are its
tracking refs, as they are, and the page says so. A source that could not be asked, the remote
or `gh`, is said `not read`, with the reason, never `none`, and nothing is judged against it.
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


def git_rc(*args: str, cwd: Path = ROOT) -> tuple[int, str, str]:
    """`git()`, and the return code and the stderr with it: a source that did not answer is not one that answered nothing."""
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def reason(returncode: int, stderr: str) -> str:
    """Why a command that did not answer is not read: the first line of its stderr, or its exit status."""
    return (stderr.strip().splitlines() or [f"exit status {returncode}"])[0]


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


def pull_requests() -> tuple[list[dict] | None, str]:
    """The open pull requests as `gh` lists them; (None, the reason) when `gh` did not answer."""
    try:
        r = subprocess.run(["gh", "pr", "list", "--state", "open", "--json", "number,headRefName,title,updatedAt"],
                           cwd=ROOT, capture_output=True, text=True, timeout=30)
    except Exception as e:
        return None, (str(e) or type(e).__name__).splitlines()[0]
    if r.returncode != 0:
        return None, reason(r.returncode, r.stderr)
    try:
        prs = json.loads(r.stdout or "[]")
    except ValueError as e:
        return None, f"its answer is not JSON ({e})"
    if isinstance(prs, list) and all(isinstance(p, dict) for p in prs):
        return prs, ""
    return None, "its answer is not a list of pull requests"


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

    # The branches on the remote, read once: under --no-fetch the tracking refs as they are, by their full names
    # (a short one is lengthened when something local is named like it; origin/HEAD is not a branch); otherwise
    # the remote itself.
    remote_heads: set[str] | None
    remote_reason: str
    if a.no_fetch:
        code, tracked, err = git_rc("for-each-ref", "refs/remotes/origin", "--format=%(refname)")
        prefix = "refs/remotes/origin/"
        heads = {n[len(prefix):] for n in tracked.splitlines() if n.startswith(prefix) and n != prefix + "HEAD"}
        remote_heads, remote_reason = (heads, "") if code == 0 else (None, reason(code, err))
    else:
        code, listed, err = git_rc("ls-remote", "--heads", "origin")
        remote_heads = {l.split("\t")[1].removeprefix("refs/heads/") for l in listed.splitlines() if "\t" in l} if code == 0 else None
        remote_reason = "" if code == 0 else reason(code, err)
    prs, gh_reason = pull_requests()
    with_pr = {p["headRefName"]: p for p in prs or []}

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
        branch = info.get("branch", "detached").removeprefix("refs/heads/")
        names.add(branch)
        ab = git("rev-list", "--left-right", "--count", "HEAD...origin/main", cwd=path).split()
        ahead, behind = (ab[0], ab[1]) if len(ab) == 2 else ("?", "?")
        mod, unt = counts(path)
        commit = git("log", "-1", "--format=%ct%x09%s", cwd=path).rstrip("\n").split("\t", 1)
        when = time.strftime("%m-%d %H:%MZ", time.gmtime(int(commit[0]))) if commit and commit[0].isdigit() else "?"
        touched = last_touched(path, dirty_paths(path))
        out.append(f"| `{path.name}` | `{branch}` | {ahead} / {behind} | {mod} / {unt} | {age(touched)} ago | {when} {commit[1][:60] if len(commit) > 1 else ''} |")
        if ahead not in ("0", "?") and branch not in ("main", "detached") and remote_heads is not None and branch not in remote_heads:
            if prs is None:
                flags.append(f"`{path.name}` is on `{branch}`, {ahead} ahead of `origin/main`; the branch is not on the remote (the pull requests were not read).")
            elif branch not in with_pr:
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
    if a.no_fetch and remote_heads is not None:
        out += ["Read from the tracking refs `refs/remotes/origin/*` as they are (--no-fetch: no `git` command asked the "
                "remote); a branch deleted or renamed on the remote stays listed until a fetch prunes it.", ""]
    if remote_heads is None:
        not_read = ("the tracking refs `refs/remotes/origin/*` could not be read" if a.no_fetch
                    else "the remote `origin` did not answer")
        out.append(f"not read: {not_read} ({remote_reason})")
        flags.append(f"the remote was not read ({remote_reason}): the branches on it are not judged.")
    else:
        rows = []
        for h in sorted(remote_heads):
            if h == "main":
                continue
            ab = git("rev-list", "--left-right", "--count", f"origin/{h}...origin/main").split()
            ahead, behind = (ab[0], ab[1]) if len(ab) == 2 else ("?", "?")
            pr = with_pr.get(h)
            rows.append(f"| `{h}` | {ahead} / {behind} | " + ("not read" if prs is None else f"#{pr['number']}" if pr else "no pull request") + " |")
            if prs is not None and not pr and ahead not in ("0", "?"):
                flags.append(f"`origin/{h}` is {ahead} ahead of `origin/main` with no pull request.")
        out += (["| branch | ahead / behind | pull request |", "|---|---|---|"] + rows) if rows else ["none"]

    out += ["", "## Open pull requests", ""]
    if prs is None:
        out.append(f"not read: `gh` did not answer ({gh_reason})")
    elif prs:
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
