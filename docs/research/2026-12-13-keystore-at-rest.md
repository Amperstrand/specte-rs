# The keystore at rest (#338, steps b and c): the legacy's scheme, the seams of the port, the adversarial tests first

Lane `keystore-design`, READ ONLY, 2026-12-13. Nothing was built or run. No file of the repository, of the oracle or of a judge was touched.

Sources: the port on `origin/main` at `03f1cd8` (read through `git show`), the legacy oracle at `fa39eb7`, the briefs of this handoff, issue #338.

Notation: a path without a tree is the legacy, at the root of the oracle tree. `rust/...` and `spec/...` are the port. In a legacy text quoted below, ` / ` marks a newline.

## 0. What the owner's words decide

> Yes, as the legacy does: the key encrypted under the PIN on internal flash, following its scheme where it can be followed, with adversarial tests first.
>
> Yes: the same file and scheme, so a device upgraded in place keeps its key.

(2026-12-13T20:21Z, the record on #50, comment 7679706499)

Three things follow:

1. The verifier of the PIN is on the **flash of the device**, not on the card. The journey already judges it: its mutant puts an **empty card** in the slot at the second start and still requires the PIN pad (`rust/board/tools/journey.py:1570-1591`, the check `the_mutant_asks_for_the_pin`). The four decisions of `briefs/storage-pin.md` stand; the place changes.
2. The port holds the PIN itself today, in clear, in a variable (section 2.2). That is the opposite of the first decision, and it is the first thing the design changes.
3. **The image of the port is linked on top of the keystore of the legacy** (sections 1.1, 1.8 and 6, Q1 and Q2). The four files can be the legacy's byte for byte. Where the image lives has to be decided first: as the port is linked today, its first flash on a device erases the key it was meant to keep.

## 1. The legacy's scheme, exactly

### 1.1 Where it lives

| fact | where |
|---|---|
| `KeyStore.path = platform.fpath("/flash/keystore")` | `src/main.py:54` |
| `fpath(fname)` is `"%s%s" % (config.storage_root, fname)`; `storage_root` is `""` on the device | `src/platform.py:117-119`, `:130` |
| `/flash` is the internal flash filesystem: sectors 2, 3 and 4 from `0x08008000`, 192 blocks of 512 bytes, 96 KiB | `f469-disco/micropython/ports/stm32/flashbdev.c:80-85` |
| the keystore of a device without a smartcard is `SDKeyStore(FlashKeyStore)`: the first available of `[MemoryCard, SDKeyStore]` | `src/main.py:59-62`, `src/specter.py:156-169`, `src/keystore/flash.py:18`, `src/keystore/sdcard.py` |
| the files sit on a FAT volume made by FatFs (`f_mkfs` with `FM_FAT`: FAT12), made at boot when there is none | `ports/stm32/factoryreset.c:104-119`, `ports/stm32/main.c:235-242` |

The flash map of the legacy's release build (`make disco USE_DBOOT=1`, `build_firmware.sh:19-29`), from `boards/stm32f469xi_dboot.ld`:

| region | address | size | sectors |
|---|---|---|---|
| FLASH_START | `0x08000000` | 16K | 0 |
| FLASH_RSV | `0x08004000` | 16K | 1 |
| **FLASH_FS, the keystore** | **`0x08008000`** | **96K** | **2, 3, 4** |
| FLASH_TEXT, the firmware | `0x08020000` | 1664K | 5 to 21 |
| FLASH_BOOT1, FLASH_BOOT2 | `0x081C0000`, `0x081E0000` | 128K each | 22, 23 |

The filesystem is cached in the CCM RAM at `0x10000000`: a whole sector is copied to RAM, changed there, then erased and written back, at once on a sync or 5 seconds after the last write (`flashbdev.c:188-206`, `:233-274`).

### 1.2 The files of the folder

| file | content | sealed with | written by | read by |
|---|---|---|---|---|
| `secret` | 32 random bytes, **in clear** | nothing | `create_new_secret`, `src/keystore/ram.py:155-163` | `load_secret`, `ram.py:130-138` |
| `pin` | the JSON below, sealed | `secret` | `save_state`, `flash.py:161-172` | `load_state`, `flash.py:49-69` |
| `enc_secret` | 32 random bytes, sealed | `pin_secret` | `_set_pin`, `flash.py:182-186`; `load_enc_secret`, `:142-150` | `load_enc_secret`, `:145` |
| `reckless.<name>` | the words of the key, UTF-8, sealed | `enc_secret` | `save_mnemonic`, `flash.py:227-239` | `load_mnemonic`, `:254-268`; `src/keystore/sdcard.py:110-129` |

The fields of `pin` (`flash.py:163-168`; read at `:58-63`): `pin`, the hex of a 32-byte HMAC or `null`; `pin_attempts_max`, 10; `pin_attempts_left`, the count.

- A missing `pin` file is created empty: `pin: null`, 10, 10 (`flash.py:51-55`, `:71-75`). The defaults are 10 and 10 (`:43-44`).
- Locked means `is_pin_set and _is_locked` (`:96-98`); a PIN is set when the field is not `null` (`:84-86`).
- **Any** exception while loading the file wipes the folder and raises `CriticalErrorWipeImmediately("Something went terribly wrong! / Device is wiped! / <the error>")` (`flash.py:64-69`). The legacy's own tests pin this for a changed `secret` and a changed `pin` file (`test/tests/test_keystore.py:37-80`).

The same seal keeps the files of the SD card, `specterdiy<id>.<name>` (`fileprefix`, `flash.py:208-213`; `src/keystore/sdcard.py:61-93`), and the settings of the device (`settings_key = tagged_hash("settings key", secret)`, `ram.py:151-153`; `src/specter.py:515-532`).

### 1.3 The format of one sealed file

`aead_encrypt(key, adata, plaintext)` (`src/helpers.py:70-82`) writes:

```text
<compact length of adata> <adata> <IV> <ciphertext> <MAC>
```

| part | what it is | where |
|---|---|---|
| the length | one byte here (`compact.to_bytes`, embit `compact.py:5-18`): the keystore passes `adata=b""` (`save_aead`, `ram.py:90`) | `helpers.py:70-73` |
| the IV | 16 random bytes of the TRNG, in front of the ciphertext | `helpers.py:41`, `:49` |
| the cipher | AES-256-CBC, mode 2 of `ucryptolib.aes`; its backend is mbedTLS | `helpers.py:4`, `:12-14`, `:42`; `extmod/moducryptolib.c:171-230` |
| the padding | `80`, then zeros to a multiple of 16; a whole block is added when the data is already a multiple | `helpers.py:45-48` |
| the MAC | HMAC-SHA256 over everything before it, 32 bytes at the end; the module is a usermod | `helpers.py:70-82`; `f469-disco/usermods/uhashlib/uhmac.c:39-57` |
| the keys | AES key `tagged_hash("aes", key)`, MAC key `tagged_hash("hmac", key)` | `helpers.py:70-82` |

Reading (`aead_decrypt`, `helpers.py:85-106`): the last 32 bytes are the MAC; a bad MAC is `Exception("Invalid HMAC")` (`:97`); a short file is `Exception("Invalid length")` (`:102`); unpadding takes the **last** `80` and wants only zeros after it, else `Exception("Invalid padding")` (`:52-67`).

`tagged_hash(tag, data)` is `sha256(sha256(tag) + sha256(tag) + data)` (`helpers.py:33-36`).

The port has this AEAD already, written to the same bytes and tested against files the legacy wrote: `rust/smartcard/src/data.rs:179-290` (`tagged_hash` `:180-186`, `encrypt` `:221-223`), with the fixture `rust/smartcard/tests/fixtures/card-data-legacy.json`.

### 1.4 How the key of encryption is derived from the PIN

| step | the function | where |
|---|---|---|
| the verifier | `HMAC-SHA256(tagged_hash("pin", secret), pin)`, kept in `pin` | `flash.py:177-178`; compared `:127-130` |
| the key that wraps `enc_secret` | `pin_secret = tagged_hash("pin", secret + pin.encode())` | `flash.py:139`, `:179` |
| the key that seals the words | `enc_secret`: 32 random bytes, sealed under `pin_secret` | `flash.py:148`, `:182-186` |

In the words of the brief:

- **The function**: one `tagged_hash`. It is one SHA-256 over `sha256(tag) || sha256(tag) || data`.
- **The salt**: the 32-byte device secret. It is stored **in clear**, in the same folder.
- **The iterations: one. The memory cost: none.** There is no PBKDF2, no scrypt, no Argon2 in the scheme.
- **Said plainly**: who holds the flash holds `secret`, and tests a guess of the PIN with one HMAC-SHA256 (`flash.py:127-128`). The strength of the key at rest is the entropy of the PIN, and nothing else. The comparison `pin_hmac != self.pin` (`:130`) is not constant time.
- The words are sealed under a random `enc_secret`, so a change of the PIN re-wraps 32 bytes and never re-encrypts a key file (`flash.py:184-186`).

Following this scheme is the owner's word. Section 6, Q3, asks whether new keystores may get a stronger derivation later.

### 1.5 How the PIN is verified: the order is the security

`_unlock(pin)`, `flash.py:109-140`:

1. `_pin_attempts_left -= 1`, then `save_state()` **before the PIN is looked at** (`:117-118`). The count is spent whatever happens next, and it is on the flash.
2. If the count is `<= 0`: `self.wipe(self.path)` deletes the folder and `CriticalErrorWipeImmediately("No more PIN attempts! / Wipe!")` is raised (`:120-122`).
3. Any exception in the two steps above becomes `CriticalErrorWipeImmediately` (`:123-125`).
4. A wrong PIN raises `PinError("Invalid PIN! / %d of %d attempts left...")` (`:126-134`).
5. The right PIN puts the count back to the maximum, unlocks, saves, derives `pin_secret` and loads `enc_secret` (`:135-140`).

- Setting a PIN (`_set_pin`, `flash.py:174-188`): the verifier and `pin_secret` are computed, `save_state()` writes the new verifier, `enc_secret` is sealed under the new `pin_secret`, then `_unlock(pin)` runs.
- Changing it (`_change_pin`, `flash.py:157-159`) is `_unlock(old)` then `_set_pin(new)`; the screen asks for the old PIN with a Cancel (`ram.py:351-365`).
- `save_state()` writes the file and reads it back (`flash.py:161-172`).
- **A keystore whose `pin` file holds `null` never asks for a PIN** (`flash.py:84-86`, `:96-98`). `enc_secret` does not exist until the first PIN is set (`:182-183`), so no key file is sealed or read from the flash without a PIN.

### 1.6 The end of the attempts, and the wipe

- Ten attempts (`flash.py:43-44`). The tenth wrong PIN brings the count to 0: the **keystore folder** is deleted (`self.wipe(self.path)`, `flash.py:120-121`, which is `platform.delete_recursively`, `ram.py:126-128`) and the critical error is raised.
- `Specter.handle_exception` catches it: the alert "Critical error, the device will be wiped.", the loader "Wiping the device...", `self.wipe()` (`src/specter.py:125-137`; the loader at `:136`).
- The user's wipe: the prompt "Wiping the device will erase everything in the internal storage!" and "But it doesn't include files stored on SD card or smartcard." (`src/specter.py:598-604`; the title at `:601`). Confirm calls `self.wipe()` (`:606`), which calls `platform.wipe()` (`:624-627`).
- **What `platform.wipe()` erases** (`src/platform.py:360-387`): everything under `/flash` and `/qspi` is deleted (`delete_recursively`, `:283`). On the device both are unmounted (`:376-377`), the internal flash storage is overwritten with random bytes (`os.urandom`, `:378-383`), and the device reboots (`reboot`, `:353`). There MicroPython makes a fresh filesystem when it finds none ("mpy will reformat fs on reboot", `:386`; `ports/stm32/main.c:235-242`).

So the wipe erases the four files of the keystore, every wallet of the legacy (each sealed under `idkey`), its settings and its host configurations (`/qspi/hosts`, `/qspi/global`, `src/main.py:35-36`). **It does not touch the SD card, nor the smartcard.**

### 1.7 What the device shows at a start

`Specter.start` runs `setup` (`src/specter.py:115`, `:174`): `keystore.init` (`:184`), then "unlock with PIN or set up the PIN code", `await self.unlock()` (`:185-186`, `:637-647`).

| the case | what is shown | where |
|---|---|---|
| no PIN yet | "Choose your PIN code", then "Confirm your PIN code", both with the note "Remember these words,they will stay the same on this device."; the loader "Setting up PIN code..." | `ram.py:289-294`, `:322-349` |
| the two differ | the alert "Error!", "PIN codes are different!", then it starts again | `ram.py:348-349` |
| a PIN is set | "Enter your PIN code", the note "Do you recognize these words?", the loader "Verifying PIN code..." | `ram.py:296-300`, `:302-315` |
| a digit is typed | one more anti-phishing word: `HMAC(tagged_hash("auth", secret), the digits typed so far)`, its first 2 bytes mod 2048, a BIP-39 word | `ram.py:165-175`; `src/gui/screens/input.py:297-301` |
| the keypad | shuffled from the TRNG, no feedback on a press | `input.py:226-237`, `:245-247` |
| attempts were spent before | first, once per start, the alert "Warning!", "You only have %d of %d attempts / to enter correct PIN code!" | `ram.py:277-286` |
| a wrong PIN | the alert "PIN error", "Invalid PIN! / 9 of 10 attempts left..." | `flash.py:131-134` |
| the tenth wrong PIN | the alert "Error!", "Critical error, the device will be wiped. / / No more PIN attempts! / Wipe!" | `src/specter.py:133-137` |
| after the PIN | the hosts load their settings, then the first menu, which has "Load key" when a key is saved | `src/specter.py:243-262`, `:643-645` |

**The key is not loaded by the PIN.** After the PIN the legacy shows its first menu. "Load key" opens the list "Select a file" ("Internal storage", then the names), and the choice loads the words (`src/specter.py:278-285`, the alert "Key is loaded!"; `flash.py:270-292`).

The texts are in the spec of the port, which recorded them: the states `pin.setup.choose`, `pin.setup.confirm`, `pin.enter`, `pin.change.old`, `alert.pin_attempts_warning`, `alert.critical_wipe` and `prompt.wipe`, and the stories `onboarding.recover_wrong_pin`, `pin.wrong_until_wipe`, `wipe.confirm` (`spec/flows/core.json`, `spec/stories/legacy_v1.json`).

### 1.8 What cannot be followed in Rust, and why

1. **The container of the files: a FAT12 volume inside the Virtual Filesystem of MicroPython.** `pyb.Flash()` (`ports/stm32/storage.c:258-263`), `open`, `os.ilistdir`, `os.remove` and `os.sync` (`src/platform.py:267-269`) have no equivalent in the port: it has **no filesystem on its internal flash**, and no driver for it in use (section 2.3). The *content* of the four files can be followed byte for byte. The *container* has to be built.
2. **The place of the image.** The legacy puts its code at `0x08020000` so that an upgrade leaves the filesystem alone. The port is linked at `0x08000000` over 2048K (`rust/board/firmware/memory.x`), which covers sectors 2 to 4 and the two sectors of the legacy's bootloader.
3. **The sector cache.** The legacy writes a block into a RAM copy of its whole sector and erases and rewrites the sector later (`flashbdev.c:188-274`). `fatfs` in the port hands each block to `BlockDevice::write` (`rust/board/card/src/blocks.rs:41`). A device over NOR flash has to read, modify, erase and write the sector itself, 16 KiB or 64 KiB.
4. **The wipe by reboot.** The legacy overwrites with random bytes and lets MicroPython reformat at the next boot. The port has to erase sectors 2 to 4 itself, before its reset (`rust/board/firmware/src/main.rs:711-715`). Nothing of MicroPython runs after it.
5. **The primitives.** `ucryptolib.aes` and the `hmac` usermod are MicroPython's. The port's copy of the AEAD is in `specte-smartcard`, which the firmware does not link (`rust/board/firmware/Cargo.toml`).
6. **Time.** Erasing or programming the internal flash while the code runs from it stalls the core. The legacy hides it behind its loaders. The port meets the same stalls (section 6, Q9).
7. **What need not be followed to stay compatible**: the non-constant-time compare (`flash.py:130`). The port compares in constant time (`rust/smartcard/src/channel.rs:67-76`). The file does not change.

## 2. The seams of the port

### 2.1 What exists

| the seam | what it is | where |
|---|---|---|
| `Storage` | the card: `present`, `list`, `list_dir`, `exists`, `read`, `write`, `remove`. A name is a bare file name or a path `folder/file`. `write` promises whole-as-before or whole-as-written | `rust/model/src/storage.rs:92-149` |
| who holds it | `storage: Box<dyn Storage>` in the `Model`, beside `crypto`, `smartcard`, `random` and `clock` | `rust/model/src/lib.rs:724-733` |
| the constructors | `with_storage`, `with_random_bytes`, `with_smartcard`, `with_parts` | `lib.rs:851-978` |
| `Fat<B: BlockDevice>` | a FAT volume behind `Storage`: a write goes to a temporary name, the old file is removed, the new one is renamed | `rust/board/card/src/fat.rs:70-114`, `:235-266` |
| `BlockDevice` | `block_size`, `blocks`, `read`, `write`, `present`, `acquire`, `release` | `rust/board/card/src/blocks.rs:15-42` |
| `Crypto` | the wallet of the model: `load_kept`, `phrase`, `load_mnemonic`, `lock`, `unlock`, `is_locked` | `rust/model/src/crypto.rs`; `rust/crypto/src/lib.rs:844-885` |
| the real wallet today | `load_kept` refuses: "No storage on this device: load the key from words" | `rust/crypto/src/lib.rs:860-864` |
| the stand-ins of the card | `MemoryCard`, `AbsentCard`: each says in the journal what it is | `rust/model/src/storage.rs:158-183`, `:284-299` |
| the card of the loopback | `--sd=<image>`: `FileBlocks::open`, then `Fat`, behind a wrapper that makes the Nth write fail (`--sd-fail=`) | `rust/board/device/examples/loopback/common.rs:250-298` |
| the randomness | `RandomBytes` of the model (its keypads); on the board one TRNG is shared | `rust/board/firmware/src/entropy.rs`, `rust/board/firmware/src/main.rs:549` |

### 2.2 The gap: the port holds the PIN itself

- The model keeps the PIN **in clear** in its variable `pin`: `self.set("pin", Var::Str(p.clone()))` (`rust/model/src/lib.rs:2089-2090`).
- It verifies by comparing strings: the row `correct` is taken when the PIN typed equals `str_var("pin")`, the row `wrong` otherwise (`lib.rs:1655-1658`).
- `pin`, `pin_tmp` and `pin_input` are among the variables that hold a secret for a time (`SECRET_VARS`, `lib.rs:2577-2591`); they are put back at a wipe (`forget_secrets`, `:2596-2610`).
- The count is a variable the model decrements itself: `attempts_left` is set to the maximum at `:2092` and to one less at `:2785`.
- Nothing survives a start. The firmware builds the model with `pin_set` false and `first_boot` true (`rust/board/firmware/src/main.rs:485-488`; `common.rs:295-298`). `!wipe` answers "nothing is stored, so there is nothing to erase" and starts over (`rust/board/device/src/session.rs:29-33`, `:399-415`).
- "Save key" to the internal flash keeps **the name only**: `keep_key_files` adds it to the variable `key files` and writes no file (`lib.rs:2287-2311`).

This is the opposite of the first decision ("a verifier of the PIN, never the PIN"). The keystore has to own the PIN and the count.

### 2.3 How the firmware reaches its internal flash today

**It does not write it, and no file of the firmware crate erases or programs it.** It only reads the image, memory-mapped, to compute the CRC of `!identity`: `FLASH = 0x0800_0000`, `FLASH_BYTES = 2 MiB` (`rust/board/firmware/src/image.rs:20-22`). The firmware crate has no flash module (`main.rs`, `entropy.rs`, `image.rs`, `slot.rs`, `identity.rs`, `gm65.rs`).

The driver is already in a crate the firmware links, unused: `embassy-stm32` 0.6.0 (`rust/board/Cargo.toml:23`), in the file `src/flash/f4.rs` of that crate: `erase_sector` (`:99`), `blocking_erase_sector` (`:125`), `write` (`:78`), `blocking_write` (`:83`). Its test carries the sector table (`:298-369`), which agrees with the linker script of the legacy: sectors 0 to 3 of 16 KiB, 4 of 64 KiB, 5 to 11 of 128 KiB. The file is behind the cfg `flash_f4` (`src/flash/mod.rs:4-8`, `:108`). **Not verified**: that the feature `stm32f469ni` of the board turns that cfg on (the `build.rs` of the crate was not read).

The size is the second constraint. The wallet image at the board's profile is 1,585,832 bytes, with 511,228 free (`rust/board/README.md:189`). A build with the full tables does not fit at all (`:262-292`). Whatever the keystore adds is measured against that table.

### 2.4 The seams to use, and the one to add

**The container: `BlockDevice`, `Fat` and `Storage` as they are.** A `BlockDevice` over sectors 2 to 4 (192 blocks of 512 bytes) makes `Fat<B>` the same FAT12 volume the legacy mounts. The files are then `keystore/secret`, `keystore/pin`, `keystore/enc_secret` and `keystore/reckless.<name>`: names of the seam (`rust/model/src/storage.rs:103-111`). `Fat::write` gives each of them the promise a loss of power needs (`rust/board/card/src/fat.rs:70-99`).

This `Storage` is **not** the one the model is given today. That one is the card: its errors speak of a card that is not present (`storage.rs:55-69`). The keystore is not removable, and it must never be reported as a card that was pulled.

**The keystore: one trait to add, beside `Crypto` and `Storage`.** None of the three seams carries it:

- `Storage` is the card. Its contract is files by name, with the errors of a card.
- `Crypto` is the wallet. The wallet is asked nothing before a key is loaded (`!status` counts what it was asked), and the wallet has no PIN.
- `Smartcard` is the Java Card (`rust/model/src/smartcard.rs:1-17`).

```rust
/// The keystore at rest: the folder /flash/keystore of the legacy, on the flash of the device.
pub trait KeyStore: Send {
    /// Read once at the start: fresh (no PIN), locked (a PIN is set), or corrupt.
    fn open(&mut self) -> Result<Opened, KeystoreError>;
    /// Spends one attempt before the PIN is looked at, as the legacy does.
    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError>;
    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError>;
    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError>;
    /// reckless.<name>: the words, or why not.
    fn load_words(&mut self, name: &str) -> Result<Zeroizing<String>, KeystoreError>;
    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError>;
    fn files(&mut self) -> Result<Vec<String>, KeystoreError>;
    fn remove(&mut self, name: &str) -> Result<(), KeystoreError>;
    /// Erases the folder, and everything beside it in the filesystem.
    fn wipe(&mut self) -> Result<(), KeystoreError>;
}
```

`Attempt` is `Verified`, `Wrong { left, max }`, `Exhausted` or `Corrupt`. `Opened` is `Fresh`, `Locked { left, max, files }` or `Corrupt`. The PIN goes in by reference and is dropped at the return: the model never keeps it. The random bytes (the device secret, `enc_secret`, the IVs) are an argument of the implementation, as the smartcard data takes them (`rust/smartcard/src/data.rs`), so nothing in the keystore reaches for randomness itself and every test is deterministic.

Three implementations, the pattern of the card:

- **`FlashKeyStore<S: Storage>`**: the four files of the legacy through a `Storage`. `no_std` and `alloc` only, so it is tested on the host and linked in the firmware. This is the product code.
- **`MemoryKeyStore`**: the same logic over files in RAM, for the story suites that need a keystore without an image. It says what it is in the journal, as `MemoryCard` does.
- **`AbsentKeyStore`**: the device of today. It answers `Fresh` and keeps nothing. It **says so in the journal** at every PIN set: a success screen must never stand for nothing written (`rust/model/src/storage.rs:161-167`).

### 2.5 The stand-in of the loopback: a genuine virtual peripheral

The keystore takes the shape the card already has, one level lower, so that **the same code runs on the host and on the board**:

```rust
/// What NOR flash can do: erase one sector (2, 3 or 4), program bytes, read.
pub trait Sectors {
    fn erase(&mut self, sector: u8) -> Result<(), Error>;
    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), Error>;
    fn read(&mut self, address: u32, into: &mut [u8]);
}
```

| the piece | the host | the board |
|---|---|---|
| `Sectors` | `ImageSectors`: a **file of 96 KiB** (`--flash=<image>`), the bytes the board has. Erase sets a sector to `FF`; programming can only clear bits, as on NOR. `--flash-fail=N` loses the power at the Nth erase or program: nothing more is written | `EmbassySectors`: the driver `embassy_stm32::flash::Flash`, in a new file `rust/board/firmware/src/flash.rs` (none exists today) |
| `BlockDevice` | `NorCache<E: Sectors>`, in `rust/board/card` beside `Fat`: a read comes straight from the sector; a write goes into a RAM copy of one sector (16 or 64 KiB); `release` erases and programs a dirty sector. The heap of the firmware is in SDRAM (`main.rs:595`) | the same file |
| `Storage` | `Fat<NorCache<ImageSectors>>` | `Fat<NorCache<EmbassySectors>>` |
| `KeyStore` | `FlashKeyStore` over it | the same |

It is deterministic: the same commands leave the same file, and a test compares it with a golden image. It is honest about the two things a directory hides: the sector, and the window of a power cut.

A directory of files, as the simulator of the legacy uses (`storage_root` is a directory there, `src/platform.py:122-130`), could be a second stand-in for debugging. It is not recommended as the stand-in of record.

The loopback then takes `--flash=<image>` beside `--sd=<image>`. With no `--flash`, the device gets `AbsentKeyStore` and is what it is today.

## 3. The threat model, and the adversarial tests first

### 3.1 The threat model

The assets: the words of the key, the PIN, the count of attempts, and the device secret (it seals the wallets of the legacy under `idkey`, `ram.py:72`; it makes the anti-phishing words; it keys the data of the smartcard).

| # | the attack | what must hold |
|---|---|---|
| T1 | **The device is stolen or dumped while off** (a readout of the flash, the chip opened). | Nothing in the flash gives the words without the PIN: they are sealed under `enc_secret`, which is wrapped under the PIN. With `secret` in clear a guess costs one HMAC (1.4): the PIN is the whole secret. The readout protection of the chip is the owner's setting; this design does not change it. |
| T2 | **Guessing with the device in hand.** | Ten wrong PINs at most, ever, unless the keystore is wiped. The count is on the flash before the PIN is looked at. Only the right PIN or a wipe puts it back. |
| T3 | **Tampering with the files**: a bit flipped, a file cut short, a file of another device. | Fail closed. A bad `secret` or `pin` at the start wipes the keystore, with the critical alert of the legacy. A bad `enc_secret` or `reckless.*` loads no key. Never a half key. Never a start without the PIN. |
| T4 | **A keystore without a PIN** (`pin: null`). | The legacy starts with no PIN then, and nothing can be saved to or read from its flash. The port does the same. And the port must never *become* such a keystore by accident: a lost `pin` beside key files is corrupt, not fresh (test L). |
| T5 | **Replay**: an older copy of the folder put back after the attempts were spent; or an old `pin` beside a new `enc_secret`. | The legacy accepts a whole older folder, and the attempts come back: nothing counts monotonically (section 6, Q4). On a mixed one the legacy is stuck; the port wipes (section 6, Q5). |
| T6 | **A loss of power in the middle of a write**: the count, a new PIN, a key saved. | Whole as before, or whole as new, or fail closed. Never a file that is half of each. Never a keystore that comes up **without** its PIN while key files are there. |
| T7 | **The host, the camera or the card before the PIN.** | No request is answered and no screen of a request opens until the PIN is set or verified (`host_closed`, `rust/model/src/lib.rs:790`, `:985-1003`). The wallet is asked nothing. |
| T8 | **Leakage**: the console, the journal, `!status`, `!identity`, the lines of the boot, the card. | No byte of the words, the PIN, `secret`, `enc_secret` or `pin_secret` anywhere. The model does not hold the PIN once it was verified. |
| T9 | **A wipe that does not wipe.** | After the user's wipe and after the tenth wrong PIN, sectors 2 to 4 hold nothing of the keystore, and the RAM holds no word (`rust/board/device/tests/no_byte_left.rs`). |
| T10 | **A downgrade**: the legacy firmware runs after the port. | The port writes only files the legacy reads, and nothing in a folder of the legacy's layout: the legacy deletes a wallet folder it cannot load (`src/apps/wallets/manager.py:743-751`). |
| T11 | **The card and the smartcard.** | Out of scope. The wipe leaves them (`src/specter.py:598-604`). The files `specterdiy` of the card follow the same seal, and are not designed here. |
| T12 | **Fault injection, glitching, a cold boot attack on the RAM.** | Out of scope: the legacy has no countermeasure, and none is designed here. |

### 3.2 The adversarial tests, first

Each test: its name, what the attacker does, what must happen. The golden folder is the fixture of slice S0: written by the legacy's own code from fixed random bytes.

| # | the test | what the attacker does | what must happen |
|---|---|---|---|
| A | `legacy_keystore_is_read_by_the_port` | nothing: the golden folder of the legacy | `open` is `Locked`. The PIN of the fixture verifies. The words load. The fingerprint is the one the legacy computed. One byte of drift in the format fails the test. |
| B | `port_keystore_is_read_by_the_legacy` | nothing: the reverse | Given the same fixed random bytes, the port writes the four files **identical** to the golden ones. The recorded answer of the legacy's own code to the files of the port (it unlocks, the same words) is part of the fixture. |
| C | `a_wrong_pin_spends_one_attempt_and_releases_nothing` | a wrong PIN | The alert "PIN error", "Invalid PIN! / 9 of 10 attempts left...". The count is on the image: a new model on the same image sees 9. `fingerprint`, `xpub`, `sign` and the phrase are each refused, as on a locked device. No word in any event. No file changed but `pin`. |
| D | `the_count_is_spent_before_the_pin_is_checked` | a wrong PIN, then the power is lost before the alert | At the next start the count is one less. The injector stops after the write of `pin`. |
| E | `the_tenth_wrong_pin_erases_the_keystore` | ten wrong PINs | The tenth shows the critical alert. OK gives "Choose your PIN code". The 96 KiB of the image hold no byte of the words, of the PIN or of `enc_secret`: the files are gone. The words do not load. The host is refused. |
| F | `a_truncated_keystore_fails_closed` | each of the four files cut short: to 0, 1, 31, 32 and 33 bytes, and to one byte less than its length | `open` is `Corrupt`. The keystore is wiped and the device starts as new, with the legacy's alert "Something went terribly wrong! / Device is wiped!". No word is shown. No key is loaded. |
| G | `a_corrupted_keystore_fails_closed` | one bit flipped, at the first and the last byte, in `secret`, in `pin`, in `enc_secret`, in a key file | In `secret` or `pin`: as in F (the legacy: `test/tests/test_keystore.py:37-80`). In `enc_secret` or a key file: the PIN is asked, the PIN verifies, and the key does not load; the error of the legacy is shown; no partial word. |
| H | `a_substituted_keystore_is_another_device` | the whole folder of another device; then only its `pin`, beside the `secret` of this device | The whole folder is simply that device's keystore: its PIN is asked and its keys load, as on the legacy (nothing binds the folder to the chip). The mixed one has a bad MAC: as in F. |
| I | `a_replayed_keystore` | an older copy of the whole folder, after the attempts were spent; then an old `pin` beside a new `enc_secret` | The whole copy is accepted and the attempts are back: the behaviour of the legacy, stated (section 6, Q4). The mixed one fails closed: the keystore is wiped with the critical alert, never a loop on an error (section 6, Q5). |
| J | `a_keystore_without_a_pin` | `pin: null`, with and without key files | No PIN is asked, as on the legacy. No key loads. A save to the internal flash is refused, with the text the legacy shows (to be recorded from its simulator first). |
| K | `the_wipe_erases_the_keystore` | Settings, "Wipe the device", Confirm; then `!wipe` | The first screen is "Choose your PIN code". Sectors 2 to 4 hold nothing of the keystore. The card is untouched: the folder `specte-rs/` of step (a) is still there. |
| L | `a_power_cut_in_the_middle_of_a_write` | the injector stops after each block of each write: a wrong PIN, the first PIN, a change of PIN, a save of a key, the wipe. Then the model is built again on the image | Every time: the folder is whole as before, or whole as new, or `Corrupt` (wiped, the critical alert). Never a half file under its name. **A missing `pin` beside an `enc_secret` or a key file is `Corrupt`, never `Fresh`.** The PIN that works is the old one or the new one; with each, the words load or the keystore is reported wiped. |
| M | `the_wallet_is_asked_nothing_before_the_pin` | a start on a keystore with a PIN; requests of the host, a frame of the camera, a card in the slot; a wrong PIN | The counting wallet of the tests sees no call until the right PIN. Every request is refused with the line of a closed device. No screen of a request opens. |
| N | `no_byte_of_a_secret_leaves` | the whole flow: the start, a wrong PIN, the right PIN, a load, a save, a signature, a wipe | Every line of the console, `!status`, `!identity`, the lines of the boot, the journal and every file written to the card is searched for the words, the PIN, `secret`, `enc_secret` and `pin_secret`: nothing. After `start_over` the RAM holds none (the pattern of `no_byte_left.rs`). |
| O | `the_model_never_holds_the_pin` | the PIN is typed | After `Action::Pin`, no variable of the model and nothing in `snapshot()` holds the PIN in clear. `pin` leaves `SECRET_VARS`, because it is no longer kept. |
| P | `spent_attempts_are_warned_of_once` | a keystore with 3 attempts left | The first start shows "Warning!", "You only have 3 of 10 attempts / to enter correct PIN code!", then "Enter your PIN code". After the right PIN the count is 10, and the warning is not shown again (`spec/flows/core.json`, the transitions 1, 3 and 8). |
| Q | `the_files_the_port_writes_are_the_files_of_the_legacy` | nothing | With fixed random bytes, the first PIN and a save of a key write the bytes of the golden files: `pin`, `enc_secret`, `reckless.<name>`. The IVs come from the fixed source. |
| R | `a_fresh_or_erased_flash_is_a_fresh_device` | an image of `FF` only: a new chip, or the state after a wipe | The filesystem is made, the folder is absent, `open` is `Fresh`, and the first screen is "Choose your PIN code". |

Where they run: A, B, F, G, H, I, J, O, P and Q in the tests of `specte-model` (`rust/model/tests/keystore.rs`); C, D, E, K, L, N and R through the loopback on an image (`rust/board/device/tests/`), where the stop of the injector is the loss of power; M with the counting wallet of `rust/model/tests/`. The existing judges stay as they are: `rust/model/tests/{key_files.rs,kept.rs,stories.rs,session_authz.rs,no_byte_left.rs}`, `rust/board/device/tests/{kept.rs,no_byte_left.rs,session_authz.rs}`, `rust/crypto/tests/session_authz.rs`.

## 4. The slices

Each one lands green on its own. The tests come first in each. No slice touches a file that judges, except where it is said.

| slice | what it adds | the test that proves it | the files |
|---|---|---|---|
| **S0** | **The golden folder, written by the legacy's own code.** A script is run by hand on the simulator of the legacy (a directory is its `storage_root`), with `get_random_bytes` replaced by a fixed sequence: the folder `keystore/`, and a JSON file with the fingerprint, the count of attempts after the run and the digest of the words. It is committed under `rust/model/tests/keystore-of-the-legacy/`, with a README that names the legacy commit and the script. The same script is run by hand on the files the port writes (S3), and the answer of the legacy is recorded in the same JSON: that is test B. | A and B use it | `rust/model/tests/keystore-of-the-legacy/` (new) |
| **S1** | **The AEAD reaches a crate the firmware links.** The functions of `rust/smartcard/src/data.rs` and `channel.rs` (`tagged_hash`, `encrypt`, `decrypt`, `aead_encrypt`, `aead_decrypt`, `ct_eq`) move to a `no_std` crate the firmware already links, and `specte-smartcard` re-exports them. The default is `specte-model`; if `rust/wallet` already carries SHA-256 and HMAC for the firmware, that is the better home (not verified). | `rust/smartcard/tests/card_data.rs` unchanged, against the files the legacy wrote. New unit tests: a sealed empty file, a sealed 32-byte file, a flipped bit, a short file | `rust/smartcard/src/{data.rs,channel.rs,lib.rs}`, `rust/smartcard/Cargo.toml`, `rust/model/{Cargo.toml,src/lib.rs}`, the new module |
| **S2** | **The virtual peripheral.** `Sectors`, `ImageSectors` over a 96 KiB file (erase is `FF`, programming clears bits, `--flash-fail=N`), and `NorCache<E>` behind `BlockDevice`. | Each write stops at every block: the file is whole as before or whole as new (the pattern of `fat.rs:88-89`). A program that would set a bit is refused. The 192 blocks map to sectors 2, 3 and 4, and to no other address | `rust/board/card/src/{nor.rs,lib.rs}` (the module is new), `rust/board/card/tests/nor.rs` |
| **S3** | **`KeyStore` and `FlashKeyStore`**: the files, the PIN, the count, the wipe. No model yet. | A, B, F, G, H, I, J, Q and R of section 3.2 | `rust/model/src/{keystore.rs,lib.rs}`, `rust/model/tests/keystore.rs` |
| **S4** | **The model asks the seam.** `Model` gets `keystore: Box<dyn KeyStore>`, a field beside `storage` (`lib.rs:731`). At the start, before the first row is taken, the model reads `open()` and sets `pin_set`, `attempts_left`, `attempts_max`, `key_saved` and `key files` from it: the rows 0 to 2 of the boot then choose the screen as they do today. In `find_transition`, a row `correct` or `wrong` under `Action::Pin` is chosen by the answer of `verify()`; `Exhausted` takes the row of `alert.critical_wipe`. The variable `pin` is no longer written (`lib.rs:2088-2090`); `attempts_left` is what the seam says. `pin.setup.confirm` calls `set_pin`; `pin.change.old` calls `change_pin`. The rows that start the device over (the OK of `alert.critical_wipe`, the Confirm of `prompt.wipe`) call `wipe()` first. The constructors without a keystore give `AbsentKeyStore`. | O and P; the part of C and M that is the model's; every story and every existing test of the model, unchanged with `AbsentKeyStore` | `rust/model/src/lib.rs` (`:705-737`, `:916-978`, `:1655-1658`, `:2002-2004`, `:2088-2094`, `:2292-2311`, `:2386-2393`), `rust/model/tests/keystore_model.rs` |
| **S5** | **The loopback keeps its keystore.** `--flash=<image>` and `--flash-fail=N` in `build_device`; without them, `AbsentKeyStore`. | C, D, E, K, L, N and R at the level of the device. `rust/board/device/tests/loopback_keystore.rs` runs the loopback twice on one image: the PIN is set in the first, and asked in the second | `rust/board/device/examples/loopback/{common.rs,loopback.rs}`, the test |
| **S6** | **The firmware writes its internal flash.** `rust/board/firmware/src/flash.rs` (new): `EmbassySectors` over the flash driver of the HAL, the mount or the making of the filesystem at boot, and the erase of sectors 2 to 4 before the reset. `Board` gets one hook for the wipe, so that `!wipe` erases before `Flow::Reset` (`rust/board/device/src/session.rs:399-415`). A line of the boot says what the keystore is (`fresh`, `locked` with its count, or `corrupt`) and nothing more. | The logic is proved on the host by S2 and S3. On the board the proof is the run at the bench of the owner (the peripherals stay virtual until then). Until then: the image links, and its size is added to the table of `rust/board/README.md:186-192` | `rust/board/firmware/{src/flash.rs,src/main.rs,Cargo.toml}`, `rust/board/device/src/session.rs`, `rust/board/README.md` |
| **S7** | **Step (c): the key at rest.** "Save key", "Internal flash" writes `reckless.<name>` for real: the row to `alert.key_stored` calls `save_words` with the words the wallet gives only now. "Load key" loads the words after the PIN: `wallet_before` (`lib.rs:2409`) hands the words of the keystore to the wallet, in place of the `load_kept` that refuses (`rust/crypto/src/lib.rs:860-864`). `key files` comes from the keystore at the start, so "Load key" is on the first menu after a power cycle. **The key is not loaded by the PIN**: the legacy does not load it, and the first menu after the PIN is `menu.init`. | K and L again, with a key. A save writes the golden bytes (Q). After a start on the same image the key loads from the flash and signs, with no words typed | `rust/model/src/lib.rs` (`:2287-2311`, `:2409`), `rust/model/src/keystore.rs`, `rust/crypto/src/lib.rs`, `rust/model/tests/keystore_model.rs`, `rust/crypto/tests/` |

**Which slice closes what.**

- **Step (b) is closed by S1 to S5.** The last failing check of the journey `power-cycle` is `the_pin_set_before_is_the_one_asked_for` (`rust/board/tools/journey.py:1557`: the first screen of the second start begins with "Enter your PIN"), and `KNOWN["power-cycle"]` names that check alone (`:1992-1999`). With S5 the verifier is in the image of the flash, not in the image of the card: the journey passes with its mutant (the empty card), and the PR removes the `KNOWN` entry. The journey fails on an entry that outlives its defect (`:2016-2018`, `:2038`), so the removal is not optional.
- **Step (c) is closed by S6 and S7**: the words are in the flash, under the PIN, in the files of the legacy; the device loads them from there after a start.
- S6 needs the decision of Q1 first on a device that runs the legacy today. On a board the owner flashes with the port already, S6 can land with the image where it is.

Two costs to count before S4:

- **The journal.** `AbsentKeyStore` says in the journal that a PIN was set and nothing was kept. The journals of the recorded stories are judged (`rust/model/tests/fallbacks.json`), so the line of the stand-in is a change to a file that judges: it goes through the procedure for protected verification changes, as the lines of `MemoryCard` and `AbsentCard` did.
- **The size.** S1 moves code the wallet image already carries (SHA-256, HMAC) and adds AES-CBC; S2 adds the sector cache; S3 and S4 add the keystore. Each PR reports its bytes in the table of the README.

## 5. What a user sees, and what the spec carries today

### 5.1 What a user sees

| the moment | the screen |
|---|---|
| a new device, or after a wipe | "Choose your PIN code", "Confirm your PIN code", the note "Remember these words,they will stay the same on this device." |
| every later start | "Enter your PIN code", the note "Do you recognize these words?", one anti-phishing word per digit, on a shuffled keypad |
| a wrong PIN | "PIN error", "Invalid PIN! / 9 of 10 attempts left..." |
| the tenth wrong PIN | "Critical error, the device will be wiped. / / No more PIN attempts! / Wipe!", then "Wiping the device...", then "Choose your PIN code" |
| after the PIN | the first menu: "Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings" |
| "Load key" | "Select a file": the names saved on the internal storage, then the names on the card, and "Cancel"; the choice gives "Success!", "Your key is loaded." |
| a key saved | Settings, "Flash & SD card storage", "Save key", "Internal flash", "Enter a name for this seed", then "Success!", "Your key is stored now. / / Name: <name>" |
| the wipe | "Wiping the device will erase everything in the internal storage!", Cancel or Confirm |

The port shows all of it today, from the spec, with nothing behind it: after a start it is always "Choose your PIN code", and a save to the internal flash keeps a name and no file.

### 5.2 What the spec carries, and what would have to change

Nothing below is changed by this lane.

| the file that judges | what it carries for a start with a keystore | what would have to change |
|---|---|---|
| `rust/model/spec.json`, `spec/flows/core.json` | the defaults `pin_set` false, `attempts_left` 10, `attempts_max` 10, `first_boot` true; the rows 0 to 2 of the boot (no PIN: `pin.setup.choose`; a PIN with attempts spent: `alert.pin_attempts_warning`; a PIN: `pin.enter`); the rows 8 to 10 of `pin.enter` (`correct`, `wrong` above one attempt, the critical wipe at one); the row 12 (the OK of the critical alert starts the device over) | Nothing. The variables are already those of the keystore; S4 makes them true |
| `spec/flows/keys.json`, `spec/menus.json` | `storage.flash`, `storage.media`, `storage.name`, `storage.select_file`, the alerts of a key stored and loaded; the first menu with "Load key" always visible (`menus.json:44-49`, a quirk of the legacy) | Nothing for S4 to S7 as designed: "Load key" stays visible, and the list says "No files found" where there is none |
| `spec/stories/legacy_v1.json`, `spec/stories/divergences_v1.json` | `onboarding.pin_mismatch`, `onboarding.recover_wrong_pin`, `settings.change_pin`, `wipe.cancel`, `wipe.cancel_no_key`, `wipe.confirm`, `pin.wrong_until_wipe`, `storage.flash_key_deleted`, `divergence.storage_delete_cancel`: all from a fresh device, judged on variables | Nothing: they pass with `AbsentKeyStore`, as today. New stories for a start on a keystore (a wrong PIN after a power cycle, the warning of spent attempts, a key loaded from the flash) need a way to say in a story which keystore the device starts with: a field of the story, read by `rust/model/tests/stories.rs` and `tools/run_stories.py` |
| `rust/board/tools/journey.py` | the journey `power-cycle` (`:1442-1593`) and its mutant | The PR of S5 removes `KNOWN["power-cycle"]` (`:1992-1999`). The journey gives the words again after the PIN today (`:64-71`): a new check for step (c), "the key is loaded from the internal storage, with no words typed", is a change to a file that judges |
| the tests of the model, of the device and of the wallet | the list at the end of section 3.2 | Nothing. They must stay green with `AbsentKeyStore` |

Not established in this pass, to read before S4: whether the message of `alert.critical_wipe` in `rust/model/spec.json` is one literal text (the tenth wrong PIN) or a variable. The legacy has a second text, for a corrupt keystore ("Something went terribly wrong! / Device is wiped!"). If the state has the one literal, the corrupt case needs a variable or a row of its own, in a file that judges.

## 6. Open questions for the owner

Only those the document cannot answer. Each has a default: what the lane does unless the owner says otherwise.

| # | the question | the default |
|---|---|---|
| **Q1** | **Where does the image of the port live?** Today at `0x08000000`, over 2048K (`rust/board/firmware/memory.x`): on top of sectors 2 to 4, where the legacy keeps its keystore, and of the sectors of its bootloader. The flashing command of the README writes the image at `0x08000000`, which erases the sectors the image covers (`rust/board/README.md:487`, `:613-617`). **So the first flash of the port, on a device that runs the legacy, erases the key.** The legacy puts its code at `0x08020000` for this reason. | Move the image to the place of the code of the legacy: `0x08020000`, 1664K. At the board's profile that leaves 119,224 bytes for the wallet image (1,705,056 less 1,585,832). The start of the chip (sector 0) needs a small stub that hands over to the image. Sectors 1 to 4 stay as the legacy left them. |
| **Q2** | **How does a device "upgraded in place" get the image?** The release build of the legacy carries a secure bootloader with readout and write protection on (`build_firmware.sh:31-39`; its source is not in the oracle tree). On a chip with the readout protection on, writing over SWD means a mass erase first, and the keystore is gone before the port runs. | The promise holds for devices flashed over SWD without the readout protection (the boards of the owner), with Q1. A path through the bootloader of the legacy (its signed upgrade file) needs the signing key of the owner and a decision of the owner; it is not this lane's. |
| **Q3** | **A stronger derivation of the key from the PIN, for new keystores?** The derivation of the legacy is one SHA-256, with the device secret in clear: a guess costs one HMAC. | Follow the legacy byte for byte now, as the owner said, and say it plainly in the README of the board. A stronger derivation means another format of the file, which breaks "the same file and scheme": the owner's call, later. |
| **Q4** | **The attempts can be rewound.** An older copy of the whole folder, put back, brings the ten attempts back. Nothing in the legacy counts monotonically. | As the legacy. No counter now: a counter in another sector is a second thing to keep safe, and the legacy would not keep it. |
| **Q5** | **A loss of power during a change of the PIN.** The legacy writes the new verifier first and `enc_secret` after (`flash.py:174-188`). Between the two, the new PIN verifies and `enc_secret` does not open: the legacy shows an error at each start, and never wipes. | The port writes in the order of the legacy (so the files stay the legacy's), and treats that state as corrupt: the keystore is wiped with the critical alert. The words are lost, as in the legacy; the device is usable again. |
| **Q6** | **The container.** Keep a FAT12 volume on sectors 2 to 4, so that the legacy reads what the port writes and the reverse; or keep the four files raw, each in its own sector (simpler: one erase by write, no window of a rename), and read the FAT of the legacy once, at the first start. | The FAT12 volume: it is "the same file", in both directions, and `fatfs` is in the firmware already. The port adds one rule the legacy lacks: a missing `pin` beside key files is corrupt, not a device without a PIN. A real image of sectors 2 to 4, from a device of the legacy, is wanted as a second fixture: the owner, at the bench. |
| **Q7** | **Is the key loaded by the PIN?** The legacy does not load it: after the PIN come "Load key" and the file. | As the legacy. |
| **Q8** | **A way out for a forgotten PIN at the start.** The legacy offers none: the pad of the start has no Cancel (`ram.py:297-302`), and the ten attempts end in the wipe. | As the legacy. |
| **Q9** | **The stalls of the flash.** Erasing a sector of the internal flash while the code runs from it stops the core for the time of the erase, and every interrupt with it: the loop, the console and the touch. The legacy shows its loaders there. The time is to be read in the manual of the chip, and measured on the board. | Show the loaders of the legacy ("Verifying PIN code...", "Setting up PIN code..."). Measure at the bench before S6 is called done. |
| **Q10** | **A keystore without a PIN, and a save to the internal flash.** What the legacy shows then was not recorded in this pass. | Refuse the save, with the text recorded from the simulator of the legacy before S7. No key without a PIN. |

## 7. What was read, and what was not

Read in this pass, line by line:

- The legacy: `src/keystore/flash.py` (`:1-98` in an earlier pass, `:99-244` in this one), `src/keystore/ram.py` (`:50-176`, `:238-300` in an earlier pass, `:279-411` in this one), `src/keystore/core.py` (`:1-23`), `src/helpers.py` (`:1-106`), `src/gui/screens/input.py` (`:208-313`), `test/tests/test_keystore.py` (`:26-80`), and the lines of `src/specter.py`, `src/platform.py` and `src/main.py` cited above.
- The port: `rust/model/src/lib.rs` (the lines cited), `rust/model/src/storage.rs` (`:1-36`), `rust/crypto/src/lib.rs` (`:840-900`), `rust/smartcard/src/{data.rs,channel.rs}`, `rust/board/card/src/{blocks.rs,fat.rs}`, `rust/board/device/src/session.rs` (`:375-448`), `rust/board/device/examples/loopback/{loopback.rs,common.rs}`, `rust/board/firmware/src/{main.rs,image.rs}`, `rust/board/firmware/memory.x`, the three `Cargo.toml` of the board, `rust/board/README.md` (`:186-192`), `rust/board/tools/journey.py` (the lines cited), `spec/flows/core.json` (the rows cited), `spec/flows/keys.json`, `spec/menus.json` (`:1-135`), the defaults of `rust/model/spec.json`, the six stories cited, `rust/model/tests/key_files.rs` (`:1-120`).
- The file `src/flash/f4.rs` of `embassy-stm32` 0.6.0, in the registry of cargo.

Read in an earlier pass of this lane, and cited from its notes: part of `flash.py:49-98`, `src/platform.py:360-387`, `src/specter.py:125-154` and `:598-627`, the files of the board of the legacy (`storage.c`, `main.c`, `factoryreset.c`, `flashbdev.c`, the linker script, `mpconfigboard.mk`), `rust/model/src/{crypto.rs,kept.rs}`, `rust/board/firmware/src/entropy.rs`, and the trait `Storage` with its stand-ins in `rust/model/src/storage.rs`.

Not read, and it shows above where it matters: the `build.rs` of `embassy-stm32` (the cfg `flash_f4`); the source of the bootloader of the legacy (not in the oracle tree); the body of `journey_power_cycle` (`journey.py:1442-1593`: only the lines a search found were read); the state `alert.critical_wipe` in `rust/model/spec.json`; the dependencies of `rust/wallet`. The simulator of the legacy was not run.
