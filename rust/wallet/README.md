# specte-wallet

The wallet core of the first slice, without an operating system: BIP-39 seed, BIP-32 keys, the six
script forms of the legacy's descriptor grammar, the signing path of a PSBT (sign, finalize,
extract), and the authorization that stands before it (`signing`). It replaces what `embit` and `PSBTView.sign_input` do for the device, with the crates
`bitcoin 0.32.102`, `miniscript 13.2.0` (both built without their default features) and `bip39`.

## What is verified, and against what

| Part of the crate | Reference | Result |
| --- | --- | --- |
| BIP-39 seed | legacy vectors (2) and the BIP-39 vectors | pass |
| BIP-32 keys | legacy vectors (`bip32.derive` 140, `bip32.parse` 59) and the BIP-32/49/84 vectors | pass |
| Descriptors of the legacy (`derive`, `parse`) | 1357 vectors recorded from the legacy test-suite | pass |
| Signatures | 515 vectors recorded from the legacy signer (`PSBTView.sign_input`), HWI and BIP-174 PSBT vectors; the bytes of the signatures against the 264 of the legacy vectors and the 13 of the proof of #181, and against the 12 of BIP-174 and HWI, made without the grind (`tests/signature_bytes.rs` of `specte-wallet-vectors`, ledger 12) | pass, except what the ledger lists |
| Finalizer and extractor | 2 `psbt.finalize` and 2 `psbt.extract` vectors of BIP-174 and HWI (the finalizer vectors cover `sh(multi)` and `sh(wsh(multi))` only, see below); an own regression test for `pkh`; Bitcoin Core v27.1.0 on a private regtest node | pass: 9 forms on all 81 rows (the `pkh` defect, ledger 1, is fixed) |
| The maps of the answer to a `sign` (`psbt::strip_for_response`) | the 13 signed transactions of the proof of 2026-12-10 (`docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json`), answered by the legacy simulator at `fa39eb7`; the 515 PSBTs of `vectors/legacy/signing.json`, read key by key with the embit of the oracle | pass: 13 of 13 byte for byte (ledger 13) |

Gates at the end of the third run: `cargo test -p specte-wallet -p specte-wallet-vectors` 2335
passed, 0 failed; (2026-12-07, lane `wallet/signing-stack`, with `signing.rs`: 2,334 vectors
and 32 unit tests pass, `cargo fmt --check` and `cargo clippy --all-targets -- -D warnings`
clean for the two crates; `tools/gate.sh all` passes over the workspace; the board build passes (it
caught one `std::` path in the finalizer in the second run, fixed; ledger 10); `cargo fmt --check`
and `cargo clippy --all-targets -- -D warnings` are clean for the two crates of this lane
(`-p specte-wallet -p specte-wallet-vectors`). For the whole workspace both fail: `cargo fmt
--all --check` in `rust/model` (2 files) and `rust/sim` (3 files; the crate is deleted since, D16), `cargo clippy --workspace
--all-targets -- -D warnings` in `rust/model/src/lib.rs` (`rust/sim` is not reached after those
errors); files this lane did not touch and does not change. `miniscript` 13.2.0 builds without
`std` as it is used here: the board build is the proof.

With the grind of #181 (2026-12-12, lane `wallet/low-r-signing`, ledger 12), on `main` at
`ba205af`: `cargo test --workspace --offline --no-fail-fast` in `rust/` passes 2,677 tests,
0 failed, 0 ignored, over the 18 test binaries of the five crates and their doc-tests (2,337 in
`specte-wallet-vectors`: the 2,334 vectors and 3 tests of the bytes in
`tests/signature_bytes.rs`; 55 unit tests of `specte-wallet`); `cargo check -p specte-wallet
--no-default-features --offline` passes; the board host tests pass 165, 0 failed (`cargo
host-test -p specte-device --offline --no-fail-fast` in `rust/board/`); the firmware with the
wallet links (`cargo build --release -p specte-board --features wallet`: 1,344,124 bytes of
text, 408 more than without the grind). `tools/gate.sh` was not run by the lane.

With the maps of the legacy's answer to a `sign` (#182, 2026-12-12, lane
`wallet/strip-signed-psbt`, ledger 13), on `main` at `f4fbea2`: `cargo test --workspace
--offline --no-fail-fast` in `rust/` passes 2,709 tests, 0 failed, 0 ignored, over 22 test
binaries and their doc-tests (64 unit tests of `specte-wallet`, 4 of `strip_for_response`; 84
in `specte-crypto`, 2 of them new in `tests/recorded.rs`; 2,341 in `specte-wallet-vectors`);
`cargo check -p specte-wallet -p specte-crypto --no-default-features --offline` passes; the
board host tests pass 199, 0 failed (`cargo host-test --offline --no-fail-fast` in
`rust/board/`, 165 of them in `specte-device`; two assertions of `device/tests/review.rs`
took a longer text than the request for a signature and read the signature now); the
firmware with the wallet links (`cargo build --release -p specte-board --features wallet`:
1,326,708 bytes of text, 760 more than the same tree without the strip, built side by side
in one checkout); the unit tests of the tools of the wire pass 19, 1 skipped for want of
`hwilib` (`test_usb_wire.py`, with a node of Core). `tools/gate.sh` was not run by the
lane.

**Finalizer vectors: which forms are covered.** Two public finalizer vectors exist, harvested by
`tools/wallet_vectors/harvest_psbt.py` with repo, commit and path, both compared exact and
passing: `psbt.finalize/bip174-001` (BIP-174, "an input finalizer must create this PSBT",
`bip-0174.mediawiki` at `c597d68e`) and `psbt.finalize/hwi-001` (HWI `test/data/test_psbt.json`
at `e63a0af2`, its one `finalizer` case: the same PSBT). Both have two inputs, so they cover
`sh(multi)` and `sh(wsh(multi))`, with `SIGHASH_ALL` only. No public finalizer vector exists for
`pkh`, `wpkh`, `sh(wpkh)`, `wsh(multi)`, `wsh(sortedmulti)`, `sh(sortedmulti)` or
`sh(wsh(sortedmulti))`, and none was invented. Those forms are covered by the Bitcoin Core check
below (every form, every sighash type) and, for `pkh`, by the regression test
`psbt::tests::finalizes_one_p2pkh_input` in `psbt.rs` (a test of the crate, not a vector: one
P2PKH input, the six sighash types and none given). No vector of the finalizer was recorded from
the legacy: all 515 vectors of the legacy signer are of kind `psbt.sign`. The Core check is what
found the `pkh` defect (ledger 1).

## Vectors, by kind and source

Recorded from the legacy test-suite by `tools/wallet_vectors/record_legacy.py` (testbed read-only,
embit at `eb6104fd85d3becabba628756cd5e1b75619f3a1`), `vectors/legacy/`:

| File | Kind | Count |
| --- | --- | --- |
| `embit_keys.json` | `bip32.derive` | 140 |
| `embit_keys.json` | `bip32.parse` | 59 |
| `embit_keys.json` | `bip39.to_seed` | 2 |
| `wallets.json` | `descriptor.derive` | 732 |
| `wallets.json` | `descriptor.parse` | 625 |
| `signing.json` | `psbt.sign` | 515 |

Downloaded test vectors, `vectors/external/`: HWI `test_psbt.json` 124 PSBTs and the BIP-174
reference PSBTs 42 (`hwi_psbt.json`, `bip174.json`, harvested by
`tools/wallet_vectors/harvest_psbt.py`), and the BIP-32, BIP-39, BIP-49 and BIP-84 vectors
(`bip32.json`, `bip39.json`, `bip49.json`, `bip84.json`, harvested by
`tools/wallet_vectors/harvest_external.py`). The count per file and kind is generated into
`vectors/manifest.json` (`python3 tools/wallet_vectors/manifest.py`). The four BIP files, as the
manifest counts them:

| File | Kind | Count |
| --- | --- | ---: |
| `bip32.json` | `bip32.derive` | 17 |
| `bip32.json` | `bip32.parse` | 16 |
| `bip39.json` | `bip39.to_seed` | 24 |
| `bip39.json` | `bip32.derive` | 24 |
| `bip49.json` | `bip32.derive` | 3 |
| `bip49.json` | `descriptor.derive` | 1 |
| `bip49.json` | `address.encode` | 1 |
| `bip84.json` | `bip32.derive` | 5 |
| `bip84.json` | `descriptor.derive` | 3 |

33, 48, 5 and 8 vectors. The BIP-39 vectors are the `vectors.json` of `trezor/python-mnemonic`
(`b57a5ad77a98`); the other three files come from the BIP texts of `bitcoin/bips`
(`c597d68e9830`).

Calls the legacy test-suite makes that Bitcoin does not validate are counted, never recorded
(`record_legacy.py` prints them): `SIGHASH_SINGLE on a non-segwit input` 6,
`SIGHASH_SINGLE without an output` 3, `blinded descriptor` 36, `sh(pkh descriptor` 31,
`tr descriptor` 43.

Tagged out of slice in the vectors that carry them (tagged by the recorded property of the
vector, never by the outcome of the crate): taproot 40, PSBTv2 24, global xpub with another
version than xpub (Upub) 2.

## What is left out of the first slice

- Taproot (40 vectors tagged), PSBT version 2 (24 tagged), and the global xpub versions the
  dependency refuses (Upub, 2 tagged; ledger).
- Descriptor forms beyond the six the device uses; the legacy calls of the others are counted
  and not recorded (`blinded descriptor` 36, `sh(pkh descriptor` 31, `tr descriptor` 43).
- The roles of BIP-174 other than signer and finalizer: creator, updater and combiner. The
  legacy's creator and combiner cases were not harvested.
- Building a transaction, coin selection, transport to the hardware, and the user interface:
  other lanes; the crate signs, finalizes and extracts what it is given.

## How to regenerate the vectors

From the root of the worktree; the testbed is only read. Nothing is written under `vectors/`
except by these commands.

```
# 1. the legacy test-suite -> vectors/legacy (and, into a scratch directory, the calls Bitcoin
#    does not validate: --single-out, for core_check.py)
PYTHONDONTWRITEBYTECODE=1 python3 tools/wallet_vectors/record_legacy.py \
    --testbed $HOME/src/worktrees/specter-diy-testbed --scratch <scratch> --out vectors/legacy

# 2. the public vectors -> vectors/external. HWI test_psbt.json and BIP-174 are read by
#    harvest_psbt.py (with the embit of the testbed), BIP-32, BIP-39, BIP-49 and BIP-84 by
#    harvest_external.py (--fetch downloads a file that is missing)
PYTHONDONTWRITEBYTECODE=1 python3 tools/wallet_vectors/harvest_psbt.py \
    --upstream <directory of the upstream files> --testbed $HOME/src/worktrees/specter-diy-testbed \
    --out vectors/external
PYTHONDONTWRITEBYTECODE=1 python3 tools/wallet_vectors/harvest_external.py \
    --upstream <directory of the upstream files> --out vectors

# 3. the count of every file and kind -> vectors/manifest.json
python3 tools/wallet_vectors/manifest.py
```

A vector is never edited, deleted or relaxed to make a test pass: a disagreement goes into the
ledger below.

## Bitcoin Core check (version 27.1.0)

`tools/wallet_vectors/core_check.py` runs Bitcoin Core v27.1.0 (`/usr/local/bin/bitcoind`, the
node the legacy's test helper `test/integration/util/controller.py` starts) in a fresh network
namespace (`tools/netns-exec`), builds every PSBT with embit over real regtest coins, and lets Core
judge (`finalizepsbt`, then `testmempoolaccept`). The shared node of the repository (v32.1) is not
touched. Raw output of the run: `core-check-27.1.0.log` next to this README.

**81 rows: 9 forms x (7 sighash types + "SIGHASH_SINGLE without an output" + broadcast).**

- 81 rows: Core finalizes what the crate signed (`complete: true`), the transaction the crate
  extracts is byte for byte the one Core builds, and Core accepts it: all 9 forms on all 9 rows
  (`pkh`, `wpkh`, `sh(wpkh)`, `wsh(multi)`, `sh(multi)`, `sh(wsh(multi))`, `wsh(sortedmulti)`,
  `sh(sortedmulti)`, `sh(wsh(sortedmulti))`). No row refused. The log is of the run of
  2026-12-06, after the fix of ledger 1; the run of the second run passed 72 rows and refused
  the 9 `pkh` rows.
- 9 transactions broadcast (`sendrawtransaction`) and mined, one per form.
- "SIGHASH_SINGLE without an output": the crate signs it (rust-bitcoin pads the output list with
  null outputs, the rule Core validates) and Core accepts, on all 9 forms.

**SIGHASH_SINGLE, the legacy against the crate, Core as the only judge.** The legacy's signer is
`PSBTView.sign_input` itself (the function behind the sign command of the device), called the way
the recorder calls it. Its signature is put over the crate's for the same public key, in the
transaction Core built from the crate's PSBT; `testmempoolaccept` gives the verdict.

The 9 calls of the recorder, their transaction layout over real coins (the per-case verdict):

| Form | Call | Legacy signature at the input of the call | Crate, every input |
| --- | --- | --- | --- |
| `pkh` | `SIGHASH_SINGLE`, input 1 of 3 | `finalizepsbt` incomplete; transaction **rejected**: `mandatory-script-verify-flag-failed (Signature must be zero for failed CHECK(MULTI)SIG operation)` | accepted |
| `pkh` | `SIGHASH_SINGLE\|ANYONECANPAY`, input 1 of 3 | same: **rejected** | accepted |
| `sh(multi)` | `SIGHASH_SINGLE`, input 1 of 3 | **rejected**, same reason | accepted |
| `sh(multi)` | `SIGHASH_SINGLE\|ANYONECANPAY`, input 1 of 3 | **rejected**, same reason | accepted |
| `sh(sortedmulti)` | `SIGHASH_SINGLE`, input 1 of 3 | **rejected**, same reason | accepted |
| `sh(sortedmulti)` | `SIGHASH_SINGLE\|ANYONECANPAY`, input 1 of 3 | **rejected**, same reason | accepted |
| `pkh` | `SIGHASH_SINGLE` without an output, input 1 of 2 | **rejected**, same reason (also with the legacy on both inputs) | accepted |
| `wpkh` | `SIGHASH_SINGLE` without an output, input 1 of 2 | accepted (`finalizepsbt` complete) | accepted |
| `sh(wpkh)` | `SIGHASH_SINGLE` without an output, input 1 of 2 | accepted (`finalizepsbt` complete) | accepted |

The same question asked systematically, 243 legacy lanes over the 81 rows (the legacy on input 0,
on input 1, on both; the crate on the rest): 225 accepted, 18 rejected, 0 without a verdict. The
18 rejected are `pkh`, `sh(multi)` and `sh(sortedmulti)` with `SIGHASH_SINGLE`,
`SIGHASH_SINGLE|ANYONECANPAY` and "without an output", each with the legacy on input 1 and on
both inputs. The legacy on input 0 is accepted everywhere:
at index 0 no blanked output precedes the signed one.

How the verdict is taken: every row above is `testmempoolaccept` on the transaction Core built
from the crate's PSBT, with the legacy's signature in the place of the crate's for the same key
(the script counts the replacements; a row where none took place has no verdict). For the
multisig inputs of a wallet the crate signs that reference transaction with the wallet's root
and the first cosigner only: Core's finalizer takes the first keys of a multisig that have a
signature, and with a second cosigner's signature it skipped the legacy's key in an earlier run
of this check.

`tools/wallet_vectors/core_check.py` starts the node itself and stops it; its directories
(`/tmp/specte-core-check-*`) are removed when the check is done by hand.

**Root cause in embit (known):** under `SIGHASH_SINGLE` Bitcoin serializes the outputs before the
signed one as a null output, value -1; embit's `Transaction.sighash_legacy`
(`embit/transaction.py`) writes them as `TransactionOutput(0xFFFFFFFF, Script(b""))`, because embit
cannot serialize -1 (`value.to_bytes(8, "little")` is unsigned, `OverflowError`). The bytes differ
(`ffffffff0000000000` against `ffffffffffffffff00`), so every non-segwit signature the legacy makes
with `SIGHASH_SINGLE` on an input with an index above zero is invalid for Bitcoin. Without an
output of the input's index embit returns the digest `0000...0001` itself (non-segwit); Bitcoin
rejects that signature too. For segwit inputs embit writes 32 zero bytes for `hashOutputs`, which
agrees with Bitcoin: accepted. Shown in isolation in this run (`core_debug/rootcause.py`): the
legacy signature verifies against embit's digest and fails against Bitcoin's; the crate's
signature verifies against Bitcoin's and fails against embit's; at index 0 both digests agree.

**Established since (supervisor, 2026-12-06 00:10):** the released package `embit` 0.8.0 on PyPI
(uploaded 2024-05-30, sdist `embit-0.8.0.tar.gz`, sha256 `8bf4b10073c67400…`) carries the same
statement at `src/embit/transaction.py` line 328, and SeedSigner pins `embit==0.8.0`, so the
defect is not only in the testbed's local fork. Evidence:
`docs/playbook/findings/2026-12-06-embit-sighash-single.md` in the lane's tree. Not established:
whether the head of the embit repository has changed since 0.8.0 (the old repository address
answers 404). **Open:** the behaviour of Bitcoin Core versions other than 27.1.0 and 32.1.0
(32.1.0: every verdict the same, see the next section); and
`finalizepsbt` of Core reports `complete: false` for an invalid signature (its finalizer verifies
the signatures it uses), which is why each verdict above is taken from the transaction itself.

## Ledger of known deviations

1. **`pkh` finalization failed in the crate (defect, found and fixed in the third run).**
   `psbt::finalize` returned `PSBTError` for a signed P2PKH input. Cause: `key_of` in `psbt.rs`
   read the key hash at bytes 2..22 of the spent script, which is where a P2WPKH script carries
   it (`OP_0 OP_PUSHBYTES_20 <hash>`); a P2PKH script is
   `OP_DUP OP_HASH160 OP_PUSHBYTES_20 <hash> OP_EQUALVERIFY OP_CHECKSIG` and carries it at
   3..23. No signature had a key with the "hash" read that way, so the lookup failed before the
   `miniscript` satisfaction ran. Fixed: the offset is 3 for a legacy script, 2 for P2WPKH.
   Covered since by the regression test `psbt::tests::finalizes_one_p2pkh_input` and by the 9
   `pkh` rows of the Core check. Not covered by a public vector: no finalizer vector has a `pkh`
   input (section "What is verified").
2. **`SIGHASH_SINGLE` on a non-segwit input with an index above zero:** the legacy signs a digest
   Bitcoin rejects (root cause above); the crate's signature is accepted by Core v27.1.0. The 6
   legacy calls are counted `SIGHASH_SINGLE on a non-segwit input`, never recorded.
3. **`SIGHASH_SINGLE` without an output:** non-segwit, the legacy signs the digest `0000...0001`
   (rejected by Core), the crate signs Bitcoin's padded digest (accepted); segwit, both accepted.
   The 3 legacy calls are counted `SIGHASH_SINGLE without an output`, never recorded.
4. **Sighash byte 0x80:** the legacy signs the byte through; the crate answers `TransactionError`.
5. **Upub global xpub (dependency gap):** rust-bitcoin 0.32.102 `Xpub::decode` rejects the Upub
   version bytes (`UnknownVersion`), the crate inherits it: `hwi-075` (a valid vector) is tagged
   out of slice, as is `hwi-019` (invalid). 2 vectors.
6. **Taproot and PSBTv2:** out of slice by scope; 12 PSBTv2-in-v0 PSBTs are rejected only by the
   crate's glue (`decode_base64`, the rule of embit `V2_FIELDS`); 10 BIP-371 taproot PSBTs marked
   invalid are accepted by the rust-bitcoin deserializer, before any rule of the crate runs.
7. **Where the legacy fails and the crate refuses with an error:** a PSBT without utxo
   (`AttributeError` against `PSBTError`), garbage scripts (the legacy signs, the crate refuses),
   a WIF-key wallet through the device flow and a public HD root (the legacy raises).
8. **Where the legacy signs more than the crate:** no BIP-174 signer script-match checks (the
   crate refuses a redeem or witness script that does not match the utxo), and a wallet's own
   device signs a foreign multisig that only a cosigner key can satisfy.
9. **Legacy behaviour recorded as premise, not reproduced:** `Wallet.sign_input` without
   `extra_scope_data` crashes; creator and comber cases of the legacy are not harvested. A
   third item stood here until #181, the legacy's grinded DER signature not reproducible byte
   for byte: it is the other way round since, see 12.
10. **Found by the board build at the end of this run, fixed:** one `std::mem::take` in
    `psbt::finalize` (`psbt.rs`), which the board target has no `std` for; the host build never
    showed it. Now `core::mem::take`, and the board build passes again.
11. **`p2pk` branch of the finalizer, the same family as entry 1; open, out of the slice.**
    `final_descriptor` in `psbt.rs` reads the key at bytes 2..35 of a P2PK script
    (`OP_PUSHBYTES_33 <key> OP_CHECKSIG`), which carries it at 1..34. Seen by reading while
    entry 1 was fixed; not executed, not changed: `pk` is not one of the nine forms of the
    slice, no finalizer vector has a P2PK input, and there is no oracle for a fix.
12. **The bytes of a signature, and the vectors made without the grind (#181).** The legacy
   signs with the nonce of RFC 6979 and, while the DER is over 70 bytes, with the next nonce:
   `PrivateKey.sign` of embit (`src/embit/ec.py`, `grind=True`) passes the counter from 1 as
   32 bytes little-endian for the nonce data. Until #181 the crate signed with the first nonce
   alone, so where that nonce gave a high R (about one signature in two) its bytes were not the
   legacy's. `Signer` now grinds the same way (`Secp256k1::sign_ecdsa_grind_r` with 1: the
   same nonces, the same stop), and `Signer::without_grinding` signs with the first nonce
   alone, as `embit` does with `grind=False`. The bytes are held to the legacy's in
   `rust/wallet-vectors/tests/signature_bytes.rs`: the 264 signatures of the 515 legacy
   vectors are the same bytes, and for the thirteen transactions the proof of #181 had signed
   (`docs/research/experiments/2026-12-10-usb-wire-protocol`) the crate's are the oracle's.
   The rule is the length of the DER, not the size of R: a high R in a DER of 70 bytes stays,
   where the grinding of Bitcoin Core (`sign_ecdsa_low_r`) takes the next nonce. The legacy
   stops after 200 retries, the crate has no stop (200 high nonces in a row have the
   probability 2^-200). **Deviation that stays:** the signatures of BIP-174 (`bip174-005` to
   `007`) and of the two signer cases of HWI (`hwi-001`, `hwi-002`) were made without the
   grind; three of the twelve have a high R, and the crate gives other bytes there (valid, a
   low R, the same sighash byte). The vectors are not edited: `common::replay` signs the
   three of BIP-174, whose rule compares the bytes, without the grind; the two of HWI verify
   their bytes and pass with the grind.
13. **The maps of the PSBT the device answers a `sign` with (#182).** The legacy signs
   through a compressed `PSBTView` and answers what `write_to` writes with
   `CompressMode.PARTIAL` (`manager.py:1010-1037`): the global map as the host sent it; of
   every input the witness utxo, the sighash type, the redeem script, the witness script and
   the signatures; of no output anything. No non-witness utxo is ever answered, on a legacy
   P2PKH input too: the view reads one without keeping it. Until #182 the crate answered the
   request as it came with the signatures added, so the answer kept the non-witness utxo, the
   derivations and the maps of the outputs (the finding `the_maps` of the proof of 2026-12-10,
   `docs/research/experiments/2026-12-10-usb-wire-protocol`). `psbt::strip_for_response`
   strips the signed PSBT to those maps and `rust/crypto` answers with it. Held to the
   legacy: the thirteen transactions of that proof are answered byte for byte as the oracle
   answered them (356 characters where the crate answered 592;
   `rust/crypto/tests/recorded.rs`), and the rule was read key by key with the embit of the
   oracle on the 515 PSBTs of `vectors/legacy/signing.json`: 450 non-witness utxos and 2,650
   derivations, none answered; 808 witness utxos, 884 sighash types, 583 redeem scripts and
   509 witness scripts, all answered. **Deviations that stay:** (a) the signatures that were
   in the request and the final scripts stay, where the legacy's view reads an input without
   them and answers with the device's signatures alone: they are signatures, not metadata,
   and a host that adds the answer to its own PSBT loses nothing by them. (b) The global
   map is written through `bitcoin::Psbt`, in the order of the crate, where the legacy copies
   it as the host wrote it: the same keys and the same values, another order for a host that
   sends them in another one. (c) A PSBT whose every input was signed already is answered as
   it came, where the legacy signs it again and answers without the final scripts it came
   with.

14. **The paths the device reads and the crate refuses (#467, #468, #469).** `parse_path` of
   the legacy reads a step with the `int()` of MicroPython
   (`f469-disco/libs/common/embit/src/embit/bip32.py:292-299`): `0x10`, `0b11` and `0o17` are
   numbers, and so is `1__0`; a vertical tab inside a step is a blank; an integer of any size
   is taken, a negative one too. So `xpub m/0x10` answers the key of `m/16` on the device,
   `xpub m/1\x0bH` the key of `m/1h`, `xpub m/-1` a key of a negative index, and
   `m/2147483648h` dies in embit (`HDError`, which its host answers `Unknown error`). The
   crate reads a step in decimal, with a sign (`rust/wallet/src/path.rs`), and refuses the
   rest as it reads the path: `ValueError` in the library; `error: Invalid path: "…"` on
   `xpub`, `error: Unknown error` on `signmessage` and `showaddr`. It is the better answer to
   a text no host sends (a path is not read as another path), and it is not reproduced, by
   D16 (`docs/playbook/reasoning.md:184-196`). The index of a request to verify an address is
   read with the same `int()` on the device (`src/apps/wallets/manager.py:267`) and refused by
   the port for the same forms (`python_int`, `rust/model/src/crypto.rs`). Measured by
   `tools/differential` on the oracle `fa39eb7`:
   `docs/research/experiments/2026-12-17-differential-fuzz/` and
   `2026-12-18-differential-addresses/`.

## Own modules, and why no crate provides them

Each module opens with its sentence in its own words; this is the list.

| Module | What it is | Why no crate provides it |
| --- | --- | --- |
| `key.rs` | `HdKey`: BIP-32 parse, derive, serialize, the key's own fingerprint | rust-bitcoin's `Xpriv`/`Xpub` bind the version bytes to a `Network` and refuse versions they do not map (the Upub gap), and have no fingerprint of the key itself |
| `path.rs` | a derivation path: text in, numbers out, written the way the device prints it; the error classes of the legacy device (`IndexError` for an empty step, `ValueError` for a non-number) | no crate parses a derivation path with those error classes nor writes it the way the device prints it |
| `mnemonic.rs` | BIP-39 mnemonic: valid or not, and its 64-byte seed; an invalid mnemonic is a `KeyStoreError` | `bip39` does the work, but no crate returns the class the legacy device reports (unknown words, a wrong word count, a bad checksum) |
| `network.rs` | `main`, `test`, `signet`, `regtest` as the legacy device names them, with the version bytes and WIF prefixes it checks a key against | no crate names the networks that way together with those bytes; the address of a script comes from `bitcoin::Address` |
| `psbt.rs` | the signer of `PSBTView.sign_input`, the finalizer on `miniscript`, extract, and the maps of the legacy's answer to a `sign` (`strip_for_response`) | no crate has the legacy's signer rule (derivation match, then the script-named key), a finalizer, or the maps the legacy answers with |
| `signing.rs` | the review of a PSBT against a policy, and the one-use authorization to sign it | VLS has an approval before `sign_withdrawal`; no crate the wallet is built on has one that reads the wallet's own descriptor |
| `error.rs` | the one error type with `class()` | the legacy's error classes are the contract of the host, no crate carries them |

The sentences for `path.rs`, `mnemonic.rs` and `network.rs` were read against the module headers
on 2026-12-06 and corrected (they said: the hardening offset; a seed derivation that needs
features; script constructors left out); the ones for `key.rs` and `psbt.rs` rest on the gaps
this run established (Upub, the signer rule).

## Contexts of the caller, the wipe of a key, the small tables

- Every operation that builds a secp256k1 context has a second form with the suffix `_with` that
  takes the caller's: `HdKey::{derive_with, child_with, to_public_with, public_key_with,
  my_fingerprint_with}`, `Descriptor::{parse_with, parse_wallet_with, read_with, derive_with,
  address_with, check_derivation_with, key_dicts_with, root_fingerprints_with}`,
  `xpub::{export_with, account_file_with, account_file_text_with, coldcard_file_with}`,
  `bip85::{derive_mnemonic_with, derive_wif_with, derive_xprv_with, derive_hex_with}`,
  `Signer::{new_with, sign_with, sign_input_with}`, `psbt::{verify_signature_with,
  finalize_with}`. A device makes one context and passes it through; the forms without the
  suffix remain and build a context per call. `rust/crypto` holds that one context in
  `RealCrypto` and gives it to every call of the session.
- `HdKey` is not `Copy`: a key is cloned on purpose, and its 78 bytes are zeroed when it is
  dropped.
- The feature `low-memory` builds `secp256k1` and `bitcoin_hashes` with their small tables
  (`bitcoin/secp-lowmemory`, `bitcoin_hashes/small-hash`). The results are the same; the stack
  is up to 608 bytes deeper where SHA-512 runs.

## The authorization to sign

`Signer::sign` signs every input whose derivation names the wallet's root, whatever the
transaction does with the coins. `signing.rs` is the step between the host's PSBT and that call:

```rust
let policy = Policy::new(&descriptor, Network::Main);
let request = Request::parse(&psbt_bytes, &policy)?;      // read, nothing signed (`parse_with` takes a context)
let summary = request.summary();                          // for the user: spend, fee, change, payments
let authorization = request.authorize()?;                 // one use, bound to the digest of `psbt_bytes`
let signed = authorization.sign(&signer, &secp)?;         // the wallet's inputs, with the wallet's sighash types
```

A request is denied (a `Deny` finding in its summary) when an input is not the wallet's (unless
`allow_foreign_inputs`), when a derivation of the wallet names a script that is not the one
spent or a key that is not the one derived there, or when a derivation names a key of the
wallet's seed at a place neither the descriptor nor one of the policy's `other_wallets` places
(an input of another wallet of the device is the warning `other-wallet`: counted for the fee,
and left to that wallet); when an input is already finalized, has
no utxo, or names a transaction that is not the one its output is spent from; when an output
claims to be change and pays another script; when an input of the wallet names a sighash type
other than `SIGHASH_ALL` (unless `allow_unusual_sighash`, and never one the crate cannot sign);
when the fee or the fee rate is over a limit; when an amount does not add up; or when nothing of
the wallet is there to sign. A replaceable input (BIP-125), an unspendable-data output, and an
output whose script has no address form are warnings; a lock time is information. An output with
no derivation is change when its script is one of the first `gap_limit` addresses (100 by
default) of the change branch, the last branch of the descriptor, and a payment otherwise.
Taproot inputs are denied: the crate does not sign them. `sign` leaves on each input of the
wallet only the derivations the review accepted while the signer runs, and fails when an input
of the wallet gets no signature.

The bytes come from `psbt::decode` (BIP-174; it refuses the fields of PSBTv2, as
`decode_base64` does, and anything after the PSBT) and go back with `psbt::encode`.
`Request::parse_with` takes the caller's secp256k1 context, as the other `_with` forms do.

The unit tests are in `src/signing/tests.rs`; `docs/spikes/wallet-mcu/wallet-mcu.md` has the
review, the authorization and a denial measured on an emulated Cortex-M4.

## Helper binary

`rust/wallet-vectors/src/bin/psbt_jobs.rs` is kept: `core_check.py` drives it (JSON lines:
`accounts`, `address`, `sign` with an optional `inputs` filter, `finalize`, `extract`). It is a
tool of the check, not part of the crate.

```
cd rust && CARGO_TARGET_DIR=<target> cargo build -p specte-wallet-vectors --bin psbt_jobs
CARGO_TARGET_DIR=<target> python3 tools/wallet_vectors/core_check.py     # re-runs itself in a netns
```

## Bitcoin Core check on 32.1.0

The same script ran on the official Bitcoin Core v32.1.0 (`bitcoin-32.1-x86_64-linux-gnu.tar.gz`,
from `https://bitcoincore.org/bin/bitcoin-core-32.1/`), by hand from the session, in its own
network namespace, with a private data directory under `/tmp/opencode/specter-wallet/core-32.1/`.
The shared node of the repository (port 18443) was not touched. Run of 2026-12-06, with the same
rebuilt `psbt_jobs` for both versions. Raw output of the run: `core-check-32.1.log` next to this
README.

| | 27.1.0 | 32.1.0 |
| --- | ---: | ---: |
| rows complete (`finalizepsbt`: `complete: true`) | 81 of 81 | 81 of 81 |
| rows equal (the crate's transaction is the one Core builds) | 81 of 81 | 81 of 81 |
| rows accepted (`testmempoolaccept`) | 81 of 81 | 81 of 81 |
| transactions broadcast and mined | 9 | 9 |
| legacy placements accepted | 225 of 243 | 225 of 243 |
| legacy placements rejected | 18 | 18 |

Every row and every legacy placement has the same verdict on both versions. The two logs differ
only in the node line, the seconds, and one name: the 18 rejected legacy placements and the
rejected verdicts among the calls of the recorder (`single_rejected`: 8 on both) give their
reason as `mempool-script-verify-flag-failed` on 32.1.0 and as
`mandatory-script-verify-flag-failed` on 27.1.0, the same explanation after it. Nothing judged
differently, so no ledger entry.

The check needed three changes in `core_check.py` first, each the smallest that keeps 27.1.0
working, all at the one place where the script meets the node helper of the legacy
(`test/integration/util/controller.py`, not this repository's to change):

1. The daemon's answer to `-version`: 27.1.0 prints `Bitcoin Core version v27.1.0`, 32.1.0
   prints `Bitcoin Core daemon version v32.1.0 bitcoind`. The legacy reads the first line and
   raises on the second; the script keeps that probe and reads the 32.1.0 line only when it
   raises.
2. The JSON-RPC reply: 32.1.0 leaves `error` out of a reply without error; 27.1.0 writes
   `"error": null`, which the legacy reads in every reply. The script puts the member back.
3. `createwallet`: the legacy funds a wallet of an empty name; 32.1.0 answers `Wallet name
   cannot be empty`. On both versions the script names that wallet `core-check`. That wallet
   only receives the funding blocks; the 27.1.0 log is the same line for line as before.

The arguments of the three RPCs of the check are the same on both versions (`finalizepsbt`,
`testmempoolaccept`, `sendrawtransaction`).

The download was verified before anything was run. SHA-256 of the archive:
`61545c17c3120fb7412f896d248b11993af04ec8817aad3649c55b2afb044963`, equal to the line for that
file in `SHA256SUMS`. Signature: verified. `SHA256SUMS.asc` was checked with `gpg --verify`
against the release builder keys of `bitcoin-core/guix.sigs` (`builder-keys/`, 41 key files, at
commit `15aa366609653998c5254acc697cf04c373ed8c5`), imported into a temporary keyring only:
8 good signatures, none bad, all made on 2026-10-27 (achow101, benthecarman, fanquake, guggero,
pinheadmz, sedited, Sjors, willcl-ark).

## Size

One release build for the board target (`thumbv7em-none-eabihf`, `--no-default-features`, the
workspace profile `opt-level = "z"`, `codegen-units = 1`), measured with `arm-none-eabi-size -A`
on the compiled code of every crate. The numbers are bytes of the whole compiled crate (all
functions, before the linker drops what a program does not call), so they are an upper bound per
crate, not the size of a program.

| Crate | text | rodata | data | bss | total | share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `secp256k1-sys` (the C library) | 36,698 | 1,117,057 | 8 | 0 | 1,153,763 | 51.5 % |
| `miniscript` | 428,808 | 37,161 | 0 | 0 | 465,969 | 20.8 % |
| `bitcoin` | 147,378 | 26,333 | 0 | 0 | 173,711 | 7.7 % |
| `unicode-normalization` (of `bip39`) | 2,572 | 152,855 | 0 | 0 | 155,427 | 6.9 % |
| **`specte-wallet` (own code)** | 139,194 | 11,562 | 0 | 0 | 150,756 | 6.7 % |
| `bitcoin_hashes` | 55,694 | 1,736 | 0 | 0 | 57,430 | 2.6 % |
| `bip39` | 15,382 | 29,323 | 0 | 0 | 44,705 | 2.0 % |
| `bitcoin_units` | 13,182 | 3,406 | 0 | 0 | 16,588 | 0.7 % |
| `secp256k1` (Rust wrapper) | 6,630 | 2,327 | 0 | 0 | 8,957 | 0.4 % |
| seven small crates (bech32, hex, base58, io, arrayvec, tinyvec) | | | | | 14,478 | 0.6 % |
| Sum | 855,282 | 1,386,494 | 8 | 0 | 2,241,784 | 100 % |

How the numbers were taken, and what they are not:

- With the profile's `lto = true` the crates are stored as bitcode and no size tool reads them;
  the build was repeated with `CARGO_PROFILE_RELEASE_LTO=false` (environment, no file changed).
  A linked build with LTO is smaller: unused code is dropped there.
- **The size of a linked program** (added 2026-12-07, from `docs/spikes/wallet-mcu/`): one
  probe program that runs the crate's whole path as `no_std` firmware for `thumbv7em-none-eabihf`
  is 1,874,324 bytes of flash with the crate's default features, of which 1,305,392 are the
  verification tables of the C library in read-only data; with the feature `low-memory` it is
  773,952 bytes. The probe's largest heap peak is 30,362 bytes and its deepest stack 11,088.
  The runs and the sections are in that folder's `logs/`.
- `cargo bloat` is not installed on the host; nothing was installed, so there is no per-function
  breakdown.
- Own code is 6.7 % of the sum; `miniscript` 20.8 %; `bip39` 2.0 % (plus its normalization
  tables 6.9 %); `secp256k1` 0.4 % and the C library 51.5 %, of which 1,117,057 bytes are tables
  in read-only data.
