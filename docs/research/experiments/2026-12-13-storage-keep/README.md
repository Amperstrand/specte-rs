# 2026-12-13: the wallets the host brings and the name of the device are kept on the card (#338, step (a))

Branch `model/storage-keep`, commits `4bacaeb` and `5ae2bea`, from `origin/main` `5b336b4`;
`fcfcf32` (#339) was merged in before the pull request (`87f1f92`). The lane's session wrote
this record; every number below is from a file in this folder or from a command named here.
The journeys, the card read by the DOS tools and the test suites were taken again on the
merged build; the mutants and the sizes of the firmware were measured before the merge, on
`5ae2bea`, and are said to be.

## What changed

- The seam of the card (`rust/model/src/storage.rs`) takes a path (`folder/file`); a bare
  name behaves as before. One method more, `list_dir`.
- The card that is FAT (`rust/board/card/src/fat.rs`) walks the path to read, find and remove,
  and makes the folders missing at a write.
- `rust/model/src/kept.rs`: under `specte-rs/` at the root of the card, and in no folder of
  the legacy's:
  - a wallet the host brings, at its Confirm: `specte-rs/<fingerprint>/<network>/<n>/descriptor`
    (the text as the host sent it) and `meta` = `{"name": …}`;
  - the name of the device, at the Confirm of its prompt: `specte-rs/label`.
  - Both are loaded after each load of a key. The wallet is asked for the fingerprint only
    when the card holds the folder of the port. A card that fails changes nothing and shows
    nothing. Nothing of a key, a word or a PIN is written.
- `rust/board/tools/journey.py`: `KNOWN["power-cycle"]` names the PIN alone.

## What the card holds

`card-after-the-cycle.txt`: the first half of the journey of the power cycle, driven by hand
through the tools of the journey, stopped where the journey stops the device (the process
killed where it stands, `SIGKILL`: `card-said.json`), and the image read by the DOS tools of
the host (`mdir`, `mtype`, `fsck.fat`), never by the code of the port:

```
::/specte-rs                          label (11 bytes)  = "Power cycle"
::/specte-rs/73c5da0a/regtest/0       descriptor (141)  = the descriptor as it was sent
                                      meta (22)         = {"name": "Registered"}
```

`fsck.fat`: 8 files, 7 clusters, clean. The words of the test mnemonic: 0 times in UTF-8,
0 in UTF-16LE. The entries carry the zero date the port has written since 2026-12-10
(`NullTimeProvider`, `rust/board/card/src/lib.rs`); not of this step.

## The journey of the power cycle (`journey-power-cycle.json`, `console-power-cycle.log`)

`journey.py --loopback --real --probe power-cycle`, a private node of Core on a port of the
lane, the loopback built through `heavy`:

| | checks | fail | the checks that fail |
|---|---|---|---|
| `5b336b4` (`docs/research/experiments/2026-12-13-power-cycle/journey.json`) | 31 | 5 | the PIN, the wallet is kept, the wallet signs again, the name is kept, it is the card that keeps |
| `87f1f92`, the head of the pull request (this folder) | 31 | 1 | `the_pin_set_before_is_the_one_asked_for` |

`power-cycle: KNOWN FAIL in 5.773 s, 1 of 31 checks fail`, and the run exits 0. The four
checks that stood for what the card keeps pass: `the_registered_wallet_is_kept`,
`the_registered_wallet_signs_again` (the signature is judged by Core, which mines the
transaction), `the_name_of_the_device_is_kept`, `it_is_the_card_that_keeps_the_wallet` (the
mutant with an empty card lists `Default` alone). So do
`the_card_holds_the_words_of_the_key_nowhere_in_plaintext` and `core_mined`. The pictures
`01` to `06` are the confirmations and the PIN after the cycle (`04`).

Before the PIN, the host is answered `error: Device is locked` to `fingerprint`, `xpub`,
`listwallets`, `getlabel` and `sign`, and no screen opens over the PIN pad
(`asked_before_the_pin` in the record).

## The other journeys, on the same build

| Run (`--loopback --real`) | Result |
|---|---|
| `--probe usb-sign` (`journey-usb-sign.json`) | PASS, 0 of 14 checks fail |
| `--probe qr-sign` (`journey-qr-sign.json`) | PASS, 0 of 52 checks fail (the three forms of the legacy) |
| `--probe sd-host` (`journey-sd-host.json`) | PASS |
| `--card`, the full run with the card (`journey-card.json`) | PASS: card, sd-host, export-more, derivation, passphrase, register, session, reset, generate, again, words24; power-cycle KNOWN FAIL 1 of 31 |

## The proofs

- `rust/model/tests/kept.rs`, nine: the model on the memory card, a second model on the same
  card standing for the start after a power cycle.
- `rust/board/device/tests/kept.rs`, three: the twin on the virtual device, the real wallet
  behind `TimedCrypto`, a volume `mkfs.vfat` makes and the DOS tools read. The first session
  is forgotten unmounted. The wallet behind the seam is asked to add the wallet of the card
  once (`add_wallet`: 1) and signs for a coin of it (the signature is verified with
  `specte_wallet::psbt::verify_signature`).
- `rust/board/card/tests/card.rs`: `a_path_of_the_seam_is_a_file_in_a_folder_of_the_card`,
  on FAT12, FAT16 and FAT32.
- The stories: two counts go up, each named (`rust/model/tests/fallbacks.json`):
  `host.addwallet` 1 → 4 (`answer fingerprint`,
  `storage.write specte-rs/73c5da0a/regtest/0/descriptor`,
  `storage.write specte-rs/73c5da0a/regtest/0/meta`) and `host.setlabel` 1 → 2
  (`storage.write specte-rs/label`). No other story moves: of the 29 stories of
  `spec/stories/legacy_v1.json`, two take a wallet from the host (`host.addwallet`,
  `host.addwallet_foreign`), and neither loads a key again afterwards, so no story reaches
  the load that follows an add.
- Mutants: `mutants.md` (seven, each caught), run on `5ae2bea`.
- Firmware: `firmware-sizes.md` (the figures of the head of the pull request beside
  `origin/main`).

## What ran, and what did not

Ran, on `87f1f92` (the head of the pull request), and before the merge on `5ae2bea`:

- `cargo test -p specte-model -p specte-crypto --locked --no-fail-fast`: 26 binaries,
  401 passed, 0 failed (400 before `fcfcf32`, which brings one test).
- `cargo host-test --locked --no-fail-fast` in `rust/board`: 19 binaries, 251 passed,
  0 failed.
- `cargo check -p specte-board --locked` (the target of the board, `thumbv7em-none-eabihf`).
- `test_power_cycle.py` (24), `test_usb_sign.py` (22), `test_qr_sign.py` (14),
  `test_loopback_console.py` (14): OK on both builds; `test_sdhost.py` (9, run as a script)
  on `5ae2bea`.
- The journeys above, and the card of the DOS tools.
- `tools/obligations.py --check` and `tools/regen.py --check`: OK (six checks).

Not run:

- The bench: no device action was asked for or taken (the owner's word is needed for one).
  A real card in a real slot, and the start of the board on it, are not exercised here.
- The gate and the tiers: they are not run from a session.
- The journey was not run per mutant: the mutants were run against the three test binaries.
- The heap, the stack and the time on a real card (`firmware-sizes.md`).

One failure that is not of this lane: `rust/board/tools/test_sdcard.py`,
`test_without_a_card_the_saves_show_the_error_of_the_legacy`, expects `Unknown error` for the
save of a single key with no card and gets `Error!` (the alert with the traceback of the
legacy). It fails the same way on `origin/main` `5b336b4`: the loopback was built from that
commit and the same save drove by hand, in this session. 10 of its 11 tests pass.

## What differs from the design (`design.md`)

1. The number `<n>` of a new wallet is the one after the highest numbered folder, as the
   legacy numbers them (`add_wallet`, `src/apps/wallets/manager.py:780-791`). The design said
   the smallest free number; it had not read the rule.
2. A wallet is kept per network, under `<fingerprint>/<network>`: a wallet kept on regtest is
   not listed on main. The legacy does the same (`WalletManager.init`, `manager.py:83-99`);
   it is stricter than what #338 asks.
3. A card that does not take a wallet still leaves the host answered `success`, and the
   wallet is the device's for the session: the legacy does not look at the card when it adds
   a wallet (`add_wallet` appends and saves).
4. A folder the card holds that is not numbered as the port numbers is not a wallet, and a
   folder without its two files is dropped alone: the legacy deletes such a folder
   (`load_wallet`, `manager.py:743-751`); the port deletes nothing there.
5. `the_memory_card_keeps_whole_files` pinned that `dir/file.txt` is refused; a path is kept
   now. `""`, `/file.txt`, `dir/` and `dir//file.txt` stay refused.

## Not kept, and what is next

- The PIN: a start asks for a PIN to be set anew (step (b), the verifier).
- A key, its words, its seed: not written, by this step or by any (step (c)).
- The default wallet has no folder (no descriptor text): its rename is for the session alone.
- A wallet made on the device is refused as before (`not in this build`).
- The settings of the legacy, `gaps`, `unused_recv`, the seal of `idkey`.
- The card is not erased at `!wipe`, as the card of the legacy is not (`specter.py:598-604`).

## The ledger

`tools/obligations.py --journal` (the crate's replay of the stories, cargo through `heavy`),
then `--write --accept-additions`, then `--check` and `tools/regen.py --check`: OK, six
checks. The tool wrote `port/obligations.json`, `docs/coordination/OBLIGATIONS.md` and the
journal of 2026-12-10; nothing there was edited by hand.

Against the committed ledger: 1 added, 0 closed.

- `STANDIN.host.setlabel`: the story passes at tier A through `storage.write specte-rs/label`,
  which no expectation of it sees. `host.addwallet` passes through three lines more of the
  same kind (`answer fingerprint`, two `storage.write`). Stories on a stand-in: 83 → 84; blind
  at tier A: 28 → 30; comparing the answer: 44 → 43. What they cannot see is judged where the
  card is read, as the ledger says of every write to the card (#196): the nine proofs of the
  model, the twin on the device, the journey of the power cycle.
- `DIV.nothing-stored` stays open: a key is not stored, by this step or by any (step (c));
  the wallets of the host and the name are the part of it that is not a secret.
