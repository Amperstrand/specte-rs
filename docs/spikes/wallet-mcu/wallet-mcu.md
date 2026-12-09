# specte-rs device spike: the wallet core as no_std firmware on a Cortex-M4

Host-only spike, 2026-12-07, run by the wallet lane (worktree `specte-rs-wallet-stack`, branch
`wallet/signing-stack`). Everything reproducible lives in this folder, `docs/spikes/wallet-mcu/`
(called `SP` below). No hardware was touched: the measurements are from one QEMU machine,
`mps2-an386` (Cortex-M4, no FPU used by the wallet stack), with the output over semihosting.

## 1. Goal

Give three decisions measured facts:

1. Does `specte-wallet` run as `no_std` firmware on `thumbv7em-none-eabihf` (the target of the
   STM32F469 board), with every vector of the probe reproduced on the emulated Cortex-M4?
2. What does it cost in flash, SRAM, heap and stack, against a floor binary built the same way,
   and against the numbers of the Slint spike (`docs/spikes/device-ui-stack/`)?
3. What did the wallet core have to gain to be fit for a device: one secp256k1 context instead of
   one per call, a key that is wiped when dropped, and an authorization that stands between the
   host's PSBT and the signing key?

## 2. Environment

| item | value |
|---|---|
| host | x86_64 Linux, `rustc 1.100.1`, `cargo 1.100.1`, toolchain `stable` (the only one with the embedded target installed) |
| target | `thumbv7em-none-eabihf`; `core` + `alloc` only; linked with `rust-lld` against `SP/link_probe.ld` (no cortex-m-rt) |
| emulation | QEMU 8.2.2, `-M mps2-an386 -cpu cortex-m4 -semihosting-config enable=on,target=native` |
| tools | `arm-none-eabi-size`, `-readelf`, `-nm`, `-objdump`; `python3` |
| pins | `specte-wallet` (the lane's `rust/wallet`, no default features), `bitcoin = 0.32.102`, `miniscript 13.2.0`, `secp256k1 0.29.100`, `secp256k1-sys 0.10.1`, `bip39 3.0.0`; `embedded-alloc 0.5.1`, `critical-section 1.2.0` for the probe runtime |
| profile | copied verbatim from `rust/Cargo.toml`: `opt-level = "z"`, `lto = true`, `codegen-units = 1`, `panic = "abort"` |
| `CARGO_TARGET_DIR` | a scratch directory outside the repository |

## 3. What was built

```
SP/
  Cargo.toml                 workspace: members = ["wallet-probe"]; deps by path; the release profile above
  .cargo/config.toml         [target.thumbv7em-none-eabihf] rustflags = ["-C", "link-arg=-Tlink_probe.ld"]
  link_probe.ld              bare-metal linker script, two layouts selected with --defsym=MPS2=1:
                             QEMU (flash at 0, RAM 128 KiB at 0x20000000, heap in the 4 MiB SSRAM) or
                             the board (flash at 0x08000000, 2 MiB; RAM 320 KiB; heap in the SDRAM at 0xC0000000);
                             .vector_table (stack top, Reset, HardFault), .text, .rodata, .data, .bss
  wallet-probe/
    Cargo.toml               features: wallet (default), low-memory (the crate's small tables), heap-4m, dwt
    src/mcu.rs               the runtime: the heap (64 KiB of .bss, embedded-alloc), a counting allocator,
                             a stack high-water mark (a 96 KiB window filled with A5A5A5A5), semihosting
                             console and exit, the panic and HardFault handlers
    src/main.rs              reads the operation (build-time WALLET_PROBE_OP, or `all`), runs it, exits with
                             the number of failed operations
    src/ops.rs               the operations and the fixtures (BIP-39, BIP-32 and BIP-84 vector 1)
  size_report.py             flash per crate, from `arm-none-eabi-nm --size-sort -S -C`
  logs/                      the runs and the sizes, by number (section 4)
```

Each operation is one real call into the wallet stack, or the sequence a device runs, kept alive
with `black_box` until its line is printed. One line reads
`name | live | peak | allocs | largest | over1k | stack | cycles | note`: heap in use at the end,
the heap peak during the operation, the number of allocations, the largest one, how many were
over 1 KiB, the stack high-water mark (bytes), and the note (the vector compared, or what was
measured). `live` is never zero in the wallet build because the fixtures (a root key, a
descriptor, a PSBT and its signatures) are made before anything is measured: 11,646 bytes.

Operations come in pairs: `-legacy` calls the crate's context-free API, which builds a secp256k1
context per call; `-shared` calls the API with the suffix `_with` on one context made before
anything is measured. The context itself is measured by `ctx-*`.

## 4. Results

### A. The vectors are reproduced on the Cortex-M4

Both builds exit 0 with no failed line (`logs/10-…`, `logs/20-…`). Reproduced: BIP-39 vector 1
(seed), BIP-32 vector 1 (master, chain `m/0h/1/2h/2/1000000000`, xpub), BIP-84 vector 1 (root
`zprv`, account `zprv` and `zpub`, first address `bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu`,
first change address `bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el`), fingerprint `73c5da0a`. A
PSBT spending two P2WPKH outputs of the wallet into two change outputs is signed, verified,
finalized and extracted to the transaction `f530c8a50295b1f4fe2e5a18b7a0fbf20f5a99f1ca8601342152a52ee443c435`
(371 bytes). The `-shared` operations give byte-for-byte the same signatures and the same
transaction as the `-legacy` ones.

### B. Flash

| build | text | of which code (`.text`) | of which read-only data (`.rodata`) | data | bss |
| --- | ---: | ---: | ---: | ---: | ---: |
| floor (`--no-default-features`) | 8,159 | 6,324 | 1,707 | 0 | 66,096 |
| wallet, default crate features | **1,874,324** | 568,804 | 1,305,392 | 4 | 66,096 |
| wallet, `--features low-memory` | **773,952** | 549,264 | 224,560 | 4 | 66,096 |

Bytes, `arm-none-eabi-size` and `-readelf -S` (`logs/11-…`, `logs/21-…`, `logs/41-…`).

The difference is one setting of the C library behind `secp256k1`: with the default
`ECMULT_WINDOW_SIZE` of 15, the precomputed tables for verification are static data in flash,
`pre_g` and `pre_g_128` at 512 KiB each, plus the 64 KiB generator table; with `lowmemory`
(window 4) the two big tables disappear and the generator table shrinks to 32 KiB. The code
itself changes little (568,804 against 549,264 bytes).

Flash per crate, from the sized symbols (`logs/30-…`, `logs/31-…`; the sums cover the symbols
`nm` sizes, so they are below the section totals):

| crate | default | low-memory |
| --- | ---: | ---: |
| `secp256k1-sys` (the C library) | 1,144,106 | 63,274 |
| `miniscript` | 188,416 | 188,328 |
| `bitcoin` | 77,588 | 77,656 |
| `secp256k1` (the Rust wrapper) | 63,278 | 63,278 |
| `specte-wallet` (own code) | 51,552 | 51,552 |
| `bitcoin_hashes` | 43,590 | 24,422 |
| `wallet-probe` (the operations) | 23,938 | 23,938 |
| the rest (`core`, `alloc`, `bip39`, hex, base58, bech32, normalization, builtins, unnamed) | 95,390 | 95,038 |

The largest functions, both builds (`logs/12-…`, `logs/22-…`): miniscript's
`Descriptor<DescriptorPublicKey>::translate_pk` 18,952 bytes, `sha512::HashEngine::input`
26,328 bytes in the default build and 9,540 in the low-memory one (the input transformation
of HMAC-SHA-512, unrolled unless `small-hash`), `Descriptor<String>::translate_pk`
11,048 and 11,240 bytes, `psbt::Input::insert_pair` 11,248, `Psbt::deserialize_from_reader`
9,980, `specte_wallet::psbt::final_descriptor` 9,148. Own code is 2.8 % of the default build and
6.7 % of the low-memory one.

### C. RAM

Every operation ran with a heap of 64 KiB of SRAM (`.bss` is 66,096 bytes: the heap and the
counters). The largest heap peak of any operation is 30,362 bytes, the largest stack
high-water mark 11,088 bytes. Default build, `logs/10-…`; "over" is the peak over the 11,646
bytes of live fixtures.

| operation | heap peak | over | allocations | stack | note |
| --- | ---: | ---: | ---: | ---: | --- |
| `floor` | 11,649 | +3 | 1 | 140 | the loop, no wallet call |
| `ctx-new`, `ctx-sign-only`, `ctx-verify-only` | 11,846 | +200 | 3 | 440 | a context is 192 bytes |
| `bip39-seed` | 11,774 | +128 | 2 | 3,396 | pass |
| `bip32-master` | 11,850 | +204 | 8 | 2,496 | pass |
| `bip32-chain-legacy` | 11,850 | +204 | 13 | 3,616 | pass |
| `bip32-chain-shared` | 11,850 | +204 | 8 | 3,728 | pass |
| `fingerprint-legacy` | 11,822 | +176 | 2 | 1,832 | `73c5da0a` |
| `fingerprint-shared` | 11,650 | +4 | 1 | 1,832 | `73c5da0a` |
| `descriptor-parse-legacy` | 15,589 | +3,943 | 231 | 8,832 | the descriptor, read back |
| `descriptor-parse-shared` | 15,409 | +3,763 | 230 | 8,112 | the same text |
| `address-legacy` (20 addresses) | 12,935 | +1,289 | 896 | 7,792 | pass |
| `address-shared` (20 addresses) | 12,755 | +1,109 | 812 | 7,648 | pass |
| `psbt-decode` | 17,011 | +5,365 | 32 | 7,624 | 2 inputs, 2 outputs |
| `psbt-encode` | 18,120 | +6,474 | 138 | 7,624 | 475 bytes |
| `signer-new-legacy` | 11,822 | +176 | 2 | 2,616 | pass |
| `signer-new-shared` | 11,646 | +0 | 1 | 2,616 | pass |
| `psbt-sign-legacy` | 26,862 | +15,216 | 84 | 8,072 | 2 signatures |
| `psbt-sign-shared` | 26,682 | +15,036 | 81 | 8,088 | 2 signatures, as legacy |
| `signature-verify-legacy` | 20,223 | +8,577 | 57 | 5,584 | 2 signatures verified |
| `signature-verify-shared` | 20,043 | +8,397 | 55 | 5,584 | 2 signatures verified |
| `psbt-finalize-legacy` | 21,508 | +9,862 | 42 | 7,024 | 2 inputs finalized |
| `psbt-finalize-shared` | 21,328 | +9,682 | 41 | 7,000 | 2 inputs finalized |
| `psbt-extract-legacy` | 21,508 | +9,862 | 64 | 7,152 | 371 bytes, the transaction id |
| `psbt-extract-shared` | 21,328 | +9,682 | 63 | 7,144 | the same transaction id |
| `review` | 19,059 | +7,413 | 216 | 9,408 | spend 20,000 sat, fee 1,000 sat (5 sat/vB), change 19,000 sat |
| `authorize-sign` | 30,362 | +18,716 | 311 | 11,088 | 2 signatures, the same transaction id |
| `authorize-denied` | 19,059 | +7,413 | 217 | 9,656 | fee-limit: fee 1,000 sat over the limit of 500 sat |
| `ecdsa-sign-legacy`, `ecdsa-verify-legacy` | 11,826 | +180 | 2 | 1,776 / 5,008 | pass |
| `schnorr-sign-legacy`, `schnorr-verify-legacy` | 11,826 | +180 | 2 | 1,824 / 5,024 | pass |

The low-memory build has the same heap numbers for every operation and the same notes; its stack
marks are up to 608 bytes higher in the operations that hash (`bip39-seed` 4,004,
`descriptor-parse-legacy` 9,188; the small-hash tables are recomputed on the stack). The whole
list is in the logs.

What the table says:

- **A secp256k1 context costs 192 bytes and three allocations, not memory for tables.** The
  tables are in flash (B). A device holds one context for everything measured here; the
  per-call contexts of the context-free API cost 180 bytes and one allocation per call, which
  is visible but small: `fingerprint` 2 allocations against 1, a chain of five derivations 13
  against 8, 20 addresses 896 against 812.
- **The heap is small.** 30 KiB of peak against 64 KiB, and the largest single allocation of
  any operation is 1,440 bytes; no operation allocates more than six blocks over 1 KiB. The
  expensive steps are signing (15 KiB over the live bytes: the sighash and the finalized
  scripts), finalizing (10 KiB), verifying a signature (8.5 KiB), and reading a PSBT or a
  descriptor (4 to 6 KiB).
- **The stack is small.** The deepest operation, review plus authorization plus signing, uses
  11,088 bytes; reading a descriptor 8,832. The window of the mark is 96 KiB, far above what
  was used.

### D. The authorization on the target

`review` reads the PSBT against the policy and shows what it does: 20,000 sat spent, 1,000 sat
fee at 5 sat/vB (the estimate of the size once signed), 19,000 sat back as change. `authorize-sign`
turns that request into the one-use authorization, signs the two inputs of the wallet,
finalizes and extracts: the transaction is the one the context-free path signs.
`authorize-denied` reads the same PSBT under a fee limit of 500 sat and stops at the finding
`fee-limit`; nothing is signed.

## 5. What the numbers mean for the board

The STM32F469 has 2 MiB of flash (2,097,152 bytes). The wallet build with the crate's default
features takes 1,874,324 bytes of it: 89 %, leaving 222,828 bytes. The Slint spike measured
225,017 bytes for a real window (262,017 with fonts), and the model crate at 555,992 bytes
before the linker drops what a program does not call. With the default tables the wallet, the
window and the model do not fit; with `low-memory` (773,952 bytes, 37 %) they do, with about
529 KiB left for the board firmware.

| flash | bytes | of 2 MiB |
| --- | ---: | ---: |
| wallet probe, default features | 1,874,324 | 89.4 % |
| wallet probe, `low-memory` | 773,952 | 36.9 % |
| Slint, real window (spike `device-ui-stack`) | 225,017 | 10.7 % |
| model crate, compiled whole (the same spike) | 555,992 | 26.5 % |
| `low-memory` wallet + window + model | 1,554,961 | 74.1 % |

The sums add a probe to two crates compiled whole: the size of one program with all three is
not established. RAM is not the constraint: 192 KiB of SRAM at 0x20000000 (the board's
`memory.x` gives 320 KiB) against 66 KiB of static data and heap, and 11 KiB of stack.

## 6. What is not established

- **No timing.** QEMU does not count cycles (`cycles 0` in every line; the `dwt` feature reads
  zero there). The duration of signing on the board is for a run on the hardware.
- **One script form.** The probe spends and signs P2WPKH of a BIP-84 account. The multisig
  forms of the descriptor grammar are covered by the crate's vectors on the host, not here.
- **One PSBT shape.** Two inputs, two change outputs. A transaction with foreign inputs, many
  inputs or unusual sighash types is exercised by the crate's unit tests, not on the target.
- **The panic handler allocates.** It prints with `format!`; a panic while the heap is exhausted
  would not print. It did not occur in these runs.
- **QEMU's `arg=` reaches no operation.** The operation is chosen at build time
  (`WALLET_PROBE_OP`, default `all`); the semihosting call that reads the arguments of the
  command line answers zero bytes on QEMU 8.2.

## 7. What the wallet core gained (in this lane, uncommitted)

- **Contexts of the caller.** Every operation that used to build a secp256k1 context has a
  variant with the suffix `_with` that takes one: `HdKey::{derive_with, child_with,
  to_public_with, public_key_with, my_fingerprint_with}`, `Descriptor::{parse_with,
  parse_wallet_with, read_with, derive_with, address_with, check_derivation_with}`,
  `Signer::{new_with, sign_with, sign_input_with}`, `psbt::{verify_signature_with,
  finalize_with}`. The old names remain and build a context per call, so nothing that used
  the crate changes.
- **A key is wiped when dropped.** `HdKey` is no longer `Copy`: its 78 bytes are zeroed on
  drop (`zeroize 1.9.2`, one crate more).
- **`low-memory`, a feature of the crate** (`bitcoin/secp-lowmemory`, `bitcoin_hashes/small-hash`):
  1,100,372 bytes of flash saved, the same results.
- **`signing.rs`: the authorization to sign.** `Request::parse(bytes, &policy)` reads the PSBT
  against a `Policy` (the descriptor, the network, a fee limit, a fee-rate limit, foreign
  inputs, sighash types, the gap limit) and yields a `Summary` for the user; `Request::authorize`
  turns an allowed request into one `Authorization`, bound to the SHA-256 of the exact bytes
  read, that cannot be copied and is spent by `sign`. An input is signed when its derivation
  names the wallet and the derived script is the one spent; a foreign input, a script that is
  not the derived one, an output that claims to be change and is not, a fee over the limit, or
  an unusual sighash type stops the request before anything is signed. 29 unit tests on the
  host; `review`, `authorize-sign` and `authorize-denied` on the target.
- **An independent review of `signing.rs`** (2026-12-07, by a second agent, read-only, its
  findings reproduced with proofs of concept before anything was changed) found no way to a
  signature without an authorization, and one high and five medium defects, all fixed and each
  with a regression test: the signer would also have used derivations of the wallet's seed that
  the review had not looked at (now `unknown-derivation`, and `sign` leaves only the accepted
  derivations on an input while it signs); replaceable was read one value off (BIP-125);
  hostile amounts could overflow; the gap scan derived for every output (now one window,
  derived once, and not for a request that stops anyway); an output without an address form was
  shown as data; and requests the signer would have refused were allowed (a utxo of another
  transaction, an input missing its script, a sighash type the crate cannot sign). Nine smaller
  findings, fixed the same way.
- One defect of the crate found by the change: for a descriptor key without an origin, the
  derived key's origin was the fingerprint of the child, not of the key itself
  (`descriptor.derive/legacy-wallets-*` vectors).

Evidence: `cargo test -p specte-wallet -p specte-wallet-vectors -p specte-model` on the host:
32 unit tests, 2,334 vectors, 16 model tests and 1 story pass; `cargo check --target
thumbv7em-none-eabihf -p specte-wallet --no-default-features --locked` passes; `cargo clippy
--all-targets` on the crate has no warning.

## 8. How to reproduce

```
cd docs/spikes/wallet-mcu
export RUSTUP_TOOLCHAIN=stable CARGO_TARGET_DIR=/tmp/wallet-mcu-target
RFLAGS="-C link-arg=-Tlink_probe.ld -C link-arg=--defsym=MPS2=1"

# the wallet build; --features low-memory for the small one; --no-default-features for the floor
heavy env RUSTFLAGS="$RFLAGS" cargo build --release --target thumbv7em-none-eabihf -p wallet-probe -j 8

B=$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/wallet-probe
timeout 300 qemu-system-arm -M mps2-an386 -cpu cortex-m4 \
  -semihosting-config enable=on,target=native -nographic -kernel $B 2>&1
echo "exit $?"      # 0 when no operation failed

arm-none-eabi-size $B; arm-none-eabi-readelf -SW $B | grep -E '\.text|\.rodata|\.bss'
arm-none-eabi-nm --size-sort -S -C $B | python3 size_report.py
```

The console is on QEMU's stderr with `target=native`. Without `--defsym=MPS2=1` the script
places the binary at the board's addresses (flash at 0x08000000, heap in the SDRAM), which QEMU
cannot run.

## 9. The logs

| file | what |
| --- | --- |
| `logs/10-run-default-mps2-an386-64k.txt` | the wallet build, default crate features, all operations |
| `logs/11-size-default.txt` | its sections |
| `logs/12-top-symbols-default.txt` | its largest symbols |
| `logs/20-run-low-memory-mps2-an386-64k.txt` | `--features low-memory`, all operations |
| `logs/21-size-low-memory.txt`, `logs/22-top-symbols-low-memory.txt` | its sections and largest symbols |
| `logs/30-flash-per-crate-default.txt`, `logs/31-flash-per-crate-low-memory.txt` | flash per crate |
| `logs/40-run-floor-mps2-an386.txt`, `logs/41-size-floor.txt` | the floor |

## 10. What is left

1. A run on the board for timing (the `dwt` feature counts cycles there).
2. A second script form on the target (a multisig descriptor), and a PSBT with a foreign input.
3. Raw bytes in and out of the crate (`psbt::decode(bytes)`, `psbt::encode`): the probe calls
   `bitcoin::Psbt::{serialize, deserialize}` itself, the crate has base64 under `std` only.
4. Taproot and Schnorr in the signing path: the crate verifies a Schnorr signature, and
   `signing.rs` denies a taproot input.
5. The findings into the registry, the backlog and the handover (proposed in
   `docs/research/experiments/2026-12-07-rust-bitcoin-stack/`; the backlog file and the handover
   note are edited by the owner).
