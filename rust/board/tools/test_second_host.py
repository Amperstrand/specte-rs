"""The command of the second host, held to what it promises: the commit goes and not the working
tree, a script of the shell takes from its arguments nothing but characters that are checked,
the build is the one of `build_image.py` in a container and a build directory that is new, and
the status is the one of the tool there.

By hand, as the tests of the tools of the board are:

    python3 rust/board/tools/test_second_host.py

Nothing is sent and nothing is built here: no second host is needed for what these hold.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import second_host  # noqa: E402

COMMIT = "0123456789abcdef0123456789abcdef01234567"
THE_ID = "sha256:" + "ab" * 32
EXPECT = "cd" * 32
THE_EXPORTS = ('export RUSTUP_HOME="$D/rustup"\n', 'export CARGO_HOME="$D/cargo"\n',
               'export PATH="$HOME/.cargo/bin:$PATH"\n')


def git(where: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t",
                           *arguments], check=True, capture_output=True, text=True).stdout.strip()


def a_repository_with(tool: bool) -> Path:
    """A repository of one commit, with or without the tool of the image."""
    where = Path(tempfile.mkdtemp(prefix="second-host-test-"))
    git(where, "init", "-q")
    if tool:
        (where / "rust" / "board" / "tools").mkdir(parents=True)
        (where / "rust" / "board" / "tools" / "build_image.py").write_text("# the tool\n")
    else:
        where.mkdir(parents=True, exist_ok=True)
        (where / "a_file").write_text("one\n")
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", "one")
    return where


class TheCommit(unittest.TestCase):
    def test_the_commit_is_head_and_not_the_working_tree(self):
        where = a_repository_with(tool=True)
        head = git(where, "rev-parse", "HEAD")
        tool = where / "rust" / "board" / "tools" / "build_image.py"
        tool.write_text("# changed, not committed\n")
        self.assertEqual(second_host.the_commit(where), head)
        self.assertEqual(len(head), 40)

    def test_a_checkout_without_a_commit_has_none(self):
        empty = Path(tempfile.mkdtemp(prefix="second-host-test-"))
        git(empty, "init", "-q")
        self.assertIsNone(second_host.the_commit(empty))
        plain = Path(tempfile.mkdtemp(prefix="second-host-test-"))
        self.assertIsNone(second_host.the_commit(plain))

    def test_the_second_host_builds_with_the_tool_of_the_commit(self):
        where = Path(tempfile.mkdtemp(prefix="second-host-test-"))
        git(where, "init", "-q")
        (where / "a_file").write_text("one\n")
        git(where, "add", "-A")
        git(where, "commit", "-q", "-m", "one")
        before = git(where, "rev-parse", "HEAD")
        (where / "rust" / "board" / "tools").mkdir(parents=True)
        (where / "rust" / "board" / "tools" / "build_image.py").write_text("# the tool\n")
        git(where, "add", "-A")
        git(where, "commit", "-q", "-m", "the tool")
        after = git(where, "rev-parse", "HEAD")
        self.assertFalse(second_host.the_commit_has_the_tool(where, before))
        self.assertTrue(second_host.the_commit_has_the_tool(where, after))


class TheBox(unittest.TestCase):
    def answered(self, returncode: int, stdout: str):
        return mock.patch.object(second_host.subprocess, "run",
                                 return_value=mock.Mock(returncode=returncode, stdout=stdout))

    def test_the_id_of_the_box_is_what_docker_says_there(self):
        with self.answered(0, THE_ID + "\n") as run:
            self.assertEqual(second_host.the_image_id(second_host.IMAGE, ["ssh", "a-host"]), THE_ID)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["ssh", "a-host"])
        self.assertEqual(command[2:], ["docker", "image", "inspect", "--format", "{{.Id}}",
                                       second_host.IMAGE])

    def test_what_is_not_an_id_is_not_an_id(self):
        for returncode, stdout in ((1, ""), (0, "sha256:ab\n"), (0, "specte-image-box:1\n")):
            with self.answered(returncode, stdout):
                self.assertIsNone(second_host.the_image_id(second_host.IMAGE, []))

    def test_the_box_goes_through_one_pipe_and_a_failure_at_either_end_is_told(self):
        for sink_status, source_status, wanted in ((0, 0, 0), (0, 1, 1), (255, 0, 1), (0, 255, 1)):
            source = mock.Mock(returncode=source_status)
            sink = mock.Mock(returncode=sink_status)
            popen = mock.Mock(return_value=source)
            run = mock.Mock(return_value=sink)
            with (mock.patch.object(second_host.subprocess, "Popen", popen),
                  mock.patch.object(second_host.subprocess, "run", run)):
                self.assertEqual(second_host.the_box_goes(THE_ID, ["ssh", "a-host"]), wanted)
            self.assertIs(run.call_args.kwargs["stdin"], source.stdout)
            self.assertEqual(run.call_args.args[0], ["ssh", "a-host", "gunzip | docker load"])
            self.assertEqual(popen.call_args.args[0],
                             ["bash", "-c", f"set -o pipefail; docker save {THE_ID} | gzip -1"])
            self.assertTrue(source.stdout.close.called)
            source.wait.assert_called_once()


class TheArguments(unittest.TestCase):
    def test_what_could_speak_in_the_script_is_refused(self):
        defaults = (second_host.HOST, second_host.DIRECTORY, second_host.IMAGE, EXPECT, 4, "wallet")
        for place in range(6):
            arguments = list(defaults)
            bad = ("-oProxyCommand=x", "a b", "it';rm -rf /", "an;image", 0, "a'b")
            arguments[place] = bad[place]
            self.assertTrue(second_host.what_is_wrong(*arguments), arguments)
            self.assertTrue(second_host.what_is_wrong(*defaults[:3], "zz", *defaults[4:]))
        self.assertIsNone(second_host.what_is_wrong(*defaults))
        self.assertIsNone(second_host.what_is_wrong(second_host.HOST, second_host.DIRECTORY,
                                                    second_host.IMAGE, None, 1, "none"))


class TheScripts(unittest.TestCase):
    def test_every_script_stops_at_its_first_failed_step(self):
        scripts = (second_host.the_checkout_script(COMMIT, "a-dir"),
                   second_host.the_crates_script(COMMIT, "a-dir"),
                   second_host.the_box_script(second_host.IMAGE, THE_ID, "a-dir"),
                   second_host.the_check_script(second_host.IMAGE, COMMIT, "a-dir"),
                   second_host.the_build_script(second_host.IMAGE, COMMIT, "a-dir", 4, "wallet",
                                                None))
        for script in scripts:
            self.assertTrue(script.startswith('set -eu\nD="$HOME/a-dir"\n'))
            self.assertIn('mkdir -p "$D" "$D/co" "$D/out" "$D/cargo" "$D/rustup"\n', script)

    def test_the_commit_is_checked_out_from_the_bundle(self):
        script = second_host.the_checkout_script(COMMIT, "a-dir")
        self.assertIn('git --git-dir="$D/repo.git" fetch -q "$D/incoming.bundle" HEAD\n', script)
        self.assertIn(f'git --git-dir="$D/repo.git" update-ref refs/second-host/{COMMIT} '
                      "FETCH_HEAD\n", script)
        self.assertLess(script.index(f'rm -rf -- "$D/co/{COMMIT}"'), script.index("worktree prune"))
        self.assertTrue(script.endswith(
            f'git --git-dir="$D/repo.git" worktree add -q --detach "$D/co/{COMMIT}" {COMMIT}\n'))

    def test_the_crates_come_from_the_lock_and_the_network_only_for_what_is_missing(self):
        script = second_host.the_crates_script(COMMIT, "a-dir")
        for line in THE_EXPORTS:
            self.assertIn(line, script)
        self.assertTrue(script.endswith(
            f'cd "$D/co/{COMMIT}/rust/board"\n'
            "cargo fetch --locked --offline || cargo fetch --locked\n"))

    def test_the_build_is_the_one_of_the_tool_in_a_container_and_a_new_build_directory(self):
        plain = second_host.the_build_script(second_host.IMAGE, COMMIT, "a-dir", 4, "wallet", None)
        for line in THE_EXPORTS:
            self.assertIn(line, plain)
        self.assertLess(plain.index('rm -rf -- "$D/target"'), plain.index("build_image.py"))
        self.assertTrue(plain.endswith(
            f'cd "$D/co/{COMMIT}"\n'
            'rm -rf -- "$D/target"\n'
            "python3 rust/board/tools/build_image.py --box docker --no-queue"
            f' --out "$D/out/{COMMIT}" --target-dir "$D/target"'
            f" --image {second_host.IMAGE} --jobs 4 --features wallet\n"))
        self.assertNotIn("--expect", plain)
        expected = second_host.the_build_script(second_host.IMAGE, COMMIT, "a-dir", 8, "none",
                                                EXPECT)
        self.assertTrue(expected.endswith(f" --image {second_host.IMAGE} --jobs 8 --features none"
                                          f" --expect {EXPECT}\n"))

    def test_the_check_and_the_box_are_made_there_by_name(self):
        check = second_host.the_check_script(second_host.IMAGE, COMMIT, "a-dir")
        self.assertTrue(check.endswith("python3 rust/board/tools/build_image.py --check"
                                        f" --box docker --image {second_host.IMAGE}\n"))
        self.assertTrue(second_host.the_box_script(second_host.IMAGE, THE_ID, "a-dir").endswith(
            f"docker tag {THE_ID} {second_host.IMAGE}\n"))


class TheStatus(unittest.TestCase):
    def test_a_command_that_did_not_reach_the_second_host_is_one_and_nothing_else_changes(self):
        for status in range(5):
            self.assertEqual(second_host.status_of(status), status)
        self.assertEqual(second_host.status_of(255), 1)

    def test_a_step_that_brings_something_and_fails_is_one_whatever_the_second_host_said(self):
        self.assertEqual(second_host.brought(0), 0)
        for status in (1, 101, 127, 255):
            self.assertEqual(second_host.brought(status), 1, status)

    def test_nothing_is_sent_while_the_box_is_not_built_on_this_host(self):
        where = Path(tempfile.mkdtemp(prefix="second-host-test-"))
        (where / "rust" / "board").mkdir(parents=True)
        (where / "rust" / "board" / "Cargo.toml").write_text("[package]\n")
        said = io.StringIO()
        with (mock.patch.object(second_host, "the_commit", return_value=COMMIT),
              mock.patch.object(second_host, "the_commit_has_the_tool", return_value=True),
              mock.patch.object(second_host, "the_image_id", return_value=None),
              mock.patch.object(second_host.subprocess, "run",
                                side_effect=AssertionError("something was sent")) as run,
              mock.patch.object(sys, "argv", ["second_host.py", "--checkout", str(where)]),
              contextlib.redirect_stdout(said)):
            self.assertEqual(second_host.main(), 2)
        run.assert_not_called()
        self.assertIn("is not built on this host", said.getvalue())

    def test_a_checkout_of_another_repository_is_refused_before_anything_is_asked_of_it(self):
        said = io.StringIO()
        with (mock.patch.object(sys, "argv", ["second_host.py", "--checkout", "/nonexistent"]),
              contextlib.redirect_stdout(said)):
            self.assertEqual(second_host.main(), 2)
        self.assertIn("is not a checkout of the repository", said.getvalue())


if __name__ == "__main__":
    unittest.main()
