# Decisions proposed by the wallet lane (2026-12-07)

Proposed by the lane `wallet/signing-stack` (worktree `specte-rs-wallet-stack`), for the
owner's word. Nothing here is committed. Every number has its source in the folder or in
`docs/spikes/wallet-mcu/wallet-mcu.md`.

## D1. The Bitcoin stack stays as pinned, built without default features

- **Context.** `specte-wallet` builds on `bitcoin = 0.32.102`, `miniscript = 13.2.0` and
  `bip39 = 3.0.0`, each without its default features, with own modules for what no crate of them
  provides (the wallet README, "Own modules"). The question was whether the three embedded
  signers that were read (VLS, PortAL, BitBox02) build on something else, or on the same crates
  with other features.
- **Decision.** Keep the three crates and the pins. They are the latest of their lines
  (`bitcoin` 0.32.102, `secp256k1` 0.29.100, `bitcoin_hashes` 0.14.101), `cargo audit` finds no
  vulnerability in the workspace lockfile after `serde_json` 1.0.157, and all three signers
  build on the same line: `bitcoin 0.32.x` (0.32.0 in VLS, 0.32.7 in BitBox02, 0.32 in PortAL),
  `secp256k1 0.29` with `lowmemory`, `bitcoin_hashes` with `small-hash`.
- **Consequences.** No migration. The feature sets of the signers are the evidence for D2.
  PortAL pins forks of `miniscript` and `bip39` by revision; specte-wallet uses the releases.
- **Evidence.** `dependencies.md` and `dependencies.json` in this folder
  (`tools/research/dep_compare.py`, host and `thumbv7em-none-eabihf` graphs of five projects);
  `/tmp/opencode/ref/deps/audit-specte-after.json` (scratch).

## D2. The device builds the crate with the feature `low-memory`

- **Context.** With the default `ECMULT_WINDOW_SIZE` of the C library behind `secp256k1`, the
  tables for verification are static data: two of 512 KiB and one of 64 KiB. The wallet probe
  is 1,874,324 bytes of flash with them, 89 % of the 2 MiB of the STM32F469. The Slint spike
  measured 225,017 bytes for a real window and 555,992 bytes for the model crate compiled whole:
  with the default tables the three do not fit.
- **Decision.** `specte-wallet` has the feature `low-memory` (`bitcoin/secp-lowmemory`,
  `bitcoin_hashes/small-hash`); the board build enables it. The host and the tests keep the
  default features.
- **Consequences.** 773,952 bytes of flash (37 %); with the window and the model about 529 KiB
  left for the board firmware (a sum of a probe and two crates compiled whole, not a program).
  The same vectors pass on the target, the same signatures and transaction. The stack is up to
  608 bytes deeper where SHA-512 runs. Verification and signing are slower; not measured (QEMU
  counts no cycles).
- **Evidence.** `wallet-mcu.md` sections 4.A, 4.B, 5; `logs/10-…` to `logs/41-…`.

## D3. One secp256k1 context per device; the crate takes the caller's

- **Context.** The crate built a context per call (`Secp256k1::signing_only()` in every
  derivation, `verification_only()` in every check). A context is 192 bytes and three
  allocations, so the cost per call is small, but a device holds one context for its life
  (BitBox02: one static context in `bitbox-secp256k1/src/lib.rs:101-127`).
- **Decision.** Every such operation has a form with the suffix `_with` that takes the caller's
  context (`HdKey`, `Descriptor`, `Signer`, `psbt`). The forms without the suffix remain and
  build a context per call: the host, the vectors and the model keep them.
- **Consequences.** Nothing that uses the crate changes. On the target the `_with` forms give
  byte-for-byte the signatures and the transaction of the others, with fewer allocations
  (`fingerprint` 1 against 2, a chain of five derivations 8 against 13, 20 addresses 812
  against 896) and 180 bytes less heap per call.
- **Evidence.** `wallet-mcu.md` section 4.C; `rust/wallet/README.md`, "Contexts of the caller".

## D4. An extended key is wiped when it is dropped

- **Context.** `HdKey` was `Copy`: it was duplicated by every assignment and never wiped.
  BitBox02 wipes its secrets with `zeroize 1.9.1`; VLS does not.
- **Decision.** `HdKey` is `Clone`, not `Copy`, and zeroes its 78 bytes on drop (`zeroize`
  1.9.2, `default-features = false`; one crate more in the lockfile).
- **Consequences.** A key is copied where a copy is meant (`*root` became `root.clone()` in the
  crate). The seed of a mnemonic is not wiped (`mnemonic::to_seed` returns its 64 bytes);
  `Signer` keeps `Clone`. Open, for the owner: wipe those too.
- **Evidence.** `rust/wallet/src/key.rs` (`impl Drop for HdKey`, the test
  `a_dropped_key_leaves_no_bytes_behind`).

## D5. Nothing is signed without an authorization bound to the reviewed PSBT

- **Context.** `Signer::sign` signs every input whose derivation names the wallet's root,
  whatever the transaction does with the coins. VLS refuses to sign an unapproved destination
  (`vls-protocol-signer/src/handler.rs:479`); PortAL signs before the user confirms.
- **Decision.** `signing.rs` separates the review from the signature. `Request::parse` reads
  the PSBT against a `Policy` and gives a `Summary` (what is spent, the fee, the change, every
  payment, the findings); `Request::authorize` turns an allowed request into one
  `Authorization`, bound to the SHA-256 of the exact bytes read, that cannot be copied and is
  spent by `sign`. The device flow is: read, show, the user confirms, authorize, sign.
- **Consequences.** A foreign input, a script that is not the derived one, a false change
  claim, a missing utxo, an unusual sighash type, a fee over its limit, or a taproot input stops
  the request before anything is signed. `Signer::sign` itself is unchanged, so a caller that
  wants no policy still has it: the integration of the device flow into the board firmware is
  the next lane's work. The fee rate is an estimate of the size once signed (documented
  constants), not the final size.
- **Evidence.** `rust/wallet/src/signing.rs` and `signing/tests.rs` (13 tests);
  `wallet-mcu.md` section 4.D (`review`, `authorize-sign`, `authorize-denied` on the target).

## D6. Taproot is denied until the crate signs it

- **Context.** The first slice left taproot out (40 vectors tagged). The crate verifies a
  Schnorr signature and does not sign for taproot scripts.
- **Decision.** `signing.rs` denies a taproot input (`taproot`) instead of signing the other
  inputs of a transaction it cannot read completely.
- **Consequences.** A taproot wallet is not served by the authorization path; that is the
  state of the slice, made explicit.
