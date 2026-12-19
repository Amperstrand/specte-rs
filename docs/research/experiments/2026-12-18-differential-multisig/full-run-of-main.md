# The full run of the tool on `main` at `9a84e819` (2026-12-18)

After #500 the tool had run in the open with three seeds of 400 cases per kind (#491), and
the two kinds #500 added with 400 (`summary-run.json`). This is the run of a thousand cases
per kind, recorded. It changed nothing of the product: the port is as the device is on what
was asked, on the families the ledger knows, and on nothing else. Lane
`parity/differential-fuzz`, worktree `specte-rs-fuzz-diff`, from `9a84e819`.

## The question

Does the port answer otherwise than the device anywhere the ledger of the tool does not
know, when every kind is asked a thousand times?

## The method

As on 2026-12-17 (`../2026-12-17-differential-fuzz/README.md`): the port is
`build/cargo-target/debug/specte-fuzz-driver` (sha256 `b0e08919ba7a…ad713a22`), built of
`9a84e819`; the device is the oracle `fa39eb7` (`bin/micropython_unix`, sha256
`110c0373f306…7c6206f0`); the cases are made by the generator of the tool from the seed
`2026-12-18-evening`, 1,000 per kind, 25 kinds; the mode is strict (the run stops at the
first row it cannot explain); 162.2 s.

## The result

**25,000 cases: 2,289 known on 12 families (all `accepted`), 21,691 at parity, 1,020
unreachable on both sides, nothing unexplained, no process died** (exit 0;
[summary-full-run.json](summary-full-run.json)).

| kind | parity | known | unreachable |
|---|---|---|---|
| `aead_decrypt` | 1,000 | 0 | 0 |
| `aead_encrypt` | 1,000 | 0 | 0 |
| `bip85_hex` | 1,000 | 0 | 0 |
| `bip85_mnemonic` | 1,000 | 0 | 0 |
| `bip85_wif` | 1,000 | 0 | 0 |
| `bip85_xprv` | 1,000 | 0 | 0 |
| `qr_text_parts` | 1,000 | 0 | 0 |
| `descriptor_address` | 934 | 66 | 0 |
| `descriptor_parse` | 913 | 87 | 0 |
| `descriptor_wallet` | 920 | 80 | 0 |
| `mnemonic_is_valid` | 820 | 180 | 0 |
| `seed` | 882 | 118 | 0 |
| `root_key` | 891 | 109 | 0 |
| `path_parse` | 805 | 195 | 0 |
| `slip132` | 810 | 190 | 0 |
| `xpub_export` | 872 | 128 | 0 |
| `qr_bcur_parts` | 990 | 10 | 0 |
| `host_addwallet` | 376 | 499 | 125 |
| `host_fingerprint` | 855 | 0 | 145 |
| `host_showaddr` | 838 | 40 | 122 |
| `host_showaddr_multi` | 876 | 0 | 124 |
| `host_signmessage` | 750 | 123 | 127 |
| `host_verify_address` | 735 | 128 | 137 |
| `host_verify_address_multi` | 725 | 168 | 107 |
| `host_xpub` | 699 | 168 | 133 |

The families, each with the count of the ledger
(`tools/differential/known_divergences.json`):

| family | cases | state |
|---|---|---|
| `path-radix-and-underscore` | 552 | accepted |
| `descriptor-parse-error-text` | 638 | accepted |
| `verify-index-radix` | 296 | accepted |
| `mnemonic-spaces` | 407 | accepted |
| `path-index-out-of-range` | 133 | accepted |
| `path-vertical-tab` | 105 | accepted |
| `taproot-not-in-this-build` | 56 | accepted |
| `path-negative-index` | 43 | accepted |
| `wallet-name-over-usb` | 22 | accepted |
| `listwallets-json-escaping` | 16 | accepted |
| `base64-strict` | 11 | accepted |
| `qr-empty-payload` | 10 | accepted |

**The 1,020 cases neither side can take** are all in the eight kinds of the host, and are
one thing: a mnemonic the two sides refuse alike, so that neither holds a key to be asked.
The device answers `no key: KeyStoreError: Invalid mnemonic`, the port `no key: error:
Invalid mnemonic`. The phrase is a valid one with its last word taken off or replaced, as
the generator makes it for the kinds of the host in 12 of 100 cases
(`tools/differential/orchestrator.py:398-399`): 363 times by nothing, 358 times by
`abandons` (a word outside the list), 299 times by `zoo` (the words of the list, a checksum
that does not verify); with 12, 15, 18, 21 or 24 words. That is the case of the invalid
mnemonic both refuse (`../2026-12-18-invalid-mnemonics/README.md`).

**What agrees.** The seven kinds that ask a function of the wallet alone are at parity on
every case: the two of AEAD, the four of BIP-85 and the text of a QR. Of the eighteen
others, every row is at parity or on a family of the ledger.

## What it says, and what it does not

- Nothing differs that the ledger does not know: `unexplained` is 0.
- Of the twelve families, eleven are `accepted` with a reference to where the port decides
  or documents them: an entry of the ledger of a crate, a `DIV.*`, an issue
  (`tools/differential/README.md`, "The ledger"). The twelfth, `mnemonic-spaces` (180 of
  `mnemonic_is_valid`, 118 of `seed`, 109 of `root_key`), is a difference from the device
  on what a key is made of: D21 takes it out
  (`../2026-12-18-invalid-mnemonics/alignment.md`).

## Limits

- The cases are made by the generator, not taken from traffic of a host: they cover what
  the generator imagines.
- One seed, a thousand cases per kind: a family rarer than one in a thousand is not seen.
- The kinds of the host ask the `Crypto` seam of the port (`tools/differential/README.md`),
  not the model as a host reaches it (`rust/model/src/host.rs`).
