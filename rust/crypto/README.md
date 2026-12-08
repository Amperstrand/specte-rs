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
| `slip77` | the two HMACs of SLIP-0077 against the vector of the standard (the one `test_liquid.py` of embit checks) and against Python `hmac` for the seed of the test mnemonic; the WIFs against `base58check` in Python | pass, exact |
| `xpub`, `getrandom` | the account key of the test mnemonic with the version bytes of mainnet, encoded in Python; the lines of `getrandom.py` and `xpubs.py` of the legacy | pass, exact |
| Every story of the spec, twice | `tests/stories.rs`: the 120 stories replayed with the recorded answers and with the real wallet, step by step | the same state, buttons and texts on every screen (the transaction screen says what was read where the recorded answers have a placeholder), the same 19 answers of the host; the one signed PSBT carries the recorded signature; the one message signature stands in for the placeholder of the spec |
| The Robot suites of the legacy, against the Rust simulator with the real wallet | `SPECTER_WALLET=real` and the feature `wallet` of `specte-sim` | 61 of 61 pass (by hand, 2026-12-08; the default build of the simulator answers the recorded values) |
| The console of the device | `cargo host-run -p specte-device --example loopback -- regtest --wallet=real`: PIN, recovery from the words, then the six commands of the host | by hand: `73c5da0a`, the `tpub` of the example, `["Default"]`, the signed PSBT, the message signature, the WIF |

`cargo test -p specte-crypto` on 2026-12-08: 22 unit tests, 14 in `tests/recorded.rs`, 1 in
`tests/stories.rs`, 0 failed. `tests/recorded.rs` also covers what the legacy decides
without an example in the spec: an input of no wallet, two wallets of one device (alone
and overlapping), a wallet the device cannot sign for, change on the second branch, an
output that carries data, a fee of nothing, a fingerprint of zeroes (Blue Wallet), the
order of the title, a PSBT signed already, what is refused, and that nothing stale is
signed (a request refused after one accepted, a wallet renamed, added or removed, the key
unloaded).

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
  authorization of the wallet crate is bound to the digest of what it read. The wallets
  are held as the descriptors they were read as, not by name, and what was read does not
  outlive a change of the wallets, of the key or of the request.
- **Who spends what.** An input is a wallet's when that wallet places it, the way the
  legacy `fill_scope` decides: a derivation of the input follows one of its keys and the
  script spent is the one derived there. The first wallet of the device that places it
  counts, so two wallets that share keys do not count an input twice. The title lists who
  spends in the order of the inputs.
- **A wallet the device cannot sign for** (keys of another seed, under any fingerprint) is
  shown with its inputs, named `(watch-only)` on the second page as the legacy names it,
  and signs nothing. A wallet that cannot sign what the review accepted adds nothing: the
  signatures of the others are counted, and without any the request fails with the line
  of the legacy (`We didn't add any signatures!`). The legacy signs what it can, too.
- **A fingerprint of zeroes** (Blue Wallet) is replaced by the fingerprint of the device
  where the key is the device's at that derivation, in the inputs and in the outputs, as
  the legacy's `fill_zero_fingerprint` does. What the device filled is what the user reads
  and what is signed.
- **A PSBT signed already** is shown like any other and answered as it came: the legacy
  asks whether to go on, and the model asks for it.
- **Base64 is strict beyond whitespace.** The legacy's decoder skips every character
  outside the alphabet, so a line like `base64:*` would sign an empty message; here
  whitespace is dropped and anything else that is not the alphabet is refused
  (`Invalid message encoding!`, `Invalid PSBT magic!` for the request of a signature).
- **The network is fixed for a session.** It is the model's variable, and nothing in the
  navigation port changes it: the wallets of the device are of that network, and a
  request that names another network is read on the network of the device. The legacy
  keeps its wallets per network and per key; a switch of network is not of this port yet.
- **The key accessors are public.** `Loaded::derive` and `Loaded::blinding` are what the
  loopback and the recorded tests read the key through; the device's own flow derives
  nothing outside a wallet's descriptor. The blinding key is a copy that wipes itself
  (`Zeroizing`), and so is the seed in the mnemonic.

## Known limits

- Nothing is stored: `load_kept` refuses. The wallets made on the device are not in this
  build, nor `showaddr`, `verify_address`, `set_mnemonic`, `backup`, Liquid
  (`addasset`, `dumpassets`) and taproot.
- A source of entropy is given to the wallet (`Entropy`), or a new key and `getrandom`
  are refused. The firmware has none yet: on the board a key is recovered from words.
- The two pages of the transaction are in the model's variables `page lines` and
  `page2 lines`; the simulator's view and the renderer of the board do not draw them yet.
- On the board, the firmware with the wallet links only with the small tables of
  `specte-wallet` (the feature `wallet` of `specte-board`): see `rust/board/README.md`.
- A signature that fails after the confirmation (a wallet that cannot sign, a sighash
  choice that leaves every input unsigned) is an `error:` line to the host without an
  alert on the screen. The legacy shows an alert with the title of the error's class; the
  spec has no alert with a message of its own, so the model returns to the menu. The
  recording of that alert is a follow-up for the owner.
- The `page lines` of the transaction are drawn by no renderer yet (above), and the fee
  limits of the device flow (`allow_foreign_inputs`, limits by policy) are the owner's
  decision (D5, D6 of the decisions file).
