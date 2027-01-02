# The two wallets live: what Krux and SeedSigner showed the oracles (2027-01-02)

A comparative study of the **observed behaviour** of two upstream wallets, written from the
evidence only. The evidence is `docs/research/experiments/2026-01-02-live-oracles/` (its README
says what was run, where, when and how it was verified); the tools are
`tools/wallets/oracles/` (`README.md` there). Nothing here was taken from a page: every text in
inverted commas is a screen's own text as the oracle read it from the live object, every number
was read on 2027-01-02 (08:22Z to 08:41Z, x280) from a `graph.json`, a `summary.json` or a
`crosscheck.*` of a batch on the HP job host, and every row names the state it was read at (the
first eight signs of the state's id, which is a digest of its key: the same in every batch).
Krux is selfcustody/krux `v26.11.0` (`659df8d`) on the Amigo; SeedSigner is SeedSigner/SeedSigner
`cffdf248`; the network is regtest; the key is the lab's public test mnemonic, fingerprint
`73c5da0a`, and the other phrase of the frames is `244c267a`.

**What this is not.** Not a verdict on either wallet, not a proof that a screen cannot show
anything else, and not a test of the Rust port. It is what two deterministic recordings of the
same journey agree the upstream showed, for the journeys a bounded walk tried.

## 1. The method, in ten lines

1. An **oracle** is the real upstream application at its pin, run headlessly as a process that
   speaks the console of `specte-device`'s loopback: the same lines that drive the Rust device.
2. A **state** is what the device shows when it waits for an input — read from the live objects
   (the page's frame, its title, its texts, its rows), keyed on
   `(screen, title, note, message, controls, popup)`.
3. The **explorer** walks the oracle by its shortest journeys: to try what a state offers, it
   boots the oracle, replays the journey to the state and sends one more input.
4. A **setup** is the root of a walk: the inputs run before every journey (`krux:sign` is the
   open PSBT scan with the key loaded; `seedsigner:key` is Finalize Seed with the key entered).
5. Every shortest journey is **recorded twice**: a state counts as verified when the two
   recordings agree at every step; otherwise the edge is drift.
6. The walk is bounded: a depth, a budget in seconds, a cap in states — the summary of each
   setup says which bound stopped it.
7. A journey tries what a state offers, so an open scan only ever got a way out: the explorer
   offers no QR code by itself.
8. **Hypothesis frames** mend that: at every open scan, up to six prepared texts of a QR code,
   each a named question — a valid PSBT for the key, one of another key, garbage, a truncated
   one, a high fee, one without its input's UTXO, a wallet policy, SeedQRs, phrases, a message.
9. A **cross-check** reads every state a walk reached against the static catalogue of the
   upstream that leg 1 made (#829, `wb08/01-catalogue`): exercised, named or unreached.
10. Four batches ran in a disposable VM of the HP job host, eight oracles at once, no network,
    everything in one bundle: the first found the oracle's defects, the next three are clean.

## 2. The four batches

| batch | 2027-01-02, the VM's own clock (UTC) | tools at (`wb08/02-run`) | wallets and setups | states / verified / drift | screens |
|---|---|---|---|---|---|
| run-1 | 02:10:12Z → 02:28:05Z | `0857cd7` | Krux: login, home, disclaimer; depth 10 | 478 / 474 / 14 | 56, 132, 51 |
| run-2 | 04:43:06Z → 05:44:29Z | `3eadc14` | Krux: login, home, disclaimer; SeedSigner: home, key; depth 6 and 9 | 2,847 / 2,847 / 0 | 56, 118, 48; 28, 79 |
| run-3 | 06:46:58Z → 07:52:22Z | `84f3fc9` | hypotheses on: Krux home (depth 6); SeedSigner sign, home, key (6–8) | 3,095 / 3,095 / 0 | 140; 60, 68, 87 |
| run-4 | 08:11:33Z → 08:13:29Z | `3980658` | hypotheses on: Krux sign (depth 5) | 86 / 86 / 0 | 40 |

Batch 1 is quoted below only through its cross-check: its oracle emptied a storage that
parallel oracles shared, did not read back the settings it wrote, and could send a replay's first
input before the first screen; its 14 drift edges are those defects (the evidence README, §3).
Batches 2 to 4 are the record. A *screen* is a state symbol with its title, once; the counts of
batch 1 and 2 were computed here by the explorer's own definition, the others are the summaries'.

## 3. The same question to both wallets

The frames below were offered at the **transaction scan** of each wallet — for Krux the root of
`krux:sign` (`ed5bfdfa`, `Home.load_psbt/QRCodeCapture.qr_capture_loop`: Sign › PSBT › Load from
camera, with the key loaded); for SeedSigner the root of `seedsigner-sign` (`2516e9a1`,
`ScanPSBTView`, `Scan Transaction`) — and, with the same answers, at the `Scan transaction` the
`seedsigner:key` walk reached. Both wallets got the same six frames, in the same order. The
column "then" is what followed for the journey the explorer kept (rules 1 and 2 of §6).

| frame | Krux showed | SeedSigner showed |
|---|---|---|
| **F1-wpkh**: a valid PSBT spending the key's input (100,000 sats) to 99,000, fee 1,000 | the review, `25170049` `Home._display_transaction_for_review`: `Inputs (1): ₿ 0.00 100 000` · `Spend (1): ₿ 0.00 099 000` · `Fee: ₿ 0.00 001 000` · `(1.1%) ~9.1 sat/vB`. Then any button: `1. Spend:` the address in words groups, `₿ 0.00 099 000` (`2c9ca452`); any button: `4906642b` `Home._sign_menu` with `Review Again`, `Sign to QR code`, `< Back`; `Sign to QR code`: `154a5a90` `Page.display_qr_codes` `Part 2 / 2`, a two-part code (`Part 1 / 2` is `e240626f`); `PRESS`: the prompt `Done?` (`8106cf86`) | `16015a28` `PSBTOverviewView` **`Review Transaction`**: `99,000` · `tSats` · `1 input` · `bcrt1ql3x6...` · `fee`, one row `Review details`. Then `0a37e2c6` `PSBTWarningView` `Caution` **`Full Spend!`** — `This transaction spends its entire input value. No change is coming back to your wallet.`; `Continue`: `cf0bc331` `Transaction Math`; `Review recipients`: `e5e9711d` `Will Send`; `Next`: `d881b496` `PSBTFinalizeView` **`Sign Transaction`** — `Click to approve this transaction`; `Approve transaction`: `fc8468f1` `PSBTSignedQRDisplayView` |
| **F2-other**: a PSBT of another key, paying the loaded key | **the same review, `25170049`, the same texts, no warning that no input is the wallet's.** The frame parses: in the job's own check (the upstream's `PSBTSigner` on the frame, `hypotheses.checks` of the graph) it `sign`s to `ValueError('cannot sign')` — and that error page was not reached live on the HP: the journey kept for `25170049` is F1-wpkh's (rule 2) | `3b269931` `PSBTSelectSeedView` **`Select Signer`**, the rows `73c5da0a (?)`, `Scan a seed`, `Enter 12-word seed`, `Enter 24-word seed` — the `(?)` on the seed. Choosing it: `70a6d338` `PSBTSeedCannotSignView` **`Seed Can't Sign`** — `None of the inputs in this transaction are controlled by this seed.`; `Select a different seed` returns to `Select Signer`. `Scan a seed` › the other phrase's SeedQR › `Done`: `c39d6862` `Review Transaction` `99,000` · … · `bcrt1q6rz2...` · `fee` |
| **F3-garbage**; **F5-truncated** | `9c9a476e` `Menu._clicked_item`: **`Error: ValueError('invalid PSBT')`** | `f1317395` `ScanInvalidQRTypeView` `Error`: **`Unknown QR Type`** — `QRCode is invalid or is a data format not yet supported.`; `Back to Main Menu` |
| **F4-highfee**: the same with a fee of 30,000 sats | `44f8827f` `Home._fees_psbt_warn/Page.prompt`: **`Warning: High fees!`** · `42.9% of the amount.` · `Proceed?`, rows `No`, `Yes`. `No`: `701a2a1e` `Home.sign` (`PSBT`, `Message`, `< Back`). `Yes`: `b591d773` the review — `Spend (1): ₿ 0.00 070 000` · `Fee: ₿ 0.00 030 000` · `(42.9%) ~272.7 sat/vB`; then the same road as F1-wpkh | `6484e8d5` **`Review Transaction`**: `70,000` · `tSats` · `1 input` · `bcrt1ql3x6...` · **`fee (!)`**. `Review details`: `72a1aec2` `PSBTWarningView.DireWarningScreen` `Caution` **`High Fee!`** — `This transaction has a fee higher than 25% of the total output value (excluding change).`; `Continue`: `Full Spend!` (`0a37e2c6`), then the states the F1-wpkh journey expanded |
| **F4-no-utxo**: a PSBT whose input has no UTXO | `8cbdf4d7` `Menu._clicked_item`: **`Error: ValueError('Invalid PSBT: missing non_witness_utxo on a legacy input')`** | `a5c8098d` `PSBTMissingInputUtxoView` **`Transaction Problem`** — `This transaction is missing required data for one of its inputs.`; `Discard transaction` |

Read together:

- **A foreign key's PSBT.** SeedSigner names the problem before any review and marks the seed
  `73c5da0a (?)`. Krux shows the review, with the same amounts and no distinguishing text; it
  refuses at signing (`cannot sign`, its own check), which no live journey on the HP followed.
- **A high fee.** Krux asks first, with the figure: `Warning: High fees!` `42.9% of the amount.`
  `Proceed?`. SeedSigner marks the fee row `fee (!)` on the overview and, one step later, a
  `Caution` that states its rule (`higher than 25% of the total output value (excluding change)`);
  the fee's amount and percent are on its `Transaction Math`, whose texts the oracle's snapshot
  does not carry (they are drawn in components).
- **A full spend.** SeedSigner warns `Full Spend!` on a transaction with no change. Krux's review
  for the same transaction has no such line among its texts.
- **A broken PSBT.** Krux shows the parser's own exception (`ValueError('invalid PSBT')`, and the
  UTXO's absence as a `ValueError` too). SeedSigner names the user's problem (`Unknown QR Type`,
  `Transaction Problem`) in words, with one way out.
- **The address.** Krux's review shows the destination as `tb1q l3x6 yh89 …` in groups of four,
  over pages; SeedSigner's overview shows `bcrt1ql3x6...`, cut with `...`. (Krux maps `regtest`
  to its `test` network, `tb1`; SeedSigner keeps `bcrt1`.)
- **Approval.** Krux signs on `Sign to QR code` from a menu that also offers `Review Again`.
  SeedSigner asks `Click to approve this transaction` after `Transaction Math` and the recipients.

### The wrong QR code at a scan

SeedSigner tells which format it wanted and which it got; Krux's one scan page comes back to the
menu. All from `seedsigner-sign` unless said; the rows are the frame at the scan that was open.

| frame | at SeedSigner's `Scan address QR` (`7be9e31a`) | at its `Scan descriptor` (`7dbc3304`) | at its Home `Scan a QR code` (`5ea4fb19`) | at its `Scan SeedQR` (`87aaed6c`) |
|---|---|---|---|---|
| F1-wpkh (a PSBT) | `6f377ffc` `ErrorView` **`Wrong QR Type`** — `Expected an address QR, received "psbt: base64" format` | `d00a36b3` `Wrong QR Type` — `Expected a wallet descriptor QR, received "psbt: base64" format` | `7365c9d1` `Select Signer` with `73c5da0a` (no `(?)`); the journey kept for it carried F4-highfee, and led to `6484e8d5` | `8e127fc3` `SeedFinalizeView` `Finalize Seed`, `73c5da0a` |
| F6-policy (a 2-of-2 of `73c5da0a` and `244c267a`) | `a9558aec` — `received "wallet: generic" format` | `4e914d92` `MultisigWalletDescriptorView` **`Descriptor Loaded`** — `Policy: 2 of 2` · `Signing Keys: 73c5da0a 244c267a`; `Address explorer` | `299a14db` the same texts (`seedsigner-home`); `OK` | — |
| F7-seedqr (the key's SeedQR) | `f2ae426e` — `received "seed: seedqr" format` | `d282849c` — `received "seed: seedqr" format` | `8e127fc3` `Finalize Seed`, `73c5da0a` | `8e127fc3` `Finalize Seed`, `73c5da0a`; `Done`, `BIP-39 Passphrase` |
| F8-signmessage | `a9a14535` — `received "sign message" format` | `74852445` — `received "sign message" format` | `5e235252` `OptionDisabledView` **`Option Disabled`** — `"Message signing" is currently disabled in Settings.`; `Update setting`, `Back to Main Menu` | — |

With the other phrase (`-other` frames, fingerprint `244c267a`) the SeedQR scan and the seed
entry give `628fd7d5` `Finalize Seed` `244c267a`; with no key loaded (`seedsigner-home`) a PSBT
at Home's scan gives `a28e418f` `Select Signer` with `Scan a seed`, `Enter 12-word seed`,
`Enter 24-word seed` and no seed row.

**Krux.** Its scans are one page whatever opened them (`QRCodeCapture.qr_capture_loop`, `Press
PAGE to toggle mode`), and the same six frames at the loader's scan (run-3, `krux-home`,
`MnemonicLoader.load_key_from_qr_code`, the state `ed5bfdfa` reached by `Esc`, `Yes`,
`QR Code`): the key's SeedQR or its words as text (`F7-seedqr`, `F9-words`) give `8a218d60`
`MnemonicEditor.edit` `BIP39 Mnemonic` · `⊚ 73c5da0a`, and the other phrase `a03c8fad`
`⊚ 244c267a` — both at the review of the words, the fingerprint shown with them; a PSBT or garbage
(`F1-wpkh`, `F3-garbage`) give `48d1a630`, the Load Mnemonic menu again (`QR Code`, `Words`,
`From Storage`, `Other Formats`, `< Back`), and the oracle's `error` field is empty: **no error
text is in the record.**

## 4. Coverage, in screens

A screen is a state symbol with its title, once; a keypad makes a state of every cursor position
(775 of the 1,001 states of `seedsigner-home` are its word-entry screen), so only screens say
what a walk saw. Per setup, the latest batch that ran it (the evidence README has all thirteen):

| wallet | setup | batch | depth reached / stopped by | states | screens | what the root is |
|---|---|---|---|---|---|---|
| Krux | login | run-2 | 6 / — | 234 | 56 * | the loader's menu: `QR Code`, `Words`, `From Storage`, `Other Formats`, `< Back` |
| Krux | home | run-3 | 6 / — | 891 | 140 | the review of the words, `BIP39 Mnemonic` `⊚ 73c5da0a` |
| Krux | disclaimer | run-2 | 6 / — | 168 | 48 * | `Disclaimer.show` |
| Krux | sign | run-4 | 5 / — | 86 | 40 | the open PSBT scan, the key loaded |
| SeedSigner | home | run-3 | 8 / max-states | 1,003 | 68 | `Home`: `Scan`, `Seeds`, `Tools`, `Settings` |
| SeedSigner | key | run-3 | 8 / budget | 750 | 87 | `Finalize Seed`, `73c5da0a` |
| SeedSigner | sign | run-3 | 6 / budget | 451 | 60 | `Scan Transaction`, the key loaded |

\* computed here for a summary that has no `screens`. A cap or a budget is the walk's, not the
wallet's: `seedsigner-home` stopped at its 1,001 states in batch 2 with 28 screens because its
word entry took 775 of them.

## 5. The catalogue cross-check (Krux, batch 1)

`tools/wallets/oracles/crosscheck.py` read the 238 distinct states the three Krux setups of
batch 1 reached (478 recordings, 474 verified) against the catalogue of #829 (`spec/catalogue/
krux.json` of `wb08/01-catalogue`, the pin `659df8d`). The record is
`docs/research/experiments/2026-01-02-live-oracles/run-1/crosscheck/`.

| kind | in the catalogue | exercised live | named | unreached |
|---|---|---|---|---|
| views | 40 | 29 | 0 | 11 |
| controls | 114 | 97 | 4 | 13 |
| capabilities | 114 | 97 | 4 | 13 |
| transitions | 105 | 31 | 0 | 74 |
| settings | 73 | 0 | 0 | 73 |
| security | 90 | 17 | 0 | 73 |

*Exercised* is reached live and verified; *named* is a row of a screen the walk reached without
the record being reached itself. Of the 238 states, 189 named a method or function of the
catalogue, 22 a nested function, 5 a view's exact name, 3 a class, 19 a base class's frame
(`Page.run`); none had no record.

**Live-only** — reached, and the catalogue does not read it: 2 page frames that are no symbol of
the catalogue (`SettingsPage.namespace.handler`, 20 states; `PubkeyView.public_key._pub_key_text`,
2), 63 rows offered that are no control of any view on the screen (42 of them the settings tree:
`Appearance`, `Default Wallet`, `Encryption`, `Factory Settings`, `Hardware`, `Language`,
`Persist`, `Security`, …, and the rows of `Other Formats`: `Binary Grid (manual)`, `OneKey KeyTag
(scan)`, `Tinyseed (scan)`), and 27 transitions the catalogue does not read (for example
`Addresses › Scan Address` → a scan, `Addresses › Change` → a scan, `MnemonicLoader › Decimal`).

**What that batch did not reach:** of the catalogue's 14 security records of the kind
`signing`, 1 was exercised (a frame of `Home`) and 13 were not (`crosscheck.json`, `records`),
and no PSBT review was reached: no journey offered a scan a code. The hypothesis frames of
batches 3 and 4 mended that (§3); those batches were not put through the cross-check.

## 6. The dead ends under the oracle, and its limits

**Two waits of Krux never end for the oracle** (every batch that reaches them: `timeout`, no
acknowledgement in 60 s): Settings › Hardware › `Touchscreen` (`click:Touchscreen` at
`Page.run/Menu.run_loop`), where the upstream's `DeviceTests.test_touch` waits for touches the
explorer never offers; and New Mnemonic › Via Camera › `Proceed?` › `Yes`
(`Login.new_key_from_snapshot/Page.prompt`), where `CameraEntropy.capture()` never completes on
the black frames of the simulator's camera. They are the oracle's device, not a finding.

**What the oracle does not model.** No card in the slot (Krux's `Load from SD card`, saving to the
card, SeedSigner's persistent settings); no hardware-wallet slot, printer, light, battery or
encoder on the Amigo; no PIN on either; no long press held, no swipe; SeedSigner has no touch
panel and Krux's `tap` was never offered, so no gesture was tried; the entropy tools that make a
seed (dice, camera, coin) were not driven; a 24-word phrase came in only as a code or as text (the
`-other` frames), never by the keyboard, and no locale but English was driven; for Krux the device
is the Amigo only.

**Time is frozen while an oracle waits.** No screensaver, no auto-shutdown, no notice that times
out was ever reached by itself; an animated code shows the part it stopped on.

**Five rules of reading.** (1) A state is one key: the two PSBTs of §3 that show one review are
one state, expanded once. (2) What follows a state is proven for the journey the explorer kept —
the shortest that reached it first. (3) A journey's `ended` is an ending the journey asked for
(a power-off, a restart, a reboot); the SeedSigner oracle ends its run on `Restart` and `Power
off`, where the Rust device stays on the screen (`tools/wallets/oracles/README.md`). (4) The
texts are what the pages drew, masked: a typed passphrase is `*` a letter. (5) Krux's amounts
group their digits with thin spaces and its oracle ran PyPI's embit 0.8.0 in batches 1 and 2,
the pin's vendored 0.8.1 from batch 3 (they differ only in signing, which batches 1 and 2 never
reached).

## 7. Open questions

1. **The signed PSBT is a state, not a text.** Both wallets reached their signed-code screen
   (`154a5a90` for Krux, `fc8468f1` for SeedSigner) and the journey was verified; nothing decoded
   the code, so "signed" is read from the state, not from a PSBT. The next step is a `proof`
   field read from the live object (the count of partial signatures, the txid).
2. **Krux after a foreign key's PSBT.** The refusal at signing (`cannot sign`) is the upstream's
   own check recorded in the job, not a screen on the HP: a setup whose root is the review, or a
   frame in the state key, would record the page.
3. **SeedSigner's `Transaction Math`.** The fee's amount and percent are drawn in components
   the snapshot does not carry; `message` carries the overview's lines only.
4. **Frames not offered.** At most six a scan, in a fixed order: F1-pkh and F4-unverified were
   never offered to a transaction scan; Krux's `krux:sign` got no wallet policy and no message.
5. **A state key with the amounts in it** would keep the two PSBTs of §3 apart for Krux, as the
   overview's lines do for SeedSigner since `b9d6bb5`.
6. **For #829, the catalogue** — the six questions the lane put on its issue: are nested
   functions records (`SettingsPage.namespace.handler`, 20 live states)? Are prompts and the
   settings menus controls, and may a setting carry a label? `Card.recognizes` never fires on
   Krux, whose labels are all of a view's — key a card by `oracle.symbol` instead? Transitions read
   as `stay` where a handler constructs a page or calls a function view, and lambda handlers give
   none: records? Should `run.py coverage` read a live evidence file (`--live`), and should the
   oracle record the page frame's instance class (`oracle.page_class`) so that `Page.run` names
   its page? And the cross-check's test into the gate's list.
7. **SeedSigner and the later batches against the catalogue:** `crosscheck.py` was run for Krux
   and batch 1 only.
8. **Specter-DIY** has no live oracle here; its legacy simulator stays with the gate's image
   (amperstrand-ops #822, #838).
