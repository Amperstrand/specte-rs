# Task: specter-core, wallet logic and legacy vectors (Part 09)

You are a Bitcoin-protocol engineer. Goal: the wallet core of the new implementation, written from
the spec and checked against answers recorded from the legacy device, with cryptography behind
one trait.

## Preconditions (stop if any fails)

- Part 02 is done: `/root/rewrite/specte-rs` has a Rust workspace whose layout the owner calls
  final enough to build on.
- `/root/rewrite/specte-rs` has at least one commit, so a worktree can be made:
  `git -C /root/rewrite/specte-rs worktree add /root/src/worktrees/specte-rs-core -b amperstrand/specter-core`.
- Part 04 has fixed the licence.

## Inputs, read-only

- `spec/flows/host.json` (the 18 host commands and their error answers), `spec/menus.json`,
  `spec/stories/legacy_v1.json` (the test mnemonic, fingerprint, xpub), `spec/legacy/strings.json`.
- Legacy behaviour: `/root/src/specter-diy/src/apps/*` and `src/keystore/*` (read for meaning;
  the Rust code is written from the spec and the recorded answers, not translated line by line).
- The lane's research notes: `/root/rewrite/specte-rs/docs/research/wallet-test-vectors.md` and
  `legacy-mirror-method.md` (Passes 1 and 2).

## What to deliver

1. `specter-core`: descriptor parsing with the legacy grammar, BIP-32 derivation, xpub export in
   every format the device offers, the signing policy (what the user is shown before signing),
   PSBT partial signatures, signmessage, BIP-85, labels and wallet persistence records.
2. A `Crypto` trait with two implementations:
   - `VectorCrypto`: returns recorded legacy answers keyed by a hash of the request; an
     unrecorded request is a hard error, never a default;
   - `RealCrypto`: the `bitcoin`, `miniscript`, `secp256k1` (or `k256`), `bip39`, `bip32` crates.
3. A recorder: a host tool that drives the legacy simulator through its USB host channel (import
   the Specter driver read-only from `/root/rewrite/specte-rs/python`) and stores answers under
   `tests/vectors/` with provenance: command, legacy commit, simulator binary checksum.
4. Tests: every recorded vector exact with `RealCrypto`; `VectorCrypto` passes the recorded cases
   and errors on an unseen request; property tests for round trips (parse/export, serialize/
   deserialize); negative tests for malformed descriptors and PSBTs with the legacy error texts.

## Definition of done

- `cargo test` green on the host; `cargo clippy --all-targets` clean.
- The core builds without `std` for `thumbv7em-none-eabihf` (size report: text and data), even if
  it does not fit yet; record the numbers.
- `cargo deny check licenses` passes.
- No user-visible string typed by hand: texts come from generated constants out of
  `strings.json`.
- A table in the report: vector class, count, exact or verify-only (signatures made with the
  hardware RNG can only be verified).

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start. Never use the shared regtest node on port 18443.
  Debug builds only; release builds through `heavy`.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
