# The differential run: the port against the legacy

One command sends the same generated cases to the port and to the legacy and compares the
answers, case by case:

    (cd rust && CARGO_TARGET_DIR=../build/cargo-target cargo build -p specte-fuzz-driver)
    .venv/bin/python tools/differential/orchestrator.py run --cases-per-kind 1000 \
        --out /tmp/diff-rows.jsonl --summary /tmp/diff-summary.json

It ends with 0 when every case is at parity, is claimed by the ledger, or cannot be asked
for a reason the tool knows; with 1 otherwise, and the rows say which case ended how. A run
is reproduced by its seed (`--seed`, `2026-12-17` by default) and its counts; one row of it
is asked again by `replay <rows.jsonl>`. Two files hold the tests of the tool:
`.venv/bin/python tools/differential/test_orchestrator.py -v`, the verdicts, the ledger, the
tags and the cases on answers made in the test; and
`.venv/bin/python tools/differential/test_orchestrator_run.py -v`, the driver and the oracle on
real cases, skipped where either binary is missing. The gate runs both (the list `tools_tests`
of `tools/gate.sh`), and its `cargo test` leaves the driver built: every landing asks a fixed
handful of cases of every kind of the port and of the device.

## The two sides

- **The port**: `rust/fuzz-driver`, a binary of the workspace that reads a JSON case per
  line and answers one JSON line. It calls the crates as they are (`specte-wallet`,
  `specte-model::seal`, `specte-qr-encode`) and, for the host commands, `specte-crypto`
  behind the `Crypto` seam, the way the model drives it. It is looked for in
  `build/cargo-target/debug/` of the tree, or where `CARGO_TARGET_DIR` names (`--driver`
  says another). Asked `hello` it says its commands, and a run stops before its first case
  where a kind of the orchestrator is not among them: a driver built before the kind.
- **The legacy**: `mp_oracle.py`, running inside `bin/micropython_unix` of the legacy tree,
  built at the commit `spec/legacy/inventory.json` names (`SPECTER_LEGACY_ROOT` names
  another tree). The modules of the legacy are imported unmodified. The tree must be built
  (`docs/development.md`); without the binary the run stops: a case is never compared
  against an emulation. That matters more than it looks: the `int()`, `isspace`, the
  base64 and the `json.dumps` of MicroPython are not those of CPython, and most of what the
  first run of 2026-12-17 missed, it missed because its oracle was the legacy read by
  CPython (`docs/research/experiments/2026-12-17-differential-fuzz/`).

What is swapped on the side of the legacy is as little as the screen: a function that shows
one gets a function that taps Confirm, a screen class the apps build is replaced by one that
only is built, and the random bytes of the seal are the IV of the case (`aead_encrypt`
itself stays the code of the legacy). No number is re-implemented there.

## What is paired

A case has a `cmd` and its fields. `KINDS` in `orchestrator.py` is the table; in short:

| kind | the port | the legacy |
|---|---|---|
| `path_parse` | `path::parse` | `bip32.parse_path` (embit bip32.py:292-299) |
| `slip132` | `slip132::detect_version` | `bip32.detect_version` (bip32.py:257-283), asked as `show_xpub` asks it |
| `mnemonic_is_valid`, `seed`, `root_key` | `mnemonic::is_valid`, `to_seed`, `root_key` | `bip39.mnemonic_is_valid`, `RAMKeyStore.set_mnemonic` (src/keystore/ram.py:54-62) |
| `bip85_mnemonic`, `bip85_wif`, `bip85_xprv`, `bip85_hex` | `bip85::derive_*` | `bip85.derive_*` |
| `xpub_export` | `xpub::export` | `XpubApp.show_xpub` (src/apps/xpubs/xpubs.py:280-296) |
| `descriptor_parse`, `descriptor_wallet`, `descriptor_address` | `Descriptor::parse`, `parse_named`, `address` | `Descriptor.from_string`, `Wallet.parse` (wallet.py:297-336), `Wallet.get_address` (wallet.py:147-160) |
| `aead_encrypt`, `aead_decrypt` | `seal::aead_encrypt`, `aead_decrypt` | `helpers.aead_encrypt`, `aead_decrypt` (src/helpers.py:70-106) |
| `qr_text_parts`, `qr_bcur_parts` | `PsbtQr` in both of its forms | `Base64QREncoder`, `LegacyBCUREncoder` (src/qrencoder.py:73-104) |
| `host_fingerprint`, `host_xpub` | `RealCrypto::answer` | `XpubApp.process_host_command` (xpubs.py:257-277) |
| `host_signmessage` | `RealCrypto::sign_message` | `MessageApp.process_host_command` (signmessage.py:26-93) |
| `host_addwallet` | `check_wallet`, then `add_wallet` and `listwallets` | `ADD_WALLET` of `WalletManager.process_host_command` (src/apps/wallets/manager.py), then `listwallets` |
| `host_showaddr` | `RealCrypto::show_address("showaddr")` | `DERIVE_ADDRESS` of `WalletManager.process_host_command` (manager.py:275-286, `showaddr` :683-724) |
| `host_verify_address` | `RealCrypto::show_address("verify_address")` | `VERIFY_ADDRESS` of `WalletManager.process_host_command` (manager.py:260-273) |
| `host_showaddr_multi` | the same, with the redeem script of a wallet with a policy of m-of-n | the same, on the wallet with a policy that the host added (`find_wallet_from_address` :801-824) |
| `host_verify_address_multi` | the same, on the wallet with a policy | the same, on the wallet with a policy |
| `host_import_mnemonic`, `host_backup` | `Model::host_begin` with the real wallet, then Confirm | `Specter.process_host_request` (src/specter.py:679-729) falling to `maybe_import_mnemonic` (:650-677); `process_host_command` of the backup app (src/apps/backup.py:17-33) |

The two address commands run with a wallet the host added before the request (`add`), or
without one: the `Default` wallet of the device is there on both sides. The host is answered
the address `showaddr` shows, `success` for one it verified, or the refusal (`line`).

The two `*_multi` kinds make that wallet one with a policy of m-of-n whose keys are the
device's own, one account for each (`48h/<coin>/<n>h`, or the `84h` of BIP-84), on its branch
0 or on the two. The tool builds the descriptor (`xpub_of`: the bytes of BIP-32 under the
version of the coin), the redeem script of the wallet at an index (`m`, the keys pushed one
after the other, `n CHECKMULTISIG`), and the address of that script under `wsh`, `sh-wsh` or
`sh`: a third derivation, kept in the case as `expected`. `showaddr` is asked with the
script and a path that places it, the whole derivation of one of the keys or the short one
behind the fingerprint of the key; a verification with the address at the index the request
names, on the first branch. Near them stand the same request for another index, the keys in
another order, another wrapper, the origin of the keys under another fingerprint, and the
address of the second branch.

The `host_*` kinds compare the line a host reads, whole; the others compare the values the
functions return, and for a refusal its **class** (`Error::class` of the crate against the
class of the exception of the legacy), never the text of a message.

The two kinds of the doors compare four strings: the screen the request opens (`screen`:
a state of the model, the class of the screen the legacy built, read as its pair), the
words its table shows (`words`), the line the host reads once Confirm is tapped (`line`),
and the key the device holds after the request (`after`: the fingerprint as a host reads
it, or `none` where that request is refused; the line as it was read stays in
`after_asked`). The device starts with a key (`words`, with its passphrase) or without
one. The oracle asks the real `process_host_request` of a stand-in Specter that holds the
backup app alone, so `doors.py` says which requests another app of the device claims: the
two sides answer `unreachable` for them, and the generator makes none. An empty request is
`unreachable` on both sides too: the USB host of the device answers it without asking an
app.

## The verdicts

`parity`, `class-mismatch`, `value-mismatch`, `port-refuses`, `legacy-refuses`,
`line-mismatch`, `screen-mismatch`, `refusal-text`, `port-panic`, `port-crashed`,
`legacy-crashed`, `out-of-domain`, `driver-gap`, `oracle-gap`, `unreachable-input`. The docstring of
`orchestrator.py` says each one. Three of them end a case without a finding:

- `unreachable-input`: neither side can take the case (there is no key of these words);
- `out-of-domain`: the typed API of the port has no room for the input, and no caller of the
  legacy has either (a key of 32 bytes is all `aead_encrypt` is ever handed);
- `known`: a divergence an entry of the ledger claims.

The summary of a run counts them by kind, and `known` by entry.

## The ledger

`known_divergences.json` is a list of entries. Each one claims a divergence by its kinds,
its verdict, the answers and a tag of the case:

    {
      "id": "path-vertical-tab",
      "state": "open",
      "reference": "#468",
      "kinds": ["path_parse", "slip132", "xpub_export", "host_xpub", "host_signmessage"],
      "when": {"verdict": ["port-refuses", "class-mismatch", "line-mismatch", "refusal-text"],
               "tag": "path:vtab"},
      "note": "..."
    }

- `id`: the name of the family; several entries may share one, one per shape of it;
- `state`: `accepted` (a decision, or a scope the owner closed: a `DIV.*`, a ledger of a
  README) or `open` (an issue waits for a decision). `--fail-on-open` ends the run with 1
  when a case lands on an entry still open: the gate of a day when every entry is closed;
- `reference`: the decision or the issue;
- `when`: the conditions, all of which must hold. `verdict` (a list), `tag` (a feature of
  the case, see `tags()` of `orchestrator.py`: `path:radix`, `path:underscore`, `path:vtab`,
  `path:negative`, `path:range`, `path:garbage`, `msg:base64`, `desc:taproot`, `name:none`,
  `name:empty`, `name:ampersand`, `name:blanks`, `name:non-ascii`, `qr:empty`,
  `mnemonic:blanks`, `addr:owned`, `addr:unowned`, `addr:redeem`, `addr:multi`,
  `index:radix`, `index:invalid`, and for the doors `key:none`, `key:before`, `door:text`,
  `door:digital`, `door:binary`, `door:other-form`, `door:app`, `door:shaped`,
  `door:worded`, `door:blank-ascii`, `door:blank-other`, `door:words-valid`,
  `door:words-invalid`), `port_error` / `legacy_error` (the class of a refusal),
  `port_status` / `legacy_status` (`ok`, `refused`, ...), and for the host kinds
  `port_line_prefix` / `port_addwallet_prefix` / ... on the other side too.

The first entry that matches a case claims it, so a narrow entry comes before a wide one.
An entry never makes a divergence go away: the summary counts it, the row carries the id,
and the exit status is 0 only because the ledger says it is known.

To add one: find the family in the rows (`"known"` is absent and the verdict is not
`parity`), make sure of its cause on both sides with a minimal case (`replay` on a file
with the one case), file the issue or find the decision, then write the entry with the
evidence in its `note`.

## The cases

`generate(seed, per_kind, kinds)` builds them: a generator per kind, each seeded by the seed
and the name of the kind, each one mixing what a host sends with what stands near it (an
empty request, a doubled blank, a number too far, an index out of range, a descriptor of
another network, a key that is not a point). The keys of the descriptors are those of the
test mnemonic, on both networks; the wallets with a policy carry the keys of the mnemonic of
their case. The BC-UR cases keep a payload of at most 1000 bytes and a
part of at least five characters: more makes hundreds of parts, beyond the heap of the
oracle, not of the encoder.

A request to verify an address carries an address the tool derives itself, a third way
(`address_of`: BIP-39, BIP-32, Bech32 and Base58), so that a request that is to succeed is
one that should: the address of the `Default` wallet (it is `wpkh`) at the index the request
names, on its branch 0. `showaddr` needs no address: its path says whether a wallet of the
device owns it. The three agree on the vectors of the test mnemonic (`test_orchestrator.py`).

## The profiles of the touch tier (`touch.py --profile`)

`--profile specter-diy|seedsigner` names the frontend a case is for (the default, `specter-diy`, is
what ran before: the same boots, the same sequences, the same ids; every case and row now says
`profile`). The executor's case field is `boot.frontend`, with the same two names.

- **Specter-DIY**: the model's screens, a boot per state (`touch.py MODES`), the legacy's twin —
  `check --legacy-touch` applies (next section).
- **SeedSigner** (specte-rs#642–#649): **port-only.** No legacy oracle exists for that frontend, so
  `check --legacy-touch --profile seedsigner` is refused with one sentence, and without the flag every
  unbroken case is `oracle-gap` — NOT_RUN, never parity. The UI boots to its Home screen and nothing
  else (`Ui::new`), so a mode of that profile is a screen **reached from Home by a `way` of real taps**
  (`touch.py PROFILES["seedsigner"]["modes"]`, read from `rust/board/seedsigner/src/{view,layout,ui}`:
  `home`, `power.options`, `seed.load`, `seed.mnemonic.entry`, `seed.mnemonic.entry.24`, `tools`,
  `settings`): `probe` runs the way, reads the answer's `geometry_end`, and **stops the run** if the
  screen reached is not the class the mode expects; every generated case begins with its way, and
  nothing is injected — the device resolves each name to the button's place (`reading_of`). Raw points
  range over the UI's 240 by 240 (`theme.rs`). The invariants whose premise is a PIN or a digit screen
  of the Specter spec (`pin-unmasked`, `digit-routed-as-key`, `digit-length-jump`) are **not judged**
  there and every `check` output and row says which and why (`not_judged`); `delete-grows` is judged with
  the UI's own delete names (`DEL`, `DEL→`). `robot_regress.py` maps none of it: its `seedsigner` table
  stays empty (a mode must be a screen of the spec model).

    # the second build of the executor: the feature, into a second target dir (cargo overwrites a build's example binary)
    (cd rust/board && CARGO_TARGET_DIR=../../build/cargo-target-ss cargo build --locked --offline --target x86_64-unknown-linux-gnu \
        -p specte-device --example touch_seq --features specte-device/seedsigner)
    SS=build/cargo-target-ss/x86_64-unknown-linux-gnu/debug/examples/touch_seq
    echo '{"id":0,"cmd":"hello"}' | $SS            # "frontends": ["specter-diy", "seedsigner"], "display": {...}
    .venv/bin/python tools/differential/touch.py probe   --driver $SS --profile seedsigner --mode seed.mnemonic.entry
    .venv/bin/python tools/differential/touch.py generate --driver $SS --profile seedsigner --seed 2026-12-31 --cases 60 \
        --modes home,power.options,seed.load,seed.mnemonic.entry,seed.mnemonic.entry.24,tools,settings --out build/frontends-ss-cases.jsonl
    .venv/bin/python tools/differential/touch.py check   --driver $SS --profile seedsigner --cases-file build/frontends-ss-cases.jsonl --out build/frontends-ss-rows.jsonl
    .venv/bin/python tools/differential/touch.py check   --driver $SS --profile seedsigner --cases-file build/frontends-ss-cases.jsonl --legacy-touch   # refused
    .venv/bin/python tools/differential/touch.py machine  --driver $SS --profile seedsigner --mode seed.mnemonic.entry --max-examples 40 --steps 10 --seed 1
    tools/differential/jobs/frontends.sh       # the HP job: both builds, hello, the example's tests, the control, the tier, the refusals; one receipt

The trace's boot entry says the frontend (`trace[0].frontend`) for both arms; the SeedSigner arm's
`state` there is null (`boot.state` is not read for it), and its answer carries `geometry_end`. A build
without the feature answers `driver-gap: frontend "seedsigner": …` for a case that names it — never a
panic — and `touch.py` refuses such a build for the profile before the first case (`hello.frontends`).

## The legacy touch oracle (`touch.py check --legacy-touch`)

The touch tier's other kind is a sequence, not a function: a finger goes down on a key, the
clock passes the settle, the lift lands. The port's side is `rust/board/device/examples/
touch_seq.rs` (every reading through `Session::touch`); the legacy's is `touch_oracle.py`
(`LegacyTouch`): the trace simulator of `python/specter_harness/legacy_sim.py`, launched with
`tools/differential/touch_boot.py` in place of `trace_sim.py`, the real screen classes of the
pinned tree built with the arguments of their call sites, and a finger that reaches a control
the way LVGL's indev does - `PRESSED` to a button it lands on, `RELEASED` at the lift to
whatever was under the point. Nothing is injected as text: a digit is typed by pressing the
digit's place on the legacy's own keyboard.

    SPECTER_LEGACY_ROOT=<the tree at fa39eb7 with bin/micropython_unix> \
    .venv/bin/python tools/differential/touch.py check --driver <touch_seq> --cases-file cases.jsonl \
        --legacy-touch --sim-log build/sim.log --out rows.jsonl      # port 8787 must be free

What is compared, step by step (`touch_oracle.normalise`): the event as taken, the screen's
class and popup, the names and kinds of the buttons both sides hold, the enabled state of every
control both name (a button on one side may be a key on the other, and the port's plainly named
`Done` is the legacy's `\uf00c Done`: compared under the plain name), the keys both name, each
text area's masking and length and - unmasked only - a fingerprint of what it shows, and the
screen events the device said on its own. The verdict is `parity`, `value-mismatch` (a finding,
with its `trace.<step>.<path>`), or `oracle-gap` = NOT_RUN, never parity. What is left out is
NAMED in the row's `world` list, never dropped in silence.

What stays a gap, and why:

- **A screen that released.** After a `Done`/`Back`/`Next` the port's model moves to another
  screen; the stand-in has no caller for the value and releases. The lift that released is
  observed in full and not compared; every step after it is unreachable until a `reset`. The
  comparable part of a case is its prefix.
- **The exit modal of the recovery screen** (`Back` with words typed): the snapshot cannot see
  it and the oracle cannot tap it - blocked, said.
- **A layout difference.** The port splits a keypad in fixed columns where LVGL lays a button
  matrix out by `lv_btnm_set_map` (`lv_btnm.c:165-250`: `act_unit_w = all_unit_w*w/units - 1`,
  the previous key's `x2` as `x1` when the inner padding is nought). A named press whose point
  lands on another control of the legacy, a name the legacy's screen does not hold, a raw point
  that taps on one side alone: said as a layout note, and a difference after one is not a
  finding (`oracle-gap`).
- **The clock** is not injectable in the simulator: a `clock` event is observed and moves
  nothing (the settle and the hold are the port's own; the legacy has none in its callbacks).
- **A re-tell of the screen a step already holds** is not compared: after a tap the port's
  console answers with the screen it changed (`session.rs:54-55`), the legacy's wire never does
  (`src/gui/tcp_gui.py:36-52`, `trace_sim.py:668-699`). A popup's event still is.
- **The driver reads the panel.** Its own `screen` query is a screen shown to the device, and a
  press counts on a screen only once a reading found the panel empty; without an empty reading
  after the query the port tapped 3 times in 261 lifts (measured, toracle-7) - the board's loop
  reads the panel every turn, and the driver now does what the loop does (toracle-8: 174).
- **The ledger** is read for the touch tier too (`touch_oracle.claimed`: kind, verdict, mode, a
  place or a place pattern, an absent side, and a `reference`): a claimed divergence is `known`.
  No `touch_seq` entry exists yet; the classes measured so far are named by the compare itself
  (`classification.md` in the experiments directory).
- **PIN and mnemonic text**: a masked area is compared by masking and length only - the mask
  glyph differs (the port draws the theme's `●`, LVGL 6.0.2 `*`) - and its fingerprint is over
  the mask, never over the entry; the raw snapshot's `widgets` never leave the simulator. The
  PIN pad's shuffled order is replayed from the nine bytes `rng` drew for it (`input.py:229-236`)
  and laid out by `lv_btnm_set_map` over the theme's paddings; a boot that drew anything else
  makes `pin.*` unreachable, never a guess. The anti-phishing words of a PIN screen are the
  stand-in keystore's (the port boots with no secret): said, not compared.

Every gap says what the simulator printed (`sim_tail`: its stderr, a traceback, a record it
could not write) - a silence is never only a silence. The first run of 2026-12-31 lost every
`show` that way: this MicroPython calls a coroutine object a `generator`, the entry script
tested for `coroutine`, and the host read the bare ack as a timeout with no stderr. The
measurements are in `docs/research/experiments/2026-12-31-diff-fuzz-touch-oracle/`.

## Limits

- A case reaches both sides as UTF-8, never with an escaped pair of surrogates (`wire`): the
  JSON of MicroPython reads `\ud835\udcd4` as two lone surrogates, and a host sends the four
  bytes of the character. Found on 2026-12-18 as a signature "differing" over a message that
  held U+1D54D; the two sides sign alike once the case arrives whole.
- The oracle answers as the device does for an exception the wallets app does not plan:
  `error: Unknown error`, alone (`src/hosts/usb.py:176-178`). The same code on the simulator
  of the legacy answers the exception after it (`usb.py:174-175`; `platform.simulator` is
  `sys.platform in ["linux", "darwin"]`, `src/platform.py:7`). The port answered that line
  for a redeem script of `showaddr` that is not hex and for an index of `verify_address`
  that is not a number: #479, fixed, and the two are at parity.
- A request to verify an address has no command word: the wallets app knows it by its shape
  (`parse_stream`, manager.py:196-203). The tool asks it of the two sides when its first 40
  bytes name an index, or the scheme of Bitcoin comes first, as the model routes it. A
  request under 20 bytes is not read as a command by the device's app (`get_prefix`,
  `src/app.py:32-43`) where the model reads one: the generator makes none.
- The kinds of the doors make the other way round on purpose: a first word that is no
  command with a marker of a descriptor or of an address behind it, and the words
  `import_mnemonic` and `verify_address`, which the model answers and the device does not
  (`door-routing-by-shape`, `door-routing-by-word`: #506). The oracle holds the backup app
  alone, so these requests reach its import door as they reach the device's.
- The fingerprint of a device that holds no key is not compared by the kinds of the doors
  (`after` is `none` where the request is refused): the device answers `error: Unknown
  error` there (`hexlify` of nothing), the port `error: Device is locked` (#507).
- The oracle is one process for thousands of cases, and the collector of MicroPython does
  not compact: where it runs out of memory (`MemoryError`) or dies between two lines, the
  orchestrator asks the case again of a fresh process, and reports `oracle-gap` where the
  fresh one fails as well.
- A case the generator never makes is never compared: the list above is what was thought
  of, not what a host can send. `replay` takes a file of cases for the others.
- `replay-bundle` reads the rows of the first run (`fuzz-results.jsonl` of the other agent)
  in the fields of this tool, its mismatches only.
- The tool compares functions and lines. What a user sees on a screen is the business of the
  stories; what a host reads after a tap on a device is the business of the loopback.
- `known_divergences.json` is the memory of the tool, not the ledger of the port
  (`rust/wallet/README.md`): an entry moves from one to the other when the owner decides.
