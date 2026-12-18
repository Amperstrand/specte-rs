# The two address commands of the host, case by case (2026-12-18)

`showaddr` and `verify_address` were the two host commands of the first slice that no story
exercised (`docs/capabilities.md`). The differential tool asks them of the port and of the
legacy on 800 generated cases, three times: 528 at parity, 182 on four families, 90
unreachable on both sides, none unexplained. One family was not on the books (#479); one
was known on the paths and reaches the index of a verification (#467); two were known on
other commands and reach these (#467, #469). Nothing of the product was changed: the tool
gained two kinds, a third derivation of an address and two entries of its ledger. Lane
`tools/differential-showaddr-verify`, worktree `specte-rs-fuzz-diff`, from `df61b580`.

## The question

What the port answers where the legacy firmware answers otherwise when a host asks it to
show the address of a path (`showaddr <script type> <path>[,<path>][ <redeem script>]`) and
to verify an address (`bitcoin:<address>?index=<n>`): the two commands behind the `Crypto`
seam that no story sends.

## The method

As on 2026-12-17 (`../2026-12-17-differential-fuzz/README.md`), with two kinds more
(`tools/differential/README.md`):

- `host_showaddr`: `RealCrypto::show_address("showaddr")` against `DERIVE_ADDRESS` of the
  wallets app (src/apps/wallets/manager.py:275-286, `showaddr` :683-724);
- `host_verify_address`: `RealCrypto::show_address("verify_address")` against
  `VERIFY_ADDRESS` (manager.py:260-273).

A wallet added by the host before the request in three cases in ten, or none: the `Default`
wallet is there on both sides. The tool derives the addresses of its cases a third way, in
Python (`address_of`: BIP-39, BIP-32, Bech32, Base58), so that a request that is to succeed
is one that should. On four vectors of the test mnemonic the device, the port and the third
derivation agree: `bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu` at `m/84h/0h/0h/0/0`,
`37VucYSaXLCAsxYyAPfbSi9eh4iEcbShgf` at `m/49h/0h/0h/0/0`,
`1LqBGSKuX5yYUonjxT5qGfpUsXKYYWeabA` at `m/44h/0h/0h/0/0` (the last three as `showaddr`
answers them), and `bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk` at `m/84h/1h/0h/0/0`.

The oracle answers as the device does for an exception the wallets app does not plan:
`error: Unknown error`, alone (src/hosts/usb.py:176-178). The simulator of the legacy,
where the stories of the spec model were recorded, answers the exception after it
(usb.py:174-175; `platform.simulator`, src/platform.py:7).

## The result

**The run** (seed `2026-12-18`, 23 kinds, 400 cases each, 9,200 cases, 41 s,
[summary-run.json](summary-run.json)): 7,899 at parity, 1,015 known, 286 unreachable on
both sides (no key of these words), no process died, nothing unexplained. The two new
kinds:

| kind | parity | known | unreachable |
|---|---|---|---|
| `host_showaddr` | 307 | 44 | 49 |
| `host_verify_address` | 221 | 138 | 41 |

Two more seeds (`2026-12-18-b`, `addr-2`, the same counts): 993 and 999 known, 7,938 and
7,906 at parity, 269 and 295 unreachable. Nothing else either time.

**What agrees.** `showaddr` answered an address on 50 cases, the same one on both sides and
the one of the third derivation. `Can't find wallet owning address <address>` came on 216
cases at parity over the two kinds: an address derived by a key of the device, compared
through the refusal. A verification ended in `success` on 77 cases. The refusals keep the
words of the device: `Unsupported script type: b'…'`, `Invalid number of paths, expected 1`,
`Invalid index 2147483648`, `Invalid index -1`, `Can't verify address with unknown index`,
`Too many arguments`.

**The families** (one row of each shape in [findings.jsonl](findings.jsonl); the cases are
of the run above):

| entry | cases | what differs | state | where |
|---|---|---|---|---|
| `unknown-error-text` | 105 | a redeem script that is not hex, an index that is not a number: `error: Unknown error` on the device, the message of the exception after it on the port | open | #479 |
| `verify-index-radix` | 66 | `index=0x10`: the device reads 16 and verifies its address; the port answers the message of a `ValueError` that the device does not raise | open | #467 |
| `path-radix-and-underscore` | 7 | `showaddr wpkh m/84h/1h/0h/0/1_0`: the device answers the address of the index 10, the port `error: Unknown error` | open | #467 |
| `path-negative-index` | 4 | `showaddr wpkh m/44h/1h/0h/0/-1`: the device derives a key of `m/-1`, the port refuses | open | #469 |

## Limits

- The driver asks the `Crypto` seam; how the model assembles the line once the screen
  closes (`rust/model/src/host.rs:314-340`) is not exercised.
- A wallet of several keys is not generated: the redeem scripts of the cases are hex of
  the length of a script, and no wallet owns them.
- A request under 20 bytes is read as no command by the device's app where the model reads
  one (`get_prefix`, src/app.py:32-43): the generator makes none. Without the scheme of
  Bitcoin a request is no request of the wallets app once its address fills forty bytes
  (`parse_stream`, manager.py:196-203): the generator always writes the scheme.
