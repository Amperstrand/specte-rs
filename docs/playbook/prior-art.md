<!--
  Written by the Part 00 agent `specter-prior-art` (opencode, GLM-5.4) on 2026-12-05 in 23 minutes
  with 61 web lookups. Read-only survey: nothing was built, installed or run.
  Supervisor check, 2026-12-05 16:40: eight VERIFIED claims were re-checked independently.
  Six confirmed exactly: the chip's memory (320 KiB RAM and 64 KiB CCM in
  /root/src/micronuts/firmware/memory.x:3-5); the fork handles `UR:BYTES` and `UR:CRYPTO` only
  (src/hosts/qr.py:891,895); upstream is 3 commits ahead of the fork's base (#399, #388, #380, GitHub
  compare API); `miniscript` 13.2.0 has no `no-std` feature and 12.3.8 has one (crates.io API); the
  lane's crate table mixes versions and dates (docs/research/wallet-test-vectors.md:149-151); embassy
  `main` carries a USB `msc` class (GitHub API). Two were not checked through: the CDC line protocol
  (not contradicted) and the commented-out mass-storage code.
  Where this document disagrees with reasoning.md before D13, D13 wins: reuse first, licensing later.
-->

# Prior-art and reuse survey: Rust Specter DIY on STM32F469I-DISCO (Part 00)

Task file: `/root/rewrite/specte-rs/docs/playbook/prompts/00-prior-art.md`.
Access date for every path and URL in this report: 2026-12-05.
Owner direction (2026-12-05): licensing is not a constraint now; reuse existing code, adopt or rewrite later.

**Method and limits.** Nothing was built, installed or run. Crate facts come from the crates.io API
(`https://crates.io/api/v1/crates/<name>`) and, where the crate is in the local cargo registry
(`/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/`), from reading its source. Fork facts come
from reading the worktree `/root/src/worktrees/specter-diy-testbed` (HEAD `8eab8c3`, 2026-11-26).
Marks: **VERIFIED** = I read the source. **CLAIMED** = stated upstream, not checked by me.
Web lookups: 61 (limit about 60; one over; one timed out). No section is left in progress.

## 0. Premises of the task file that do not hold

- VERIFIED: "256 KB RAM" (task line 39) is not what the data says. The chip data in
  `stm32-metapac-21.0.0` for STM32F469NI lists SRAM 327680 bytes (320 KiB) at 0x20000000, CCMRAM
  65536 bytes at 0x10000000, flash 2 x 1 MiB
  (`/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/stm32-metapac-21.0.0/src/chips/stm32f469ni/metadata.rs:77-96`);
  the in-house linker script uses the same (`/root/src/micronuts/firmware/memory.x:3-5`). The figure ST
  prints was not established (the ST page request timed out).
- VERIFIED: BBQR (task line 43) is not in the fork. A case-insensitive search for `bbqr` over `src`,
  `f469-disco/libs`, `f469-disco/usermods`, `boot`, `docs`, `test` hits only base64 PSBT test data and
  datasheet file names. The fork handles BC-UR only (`src/hosts/qr.py:891,895`).
- VERIFIED: the desktop link is not HID (task line 60). It is a USB CDC serial port with a text line
  protocol (section 7). HID crates do not answer this need.
- VERIFIED: "not cloned locally" (task line 25) holds for `/root/src`; cargo's cache does hold the pinned
  revision at `/root/.cargo/git/checkouts/embassy-stm32f469i-disco-9caf3071772c1b14/1c0dd34/`.
- VERIFIED: three dates in the lane's crate table (`docs/research/wallet-test-vectors.md:149-151`)
  belong to other versions. `bitcoin` 0.33.0-beta is dated 2026-02-23 (2026-07-22 is 0.32.11);
  `secp256k1` 0.33.1 is 2026-08-29 (2026-11-13 is 0.29.100); `miniscript` 13.2.0 is 2026-10-17
  (2026-10-27 is 12.3.8). Source: crates.io API.
- VERIFIED: the fork is not at upstream master. Its base is upstream `bec1ab1` (2026-10-07); upstream
  master is `ab1109f` (2026-12-03), 3 commits ahead: #380 wipe on final PIN attempt, #388 constant-time
  MAC/PIN checks, #399 SIGHASH.DEFAULT for taproot
  (`https://api.github.com/repos/cryptoadvance/specter-diy/compare/bec1ab1...master`).
- Holds: Cortex-M4F, 180 MHz, 2 MiB flash, 16 MiB SDRAM (IS42S32400F-6BL), 480x800 NT35510 panel
  (`/root/.cargo/git/checkouts/embassy-stm32f469i-disco-9caf3071772c1b14/1c0dd34/README.md`,
  `src/sdram.rs:3,47`).

## 1. Summary table

Paths under `/root/.cargo/git/checkouts/embassy-stm32f469i-disco-9caf3071772c1b14/1c0dd34/` are written `BSP/`.
Crates.io rows: `https://crates.io/api/v1/crates/<name>`.

| Need | Best existing candidate | Where | Adopt or adapt | Confidence | Still missing |
|---|---|---|---|---|---|
| Board bring-up: DSI/LTDC display, SDRAM, touch, clocks, USB PHY reset | in-house BSP `embassy-stm32f469i-disco` rev `1c0dd34` | `BSP/src/{lib,display,touch,sdram,usb}.rs` | Adopt | High: same board, used by micronuts and microfips | licence file; QSPI, SDMMC, backlight, press/release tap events; embassy 0.6 to main API move |
| Firmware skeleton: executor, USB CDC task, heap in SDRAM, self-test | `/root/src/micronuts/firmware` | `src/main.rs:30-128`, `src/hardware_impl.rs` | Adopt as template | High | Specter line protocol instead of the binary frame protocol |
| Hardware seam between app and board | `micronuts-app/src/hardware.rs` | lines 20-65 | Adopt (copy the traits) | High | nothing blocking |
| Host simulator, screenshot tool | `micronuts-app/examples/native_sim.rs`, `shotui.rs` | lines 33-320 | Adapt | High | Specter screens |
| QR scanner driver (GM65) | `/root/src/gm65-scanner` | `crates/gm65-scanner/src/{lib,decoder}.rs` | Adopt | High | M3Y scanner path; uppercase `UR:` prefix |
| QR UR v2 (fountain) | `ur` 0.5.2 | crates.io `ur` | Adopt | Medium | `crypto-psbt` type support not checked |
| QR UR v1 (`UR:BYTES/MofN/hash/data`) decode | `gm65-scanner` decoder | `crates/gm65-scanner/src/decoder.rs:107-162` | Adopt | Medium | encoder for the same format |
| Bitcoin types, PSBT, BIP32, taproot, sighashes | `bitcoin` 0.32.11 | crates.io `bitcoin` | Adopt | Medium | size on target; legacy grammar compatibility |
| Descriptors, miniscript, policies | `miniscript` 13.2.0 | crates.io `miniscript` | Adopt | Medium | `embit_compat` behaviour; size |
| Signatures | `secp256k1` 0.33.1 (C) or `k256` 0.14.0 (pure Rust) | crates.io | Adopt, choose by measurement | Medium | no size measurement exists |
| Seed words | `bip39` 3.0.0 | crates.io `bip39` | Adopt | High at feature level | wordlist size on target |
| Liquid / PSET | none identified | `src/apps/wallets/liquid/manager.py` (612 lines) | not surveyed | Low | crates for Elements in Rust: not established |
| Stored-wallet protection, PIN scheme, host line protocol | none (custom in the fork) | `src/helpers.py`, `src/keystore/flash.py`, `src/hosts/usb.py` | Write (small) | High that it must be written | whether the Rust build reads legacy files |
| UI renderer | `embedded-graphics` 0.8.2, `embedded-text` 0.7.3, `embedded-layout` 0.4.2 | crates.io; `/root/src/micronuts` | Adopt | High on F4 (in-house use) | widgets, lists, keyboards, layout |
| UI alternative Slint | `slint` 1.19.1 | crates.io `slint`; `https://slint.dev/supported-boards` | Hold | Low | no STM32F4 on the vendor's list; no in-house MCU use |
| LVGL from Rust | `lvgl` 0.6.2 (2023); lead: `rlvgl` 0.2.8 | crates.io | Hold | Low | stale bindings; `rlvgl` maturity not established |
| SD card block device | `embassy-stm32` 0.6.0 `sdmmc` | `embassy-stm32-0.6.0/src/sdmmc/` | Adopt | Medium: source-level support, no hardware run | bench validation |
| SD file system | `embedded-sdmmc` 0.10.0 | crates.io `embedded-sdmmc` | Adopt | Medium | adapter to the embassy SDMMC block device |
| QSPI NOR flash driver | none identified | crates.io search "qspi nor flash" | Write or identify | Low | part number not established |
| QSPI record store | `sequential-storage` 8.0.2 | crates.io `sequential-storage` | Adopt | Medium | on-disk format not stable across majors |
| LittleFS | `littlefs2` 0.8.1 | crates.io `littlefs2` | Optional | Medium | C toolchain for the target |
| USB CDC device | `embassy-usb` 0.6.0 `cdc_acm` | `embassy-usb-0.6.0/src/class/cdc_acm.rs` | Adopt | High: running in-house on this board | USB identity for desktop detection |
| USB mass storage | embassy main `embassy-usb/src/class/msc` | `https://github.com/embassy-rs/embassy/tree/main/embassy-usb/src/class` | Not needed for parity | n/a | legacy MSC code is commented out |
| Smartcard on the Specter shield | `/root/src/ccid-firmware-rs` | `crates/boards/src/stm32f469.rs` | Adapt | Medium | one image with display and USB; GPL |
| Screenshot comparison in Rust | `image-compare` 0.5.0, `dssim-core` 3.5.1, `insta` 1.49.0 | crates.io | Adapt | Medium | pixelmatch-style comparator per the lane's contract |
| Bench rig | `/root/src/micronuts/tools/hil`, `/root/src/gm65-scanner/tools/hil` | `rig.py`, `labgrid-place.sh` | Adapt | High as a pattern | Specter payloads |

## 2. Question 1: Bitcoin wallet logic on a Cortex-M4F without an OS

- VERIFIED: `bitcoin` 0.32.11 (stable, 2026-07-22), 0.33.0-beta (2026-02-23), licence CC0-1.0. Features:
  `default = ["std", "secp-recovery"]`, `secp-lowmemory`, `serde`, `rand`. no_std via
  `default-features = false`: `src/lib.rs:32` `cfg_attr(all(not(feature = "std"), not(test)), no_std)`,
  `:57` `extern crate alloc` (an allocator is required). Modules `bip32`, `psbt`, `taproot`,
  `sign_message`, `address`, `network`, `policy` at `src/lib.rs:104-120`. Read in the local copy
  `/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/bitcoin-0.32.102/`.
- VERIFIED: `miniscript` 13.2.0 (2026-10-17), CC0-1.0. Features: `default = ["std"]`,
  `std = ["bitcoin/std", "bitcoin/secp-recovery", "bech32/std"]`, `compiler`, `base64`, `serde`, `rand`,
  `trace`. 13.2.0 has no `no-std` feature; the 12.3.8 line has `no-std = ["bech32/alloc"]`. The 12.3.8
  README (`/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/miniscript-12.3.8/README.md:30-31`)
  says no_std is enabled by disabling default features and points to `embedded/`. That 13.2.0 builds
  without `std`: not established (its source is not local).
- VERIFIED: rust-miniscript keeps an `embedded/` example: target `thumbv7m-none-eabi`, run under
  emulation, prints an address for a `sh(wsh(or_d(c:pk_k,c:pk_k)))` descriptor and "heap size 1048576"
  (`https://github.com/rust-bitcoin/rust-miniscript/tree/master/embedded`, `README.md`). This is a
  Cortex-M3-class target in an emulator with a 1 MiB heap, not an F4 on hardware.
- VERIFIED: `secp256k1` 0.33.1 (2026-08-29), CC0-1.0. Features: `alloc`, `std`, `lowmemory`, `recovery`,
  `global-context`. no_std: `src/lib.rs:142`. Needs a C compiler for the target:
  `secp256k1-sys-0.14.1/build.rs` uses `cc` (`cc = "1.0.28"` in its manifest); `lowmemory` sets
  `ECMULT_WINDOW_SIZE=4`, `COMB_BLOCKS=2`, `COMB_TEETH=5` against a default window of 15.
- VERIFIED: `k256` 0.14.0 (2026-07-08), Apache-2.0 OR MIT, pure Rust. `src/lib.rs:1` `#![no_std]`,
  `:33` `extern crate alloc`. Default features: `arithmetic`, `ecdsa`, `pkcs8`, `precomputed-tables`,
  `schnorr`, `std`. With `precomputed-tables` on a single-core target the `critical-section` feature is
  required (`Cargo.toml:46-60`).
- CLAIMED: `k256` runs on the F469 board: the in-house firmware links it
  (`/root/src/micronuts/Cargo.toml`, `/root/src/micronuts/firmware/src/self_test.rs:269`). I did not run it.
- VERIFIED: `bip39` 3.0.0 (2026-09-17), CC0-1.0. Features: `default = ["std"]`,
  `alloc = ["unicode-normalization"]`, per-language wordlists. 12 and 24 words on target: not checked.
- VERIFIED: `bip32` 0.6.0 (2026-09-23), Apache-2.0 OR MIT; default feature `secp256k1 = ["k256"]` (the
  pure-Rust backend). `bitcoin::bip32` exists as well (`bitcoin-0.32.102/src/lib.rs:107`). The lane lists
  it at `docs/research/wallet-test-vectors.md:153`.
- VERIFIED: `ur` 0.5.2 (2026-07-29), MIT, `github.com/dspicher/ur-rs`. `src/lib.rs:37`
  `forbid(unsafe_code)`, `:39` `cfg_attr(not(feature = "std"), no_std)`, `:41` `extern crate alloc`.
  Features `default = ["std"]`. Support for `ur:crypto-psbt`: not checked.
- VERIFIED: `bbqr` 0.6.0 (2026-08-10), MIT; `default = ["qr-codes"]`, `qr-codes = ["fast_qr"]`. no_std:
  not established. Not needed for parity with the fork.
- VERIFIED: size or stack figures on a Cortex-M4F for any of these crates: not established. None was
  found; `https://github.com/rust-bitcoin/rust-miniscript/tree/master/embedded` reports only the
  emulator's heap size.
- VERIFIED: existing Rust wallet firmware that signs PSBTs on a microcontroller: not established.
  `LedgerHQ/app-bitcoin` ("Modern Bitcoin Application based on PSBT and Descriptors", Apache-2.0,
  `https://github.com/LedgerHQ/app-bitcoin`) is written in C: its tree has 107 `.c` files and 17 `.rs`
  files, the Rust ones being the host client `bitcoin_client_rs/`. A web search found nothing else.
  In-house Rust on this board signs Cashu tokens, not PSBTs (`/root/src/micronuts`).

## 3. Question 2: What the fork does, and what has no crate

All paths relative to `/root/src/worktrees/specter-diy-testbed/`, licence MIT (`LICENSE:1-3`).

Wallet types and script types
- VERIFIED: descriptor wallets parsed with embit, single-key and multisig, watch-only or with keys
  (`src/apps/wallets/wallet.py:8,104,312`). Wallet identity is `hash160(descriptor)[:4]`
  (`wallet.py:167-168`). A `complex` flag marks policies that need extra confirmation (`wallet.py:62`).
- VERIFIED: xpub export paths: single native SegWit m/84h, multisig native SegWit m/48h/.../2h, single
  taproot m/86h, single nested SegWit m/49h, multisig nested SegWit m/48h/.../1h
  (`src/apps/xpubs/xpubs.py:37-68`), written to SD in several formats (`xpubs.py:104,141-159`).
- VERIFIED: address derivation script types: with redeem script `wsh`, `sh-wsh`, `sh`; single key `wpkh`,
  `sh-wpkh`, `pkh` (`src/apps/wallets/manager.py:692-713`).
- VERIFIED: taproot is an experimental setting for single-key wallets without script trees
  (`src/specter.py:538-540`).
- VERIFIED: Liquid wallets exist in the fork (`src/apps/wallets/liquid/manager.py`, 612 lines;
  prefixes add `addasset`, `dumpassets` at line 38); blinding keys app prefix `slip77`
  (`src/apps/blindingkeys/app.py:18`).
- VERIFIED: networks: main, liquidv1, test, signet, regtest, liquidtestnet, elementsregtest
  (`src/specter.py:440-448`).
- VERIFIED: wallet registry: files under `/qspi/<fingerprint>/<network>/` (`manager.py:87-99`), saved
  through `save_aead` (`wallet.py:112`).

Signing modes
- VERIFIED: sighash names ALL, NONE, SINGLE, each combinable with ANYONECANPAY
  (`manager.py:37-44`), default ALL (`manager.py:75`), user-chosen per signing (`manager.py:337-345`).
  Signing per input is embit's (`wallet.py:263-284`). Legacy, SegWit v0 and taproot sighashes are all
  inside embit: the fork has no sighash code of its own. Upstream fix #399 (SIGHASH.DEFAULT kept for
  taproot) is not in the fork.

QR transports
- VERIFIED: the scanner is a UART device, models GM65 and M3Y, `pyb.UART(uart="YA", 9600)` later
  115200 (`src/hosts/qr.py:135,169,339-344,379`). The shield uses a GROW GM65-S (`src/docs/shield.md:9`).
- VERIFIED: accepted payloads: `UR:BYTES/` (`manager.py:171`, `hosts/qr.py:891`, format
  `ur:bytes/MofN/hash/data` at `qr.py:914-931`), `UR:CRYPTO...` (`qr.py:895-901`), binary and base64
  PSBT, descriptors, `bitcoin:` URIs (`manager.py:197-206`), `bip39:` text (`src/apps/backup.py:15`).
- VERIFIED: animated QR input (`check_animated`, `qr.py:802-812`; per-chunk handling `qr.py:857`).
- VERIFIED: QR output encoders `Base64QREncoder`, `LegacyBCUREncoder`, `CryptoPSBTEncoder`, part length
  300 (`src/qrencoder.py:7-13,73,84,106`); QR drawing in C (`f469-disco/usermods/qrcode`).

SD card
- VERIFIED: mounted on demand at `/sd` (`src/platform.py:55-104`); import picks `.psbt`, `.txt`, `.json`
  (`src/hosts/sd.py:49,71-100`); result written as `<name>.signed.<suffix>.psbt` (`sd.py:102-105,114-135`);
  mnemonic keystore on SD (`src/keystore/sdcard.py:10`).

USB protocol
- VERIFIED: USB CDC virtual COM port, off until the user switches it on (`src/hosts/usb.py:21-22`,
  `src/platform.py:318-322`). Framing: host sends `EOL*2 + command + EOL`, `EOL = b"\r\n"`
  (`hwidevice.py:252-272`); device answers `ACK\r\n` then one line: `error: <text>`, `success`, or the
  payload (`usb.py:79-101,162-178`). Serial 115200, device found by VID:PID containing `F055`
  (`hwidevice.py:281`); the simulator uses TCP (`hwidevice.py:310-320`).
- VERIFIED: command prefixes: `addwallet`, `sign`, `showaddr`, `listwallets` (`manager.py:65`);
  `addasset`, `dumpassets` (`liquid/manager.py:38`); `fingerprint`, `xpub` (`xpubs.py:24`); `signmessage`
  (`src/apps/signmessage/signmessage.py:20`); `getrandom` (`src/apps/getrandom.py:16`); `getlabel`,
  `setlabel` (`src/apps/label.py:15`); `slip77` (`blindingkeys/app.py:18`); `bip39:` (`backup.py:15`);
  unprefixed detection for PSBT, UR and descriptors (`manager.py:170-206`); dispatch
  (`src/specter.py:679-725`, `src/app.py:32-43`).
- VERIFIED: mass storage (`VCP+MSC`) is only in commented-out code (`platform.py:333-345`,
  `boot/main/boot.py:54`); active modes are `VCP` or none (`boot.py:57`).

Keystores and PIN
- VERIFIED: default keystores in this fork: `MemoryCard` and `SDKeyStore` (`src/main.py:5-9,60-61`);
  `SDKeyStore` extends `FlashKeyStore` (`src/keystore/sdcard.py:10`), which extends `RAMKeyStore`
  (`flash.py:18`, `ram.py:15`). `hwidevice.py` is the desktop-side client, at the worktree root.
- VERIFIED: PIN check is an HMAC-SHA256 of the PIN keyed with an internal secret, 10 attempts, wipe on
  exhaustion (`flash.py:39-47,109-139`). Stored data is AES-CBC with zero padding plus HMAC-SHA256
  (`src/helpers.py:12-14,42-58,70-96`).

Features with no off-the-shelf crate found (each needs a small Rust module)
- VERIFIED: the host line protocol and its 14 command prefixes; the wallet registry layout and the
  AES-CBC plus HMAC file protection (`src/helpers.py`); the PIN scheme (`src/keystore/flash.py`);
  the UR v1 `ur:bytes/MofN/hash/data` encoder (`src/qrencoder.py:84-104`); embit compatibility rules
  (`src/apps/wallets/embit_compat.py`, 52 lines); Liquid and PSET signing (crates: not established).
- VERIFIED: partially covered in-house: UR v1 style decoding in `gm65-scanner`
  (`/root/src/gm65-scanner/crates/gm65-scanner/src/decoder.rs:107-162`); the prefix test is lowercase
  `ur:` only (`decoder.rs:16,61-62`), so the fork's uppercase `UR:BYTES/` must be folded first.
- CLAIMED: the legacy has an SDL2 simulator (`f469-disco/README.md:44-77`); not built or run by me.

## 4. Question 3: UI toolkit for a 480x800 panel

- VERIFIED: `embedded-graphics` 0.8.2 (2026-02-15), `embedded-text` 0.7.3, `embedded-layout` 0.4.2,
  all MIT or Apache-2.0. In-house F469 firmware draws with it: `/root/src/micronuts/firmware/Cargo.toml:15`,
  `src/hardware_impl.rs:27,84` (framebuffer as `DrawTarget`), 1442 lines of drawing code in
  `/root/src/micronuts/micronuts-app/src/display.rs`. Host preview with the same code:
  `micronuts-app/examples/native_sim.rs:33-320` (SDL2), `examples/shotui.rs` (PNG), upstream
  `embedded-graphics-simulator` 0.8.0. The lane already measured pixel parity for two font sizes
  (`docs/spikes/pixel-parity.md`); not repeated here.
- VERIFIED: Slint 1.19.1 (2026-11-24); licence `GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR
  LicenseRef-Slint-Software-3.0`; features include `renderer-software`, `libm`, `live-preview`,
  `unsafe-single-threaded` (crates.io). The vendor's supported-boards page lists STM32H7 and STM32MP1
  for ST and no STM32F4 (`https://slint.dev/supported-boards`). Slint memory needs on a Cortex-M4F:
  not established. In-house use is host-only (`/root/src/micronuts/micronuts-wallet/Cargo.toml:6,27,41`).
  Slint on an F4-class part: no evidence found.
- VERIFIED: `lvgl` 0.6.2 (2023-04-02), MIT, C bindings: needs `build-essential llvm clang` and
  `DEP_LV_CONFIG_PATH` (`https://github.com/rafaelcaricio/lvgl-rs`, README "System Build Dependencies").
  No release since 2023-04-02 (crates.io). LVGL in Rust on an F4: not established.
- VERIFIED: `rlvgl` 0.2.8 (2026-10-21), MIT, "A modular, idiomatic Rust reimplementation of the LVGL
  graphics library for embedded and simulator use" (`https://github.com/softoboros/rlvgl`). A lead only.
- CLAIMED: the Rust `lvgl` crate binds LVGL 9 (`docs/playbook/appendix/BLOCKERS-STUBS-AGENTIC-PIPELINE.md:71`).
- VERIFIED: lane position, not repeated: Slint first, embedded-graphics second backend, LVGL 6 as the
  reference look (`docs/parity.md:12`).

## 5. Question 4: Storage

- VERIFIED: SDMMC is supported for `stm32f469ni` at source level. `embassy-stm32` 0.6.0 (2026-03-20,
  MIT OR Apache-2.0) has the `stm32f469ni` feature and `src/sdmmc/{mod,sd,sdio}.rs`; pin mapping at
  `build.rs:1291-1301`; the chip data has the SDIO block at 0x40012c00
  (`stm32-metapac-21.0.0/src/chips/stm32f469ni/pac.rs:445`). The F469 uses embassy's v1 code path
  (`src/sdmmc/sd.rs:545,593`). No in-house Rust code uses SDMMC (no hits in `/root/src/micronuts`,
  `/root/src/gm65-scanner`, `/root/src/microfips`, `/root/src/ccid-firmware-rs`). On hardware: not established.
- VERIFIED: QSPI NOR flash part of the Discovery board: not established (ST page timed out; the BSP has
  no QSPI module: `BSP/src/` holds `bist, board, clock, display, dsi, framebuffer, lib, ltdc, panel,
  sdram, touch, usb`). Rust driver: none identified. The embassy `qspi` module drives the peripheral,
  not a flash chip. A crates.io search for "qspi nor flash" (12 results) shows only `f4-w25q` 0.1.1
  (2025-06-02, a Winbond W25Q driver on stm32f4xx-hal), which is not established as the board's part.
- VERIFIED: `embedded-sdmmc` 0.10.0 (2026-08-10, MIT OR Apache-2.0): "pure-Rust, `#![no_std]`, does not
  use `alloc`", FAT cards (`https://github.com/rust-embedded-community/embedded-sdmmc-rs`, README).
- VERIFIED: `littlefs2` 0.8.1 (2026-08-08, Apache-2.0 OR MIT): Rust API over C bindings (`littlefs2-sys`),
  on-disk format version 2, wear levelling (`https://github.com/trussed-dev/littlefs2`, README).
- VERIFIED: `sequential-storage` 8.0.2 (2026-10-01, MIT OR Apache-2.0): key-value Map and Queue on flash,
  CRC-protected, "Power-fail safe"; "The in-flash representation is not (yet?) stable"
  (`https://github.com/tweedegolf/sequential-storage`, README).

## 6. Question 5: USB

- VERIFIED: protocol as in section 3 ("USB protocol"): CDC serial port, text lines, `ACK\r\n`.
- VERIFIED: `embassy-usb` 0.6.0 (2026-03-20, MIT OR Apache-2.0) ships `cdc_acm, cdc_ncm, cmsis_dap_v2,
  dfu, hid, midi, uac1, web_usb` and no mass storage class
  (`/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/embassy-usb-0.6.0/src/class/mod.rs`).
  Default feature `usbd-hid`. The lane states the same (`BLOCKERS-STUBS-AGENTIC-PIPELINE.md:84`).
- VERIFIED: embassy main has `msc`, `ccid`, `cdc_ecm`, `mtp`, `hub` classes; not in any crates.io release
  (`https://github.com/embassy-rs/embassy/tree/main/embassy-usb/src/class`; newest crates.io version 0.6.0).
- VERIFIED: in-house CDC on this board: `/root/src/micronuts/firmware/src/main.rs:95,369` (`usb_task`);
  BSP helpers `reset_usb_phy`, `send_with_zlp`, `CdcAcmWriter` (`BSP/src/usb.rs:67,164`).
- VERIFIED: `usbd-hid` 0.10.2 (2026-09-02), `usbd-mass-storage` 0.1.0 (2020-04-21), both MIT OR
  Apache-2.0 (crates.io). Neither is needed for the Specter protocol.

## 7. Question 6: Host-side verification

- VERIFIED: `image-compare` 0.5.0 (2025-08-18, MIT): SSIM and RMS for grayscale and RGB, histogram
  distances (crates.io). `dssim-core` 3.5.1 (2026-08-29) is AGPL-3.0 (crates.io). `insta` 1.49.0
  (Apache-2.0); the lane covers it (`docs/research/legacy-mirror-method.md:39-47`).
- VERIFIED: a Rust crate matching the lane's pixelmatch-style comparator contract
  (`docs/research/screenshot-golden-ui.md`): not established that one exists; a search returned only
  `perception` 0.1.0 (multi-scale SSIM) and unrelated crates. Expect to write it.
- VERIFIED: simulators comparable to `native_sim`: the example itself (`micronuts-app/examples/native_sim.rs`,
  SDL2 window and mock hardware behind the same traits), `examples/shotui.rs`,
  `embedded-graphics-simulator` 0.8.0, and the async loop on the host with `embassy-executor`
  `platform-std` (`/root/src/microfips/crates/microfips-sim/Cargo.toml:12`). Emulation of the F469
  itself (QEMU, Renode): not established.
- VERIFIED: in-house fuzz target for the frame decoder as a pattern for the Specter line parser:
  `/root/src/micronuts/micronuts-app/fuzz/fuzz_targets/frame_decoder.rs`.

## 8. Coupling of the in-house application core to Cashu

- VERIFIED: zero Cashu references in `/root/src/micronuts/micronuts-app/src/hardware.rs` (65 lines),
  `src/protocol.rs` (442 lines), `src/lib.rs:21-32` (re-exports and entry point), and
  `examples/native_sim.rs` (462 lines). The seam, the frame codec and the simulator are reusable as they are.
- VERIFIED: coupled: `src/state.rs:16-25` (`FirmwareState` holds `TokenV4`, `BlindedMessage`, `Proof`),
  `src/display.rs` (20 mentions; `render_token_info` at line 648), `src/command_handler.rs` (37),
  `src/scanflow.rs` (10), `src/qr/mod.rs` (27). The `run` loop (`src/lib.rs:32-57`) is written around
  Cashu screens (`AppScreen` at 23-30) but takes only `MicronutsHardware`.
- VERIFIED: reusable display code without Cashu types: `render_home` (`display.rs:768-772`), `Button::hit`
  (52), `home_buttons` (59), `draw_button` (531), `draw_status_bar` (535), `render_status` (755),
  `render_error` (855), `render_qr_code` (1190).
- VERIFIED: the traits, quoted from `/root/src/micronuts/micronuts-app/src/hardware.rs`:

```rust
pub trait Scanner {                                   // line 20
    fn trigger(&mut self) -> impl core::future::Future<Output = Result<(), ScanError>>;
    fn read_scan(&mut self) -> impl core::future::Future<Output = Option<alloc::vec::Vec<u8>>>;
    fn stop(&mut self) -> impl core::future::Future<Output = ()>;
    fn is_connected(&self) -> bool;
    fn set_aim(
        &mut self,
        enabled: bool,
    ) -> impl core::future::Future<Output = Result<(), ScanError>>;
    fn debug_dump_settings(&mut self);
    /// Deep-sleep module reboot (crate-owned Tier-A heal): keeps settings
    /// and baud; the module wakes on the next UART activity.
    fn deep_sleep_reboot(&mut self) -> impl core::future::Future<Output = bool>;
    /// Re-init + re-apply the scan policy after a heal.
    fn reinit_scanner(&mut self) -> impl core::future::Future<Output = Result<(), ScanError>>;
    /// Last-resort heal: factory reset (module returns to 9600 baud —
    /// the host UART follows), re-init (restores 115200), policy restart.
    fn factory_heal(&mut self) -> impl core::future::Future<Output = Result<(), ScanError>>;
}

pub trait NfcReader {                                 // line 45
    fn nfc_is_connected(&self) -> bool;
    /// Turn the field on and report whether a tag answered.
    fn nfc_poll(&mut self) -> impl core::future::Future<Output = Result<bool, ScanError>>;
    /// Read the tag's NDEF payload bytes (None: no tag in field).
    fn nfc_read_ndef(&mut self) -> impl core::future::Future<Output = Option<alloc::vec::Vec<u8>>>;
    /// Reader re-init after a wedge.
    fn nfc_heal(&mut self) -> impl core::future::Future<Output = Result<(), ScanError>>;
}

pub trait MicronutsHardware: Scanner + NfcReader {    // line 55
    type Display: DrawTarget<Color = Rgb888>;

    fn display(&mut self) -> &mut Self::Display;
    fn swap_buffers(&mut self) {}
    fn rng_fill_bytes(&mut self, dest: &mut [u8]);
    fn transport_recv_frame(&mut self) -> impl core::future::Future<Output = Option<Frame>>;
    fn transport_send(&mut self, response: &Response) -> impl core::future::Future<Output = ()>;
    fn touch_get(&mut self) -> Option<TouchPoint>;
    fn delay_ms(&mut self, ms: u32) -> impl core::future::Future<Output = ()>;
}
```

Lines 20-65 copied from the file; doc-comments above `NfcReader` (lines 40-44) omitted. The traits
use async methods in traits (`impl Future`), so a Specter application core needs Rust edition 2024.

## 9. Verified in-house table

Paths relative to the given root. "Licence" is from the manifest.

| Need | Path | Proof (line range) | Licence | What the supervisor saw, and what is missing |
|---|---|---|---|---|
| Board support package | `BSP/` (GitHub `Amperstrand/embassy-stm32f469i-disco`, rev `1c0dd34`) | `Cargo.toml:5-6,18-23`; `src/lib.rs:24-81`; `src/display.rs:34-39,44,77,115,190`; `src/touch.rs:1-3`; `src/sdram.rs:3,47`; `src/usb.rs:67,164`; `src/bist.rs:91-119`; `tests/on_target.rs` | `MIT OR Apache-2.0` in `Cargo.toml:6`; no LICENSE file; GitHub reports no licence | display and touch features confirmed. Missing: licence file, QSPI, SDMMC, backlight, tap events; `main` is 3 commits ahead of the pin |
| Firmware skeleton | `/root/src/micronuts/firmware` | workspace `Cargo.toml:18,23,43,57,63`; `Cargo.toml:15,19,29,35,38-39,44`; `src/hardware_impl.rs:27,84,145,153-175,181,231,354,421`; `src/self_test.rs:57` (`run_all`), tests from 130, 269; `src/main.rs:30,36,40,95,100,126-128,369`; `memory.x:3-5` | 0BSD (`/root/src/micronuts/Cargo.toml:18`) | confirmed. 128 KiB heap, double framebuffer in SDRAM, 9 self-tests |
| Application core | `/root/src/micronuts/micronuts-app` | `src/hardware.rs:20-65`; `src/protocol.rs:3-195`; `src/lib.rs:21-32`; `examples/native_sim.rs:33-320`; `examples/shotui.rs` | 0BSD | confirmed; coupling to Cashu in section 8 |
| Host-side rig | `/root/src/micronuts/tools/hil`, `docs/QR-RIG-SESSION-PLAN-2026-09-11.md` | `rig.py` (282 lines; constants 36-46, `wait_wallet_cdc` 104); `labgrid-place.sh` (39 lines); `labgrid-env.yaml` (18 lines); plan document (164 lines) | 0BSD (workspace) | confirmed. QR source board, scanner and F469 wiring, 2 MiB flash backup and restore |
| Smartcard and CCID | `/root/src/ccid-firmware-rs` | `Cargo.toml:2-16`; `README.md:12,78-79,169-177`; `crates/boards/src/stm32f469.rs:15-28` | GPL-2.0-or-later; `mfrc522-pcd` GPL-3.0-or-later; custom `LICENSE` text | confirmed: crates and host tools exist as named |
| QR scanner driver | `/root/src/gm65-scanner` | `Cargo.toml:12-15,42,54`; `crates/gm65-scanner/src/lib.rs:3,51-97`; `src/decoder.rs:16,22-30,107-162` | MIT OR Apache-2.0 (`Cargo.toml:14`, `crates/gm65-scanner/Cargo.toml:7`) | confirmed; sync and async backends |
| Spec and simulator discipline | `/root/src/microfips` | `Cargo.toml:2,6`; `crates/microfips/Cargo.toml:7-25,78`; `crates/microfips/src/board_f469.rs:1-35`; `crates/microfips-sim/Cargo.toml:8-13`; `specquotes.toml` | MIT | confirmed; same BSP rev `1c0dd34` |
| Legacy oracle (added) | `/root/src/worktrees/specter-diy-testbed` HEAD `8eab8c3` | section 3 | MIT (`LICENSE:1-3`) | feature inventory in section 3 |

- CLAIMED: hardware results stated in the in-house repos: 149 unit tests, 175 with the async feature (`/root/src/gm65-scanner/README.md:118`), and sync and async firmware "HW verified" (`README.md:118-120`); not run by me.
- VERIFIED: two board packages exist in-house: the Embassy one above, and the synchronous
  `stm32f469i-disc` 0.3.1 (0BSD) used by `/root/src/gm65-scanner/Cargo.toml:42` and `/root/src/ccid-firmware-rs`.
  The lane's brief names stm32f4xx-hal (`docs/research/BRIEF.md:16`); the playbook's Part 07 extends the
  Embassy package. See open question 6.
- VERIFIED: the worktree shows 7 modified and 1 untracked entry from another lane (`git status --short`,
  read-only); not touched.

## 10. Not established (consolidated)

1. Size or stack of the Bitcoin crates on a Cortex-M4F.
2. Any Rust wallet firmware signing PSBTs on a microcontroller.
3. The QSPI NOR flash part on the Discovery board, and a Rust driver for it.
4. That `miniscript` 13.2.0 builds without `std`; `ur` support for `crypto-psbt`; `bbqr` without `std`.
5. Slint memory needs on a Cortex-M4F; any Slint or LVGL-from-Rust run on an F4.
6. Maturity and LVGL version of `rlvgl`.
7. An F469 emulator (QEMU, Renode); a Rust pixelmatch-style comparator.
8. Rust crates for Liquid and PSET.
9. Upstream Specter features beyond the 3 commits named in section 0.

## 11. Open questions for the owner

1. Which oracle: the fork at `8eab8c3`, or upstream master? Upstream adds #380, #388, #399. Carry these three fixes?
2. Scope of the first Rust build: Liquid wallets, the javacard applets and the `bip85` app, or Bitcoin only?
3. Keystores: `MemoryCard` plus SD as in the fork, or also the encrypted flash keystore of upstream?
4. Must the Rust build read files written by the legacy (wallet registry, AES-CBC plus HMAC blobs, PIN file)?
5. Add BBQR although the fork lacks it?
6. Which board package and HAL: Embassy (playbook Part 07, in-house firmware) or stm32f4xx-hal as `BRIEF.md:16` says?
7. USB identity: keep the legacy's USB vendor and product ID so the desktop app finds the device, or use the in-house one?
8. USB mass storage for the SD card: wanted, or stay with the fork (commented out)?
9. UI: `parity.md` puts Slint first, but no evidence for an STM32F4 was found. Time-box a Slint spike on the F469, or start with embedded-graphics?
10. Which crypto backend: measure `secp256k1` with `lowmemory` against `k256` on the board (needs builds)?
11. Pin of the BSP: stay at `1c0dd34` with embassy 0.6.0, or move to embassy main (has USB mass storage, newer API)?
12. Who identifies the QSPI flash part (board documentation), before Part 07 writes a driver?
13. Licence file for the BSP (deferred by the owner; Part 04).

## Appendix: web lookups (61)

crates.io API 31 (29 crate records, 2 searches); GitHub API 26 (BSP 10, rust-miniscript 2, upstream 3,
Ledger 4, embassy 2, Slint README 1, embedded-sdmmc 1, littlefs2 1, sequential-storage 1, lvgl-rs 1); web search 2;
`https://slint.dev/supported-boards` 1; ST board page 1 (timed out).
