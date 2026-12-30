#!/usr/bin/env python3
"""What tools/lanes.py writes: the row of a worktree, and what it says of a source it could not ask.

  .venv/bin/python tools/test_lanes.py

A repository made for the purpose: a `main`, a bare remote called `origin`, and a second worktree
on a branch of its own. The page is written by `main()` on that repository alone (`gh` answered by
a failure; the remote a directory, or a path that does not exist), so that nothing leaves the host
and no worktree of this host is read. #587: the tool kept the newline that `git log` appends to
every subject; a subject shorter than sixty characters kept it past the cut at sixty, and the row
of that worktree came out split in two. #591: under `--no-fetch` the tool still asked the remote,
and a source that did not answer was printed as empty.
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
GH = "gh is not run by this test"  # the stderr of the stub of `gh`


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


def section(text: str, title: str) -> str:
    """What a section of the page holds, between its title and the next one."""
    return text.split(f"## {title}", 1)[1].split("\n## ", 1)[0].strip()


def flags(text: str) -> list[str]:
    return [l[2:] for l in section(text, "Flags").splitlines() if l.startswith("- ")]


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
        self.ran: list[list[str]] = []
        run = subprocess.run

        def no_gh(cmd, *args, **kwargs):
            cmd = list(cmd)
            self.ran.append(cmd)
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, 1, "", GH)
            # no command of the tool runs outside the repository made for the purpose
            self.assertIn("cwd", kwargs, cmd)
            where = Path(kwargs["cwd"]).resolve()
            self.assertTrue(where.is_relative_to(self.repo.parent.resolve()), cmd)
            return run(cmd, *args, **kwargs)

        patcher = mock.patch.object(lanes.subprocess, "run", no_gh)
        patcher.start()
        self.addCleanup(patcher.stop)

    def page(self, fetch: bool = False) -> str:
        # `git()` and `git_rc()` of the tool bind ROOT as a default argument, so ROOT is not patched
        # here: a call that names no directory is sent to the repository made for the purpose.
        def here(fn):
            return lambda *args, cwd=None: fn(*args, cwd=cwd or self.repo)

        self.ran.clear()
        out = io.StringIO()
        with mock.patch.object(lanes, "git", here(lanes.git)), \
                mock.patch.object(lanes, "git_rc", here(lanes.git_rc)), \
                mock.patch.object(sys, "argv", ["lanes.py"] + ([] if fetch else ["--no-fetch"])), \
                contextlib.redirect_stdout(out):
            lanes.main()
        return out.getvalue()

    def rows(self, text: str) -> list[str]:
        table = text.split("## Worktrees", 1)[1].split("\n\n", 2)[1]
        return [line for line in table.splitlines() if line.startswith("| `")]

    def asked(self, *words: str) -> list[list[str]]:
        """The commands the tool ran for the last page that name one of these words."""
        return [c for c in self.ran if set(c) & set(words)]

    def remote_gone(self) -> None:
        """The remote points to a path that does not exist: asked, it does not answer."""
        git("remote", "set-url", "origin", str(self.repo.parent / "gone.git"), cwd=self.repo)

    def gone_reason(self) -> str:
        """The first line of what `git` prints when it is asked that remote."""
        r = subprocess.run(["git", "ls-remote", "--heads", "origin"], cwd=self.repo,
                           capture_output=True, text=True)
        return r.stderr.strip().splitlines()[0]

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

    def test_no_fetch_asks_no_remote(self) -> None:
        self.remote_gone()
        git("update-ref", "refs/remotes/origin/lane/one", "lane/one", cwd=self.repo)
        text = self.page()
        self.assertEqual([], self.asked("fetch", "ls-remote"),
                         "under --no-fetch the tool asked the remote")
        self.assertIn("| `lane/one` | 1 / 0 |", section(text, "Branches on the remote"),
                      "the tracking ref of the branch is not in the table of the remote")
        self.assertEqual([], [f for f in flags(text) if "is not on the remote" in f], flags(text))
        git("update-ref", "-d", "refs/remotes/origin/lane/one", cwd=self.repo)
        text = self.page()
        self.assertEqual([], self.asked("fetch", "ls-remote"))
        self.assertEqual(1, len([f for f in flags(text) if "is not on the remote" in f]),
                         flags(text))

    def test_a_remote_that_does_not_answer_is_not_read(self) -> None:
        self.remote_gone()
        why = self.gone_reason()
        text = self.page(fetch=True)
        self.assertEqual(f"not read: the remote `origin` did not answer ({why})",
                         section(text, "Branches on the remote"))
        self.assertEqual([], [f for f in flags(text) if "is not on the remote" in f], flags(text))
        self.assertEqual(
            [f"the remote was not read ({why}): the branches on it are not judged."], flags(text))

    def test_a_gh_that_does_not_answer_is_not_read(self) -> None:
        git("push", "-q", "origin", "lane/one", cwd=self.repo)
        text = self.page()
        self.assertTrue(any(c[0] == "gh" for c in self.ran), "under --no-fetch `gh` is not asked")
        self.assertEqual(f"not read: `gh` did not answer ({GH})",
                         section(text, "Open pull requests"))
        self.assertRegex(text, r"(?m)^\| `lane/one` \| 1 / 0 \| not read \|$")
        self.assertEqual([], [f for f in flags(text) if "pull request" in f], flags(text))

    def test_gh_not_read_a_worktree_is_still_flagged_for_its_branch(self) -> None:
        # `lane/one` is ahead and not on the remote: known without `gh`. A pull request is not.
        text = self.page()
        self.assertEqual([f"`wt-lane` is on `lane/one`, 1 ahead of `origin/main`; "
                          "the branch is not on the remote "
                          "(the pull requests were not read)."], flags(text))

    def test_a_tracking_ref_whose_short_name_is_lengthened_stays_listed(self) -> None:
        # A local branch named like the short name of a tracking ref makes git lengthen the latter:
        # `%(refname:short)` prints `remotes/origin/lane/one`, and a test of the prefix
        # `origin/` drops it.
        self.remote_gone()
        git("update-ref", "refs/remotes/origin/lane/one", "lane/one", cwd=self.repo)
        git("branch", "origin/lane/one", "lane/one", cwd=self.repo)
        text = self.page()
        self.assertIn("| `lane/one` | 1 / 0 |", section(text, "Branches on the remote"),
                      "the tracking ref left the table of the remote")
        self.assertEqual([], [f for f in flags(text) if "is not on the remote" in f], flags(text))

    def test_the_page_says_when_the_remote_is_its_tracking_refs(self) -> None:
        git("update-ref", "refs/remotes/origin/lane/one", "lane/one", cwd=self.repo)
        said = [l for l in section(self.page(), "Branches on the remote").splitlines()
                if l.startswith("Read from")]
        self.assertEqual(["Read from the tracking refs `refs/remotes/origin/*` as they are "
                          "(--no-fetch: no `git` command asked the remote); a branch deleted or "
                          "renamed on the remote stays listed until a fetch prunes it."], said)
        self.assertNotIn("Read from the tracking refs", self.page(fetch=True))

    def test_tracking_refs_that_cannot_be_read_are_not_read(self) -> None:
        # The tracking refs are a source like the remote is: asked and not answered, the remote
        # is `not read`, never empty, and no worktree is judged against it.
        why = "fatal: not a git repository (or any of the parent directories): .git"
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "refs/remotes/origin" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        section_ = section(text, "Branches on the remote")
        expected = f"not read: the tracking refs `refs/remotes/origin/*` could not be read ({why})"
        self.assertEqual(expected, section_)
        self.assertEqual(
            [f"the remote was not read ({why}): the branches on it are not judged."], flags(text))

    def test_an_answer_of_gh_that_is_not_a_list_of_pull_requests_is_not_read(self) -> None:
        for answer in ("null", "{}", "[1]"):
            done = subprocess.CompletedProcess(["gh"], 0, answer, "")
            with mock.patch.object(lanes.subprocess, "run", return_value=done):
                self.assertEqual((None, "its answer is not a list of pull requests"),
                                 lanes.pull_requests(), answer)
        done = subprocess.CompletedProcess(["gh"], 0, "[]", "")
        with mock.patch.object(lanes.subprocess, "run", return_value=done):
            self.assertEqual(([], ""), lanes.pull_requests())


if __name__ == "__main__":
    unittest.main()
