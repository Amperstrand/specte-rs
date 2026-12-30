# specte-crypto

The wallet of the device behind the model's `Crypto` seam (`specte-model`), on
`specte-wallet`: what the recorded answers of the spec stood in for, done for real.

One BIP-39 key, loaded from words (typed, recovered or imported from the host) or made
from an entropy source. With it comes the wallet
the legacy makes on its first start, `Default` (`wpkh` at `m/84h/<coin>/0h`), and the
wallets the host adds. The host's commands over it: `fingerprint`, `xpub`, `getrandom`,
`listwallets`, `signmessage` (the format Electrum wallets check), `slip77` (the master
blinding key of SLIP-77 as a WIF), and `sign`: the review of the PSBT with the two pages
of the legacy `TransactionScreen`, then the signature after the confirmation.

Every command the legacy answers with a line, it answers with the line of the legacy; what
it refuses it refuses with `error: ` and the message of the legacy's exception, as the
USB host of the legacy answers it (the class of the exception is the title of the alert
the device shows when its own menu fails; it is not on the wire).

The crate builds without an operating system. The firmware links it behind the feature
`wallet` of `specte-board`, and the loopback example has it by default (`--wallet=recorded`
puts the recorded answers back behind the seam; #292).

## What is verified, and against what

| Part | Reference | Result |
| --- | --- | --- |
| `fingerprint`, `xpub`, `listwallets` | the recorded examples of `rust/model/spec.json` | pass, exact |
| `sign` | the recorded PSBT of the example of the spec, with the signature of the legacy signer; the bytes the legacy simulator at `fa39eb7` answered for the thirteen signed transactions of the proof of 2026-12-10 (`docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json`) | pass: the thirteen answers byte for byte (#182), and for the example the same signature on the input. The PSBT answered has the maps the oracle answers with (`psbt::strip_for_response`); the recorded example holds the signature alone, without the witness utxo the oracle keeps |
| `signmessage` | the message hash against Python `hashlib` (six messages, with the CompactSize of 252, 253 and 512 bytes), the signature recovered to the key the screen names; the request read as `apps/signmessage` reads it, on its MicroPython interpreter built for a host for the decoding of the message | pass |
| `slip77` | the two HMACs of SLIP-0077 against the vector of the standard (the one `test_liquid.py` of embit checks) and against Python `hmac` for the seed of the test mnemonic; the WIFs against `base58check` in Python | pass, exact |
| `xpub`, `getrandom` | the account key of the test mnemonic with the version bytes of mainnet, encoded in Python; the lines of `getrandom.py` and `xpubs.py` of the legacy | pass, exact |
| The fee in percent | `%.2f` of MicroPython, on the interpreter of the legacy built for a host (`ports/unix`), on 27,698 pairs of a fee and an amount | pass, exact (Python on a host rounds an exact half another way: 3.125 is 3.13 on the device) |
| The lines of refusal | `hosts/usb.py` and `specter.py` of the legacy (`error: %s` with `str(e)` of the exception), the messages of its apps | pass, exact, in `tests/recorded.rs` and the unit tests (the tests of the model use the same lines) |
| Every story of the spec, twice | `tests/stories.rs`: the 120 stories replayed with the recorded answers and with the real wallet, step by step | the same state, buttons and texts on every screen, except where the recorded answers have a placeholder of the spec and the real wallet says what it read: the transaction screen, and the prompt of a message signature (the message); the same 19 answers of the host; the one signed PSBT carries the recorded signature; the one message signature stands in for the placeholder of the spec |
| The Robot suites of the legacy, against the Rust simulator with the real wallet | `SPECTER_WALLET=real` and the feature `wallet` of `specte-sim` (the crate is deleted since, D16) | 61 of 61 pass (by hand, 2026-12-08; the default build of the simulator answers the recorded values) |
| The console of the device | `cargo host-run -p specte-device --example loopback -- regtest --wallet=real`: PIN, recovery from the words, then the six commands of the host | by hand: `73c5da0a`, the `tpub` of the example, `["Default"]`, the signed PSBT, the message signature, the WIF |

`cargo test -p specte-crypto` on 2026-12-08: 30 unit tests, 16 in `tests/recorded.rs`, 1 in
`tests/stories.rs`, 0 failed (run again after the lock of the way to the export). `tests/recorded.rs` also covers what the legacy decides
without an example in the spec: an input of no wallet, two wallets of one device (alone,
overlapping, and one asked before the other), a wallet the device cannot sign for, change
on the second branch, an output that carries data, a fee of nothing, a fingerprint of
zeroes (Blue Wallet), the order of the title, a PSBT signed already, what is refused, and
that nothing stale is signed (a request refused after one accepted, a wallet renamed,
added or removed, the key unloaded). The unit tests check the formats against Python: an
address as `format_addr` groups it, a request as MicroPython prints its bytes.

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
- **The signature is for what the user confirmed.** The review names the transaction by
  the digest of the bytes that will be signed (`Review::digest`); the model asks for the
  signature with the digest the user confirmed at the review (`Crypto::sign`), and the
  wallet signs only where it holds that transaction (#144). Without a confirmation (none
  was given, the screen did not show the lines of the review, or it showed no row of its
  page), or for another transaction, it answers `error: unconfirmed: ...` and keeps what it
  read.
- **Who spends what.** An input is a wallet's when that wallet places it, the way the
  legacy `fill_scope` decides: a derivation of the input follows one of its keys and the
  script spent is the one derived there. The wallets that placed an input before are
  asked first, as the legacy does; otherwise the first wallet of the device that places it
  counts, so two wallets that share keys do not count an input twice. The title lists who
  spends in the order of the inputs. An address on a page is in groups of six characters,
  four groups to a line under a label and three without one, as the legacy's `format_addr`
  groups it.
- **A wallet the device cannot sign for** (keys of another seed, under any fingerprint) is
  shown with its inputs, named `(watch-only)` on the second page as the legacy names it,
  and signs nothing. A wallet that cannot sign what the review accepted adds nothing: the
  signatures of the others are counted, and without any the request fails with the line
  of the legacy when it signed nothing (`We didn't add any signatures!`). The legacy
  signs what it can, too; it comes to that line only when none of its keys is in the
  transaction, since it signs its keys wherever they are, outside its wallets too. Here a
  transaction none of whose inputs the device can sign is shown like any other, and the
  signature fails with that line.
- **A fingerprint of zeroes** (Blue Wallet) is replaced by the fingerprint of the device
  where the key is the device's at that derivation, in the inputs and in the outputs, as
  the legacy's `fill_zero_fingerprint` does. What the device filled is what the user reads
  and what is signed.
- **The answer of a `sign` has the maps of the legacy's answer** (#182). The legacy answers
  the signed PSBT without the non-witness utxo, without the derivations and without the maps
  of the outputs, and with the witness utxo, the sighash type, the scripts and the
  signatures; `psbt::strip_for_response` strips the signed PSBT to those maps before the
  answer. A PSBT of legacy inputs is answered with the signatures alone, as the legacy
  answers it: the host adds them to its own PSBT before it finalizes, as the legacy's client
  does. What stays different from the legacy's answers is in the ledger of
  `rust/wallet/README.md` (13).
- **A PSBT signed already** is shown like any other and answered as it came: the legacy
  asks whether to go on, and the model asks for it.
- **Base64 is strict beyond whitespace.** The legacy's decoder skips every character
  outside the alphabet, so a line like `base64:*` would sign an empty message; here
  whitespace is dropped and anything else that is not the alphabet is refused
  (`Invalid message encoding!`, `Invalid PSBT magic!` for the request of a signature).
- **The network is fixed for a session.** It is the model's variable, and nothing in the
  navigation port changes it: the wallets of the device are of that network, and a request
  that names no network, or one the device does not know, is read on the network of the
  device. The legacy keeps its wallets per network and per key; a switch of network is
  not of this port yet. The name of the network in a line is the one embit gives it
  (`Mainnet`, `Testnet`).
- **The message is shown before it is signed.** The prompt of a message signature shows
  the path of the key as the legacy writes it (`m/84h/1h/0h/0/0`) and the message: its
  bytes decoded as text between two rules, or `Hex message:` with their hex when they
  are not UTF-8 (the MicroPython of the device checks no other encoding than UTF-8,
  whatever the name it is given; its check is the loose `utf8_check`, so an overlong
  form, a surrogate or a code point above U+10FFFF is text there, and hex here: a
  divergence recorded as an open decision, `DIV.message-not-strict-utf8` in
  `port/ledger.json`). The wallet reads the request before the screen opens; a request it
  cannot read gets no
  screen. The device needs no key to show a request that
  names its path with `m`, as the legacy does; a path behind a fingerprint on a device
  without a key is refused with `Device is locked` (the legacy cannot be asked anything
  then). The screen is the template of the spec, and its message is the text the wallet
  gives, whole (`message::show`): a message that is text stands under `Message:`, between
  two rules of thirty-four underscores (src/apps/signmessage/signmessage.py:62-65); one
  that is not is `Hex message:` with its hex, which replaces the whole text as in the
  legacy (:68). The message of the template is `{{message}}` alone: the model sets it to
  what the wallet gives, and the template adds nothing to it.
- **A request no app knows** is refused with the line of the legacy's `HostError`, which
  shows, as MicroPython prints bytes (`b'...'`; between double quotes when it has a single
  quote and no double one), what is left of the request after the door of the mnemonic of
  the legacy read its first 240 bytes (`stream.read(240)`, `stream.read(100)`,
  src/specter.py:653 and :707): nothing, `b''`, for a request of 240 bytes or fewer, and
  at most the hundred bytes that follow them otherwise (#176; the port printed the first
  hundred bytes until 2026-12-19). The model has a line of its own for it (`no_app_knows`),
  for a request that is neither a command nor words that make a key; the wallet's line
  stands for what reaches the wallet directly.
- **`xpub`** asks for the key before it reads the path, as the legacy does; the path is
  the request stripped of the whitespace of ASCII, as `bytes.strip()` strips it (a
  vertical tab and a form feed included, a space of UTF-8 not).
- **`listwallets`** quotes the names as `json.dumps` of Python on a host does
  (`json_string` of the model, which the harness of the spec agrees with). The
  `json.dumps` of MicroPython writes characters outside ASCII and control characters as
  they are: the same JSON value, another line, for a name with such a character.
- **A locked device answers nothing.** `lock` is the lock of the legacy's keystore, a
  flag: the key stays loaded (this build has no storage to keep it in) and every request
  of the host, every screen of a wallet and every signature is refused with `Device is
  locked`, the line of the legacy's xpubs app (its own USB host is disabled meanwhile and
  answers nothing at all): `listwallets` and `getrandom` included. The model asks
  `is_locked` where every request of the host begins, before it opens a screen or answers
  by itself (the words of an import or of a backup, a label, the list of the wallets): the
  line is the answer to every request while the lock lasts, no screen opens, and no
  request replaces the key of a locked device. `unlock` is the PIN entered again; a
  transaction read for the signature before the lock is not signed after it. The way to
  the export locks the key before it asks for the PIN, as the keystore of the legacy does
  (`show_mnemonic`); the legacy keeps its host on there and serves what needs no key (a
  label, the list of the wallets), and its wallets app checks no lock before it signs
  (`process_host_command`, `sign_psbt`, src/apps/wallets/manager.py:206-294: the only
  `is_locked` checks of its apps are src/apps/xpubs/xpubs.py:258 and
  src/apps/blindingkeys/app.py:39): the port refuses every request until the PIN.
- **The device is closed to its host until the PIN is set or entered.** That gate is in the
  model (`host_closed`, `rust/model/src/lib.rs`), not in the wallet, so it holds for the
  wallet of the recorded answers too, which has no key and locks nothing by itself: from
  the start of the device until the PIN is set or entered, from "Lock device" until the
  PIN is entered again, on the way to the export of the key, on the way to another smartcard
  (the keystore of a card locks itself before it asks for the PIN,
  src/keystore/memorycard.py:415-417), and from a wipe as at its first start (the legacy
  reboots there). Meanwhile every request answers `Device is
  locked`, no screen opens and the wallet is asked nothing. Before that gate the model
  asked the wallet only, and a request opened its screen over the PIN pad of the boot
  (the issue #143). Every command in every place of a session is replayed in
  `rust/model/tests/session_authz.rs` and `rust/crypto/tests/session_authz.rs`, and the
  table of the answers is generated by the latter:
  `docs/research/experiments/2026-12-10-host-session-matrix/rust-model.md`. `unload`, and
  a key that is loaded, end the lock of the wallet.
- **The name of a wallet the host adds** is what `Wallet.parse` of the device makes of the
  payload (src/apps/wallets/wallet.py:298-306): everything before the last `&`, so that a
  name may hold one, and `Untitled` without one (#470). Two divergences, the port's own:
  the blanks at the ends of a name are not part of it (the device strips the payload and
  not the name, and keeps the ones at its end), and a name that is empty is no name,
  `Untitled` (the device lists a wallet of an empty name).
- **An exception the legacy does not know** (its host answers `error: Unknown error`):
  the wallet answers the same for what cannot happen unless the request is malformed in a
  way the legacy does not check either: a path of `signmessage` that does not parse, a
  fingerprint that is not eight bytes of hex, a redeem script of `showaddr` that is not
  hex, an index of `verify_address` that is not a number. The two words alone, as the
  device sends them (src/hosts/usb.py:176-178): the simulator of the legacy answers the
  message of the exception after them (`usb.py:174-175`), where the stories were recorded,
  and so did the port for the last two (#479).
- **The key accessors are public.** `Loaded::derive` and `Loaded::blinding` are how the
  recorded tests read the key (the loopback only hands the wallet its entropy); the
  device's own flow derives nothing outside a wallet's descriptor. The blinding key is a
  copy that wipes itself (`Zeroizing`), and so is the seed in the mnemonic.
- **One secp256k1 context for the session.** `RealCrypto` makes its context when it is
  made, and every call of the session takes that one: the forms with a context of
  `specte-wallet` (`derive_with`, `parse_wallet_with`, `export_with`,
  `derive_mnemonic_with`, ...), `Loaded::{load_with, derive_with}`, and the review and
  the signature (`sign::review`, `sign::sign`). Before, a call built a context of its own
  and let it go at its return, in three kinds (signing, verification, both), each a copy
  of the code of the library in the flash. The context holds no key material, so it is
  not wiped when the key is: it is one block of the heap, for as long as the wallet, and
  made before any key is.
  The forms without a context (`Loaded::load`, the wrappers of `specte-wallet`) build
  one per call; the hosts and the tests use them.

## Known limits

- Nothing is stored: `load_kept` refuses. A key at rest on the flash comes to the wallet as
  words from the keystore of the model (`Model::wallet_before`, `load_mnemonic`, since
  `4d4371f`), never from a storage of the wallet's own. The wallets made on the device are not in this
  build, nor `set_mnemonic`, Liquid (`addasset`, `dumpassets`) and taproot.
- A mnemonic reaches the device from the host as words: those of the legacy's backup
  request, or the first line of a text as its import reads it. The other forms its import
  knows (a digital mnemonic of 48 to 96 digits, 16 to 32 raw bytes) are not in this build,
  and are refused as a request no app knows. The words are read as the device reads them
  (D21, 2026-12-18; `specte_wallet::mnemonic`): judged as written, split on one space, as
  its `bip39.mnemonic_is_valid` does, and made a key of once the blanks of ASCII at their
  ends are taken off, as its `set_mnemonic` does (`src/keystore/ram.py:62`). Until that
  day the port read a key of words between any blanks (`DIV.mnemonic-spaces`, closed; the
  record is `docs/research/experiments/2026-12-18-invalid-mnemonics/alignment.md`).
- The hosts of the legacy are off from the boot until the PIN is set or entered
  (`Host.enabled` of `src/hosts/core.py`; the main menu calls `enable()` for its USB host,
  src/specter.py:334-338). The port is closed to its host for as long, by the model
  ("The device is closed to its host until the PIN is set or entered"). Two differences
  stay, and each is a decision for the owner: the port serves USB in the init menu, where
  the PIN is entered and no key is loaded (the legacy enables its QR and SD hosts there
  only, src/specter.py:243-247), and a closed device answers the line of a locked device
  where the legacy answers nothing at all: the issue #149.
- A source of entropy is given to the wallet (`Entropy`), or a new key and `getrandom`
  are refused. The firmware gives it the generator of the chip
  (`rust/board/firmware/src/entropy.rs`; the README of the board, "Random numbers"), and
  the loopback and the window read `/dev/urandom` on the host.
- **The transaction is shown whole, and read to its end by a slide.** The two pages are
  cut into rows of the width of the page by the model (`page lines` and `page2 lines`,
  `rust/model/src/page.rs`); the renderer draws a
  window of whole rows with a thumb that says where the window is; on the board a slide of
  the finger moves the window, a row for a row (`Session::touch`, `Slide`; #144). The
  switch shows the second page (the inputs in detail, the outputs with their addresses,
  the fee, the version and the locktime), and the warnings of the legacy on inputs of
  several wallets and on unknown inputs are on both pages. The title names at most four
  wallets and counts the rest (`... and 2 more wallets`): a title of many wallets would
  push the rows of the page off the screen, and every input is on the second page with its
  wallet. The pictures are in `docs/research/experiments/2026-12-10-tx-review/`.
- **What the review does not do yet.** The slide moves by whole rows, with no animation
  (unit 11). It was read from pixels on the host and not yet tried on the board's own
  panel: until it is, the firmware wallet is not for funds that matter. The loopback
  takes the `slide` command (`Session::slide`): the journey `slide`
  of `tools/journey.py` reads a review of 101 rows to its last line on the loopback
  (`docs/research/experiments/2026-12-12-review-slide/`), and no story uses it. The warning of the legacy on an index too far from the largest one
  a wallet used is not ported (the device keeps no count of the indices). `Confirm` is
  there at every position of a page, as in the legacy.
- A PSBT in Legacy BC-UR (`UR:BYTES/<code>`, `UR:BYTES/<digest>/<code>`) is decoded as the
  wallets app of the legacy decodes it over USB (`SIGN_BCUR`,
  src/apps/wallets/manager.py:226-248), the digest skipped as the legacy skips it and never
  checked; a code its decoder refuses is `Unknown error` (src/hosts/usb.py:173-178).
- `sign UR:BYTES/<code>`, a code under the command word, is decoded and signed too, where
  the legacy answers `Invalid PSBT magic!`: the word makes it a PSBT of the raw or the
  base64 form (`parse_stream`, src/apps/wallets/manager.py:157-158, :209-216).
- A PSBT the wallet crate cannot decode is refused with `Invalid PSBT:` and a line of
  its own; the legacy carries the text of embit's error there, or answers `Unknown error`.
  A descriptor the wallet crate cannot parse is refused with `Can't parse descriptor`
  without the text of embit's error, which the legacy adds. A descriptor outside the
  first slice of the wallet crate (taproot, a policy that is no multisig, Liquid) is
  refused with `not in this build`, the words of its scope (D14), where the device adds
  the taproot wallet (#471).
- On the board, the firmware with the wallet links only with the small tables of
  `specte-wallet` (the feature `wallet` of `specte-board`): see `rust/board/README.md`.
- A signature that fails after the confirmation (a wallet that cannot sign, a sighash
  choice that leaves every input unsigned) is an `error:` line to the host without an
  alert on the screen. The legacy shows an alert with the title of the error's class; the
  spec has no alert with a message of its own, so the model returns to the screen the
  request came from. The recording of that alert is a follow-up for the owner. Not where the
  session with the smartcard is gone (a card taken while the transaction was on screen): the
  host has what the card said (`error: card is not present`), and the panel shows the `error`
  state the card hosts use, `Smartcard error: Nothing was signed (card is not present). Put the
  card back and enter its PIN.` (`hostlines::card_session_lost`); the legacy has no Satochip.
- The device flow sets no fee limit: its policy takes every input of another wallet
  (`allow_foreign_inputs`), and no limit of fee by policy is in this build. Limits of fee
  are the owner's decision (D5 of the decisions file; D6 is the refusal of taproot).
