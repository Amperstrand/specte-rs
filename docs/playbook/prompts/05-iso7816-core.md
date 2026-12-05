# Task: permissive ISO 7816 smartcard protocol core (Part 05)

> **SUSPENDED, do not run (owner directive, 2026-12-05 afternoon).** Licensing is not a
> constraint for now and existing code is to be preferred. The ISO 7816 / CCID stack already
> exists in `/root/src/ccid-firmware-rs` (`crates/ccid-core`, `crates/card-interface`,
> `crates/ccid-protocol`, `crates/boards`) and is the primary firmware for the Specter shield on
> the F469. Adopt it. This file stays as the description of a clean-room rewrite, in case one is
> wanted later.

You are an embedded-Rust engineer. Goal: a `no_std`, sans-IO crate that speaks ISO 7816-3 to a
contact smartcard (the protocol layer a card reader or a card client needs), under a permissive
licence, written clean-room. Start your first reply with one line naming this task file.

## Clean-room rule (binding)

- Do not open, read, search or copy from any checkout of the GPL-licensed firmware
  `ccid-firmware-rs`. Known checkouts: `/root/src/ccid-firmware-rs`, `/root/src/ccid-wt142`,
  `/root/src/ccid-wt180`, `/root/src/ccid-vjavacard`, `/root/src/worktrees/ccid-firmware-rs`.
  If you need that code to proceed, stop and report.
- The three crates already in the target repository are `GPL-2.0-or-later`. Take no code, types,
  names or comments from them.
- Learn the protocol from public descriptions only: the freely published standard texts and
  application notes (for example ETSI TS 102 221 for the UICC-terminal interface), public ATR
  reference lists, and the documentation of the `iso7816` crate on docs.rs (read for protocol
  understanding, copy no code whatever its licence). List every source you used in the report.

## Where things are

- The repository is already cloned at `/root/src/worktrees/amp-embedded-common-iso7816`, on
  branch `amperstrand/amp-iso7816` (created from `587769e`). Do not re-clone, do not switch
  branches. Read its `AGENTS.md`, `README.md` and `LICENSES.md` first.
- The new crate lives at `crates/amp-iso7816`. The workspace uses an explicit member list in the
  root `Cargo.toml`: add it there.
- Scratch directory: `/tmp/opencode/specter-iso7816/`. Build output goes to
  `/tmp/opencode/specter-iso7816/target` only (see the disk rules).
- Toolchain: stable 1.100 is installed. The repository's CI pins Rust 1.92, which is not
  installed and must not be installed. Rust 1.90.0 is installed and is the conservative proxy:
  code that compiles with 1.90.0 also compiles with 1.92.

## Licence (decided, do not fail closed)

The owner decided on 2026-12-05 that everything produced for this programme is permissively
licensed. The crate is `MIT OR Apache-2.0`, the form the repository's `LICENSES.md` names. Its
provenance is clean-room: original work, written from public descriptions. Record exactly that in
a new component section of `LICENSES.md`, in the style of the existing sections, including the
list of sources consulted. Do not mark the crate `GPL-2.0-or-later`.

## What to deliver, in this order

Each step leaves the workspace green before the next one starts.

1. Crate skeleton, zero dependencies in the core. ATR parsing for the parameters the protocol
   needs (supported protocols T=0 and T=1, Fi and Di, IFSC, guard time, waiting integer). APDU
   command and response, status words.
2. T=0: a step machine (command, procedure bytes, GET RESPONSE, ENVELOPE chaining).
3. T=1: block framing (I-, R- and S-blocks), PCB, sequence numbers, LRC and CRC-16, chaining with
   IFSC and IFSD negotiation, resynchronisation, error recovery with the retry limit from the ATR.
4. Driver behind feature `hal`: blocking `embedded-hal` 1.0 (the crate is in the local registry),
   compiled on the host, marked "not validated on hardware" in the README. It is the only
   dependency the crate may have.
5. Documentation: crate `README.md`; the `LICENSES.md` section; add the crate to the Layout tree
   in `AGENTS.md` and to the component list in `README.md`. Change nothing else in `AGENTS.md`.

Design rule for the core: pure state machines over byte buffers, no I/O types, no clocks, no
allocator.

Deliberately out of scope, to be listed under "left out" in the README: an async or Embassy
driver (it needs smartcard-mode support in the board support package first), USB CCID, and
every protocol other than T=0 and T=1.

## Tests

- A scripted fake card in the test suite answers each layer, including the failure paths: parity
  error then resend, wrong sequence number, resynchronisation, retry limit overrun, chained long
  responses in both protocols.
- A fake card written by the same hand is not an oracle. Add at least two byte-exact message
  exchanges for T=0, two for T=1 and two parsed ATRs taken from public documentation, each with
  the source cited (document, section or page) in a comment.

## Disk rules (binding)

The root disk has about 5 GB free and other work is consuming it.

- `export CARGO_TARGET_DIR=/tmp/opencode/specter-iso7816/target` for every cargo command. Never
  build into the repository's `target/` or the home directory.
- Before every cargo command check `df --output=avail -B1 / | tail -1`. Below 2684354560
  (2.5 GB): stop building and report. The work already done stays as it is.
- `/srv/opencode_scratch` is a sparse image on the same full disk. Never write there.
- No toolchain, target, component, crate index refresh or system package may be installed or
  updated. Run cargo with `--offline` where it works; if a crate is missing, retry once without
  `--offline` and name what was downloaded.
- Debug builds only. At the end, report `du -sh` of the target directory, then delete it.

## Definition of done

- `cargo test --workspace --offline` passes, and the new crate's tests are visible in the output.
- `cargo build -p amp-iso7816 --target thumbv7em-none-eabihf --no-default-features` and the same
  with `--features hal` succeed (the target is installed).
- `cargo +1.90.0 check -p amp-iso7816 --all-features` succeeds.
- `cargo fmt --check` and `cargo clippy --all-targets -- -D warnings` are clean for the whole
  workspace.
- The commands in `.github/workflows/ci.yml` (read the file, change nothing in it) run green
  locally with the build directory above.
- `Cargo.toml` of the crate states `license = "MIT OR Apache-2.0"`; `LICENSES.md` has the new
  section; the crate `README.md` states what is verified (host tests), what is not (any real
  card), and what is left out.
- A short note in the crate README on how conformance will be measured later: recorded card
  traffic replayed into the fake card, once such recordings exist in a permissively licensed
  place.

## Standing rules

- English only. No commits, no pushes, no pull requests; end with `git status --short` and
  `git diff --stat`.
- Do not start, repair or mention restoring any CI runner. Do not use the bench. No network
  services.
- Never kill a process you did not start. When listing processes, show pid, executable and start
  time only, never command lines.
- A check that cannot decide fails loudly. Never turn a failed check into a skip.
- Do not touch `/root/src/specter-diy`, `/root/src/worktrees/specter-diy-testbed` or
  `/root/rewrite`.
- If a premise of this file is false (for example the repository's rules forbid a permissive
  crate, or the target cannot be built offline), stop and report what you found.
- If your context was compacted, read this file again before the final report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output.
