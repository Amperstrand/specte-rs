# An input of a PSBT, read two ways (2026-12-12, #277)

The lane `psbt-reading`. Here is what the simulator of the legacy answers to 143
adversarial PSBTs, and the test that asserts what the port answers to the same PSBTs.
Nothing in the port changes behaviour: the table asserts `main` as it is.

## Files

- `legacy_probe.py` builds the PSBTs and runs `WalletManager.sign_psbt` of the legacy on
  its simulator. The legacy is read only, at `fa39eb7`.
- `legacy_probe.out` is its output: one line per PSBT and the count.
- `legacy_rows.tsv` has one line per PSBT: the scenario, whose input it is, the sighash
  type, whether the confirmation was shown, the values it showed, the fee, what it
  answered (`signed`, `shown-then-refused`, `refused-before-panel`), the line it refused
  with (`\n` as two characters), and the PSBT in base64.
- `finalized_check.py` and `finalized_check.out`: the PSBTs of another transaction, with
  every input already final.
- `crosscheck.py` and `crosscheck.out`: the count of the rows where the port and the
  legacy answer alike. Its side of the port is transcribed from what the table asserts;
  it does not run the port.
- The table of the port is `rust/crypto/tests/psbt_reading.rs`. Its test
  `the_psbt_of_every_row_is_the_one_the_legacy_ran_and_the_oracle_is_what_it_answered`
  reads `legacy_rows.tsv`: the PSBT the table builds is the PSBT the legacy was given, and
  what the legacy answered is what the table says it answered.

## How it was run

```
cd /tmp/opencode/psbt-reading && cp <this directory>/legacy_probe.py .
/root/src/specter-diy/bin/micropython_unix -X heapsize=64M legacy_probe.py
/root/src/specter-diy/bin/micropython_unix -X heapsize=64M finalized_check.py
```

`bin/micropython_unix` is built in the checkout of the legacy. The probe imports the
legacy by path (`src`, `f469-disco/libs/common`, its `embit/src`, `f469-disco/libs/unix`).

## What the run is, and what it is not

- The keystore is a `RAMKeyStore` of the legacy on regtest, loaded with the test mnemonic
  of the stories, with two wallets added as the legacy adds them: `LegacyPkh`
  (`pkh([73c5da0a/44h/1h/0h]<tpub>/{0,1}/*)`) and `LegacySh`
  (`sh(sortedmulti(1, ...))` with a second seed).
- The screens are fakes that answer yes: `gui.screens.Prompt` and `TransactionScreen`
  need a display the simulator does not have. `apps.wallets.manager.Prompt` and
  `TransactionScreen` are replaced before `sign_psbt` is called, and the fake of the
  transaction screen keeps what the legacy put on it (the values, the labels, the fee).
  So this is what the legacy shows and what it answers once the user confirms. It is not
  a run of the taps, and the pixels are not read.
- Every PSBT is synthetic: deterministic funding transactions, fixed outpoints, outputs
  to addresses no key of the tests can spend.
- The sighash the signature commits to was checked for every signed PSBT: BIP-143 over
  the amount the legacy showed, with the script of the utxo it read.

## The PSBTs

11 scenarios, each with the six sighash types (`ALL`, `NONE`, `SINGLE`, and each with
`ANYONECANPAY`), with the adversarial input of the device (`ours`: 66 PSBTs), with it of
another wallet beside an honest input of the device (`foreign_with_ours`: 66), and with
it alone (`foreign_only`: 11). 143 in all.

| Scenario | What the input carries |
| --- | --- |
| `both_utxos_witness_larger` | P2WPKH, both utxos, same script: `witness_utxo` 100,000, `non_witness_utxo` 10,000 |
| `both_utxos_non_witness_larger` | P2WPKH, both utxos, same script: `non_witness_utxo` 100,000, `witness_utxo` 10,000 |
| `both_utxos_different_script` | P2WPKH, both utxos, 10,000 each, another `script_pubkey` in `non_witness_utxo` |
| `witness_utxo_on_p2pkh` | P2PKH, `witness_utxo` alone, 10,000 |
| `witness_utxo_on_p2sh` | P2SH (1-of-2), `witness_utxo` alone, 10,000 |
| `both_utxos_on_p2pkh_non_witness_larger` | P2PKH, both utxos: `non_witness_utxo` 100,000, `witness_utxo` 10,000 |
| `wrong_non_witness_utxo_only_p2pkh` | P2PKH, a `non_witness_utxo` that is another transaction, at the same `vout` |
| `wrong_non_witness_utxo_only_p2wpkh` | P2WPKH, the same |
| `wrong_non_witness_utxo_with_witness_utxo` | P2WPKH, `witness_utxo` 10,000 and that other transaction |
| `fee_lied_witness_only_p2wpkh` | P2WPKH, `witness_utxo` alone, 10,000, where the transaction it names paid 100,000 |
| `fee_negative_witness_positive_chain` | P2WPKH, `non_witness_utxo` 100,000 and `witness_utxo` 5,000, for an output of 9,000 |

## What the legacy answered

The same for the six sighash types, in every scenario. Amounts in satoshi; `ours` is the
adversarial input alone, `+ ours` is it beside an honest input of 10,000.

| Scenario | Whose | Legacy | Port (`main`) | Port against legacy |
| --- | --- | --- | --- | --- |
| `both_utxos_witness_larger` | ours | shows 10,000, fee 1,000; signs 10,000 | shows 100,000, fee 91,000; signs 100,000 | differs |
| | + ours | shows 10,000 + 10,000, fee 1,000; signs input 0 | shows 10,000 + 100,000, fee 91,000; signs input 0 | differs |
| | alone | shows 10,000, fee 1,000; nothing signed | shows 100,000, fee 91,000; nothing signed | differs |
| `both_utxos_non_witness_larger` | ours | shows 100,000, fee 91,000; signs 100,000 | shows 10,000, fee 1,000; signs 10,000 | differs |
| | + ours | shows 10,000 + 100,000, fee 91,000; signs input 0 | shows 10,000 + 10,000, fee 1,000; signs input 0 | differs |
| | alone | shows 100,000, fee 91,000; nothing signed | shows 10,000, fee 1,000; nothing signed | differs |
| `both_utxos_different_script` | ours | shows 10,000 (`Unknown wallet`), fee 1,000; signs | shows 10,000 (`Default`), fee 1,000; refuses the signature | differs |
| | + ours | shows 10,000 + 10,000, fee 1,000; signs input 0 | the same | same |
| | alone | shows 10,000, fee 1,000; nothing signed | the same | same |
| `witness_utxo_on_p2pkh`, `witness_utxo_on_p2sh` | ours | shows 10,000, fee 1,000; signs | shows 10,000, fee 1,000; refuses the signature | differs |
| | + ours | shows 10,000 + 10,000, fee 1,000; signs input 0 | the same | same |
| | alone | shows 10,000, fee 1,000; nothing signed | the same | same |
| `both_utxos_on_p2pkh_non_witness_larger` | ours | shows 100,000, fee 91,000; signs | shows 10,000, fee 1,000; refuses the signature | differs |
| | + ours | shows 10,000 + 100,000, fee 91,000; signs input 0 | shows 10,000 + 10,000, fee 1,000; signs input 0 | differs |
| | alone | shows 100,000, fee 91,000; nothing signed | shows 10,000, fee 1,000; nothing signed | differs |
| `wrong_non_witness_utxo_only_p2pkh`, `wrong_non_witness_utxo_only_p2wpkh`, `wrong_non_witness_utxo_with_witness_utxo` | all three | refuses before the panel: `Invalid PSBT:\n\nPrevious txid doesn't match non_witness_utxo txid` | refuses before the panel: `utxo-mismatch: input i: names a transaction that is not the one its output is spent from` | both refuse, another line |
| `fee_lied_witness_only_p2wpkh` | ours | shows 10,000, fee 1,000; signs 10,000 | the same | same |
| | + ours | shows 10,000 + 10,000, fee 1,000; signs input 0 | the same | same |
| | alone | shows 10,000, fee 1,000; nothing signed | the same | same |
| `fee_negative_witness_positive_chain` | ours | shows 100,000, fee 91,000; signs | refuses before the panel: `Invalid PSBT:\n\nit pays more than it spends` | differs |
| | + ours | shows 10,000 + 100,000, fee 91,000; signs input 0 | the same refusal | differs |
| | alone | shows 100,000, fee 91,000; nothing signed | the same refusal | differs |

Counted by `crosscheck.py` over the 143 PSBTs: 70 where the port and the legacy answer
differently (what is shown, what is signed, or refused against shown), 39 where both
refuse before the panel and the line differs, 34 where they agree.

Where the legacy reads: with both utxos it reads the output of `non_witness_utxo`
(`embit/psbt.py:257-264` and `:315-318`, under `compress=True`, `manager.py:860`); it
signs with the SegWit v0 sighash whenever `witness_utxo` is set, on an input that is not
SegWit too (`embit/psbtview.py:655-671`); it checks the txid of `non_witness_utxo` for
every input before its confirmation (`manager.py:895`, `embit/psbt.py:296`), and does not
check the value of a `witness_utxo` (`manager.py:895`, `ignore_missing=True`).

Where the port reads: `witness_utxo` first, in both of its readers (`rust/crypto/src/sign.rs:699-711`,
`rust/wallet/src/signing.rs:822-828`); `rust/wallet/src/psbt.rs:174-228` refuses at the
signature what the review showed.

## Left for the owner

The port is not changed on any of these. They are one open finding of `port/ledger.json`
(`psbt-input-read-twice`).

1. With both utxos and the same script: which one the panel and the signature read. The
   legacy reads `non_witness_utxo`, the port `witness_utxo`.
2. `witness_utxo` on an input that is not P2WPKH or P2WSH, both utxos with another
   script, and both utxos on P2PKH: the legacy shows and signs, the port shows the same
   amounts and refuses when the signature is asked for.
3. A `non_witness_utxo` that is another transaction: the line of the refusal. The port
   answers the review before any wallet reads a PSBT whose inputs are all final.

## Not done here

- Step B of the lane: the review refusing, before the panel, what the signature refuses.
- A count made by running both sides at once: `crosscheck.py` has the answers of the
  port transcribed from the table, not produced by the port.
- The taps and the pixels of the legacy: the screens of the run are fakes.
