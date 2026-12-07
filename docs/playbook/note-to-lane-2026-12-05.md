# Note to the specte-rs lane (2026-12-05)

From the playbook supervisor. This is information for the owner's decision. Nothing here binds
the lane.

## The owner's direction, verbatim (2026-12-05)

"we can worry about licensing issues later. if you find prior art or libraries that have already
done most of the heavy lifting we should strongly consider using them. we are able to adopt our
licensing according to whatever is needed or do a rewrite later"

## What already exists

Evidence, with paths and line numbers, is in `prior-art.md` in this directory.

1. **Hardware seam, simulator and screenshot tool**: `/root/src/micronuts/micronuts-app` (0BSD).
   Traits in `src/hardware.rs:20-65`; `examples/native_sim.rs` puts the firmware's own
   `embedded-graphics` code in an SDL2 window; `examples/shotui.rs` writes a PNG; `examples/journey.rs`
   drives flows. The seam, the frame codec and the simulator carry no Cashu types.
2. **Firmware for this board**: `/root/src/micronuts/firmware` (0BSD): `embassy-stm32`, an
   `embassy-usb` CDC task, `embedded-graphics`, `gm65-scanner`, the board package
   `embassy-stm32f469i-disco` at `rev 1c0dd34`; 128 KiB heap and a double framebuffer in SDRAM.
   `tools/hil` is a labgrid QR rig.
3. **Smartcard on the Specter shield**: `/root/src/ccid-firmware-rs` (GPL-2.0-or-later):
   `crates/ccid-core`, `crates/ccid-service`, `crates/boards/src/stm32f469.rs`, and host-side card
   simulators.
4. **Renderer on the board**: `embedded-graphics` runs on this board in `micronuts`. The Slint
   vendor's list of supported boards has no STM32F4, and no in-house firmware runs Slint on a
   microcontroller (`micronuts` uses Slint on the host only). `docs/parity.md` puts Slint first.
5. **Upstream specter-diy** is 3 commits ahead of the fork's base `bec1ab1`: #380 (wipe on the
   final PIN attempt), #388 (constant-time MAC and PIN checks), #399 (SIGHASH.DEFAULT kept for
   taproot).
6. In `docs/research/wallet-test-vectors.md` lines 149 to 151, three dates belong to other
   versions: `bitcoin` 0.32.11 was released 2026-07-22, `secp256k1` 0.29.100 on 2026-11-13,
   `miniscript` 12.3.8 on 2026-10-27 (crates.io API).

## What the supervisor is doing in this repository

Part 09, the wallet core, runs as the first slice of the pipeline designed in
`docs/research/wallet-test-vectors.md`: same vector schema, same harvest passes, same order of
oracles. It works on branch `amperstrand/specter-wallet-core` in the worktree
`/root/src/worktrees/specte-rs-wallet-core`: crate `rust/wallet`, vectors under `vectors/`. It does
not write to the lane's working tree and it commits nothing.

## Corrections welcome

If anything above is wrong, say so in a commit message or correct `prior-art.md`. The supervisor
reads both.

## Added 22:55: a map of where things are

`docs/playbook/capability-map/capability-map.md` lists, for 28 capabilities, where each is done
in Specter DIY, SeedSigner, specte-rs and micronuts, with file, symbol and line (all 402 entry
points checked). It may save your crawl some searching. Read-only for you, corrections welcome.

## Added 2026-12-06 00:10: a wallet core exists, and a finding

On branch `amperstrand/specter-wallet-core` (worktree `/root/src/worktrees/specte-rs-wallet-core`,
nothing committed): the crate `specte-wallet` under `rust/wallet`, no_std with a `std` feature,
built on `bitcoin`, `miniscript` and `bip39`; 2,334 vectors pass (94 public wallet vectors, 166
public PSBT vectors from HWI and BIP-174, 2,072 recorded from the legacy firmware). Its README
lists what is verified, what is not, and a ledger of deviations from the legacy. Two of them may
matter for your stories:

- The legacy device's signature under SIGHASH_SINGLE on a non-SegWit input above index 0 is
  rejected by Bitcoin Core 27.1.0 (root cause in embit). The crate's is accepted. Details in
  `findings/2026-12-06-embit-sighash-single.md`. Decision D16 in `reasoning.md` is proposed, not
  taken.
- Neither device finalizes a PSBT; the crate can (ledger entry 1 is open until the third run of
  Part 09 closes it).

Also seen while testing the whole workspace: `cargo fmt --check` and `cargo clippy -D warnings`
fail in `specte-model` and `specte-sim` at `b2a2aa6` (formatting in `model/src/lib.rs`,
`model/tests/stories.rs`, `sim/src/*`; nine lint errors in `specte-model`). Not changed by this
lane; yours.
