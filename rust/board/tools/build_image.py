#!/usr/bin/env python3
"""The image of the firmware, built at fixed paths: the same bytes from any checkout, any build
directory and any home of cargo, for one commit and one toolchain.

  python3 rust/board/tools/build_image.py                     # build/board-image/specte-board.bin
  python3 rust/board/tools/build_image.py --out evidence       # evidence/specte-board.{elf,bin}, image.json
  python3 rust/board/tools/build_image.py --expect <sha256>    # and say whether the image is that one
  python3 rust/board/tools/build_image.py --checkout <dir>     # another checkout, a commit of its own
  python3 rust/board/tools/build_image.py --check              # whether this host can build it; no build
  python3 rust/board/tools/build_image.py --box docker         # in a container, where a user may not make
                                                               # a namespace of its own

A plain build carries the paths it was built at (the Traps of `rust/board/README.md`): cargo
hashes the absolute path of a dependency that is given by a path outside the root of the
workspace, and the compiler is told absolute paths. So this build runs in a box of its own, as
in the record of 2026-12-09 (`docs/research/experiments/2026-12-09-reproducible-image.md`): the
checkout at `/src`, the home of cargo at `/cargo` (its registry and its git checkouts), the build
directory at `/target` and the toolchain at `/rustc`. The environment in the box is what is set
here and nothing else, the network is away, and the build is `--locked --offline`: nothing in the
box can fetch. The toolchain is the one that `rust/board/rust-toolchain.toml` names: that of
the checkout, or for a commit of before the pin that of the checkout of this tool (`9beb203`
has none). rustup is asked for it where that pin applies, and installs the channel with the
components and the targets it names.

The box is a mount namespace of bubblewrap (`--box bwrap`, the default: as root, or where a
user may make a namespace of its own), or a container of docker (`--box docker`: for a user of
the group of docker, on a host where the kernel does not let a user make a namespace, as on the
two hosts of the lab, `kernel.apparmor_restrict_unprivileged_userns=1`). `--check` says which.
The
container is built from `rust/board/tools/image-box.Dockerfile` once on a host
(`docker build -t specte-image-box:1 -f rust/board/tools/image-box.Dockerfile rust/board/tools`)
and carries the C compiler and `arm-none-eabi-objcopy` of Ubuntu 24.04; the toolchain, the
registry and the checkout are the host's, bound where the box expects them.

What comes out, in `--out`: `specte-board.elf`, `specte-board.bin`, `build.log` (what cargo said)
and `image.json`, the manifest of `firmware.py` (the commit, the tree, the toolchain, the lock
file, the features) with the figures of the image: its length, the CRC the board says in
`!identity`, and its SHA-256. The last line is `IMAGE <json>`: those three figures, the commit,
and how many files of the checkout differ from it.

Two components of the toolchain are inputs of the image besides the compiler, and the pin names
both. With the sources of the standard library (`rust-src`) on disk, the panic locations of
code of the standard library name the files on disk (`/rustc/lib/rustlib/src/rust/library/…`);
without them, the path of the build of the toolchain (`/rustc/<commit>/library/…`), 20 bytes
longer each: the image of 9beb203 is another one without them, 160 bytes more. And the build
script of embassy-stm32 runs `rustfmt` on the code it generates when it finds it, and goes on
when it does not: without rustfmt the image of 9beb203 is another one, 59 bytes apart. So the
tool asks for what the pin names, and the box sees of the toolchain `cargo`, `rustc` and what
the pin names, whatever else the host has in it. The host needs the crates of the lock file in
the registry already. The build goes through `heavy` where there is one, as every
`cargo build --release` does (`--no-queue` leaves it out).

Exit codes: 0 the image is built; 2 the host cannot build it, or the build failed; 3 the
toolchain is not the one of the pin; 4 the image is not the one `--expect` names.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from firmware import image_identity, manifest  # noqa: E402

ROOT = HERE.parents[2]
CRATE = "specte-board"
TARGET = "thumbv7em-none-eabihf"
TOOLCHAIN_FILE = Path("rust") / "board" / "rust-toolchain.toml"
DOCKERFILE = HERE / "image-box.Dockerfile"
IMAGE = "specte-image-box:1"
ELF_IN_TARGET = Path(TARGET) / "release" / CRATE
IN_THE_BOX = {
    "PATH": "/box/bin:/usr/bin:/bin",
    "CARGO_HOME": "/cargo",
    "CARGO_TARGET_DIR": "/target",
    "HOME": "/tmp",
    "TMPDIR": "/tmp",
}
AT_LEAST = 100_000


def cargo_home() -> Path:
    return Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))


def first_line(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True)
    said = (done.stdout.strip() or done.stderr.strip()).splitlines()
    return said[0] if said else "?"


def the_dir_of_the_pin(checkout: Path) -> Path | None:
    """The root of the checkout whose `rust/board/rust-toolchain.toml` the tool builds with: that
    of the checkout, or that of the checkout of this tool when the checkout has none (a commit of
    before the pin); neither, where the two have none."""
    for board in (checkout, ROOT):
        if (board / TOOLCHAIN_FILE).exists():
            return board
    return None


def the_pin(checkout: Path) -> dict | None:
    """What `rust-toolchain.toml` names for the checkout: the channel, the components and the
    targets; or what the one of the checkout of this tool names when the checkout has none (a
    commit of before the pin)."""
    board = the_dir_of_the_pin(checkout)
    if board is None:
        return None
    table = tomllib.loads((board / TOOLCHAIN_FILE).read_text())["toolchain"]
    return {"channel": table["channel"], "components": table.get("components", []),
            "targets": table.get("targets", [])}


WHERE_A_COMPONENT_IS = {
    "rustfmt": (Path("bin") / "rustfmt", "the build script of embassy-stm32 formats the code it generates with it"),
    "rust-src": (Path("lib") / "rustlib" / "src", "the panic locations of the standard library name its files"),
    "clippy": (Path("bin") / "cargo-clippy", ""),
}


def what_the_toolchain_lacks(sysroot: Path, pin: dict) -> list[str]:
    """What the toolchain has to have for the image: the programs of the build, the standard
    library of the target, and what the pin names besides the channel. A component of which
    this does not know where it is in the toolchain is not asked for."""
    lacking = []
    for program in ("cargo", "rustc"):
        if not (sysroot / "bin" / program).exists():
            lacking.append(f"the toolchain has no {program}")
    for target in {TARGET, *pin["targets"]}:
        if not (sysroot / "lib" / "rustlib" / target / "lib").is_dir():
            lacking.append(f"the toolchain has no standard library for {target} "
                           f"(rustup target add {target} --toolchain {pin['channel']})")
    for component in pin["components"]:
        where, why = WHERE_A_COMPONENT_IS.get(component, (None, ""))
        if where is not None and not (sysroot / where).exists():
            lacking.append(f"the toolchain has no {component}, which the pin names{f', and {why}' if why else ''} "
                           f"(rustup component add {component} --toolchain {pin['channel']})")
    return lacking


def the_sysroot(checkout: Path, given: Path | None) -> tuple[Path | None, str]:
    """Where the toolchain of the pin is, and what went wrong if it is not. Without a path it is
    what rustc says where the pin applies that the tool builds with: in the directory of that
    pin, rustup gives the channel of it and installs what it names; where no pin applies, it
    gives the toolchain of the host by default and installs nothing."""
    if given is not None:
        return given.resolve(), ""
    if not shutil.which("rustc"):
        return None, "no rustc is on the host"
    board = the_dir_of_the_pin(checkout) or checkout
    done = subprocess.run(["rustc", "--print", "sysroot"], cwd=board / "rust" / "board",
                          capture_output=True, text=True)
    if done.returncode != 0:
        return None, f"rustc --print sysroot failed: {done.stderr.strip()}"
    return Path(done.stdout.strip()).resolve(), ""


def rustc_verbose(sysroot: Path) -> dict[str, str]:
    done = subprocess.run([str(sysroot / "bin" / "rustc"), "--version", "--verbose"], capture_output=True, text=True)
    fields = dict(line.split(":", 1) for line in done.stdout.splitlines() if ":" in line)
    return {name: value.strip() for name, value in fields.items()}


@contextlib.contextmanager
def the_dir_of_the_box(sysroot: Path, pin: dict) -> Iterator[Path]:
    """A directory of the user, for as long as the build lasts. Its `bin` is what the box is to
    see of the toolchain: `cargo`, `rustc`, and a component only where the pin names it. The
    links name the toolchain where the box has it, `/rustc`, not where the host has it. In the
    container the directory is the home of cargo as well."""
    del sysroot
    box = Path(tempfile.mkdtemp(prefix="box-of-the-image-"))
    try:
        (box / "bin").mkdir()
        for program in ("cargo", "rustc", *(["rustfmt"] if "rustfmt" in pin["components"] else [])):
            (box / "bin" / program).symlink_to(Path("/rustc") / "bin" / program)
        yield box
    finally:
        shutil.rmtree(box)


def the_home_of_cargo() -> list[tuple[Path, str]]:
    """The registry and the git checkouts of the host, and where the box expects them. They are
    bound, not linked: through a link the compiler would name the directory it runs in by the
    path of the host, and rustc puts that directory in the debug information."""
    home = cargo_home()
    return [(home / "registry", "/cargo/registry"),
            *([(home / "git", "/cargo/git")] if (home / "git").is_dir() else [])]


def docker(image: str, jobs: int, bound: list[tuple], workdir: str | None = None) -> list[str]:
    """The start of a command in the container: the network away, as the user of the host, with
    the environment of the box and what `bound` names (a directory of the host, where it is in
    the box, and `readonly` where nothing is to be written). What comes after is run there."""
    return [
        "docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
        "--label", f"ai-legion.lane={ROOT.name}",
        *(part for source, at, *how in bound
          for part in ("--mount", f"type=bind,src={source},dst={at}" + (",readonly" if how else ""))),
        *(part for name, value in IN_THE_BOX.items() for part in ("--env", f"{name}={value}")),
        "--env", f"CARGO_BUILD_JOBS={jobs}",
        *(["--workdir", workdir] if workdir else []),
        image,
    ]


def the_build(box: str, image: str, checkout: Path, sysroot: Path, target_dir: Path, private: Path,
              features: list[str], jobs: int) -> list[str]:
    """The command of the build. No flag is given to the compiler: every path it is told, and
    every path cargo hashes, is the same whatever the real ones are."""
    cargo = ["/box/bin/cargo", "build", "--release", "-p", CRATE,
             *(["--features", ",".join(features)] if features else []), "--locked", "--offline"]
    if box == "docker":
        bound = [(private, "/cargo"), *the_home_of_cargo(), (checkout, "/src"), (target_dir, "/target"),
                 (sysroot, "/rustc", "readonly"), (private / "bin", "/box/bin", "readonly")]
        return [*docker(image, jobs, bound, "/src/rust/board"), *cargo]
    return [
        "bwrap",
        "--unshare-user",
        "--bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--die-with-parent",
        "--new-session",
        "--unshare-net",
        "--clearenv",
        "--bind", str(checkout), "/src",
        "--dir", "/cargo",
        *(part for source, at in the_home_of_cargo() for part in ("--bind", str(source), at)),
        "--bind", str(target_dir), "/target",
        "--ro-bind", str(sysroot), "/rustc",
        "--ro-bind", str(private / "bin"), "/box/bin",
        *[part for name, value in IN_THE_BOX.items() for part in ("--setenv", name, value)],
        "--setenv", "CARGO_BUILD_JOBS", str(jobs),
        "--chdir", "/src/rust/board",
        "--", *cargo,
    ]


def said(command: list[str], log: Path) -> bool:
    """Run the command, with what it says in the log; False when it fails."""
    with open(log, "a") as into:
        done = subprocess.run(command, stdout=into, stderr=subprocess.STDOUT)
    if done.returncode != 0:
        print(f"2 the build failed: the last lines of {log}")
        for line in log.read_text().splitlines()[-8:]:
            print(f"  {line}")
        return False
    return True


def build(box: str, image: str, checkout: Path, sysroot: Path, target_dir: Path, out: Path, private: Path,
          features: list[str], jobs: int, queue: bool) -> float | None:
    """The build in the box, and how long it took; None when it failed. The ELF and the image
    are in `out` after it, and what cargo said in `<out>/build.log`."""
    target_dir.mkdir(parents=True, exist_ok=True)
    command = the_build(box, image, checkout, sysroot, target_dir, private, features, jobs)
    began = time.monotonic()
    (out / "build.log").write_text(f"{' '.join(command)}\n")
    if not said([*(["heavy"] if queue and shutil.which("heavy") else []), *command], out / "build.log"):
        return None
    elf, binary = out / f"{CRATE}.elf", out / f"{CRATE}.bin"
    shutil.copy2(target_dir / ELF_IN_TARGET, elf)
    if box == "docker":
        convert = [*docker(image, jobs, [(out, "/out")]),
                   "arm-none-eabi-objcopy", "-O", "binary", f"/out/{CRATE}.elf", f"/out/{CRATE}.bin"]
    else:
        convert = ["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(binary)]
    if not said(convert, out / "build.log"):
        return None
    return time.monotonic() - began


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the image of the firmware at fixed paths: the same bytes from any checkout."
    )
    parser.add_argument("--checkout", type=Path, default=ROOT, help="the checkout to build (default: this one)")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "board-image",
                        help="where the image, its ELF and image.json go (default: build/board-image)")
    parser.add_argument("--target-dir", type=Path,
                        help="the build directory (default: $CARGO_TARGET_DIR, else <out>/target)")
    parser.add_argument("--features", default="wallet",
                        help="the features of specte-board, by comma, or none (default: wallet)")
    parser.add_argument("--jobs", type=int, default=int(os.environ.get("CARGO_BUILD_JOBS", "4")))
    parser.add_argument("--box", choices=("bwrap", "docker"), default="bwrap",
                        help="a mount namespace of bubblewrap (default) or a container of docker")
    parser.add_argument("--image", default=IMAGE, help=f"the container of --box docker (default: {IMAGE})")
    parser.add_argument("--sysroot", type=Path,
                        help="the toolchain at this directory, when the host has it where rustup does not look")
    parser.add_argument("--expect", help="the SHA-256 the image is to have")
    parser.add_argument("--check", action="store_true", help="say whether this host can build it, and build nothing")
    parser.add_argument("--no-queue", action="store_true", help="not through heavy")
    args = parser.parse_args()

    checkout = args.checkout.resolve()
    if not (checkout / "rust" / "board" / "Cargo.toml").exists():
        print(f"2 {checkout} is not a checkout of the repository")
        return 2
    pin = the_pin(checkout)
    if pin is None:
        print("2 no rust/board/rust-toolchain.toml names the toolchain")
        return 2
    channel = pin["channel"]
    print(f"- checkout {checkout}")
    print(f"- toolchain of the pin: {channel}; components {', '.join(pin['components']) or 'none'}; "
          f"targets {', '.join(pin['targets']) or 'none'}")
    sysroot, wrong = the_sysroot(checkout, args.sysroot)
    if sysroot is None:
        print(f"2 {wrong}")
        return 2
    verbose = rustc_verbose(sysroot)
    print(f"- rustc {verbose.get('release', '?')} ({verbose.get('commit-hash', '?')}, {verbose.get('host', '?')}) "
          f"at {sysroot}")
    if verbose.get("release") != channel:
        print(f"3 the toolchain is rustc {verbose.get('release', '?')}, and the pin names {channel}: rustup installs "
              f"it where rust/board is the directory (rustup toolchain install {channel})")
        return 3
    missing = []
    if args.box == "bwrap":
        for program, package in (("bwrap", "bubblewrap"), ("arm-none-eabi-objcopy", "binutils-arm-none-eabi")):
            if not shutil.which(program):
                missing.append(f"{program} is not on the host (the package {package})")
        namespace = subprocess.run(["bwrap", "--unshare-user", "--unshare-net", "--ro-bind", "/", "/", "--dev", "/dev",
                                    "--proc", "/proc", "true"], capture_output=True, text=True)
        if namespace.returncode != 0:
            missing.append("this user cannot make a mount namespace here, and the build needs one: "
                           f"{(namespace.stderr.strip() or namespace.stdout.strip()).splitlines()[0][:160]} "
                           "(--box docker needs none)")
    elif not shutil.which("docker"):
        missing.append("docker is not on the host")
    elif subprocess.run(["docker", "image", "inspect", args.image], capture_output=True).returncode != 0:
        missing.append(f"the image {args.image} is not built on the host: docker build -t {args.image} -f {DOCKERFILE} {HERE}")
    missing.extend(what_the_toolchain_lacks(sysroot, pin))
    registry = cargo_home() / "registry"
    if not any((registry / part).is_dir() for part in ("cache", "src")):
        missing.append(f"the registry at {cargo_home()} has no crate (cargo fetch --locked in rust/board)")
    if missing:
        print("2 the host cannot build the image:")
        for line in missing:
            print(f"  - {line}")
        return 2
    if args.check:
        print("- this host can build the image")
        return 0

    features = [] if args.features.strip() == "none" else [name.strip() for name in args.features.split(",") if name.strip()]
    out = args.out.resolve()
    target_dir = (args.target_dir or Path(os.environ.get("CARGO_TARGET_DIR") or out / "target")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    container = None
    if args.box == "docker":
        container = first_line("docker", "image", "inspect", "-f", "{{.Id}}", args.image)
        print(f"- box: docker {args.image} ({container})")
    else:
        print(f"- box: bubblewrap {first_line('bwrap', '--version')}")
    print(f"- in the box: /src={checkout}, /cargo=registry and git of {cargo_home()}, /target={target_dir}, "
          f"/rustc={sysroot}, /box/bin=cargo, rustc{', rustfmt' if 'rustfmt' in pin['components'] else ''}")
    print(f"- features {','.join(features) or 'none'}; {args.jobs} jobs")
    with the_dir_of_the_box(sysroot, pin) as private:
        seconds = build(args.box, args.image, checkout, sysroot, target_dir, out, private, features, args.jobs,
                        not args.no_queue)
    if seconds is None:
        return 2
    elf, image = out / f"{CRATE}.elf", out / f"{CRATE}.bin"
    identity = image_identity(image)
    if identity["bytes"] < AT_LEAST:
        print(f"2 the image is {identity['bytes']} bytes: nothing was linked in")
        return 2
    elf_bytes = elf.read_bytes()
    result = {
        **manifest(checkout, image, CRATE, features, channel),
        "cargo": first_line(str(sysroot / "bin" / "cargo"), "--version"),
        "objcopy": (first_line(*docker(args.image, args.jobs, []), "arm-none-eabi-objcopy", "--version")
                    if args.box == "docker" else first_line("arm-none-eabi-objcopy", "--version")),
        "elf": {"bytes": len(elf_bytes), "sha256": hashlib.sha256(elf_bytes).hexdigest()},
        "box": args.box,
        "container": container,
        "pin": pin,
        "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "seconds": round(seconds, 1),
    }
    (out / "image.json").write_text(json.dumps(result, indent=2) + "\n")
    if result["differs"]:
        print(f"- {len(result['differs'])} file(s) of the checkout differ from {result['commit'][:7]}: the image is "
              "not the image of a commit (image.json says which)")
    print(f"- built in {result['seconds']} s: {image}, {elf}, image.json and build.log in {out}")
    print("IMAGE " + json.dumps({**identity, "commit": result["commit"], "differs": len(result["differs"])}))
    if args.expect and args.expect != identity["sha256"]:
        print(f"4 the image is not the one expected: {identity['sha256']} against {args.expect}")
        return 4
    if args.expect:
        print("- the image is the one expected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
