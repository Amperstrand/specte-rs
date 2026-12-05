# Wallet test vectors: sources, harvesting, and the Rust replay harness

Research notes for specte-rs, collected 2026-12-05. Every link was fetched and
read; crates and packages were checked on crates.io / PyPI the same day.
Estimates and inferences are marked.

Goal: know, with evidence, that the Rust wallet logic derives, parses, signs
and finalises exactly like the legacy firmware.

## 0. What the legacy wallet code is, and what its tests look like

Facts from `cryptoadvance/specter-diy` `master` and the pinned `f469-disco`
submodule (`9dd8515a`):

- **Layering.** The firmware's own logic sits in
  [src/apps/wallets](https://github.com/cryptoadvance/specter-diy/tree/master/src/apps/wallets)
  (`wallet.py`, `manager.py`) on top of `embit`, "A minimal bitcoin library for
  MicroPython and Python3" ([diybitcoinhardware/embit](https://github.com/diybitcoinhardware/embit)),
  vendored at `f469-disco/libs/common/embit`. `embit` is pure Python
  (`bip32.py`, `descriptor/`, `psbt.py`, `psbtview.py`, `finalizer.py`,
  `transaction.py`, `liquid/` for PSETs) with `embit/util/` excluded from the
  firmware and replaced by a native `secp256k1` user module. QR transport uses
  `microur` (Uniform Resources, `util/bytewords.py`, `util/cbor.py`,
  `util/fountain.py`) in
  [libs/common](https://github.com/diybitcoinhardware/f469-disco/tree/9dd8515aaa0de80cf5d2ae1499de14beb33f863a/libs/common).
- **The wallet logic runs on CPython.** `test/run_native_tests.py` puts `src/`
  and `embit/src` on `sys.path`, and `native_support.setup_native_stubs()`
  "creates mock/stub implementations of MicroPython-specific modules that
  don't exist in regular Python"
  ([run_native_tests.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/run_native_tests.py),
  [native_support.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/native_support.py)).
  So the legacy logic is available as a fast host oracle without the simulator.
- **Three test layers**: `test/tests/` (7 files, 33 tests, run under
  MicroPython on the unix build by `test/run_tests.py`; the CI job `tests`
  runs `make test`), `test/tests_native/` (11 files, 113 tests, CPython only),
  `test/integration/tests/` (3 files, simulator plus bitcoind).
- **Upstream has no vector files.** The tests are programmatic: they derive
  keys at run time (`fake_pubkey(seed)`, `get_keystore()`,
  `get_wallets_app()`), for example
  [test_change_classification.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/tests_native/test_change_classification.py).
  Literal data is scarce. Counted over all 18 test files with a small `ast`
  script on 2026-12-05: 15 base64 PSBT/PSET blobs
  ([test_revault.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/tests/test_revault.py)
  8, `test_sign.py` 5,
  [test_wallet_manager_warnings.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/tests_native/test_wallet_manager_warnings.py)
  2), 4 mnemonics, 3 extended keys (`test_wallets.py`), about 40 descriptor
  strings.
- **Message signing is not BIP-322.** The `signmessage` app produces the
  "Bitcoin Signed Message" format: `sha256d("\x18Bitcoin Signed Message:\n"
  + varint(len) + msg)`, a recoverable signature, and a flag byte
  `27 + recid + 4-if-compressed`, base64
  ([signmessage.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/apps/signmessage/signmessage.py)).

The consequence for specte-rs: vectors must be **recorded from the running
legacy code**, not copied out of files.

---

## 1. What exists

### 1.1 BIP and BCR vector files (content verified)

| Source | Content | Form |
|---|---|---|
| [BIP-32](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki#test-vectors) | Vectors 1 to 3 (chains of derivations), vector 4 ("These vectors test for the retention of leading zeros"); **Test vector 5: 16 invalid extended keys** ("These vectors test that invalid extended keys are recognized as invalid"): version mismatch, invalid key prefix, zero depth with non-zero parent fingerprint or index, unknown version, key 0 and key n, invalid pubkey, invalid checksum | prose with base58 strings |
| [BIP-39](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki#test-vectors) | Not in the BIP: "The test vectors include input entropy, mnemonic and seed. The passphrase \"TREZOR\" is used for all vectors." [python-mnemonic vectors.json](https://github.com/trezor/python-mnemonic/blob/master/vectors.json): 12 languages, 24 English vectors (`entropy`, `mnemonic`, `seed`, `bip32_xprv`; 12, 18 and 24 words; 3 with zero entropy). Japanese vectors with their own passphrase: [test_JP_BIP39.json](https://github.com/bip32JP/bip32JP.github.io/blob/master/test_JP_BIP39.json), 24 entries | JSON |
| [BIP-49](https://github.com/bitcoin/bips/blob/master/bip-0049.mediawiki#test-vectors) | Testnet vectors: master seed, account xpriv/xpub (`uprv`/`upub`), private key, public key, address | prose |
| [BIP-84](https://github.com/bitcoin/bips/blob/master/bip-0084.mediawiki#test-vectors) | `zprv`/`zpub` root and account, first and second receiving address, first change address | prose |
| [BIP-86](https://github.com/bitcoin/bips/blob/master/bip-0086.mediawiki#test-vectors) | Per address: `xprv`, `xpub`, `internal_key`, `output_key`, `scriptPubKey`, `address` | prose |
| [BIP-85](https://github.com/bitcoin/bips/blob/master/bip-0085.mediawiki#test-vectors) | Derived key, derived entropy, DRNG output for the master root; per application (BIP-39 words, hex, xprv, ...) | prose |
| [BIP-143](https://github.com/bitcoin/bips/blob/master/bip-0143.mediawiki) | Worked examples with intermediate sighash values: Native P2WPKH, P2SH-P2WPKH, Native P2WSH, P2SH-P2WSH, "No FindAndDelete" | prose |
| [BIP-174](https://github.com/bitcoin/bips/blob/master/bip-0174.mediawiki#test-vectors) | **20 invalid PSBTs, 10 valid PSBTs, 4 that "Fail Signer checks"**, then a signing workflow: "a signer that supports SIGHASH_ALL for P2PKH and P2WPKH spends and uses RFC6979 for nonce generation", the signed PSBT, the finalised PSBT, the extracted transaction. Plus the normative **"Data Signers Check For"** list and a "Simple Signer Algorithm" | hex and base64 |
| [BIP-340](https://github.com/bitcoin/bips/blob/master/bip-0340/test-vectors.csv) | 19 rows (`index`, `secret key`, `public key`, `aux_rand`, `message`, `signature`, `verification result`, `comment`): 9 `TRUE`, 10 `FALSE`, 11 without a secret key (verify only); [reference.py](https://github.com/bitcoin/bips/blob/master/bip-0340/reference.py) | CSV |
| [BIP-341](https://github.com/bitcoin/bips/blob/master/bip-0341/wallet-test-vectors.json) | `scriptPubKey`: 7 vectors with `given`, `intermediary`, `expected`; `keyPathSpending`: 1 vector | JSON |
| [BIP-322](https://github.com/bitcoin/bips/blob/master/bip-0322/basic-test-vectors.json) | `basic`: 3 `tx_hashes`, 4 `simple`, 8 `error`; [generated](https://github.com/bitcoin/bips/blob/master/bip-0322/generated-test-vectors.json): 4 `simple`, 10 `full`, 3 `proof_of_funds`, 28 `error` | JSON |
| [BCR-2020-012 Bytewords](https://github.com/BlockchainCommons/Research/blob/master/papers/bcr-2020-012-bytewords.md) | One worked example: CBOR body in hex, CRC32 checksum, body with checksum, Bytewords in URI and minimal form | prose |

Notes:
- BIP-322 is listed for completeness. The legacy build does not implement it;
  it matters only if specte-rs adds it.
- `microur` (Bytewords, fountain codes, CBOR) ships in the firmware but
  **has no tests upstream**: no test file references `bytewords`. The BCR
  example is the only external vector found for this code path; everything
  else has to be recorded from the legacy implementation.

### 1.2 HWI: the most complete device-oriented vector suite

- [test/README.md](https://github.com/bitcoin-core/HWI/blob/master/test/README.md):
  `test_psbt.py` "implements all of the [BIP 174 serialization test vectors]";
  the bech32 test is "taken directly from the python reference implementation";
  every device test "also tests usage with `bitcoind`" through emulators
  (Trezor, Coldcard simulator, Keepkey, Jade via Qemu, BitBox02).
- [test/data/test_psbt.json](https://github.com/bitcoin-core/HWI/blob/master/test/data/test_psbt.json):
  `invalid` (67 hex strings), `valid` (53), `locktimes` (9),
  `conflicting_locktimes` (1), `creator` (1), `signer` (2), `combiner` (2),
  `finalizer` (1), `extractor` (1).
- [test_psbt.py](https://github.com/bitcoin-core/HWI/blob/master/test/test_psbt.py):
  one `subTest` per vector; invalid vectors must raise
  `PSBTSerializationError`; valid vectors are round-tripped (`serialize` must
  equal the input).
- [test_device.py](https://github.com/bitcoin-core/HWI/blob/master/test/test_device.py):
  a `DeviceEmulator` base class whose capability flags (`supports_taproot`,
  `supports_legacy`, `supports_ms_display`, `strict_bip48`, ...) must all be
  set (`assert ... is not None` in `start()`), so one test suite runs against
  devices with different feature sets.
- [test/data/bip32_vectors.json](https://github.com/bitcoin-core/HWI/blob/master/test/data/bip32_vectors.json):
  24 entries with `master_xpub`, `mnemonic`, `vectors`, `xprv`.
- HWI is on PyPI as [`hwi` 3.2.0](https://pypi.org/project/hwi/) (2026-02-10).

### 1.3 Library test corpora worth reusing

- rust-bitcoin: [bip341_tests.json](https://github.com/rust-bitcoin/rust-bitcoin/blob/master/bitcoin/tests/data/bip341_tests.json)
  (a vendored copy of the BIP-341 file, same byte size) and
  [legacy_sighash.json](https://github.com/rust-bitcoin/rust-bitcoin/blob/master/bitcoin/tests/data/legacy_sighash.json)
  (210 KB).
- embit: [tests/tests](https://github.com/diybitcoinhardware/embit/tree/eb6104fd85d3becabba628756cd5e1b75619f3a1/tests/tests)
  (`test_bip32.py`, `test_bip39.py`, `test_bip85.py`, `test_descriptor.py`,
  `test_psbt.py`, `test_psbt_versions.py`, `test_finalizer.py` with
  `data/finalizer.py`, `test_taproot.py`, `test_taptree.py`, `test_bech32.py`,
  `test_threading.py` with 97 KB of cases) and `tests/integration/` driving
  bitcoind. These are the tests of the exact code the firmware runs.
- Wycheproof: [ecdsa_secp256k1_sha256_bitcoin_test.json](https://github.com/C2SP/wycheproof/blob/main/testvectors_v1/ecdsa_secp256k1_sha256_bitcoin_test.json):
  100 groups, 464 tests (162 valid, 302 invalid) with flags such as
  `ArithmeticError`, `InvalidEncoding`, `SpecialCaseHash`, `Bitcoin`.
- python-mnemonic on PyPI: [`mnemonic` 0.21](https://pypi.org/project/mnemonic/)
  (2024-01-05), source of the BIP-39 vectors.

### 1.4 Bitcoin Core as an independent oracle

- [doc/descriptors.md](https://github.com/bitcoin/bitcoin/blob/master/doc/descriptors.md)
  defines the descriptor language Core accepts (`pk`, `pkh`, `wpkh`, `sh`,
  `wsh`, ...), which is the grammar the legacy wallet parser must also accept.
- The legacy integration suite already uses Core this way: `test_with_rpc.py`
  signs in the simulator, then requires `finalizepsbt` to report `complete`
  and `testmempoolaccept` to report `allowed`
  ([test_with_rpc.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/tests/test_with_rpc.py));
  [util/rpc.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/util/rpc.py)
  talks to the user's regtest node (`RPC_PORTS = {"test": 18332, "regtest":
  18443, ...}`); its `prepare_rpc()` "detects regtest, makes sure default
  wallet exists and gets some funds there".
- Core's own harness: [test/functional/README.md](https://github.com/bitcoin/bitcoin/blob/master/test/functional/README.md)
  and [test_framework.py](https://github.com/bitcoin/bitcoin/blob/master/test/functional/test_framework/test_framework.py)
  (`start_nodes`, `connect_nodes`, `sync_all`, `wait_until`).

### 1.5 Rust crates for the replay harness (versions from crates.io)

| Crate | Version, date | Role |
|---|---|---|
| `bitcoin` | 0.33.0-beta, 2026-07-22 | types, PSBT, script ([crates.io](https://crates.io/crates/bitcoin)) |
| `secp256k1` | 0.33.1, 2026-11-13 | "Implements ECDSA and BIP 340 signatures" |
| `miniscript` | 13.2.0, 2026-10-27 | descriptor and miniscript policy ([crates.io](https://crates.io/crates/miniscript)) |
| `bip39` | 3.0.0, 2026-09-17 | mnemonics ([crates.io](https://crates.io/crates/bip39)) |
| `bip32` | 0.6.0, 2026-09-23 | "BIP32 hierarchical key derivation implemented in a generic, no_std-friendly manner" |
| `bech32` | 0.12.0, 2026-06-12 | bech32 and bech32m |
| `bitcoinconsensus` | 0.106.0+26.0, 2024-03 | "Bitcoin's libbitcoinconsensus with Rust binding" (host tests only, C code) |
| `ur` | 0.5.2, 2026-07-29 | "A Rust implementation of Uniform Resources" |
| `ciborium` | 0.2.2, 2024-01 | CBOR (serde) |
| `corepc-node` | 0.12.0, 2026-04-14 | "Utility to run a regtest bitcoind process, useful in integration testing environments"; client crate `corepc-client` 0.19.0 |
| `serde_json` | 1.0.154, 2026-10-11 | vector files |
| `rstest` 0.29.1, `test-case` 3.4.1 | 2026-11 | one test case per vector |
| `qrcode` 0.15.0, `rqrr` 0.11.0 | 2026-11 / 2026-09 | QR encode and decode for QR goldens |

Name collisions seen while checking: the crates `taproot` (an unrelated
"automatability substrate"), `descriptor` ("A simple to use struct
descriptor"), `hypothesis` (annotation tool API) and `bytewords` (does not
exist) are not what their names suggest.

---

## 2. What they do well

1. **BIP-174 separates roles and separates validity levels**: structurally
   invalid, valid, valid-but-a-signer-must-refuse, and a complete
   creator-to-extractor workflow with deterministic signatures. It tests
   parsing, policy and signing in one document.
2. **HWI's `test_psbt.json`** is the practical form: machine-readable, it
   covers the BIP-174 serialization vectors and adds lock-time and workflow
   vectors, replayed with one subtest per vector and round-trip checks.
3. **HWI's capability flags** let one suite express what a device must do and
   what it may skip, with the skips asserted, not silently defaulted.
4. **BIP-341 wallet vectors** publish `given`, `intermediary`, `expected`, so a
   failure says which step diverged.
5. **Wycheproof** is organised by defect class (`flags`), so one failing vector
   names the bug family.
6. **Upstream's native stubs** run the firmware's own wallet code on CPython
   against the real `embit`, which makes the legacy logic a cheap reference.
7. **Bitcoin Core** is the oracle neither implementation controls.

---

## 3. What to avoid

- **Hand-transcribing vectors.** Base58, hex and base64 strings copied by hand
  or by an agent will contain typos. Everything is parsed from the upstream
  file and pinned by commit and hash.
- **Vendoring without provenance.** A vector file without repo, commit, path
  and SHA-256 is unauditable.
- **Comparing signatures byte-for-byte without knowing the nonce.** The
  legacy simulator's ECDSA appears deterministic (inference: upstream
  `test_basic.py` compares signatures with a fixed PSBT); BIP-174's signing
  workflow assumes RFC6979. Everywhere else compare by verification, or by
  the sighash byte and length.
- **Ignoring Liquid.** The legacy code signs PSETs (`test_pset`,
  `test_invalid_pset`, `embit/liquid`). Whether specte-rs keeps this feature
  changes the vector set.
- **Treating upstream tests as a specification of correct behaviour.** They
  pin *current* behaviour, including the bugs they regress against; the
  sighash test documents that `SIGHASH.DEFAULT == 0` was treated as falsy.
- **Trusting crate names.** See the collisions in 1.5.
- **Only happy-path vectors.** The invalid lists are the larger half of the
  external material: 10 of 19 BIP-340 rows, 20 of 30 BIP-174 PSBTs, 302 of
  464 Wycheproof tests.

---

## 4. Proposed pipeline: harvest, normalise, replay, oracle

### 4.1 Vector file format (one schema for all sources)

Illustrative record:

```json
{
  "schema": 1,
  "id": "bip174/invalid/03",
  "kind": "psbt.parse",
  "source": {"repo": "bitcoin/bips", "commit": "<sha>",
             "path": "bip-0174.mediawiki", "url": "<link>"},
  "network": "main",
  "given": {"psbt_base64": "cHNidP8B..."},
  "intermediary": {},
  "expected": {"error": "psbt-missing-outputs"},
  "compare": ["exact"],
  "tags": ["bip174", "invalid"]
}
```

`kind` is one of a fixed list: `bip32.derive`, `bip32.parse`, `bip39.entropy_to_mnemonic`,
`bip39.to_seed`, `bip85.derive`, `descriptor.parse`, `descriptor.derive`,
`address.encode`, `sighash.legacy`, `sighash.taproot`, `psbt.parse`, `psbt.sign`,
`psbt.finalize`, `psbt.extract`, `ur.encode`, `ur.decode`, `message.sign`,
`change.classify`, `rng.mix`. `compare` states the rule: `exact`,
`verify-signature`, `reject`.

### 4.2 Harvest passes

| Pass | Input | Output | Mechanism | Confidence |
|---|---|---|---|---|
| H1 external vectors | BIP-32/39/49/84/85/86/143/174/340/341 files, BCR Bytewords, HWI `test_psbt.json` and `bip32_vectors.json`, Wycheproof | `vectors/external/*.json` in the schema | parsers, one per upstream format; manifest with URL, commit, SHA-256 | exact (mechanical conversion) |
| H2 literal harvest | the 15 base64 PSBT/PSET blobs, 4 mnemonics, 3 extended keys and about 40 descriptor strings in the upstream test files | vectors for those literals with the values the tests assert | Python `ast` for the constants, then re-run the test's assertions to obtain the expected values | exact for what is asserted |
| H3 recorded harvest | the 113 native tests and 33 MicroPython tests, run under CPython with `setup_native_stubs()` | one vector per call of a pure wallet function: function, arguments, result, exception | a tracing shim that wraps `embit` and `apps.wallets` functions (about 100 lines), loaded by a copy of `run_native_tests.py` | exact; limited to paths the tests take |
| H4 gap-driven recording | the Rust side's coverage report | additional vectors for uncovered branches | seeded generator (see [differential-mbt-tooling.md](differential-mbt-tooling.md)) calling the shimmed legacy functions | exact |
| H5 simulator vectors | the `fingerprint`, `xpub`, `addwallet`, `showaddr` and `sign` host commands used by the integration tests, plus the BIP-85 and `signmessage` apps | protocol-level vectors with normalised responses | Robot record mode on the legacy simulator ([legacy-mirror-method.md](legacy-mirror-method.md), Pass 2) | exact for fixed nonces |

Effort estimate: H1 three days (formats differ), H2 one day, H3 two days, H4
continuous.

### 4.3 Replay in Rust

- `cargo test` loads every file under `vectors/` and runs one test per vector
  (`rstest` or `test-case`), so the failing test name is the vector id.
- Each `kind` maps to one Rust function; `compare` rules are implemented once:
  `exact` (bytes), `verify-signature` (verify with the given pubkey and
  sighash, then compare length and last byte), `reject` (error type only, never
  the message text).
- The Rust wallet code runs in the same build for host tests and firmware:
  `no_std` core, `std` only for the harness.

### 4.4 Oracles, in order of authority

1. **Recorded legacy output** (H3, H5): parity.
2. **External vectors** (H1): correctness against the standards.
3. **`embit` on CPython**, live (differential, layer L1 in
   [differential-mbt-tooling.md](differential-mbt-tooling.md)): parity on new
   inputs.
4. **Bitcoin Core regtest** (`corepc-node` or the Python harness): a Rust
   signature must satisfy `finalizepsbt` `complete: true` and
   `testmempoolaccept` `allowed: true`; derived addresses must match
   `deriveaddresses` for the same descriptor.

A disagreement between 1 and 2 means legacy deviates from the standard: it
goes into the parity ledger with a decision, not silently either way.

### 4.5 Gate metrics

- Count of vectors per `kind` and per source; count of `invalid` vectors.
- Share of upstream test files that have a vector file (target: all 21).
- Rust branch coverage of the wallet crates under the vector suite (measured
  by hand).
- `cargo-mutants` survival count on the wallet crates: surviving mutants are
  missing vectors.

---

## Steal these five

1. **HWI's `test_psbt.json` + one `subTest` per vector + round-trip of valid
   vectors** -> **CI gate**. A single schema for all sources, one Rust test per
   vector named by vector id, every valid PSBT round-tripped.
2. **BIP-174 "Data Signers Check For" and the role-separated workflow** ->
   **spec extractor**. Each signer rule becomes a negative vector and a state
   in the signing flow spec (what the device shows when it refuses), traced
   back to the BIP line it came from.
3. **Upstream's `setup_native_stubs()` pattern** -> **spec extractor** (vector
   recorder). The same trick that runs firmware code on CPython is the hook
   for recording calls of the legacy wallet functions into vector files.
4. **Legacy `test_with_rpc.py` (Core `finalizepsbt` + `testmempoolaccept`)**
   -> **Robot driver**. One keyword, `Rust Signature Should Be Accepted By
   Core`, run for every signing vector; no implementation grades its own
   homework.
5. **BIP-84/86 address vectors** -> **golden-image comparator**. Every derived
   address is also a screen: QR goldens are checked by decoding the rendered
   QR (`rqrr`) and comparing the payload with the vector, plus a pixel
   comparison against the legacy simulator frame.

## Open questions

- Is Liquid (PSET signing, blinding keys) in the specte-rs scope? If yes, the
  BIP-174 work has to be repeated for PSET and a Liquid-compatible Rust
  library is needed.
- Are legacy signatures on the **board** deterministic (hardware RNG)? If not,
  board vectors can only use `verify-signature`.
- Which nonce does the legacy simulator use for taproot key-path signatures
  (BIP-340 aux_rand)? This decides whether taproot vectors can be `exact`.
- Which upstream tests are pinned under MicroPython only (33 tests) and cannot
  run under CPython even with stubs? Those need recording on the unix build.
- Should negative vectors assert an error *class* only, or also the legacy
  error text, given that error texts appear on the device screen?
- Who signs off a ledger entry when legacy disagrees with a BIP test vector?
- Is BIP-322 wanted in the Rust build even though legacy does not have it?
- Which descriptor grammar does the legacy parser accept relative to Core's
  (multipath, `tr()` trees with all script forms, checksums)? A corpus of
  accepted and rejected descriptors has to be recorded before writing the
  Rust parser.
- Is the `microur` output (Bytewords style, fountain parameters) part of the
  parity contract, or only the decoded payload?
