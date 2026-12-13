<!-- A copy of the design of the lane (), as it was given. The corrections the implementation made are in README.md, "What differs from the design"; the text below is the design's own. -->

# #338 step (a): what is not a secret, kept on the card — hook points for the lane that implements it

Read-only lane `storage-design`, 2026-12-13. Every `file:line` below was read in the sources, except
where the line says **Not established** (section 7). Trees read:

- `main` = `/root/src/worktrees/specte-rs-hermes`, detached HEAD `bdf5b57`, clean (said by the brief to
  be `origin/main`; not compared with the remote);
- `pc` = `/root/src/worktrees/specte-rs-power-cycle`, detached HEAD `ce87616`, clean (branch
  `tools/power-cycle`); only `rust/board/tools/journey.py` was read there;
- `legacy` = `/root/src/worktrees/specter-diy-oracle-fa39eb7`, detached HEAD `fa39eb7`, clean.

Paths are relative to the root of their tree. Nothing was run: no gate, no journey, no test.

## 1. The hook points

**A key is loaded (from here the fingerprint is known).** All in `main/rust/model/src/lib.rs`, in
`wallet_before`, which runs before a row of the spec is applied:

- `lib.rs:2371-2403`: the loop over the `set` ops of the row for `mnemonic_loaded`. On `true` the
  origin is the row's `from` screen: `:2383` (`storage.select_file`, `alert.key_loaded_storage`:
  `crypto.load_kept("storage")`), `:2386-2389` (the smartcard alert: `load_mnemonic` with the words
  the card gave, else `load_kept("card")`), `:2394-2401` (`mnemonic.new`: the words shown;
  `mnemonic.imported`: `import words`; anything else: `recover_text`) ending in
  `self.crypto.load_mnemonic(&words)?` at `:2400`.
- `lib.rs:2318-2322`: the Confirm of `prompt.backup`: `load_mnemonic(payload)` at `:2319`,
  `mnemonic_loaded = true` at `:2320`, **`wallets = ["Default"]` at `:2321`**.
- `lib.rs:2329-2335`: Done on `input.passphrase`: `set_passphrase` at `:2331`; when the key is
  another one (`:2332`), **`wallets = ["Default"]` at `:2333`**.
- The fingerprint as the model can ask it: `main/rust/model/src/saves.rs:329-331`
  (`crypto.answer("fingerprint", "", &network)`).
- The real wallet: `main/rust/crypto/src/lib.rs:848-850` (`load_mnemonic` calls `load_words`; its body
  was not read), `:704` builds the wallet named `Default`.
- The contract of the seam: `main/rust/model/src/crypto.rs:468-472` — "the key of the device from now
  on, and its wallets are the default one".

So the place to load the wallets of the card is right after each successful load above (`:2319`,
`:2331` when `another`, `:2383`, `:2387`, `:2388`, `:2400`), and the list `wallets` of `:2321` and
`:2333` is what the loaded names replace.

**A wallet is added from the host.**

- `main/rust/model/src/host.rs:247-286`: `wallet.confirm` is opened in `host_begin`; name and
  descriptor come from `host_wallet()` (`lib.rs:2715-2720`: the text before `&`, else `Imported`);
  `crypto.check_wallet` at `host.rs:252`.
- `lib.rs:2406-2410`: its Confirm. When the row has a `wallet_append` op:
  `(name, descriptor) = self.host_wallet()` at `:2408` (empty when no host request is under way: a
  wallet made on the device), then **`self.crypto.add_wallet(&name, &descriptor)?` at `:2409`**.
  This is the one place where the model holds the descriptor text at the moment the wallet is taken:
  the hook of the write.
- `lib.rs:2808-2813`: the `wallet_append` op of `apply_set` puts the name into `wallets`.
- `listwallets` answers `vars["wallets"]`: `host.rs:113-127`.
- The real wallet keeps `name` and the parsed `Descriptor`: `main/rust/crypto/src/lib.rs:185-189`
  (`struct Wallet`), `:778-800` (`add_wallet`; `:791` name, `:792` descriptor).

**A wallet is renamed.** `lib.rs:2774-2785` (`apply_set`, `wallet.name` set from `rename_text`): the
list is rewritten at `:2777-2781`, `crypto.rename_wallet(&old, &new)` at `:2783`.

**A wallet is removed.** `lib.rs:2801-2807` (`wallet_remove_current`): the name leaves the list at
`:2803-2805`, `crypto.remove_wallet(&name)` at `:2806`.

**The name of the device is set.**

- `host.rs:223-246`: `prompt.setlabel` opened in `host_begin`. **`self.set("label", new_label)` is at
  `:243`, before the user answers**; `label_new` at `:241`, `current label` at `:242`.
- `host.rs:455-460`: when the request was driven with a confirm label and ended `error: User
  cancelled`, the label is put back from `current label`.
- The answer of `getlabel`: `host.rs:128-135` (the variable, or `Specter-DIY` when empty); the `<label>`
  placeholder: `lib.rs:2728`.
- Where the Confirm of `prompt.setlabel` makes the label final: Not established (the row is in the
  flows of the spec; `lib.rs:2744` and `:2764` read its flags). A write hooked at `host.rs:243` would
  keep a name the user then refused.

**The key is unloaded, locked, unlocked.**

- Unloaded (a wipe in the flows): `lib.rs:2375-2380` — `crypto.unload()` at `:2377`,
  `forget_secrets()` at `:2378`. The real wallet: `main/rust/crypto/src/lib.rs:866-871`
  (`key = None`, **`wallets.clear()`** at `:868`).
- Locked: `lib.rs:2338-2341` ("Lock device"), `:2346-2349` (the way to the export),
  `:2353-2356` (another smartcard): `crypto.lock()` and `host_closed = true`.
- Unlocked: `lib.rs:2361-2364` (the PIN was right: `crypto.unlock()`, `host_closed = false`);
  `lib.rs:2368-2370` (the PIN was set: `host_closed = false`). These two are the first moments at
  which a request of the host is answered (`host.rs:199-202` refuses while `host_closed` or locked).

**The device is reset.** `main/rust/board/device/src/session.rs`:

- `:297-300` `quit` answers and gives `Flow::Quit`; `:395-398` `!reset` gives `Flow::Reset`;
  `:399-415` `!wipe` answers `wiping` and gives `Flow::Reset` (its comment at `:400` says "nothing is
  stored, so there is nothing to erase").
- `:142-149` `start_over(self)` drops the session: "Letting the session go is what wipes the key".
- `:736-739` `reset(session, reset)`: `start_over` then `reset()`, the order the tests read.

## 2. The path of a card to the model

**The model can call `Storage` today.** No wiring is missing for that.

- `main/rust/model/src/lib.rs:723`: the field `storage: Box<dyn Storage>`; constructors
  `with_storage` `:846-864`, `with_random_bytes` `:869-888`, `with_smartcard` `:893-905`, all through
  `with_parts` `:911-920` (stored at `:943`); `new` `:807-809` and `with_clock` `:814-826` and
  `with_crypto` `:831-842` put a `MemoryCard` (`:822`, `:838`); `set_card` `:1147-1151`.
- The model already asks it: `main/rust/model/src/saves.rs:596-607` (exists, write of a save),
  `main/rust/model/src/sdhost.rs:173` (list), `:297` (read), `:361`, `:370`, `:410` (exists, write),
  `lib.rs:1669`, `:1708` (present), `:1720` (exists).
- The trait: `main/rust/model/src/storage.rs:105-130` (`present`, `list`, `exists`, `read`, `write`,
  `remove`).

**How `--sd=<image>` becomes the card (the loopback).** `main/rust/board/device/examples/loopback/common.rs`:

- `:251-254` the argument is read; `:280-293` `FileBlocks::open(path)` is wrapped in `Fat::new` behind
  `Failing` (a device told to fail from a write); `:312-315` the result is `Box<dyn Storage>`, or
  `AbsentCard` with no `--sd`; `:339-346` `Session::new(Model::with_storage(spec, "boot", vars,
  clock, wallet, card))`.
- `:295-298`: the variables are hard-coded at every start: the network, `pin_set = false`,
  `first_boot = true`. This is why every start is a first start.
- `examples/loopback/loopback.rs` and `usb.rs`: Not established (not read).
- The firmware: `main/rust/board/firmware/src/main.rs:495-498` (`Fat::new(board_slot)` when the slot is
  ready, else `AbsentCard`), `:503` and `:520` the constructors, `:528` the session. Bodies not read.
- The simulator has no card but the stand-in: `main/rust/sim/src/main.rs:444-448`.

**What the seam cannot do today, and it is the real gap.**

- The contract: `storage.rs:100-102` — "Names are the legacy's: a bare file name of the root of the
  card". `MemoryCard::write` refuses an empty name or one with `/` (`storage.rs:203-206`), and a unit
  test pins it (`storage.rs:312-314`).
- `Fat` only ever touches the root: `main/rust/board/card/src/fat.rs:184-203` (`list` iterates the
  root and reports a folder as `Entry { directory: true, size: 0 }`), `:220-248` (`save` creates the
  temporary file in `fs.root_dir()`), `:290-318` (exists, read, write, remove, all on the root).
  There is no call that makes a folder or opens one.
- The filesystem under it can: `fatfs` at the pinned commit (`rust/board/Cargo.toml:49`), source
  `~/.cargo/git/checkouts/rust-fatfs-11784269f03d1e48/38b3a79/src/dir.rs`: `open_dir` `:210`,
  `create_file` `:258`, `create_dir` `:291`, `remove` `:357`, `rename` `:404`; `fs.rs:645` `root_dir`.
  Its name check (`dir.rs:741-748`) refuses any character outside letters, digits, `\u{80}..\u{FFFF}`
  and `$ % ' - _ @ ~ \` ! ( ) { } . space + , ; = [ ] ^ # &` with `UnsupportedFileNameCharacter`, so
  `/` is refused. Which fatfs calls run that check: Not established.

**The smallest wiring** is therefore not a path but a widening: let a name of the seam be a path of
the card (`a/b/c`; a bare name stays what it was), make `MemoryCard` keep it as is, and make `Fat`
walk the folders (`open_dir` for a read, `create_dir` for the missing ones at a write). Every other
`Storage` there is must follow: `AbsentCard` (`storage.rs:251-284`, nothing to change), the `Told` of
`main/rust/model/tests/storage.rs:77-135`, and the test doubles of `lib.rs` (Not established which
implement `Storage`).

## 3. The legacy's files

**A wallet is not a JSON file.** It is a folder with two files, each sealed:

- The folders: `legacy/src/apps/wallets/manager.py:83-100` — `<root>/<fingerprint>/<network>/` (`:88`
  the fingerprint in hex, `:94` the network), `load_wallets` at `:97`, and the default wallet in
  `<root>/<fingerprint>/<network>/0` when there is none (`:98-100`).
- `load_wallets` (`:726-741`): the folders whose name is all digits (`f[0].isdigit() and
  f[1] == 0x4000`, `:735-736`), in numeric order (`:732-739`).
- `load_wallet` (`:743-751`): `WalletClass.from_path(path, keystore)`; **on any exception it deletes
  the folder and raises** (`:749-751`). `load_wallets` catches that and answers `[]` (`:740-741`), so
  one folder the legacy cannot read costs every wallet of the session, and `0` is then written again.
- `descriptor`: `legacy/src/apps/wallets/wallet.py:120-121` —
  `desc = str(self.descriptor)`; `keystore.save_aead(self.path + "/descriptor", plaintext=desc.encode())`.
  Plain text, not JSON: the descriptor as it parses (the checksum and the spaces removed,
  `wallet.py:311`; the name cut at the last `&`, `:300-303`).
- `meta`: `wallet.py:122-124` — `obj = {"gaps": self.gaps, "name": self.name, "unused_recv":
  self.unused_recv}`; `json.dumps(obj)`; `save_aead(self.path + "/meta", ...)`.
- What is read back (`wallet.py:322-337`): `descriptor` (`:325`), then `meta` (`:327`), and of it only
  `gaps` (`:329-330`), `name` (`:331-332`), `unused_recv` (`:333-334`), each when present.
- The seal: `legacy/src/keystore/ram.py:90-99` (`save_aead`: key `self.idkey` when none is given,
  `aead_encrypt`, `open(path, "wb")`, `platform.sync()`) and `:101-112` (`load_aead`). `idkey` is
  **a private key of the device**: `self.idkey = self.root.child(0x1D, hardened=True).key.serialize()`
  (`ram.py:72`). The format: `legacy/src/helpers.py:70-82` (`<compact-len><adata><iv><ct><hmac>`, keys
  `tagged_hash("aes", key)` and `tagged_hash("hmac", key)`, HMAC-SHA256) and `:39-49` (AES-CBC, random
  IV, `0x80` padding).
- The default wallet: `manager.py:753-766` — `wpkh([<fingerprint>/84h/<coin>/0h]<xpub>/{0,1}/*)`,
  parsed with the name `Default`, saved at once.

**What the port has, key by key.**

| Legacy key | Where | Port |
|---|---|---|
| `descriptor` text | `wallet.py:120-121` | For a wallet the host added: the request's text, at `lib.rs:2408` (`host_wallet()`, `:2715-2720`), as sent. For a wallet made on the device: **nothing in the model** (the descriptor is empty at `:2408`, the wallet behind the seam builds it). The text the legacy writes is its own canonical form: Not established that the port's prints the same. |
| `meta.name` | `wallet.py:122` | Yes: the name at `lib.rs:2409`, the list at `host.rs:113-117`. |
| `meta.gaps` | `wallet.py:122` | Not established: `main/rust/crypto/src/lib.rs:669` (`gaps_of`) exists; the model has no access. |
| `meta.unused_recv` | `wallet.py:122` | Not established; no hit for it in the model. |
| the seal (`idkey`) | `ram.py:72`, `:93` | **Lacks.** `Crypto` (`main/rust/model/src/crypto.rs:396-504`) has no method that derives `m/0x1d'`, and the model has no AEAD. |
| the folder ids | `manager.py:732-739` | Lacks: the rule that gives the next id is at `manager.py:780-784` and beyond (Not established: the rest was not read). |

**The name of the device.** One plain file, no JSON, no seal: `legacy/src/apps/label.py:49-55`
(`open(self.path + "/label")`, `f.read()`; anything else answers `Specter-DIY`) and `:57-62`
(`open(..., "w")`, `write(label)`, no end of line). The label is ASCII and never empty (`label.py:33-35`).
`self.path` is the folder of the app (`legacy/src/app.py:23-24`). Which folder `main.py` gives the apps
(internal flash or the card): Not established. The port has the text (`host.rs:239-243`) and its
default (`host.rs:130-131`), and it refuses an empty one before the prompt (`host.rs:229-237`); it does
not check that it is ASCII.

**The settings.** `<SETTINGS_DIR>/global.settings` (`legacy/src/specter.py:511-513`), JSON, sealed
with `key=self.keystore.settings_key` (`:520`, `:530-533`), loaded in `unlock` right after
`keystore.unlock()` (`:637-648`, also `:560`). The keys of the dict: Not established (`:535-545` shows
`experimental.taproot`). `settings_key` is the PIN's (`ram.py:41-45`: "stored encrypted with PIN
secret"). The port has no settings: in `main/rust/model/src/` the words `settings`, `Global`, `version`
meet only the screen named `settings` (tests at `lib.rs:4546`, `:4662`); what the legacy would keep is
in the variables of the spec (`main/python/specter_harness/spec.py:93-107`).

**When the legacy loads it.** After the PIN: `specter.py:174-191` (`setup`: `keystore.init`, then
`unlock`), `:637-648` (the hosts' settings and the global settings after `keystore.unlock()`). The
wallets are loaded when the apps are initialised with a keystore that has its key (`init_apps`,
`:220-222`; its callers `:284`, `:330`, `:418`, `:424`, `:465`, `:677` — the bodies were not read).

**Can the legacy read a file the port would write?**

- The name: **yes**, where the legacy's folder of the label app is the card — if the port writes the
  text alone, ASCII, with no end of line (`label.py:51-53` keeps every byte, a newline included).
- A wallet: **no, not in step (a).** It would take the two files, in a numeric folder under
  `<fingerprint>/<network>/`, each sealed with `aead_encrypt` under `idkey` — and `idkey` is a private
  key of the device, which the model cannot ask for today and which step (a) does not store. Worse
  than unreadable: the legacy **deletes** a folder it cannot load (`manager.py:749-751`). So a wallet
  written in plaintext in the legacy's layout is lost the day a legacy reads that card.
- The settings: **no.** `settings_key` is the PIN's (step (b)).
- What the port cannot supply in any step without a new seam: the canonical text of a wallet made on
  the device, `unused_recv`, the rule of the ids.

## 4. The plan of the first step (a)

**What the journey asks.** `pc/rust/board/tools/journey.py`:

- `the_registered_wallet_is_kept` (`:1555`): after the power is lost, the PIN, and the words entered
  again (`recover()`, `:1537-1540`), `listwallets` names `Registered`.
- `the_registered_wallet_signs_again` (`:1556-1557`): the device signs a transaction of the coin of
  that wallet (`:1547-1551`). It can only with the descriptor of `Registered` back in the wallet behind
  the seam.
- `the_name_of_the_device_is_kept` (`:1558`): `getlabel` answers the name given before (`:1488`).
- `it_is_the_card_that_keeps_the_wallet` (`:1589-1591`): the first check is true **and** on an empty
  card the wallet is gone (`:1568-1588`). It follows from the first; it is not a fourth property.
- The wallet is `addwallet Registered&wpkh(...)` (`:974`, the descriptor at `:965`): a name and a
  descriptor. Neither is a secret.

**The slice.**

1. **The seam takes a path** (`storage.rs:100-102` doc, `:203-206` the refusal, `:312-314` the test;
   `fat.rs` walks folders). A bare name behaves as today, so every file the port writes now
   (`saves.rs:596-607`, `sdhost.rs:370`, `:410`) is untouched.
2. **One new module of the model** (a name to choose, beside `saves.rs` and `sdhost.rs`) with three
   calls, and nothing else:
   - *write*, hooked at `lib.rs:2409` after `add_wallet` answered `Ok`: `<fingerprint>/<network>/<n>/`
     holds `descriptor` (the text of `:2408`) and `meta` (`{"name": ...}` at least). Plaintext: there
     is no `idkey` to seal with, and neither file is a secret. The id `n`: the smallest free number.
   - *rename* at `lib.rs:2783`, *remove* at `lib.rs:2806`: the folder follows.
   - *load*, after each successful load of a key (`:2319`, `:2331`, `:2383`, `:2387`, `:2388`,
     `:2400`): list `<fingerprint>/<network>/`, take the numeric folders in order, read both files,
     `crypto.add_wallet(name, descriptor)` for each, and set `wallets` to `Default` and the names.
     The fingerprint is asked of the wallet there (`saves.rs:329-331`), never before: a key is loaded
     by then.
3. **The name**: written at the Confirm of `prompt.setlabel` (Not established: the row; not at
   `host.rs:243`), read when the device opens to its host (`lib.rs:2361-2364`, `:2368-2370`), and only
   into `label` when the file is there and not empty.
4. **A card that fails changes nothing and shows nothing**: no wallet, the name by default, the key
   loaded all the same. It is what the legacy does (`manager.py:740-741`, `label.py:54-55`).
5. **The journey**: `pc/rust/board/tools/journey.py:1964-1966` keeps
   `the_pin_set_before_is_the_one_asked_for` alone, and `:1961-1963` says why.

**Files it changes:** `rust/model/src/storage.rs`, `rust/model/src/lib.rs` (hooks only),
`rust/model/src/Cargo.toml`'s module list if a module is added, `rust/board/card/src/fat.rs`,
`rust/board/card/tests/card.rs`, `rust/model/tests/storage.rs` (the `Told`), the tests of section 5,
`rust/board/tools/journey.py` in the worktree of #336. Nothing in `common.rs`, `session.rs` or the
firmware: the card already reaches the model (`common.rs:339-346`).

**What it does NOT do.**

- The PIN verifier (step (b)): `common.rs:297-298` still starts with `pin_set = false`, so the first
  screen after the cycle is the one that chooses a PIN.
- The key at rest (step (c)): no word, no seed, no `idkey` is written or kept.
- The seal of the legacy (`idkey`), the settings (`settings_key`), `gaps` and `unused_recv`, the
  default wallet on the card (the wallet behind the seam makes `Default` at each load,
  `main/rust/crypto/src/lib.rs:704`), wallets made on the device (no descriptor text in the model).
- Erasing the card at `!wipe`: the legacy's wipe does not touch the card (`specter.py:601-603`), and
  `session.rs:399-415` stays as it is.

## 5. The tests

**The tests of the model with `MemoryCard`** (`main/rust/model/tests/storage.rs`; names and first doc
lines read, bodies not read). The double `Told` (`:40`) wraps a `MemoryCard`, can fail at a write or be
corrupt (`:57-64`), starts holding files (`:64`), and gives back every write (`:79`, `:89`).

- `the_saves_write_the_files_of_the_legacy` (`:217`): each save writes the file the legacy names.
- `without_a_card_the_legacy_refuses_as_it_does` (`:253`): no card, the error and no success.
- `a_card_that_fails_shows_no_success` (`:291`): a card failing between the question and the write.
- `a_file_that_is_there_already_is_asked_about` (`:325`): the second save asks; Cancel keeps the bytes.
- `a_range_of_accounts` (`:528`), `the_ways_of_a_range_with_files_there` (`:568`), and tests after
  `:600` whose names were not captured.
- In the unit tests of the seam: `the_memory_card_keeps_whole_files` (`storage.rs:293`) **pins that
  `dir/file.txt` is refused** (`:312-314`): it changes with the slice.

**To add in the model** (each a proof, with the double of `storage.rs`):

1. A wallet added from the host puts `<fp>/<net>/<n>/descriptor` and `meta` on the card, and nothing
   else; the bytes are compared exactly (`Told::writes()`).
2. A second model on the same card, the same words: `listwallets` names the wallet, and the wallet
   behind the seam has it (`add_wallet` reached).
3. Another fingerprint or another network on the card: nothing is loaded, `wallets` is `["Default"]`.
4. An empty card: `["Default"]`; no card: the same, and no screen, no error.
5. Rename and remove: the folder follows; a second model sees the change.
6. The name: set, it is a file; a second model answers it to `getlabel`; before the PIN the answer is
   `error: Device is locked` (`host.rs:199-202`).
7. Every byte written over a whole way (key, wallet, name, rename, wipe) holds none of the words of
   the key: by the exact list of the writes, not by a search.

**The host tests of the device crate** (`main/rust/board/device/tests/`; names read, bodies not
read): `no_byte_left.rs` — `nothing_let_go_of_the_dump` (`:103`),
`the_wipe_lets_the_key_go_wiped` (`:115`), `the_chip_resets_only_after_the_session_is_let_go_of`
(`:154`); `loopback_wallet.rs` (`:88`, `:113`, `:132`: the wallet behind the seam; no `--sd` there).
None builds two sessions over one card today.

- To add: the twin of the journey in a process — one `Fat<FileBlocks>` image, a first `Session`
  (`Model::with_storage`) that loads a key, takes a wallet and a name, `start_over`; the device taken
  back with `Fat::into_device` (`fat.rs:127-131`) as `rust/board/card/tests/card.rs:590-598` does; a
  second `Session` on it: the PIN, the words, and the wallet is named and signs, the name is answered.
  With `AbsentCard` the same way ends with `["Default"]` and `Specter-DIY`.

**The journey.** `KNOWN["power-cycle"]["checks"]` (`pc/rust/board/tools/journey.py:1964-1966`) comes
to hold `the_pin_set_before_is_the_one_asked_for` alone. `known_defect` (`:1971-1979`) accepts a run
whose failed checks are all known and not empty, so the journey stays "known" until step (b), and
`CARD_PROBES` (`:1955`) names it. It runs by hand, on the loopback with `--sd=<image>`: the image is
made by `sdcard.make` (`:1483`), listed by `sdcard.list_` (`:1475`), and the mutant's is another file
(`:1569-1572`).

**A false-success mutant: a write is dropped and `Ok` is answered.**

- The wallet's write: test 1 fails (no write recorded); the twin fails (the second session does not
  name the wallet); the journey fails `the_registered_wallet_is_kept` (`:1555`), so
  `it_is_the_card_that_keeps_the_wallet` (`:1589-1591`) with it.
- The name's write: test 6 fails (`getlabel` answers `Specter-DIY`); the twin fails; the journey fails
  `the_name_of_the_device_is_kept` (`:1558`).
- A load that reads nothing: test 2 and the twin fail.
- One the list above would not catch: a write that lands under the wrong fingerprint or network.
  Test 3 catches it only if it writes under one and loads under the other; it must.

## 6. The risks

**(i) The stories and an empty card.** The stories are replayed in the model
(`main/rust/model/tests/stories.rs:253`, `stories_replay_in_the_model`); nothing in that file builds a
card (`MemoryCard`, `with_storage`, `set_card`: no hit), so each story starts on a `MemoryCard` that
is empty (`lib.rs:822`). Loading from an empty card decides nothing — **but it asks**:
`MemoryCard::present` journals one line, `storage` / `memory card`, the first time it is asked
(`storage.rs:175-181`), and the stories compare the stand-ins they went through with
`main/rust/model/tests/fallbacks.json` (`stories.rs:25-47`; loaded at `:36-40` as an object with
`stories`). How that file is compared (exact list or subset): Not established. So the verdicts of the stories should not move; their
journal may. Tests that set `wallets` or `label` by hand (`lib.rs:4526`, `:4539`, `:4574`, `:4593`,
`:5177`, `:5625`, `:6009`, `:6065`) are why nothing may be loaded at construction.

**(ii) The spec model keeps nothing.** `SpecModel(spec, start, variables)` lives in memory
(`main/python/specter_harness/spec.py:436-440`); the only files it opens are the spec's own
(`:121-160`); its `DEFAULT_VARS` start with `wallets: []` and `label: "Specter-DIY"` (`:96`, `:101`).
If the port came to keep what it does not, the ladder, which says which of the three differs, would
count a class against the spec model wherever a story loads a key after it took a wallet: the port
would name the wallet again, the spec model `Default` alone. There is a precedent in kind — class E
of `research/ladder-classes.md:25` ("the card holds the file the story saved, and the spec model
forgot it") — and it was put on the spec model. Whether any story does both in one run: Not
established (the flows of the spec were not read). The legacy agrees with the port there
(`init_apps` loads the wallets of the key, `specter.py:220-222`).

**(iii) The words of the key.** The journey proves one thing: after the first stop, the image read as
bytes, lower-cased, holds neither the phrase in a line nor the phrase a word a line
(`words_in`, `pc/rust/board/tools/journey.py:1395-1399`; used at `:1511`). It does not look after the
mutant, nor in any other shape (another order, another separator, another encoding, a word a file).
Nothing proves it at the level of the model today. The proof to add is test 7: the exact bytes of
every write. Before the PIN the journey also checks that the wallet behind the seam was asked nothing
(`!status`, `:1533-1534`: `crypto` names at most `phrase` and `is_locked`).

**Others, read.**

- **Never ask the wallet for the fingerprint before a key is loaded**: it counts in `!status`
  (`common.rs:92-93`), and `no_key_was_loaded_before_the_pin` (`journey.py:1534`) reads it twice
  before the PIN (`:1518`, `:1529`).
- **The identity line must not change** between the two starts (`the_identity_is_the_one_of_before`,
  `journey.py:1523`; `Panel::identity`, `common.rs:97-110`), nor the flag `--sd=` (`:1515`).
- **A set of files is not one write.** `Storage::write` promises a file whole or as it was
  (`storage.rs:89-98`; `fat.rs:70-89`); a folder of two files is two writes. A power lost between them
  leaves a folder without its `meta`. The legacy loses every wallet of the session for one such
  folder (`manager.py:740-741`, `:749-751`); the port should drop that folder alone and say so.
- **The legacy deletes what it cannot read** (`manager.py:749-751`): plaintext wallets in the
  legacy's layout do not survive a legacy reading the card.
- **The stop is a kill** (`journey.py:809`, `child.kill()`): every write must be done and unmounted
  when the command that caused it is answered (`Fat` mounts per call, `fat.rs:137-154`).
- **The first screen after the cycle** is the PIN setup until step (b) (`common.rs:297-298`); the
  journey taps Next twice (`pin()`, `:1474`), which is why the four checks can pass before it.
- **The name**: ASCII only in the legacy (`label.py:33`), anything in the port (`host.rs:239`); never
  written empty (`label.py:34-35`; the legacy would answer an empty name, `label.py:51-53`).
- **Case**: FAT matches a name without regard to the case (`storage.rs:100-102`, `fat.rs:291`); the
  legacy writes the fingerprint in lower-case hex (`manager.py:88`).
- **The root directory of the card** has a fixed count of entries on FAT12 and FAT16 (`fat.rs:91-98`):
  one folder per fingerprint at the root is cheap; a file per wallet there would not be.

## 7. Not established

- `main/rust/board/device/examples/loopback/loopback.rs` and `usb.rs`: not read.
- `main/rust/board/card/src/blocks.rs`: not read (the block device; nothing in it names a file).
- Which calls of `fatfs` run the check of the characters of a name (`dir.rs:741-748`), and what
  `create_dir` answers where the folder is there.
- Which row of the flows confirms `prompt.setlabel` (`lib.rs:2744`, `:2764` read its flags).
- Which row of the flows puts `wallets` back to `Default` on the way of the recover screen: in code
  only `lib.rs:2321` and `:2333` do.
- `RealCrypto::load_words` (`main/rust/crypto/src/lib.rs:848-850` calls it): whether it resets the
  wallets; `:704` suggests it builds `Default`.
- The fields of `Wallet` between `main/rust/crypto/src/lib.rs:186` and `:190` (gaps?); whether the
  port's descriptor prints as the legacy's `str(self.descriptor)`.
- The bodies of `add_wallet`, `rename_wallet`, `remove_wallet` (`main/rust/crypto/src/lib.rs:778-820`).
- The rest of `add_wallet` of the legacy (`manager.py:780-...`): the rule of the ids; what `listwallets`
  lists there (watch-only wallets or not).
- The value of `GAP_LIMIT`, `unused_recv` in `legacy/src/apps/wallets/wallet.py:24-39`.
- Which folder `main.py` gives the apps of the legacy (`settings_path`): internal flash or the card.
  The doc of the seam says the legacy saves all on the card (`storage.rs:3-4`); the manager writes
  with `open()` under `root_path` (`manager.py:78-99`, `ram.py:97`).
- The keys of the global settings (`specter.py:535-560`), and the callers of `init_apps`
  (`:284`, `:330`, `:418`, `:424`, `:465`).
- How `fallbacks.json` is compared (`stories.rs:34-124`), and whether any story takes a wallet and
  loads a key again in one run.
- The bodies of `specter.py:174-191` beyond what is quoted (`setup` was read whole; `unlock` of the
  keystore itself, `ram.py`, was not).
- How the ladder attributes a difference to one of the three (only the headings of
  `research/ladder-classes.md` were read).
- `journey.py`: `run` (`:1983`), `pin_and_enter` (`:831`, its body), `DONE` (`:130`) and `PIN` (`:129`,
  their values); `console.py` `LoopbackPort` (`:90`) and its `restart`; the tools' tests of the loopback.
- The bodies of every test named in section 5: only their names and first doc lines were read.
- The bodies of `main/rust/board/firmware/src/main.rs:495-528`.
- Whether the five checks named fail for the reason the lane of #336 says: nothing was run.
