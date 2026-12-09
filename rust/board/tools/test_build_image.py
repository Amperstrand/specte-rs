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


def the_command(box: str) -> list[str]:
    return build_image.the_build(box, build_image.IMAGE, Path("/a/checkout"), Path("/a/sysroot"),
                                 Path("/a/target"), Path("/a/links"), ["wallet"], 4)


def cargo_of(box: str) -> list[str]:
    """The part of the command that is cargo, in either box."""
    command = the_command(box)
    return command[command.index("/rustc/bin/cargo"):]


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
                self.assertEqual(build_image.IN_THE_BOX["PATH"], "/rustc/bin:/usr/bin:/bin")

    def test_every_path_the_compiler_is_told_is_one_of_the_box(self):
        """A plain build carries 10 paths of the host (#122); in the box the compiler is told
        four names, `/src`, `/cargo`, `/target` and `/rustc`, and none of them is a path of
        the host. The namespace of bubblewrap also sees the root of the host, for its
        programs; the container brings its own."""
        for box in BOXES:
            with self.subTest(box):
                command = the_command(box)
                if box == "bwrap":
                    self.assertEqual(command[command.index("--dir") + 1], "/cargo")
                    at = {command[i + 2] for i, part in enumerate(command) if part == "--bind"} - {"/"}
                else:
                    at = {part.split(",dst=")[1].split(",")[0] for part in command
                          if part.startswith("type=bind,")}
                self.assertEqual(at, {"/src", "/cargo", "/cargo/registry", "/cargo/git", "/target", "/rustc"}
                                 - ({"/cargo"} if box == "bwrap" else set()))

    def test_the_network_is_away_in_either_box(self):
        self.assertIn("--unshare-net", the_command("bwrap"))
        docker = the_command("docker")
        self.assertEqual(docker[docker.index("--network") + 1], "none")
        self.assertEqual(docker[docker.index("--rm")], "--rm")


class TheToolchain(unittest.TestCase):
    """The pin the tool builds with."""

    def test_the_checkout_is_built_with_the_toolchain_it_names(self):
        with tempfile.TemporaryDirectory() as directory:
            board = Path(directory) / "rust" / "board"
            board.mkdir(parents=True)
            (board / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.99.0"\n')
            self.assertEqual(build_image.pinned(Path(directory)), "1.99.0")

    def test_a_checkout_of_before_the_pin_is_built_with_the_one_of_this_tool(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(build_image.pinned(Path(directory)), build_image.pinned(build_image.ROOT))
        self.assertEqual(build_image.pinned(build_image.ROOT), "1.100.1")

    def test_the_pin_has_what_the_image_needs(self):
        """Without the sources of the standard library and its target nothing is built, and
        the tool says so (`missing_on_the_host`)."""
        pin = (build_image.ROOT / build_image.TOOLCHAIN_FILE).read_text()
        self.assertIn('"rust-src"', pin)
        self.assertIn('"thumbv7em-none-eabihf"', pin)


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
