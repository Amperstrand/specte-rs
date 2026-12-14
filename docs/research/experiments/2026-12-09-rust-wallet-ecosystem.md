# What the Rust wallet ecosystem depends on, and what specte-rs should take from it

2026-12-09. A reading for the wallet-stack lane, ordered by the owner: what wallets of the
Rust ecosystem build on, so that specte-rs rolls nothing of its own where a crate in use
exists. The method: the manifests of each project were read at the commits named below, and
a lock file where one version was needed. Krux and SeedSigner were read for their QR codes
only. No code was audited, and nothing here says a crate is to be trusted: it is a map of
what is in use. The figures of crates.io are of this day.

## Who was read

| project | what it is | read at | where |
|---|---|---|---|
| VLS, Validating Lightning Signer | a Rust library that checks what a Lightning node asks its signer to sign; it has a bare-metal signer for an STM32F413 | `fcdb780`, 2026-12-08 | `gitlab.com/lightning-signer/validating-lightning-signer` |
| BitBox02 firmware | the firmware of the BitBox02: Rust on a C HAL, an STM32U5 | `cbcce40`, 2026-12-08 | `github.com/BitBoxSwiss/bitbox02-firmware` |
| Bitkey | a self-custody wallet with an app, hardware and recovery tools; its app is built on BDK | `b0e0232`, 2026-11-24 | `github.com/proto-at-block/bitkey` |
| Liana | the wallet with time-locked recovery paths | its manifest on `master` | `github.com/wizardsardine/liana` |
| BDK, the Bitcoin Dev Kit | the wallet library under Bitkey's app | through Bitkey's manifests | `github.com/bitcoindevkit` |
| Krux | a signing-device firmware in MicroPython, on the K210 boards (M5StickV, Amigo); the next wallet to mirror | `659df8d`, 2026-12-02: its README, its manifest, the files of its QR codes | `github.com/selfcustody/krux` |
| SeedSigner | a signing device on the Raspberry Pi Zero; the next wallet to mirror | `5f7bffd`, 2026-12-06: its README, its note on the QR formats, its models of the seed and of the QR codes | `github.com/SeedSigner/seedsigner` |

Not read: Ledger's application (its modern one is C) and Trezor's firmware. Specter-DIY, the
wallet mirrored first, was read for what it uses, at `8eab8c3`: `embit`, a Python library
with C under it, in sixteen files of its `src/`, for the keys, the descriptors and the
PSBTs; `qrcode` for the codes; UR and BC-UR for the codes it animates (`microur` and
`bcur`, which three files import and its Makefile freezes into its unix build); and BIP-85
(`src/apps/bip85.py`).

## What they build on

Every project read builds on the same crates of rust-bitcoin, and none of them writes
cryptography: the signatures come from libsecp256k1, the C library, through its bindings.

| what | what is used | by |
|---|---|---|
| transactions, PSBTs, keys, addresses | `bitcoin` (rust-bitcoin) | VLS 0.32.102, BitBox 0.32.7, Liana 0.32, Bitkey 0.32.8 (the version its app pins for BDK) |
| descriptors, scripts, the satisfaction of a policy | `miniscript` (rust-miniscript) | BitBox 13.0.0, Liana 12.0, Bitkey 12.3.5, and BDK |
| signatures on secp256k1 | the bindings of libsecp256k1: `secp256k1` under `bitcoin`; BitBox its own, over `secp256k1-zkp`; Bitkey a fork that carries FROST | all |
| mnemonics | `bip39` (BitBox on a branch of its own) | BitBox, Liana 2.1 |
| Lightning | `lightning` (rust-lightning), `txoo`, `bitcoin-push-decoder` | VLS |
| hashes, MACs, key derivation outside Bitcoin | RustCrypto: `sha2`, `hmac`, `hkdf` | BitBox, Bitkey |
| encryption and key exchange | `chacha20poly1305`, `x25519-dalek`, `ed25519-dalek`, `p256`, Noise (`noise-protocol`, `snow`), `crypto_box`, and an AES of Bitcoin Core's (`ctaes`) | BitBox (its channel to the host, its backup), Bitkey |
| base64 | the `base64` crate (Liana 0.21, VLS and Bitkey 0.22); `binascii` at BitBox | all four |
| labels, message signatures | `bip329`, `bip138` | Liana |

rust-bitcoin is being split into smaller crates (`bitcoin-addresses`, `bitcoin-crypto`,
`bitcoin_hashes` on its line 1.x) and a 0.33 is in beta: the move will be one migration for
everyone who uses it, specte-rs included.

## What they write themselves

The parts each project writes are the wallet's own rules and formats, as at specte-rs:

- VLS: the policy engine (`vls-core`, `vls-policy-derive`) and the frontend that applies it
  (`vls-frontend`). What may be signed, never how.
- BitBox: its backup, its channel to the host, the driver of its secure chip, its bindings
  over secp256k1-zkp, and a BIP-32 of its own for Ed25519.
- Bitkey: FROST between the device and its servers, the delegation of a chain code, SPAKE2.

## What specte-rs has, against that

`rust/wallet` depends on `bitcoin` `=0.32.102`, `miniscript` `=13.2.0`, `bip39` `=3.0.0` and
`zeroize`: the same crates on the same line of versions (the lock of VLS has the same
`0.32.102`). Its feature `low-memory` is what BitBox and VLS each turn on for a
microcontroller, one feature each: `bitcoin/secp-lowmemory` (the small window of secp256k1)
at VLS, and `bitcoin_hashes/small-hash` at BitBox; BitBox's manifest says why it lists a
crate it does not call: to turn `small-hash` on.

| module under `rust/` | lines | what it is for | a crate in use | verdict |
|---|---|---|---|---|
| `crypto/src/base64.rs` | 127 | base64 on the wire: `bitcoin` offers it under `std` only | `base64` 0.22.1 (builds without `std`; Liana 0.21, VLS and Bitkey 0.22) | to take the crate |
| `wallet/src/slip132.rs`, `wallet/src/key.rs` | 171, 514 | the SLIP-132 versions of an extended key, which `bitcoin::bip32` cannot decode | `slip132` 0.10.2 (196,915 downloads, last changed 2024) | to be tried against what the device shows |
| `wallet/src/psbt.rs` | 729 | the checks the legacy makes, and a finalizer | none: `bitcoin` 0.32 ships no finalizer (`src/psbt/` has no such module) | to keep |
| `wallet/src/signing.rs` | 1,014 | the authorization to sign, bound to the bytes read | none: each project writes its own rules | to keep |
| `wallet/src/descriptor.rs`, `wallet/src/path.rs` | 1,114, 118 | reading and printing as the legacy does, with its error classes | `miniscript` for the script; `bitcoin::bip32` parses a path, but not with these errors | to keep: this is the behaviour mirrored |
| `crypto/src/message.rs` | 385 | `signmessage` as Electrum answers it, and the master blinding key of SLIP-77 | none among those read: `bip322` (0.0.12) is the standard BIP-322, another format | to keep: the legacy's format |
| `wallet/src/mnemonic.rs` | 79 | a wrap of `bip39` | | to keep |

## What is not built yet

The crates for what no lane has started, and who has it today:

| what | who has it | the crate | figures of this day |
|---|---|---|---|
| UR and BC-UR, for the QR codes a wallet animates (the QR rig is milestone 4, #57) | all three: Specter-DIY, Krux (`uUR`, a native module over the sources of `bc-ur`), SeedSigner (UR2) | `bc-ur` 0.19.2 (Blockchain Commons), `ur` 0.5.2 (`dspicher/ur-rs`) | 115,764 and 164,726 downloads |
| BBQr | Krux (`src/krux/bbqr.py`), SeedSigner (`models/decode_qr.py`) | `bbqr` 0.6.0 (`SatoshiPortal/bbqr-rust`) | 35,638 downloads |
| BIP-85 | Specter-DIY, SeedSigner (`models/seed.py`), Krux (the screens of it, in its documentation) | `bip85` 0.1.1 (`rikitau/rust-bip85`) | 4,924 downloads; last changed 2021 |
| a shared backup (SLIP-39) | in none of the files read of the three | `slip39` 0.1.1 (2020), `sskr` 0.12.0 (Blockchain Commons) | 3,166 and 100,713 downloads |
| MuSig2 | not looked for | `musig2` 0.4.1 | 541,556 downloads |

`bip85` and `slip39` have not changed in years: a lane that takes one reads it first.

## Practices worth taking

1. **The size of the image.** BitBox02 and the bare-metal VLS signer build at
   `opt-level = "z"` (the comment of VLS: "reduce flash size"). specte-rs took `"s"` in
    #45 and keeps it, on sixteen runs of the journeys; `"z"` is the next lever, for the day
    an image comes within 150 KB of the 2 MiB of the flash, and it lands only after a run of
    the journeys (the owner's word of 2026-12-09).
2. **One code, two platforms.** BitBox runs the logic of its firmware on the host through
   `bitbox-platform-host` (feature `testing`); VLS keeps `vls-signer-stm32` apart from
   `vls-core`. `cargo host-test` in `rust/board` is the same idea.
3. **A feature per application.** BitBox's `app-bitcoin`, `app-litecoin`, `app-ethereum`
   are the pattern for a feature per mirrored wallet.
4. **The chain of supply.** BitBox vendors its crates (`external/vendor/`, 222 directories);
   VLS runs cargo-deny (`deny.toml`); Bitkey pins the binary of cargo-deny (`bin/cargo-deny`)
   and keeps a list of allowed crates with a reason each (`allow-rust-packages.yaml`).
   specte-rs pins its versions and commits its lock; a run of cargo-deny on its licences
   and advisories would add the rest, and is a change to what judges the work.
5. **The same bytes for the same commit.** Bitkey remaps the paths of its build
   (`--remap-path-prefix`, in `app/rust/remap-rustc-paths.sh`). The image of specte-rs
   embeds the path of the checkout: report 5 has three digests for one commit.
6. **Written for agents too.** VLS (`AGENTS.md`, `CLAUDE.md`, `opencode.json`) keeps rules
   for the agents that work on it. The sources Bitkey publishes carry none.

## For the wallet-stack lane

Handed over as #74, with the two modules and what each keeps.

1. Take the `base64` crate in place of `crypto/src/base64.rs`, and keep its one rule of the
   legacy (line breaks and spaces are dropped before a request is decoded).
2. Try the `slip132` crate in place of `wallet/src/slip132.rs`; keep `HdKey` where the crate
   wants `std` or a version the device does not show.
3. Keep the four modules a crate does not have, and keep the reason each gives at its top.
4. For the QR rig (#57): take `bc-ur`, `ur` and `bbqr` from crates, as all three wallets
   to mirror have UR and two have BBQr.
5. A new dependency is pinned, and gets a line in this note saying who else uses it.

This note is advice to the lanes, not a gate (`AGENTS.md`): what no crate has is written,
and when a crate in use is passed over, an issue on this repository says why.

## What was taken since

A dependency taken from this note is recorded here, as the fifth practice above asks.

| date | crate | version, features | in place of | who else uses it | what it cost | why not the other candidate |
|---|---|---|---|---|---|---|
| 2026-12-11 | `base64` | `=0.22.1`, no default features, `alloc` (MIT OR Apache-2.0) | `rust/crypto/src/base64.rs` and the encoder of `rust/board/device/src/frame.rs` | Liana 0.21, VLS and Bitkey 0.22 | the image of the firmware, `wallet`, `opt-level = "s"`: 1,862,716 B on `7328b47`, 1,866,028 B with it (3,312 B more; 231,124 B free of the 2 MiB) | `base64ct` 1.8.3 (Apache-2.0 OR MIT) decodes without checking that the padding is well formed (its `Encoding::decode`), where the port refuses what it did not read whole. The decoder of the crate is also stricter than the one it replaces: text whose last bits are not zero (`Zm9=`) is refused |
| 2026-12-11 | `png` | `=0.18.1`, the default features (MIT OR Apache-2.0); host only | the two encoders of our own, `rust/sim/src/png.rs` and `rust/board/render/src/png.rs` | `image` (already in `rust/Cargo.lock` through Slint), the Rust crate of the format | nothing on the board: `specte-render` takes it behind its feature `png` and the firmware builds without that feature (`cargo tree --target thumbv7em-none-eabihf -p specte-board`: no `png`; the image is byte for byte the one of #237). `rust/board/Cargo.lock` gains 9 entries for the tests on the host: `png`, `fdeflate`, `flate2`, `miniz_oxide` twice, `crc32fast`, `simd-adler32`, `adler2`, and `zlib-rs`, which is in the lock and in no build; all of them MIT, Apache-2.0 or Zlib | the pictures the tests write are the same pixels and 19 to 92 times smaller (a page of the review: 1,152,953 bytes before, 22,101 to 59,622 now). No other candidate was measured: this is the crate the dependency graph already had |
| 2026-12-11 | `qrcodegen-no-heap` | `=1.8.1`, no feature and no dependency (MIT); in the firmware | the 180 lines of the encoder of our own in `rust/model/src/lib.rs` (`mod qr`: Reed-Solomon over GF(2^8), the function patterns, the placing of the codewords and the mask) | `micronuts` of this organization (`micronuts-app/src/display.rs`, `render_qr_code`); published on crates.io by `nayuki` (id 672172), the author of the algorithm, which the legacy firmware runs as its C module (`usermods/qrcode/qrcodegen`) | the image of the firmware, `wallet`, `opt-level = "s"`: 1,334,428 B on `e8006e6`, 1,335,492 B with it (1,064 B more; 761,660 B free of the 2 MiB); the recorded answers 475,624 B for 474,128 B. 7,836 bytes of the heap at each encode (two slices of 3,918, `Version::MAX.buffer_len()`), free at return. One code holds 2,331 bytes at level M for 213 | No other candidate was measured: this is the crate of the author of the algorithm and the one the organization already encodes with. `qrcode` 0.14.1 (in the cache of this host) brings the back-ends `image`, `svg` and `pic` in its default features. No entry for a crate with `qr` in its name in `rustsec/advisory-db` on 2026-12-11 |
| 2026-12-12 | `ur` | `=0.5.2`, no default features (`no_std + alloc`, MIT) | hand-rolling BC-UR 2.0 bytewords, CBOR fountain framing, and Luby-transform fountain coding in `rust/qr-encode` (#201) | `dspicher/ur-rs` (164,726+ downloads on crates.io); implements BCR-2020-005 UR + fountain coding used by Specter-DIY, Krux, and SeedSigner | not yet linked into the board firmware (Phase 1 crate `specte-qr-encode` builds for `thumbv7em-none-eabihf` with `--no-default-features`). `rust/Cargo.lock` gains 8 entries: `ur 0.5.2` (MIT), `minicbor 2.3.1` (BlueOak-1.0.0), `crc 3.4.0` (MIT OR Apache-2.0), `crc-catalog 2.5.0` (MIT OR Apache-2.0), `bitcoin_hashes 1.2.0` (CC0-1.0), `bitcoin-internals 0.6.0` (CC0-1.0), `rand_xoshiro 0.8.1` (MIT OR Apache-2.0), `rand_core 0.10.1` (MIT OR Apache-2.0) | `bc-ur` 0.19.2 (Blockchain Commons) is BSD-2-Clause-Patent (patent clause requires owner decision per `docs/coordination/README.md`); `foundation-ur` 0.5.1 is less widely adopted. `ur` 0.5.2 is MIT, `no_std + alloc`, `#![forbid(unsafe_code)]`, and matches legacy `microur` byte-for-byte on single-part and multi-part fountain frames |
| 2026-12-12 | `aes`, `cbc` | `aes = "=0.9.3"`, `cbc = "=0.2.1"`, no default features (`no_std`, MIT OR Apache-2.0) | hand-rolling AES-256-CBC for the Java Card `SecureChannel` protocol in `rust/smartcard` (#137) | RustCrypto (`RustCrypto/block-ciphers`, `RustCrypto/block-modes`), audited and used across `foundation-rs`, BitBox02, and Bitkey | not yet linked into the board firmware (`specte-smartcard` builds cleanly for `thumbv7em-none-eabihf` with `--no-default-features`). `rust/Cargo.lock` gains 8 entries: `aes 0.9.3`, `cbc 0.2.1`, `cipher 0.5.2`, `cpubits 0.1.1`, `cpufeatures 0.3.2`, `crypto-common 0.2.2`, `hybrid-array 0.4.16`, `inout 0.2.6` (all MIT OR Apache-2.0). Reuses existing `secp256k1 0.29.100`, `bitcoin_hashes 0.14.101`, and `zeroize 1.9.2` with zero duplicate versions | `ring` / `aws-lc-rs` require C/assembly toolchains and `std`; pure-Rust RustCrypto `aes` + `cbc` are `no_std`, MIT OR Apache-2.0, actively maintained, and verified byte-for-byte against legacy `securechannel.py` via independent Python cross-oracle vectors |

The QR tests keep what judges the encoder with it. The three whole codes written into them from
what the encoder of the port made (versions 2, 7 and 10) are made by the crate module for module,
and the fourth, the PSBT of 356 bytes (version 14), was read back from the literal of the test
by `zbarimg` and `zxing-cpp`: the output of an encoder is not a test of itself. The mask stays 0
and the level M, the settings the port drew with; the crate's own choice of the mask was not
taken, because no scanner has measured one against the other (#200, the rig of #57).
The decoder's side of the frame format stays written by hand in the tests of `frame.rs`: a test
that decoded with the crate the encoder uses would be the crate agreeing with itself. The two
PNG adapters stay one in `rust/sim` and one in `rust/board/render`, ten lines each on the one
crate: the simulator cannot depend on the renderer of the board, whose pins it inherits from
the workspace of the board (`workspace = true` resolves against the workspace of the build).

### Evaluated and kept

- **2026-12-14 (`#74`, read at `3c44105a`):** `rust/wallet/src/slip132.rs` and `HdKey` in
  `rust/wallet/src/key.rs` stay. `slip132` `0.10.2` (`BP-WG/descriptor-wallet`, Apache-2.0, last
  updated 2024-03-20, 197,455 downloads) carries the 20 version magic byte constants, but
  requires `std` unconditionally (`use std::...`, no `no_std` feature), depends unconditionally on
  `bitcoin ^0.29.2` with default (`std`) features alongside our `bitcoin = "=0.32.102"` plus
  `amplify ^3.14.2`, and does not zeroize extended private keys on drop. Two other crates.io
  candidates checked the same day — `xyzpub` `0.3.0` (MIT, `bitcoin ^0.29.0`) and `slip132-parser`
  `0.1.0` (MIT, `bitcoin ^0.32`) — also enable `bitcoin`'s default `std` feature unconditionally
  and cannot build for `thumbv7em-none-eabihf`. Keeping `rust/wallet/src/slip132.rs` (171 lines
  of production code) and `HdKey` preserves `no_std` builds, MIT licensing, zeroization on drop,
  and legacy `detect_version` account-path selection with zero added dependencies.
