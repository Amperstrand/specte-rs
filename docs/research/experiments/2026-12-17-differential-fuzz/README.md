# The port against the legacy, case by case (2026-12-17)

The port and the legacy firmware answer the same generated cases on the functions a host
command rests on, and on the lines a host reads: 21,000 cases in the run below, 18,448 at
parity, 2,019 on twelve families of divergence, none unexplained. Seven of the families
were not on the books; they share six issues (#467 to #472). The tool that found them is in
the tree (`tools/differential/`). The first run of another agent, read on the way, holds on
two points of four. Lane `parity/differential-fuzz`, worktree `specte-rs-fuzz-diff`, from
`7c3e2200`.

## The question

What does the port answer where the legacy firmware answers otherwise, over the functions
of the wallet, the seal and the QR encoders and over `fingerprint`, `xpub`, `signmessage`
and `addwallet` as a USB host sends them; and is the output of the first run of 2026-12-17
(50,000 cases, 976 mismatches, four divergences `FUZZ-D1` to `FUZZ-D4`) right.

## The method

Two processes answer every case, one JSON line each (`tools/differential/README.md`):

- the port: `rust/fuzz-driver`, calling the crates of the workspace as they are, and
  `specte-crypto` behind the `Crypto` seam for the host commands;
- the legacy: `tools/differential/mp_oracle.py` inside `bin/micropython_unix` of the oracle
  tree at `fa39eb7` (`110c0373f306faae…`), the modules of the legacy imported unmodified.
  What is swapped is the screen (a function that taps Confirm, a class that only is built)
  and the random bytes of the seal (the IV of the case).

The cases come from a seed, 1,000 per kind, 21 kinds. A generator mixes what a host sends
with what stands near it: an empty request, a doubled blank, a vertical tab, a number in
another radix, an index out of range, a key that is not a point, a descriptor of another
network, a base64 with loose padding, a wallet name with an `&` in it.

A refusal of the library kinds is compared by its **class** (`Error::class` of the crate
against the class of the exception), never by the text of a message; a host line is compared
whole. A divergence that `tools/differential/known_divergences.json` claims is `known` and
keeps its verdict; the run ends with 1 on any case that is neither at parity, known, out of
the domain, nor unreachable on both sides.

The run was made three times, on three seeds, and once more over the 690 mismatches of the
first run, in the fields of this tool (`replay-bundle`).

## The result

**The run** (seed `2026-12-17`, 21,000 cases, 79 s, [summary-run.json](summary-run.json)):
18,448 at parity, 2,019 known (56 accepted, 1,963 open), 533 unreachable on both sides (no
key of these words), no process died, nothing unexplained.

| kind | parity | known | unreachable |
|---|---|---|---|
| `aead_encrypt`, `aead_decrypt`, `bip85_mnemonic`, `bip85_wif`, `bip85_xprv`, `bip85_hex`, `qr_text_parts` | 1,000 each | 0 | 0 |
| `qr_bcur_parts` | 990 | 10 | 0 |
| `descriptor_parse`, `descriptor_wallet`, `descriptor_address` | 926, 923, 939 | 74, 77, 61 | 0 |
| `path_parse` | 783 | 217 | 0 |
| `slip132` | 787 | 213 | 0 |
| `xpub_export` | 864 | 136 | 0 |
| `mnemonic_is_valid` | 813 | 187 | 0 |
| `seed`, `root_key` | 895, 882 | 105, 118 | 0 |
| `host_xpub` | 704 | 169 | 127 |
| `host_signmessage` | 757 | 91 | 152 |
| `host_addwallet` | 309 | 561 | 130 |
| `host_fingerprint` | 876 | 0 | 124 |

Two more seeds at 400 per kind (8,400 cases each, 29 s): 7,345 at parity, 838 known, 217
unreachable; and 7,379, 803, 218. Nothing else either time.

**The families** (one row of each in [findings.jsonl](findings.jsonl); the cases are of the
run above):

| entry | cases | what differs | state | where |
|---|---|---|---|---|
| `path-radix-and-underscore` | 521 | `xpub m/0x10`: the device answers the key of `m/16` (`0X`, `0b`, `0o` and `_` alike), the port `error: Invalid path: "m/0x10"` | open | #467 |
| `path-vertical-tab` | 121 | `xpub m/1\x0bH` is `m/1h` on the device; the port refuses | open | #468 |
| `path-negative-index` | 43 | `xpub m/-1`: a key on the device, and a signature; the port refuses | open | #469 |
| `path-index-out-of-range` | 136 | both refuse; `Invalid path: "…"` on the port, `Unknown error` on the device | open | #469 |
| `wallet-name-over-usb` | 110 | a wallet with no name is `Imported` on the port, `Untitled` on the device; an empty name, a name with an `&`, the blanks of a name | open | #470 |
| `addwallet-taproot-wording` | 11 | the device adds a taproot wallet over USB; the port answers `Can't parse descriptor`, not the `not in this build` of D14 | open | #471 |
| `qr-empty-payload` | 10 | the BC-UR of no bytes: `UR:BYTES/GQDD227T` on the device, `EmptyPayload` on the port | open | #472 |
| `descriptor-parse-error-text` | 601 | the device adds the text of embit's error after `Can't parse descriptor`; in the library `ECError` against `ValueError` | open | `DIV.error-text-of-a-parsing` |
| `mnemonic-spaces` | 410 | a mnemonic written with another blank than one space: a seed and a key on the port, `Invalid mnemonic` on the device | open | `DIV.mnemonic-spaces` |
| `taproot-not-in-this-build` | 41 | `tr(…)` parses on the device | accepted | D14, `DIV.not-in-this-build` |
| `base64-strict` | 5 | `signmessage … base64:AYQ==`: a signature on the device, `Invalid message encoding!` on the port | accepted | `rust/crypto/README.md:108` |
| `listwallets-json-escaping` | 10 | a name with `é`: written as it is by the device, escaped by the port | accepted | `rust/crypto/README.md:142` |

What the table says of the first run of 2026-12-17:

- `FUZZ-D1` (taproot refused with an internal name that "leaks on the wallet/host path"):
  the leak is not there. On the host the line is `error: Can't parse descriptor`, measured
  on `addwallet tap&tr(…)`; the `OutOfSlice` the first run saw is what its driver read
  off the library, not what a host reads. What stands is the wording (#471).
- `FUZZ-D2` (the BC-UR of an empty payload): holds on the real interpreter (#472).
- `FUZZ-D3` (the path of an index out of range, or negative): holds, and is wider: the
  radix prefixes and the underscores (#467), the vertical tab (#468).
- `FUZZ-D4` (`xpub m//` echoed as `m//` by the legacy): does not hold. `show_xpub` strips
  the trailing slash (`rstrip("/")`, src/apps/xpubs/xpubs.py:282) before it echoes the
  derivation: the 8 cases of the first run are at parity on the oracle.
- The 203 mismatches of `aead_encrypt`: keys of other lengths than 32 bytes. Every caller of
  the legacy hands `aead_encrypt` a key of 32 bytes (`tagged_hash` in src/keystore/{flash,
  ram,sdcard}.py, `get_random_bytes(32)` in flash.py:148,183, `b"\xcc"*32` in
  memorycard.py:171); the typed API of the port has no room for another length. The first run
  had classed them so itself; here they are `out-of-domain`.

The replay of the 690 mismatches ([summary-bundle.json](summary-bundle.json)): 479 known
(305 taproot, 160 empty BC-UR, 14 paths), 203 out of the domain, 8 at parity.

**What the first run could not see.** Its oracle ran the modules of the legacy under CPython
(no MicroPython was built there: "no SDL toolchain", `function-parity-map.json`), with the
secp256k1, the AES and the BC-UR of the modules swapped for working ones. So its "legacy"
read a step of a path as CPython's `int()` does (no `0x`, no `_`), stripped no vertical tab
inside a step, decoded no loose base64, and wrote JSON as CPython writes it: on all of which
it agreed with the port, and the device does not. Its `matching_kinds` line ("`mnemonic_
is_valid`, `seed`, … `signmessage`, `slip132` — all byte-identical") is true of its oracle
and false of the device. The same run found no addwallet at all: its tool had no host
surface for it.

**The tool's own share.** Four divergences of the first hours were the tool's, and are
fixed in it: a passphrase the driver read but did not apply (the 64 cases of a signature
with a passphrase "differed"), an `addwallet` with an empty name that the driver cut at the
first `&` as the model does, where the oracle cuts at the last (two `Can't parse
descriptor`), a `detect_version` asked with a default no caller passes (`KeyError` in the
oracle), and the heap of the oracle fragmenting over thousands of cases (`MemoryError` on
a BC-UR that the same code encodes in a fresh process). Each was found by a minimal case
asked of the oracle alone, before any entry went into the ledger.

## The limits

- The cases are the ones the generators make. A host command no generator sends (`signpsbt`,
  the master xpub, the mnemonic and the PIN commands, the file exports) is not compared here.
- The lines are what the two codes answer with the screen tapped through; what a user reads
  on a screen is the business of the stories, and the wire of the loopback is not crossed.
- `addwallet` is asked with Confirm tapped on both sides; the path of a user who cancels is
  not a case.
- The oracle of the device has more heap than the board has: a large BC-UR that encodes on
  the oracle may fail on the board. The generators stay under 1,000 bytes.
- The mnemonic families are measured on the test mnemonic and generated valid ones; the
  words of the BIP-39 list were not swept.
- `known_divergences.json` claims each family by a tag of the case and the verdict. It is
  the memory of the tool. The ledger of the port (`rust/wallet/README.md`) and the `DIV.*`
  rows move when the owner decides the six issues.

## To reproduce

    cargo build -p specte-fuzz-driver
    .venv/bin/python tools/differential/orchestrator.py run --cases-per-kind 1000 \
        --out /tmp/diff-rows.jsonl --summary /tmp/diff-summary.json
    .venv/bin/python tools/differential/orchestrator.py run --cases-per-kind 400 --seed 2026-12-17-b
    .venv/bin/python tools/differential/test_orchestrator.py -v

with the oracle tree built at the commit `spec/legacy/inventory.json` names, or
`SPECTER_LEGACY_ROOT` pointing at it. The rows of the three runs are under
`/tmp/opencode/specte-fuzz-diff/` of the host `ai-legion` (not in the tree: 21,000 rows).
