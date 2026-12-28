#!/usr/bin/env python3
"""What tools/lanes.py writes of a worktree whose last commit has a short subject.

  .venv/bin/python tools/test_lanes.py

A repository made for the purpose: a `main`, a bare remote called `origin`, and a second worktree
on a branch of its own. The page is written by `main()` on that repository alone (`--no-fetch`;
`gh` answered by a failure; the remote a directory), so that nothing leaves the host and no
worktree of this host is read. #587: the tool kept the newline that `git log` appends to every
subject; a subject shorter than sixty characters kept it past the cut at sixty, and the row of
that worktree came out split in two.
"""
from __future__ import annotations

import contextlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import lanes  # noqa: E402

SHORT = "a lane whose last commit is short"  # 33 characters
LONG = "the row of a worktree stays one line, whatever the length of the subject of its last commit"
ROW = r"^\| `wt-lane` \| `lane/one` \| {} / 0 \| 0 / 0 \| - ago \| \d\d-\d\d \d\d:\d\dZ "


def git(*args: str, cwd: Path) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout


def commit(cwd: Path, subject: str, name: str) -> None:
    (cwd / name).write_text(name, encoding="utf-8")
    git("add", name, cwd=cwd)
    git("-c", "user.name=lanes-test", "-c", "user.email=lanes-test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", subject, cwd=cwd)


class ThePage(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="lanes-test-")
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git("init", "-q", "-b", "main", cwd=self.repo)
        commit(self.repo, "the first commit", "a.txt")
        bare = base / "remote.git"
        bare.mkdir()
        git("init", "-q", "--bare", cwd=bare)
        git("remote", "add", "origin", str(bare), cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        self.lane = base / "wt-lane"
        git("worktree", "add", "-q", "-b", "lane/one", str(self.lane), cwd=self.repo)
        commit(self.lane, SHORT, "b.txt")
        run = subprocess.run

        def no_gh(cmd, *args, **kwargs):
            cmd = list(cmd)
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, 1, "", "gh is not run by this test")
            return run(cmd, *args, **kwargs)

        patcher = mock.patch.object(lanes.subprocess, "run", no_gh)
        patcher.start()
        self.addCleanup(patcher.stop)

    def page(self) -> str:
        # `git()` of the tool binds ROOT as a default argument, so ROOT is not patched here:
        # a call that names no directory is sent to the repository made for the purpose.
        git_of_the_tool = lanes.git

        def git_here(*args, cwd=None):
            return git_of_the_tool(*args, cwd=cwd or self.repo)

        out = io.StringIO()
        with mock.patch.object(lanes, "git", git_here), \
                mock.patch.object(sys, "argv", ["lanes.py", "--no-fetch"]), \
                contextlib.redirect_stdout(out):
            lanes.main()
        return out.getvalue()

    def rows(self, text: str) -> list[str]:
        table = text.split("## Worktrees", 1)[1].split("\n\n", 2)[1]
        return [line for line in table.splitlines() if line.startswith("| `")]

    def test_a_short_subject_stays_on_its_row(self) -> None:
        text = self.page()
        self.assertNotIn("\n |\n", text, "a row of the table of the worktrees is split in two")
        rows = self.rows(text)
        self.assertEqual(2, len(rows), rows)
        row = next(r for r in rows if "`lane/one`" in r)
        self.assertRegex(row, ROW.format("1") + re.escape(SHORT) + r" \|$", row)

    def test_a_long_subject_is_cut_at_sixty(self) -> None:
        commit(self.lane, LONG, "c.txt")
        row = next(r for r in self.rows(self.page()) if "`lane/one`" in r)
        self.assertRegex(row, ROW.format("2") + re.escape(LONG[:60]) + r" \|$", row)


if __name__ == "__main__":
    unittest.main()
