"""The box of `build_image.py`, held to what made the images of the record (2026-12-09): the
paths the compiler is told, the environment it is given, and the two ways of closing it.

By hand, as the tests of the tools of the board are:

    python3 rust/board/tools/test_build_image.py

Nothing is built here: no toolchain is needed for what these hold.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_image  # noqa: E402

BOXES = ("bwrap", "docker")


THE_PIN = {"channel": "1.100.1", "components": ["rust-src", "rustfmt"], "targets": ["thumbv7em-none-eabihf"]}
THE_PATHS = {"/src", "/cargo", "/cargo/registry", "/cargo/git", "/target", "/rustc", "/box/bin"}


def the_command(box: str) -> list[str]:
    return build_image.the_build(box, build_image.IMAGE, Path("/a/checkout"), Path("/a/sysroot"),
                                 Path("/a/target"), Path("/a/private"), ["wallet"], 4)


def the_paths(box: str) -> set[str]:
    """Where the box puts what it binds, and what it makes (`--dir`)."""
    command = the_command(box)
    if box == "bwrap":
        made = {command[i + 1] for i, part in enumerate(command) if part == "--dir"}
        return made | {command[i + 2] for i, part in enumerate(command) if part in ("--bind", "--ro-bind")}
    return {part.split(",dst=")[1].split(",")[0] for part in command if part.startswith("type=bind,")}


def cargo_of(box: str) -> list[str]:
    """The part of the command that is cargo, in either box."""
    command = the_command(box)
    return command[command.index("/box/bin/cargo"):]


class TheCommand(unittest.TestCase):
    """What either box tells cargo and the compiler."""

    def test_both_boxes_run_the_same_cargo(self):
        self.assertEqual(cargo_of("bwrap"), cargo_of("docker"))
        self.assertEqual(cargo_of("bwrap")[-2:], ["--locked", "--offline"])

    def test_the_environment_of_the_box_is_wholly_what_the_tool_sets(self):
        for box in BOXES:
            with self.subTest(box):
                command = the_command(box)
                names = {command[i + 1].split("=", 1)[0] for i, part in enumerate(command)
                         if part in ("--setenv", "--env")}
                self.assertEqual(names, {*build_image.IN_THE_BOX, "CARGO_BUILD_JOBS"})
                self.assertNotIn("RUSTFLAGS", names)
                self.assertEqual(build_image.IN_THE_BOX["PATH"], "/box/bin:/usr/bin:/bin")

    def test_every_path_the_compiler_is_told_is_one_of_the_box(self):
        """A plain build carries 10 paths of the host (#122); in the box the compiler is told
        seven names, and none of them is a path of the host. The namespace of bubblewrap also
        sees the root of the host, for its programs; the container brings its own."""
        for box in BOXES:
            with self.subTest(box):
                self.assertEqual(the_paths(box) - {"/"}, THE_PATHS)

    def test_the_toolchain_is_shown_through_a_bin_of_its_own(self):
        """Not the directory of the toolchain: what else that holds is the host's business. It
        is read only in either box."""
        for box in BOXES:
            with self.subTest(box):
                command = the_command(box)
                if box == "bwrap":
                    bound = [(command[i + 1], command[i + 2]) for i, part in enumerate(command)
                             if part in ("--bind", "--ro-bind")]
                    self.assertIn(("/a/sysroot", "/rustc"), bound)
                    self.assertIn(("/a/private/bin", "/box/bin"), bound)
                    self.assertNotIn(("/a/sysroot/bin", "/box/bin"), bound)
                else:
                    mounts = {part.split(",dst=")[1].split(",")[0]: part for part in command
                              if part.startswith("type=bind,")}
                    self.assertTrue(mounts["/rustc"].endswith(",readonly"), mounts["/rustc"])
                    self.assertTrue(mounts["/box/bin"].endswith(",readonly"), mounts["/box/bin"])
                    self.assertIn("src=/a/private/bin,dst=/box/bin", mounts["/box/bin"])
                self.assertNotIn("/rustc/bin", build_image.IN_THE_BOX["PATH"])

    def test_the_network_is_away_in_either_box(self):
        self.assertIn("--unshare-net", the_command("bwrap"))
        self.assertIn("--unshare-user", the_command("bwrap"))
        docker = the_command("docker")
        self.assertEqual(docker[docker.index("--network") + 1], "none")
        self.assertEqual(docker[docker.index("--rm")], "--rm")


class ThePin(unittest.TestCase):
    """The pin the tool builds with, and what it decides."""

    def test_the_checkout_is_built_with_the_toolchain_it_names(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            board = checkout / "rust" / "board"
            board.mkdir(parents=True)
            (board / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.99.0"\n')
            self.assertEqual(build_image.the_dir_of_the_pin(checkout), checkout)
            self.assertEqual(build_image.the_pin(checkout), {"channel": "1.99.0", "components": [],
                                                             "targets": []})
            (board / "rust-toolchain.toml").unlink()
            with mock.patch.object(build_image, "ROOT", checkout):
                self.assertIsNone(build_image.the_dir_of_the_pin(checkout))
                self.assertIsNone(build_image.the_pin(checkout))

    def test_a_checkout_of_before_the_pin_is_built_with_the_one_of_this_tool(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(build_image.the_dir_of_the_pin(Path(directory)), build_image.ROOT)
            self.assertEqual(build_image.the_pin(Path(directory)), build_image.the_pin(build_image.ROOT))
        self.assertEqual(build_image.the_pin(build_image.ROOT), THE_PIN)

    def test_rustup_is_asked_for_the_toolchain_where_the_pin_that_counts_applies(self):
        """Where a pin applies, rustup gives its channel and installs what it names, the
        components and the targets too, in a toolchain that is there already (2026-12-09,
        ai-legion-small, rustup 1.29.3: three components came with the first call in that
        directory); where none applies, it gives the toolchain by default and installs nothing.
        So a commit of before the pin (`9beb203`) is asked for in the directory of the pin of
        this tool, which it is built with. Asked where no pin applied, the tool found a 1.100.1
        without rustfmt there and refused; a host whose toolchain by default is another one
        would have been told to install the channel, and told so again after it did."""
        asked = []

        def run(command, cwd, **_):
            asked.append(cwd)
            return mock.Mock(returncode=0, stdout="/a/sysroot\n", stderr="")

        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(build_image.subprocess, "run", run), \
                mock.patch.object(build_image.shutil, "which", lambda program: "/usr/bin/rustc"):
            checkout = Path(directory)
            self.assertEqual(build_image.the_sysroot(checkout, None), (Path("/a/sysroot"), ""))
            self.assertEqual(asked, [build_image.ROOT / "rust" / "board"])
            board = checkout / "rust" / "board"
            board.mkdir(parents=True)
            (board / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.99.0"\n')
            self.assertEqual(build_image.the_sysroot(checkout, None), (Path("/a/sysroot"), ""))
            self.assertEqual(asked, [build_image.ROOT / "rust" / "board", board])
            self.assertEqual(build_image.the_sysroot(checkout, Path("/a/given")), (Path("/a/given"), ""))
            self.assertEqual(len(asked), 2)

    def test_the_pin_names_what_the_image_needs_besides_the_compiler(self):
        """Two components of the toolchain are inputs of the image (2026-12-09, on 9beb203):
        rustfmt, which the build script of embassy-stm32 runs on the code it generates (without
        it the image is 59 bytes apart), and the sources of the standard library, which the
        panic locations of that code name (without them the image is 160 bytes longer)."""
        self.assertLessEqual({"rust-src", "rustfmt"}, set(build_image.the_pin(build_image.ROOT)["components"]))

    def test_what_the_toolchain_lacks_names_what_is_missing_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as directory:
            sysroot = Path(directory)
            (sysroot / "bin").mkdir()
            (sysroot / "lib" / "rustlib" / "x86_64-unknown-linux-gnu").mkdir(parents=True)
            self.assertEqual(len(build_image.what_the_toolchain_lacks(sysroot, THE_PIN)), 5)
            for program in ("cargo", "rustc"):
                (sysroot / "bin" / program).touch()
            lacking = build_image.what_the_toolchain_lacks(sysroot, THE_PIN)
            self.assertEqual(len(lacking), 3, lacking)
            for component in ("rust-src", "rustfmt"):
                line = next(line for line in lacking if f"no {component}" in line)
                self.assertIn(f"rustup component add {component} --toolchain 1.100.1", line)
            self.assertIn("panic locations", next(line for line in lacking if "no rust-src" in line))
            self.assertIn("embassy-stm32", next(line for line in lacking if "no rustfmt" in line))
            (sysroot / "bin" / "rustfmt").touch()
            (sysroot / "lib" / "rustlib" / "src").mkdir()
            (sysroot / "lib" / "rustlib" / "thumbv7em-none-eabihf" / "lib").mkdir(parents=True)
            self.assertEqual(build_image.what_the_toolchain_lacks(sysroot, THE_PIN), [])
            self.assertEqual(build_image.what_the_toolchain_lacks(sysroot, {"channel": "1.100.1", "components": [
                "clippy", "rust-analyzer", "rust-docs"], "targets": []}),
                             ["the toolchain has no clippy, which the pin names "
                              "(rustup component add clippy --toolchain 1.100.1)"])

    def test_the_box_sees_of_the_toolchain_what_the_pin_names(self):
        with tempfile.TemporaryDirectory() as directory:
            sysroot = Path(directory)
            (sysroot / "bin").mkdir()
            for program in ("cargo", "rustc", "rustfmt", "rustdoc"):
                (sysroot / "bin" / program).touch()
            for components, seen in ((["rustfmt"], {"cargo", "rustc", "rustfmt"}), ([], {"cargo", "rustc"}),
                                     (["clippy"], {"cargo", "rustc"})):
                with self.subTest(components), build_image.the_dir_of_the_box(sysroot, {
                        "channel": "1.100.1", "components": components, "targets": []}) as box:
                    self.assertEqual({link.name for link in (box / "bin").iterdir()}, seen)
                    self.assertEqual({link.name: os.readlink(link) for link in (box / "bin").iterdir()},
                                     {name: f"/rustc/bin/{name}" for name in seen})


class TheHomeOfCargo(unittest.TestCase):
    """The registry and the git checkouts, bound where the box expects them."""

    def test_it_is_where_cargo_home_says(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / "registry").mkdir()
            with mock.patch.dict(os.environ, {"CARGO_HOME": directory}):
                self.assertEqual(build_image.the_home_of_cargo(), [(home / "registry", "/cargo/registry")])
                (home / "git").mkdir()
                self.assertEqual(build_image.the_home_of_cargo(),
                                 [(home / "registry", "/cargo/registry"), (home / "git", "/cargo/git")])


if __name__ == "__main__":
    unittest.main()
