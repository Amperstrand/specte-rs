# specte-crypto

The wallet of the device behind the model's `Crypto` seam (`specte-model`), on
`specte-wallet`: what the recorded answers of the spec stood in for, done for real.

One BIP-39 key, loaded from words or made from an entropy source. With it comes the wallet
the legacy makes on its first start, `Default` (`wpkh` at `m/84h/<coin>/0h`), and the
wallets the host adds. The host's commands over it: `fingerprint`, `xpub`, `getrandom`,
`listwallets`, `signmessage` (the format Electrum wallets check), `slip77` (the master
blinding key of SLIP-77 as a WIF), and `sign`: the review of the PSBT with the two pages
of the legacy `TransactionScreen`, then the signature after the confirmation.

The crate builds without an operating system. The firmware links it behind the feature
`wallet` of `specte-board`, the simulator behind its feature `wallet` and
`SPECTER_WALLET=real`, and the loopback example with `--wallet=real`.

## What is verified, and against what

| Part | Reference | Result |
| --- | --- | --- |
| `fingerprint`, `xpub`, `listwallets` | the recorded examples of `rust/model/spec.json` | pass, exact |
| `sign` | the recorded PSBT of the example of the spec, with the signature of the legacy signer | pass: the same signature on the input. The PSBT answered is the serialization of the `bitcoin` crate, not the one of the legacy (which leaves out what it does not need): the transaction and the signatures are the same |
| `signmessage` | the message hash against Python `hashlib` (six messages, with the CompactSize of 252, 253 and 512 bytes), the signature recovered to the key the screen names | pass |
| `slip77` | HMAC-SHA-512 of Python `hmac`, with the seed of the SLIP-77 example and one of zeroes | pass |
| Every story of the spec, twice | `tests/stories.rs`: the 120 stories replayed with the recorded answers and with the real wallet, step by step | the same state, buttons and texts on every screen (the transaction screen says what was read where the recorded answers have a placeholder), the same 19 answers of the host; the one signed PSBT carries the recorded signature; the one message signature stands in for the placeholder of the spec |
| The Robot suites of the legacy, against the Rust simulator with the real wallet | `SPECTER_WALLET=real` and the feature `wallet` of `specte-sim` | 61 of 61 pass (by hand, 2026-12-08; the default build of the simulator answers the recorded values) |
| The console of the device | `cargo host-run -p specte-device --example loopback -- regtest --wallet=real`: PIN, recovery from the words, then the six commands of the host | by hand: `73c5da0a`, the `tpub` of the example, `["Default"]`, the signed PSBT, the message signature, the WIF |

`cargo test -p specte-crypto` on 2026-12-08: 22 unit tests, 7 in `tests/recorded.rs`, 1 in
`tests/stories.rs`, 0 failed.

## Decisions

- **Inputs of other wallets.** The legacy signs next to them once the user has answered
  the prompt about the unknown wallet. The policy of the device flow sets
  `allow_foreign_inputs`; the model opens `prompt.unknown_wallet` before the confirmation
  whenever an input is of no wallet of the device. Nothing is signed without the
  authorization of the wallet crate, bound to the bytes that were read (D5 of
  `docs/research/experiments/2026-12-07-rust-bitcoin-stack/decisions.md`).
- **Two wallets of one device in one transaction.** All the wallets of the device come
  from one seed. An input that names the seed where another wallet of the device places
  its keys was `unknown-derivation`, a denial of `specte-wallet`: the policy now takes
  the other wallets (`Policy::other_wallets`), and such an input is the warning
  `other-wallet`, counted for the fee and left to that wallet. A key of the seed that no
  wallet of the device places is denied as before.
- **The types of sighash.** The review reads the PSBT with every type Bitcoin defines
  allowed, since the user is asked; the choice on the prompt is the policy at the
  signature ("only ALL" leaves the inputs of other types unsigned).
- **What was read is what is signed.** The review reads the bytes the host sent once per
  wallet; the signature reads them again under the policy of the choice, and the
  authorization of the wallet crate is bound to the digest of what it read.

## Known limits

- Nothing is stored: `load_kept` refuses. The wallets made on the device are not in this
  build, nor `showaddr`, `verify_address`, `set_mnemonic`, `backup`, Liquid
  (`addasset`, `dumpassets`) and taproot.
- A source of entropy is given to the wallet (`Entropy`), or a new key and `getrandom`
  are refused. The firmware has none yet: on the board a key is recovered from words.
- The two pages of the transaction are in the model's variables `page lines` and
  `page2 lines`; the simulator's view and the renderer of the board do not draw them yet.
- On the board, the firmware with the wallet links only with the small tables of
  `specte-wallet` (`wallet-low-memory`): see `rust/board/README.md`.
