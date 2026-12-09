# Task: prior-art and reuse survey (Part 00)

> Executed 2026-12-05, 16:01 to 16:24. The agent found three premises below wrong: the chip has
> 320 KiB of RAM plus 64 KiB tightly coupled (not 256 KB); the fork has no BBQR (BC-UR only); the
> desktop link is a USB CDC port with a text line protocol (not HID). See `prior-art.md`, section 0.

You are a firmware architect doing a reuse survey. The owner's direction (2026-12-05): licensing
is not a constraint for now; where existing code or libraries have already done most of the heavy
lifting, they are to be used; licensing can be adopted later, or a rewrite done later.
Goal: a decision-ready map of what already exists, in-house and upstream, for a Rust
reimplementation of the Specter DIY hardware wallet on the STM32F469I-DISCO board.
Start your first reply with one line naming this task file.

## What you must not do

- Build nothing. No cargo, make, pip, npm, docker, rustup. Nothing is installed.
- Read-only everywhere except your scratch directory, `/tmp/opencode/specter-prior-art/`.
- Never list processes. Never use the bench. No CI runner, no network service.
- Do not read `/root/.bitcoin`, `/srv/opencode_scratch`, or any file whose name suggests a
  credential. Under `/root/rewrite` read only `/root/rewrite/specte-rs/docs/`.

## Known in-house facts: verify, then extend

The supervisor found these. For each row: confirm it by reading the named files, record the path
and the line range that proves it, record the licence from the manifest, and add what is missing.

| Need | Where | What the supervisor saw |
|---|---|---|
| Board support package | GitHub `Amperstrand/embassy-stm32f469i-disco` (not cloned locally; used as git dependency `rev 1c0dd34`) | display and touch features |
| Firmware skeleton for the same board | `/root/src/micronuts/firmware` | `embassy-stm32` (`stm32f469ni`), `embassy-usb`, `embedded-graphics`, `gm65-scanner`, BSP above; `hardware_impl.rs`, `self_test.rs` |
| Application core shared by firmware and simulator | `/root/src/micronuts/micronuts-app` | hardware seam traits in `src/hardware.rs` (`Scanner`, `NfcReader`, `MicronutsHardware`); `display.rs`, `command_handler.rs`, `protocol.rs`, `qr/`; examples `native_sim.rs` (SDL2 window, same `embedded-graphics` code), `shotui.rs` (screenshot to PNG), `journey.rs` |
| Host-side hardware-in-the-loop rig | `/root/src/micronuts/tools/hil`, `docs/QR-RIG-SESSION-PLAN-2026-09-11.md` | labgrid QR rig |
| Smartcard and CCID on the Specter shield | `/root/src/ccid-firmware-rs` | crates `ccid-core`, `card-interface`, `ccid-protocol`, `ccid-service`, `boards`; host tools `specter_card_model.py`, `specter_sim_relay.py`, `vpcd_card_server.py` |
| QR scanner driver | `/root/src/gm65-scanner` | used by micronuts |
| Spec and simulator discipline | `/root/src/microfips` | `crates/microfips-core` (pure protocol), `crates/microfips` (`board_f469.rs` and friends), `crates/microfips-sim`, `specquotes.toml` |

Also answer for the application core: how big is the coupling to Cashu (could a Specter application
reuse the seam, the display code and the simulator example, or only the pattern)? Quote the trait
definitions.

## Questions to answer from public sources

1. Bitcoin wallet logic that runs on a Cortex-M4F (256 KB RAM, 2 MB flash, 16 MB external SDRAM)
   in Rust without an operating system: seed (BIP39, 12 and 24 words), derivation (BIP32,
   user-chosen paths), xpub export, multisig policies (P2SH-wrapped and native SegWit, optionally
   taproot), PSBT parsing and signing (legacy, SegWit v0, taproot sighashes), miniscript, QR
   payload formats (BBQR, UR). Candidate crates: `bitcoin`, `miniscript`, `bip39`, `bip32`,
   `secp256k1` (C backend and pure-Rust alternatives), `bbqr`, `ur`. For each: `no_std` support,
   what it needs (allocator, C compiler), size or stack reports, last release, and evidence that it
   runs on a Cortex-M4-class chip. Name existing Rust wallet firmware that signs PSBTs on a
   microcontroller and say how.
2. Which Specter DIY features have no off-the-shelf crate. Read the fork's sources, read-only, at
   `/root/src/worktrees/specter-diy-testbed` (`src/` and `f469-disco/`; MIT; run nothing), and
   list the wallet features a Rust build must reproduce: wallet types, script types, signing
   modes, QR transports, SD card use, USB protocol.
3. UI toolkit for a 480x800 panel with 16 MB SDRAM: Slint on STM32F4 (supported boards, memory
   needs, licence options), LVGL through Rust bindings, `embedded-graphics` with `embedded-text`
   and layout crates. For each: evidence of running on an F4-class part, and a host-side preview
   that renders the same code.
4. Storage: SD card over SDMMC with `embassy-stm32` (is SDMMC supported for `stm32f469ni`?), the
   QSPI NOR flash of the Discovery board (which part, which Rust driver), file systems
   (`embedded-sdmmc`, `littlefs2`, `sequential-storage`).
5. USB: the protocol Specter DIY speaks to its desktop application (transport and message
   format), and crates for it (`embassy-usb` HID class, `usbd-hid`), plus USB mass storage for
   the SD card.
6. Host-side verification: image comparison of screenshots in Rust, and simulators comparable to
   the `native_sim` example.

Read `/root/rewrite/specte-rs/docs/` first (read-only). Do not repeat what the specte-rs lane has
already established; cite its document instead.

## Output

Write `/tmp/opencode/specter-prior-art/PRIOR-ART.md`, under 60 KB, in English:

1. A summary table: need, best existing candidate, where, adopt or adapt, confidence, what is
   still missing.
2. One section per question with the evidence.
3. The verified in-house table with paths and line ranges.
4. Open questions for the owner.

Evidence has exactly two marks. VERIFIED: you read the source (give the path or the URL). CLAIMED:
stated upstream, not checked by you. Every row carries at least one path or URL with the access
date. What you could not establish is written as "not established". Never guess.

Useful tools: `gh search repos`, `gh api`, `curl https://crates.io/api/v1/crates/<name>` (send a
user agent), `webfetch` for docs.rs and GitHub pages, the web search tool. Stop after about 60 web
lookups or 90 minutes, whichever comes first, and report what you have.

## Standing rules

- English only. No commits, no pushes, no pull requests; end with `git status --short` if you
  touched a repository, otherwise say "no repository touched".
- A check that cannot decide is reported as not established. Never turn it into a guess.
- If a premise of this file is false, say so in the report.
- If your context was compacted, read this file again before the final report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation lists the sections written and the counts of VERIFIED and CLAIMED rows.
