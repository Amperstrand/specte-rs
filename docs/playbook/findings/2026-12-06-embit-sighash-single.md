# Finding: embit signs a digest Bitcoin rejects under SIGHASH_SINGLE on a non-SegWit input that is not the first

Date: 2026-12-06 (found 2026-12-05 23:46 by agent `specter-wallet-sign`, Part 09b; supervisor
re-check 2026-12-06 00:10). Status: established by Bitcoin Core as the judge; root cause located
in the source. **No contact with any external project has been made. An upstream report needs the
owner's approval of a shown draft (house rule of 2026-10-21).**

## What was observed

Bitcoin Core v27.1.0, private regtest node, real coins, verdict by `testmempoolaccept` on the
transaction itself (Core's `finalizepsbt` verifies signatures, so `complete: false` alone is not a
verdict). Script: `tools/wallet_vectors/core_check.py` in the worktree
`/root/src/worktrees/specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core`; raw log
`rust/wallet/core-check-27.1.0.log` there; README section "Bitcoin Core check".

| Case | Legacy device (embit) signature | Rust crate (`bitcoin` crate) signature |
| --- | --- | --- |
| `pkh`, SIGHASH_SINGLE, input 1 of 3 | rejected: `mandatory-script-verify-flag-failed (Signature must be zero for failed CHECK(MULTI)SIG operation)` | accepted |
| `pkh`, SIGHASH_SINGLE\|ANYONECANPAY, input 1 of 3 | rejected | accepted |
| `sh(multi)`, both sighash types, input 1 of 3 | rejected | accepted |
| `sh(sortedmulti)`, both sighash types, input 1 of 3 | rejected | accepted |
| `pkh`, SIGHASH_SINGLE, input 1 of 2, no output of that index | rejected | accepted |
| `wpkh`, `sh(wpkh)`, same corner (SegWit) | accepted | accepted |
| the legacy on input 0, every row | accepted | accepted |

Over all 81 rows and 243 legacy placements: 204 accepted, 12 rejected, 27 without a verdict.
Every rejection is SIGHASH_SINGLE on a non-SegWit input whose index is above zero.

## Root cause

Under SIGHASH_SINGLE Bitcoin serialises every output before the signed one as a null output:
value -1 (`ffffffffffffffff`) and an empty script. embit's `Transaction.sighash_legacy`
(`src/embit/transaction.py`) writes them as `TransactionOutput(0xFFFFFFFF, Script(b"")).serialize()`,
that is value `ffffffff0000000000`, because `value.to_bytes(8, "little")` is unsigned and cannot
carry -1. The two serialisations differ, so the digest differs, so the signature is invalid.
At input index 0 no output precedes the signed one and the digests agree. For SegWit inputs embit
writes 32 zero bytes for `hashOutputs`, which agrees with Bitcoin.

Shown in isolation in the run (`core_debug/rootcause.py` in the agent's scratch): the legacy
signature verifies against embit's digest and fails against Bitcoin's; the crate's signature
verifies against Bitcoin's and fails against embit's.

## Where the line is

- Specter DIY fork used as oracle (`8eab8c3`), vendored embit at `f469-disco/libs/common/embit`
  (submodule commit `eb6104fd85d3becabba628756cd5e1b75619f3a1`): line 328.
- **Released package `embit` 0.8.0** (PyPI, uploaded 2024-05-30, sdist `embit-0.8.0.tar.gz`,
  sha256 starts `8bf4b10073c67400`), `src/embit/transaction.py` line 328: the same statement.
  SeedSigner pins `embit==0.8.0` (`requirements.txt` line 17), so it carries the same code.

## Not established

- Whether the embit repository head has changed since 0.8.0 (the old repository address answers
  404; the current repository was not located).
- Whether any coordinator in practice asks a hardware wallet for SIGHASH_SINGLE on a non-SegWit
  input that is not the first. The exposure is narrow; the failure is silent for the device.
- Whether the head of the embit repository has the same lines is still open; only the
  released 0.8.0 was compared.
- Bitcoin Core 32.1.0 was run on 2026-12-06 08:44 with the same verdicts in every row (Part
  09d); other versions were not run.

## Suggested fix (for the draft, not applied anywhere)

Serialise the null output as Bitcoin does: eight `0xff` bytes for the value and `0x00` for the
script length. A regression test is: two non-SegWit inputs, sign the second with SIGHASH_SINGLE,
verify the signature with a second implementation.

## What this lane does with it

- The Rust crate does not inherit the defect: its signature is accepted by Core in every such case.
- The six and three legacy calls in the corner are counted in the recorder and never recorded as
  vectors (a vector must be something Bitcoin accepts).
- Entry 2 and 3 of the ledger of known deviations in `rust/wallet/README.md`.
