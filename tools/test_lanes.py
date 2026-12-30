#!/usr/bin/env python3
"""What tools/lanes.py writes: the row of a worktree, and what it says of a source it could not ask.

  .venv/bin/python tools/test_lanes.py

A repository made for the purpose: a `main`, a bare remote called `origin`, and a second worktree
on a branch of its own. The page is written by `main()` on that repository alone (`gh` answered by
a failure; the remote a directory, or a path that does not exist), so that nothing leaves the host
and no worktree of this host is read. #587: the tool kept the newline that `git log` appends to
every subject; a subject shorter than sixty characters kept it past the cut at sixty, and the row
of that worktree came out split in two. #591: under `--no-fetch` the tool still asked the remote,
and a source that did not answer was printed as empty. #597: a command of `git` that failed was
printed as an empty answer (a fetch that failed said nothing; a worktree whose files could not be
read was said clean). #618: a clean worktree printed `- ago`, and the time of a pull request was
printed without its zone.
"""
from __future__ import annotations

import contextlib
import io
import json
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
ROW = r"^\| `wt-lane` \| `lane/one` \| {} / 0 \| 0 / 0 \| - \| \d\d-\d\d \d\d:\d\dZ "
HEADER = ("| worktree | branch | ahead / behind `origin/main` | modified / untracked | dirty files "
          "last touched | last commit |")
GH = "gh is not run by this test"  # the stderr of the stub of `gh`
# Full forms only: --git-d, -c core.worktree=<...> or GIT_DIR in env= passes the stub: a guard of a
# mistake, not of intent.
ANOTHER_REPOSITORY = ("-C", "--git-dir", "--work-tree")  # the arguments of `git` that name one
NOT_FETCHED = ("the remote was not fetched ({}): the ahead / behind of every row is as of "
               "the last fetch.")
NOT_ON_REMOTE = ("`wt-lane` is on `lane/one`, 1 ahead of `origin/main`; the branch is not on the "
                 "remote (the pull requests were not read).")  # its flag when `gh` is not read
WRITTEN = r"^Written by `tools/lanes\.py` at \S+ "  # the start of the second line of the page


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
        bound = self.repo.parent.resolve()

        def no_gh(cmd, *args, **kwargs):
            cmd = list(cmd)
            self.ran.append(cmd)
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, 1, "", GH)
            # No command of the tool reaches outside the repository made for the purpose: neither by
            # an argument that names another repository, nor by the directory it runs in (#616).
            command = " ".join(cmd)
            self.assertEqual([], [a for a in cmd[1:] if a.split("=")[0] in ANOTHER_REPOSITORY],
                             f"{command}: an argument names a repository of its own")
            self.assertIn("cwd", kwargs, f"{command}: names no directory; it would run in the "
                                         f"one of the test, not under {bound}")
            where = Path(kwargs["cwd"]).resolve()
            self.assertTrue(where.is_relative_to(bound),
                            f"{command}: runs in {where}, not under {bound}")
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
        # the fetch failed too, for real: said first, as #597 asks
        self.assertEqual([NOT_FETCHED.format(why),
                          f"the remote was not read ({why}): the branches on it are not judged."],
                         flags(text))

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

    def test_a_fetch_that_fails_is_said_on_the_page(self) -> None:
        # The fetch is asked first, and its failure was thrown away: the page was written from the
        # refs of the last fetch that succeeded, as if they were the remote's. Still written, from
        # the refs as they are; one line under the title and one flag say so; nothing else changes.
        why = "fatal: Could not read from remote repository."
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "fetch" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        said = NOT_FETCHED.format(why)
        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page(fetch=True)
        # the rest of the page is that of a fetch that answered, but for the flag
        rest = text.replace(f"- {said}\n", "")
        self.assertEqual(rest.split("## Worktrees", 1)[1],
                         self.page(fetch=True).split("## Worktrees", 1)[1])
        title = text.splitlines()[:5]
        self.assertRegex(title[2], WRITTEN + r"`origin/main` is `\S+ .+`\. Not hand-edited\.$")
        self.assertEqual(["# Lanes, generated from live state", "", "The" + said[3:], ""],
                         [title[0], title[1], title[3], title[4]])
        self.assertEqual([said, NOT_ON_REMOTE], flags(text))

    def test_files_of_a_worktree_that_cannot_be_read_are_not_read(self) -> None:
        # The files of a worktree are a source: asked and not answered, the row says `not read`,
        # never `0 / 0`; one flag names the worktree; no flag judges its uncommitted work.
        why = "fatal: not a git repository: /no/such/.git"
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "status" in cmd and Path(kwargs.get("cwd", ".")).resolve() == self.lane.resolve():
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        self.assertRegex(next(r for r in self.rows(text) if "`lane/one`" in r),
                         r"^\| `wt-lane` \| `lane/one` \| 1 / 0 \| not read / not read \| - \| "
                         r"\d\d-\d\d \d\d:\d\dZ " + re.escape(SHORT) + r" \|$")
        self.assertEqual([f"`wt-lane` is on `lane/one`: its files could not be read ({why}).",
                          NOT_ON_REMOTE], flags(text))

    def test_local_branches_that_cannot_be_read_are_not_read(self) -> None:
        # The local branches are a source: asked and not answered, the section says `not read`,
        # never `none`, and a branch ahead (`lane/two`, with no worktree) is not judged.
        git("branch", "lane/two", "lane/one", cwd=self.repo)
        why = "fatal: not a git repository (or any of the parent directories): .git"
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "for-each-ref" in cmd and "refs/heads" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        self.assertEqual(f"not read: the local branches could not be read ({why})",
                         section(text, "Local branches without a worktree"))
        self.assertEqual([NOT_ON_REMOTE, f"the local branches could not be read ({why})."],
                         flags(text))

    def test_worktrees_that_cannot_be_read_are_not_read(self) -> None:
        # The list of the worktrees is a source: asked and not answered, its section says `not
        # read`, never a table without a row. Which branches have a worktree is then not known:
        # the section of the local branches says so too, and a branch ahead (`lane/two`) is not
        # said to have no worktree. One flag by source: the one of the worktrees.
        git("branch", "lane/two", "lane/one", cwd=self.repo)
        why = "fatal: not a git repository: /no/such/.git"
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "worktree" in cmd and "list" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        self.assertEqual(f"not read: the worktrees of this repository could not be read ({why})",
                         section(text, "Worktrees"))
        # no worktree was read, so the lane has no flag of its own either
        flag = f"the worktrees of this repository could not be read ({why})."
        self.assertEqual([flag], flags(text),
                         "a branch was judged against worktrees that were not read")
        said = ("not read: which branches have a worktree is not known (the worktrees could not be "
                f"read: {why})")
        self.assertEqual(said, section(text, "Local branches without a worktree"))

    def test_an_origin_main_that_cannot_be_read_is_not_read(self) -> None:
        # `origin/main` of the first line is a read of `git`: not answered, the line says so, and
        # never nothing (the row says it; no flag, as the decision says).
        why = ("fatal: ambiguous argument 'origin/main': unknown revision or path not in the "
               "working tree.")
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "log" in cmd and "origin/main" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        self.assertRegex(text.splitlines()[2],
                         WRITTEN + r"`origin/main` is not read \(" + re.escape(why)
                         + r"\)\. Not hand-edited\.$")
        self.assertEqual([NOT_ON_REMOTE], flags(text))

    def test_a_last_commit_that_cannot_be_read_says_so_on_its_row(self) -> None:
        # The last commit of a worktree is a read of `git`: not answered, its cell says `not read`;
        # the row says it, and no flag does.
        why = "fatal: bad default revision 'HEAD'"
        stub = lanes.subprocess.run  # the stub of `gh`

        def broken(cmd, *args, **kwargs):
            if "log" in cmd and Path(kwargs.get("cwd", ".")).resolve() == self.lane.resolve():
                return subprocess.CompletedProcess(cmd, 128, "", why)
            return stub(cmd, *args, **kwargs)

        with mock.patch.object(lanes.subprocess, "run", broken):
            text = self.page()
        self.assertEqual("| `wt-lane` | `lane/one` | 1 / 0 | 0 / 0 | - | not read |",
                         next(r for r in self.rows(text) if "`lane/one`" in r))
        self.assertEqual([NOT_ON_REMOTE], flags(text))

    def test_a_clean_worktree_says_dash_alone_and_the_column_says_whose_time_it_is(self) -> None:
        # The time is that of the dirty files alone. `-` is not a time, and took " ago" after it: on
        # a worktree without a dirty file the cell is `-` and nothing after it (#618). With one: how
        # long ago. The header of the column says what the time is.
        (self.lane / "d.txt").write_text("d.txt", encoding="utf-8")
        text = self.page()
        rows = self.rows(text)
        self.assertRegex(next(r for r in rows if "`main`" in r),
                         r"^\| `repo` \| `main` \| 0 / 0 \| 0 / 0 \| - \| \d\d-\d\d \d\d:\d\dZ "
                         r"the first commit \|$")
        self.assertRegex(next(r for r in rows if "`lane/one`" in r),
                         r"^\| `wt-lane` \| `lane/one` \| 1 / 0 \| 0 / 1 \| \d+ min ago \| "
                         r"\d\d-\d\d \d\d:\d\dZ " + re.escape(SHORT) + r" \|$")
        self.assertIn(HEADER, text.splitlines())

    def test_the_time_of_a_pull_request_keeps_its_zone(self) -> None:
        # `gh` gives `2026-12-30T03:06:31Z`; the row cut it at sixteen characters, and the zone went
        # with the seconds, where every other time of the page ends in `Z`. Otherwise: as given.
        cases = (("2026-12-30T03:06:31Z", "2026-12-30T03:06Z"),
                 ("2026-12-30T03:06:31", "2026-12-30T03:06:31"),
                 ("2026-12-30T03:06:31+01:00", "2026-12-30T03:06:31+01:00"))
        for given, printed in cases:
            with self.subTest(given=given):
                stub = lanes.subprocess.run  # the stub of `gh`
                prs = [{"number": 7, "headRefName": "lane/one", "title": "a pull request",
                        "updatedAt": given}]

                def answered(cmd, *args, **kwargs):
                    if cmd[0] == "gh":
                        return subprocess.CompletedProcess(cmd, 0, json.dumps(prs), "")
                    return stub(cmd, *args, **kwargs)

                with mock.patch.object(lanes.subprocess, "run", answered):
                    text = self.page()
                self.assertEqual(["| PR | branch | updated | title |", "|---|---|---|---|",
                                  f"| #7 | `lane/one` | {printed} | a pull request |"],
                                 section(text, "Open pull requests").splitlines())


if __name__ == "__main__":
    unittest.main()
