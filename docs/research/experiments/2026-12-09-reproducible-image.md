# The image of the wallet firmware built at fixed paths, 2026-12-09 (18:35 to 20:41 UTC)

Can the same commit give the same image wherever it is built, so that the `image.crc32` of `!identity`
names a commit and not a build? For a plain build the answer stayed no (the Traps of
`rust/board/README.md`, the window of 2026-12-08). In a mount namespace at fixed paths it is yes:
three builds of `main` at `4ed61c7`, from two checkouts, three target directories and two homes of
cargo, gave the same bytes, the ELF and the image both. One host, and as root: that is the limit of
the proof.

## What was measured

Thirteen builds on one host (rustc 1.100.1, `20ddd0171`), the wallet firmware of `main` at `4ed61c7`
for twelve of them: `cargo build --release -p specte-board --features wallet --locked --offline`.
`hw` is the checkout `/root/src/worktrees/specte-rs-mission-hw`; `co` is a second worktree of the
same repository at the same commit, under `/tmp`. "another" home is a `CARGO_HOME` under `/tmp`
whose `registry` and `git` are symlinks to those of `/root/.cargo`.

| build | checkout | target directory | home of cargo | what the compiler is told | image, bytes | `image.crc32` | sha256 of the image |
|---|---|---|---|---|---|---|---|
| `a` | `hw` | `/root/.cargo-target-specte-mission-hw/a` | `/root/.cargo` | nothing | 1,604,724 | `0x9876d387` | `6fa30793d8cebf7c78aa0759898d68f3f20c4ed3022bcd5ec384d2d5ef7cce3f` |
| `b` | `hw` | `/root/.cargo-target-specte-mission-hw/b-with-a-longer-name` | `/root/.cargo` | nothing | 1,604,748 | `0xb30f7563` | `d7d50df95c5891ab0254137de7705f07a51a92b09a6a10aee9590f70df906f87` |
| `c` | `co` | `/root/.cargo-target-specte-mission-hw/c` | `/root/.cargo` | nothing | 1,604,700 | `0x4998b72c` | `c65ce921e62bf4e30209a9d42b4dcc771a04014b5731e04c00fe4a1720e44800` |
| `d` | `hw` | `/root/.cargo-target-specte-mission-hw/d` | another | nothing | 1,606,628 | `0xebbe032b` | `c88067a0abe0142e4e210fd7fef79c886ab7b20a0cbf4c3a93c5f72d9d180af7` |
| `e` | `hw` | `/root/.cargo-target-specte-mission-hw/e` | `/root/.cargo` | the remaps, in `RUSTFLAGS` | 1,600,196 | `0x3073408d` | `ce1d3b4f13ca86b1467effa9629839b8bdfea9b803512b0a30e844d7d936187b` |
| `g` | `hw` | `/root/.cargo-target-specte-mission-hw/g` | `/root/.cargo` | the wrapper, its first form | 1,603,172 | `0x1c55b60d` | `caf4ecfd45b3160a1ff203f9fb64cb9c147ef454ef5a2c2ec20ee60d7b8a8d32` |
| `g2` | `hw` | `/root/.cargo-target-specte-mission-hw/g2` | `/root/.cargo` | the wrapper | 1,603,292 | `0x558dd2c5` | `1d8f9581b071d24f91e26bf5e91d9fb39ea060b266be940ec839f6937dc1cb0a` |
| `g3` | `hw` | `/root/.cargo-target-specte-mission-hw/g3-with-a-much-longer-name` | another | the wrapper | 1,603,292 | `0x558dd2c5` | `1d8f9581b071d24f91e26bf5e91d9fb39ea060b266be940ec839f6937dc1cb0a` |
| `h` | `co` | `/root/.cargo-target-specte-mission-hw/h-with-a-much-longer-name` | another | the wrapper | 1,603,356 | `0xf0a73381` | `f8310a90739babe702fc015c0e3563b877b094ca2519b4cac8bc36e0dbc6ed99` |
| `x` | `hw` | `/root/.cargo-target-specte-mission-hw/x` | `/root/.cargo` | the box | 1,603,340 | `0xddd7d3fe` | `697304fd4556f3d2d68d265957bcf4062db5c0296a8783b2161d370f584d230d` |
| `y` | `co` | `/root/.cargo-target-specte-mission-hw/y-with-a-much-longer-name` | another | the box | 1,603,340 | `0xddd7d3fe` | `697304fd4556f3d2d68d265957bcf4062db5c0296a8783b2161d370f584d230d` |
| `z` | `hw` | `/root/.cargo-target-specte-mission-hw/z` | `/root/.cargo` | the box | 1,603,340 | `0xddd7d3fe` | `697304fd4556f3d2d68d265957bcf4062db5c0296a8783b2161d370f584d230d` |

- `a` and `b` differ in one string only: the path of the file that `embassy-stm32` generates, under
  the target directory.
- `e`: the remaps given to cargo in `RUSTFLAGS` take the paths out of the image, and change the
  name of the build directory of `embassy-stm32` (`43896681188d7a85` in the plain builds and in the
  box, `78cba984e871832b` here): cargo hashes the rustflags into that name.
- `g2` and `g3`: with the wrapper (`RUSTC_WRAPPER`: the remaps are given to the compiler, not to
  cargo) the image is the same for another target directory and another home of cargo. The ELFs
  differ, 13,243,248 and 13,252,976 bytes: the debug information names the paths.
- `h`: in another checkout the wrapper is not enough. The 117 strings the filter keeps are those of
  `g2`, and the image is still larger (`text` 1,603,268 against 1,603,252 by `arm-none-eabi-size`).
- `x`, `y`, `z`: the box gives the same image and the same ELF (13,253,568 bytes,
  `d783f98236479b8402d4984e2e52045438487135e0968ec5364c804cf94ba59e`), byte for byte. The builds began at 19:39:15, 19:40:20 and 19:41:17 UTC.

## Why a plain build is a build's

The panic locations a Rust binary carries are the paths of the source files as the compiler was
given them. Cargo gives the crates of the board's workspace relative to its root, and everything
else absolute: the crates that the workspace names by a path outside its root (`specte-crypto`,
`specte-model`, `specte-wallet`), the crates of the registry and of git, the code a build script
generated under the target directory, and the standard library when a crate of the build
instantiates a generic of it. Four roots: the checkout, `CARGO_HOME`, the target directory, the
sysroot.

Remaps take the strings out (`e`, `g`, `h`). What stays is cargo's own. The identity of a unit,
the hash that ends the symbols and names the directory a build script writes to, is made from the
package, its version, its features, its dependencies and the rustflags; for a dependency given by a
path outside the root of the workspace, the path is in it too. So the six crates of the checkout
(`specte-board`, `-crypto`, `-device`, `-model`, `-render`, `-wallet`) have another hash in another
checkout, where the crates of the registry and of git keep theirs. Another hash gives other symbol
names, and other symbol names give another layout (`h`). Cargo has no option that makes that hash
the same everywhere.

## The box

`in-the-box.sh`, in the directory of this record, as it ran:

```
in-the-box.sh <label> <checkout root> <real target dir> [the real home of cargo]
```

It runs the build under bubblewrap (`bwrap` 0.9.0) with the checkout bound at `/src`, a directory of
two symlinks at `/cargo` (`registry` and `git`), the real target directory at `/target` and the
sysroot at `/rustc`. The environment is cleared and set anew (`PATH=/rustc/bin:/usr/bin:/bin`,
`CARGO_HOME=/cargo`, `CARGO_TARGET_DIR=/target`, `HOME` and `TMPDIR` under `/tmp`), the network is
away, and `cargo` is the one of the toolchain, not a proxy of rustup. No flag is given to the
compiler and no wrapper stands before it: every path the compiler is told, and every path cargo
hashes, is the same whatever the real ones are. The build took 45 seconds (`x`).

The paths in the image then: 9 under `/src/rust/` (the three crates outside the board's workspace
root), 71 under `/cargo/registry/src/index.crates.io-1949cf8c6b5b557f/`, 2 under
`/cargo/git/checkouts/`, 1 under
`/target/thumbv7em-none-eabihf/release/build/embassy-stm32/43896681188d7a85/`, 20 under `/rustc/`
(the sources of the standard library), and 11 relative paths of the board's workspace.
`x-hw-box.paths-bin.txt` has them, with three strings of the filter that are not paths.

The image of the box is 1,384 bytes smaller than the plain one of the same commit (`a`): the
fixed names are shorter.

## On the board

`main` at `9beb203`, built in the box from the checkout `co` (`m9beb203-box.result.json`):
1,608,996 bytes, crc32 `0xafbdaa85`, sha256 `b2ec4c833b3eff4bf29f2439b2a3d0da9c1a6f287344901421349d448e1c6d2e`. It is on the board
since 20:24 UTC, written by OpenOCD at the owner's word (#113, #39), and the twelve journeys ran on
it: twelve of twelve.

## Limits

- One host. The image still depends on the toolchain (the version of rustc, and rust-src being
  there), on the registry (`index.crates.io-1949cf8c6b5b557f`: the crates and their versions that
  `Cargo.lock` names) and on `arm-none-eabi-objcopy` (2.42 here). A second host was not tried:
  `ai-legion-small` has `bwrap`, docker and `arm-none-eabi-objcopy`, and a toolchain of rustup whose
  version was not read.
- As root. For a user without privileges `bwrap` fails on this host: "setting up uid map: Permission
  denied" (`kernel.apparmor_restrict_unprivileged_userns=1`).
- The build is `--locked --offline`, with the registry already there: nothing in the box can fetch.
- The ELF and the image are the same. The log of the build and its timing are not part of the claim.

## Not done

- A tool in the repository that runs the box build, so that a release names its image by commit.
- A second host, and a way for a session without privileges.
- One workspace for the board's crates and the three they name by path, which would take the path
  out of the hash at the root: a change of layout for the owner and the lanes to decide.

## Where else

The evidence is next to this record, in `2026-12-09-reproducible-image/`: the three scripts as they
ran (`build.sh`, `rustc-remap`, `in-the-box.sh`), one `result.json` per build, the sizes of `x` and
`h`, and the paths and the log of `x`. `/root/bench/SEATS.md` has the holds of the seat for the run
that put the image on the board. #113 has that run.

## Later the same night: the tool, and the second host (from 22:29 UTC)

`rust/board/tools/build_image.py` runs the box build from any checkout, with the toolchain that
`rust/board/rust-toolchain.toml` pins (1.100.1). On `4ed61c7` it gave the image of this record
again, `697304fd…`, and on `9beb203`, the image that went on the board, `b2ec4c83…`. It did so
on ai-legion as root (a namespace of bubblewrap, and a container) and on ai-legion-small as a
user without privileges (a container), and the ELF was the same everywhere, `1453d80a…`.

Four things came out of moving the box onto another host and into a container, and the tool
differs from `in-the-box.sh` for them:

- The home of cargo was two links here (`/cargo/registry` to `/root/.cargo/registry`). rustc
  names the directory it runs in by the path behind the link, and cargo runs it in the directory
  of the crate: the ELF of this record carries `/root/.cargo/registry/…` in 34 places
  (`DW_AT_comp_dir`), so it was the same on one host only. The tool binds the home of cargo.
- The sources of the standard library are an input of the image. With them on disk the panic
  locations of code of the standard library name the files on disk
  (`/rustc/lib/rustlib/src/rust/library/…`); without them, the path of the build of the
  toolchain (`/rustc/<commit>/library/…`), 20 bytes longer each. A toolchain installed without
  `rust-src` gave another image of `9beb203`, `0d99727b…`, 160 bytes more (eight files).
- The build script of embassy-stm32 runs `rustfmt` on the code it generates when `rustfmt` is on
  the path, and goes on when it is not. A toolchain installed without rustfmt gave another image
  of `9beb203`, `4165034c…`, 59 bytes apart (the panic locations of the generated code). For
  this and for the sources the pin names the component, the box sees of the toolchain `cargo`,
  `rustc` and what the pin names, and the tool refuses a toolchain that lacks one.
- A container with `gcc-arm-none-eabi` and not `libnewlib-arm-none-eabi` gave the same image and
  another ELF (the line tables of the C object of secp256k1). `image-box.Dockerfile` carries
  both.

Two things of the hosts. On both a plain user cannot make a namespace
(`kernel.apparmor_restrict_unprivileged_userns=1`), so the second host, as `ubuntu` with the
group of docker and nothing else, built in the container; `--check` says which box a host can
use. And on ai-legion the container is built with `--network host`: the resolvers of its daemon
do not answer from containers.

A third, from the second host with the committed tool (23:36 to 23:41 UTC). rustup installs
what a pin names where the pin applies, in a toolchain that is there already as in one it
installs itself: three components came with the first `rustc` called in `rust/board` of a
checkout that has the pin. Where no pin applies it gives the toolchain by default and installs
nothing. The tool looked for the toolchain in the directory of the checkout, and `9beb203` has
no pin: on the second host it found a 1.100.1 without rustfmt and refused, with the line that
adds it. Since then it asks where the pin applies that it builds with, which for a commit of
before the pin is the one of the checkout of the tool.

What is still not done is the third point of "Not done", and what a release is to name.
