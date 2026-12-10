#!/usr/bin/env python3
"""The image of a commit, built on the second host of the lab from this one: the build of
`build_image.py`, with the commit, the crates, the toolchain and the box brought there.

  python3 rust/board/tools/second_host.py                   # the commit of this checkout, there
  python3 rust/board/tools/second_host.py --expect <sha256> # and say whether the image is that one
  python3 rust/board/tools/second_host.py --checkout <dir>  # another checkout, a commit of its own
  python3 rust/board/tools/second_host.py --prepare-only    # bring what the host lacks; no build

What goes is the commit, never the working tree: a bundle of `HEAD` of `--checkout`. On the
second host (`--host`, a host of `~/.ssh/config`) one directory under the home of the user of
ssh keeps what a build needs more than once:

  <dir>/repo.git       the commits that went
  <dir>/co/<commit>    the commit, checked out
  <dir>/cargo          the home of cargo there: the crates of the lock file
  <dir>/rustup         the toolchain of the pin, that rustup installs where the pin applies
  <dir>/out/<commit>   the image, its ELF and image.json, as `build_image.py` writes them

The box of docker is there under its name, the same image by its id as on this host. No step
brings what is there already: the first run pays the crates, the toolchain and the box, and the
runs after pay the build only. Each step says on stderr how long it took. The build directory
is new at each run, a cold build as in the record of 2026-12-09.

The build is `build_image.py --box docker --no-queue` there, a user of the second host being one
that may not make a mount namespace: `--locked --offline` in a box without a network. Before it
`cargo fetch --locked` brings the crates that the lock file names, and rustup the toolchain that
the pin names. The box is built on this host, once (`rust/board/README.md`), and goes there by
its id: `image.json` names the same box on both hosts. The last line of stdout is the last line
of `build_image.py` there, `IMAGE <json>`.

The exit status is the one of `build_image.py` there: 0 the image is built, and the one of
`--expect`; 2 the host cannot build it, or the build failed; 3 the toolchain is not the one of
the pin; 4 another image than the one expected. 1: the commit or the box could not be brought,
or the second host was not reached.

What it keeps there goes with `ssh <host> rm -rf -- <dir>`, and `docker rmi` of the box there.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HOST = "ai-legion-small"
DIRECTORY = "specte-second-host"
IMAGE = "specte-image-box:1"
TOOL = "rust/board/tools/build_image.py"
SSH = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
THE_HOME = ['RUSTUP_HOME="$D/rustup"', 'CARGO_HOME="$D/cargo"', 'PATH="$HOME/.cargo/bin:$PATH"']


def the_commit(checkout: Path) -> str | None:
    """`HEAD` of the checkout, in full; None where the checkout has no commit."""
    done = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--verify", "HEAD"],
                          capture_output=True, text=True)
    found = done.stdout.strip()
    return found if done.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", found) else None


def the_commit_has_the_tool(checkout: Path, commit: str) -> bool:
    """Whether the commit carries `build_image.py`: the second host builds with its own tool."""
    done = subprocess.run(["git", "-C", str(checkout), "cat-file", "-e", f"{commit}:{TOOL}"],
                          capture_output=True, text=True)
    return done.returncode == 0


def the_image_id(image: str, where: list[str]) -> str | None:
    """The id of the box on a host; `where` leads to the docker of that host (nothing, on this
    one). None where the host has no such image."""
    done = subprocess.run([*where, "docker", "image", "inspect", "--format", "{{.Id}}", image],
                          capture_output=True, text=True)
    found = done.stdout.strip()
    return found if done.returncode == 0 and re.fullmatch(r"sha256:[0-9a-f]{64}", found) else None


def what_is_wrong(host: str, directory: str, image: str, expect: str | None, jobs: int,
                  features: str) -> str | None:
    """Why an argument cannot go in a script of the shell on the second host; None when all can."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", host):
        return f"--host {host!r} is not the name of a host"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", directory):
        return (f"--dir {directory!r}: letters, digits, dots, dashes and underscores, "
                "from a letter or a digit")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]*", image):
        return f"--image {image!r} is not a name of an image"
    if expect is not None and not re.fullmatch(r"[0-9a-f]{64}", expect):
        return "--expect is the SHA-256 of the image, 64 characters of hex"
    if jobs < 1:
        return "--jobs is a number from 1"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9,_ -]*", features):
        return f"--features {features!r}: names by comma, or none"
    return None


def status_of(returncode: int) -> int:
    """The status of the tool from the one of a command on the second host: 255 is ssh, which
    did not get there."""
    return 1 if returncode == 255 else returncode


def the_prologue(directory: str) -> str:
    return (f'set -eu\nD="$HOME/{directory}"\n'
            'mkdir -p "$D" "$D/co" "$D/out" "$D/cargo" "$D/rustup"\n')


def the_home_of_the_build() -> str:
    return "".join(f"export {item}\n" for item in THE_HOME)


def the_checkout_script(commit: str, directory: str) -> str:
    """On the second host: the commit from the bundle, checked out. The bundle is whole: it asks
    for nothing that the host has already."""
    return (
        the_prologue(directory)
        + '[ -d "$D/repo.git" ] || git init -q --bare "$D/repo.git"\n'
        + 'git --git-dir="$D/repo.git" fetch -q "$D/incoming.bundle" HEAD\n'
        + f'git --git-dir="$D/repo.git" update-ref refs/second-host/{commit} FETCH_HEAD\n'
        + f'rm -rf -- "$D/co/{commit}"\n'
        + 'git --git-dir="$D/repo.git" worktree prune\n'
        + f'git --git-dir="$D/repo.git" worktree add -q --detach "$D/co/{commit}" {commit}\n'
    )


def the_crates_script(commit: str, directory: str) -> str:
    """On the second host: the toolchain of the pin (the first call of cargo there brings it) and
    the crates of the lock file; from the network only what is not there."""
    return (
        the_prologue(directory)
        + the_home_of_the_build()
        + f'cd "$D/co/{commit}/rust/board"\n'
        + "cargo fetch --locked --offline || cargo fetch --locked\n"
    )


def the_box_script(image: str, the_id: str, directory: str) -> str:
    """On the second host: the box under its name."""
    return the_prologue(directory) + f"docker tag {the_id} {image}\n"


def the_check_script(image: str, commit: str, directory: str) -> str:
    return (
        the_prologue(directory)
        + the_home_of_the_build()
        + f'cd "$D/co/{commit}"\n'
        + f"python3 {TOOL} --check --box docker --image {image}\n"
    )


def the_build_script(image: str, commit: str, directory: str, jobs: int, features: str,
                     expect: str | None) -> str:
    """On the second host: the build of `build_image.py`, in a build directory that is new."""
    return (
        the_prologue(directory)
        + the_home_of_the_build()
        + f'cd "$D/co/{commit}"\n'
        + 'rm -rf -- "$D/target"\n'
        + f"python3 {TOOL} --box docker --no-queue"
        + f' --out "$D/out/{commit}" --target-dir "$D/target" --image {image} --jobs {jobs}'
        + f" --features {features}" + (f" --expect {expect}" if expect else "") + "\n"
    )


def said(command: list[str], script: str | None = None) -> int:
    """Run a command, its output as it comes and a script on its stdin; its status as the tool's."""
    return status_of(subprocess.run(command, input=script, text=True).returncode)


def the_box_goes(the_id: str, ssh: list[str]) -> int:
    """`docker save` of this host into `docker load` of the second one, through one pipe."""
    source = subprocess.Popen(["bash", "-c", f"set -o pipefail; docker save {the_id} | gzip -1"],
                              stdout=subprocess.PIPE)
    sink = subprocess.run([*ssh, "gunzip | docker load"], stdin=source.stdout)
    source.stdout.close()
    source.wait()
    return status_of(sink.returncode) or status_of(source.returncode)


def brought(status: int) -> int:
    """The status of the tool once a step that brings something has failed there: whatever the
    second host said, it is 1."""
    return 0 if status == 0 else 1


def took(began: float) -> str:
    return f"{time.monotonic() - began:.1f} s"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the image of a commit on the second host of the lab, from this one, and "
                    "say what each step cost."
    )
    parser.add_argument("--checkout", type=Path, default=ROOT,
                        help="the checkout whose commit goes (default: this one)")
    parser.add_argument("--host", default=HOST,
                        help=f"the second host, of ~/.ssh/config (default: {HOST})")
    parser.add_argument("--dir", default=DIRECTORY,
                        help=f"its directory under the home of the second host "
                             f"(default: {DIRECTORY})")
    parser.add_argument("--image", default=IMAGE,
                        help=f"the container of the box (default: {IMAGE})")
    parser.add_argument("--expect", help="the SHA-256 the image is to have")
    parser.add_argument("--jobs", type=int, default=4,
                        help="the jobs of the build there (default: 4)")
    parser.add_argument("--features", default="wallet",
                        help="the features of specte-board, by comma, or none (default: wallet)")
    parser.add_argument("--prepare-only", action="store_true",
                        help="bring what the second host lacks, and build nothing")
    args = parser.parse_args()

    def say(line: str) -> None:
        print(line, file=sys.stderr, flush=True)

    checkout = args.checkout.resolve()
    if not (checkout / "rust" / "board" / "Cargo.toml").exists():
        print(f"2 {checkout} is not a checkout of the repository")
        return 2
    commit = the_commit(checkout)
    wrong = (None if commit else f"{checkout} has no commit") or what_is_wrong(
        args.host, args.dir, args.image, args.expect, args.jobs, args.features)
    if wrong is None and not the_commit_has_the_tool(checkout, commit):
        wrong = (f"the commit {commit[:12]} has no {TOOL}: "
                 "the second host builds with the tool of the commit")
    if wrong:
        print(f"2 {wrong}")
        return 2
    here = the_image_id(args.image, [])
    if here is None:
        print(f"2 the image {args.image} is not built on this host: docker build -t {args.image} "
              f"-f {HERE / 'image-box.Dockerfile'} {HERE}")
        return 2
    ssh = ["ssh", *SSH, args.host]
    say(f"- the commit {commit}, to {args.host}, in {args.dir} under its home")
    with tempfile.TemporaryDirectory(prefix="second-host-") as tmp:
        bundle = Path(tmp) / "incoming.bundle"
        began = time.monotonic()
        done = subprocess.run(["git", "-C", str(checkout), "bundle", "create", str(bundle), "HEAD"],
                              capture_output=True, text=True)
        if done.returncode != 0:
            print(f"1 git bundle: {done.stderr.strip()[-200:]}")
            return 1
        with bundle.open("rb") as stream:
            received = subprocess.run(
                [*ssh, f'mkdir -p "$HOME/{args.dir}" && cat > "$HOME/{args.dir}/incoming.bundle"'],
                stdin=stream).returncode
        if received != 0:
            print(f"1 the bundle did not reach {args.host}: ssh said {received}")
            return 1
        size = bundle.stat().st_size
        say(f"- the bundle of the commit, {size} bytes, made and sent: {took(began)}")
        steps = (("the commit checked out there", the_checkout_script(commit, args.dir)),
                 ("the toolchain of the pin and the crates of the lock brought there",
                  the_crates_script(commit, args.dir)))
        for what, script in steps:
            began = time.monotonic()
            status = said([*ssh, "bash", "-s"], script)
            if status != 0:
                say(f"- {what}: failed after {took(began)}")
                return brought(status)
            say(f"- {what}: {took(began)}")
        began = time.monotonic()
        if the_image_id(here, ssh) is None:
            status = the_box_goes(here, ssh)
            if status != 0:
                say(f"- the box did not get there: failed after {took(began)}")
                return brought(status)
            what = "went there"
        else:
            what = "is there"
        status = said([*ssh, "bash", "-s"], the_box_script(args.image, here, args.dir))
        if status != 0:
            say(f"- the box under its name there: failed after {took(began)}")
            return brought(status)
        say(f"- the box {args.image} ({here}) {what}: {took(began)}")
    began = time.monotonic()
    status = said([*ssh, "bash", "-s"], the_check_script(args.image, commit, args.dir))
    say(f"- the check there: {took(began)}")
    if status != 0 or args.prepare_only:
        return status
    say(f"- the build there, {args.jobs} jobs, a build directory that is new")
    began = time.monotonic()
    script = the_build_script(args.image, commit, args.dir, args.jobs, args.features, args.expect)
    status = said([*ssh, "bash", "-s"], script)
    say(f"- the build there: {took(began)}")
    return status


if __name__ == "__main__":
    sys.exit(main())
