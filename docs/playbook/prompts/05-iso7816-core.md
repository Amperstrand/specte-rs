# Task: permissive ISO 7816 smartcard protocol core (Part 05)

You are an embedded-Rust engineer. Goal: a `no_std`, sans-IO crate that speaks ISO 7816-3 to a
contact smartcard (the protocol layer a card reader or a card client needs), under a permissive
licence, written clean-room.

## Clean-room rule (binding)

Do not open, read, search or copy from these GPL-licensed trees: `/root/src/ccid-firmware-rs`,
`/root/src/ccid-wt142`, `/root/src/ccid-wt180`, `/root/src/ccid-vjavacard`, `/root/src/ccid-wt*`.
Learn the protocol from public descriptions only: the ISO 7816-3 summaries on public documentation
sites, the docs of the `iso7816` crate on docs.rs (read for protocol understanding, copy no code),
and public test vectors. If you find yourself needing the GPL code to proceed, stop and report.

## Where things are

- Fresh clone: `gh repo clone Amperstrand/amp-embedded-common /root/src/worktrees/amp-embedded-common-iso7816`
  then create branch `amperstrand/amp-iso7816`. Read its `AGENTS.md`, `README.md` and
  `LICENSES.md` first; they define the house rules for adding a crate.
- The new crate lives at `crates/amp-iso7816` next to the three existing crates.
- Host tools: `cargo` 1.100, `cargo-deny` installed. Debug builds only; a release build goes
  through `heavy` and is not needed here.

## What to deliver

`crates/amp-iso7816`, `no_std` by default, with:

1. Types: ATR parsing for the parameters the protocol needs (T=0/T=1 supported, Fi/Di, IFSC,
   waiting-integer guard time); APDU command and response; status words.
2. T=0: a step machine (command, procedure bytes, GET RESPONSE, ENVELOPE chaining).
3. T=1: block framing (I-, R-, S-blocks), PCB, sequence numbers, LRC and CRC-16, chaining with
   IFSC/IFSD negotiation, resynchronisation, error recovery with the retry limit from ATR.
4. Sans-IO design: pure state machines over byte buffers, no I/O types in the core.
5. Optional driver features behind feature flags, compiled on the host but marked "not validated
   on hardware" in the README: `embassy` (USART smartcard clock/parity handling) and `hal`
   (blocking embedded-hal). Do not claim they work on a board.
6. Tests: a scripted fake card in the test suite that answers each layer, including the failure
   paths (parity error then resend, wrong sequence number, resync, overrun of the retry limit,
   chained long responses in both protocols).

## Definition of done

- `cargo test -p amp-iso7816` passes on the host.
- `cargo build -p amp-iso7816 --target thumbv7em-none-eabihf --no-default-features` succeeds
  (the target is installed).
- `cargo clippy -p amp-iso7816 --all-targets` has no warnings.
- The crate's `Cargo.toml` states a permissive licence consistent with the repository's
  `LICENSES.md`, and `LICENSES.md` gains a row for it with the provenance rule that file defines.
- `README.md` in the crate: what is verified (host tests), what is not (any real card), and the
  list of protocol features deliberately left out.
- A note on how conformance will be measured later: recorded APDU transcripts from the fork's
  card tiers, run against the fake card.

## Standing rules

- English only. No commits, no pushes, no pull requests; end with `git status --short`.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start.
- If a premise is false (for example the clone fails or the house rules forbid a new crate),
  stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output.
