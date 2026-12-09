# The framebuffer of the board through the console, one PNG per screen

What this is: the test console of the legacy firmware answers `!fb` with the picture the display controller of the STM32F469 board is scanning out, run-length coded and base64 in JSON lines; the harness of specte-rs decodes it into a PNG. Six stories ran once on the simulator and once on the board with a capture after every step, 46 screens, and every pair is compared pixel by pixel. Two control passes on a simulator from the board's commit show which differences are the targets' and which the simulator's compiler's.

Where this stands in the brief's order: it is the virtual half of step 2 (the brief's words: screenshots from the framebuffer and by camera). The half by camera is not done: it needs the second seat of the bench and the phone's position (Next, item 2).

Follow-up of 2026-12-08: both questions this report leaves to the owner are decided and carried out, in `step2-compiler-parity.md`. The harness runs the simulator on frozen bytecode by default and refuses a binary that is older than a file of its tree (IMP-037), and `create_wallet` builds its `OrderedDict` from a list of pairs, so the wallet-type menu has the order of the source on both targets (IMP-034). With the simulator on frozen bytecode, the trace of `crawl.006` equals the board's before any change to the application. Four of the differing captures of the control, the settings menus, differ in the version line alone: with the opt-in `SPECTER_LEGACY_BOOT` of the harness the simulator shows the board's line there, and they are identical too (`step2-compiler-parity.md`, section 4). This report keeps the state it describes.

## What ran

| | |
|---|---|
| Board | STM32F469 Discovery of the bench, seat `f469-specter-film`, console over the ST-LINK virtual port, 115200 baud, 8N1 |
| Firmware | the legacy application with the trace console (`hil/trace_board.py` in Amperstrand/specter-diy#60), frozen into the image; the dump code is written once, in `tools/legacy_sim/gen_trace_board.py`, and generated into the module |
| Build of the tables | **R `3380443c`**; the builds before it are in the table below |
| Tool | `python/specter_harness/serial_board.py`: `SerialBoard.framebuffer()` collects the parts, `decode_frame()` decodes the records, `frame_to_image()` makes the PNG; `DeviceSession(target="serial", screenshots=True)` in `device.py` |
| Captures | `pairs_run.py` (in the evidence directory): `tools/run_stories.py` with a capture after every step, and a manifest next to the PNGs |
| Comparison | `pairs_compare.py` (in the evidence directory): `compare_images` of the harness at channel thresholds 32 and 0, the row bands that differ, and a side-by-side PNG: simulator, board, overlay |
| Reference | the simulator (`bin/micropython_unix`), the same six stories with `target=legacy_sim` in a network namespace, the same two scripts; it compiles the application at run time from the source tree of `SPECTER_LEGACY_ROOT` (finding 11) |
| Date | 2026-12-07: simulator pass 21:15 to 21:18 CET, board passes 21:20 to 21:37 (build N), 22:20 to 22:36 (build Q), 22:46 to 23:03 (build R). 2026-12-08: two control passes on the simulator against the same board pass, 00:32 to 00:35 (the board's commit, from source) and 00:47 to 00:49 (the board's commit, frozen bytecode) |

Method: every story starts from `!wipe`, as in the stories report. After every step the tool waits for the screen the story expects, then sends `!fb` and waits for the ack; the whole dump is one exchange, nothing else is sent meanwhile. A capture takes 6.6 to 23.1 s on the host's clock; what the captures cost a story is the sum of its captures (48 to 115 s per story in the table below).

### The builds of this unit

| build | image | firmware digest | what changed | PIN screen |
|---|---|---|---|---|
| N | `fe6c1f8f` | `762c79e1` | the first build that read the registers right: binascii, a record buffer grown append by append, parts of 600 bytes | 10.45 s; two screens failed (finding 2) |
| O | `7a0f04a4` | `e987d6b1` | two buffers taken once, base64 in place, part sizes with a fallback, 16 byte tests at both ends of a run | 9.77 s |
| P | `fc027633` | `9e13a09a` | 4 byte tests, the pixel fixed at 4 bytes, the run cap that was dead code removed | 9.55 s |
| Q | `26a78e19` | `cf4089a7` | the ack names `write_ms`; the first complete pass, 6 of 6 | 9.39 to 9.55 s |
| R | `3380443c` | `b7ad4663` | a collection before the ack reads `gc_mem_free`; the build of the tables | 9.41 to 9.71 s |

The image sizes and digests are in `builds.json`; every image lies in `/opt/bench/backups/specter-hil-<first 8 hex>.bin` on the bench host.

## How the dump works

1. The board reads the registers of display layer 1 (`LTDC_L1_*`, offsets from `stm32f469xx.h`): address, pitch, lines, window width, pixel format, background colour, whether the layer is on. On the board this is `0xC0000000`, 480 × 800, pitch 1920, ARGB8888, bytes in the order B, G, R, A.
2. It refuses what it cannot read, with a `ValueError` that reaches the host as `{"where": "fb", "event": "error", ...}`: layer off, a pixel format other than ARGB8888, a pitch that is not a multiple of 4, a framebuffer outside the SDRAM.
3. After `gc.collect()` it takes two buffers, once per dump: `out` for the records (the part size plus 8) and `line` for the JSON line with the base64. It tries part sizes 600, 300, 150, 75 bytes and takes the first whose two buffers fit; the ack names it in `part_bytes`. The console log of the last story is in the evidence (`acks-build-r.json`, 7 dumps): every ack names 600, and the part counts of all 46 captures fit no larger part (a part takes one more record after 600 bytes, so it can hold 606).
4. The search writes records into `out`: the length of a run of equal pixels (1 to 254, or 255 followed by the length as two bytes little-endian for 255 to 65536), then the four bytes of the pixel. A run may cross the end of a row. A run is measured from its first pixel: four pixels byte by byte, then spans compared through memoryviews, doubled until one differs and halved again down to four pixels, then byte by byte once more.
5. Whenever `out` holds a part, the board writes one line: `{"event": "fb", "part": n, "data": "<base64>"}`, 851 bytes at most including its line end, in one `uart.write`.
6. The last line is the ack: `{"event": "ack", "cmd": "fb", "ok": true, "parts", "runs", "bytes", "part_bytes", "ms", "write_ms", "gc_mem_free"}`. `write_ms` is the part of `ms` spent inside `uart.write`; `gc_mem_free` is taken after a collection (finding 6).
7. The host joins the parts by number, decodes the records into pitch × lines bytes, and reads them with Pillow as "BGRA". Where every pixel has alpha 255 the PNG is RGB; otherwise the pixels are composited over the controller's background colour.

The header, sent before the parts, is the geometry as read: on every screen of the pass `{"base":"0xc0000000","event":"fb","bg":"0x0","lines":800,"pf":0,"pixels":384000,"w":480,"pitch":1920,"fmt":"rle","bpp":4}`.

## Results

### The dump on the board, build R: 6 of 6 stories, 46 captures, no error on the console

| story | steps | without captures (build L, the stories report) | with captures, build R | captures | of which the captures, host's clock | simulator, with captures |
|---|---|---|---|---|---|---|
| crawl.001 | 9/9 | 44.8 | 159.7 | 9 | 115.2 | 10.4 |
| crawl.006 | 8/8 | 42.8 | 152.8 | 8 | 111.5 | 9.2 |
| crawl.009 | 8/8 | 133.5 | 243.9 | 8 | 110.7 | 97.8 |
| crawl.033 | 4/4 | 25.8 | 73.2 | 4 | 48.5 | 4.6 |
| edge.018 | 5/5 | 27.3 | 83.3 | 5 | 56.4 | 5.7 |
| edge.008 | 6/6 | 36.3 | 127.3 | 6 | 91.1 | 7.0 |

The columns "without captures" and "with captures" are the story's own `seconds` in `run_stories.py`: that clock starts after the fresh start and after the capture of the first screen, and ends with the story. The last column is the sum of the captures taken after the steps; the capture of the first screen comes before the clock.

One capture takes 6 550 to 22 686 ms on the board's own clock, 22 234 to 114 837 bytes as records, 4 396 to 22 901 runs. By screen:

| screen | captures | ms | bytes | runs |
|---|---|---|---|---|
| Choose your PIN code (PinScreen) | 6 | 9409 to 9685 | 40462 to 42266 | 8044 to 8404 |
| Confirm your PIN code (PinScreen) | 6 | 9426 to 9706 | 40622 to 42426 | 8076 to 8436 |
| What do you want to do? (Menu) | 6 | 11581 to 11616 | 54874 | 10858 |
| Your recovery phrase: (NewMnemonicScreen) | 4 | 15801 to 16214 | 82181 to 84675 | 16395 to 16893 |
| What do you want to do? (Menu) | 4 | 14040 to 14059 | 70652 | 13966 |
| What do you want to do? (Menu) | 2 | 6550 to 6553 | 22234 | 4396 |
| Default  #708092 (WalletScreen) | 4 | 16393 to 16925 | 74808 to 77249 | 14874 to 15365 |
| Default (Menu) | 1 | 10789 | 49276 | 9736 |
| Export wallet Default (Menu) | 1 | 7990 | 31105 | 6149 |
| Export wallet Default (QRAlert) | 1 | 18779 | 82946 | 16520 |
| Select the key (Menu) | 2 | 15175 to 15177 | 76691 | 15125 |
| Your master public key (XPubScreen) | 2 | 22505 to 22686 | 113646 to 114837 | 22664 to 22901 |
| Select wallet type to create (Menu) | 1 | 9847 | 42464 | 8378 |
| Name your wallet (InputScreen) | 1 | 9641 | 40408 | 8048 |
| Device settings (Menu) | 3 | 11669 to 11733 | 55422 | 10932 |
| About this device (Alert) | 1 | 14388 | 73330 | 14596 |
| Communication settings (Menu) | 1 | 10010 | 44891 | 8879 |

The two captures of build N's pass that failed are among them: the keyboard ("Name your wallet") and "Your master public key" on build R take 9 641 and 22 505 to 22 686 ms.

### Simulator against board, shot by shot: 46 shots, the same screen every time, 16 pixel-identical, 30 different in their content only

Both sides deliver 480 × 800. "over 32" counts pixels in which some channel differs by more than 32 of 255, "at all" any difference; both are percentages of the 384,000 pixels, given for the shots of the row as a range where they differ.

| what differs | shots | over 32 | at all |
|---|---|---|---|
| nothing: the plain menus, and the keyboard with its typed text | 16 | 0.000 % | 0.000 % |
| the firmware version under the title (settings menus) | 4 | 0.237 % | 0.340 % |
| the anti-phishing word and the shuffled digits (PIN screens) | 12 | 0.383 to 0.571 % | 0.457 to 0.649 % |
| the order of the wallet types (IMP-034) | 1 | 0.747 % | 0.871 % |
| the recovery phrase | 4 | 1.496 to 1.738 % | 1.716 to 1.954 % |
| version, commit, mode, protection, build type (About this device) | 1 | 4.205 % | 4.618 % |
| QR code and address of the receiving address (wallet screens) | 4 | 4.902 to 7.927 % | 5.088 to 8.111 % |
| the QR code of the export alert | 1 | 11.681 % | 11.681 % |
| 'Save to SD card': enabled in the simulator, disabled on the board (IMP-035) | 1 | 7.992 % | 8.010 % |
| the xpub text and its QR code | 2 | 8.456 to 8.636 % | 8.865 to 9.045 % |

Six of the pairs are in the evidence directory as side-by-side PNGs (simulator, board, overlay): a menu that is pixel-identical, the keyboard that is pixel-identical, the version line under a title, the order of the wallet types, the export menu with its card button, the About screen. The other pairs are not committed: they show a recovery phrase, a PIN screen, a receiving address or an xpub of a test device.

What was checked beyond the numbers: the bands of differing rows were read against the pictures for the PIN screen, the export menu, the About screen, the settings menu, the wallet-type menu, a wallet screen and the keyboard. In every case the overlay marks exactly the text or the code that differs in content, and nothing else: no edge, no offset, no different colour elsewhere.

Three of the rows are behaviour, not content, and are on the books:

- **The order of the wallet types** is the difference that makes crawl.006's trace differ between the targets (IMP-034). The screenshot `crawl.006.08` is a second, independent sighting; the step 2 evidence `crawl.006.board.layout.json` against `crawl.006.simulator.layout.json` has the same two orders in the button lists. The cause, found on 2026-12-07, is in the compiler, not the device:
    - The application writes `descriptors = OrderedDict({...})` with a dict literal of four keys, inline in the call, and pops the key of the recommended type (`src/apps/xpubs/xpubs.py`, `create_wallet`). In this interpreter's compiler the literal source text `OrderedDict({...})` is a special case (`py/compile.c`, "handle special OrderedDict constructor"): no dict is built; the items go into the empty `OrderedDict` one by one, in the order of the source. The special case is compiled into a compiler binary only when that binary is built with `MICROPY_PY_COLLECTIONS_ORDEREDDICT`.
    - Any other dict is a hash table. The interpreter's string hash is djb2 with XOR, cut to 16 bits (`py/qstr.c`, `MICROPY_QSTR_BYTES_IN_HASH` = 2); with the table of a four-item literal the keys land as `zpub`, `legacy`, `taproot`, `ypub`, and an `OrderedDict` filled by walking that table shows, after the pop, Legacy, Taproot, Nested Segwit: the board's order, to the letter (`wallet_type_order.py` in the evidence; its hashes equal the ones the simulator's interpreter prints for `hash()`).
    - The simulator runs the application from source and compiles it at run time with its unix binary, which has the special case: source order, Nested Segwit, Legacy, Taproot. The board's application is frozen into the image as bytecode from `bin/mpy-cross`, which is built in `mpy-cross/` without that option (`py/mpconfig.h` has 0 as the default), so the frozen code takes the hash table's order. On the host the simulator's binary shows both behaviours for one and the same module, by the shape of the call alone (`ordered_dict_probe.py` and its output in the evidence); the same probe on an interpreter built from the worktree's source gave the same three lines.
    - What it is not: the hash has 16 bits on both targets, so an explanation by integer width (which I held for an hour) is wrong. Two things about `bin/mpy-cross` look alarming and are not: its banner ("v1.10 on 2022-11-07, mpy v5" against a tree that says 1.12) is generated from git, the nearest tag and the date of the commit it was built from; and in the worktree it was built from the fork's older commit (`6bdf1b6`) and not rebuilt when the submodule moved on, with no difference in `py/` between the two commits.
    - Not shown on the host on 2026-12-07: the frozen-code path itself. Neither host binary would load the output of `bin/mpy-cross` ("incompatible .mpy file"), so that the board's bytecode comes out of the hash table was concluded from the compiler's source and the board's order, which equals the computed one. Shown since 2026-12-08: `ordered_dict_frozen_probe.sh` in the evidence loads one probe module into the unix binary in two forms, compiled by the binary at run time and as an `.mpy` that `bin/mpy-cross` made with `-mcache-lookup-bc`. The first prints `ypub, legacy, taproot` after the pop, the simulator's order; the second `legacy, taproot, ypub`, the board's; on both unix binaries. The earlier refusal was the feature byte (finding 12).
    - The application's version is not the cause. The bytecode in the old simulator's binary is of another commit (`create_wallet` there has `BUILD_MAP 3` and asks `_supports_taproot()` before it adds taproot; `bytecode/xpubs-create-wallet-old-simulator-binary.txt`), but the simulator never runs that bytecode, and a simulator from the board's commit shows the same two orders (the control, next section).
    - Where the simulator's code comes from. The launcher runs as a script, so the first entry of `sys.path` is the launcher's directory and not the empty entry; the modules frozen into a binary are looked up by their relative name and are found only through an empty entry; the launcher appends the source tree, and the tree is on disk. So the simulator compiles the source of `SPECTER_LEGACY_ROOT` at run time (`where_from.py` and its output in the evidence). The pass of 2026-12-07 ran the checkout as it stood then, `docs/roadmap` at `8eab8c3`; the bytecode in that binary is of `564510f`, the tip of `feature/hil` when it was built.
- **"Save to SD card"** is an enabled button in the simulator and a disabled one on the board: the board has no card (IMP-035), and the application gives the entry its action only when a card is present.
- **The firmware version** under a title: "unknown" in the simulator, "1.10.5" on the board; the About screen differs in the same way by nature (commit, mode, read and write protection, build type).

### The control: a simulator from the board's commit, from source and on frozen bytecode

Every difference of the pass above has two candidate causes: the simulator's application is not the board's, or the two targets differ. To tell them apart the same six stories ran on two more simulators, against the same board pass (build R), with the same two scripts:

| pass | simulator binary | the application it ran | stories | pixel-identical | different |
|---|---|---|---|---|---|
| the pass above | the old checkout's, `fdf063db`, built 2026-11-26 15:41 | the checkout's source, compiled at run time: `docs/roadmap` at `8eab8c3` | 6 of 6 | 16 | 30 |
| same commit, from source (2026-12-08, 00:32 to 00:35 CET) | rebuilt from the worktree: `a2df2d06`, 2 592 184 bytes | the worktree's source, compiled at run time: `df34917`, the commit of the board's firmware | 6 of 6 | 16 | 30 |
| same commit, frozen bytecode (2026-12-08, 00:47 to 00:49 CET) | the same binary | the bytecode embedded in it, made by `bin/mpy-cross` from the same commit | 6 of 6 | 17 | 29 |

Shot by shot, in the rows of the table above, "over 32":

| what differs | shots | old simulator | same commit, from source | same commit, frozen bytecode |
|---|---|---|---|---|
| nothing: the plain menus, and the keyboard with its typed text | 16 | 0.000 % | 0.000 % | 0.000 % |
| the firmware version under the title (settings menus) | 4 | 0.237 % | 0.237 % | 0.237 % |
| the anti-phishing word and the shuffled digits (PIN screens) | 12 | 0.383 to 0.571 % | 0.391 to 0.572 % | 0.398 to 0.522 % |
| the order of the wallet types (IMP-034) | 1 | 0.747 % | 0.747 % | 0.000 % |
| the recovery phrase | 4 | 1.496 to 1.738 % | 1.400 to 1.535 % | 1.435 to 1.708 % |
| version, commit, mode, protection, build type (About this device) | 1 | 4.205 % | 2.978 % | 2.978 % |
| QR code and address of the receiving address (wallet screens) | 4 | 4.902 to 7.927 % | 5.130 to 7.923 % | 5.414 to 8.199 % |
| the QR code of the export alert | 1 | 11.681 % | 6.761 % | 7.054 % |
| 'Save to SD card': enabled in the simulator, disabled on the board (IMP-035) | 1 | 7.992 % | 7.992 % | 7.992 % |
| the xpub text and its QR code | 2 | 8.456 to 8.636 % | 8.136 to 8.434 % | 6.516 to 8.271 % |

- **From source, the commit changes nothing.** The simulator rebuilt from the worktree is identical to the board on the same 16 shots as the old simulator, and the wallet-type menu differs by the same 0.747 %: it is compiled by the unix binary, with the special case, whatever the commit.
- **On frozen bytecode, the wallet-type menu joins the identical shots.** With the application loaded from the bytecode of `bin/mpy-cross`, the same binary shows the board's order: `crawl.006.08` is pixel-identical (0.000 %, against 0.747 % in the first pass). The two side-by-side PNGs are in the evidence (`side-by-side-wallet-type-order-same-commit.png` and `-same-commit-frozen.png`).
- **The other 29 shots differ in every pass**, "at all" 0.340 to 8.696 %: the secrets the device draws (the recovery phrase, the shuffled digits and the anti-phishing word, the keys behind the QR codes), the version line, the About screen, the card button. Their percentages move from pass to pass with the secrets; no overlay of these passes was read against the pictures a second time.
- **How the third pass was had.** `MICROPYPATH=:` in the environment of the simulator puts an empty entry into `sys.path` before the launcher's paths; nothing in the launcher or the harness changed. `where_from.txt` shows the switch working for both binaries: with the empty entry, `specter` comes from `specter.py`, the frozen name, and the old binary answers that it has `_supports_taproot`, which its source tree lacks.

## Findings on the way

1. **A register arrives signed.** `machine.mem32[0x400168AC]` is −1073741824 on the board, where `0xC0000000` was meant (build M read the framebuffer from a wrong address for that reason). The board is 32-bit and the register comes back as a signed int. `fb_reg` masks negative values to 32 bits and leaves other values alone, so the same code reads a 64-bit host address on the unix build.
2. **The heap fragments, it does not empty.** On build N two screens failed with `memory allocation failed, allocating 864 bytes` and `gc_mem_free` 23856 (keyboard), and 856 bytes with 28208 free (the xpub screen). The coder of build N grew one record buffer append by append (every growth is a new allocation and a copy), let `binascii.b2a_base64` return a second copy of the part, and held the base64 result of 600 bytes, 812 characters, as one block. The application's keyboard and xpub screens leave the heap in smaller pieces than the PIN screen does, and no piece of 856 bytes was left. Since build O the dump takes two buffers once, after a collection, writes into them by index, encodes in place, and falls back to smaller parts when a buffer does not fit. The two screens have been captured on every build since.
3. **The dump is wire-bound.** In the 7 dumps of the last story of the pass, 59 to 71 % of the board's milliseconds went into `uart.write`. 115200 baud carry 11.52 KB/s; a PIN screen is 56 479 bytes on the wire in 68 parts, so about 4.9 s of its 9.38 s are the line. What the search costs on top is 3.85 s for 8 002 runs, about 0.48 ms per run. Three rounds on the search brought the PIN screen from 10.45 s (N) to 9.77 s (O) to 9.55 s (P) to 9.38 s (R). On the 22 screens whose picture is the same in all three passes the board's clock shows −13 to +14 % for R against N per screen, −6 % over all of them; on three of them it is slower:

    | screen | records, bytes | build N, ms | build Q, ms | build R, ms | R against N |
    |---|---|---|---|---|---|
    | crawl.001.03 Menu | 54 874 | 11877 | 11586 | 11594 | −2 % |
| crawl.001.05 Menu | 70 652 | 15828 | 14038 | 14044 | −11 % |
| crawl.001.06 Menu | 22 234 | 5766 | 6549 | 6553 | +14 % |
| crawl.001.08 Menu | 49 276 | 11288 | 10763 | 10789 | −4 % |
| crawl.001.09 Menu | 31 105 | 7533 | 7975 | 7990 | +6 % |
| crawl.006.03 Menu | 54 874 | 11859 | 11567 | 11597 | −2 % |
| crawl.006.05 Menu | 70 652 | 15746 | 14017 | 14059 | −11 % |
| crawl.006.06 Menu | 76 691 | 17218 | 15166 | 15175 | −12 % |
| crawl.006.08 Menu | 42 464 | 11234 | 9834 | 9847 | −12 % |
| crawl.009.03 Menu | 54 874 | 11866 | 11558 | 11581 | −2 % |
| crawl.009.05 Menu | 70 652 | 15821 | 14015 | 14040 | −11 % |
| crawl.009.06 Menu | 22 234 | 5795 | 6551 | 6550 | +13 % |
| crawl.033.03 Menu | 54 874 | 11882 | 11566 | 11585 | −2 % |
| crawl.033.04 Menu | 55 422 | 12995 | 11659 | 11675 | −10 % |
| crawl.033.05 Alert | 73 330 | 14854 | 14366 | 14388 | −3 % |
| edge.008.03 Menu | 54 874 | 11867 | 11578 | 11594 | −2 % |
| edge.008.05 Menu | 70 652 | 15964 | 14025 | 14054 | −12 % |
| edge.008.06 Menu | 76 691 | 17350 | 15186 | 15177 | −13 % |
| edge.018.03 Menu | 54 874 | 11881 | 11588 | 11616 | −2 % |
| edge.018.04 Menu | 55 422 | 13029 | 11661 | 11669 | −10 % |
| edge.018.05 Menu | 44 891 | 10168 | 10011 | 10010 | −2 % |
| edge.018.06 Menu | 55 422 | 13337 | 11737 | 11733 | −12 % |

    The slower ones are the menu of 22 234 bytes (2 shots: 5 766 to 6 553 ms, 5 795 to 6 550 ms) and the menu of 31 105 bytes (1 shot: 7 533 to 7 990 ms), the two smallest menus of the pass; I did not chase why. The rest is the wire, and it does not move without fewer bytes or a faster console.
4. **What a Python-level search costs on this interpreter.** Three ideas were tried and measured, two of them wrong. (a) "The span probes are slow because each one makes four objects; replace them with byte tests": with sixteen byte tests at both ends of a run (build O) the dump was no faster than with thirteen probes. A byte test is about a hundred bytecodes on this interpreter, which costs as much as a probe's four objects. With four unrolled byte tests (build P) it got faster. (b) "Reuse the views and pre-cut slice objects between probes": impossible, `slice(...)` raises `TypeError: cannot create 'slice' instances` on this interpreter; slices exist only as the compiler makes them. (c) "Measure on the unix build": meaningless for speed, because the unix build copies a memoryview slice where the board's is a view (a heap-locked loop over slices exhausted a 64 MB unix heap where on the board no byte is copied). Results are identical on both; timing is not.
5. **The console server delivers in steps of 50 ms.** Chunks reach the host every 50 ms, up to 576 bytes each, which is exactly 50 ms at 115200 baud; so the link runs at its nominal rate while the board writes, and inside `uart.write` the board sees about 89 % of the nominal rate (56 479 bytes in 5.53 s). Small answers carry a flat 50 to 100 ms. Timed from the host, a dump therefore looks slower than the board's own `ms` says by a fixed half second or so, and the rate "on the wire" is not the baud rate.
6. **`gc_mem_free` after a dump is garbage until the next collection.** This interpreter frees nothing when an object goes out of scope; the search's short-lived objects stay on the heap until a collection runs. On build Q the acks of the last story reported between 2 560 and 32 304 bytes free (`acks-build-q.json` in the evidence): the litter of the search, not the screen. Build R collects before it reads the figure; its acks of the same story read 29 104 to 57 440 bytes (`acks-build-r.json`), going down as the story goes on. The ack of build N's failures was read in the error path, after the frames of the dump were gone, so those numbers (23856, 28208) are real.
7. **The stripe at the top of every screen is part of the interface.** The simulator captures of the stories report showed a thin blue line in row 0, noted there as a possible X11 artifact. The board renders the same stripe in the same rows: it is not an artifact of either side.
8. **The records did not change with the search.** For a screen whose content is the same in every pass (the menus) builds N, Q and R put the same bytes on the wire (the main menu 54874 bytes, the menu with the accounts 70652, the small menu 22234): the format was kept and the rewrite is a pure change of speed.
9. **A bug of my own, caught by the offline test before it reached the board.** The in-place base64 encoder computed the third character of a group before it had read the third byte, so the top two bits of every third byte of a full group were lost (`ff` became `3f`). A round trip of ten images found it in the first run; the encoder now agrees with `binascii` on every length of a fixed sequence and on 300 random blobs, and a fourth mutant (the alpha byte left out of the pixel test) was needed before a dropped byte comparison would fail the suite.
10. **The simulator and the board do not get their bytecode from the same compiler.** The simulator compiles the application from source when it imports it, with its unix binary; the board runs bytecode that `bin/mpy-cross` made at build time. The two compilers are built from the same tree but not with the same options (`mpy-cross/` leaves `MICROPY_PY_COLLECTIONS_ORDEREDDICT` at its default, 0; the unix port sets 1), and at least one visible behaviour hangs on that: the order of the wallet types (the bullet above). The worktree's `bin/mpy-cross` is a copy that came with the tree: built from the fork's older commit, not rebuilt when the submodule moved on, with no difference in `py/` between the two. The unix binary loads the output of `bin/mpy-cross` only when it is made with `-mcache-lookup-bc` (finding 12), which is why the first probe could not show the frozen-code path. The control pass above closes the account: a simulator on that bytecode shows the board's order of the wallet types, to the pixel. IMP-037 is measured and its remedy is demonstrated; whether the harness runs the simulator that way is the owner's decision (Next, item 4).
11. **The simulator runs the source tree on disk, not the bytecode in its binary.** The unix interpreter finds a frozen module by comparing the path it is looking for with the relative names in its list, so only an empty entry in `sys.path` leads to it. Run with `-c`, it has that entry; run with the launcher as a script, the first entry is the launcher's directory, the launcher appends the source tree, and every module of the application is read from `<root>/src` and compiled at run time. `where_from.py` in the evidence shows it for both binaries: `specter.__file__` is `/root/src/specter-diy/src/specter.py` with the launcher's path, and `specter.py`, the frozen name, with an empty entry in front. Three consequences. The screenshots of a simulator pass depend on the state of the checkout at run time, which no manifest recorded; `sim_identity.py` (in the evidence, `simulators.json` is its output) records the binary, its bytecode and the source tree. The pass of 2026-12-07 did not run what I took for the old simulator's application: the checkout is on `docs/roadmap` at `8eab8c3` (and has been since 2026-11-26 by its reflog), with the four-key literal and no `_supports_taproot`, while its binary embeds `564510f`. And the switch to the embedded bytecode is one variable in the environment, `MICROPYPATH=:` (the unix main turns a leading colon into an empty entry), with no change to the launcher or the harness.
12. **An `.mpy` carries a feature byte, and a build insists on its own.** The byte says whether the code was compiled with the cache for map lookups (`MICROPY_OPT_CACHE_MAP_LOOKUP_IN_BYTECODE`). The unix build enables the cache and its Makefile gives `-mcache-lookup-bc` to `bin/mpy-cross` for the frozen modules: feature byte `0x3`. The board's modules carry `0x2`. A unix binary refuses the other byte with `ValueError: incompatible .mpy file` (`ordered_dict_frozen_probe.txt`: the probe module made without the flag is refused by both binaries), which is why the board's frozen modules cannot be loaded on the host as they are, and why `bin/mpy-cross` without the flag makes bytecode for the board, not for the host. The cache is a cache of name lookups; the third pass ran with it and is pixel-identical to the board on the wallet-type menu, the screen where the two compilers part. The board on bytecode of the other byte was not tried.
13. **The bytecode of the two targets is the same.** A disassembler for the fork's bytecode is in the evidence (`bytecode/mpydis.py`, with `decode_all.py` and `frozen_cmp.py`). Every module of the board's build, of the same-commit simulator and of the old binary decodes to the end of its record (142, 143, 152 modules, none failed). The board's frozen modules against the same-commit simulator's: 140 common, 139 identical once the cache annotations and the jump distances are dropped, one different, `display.mpy`; only in the board's build: boot.mpy, trace_board.mpy; only in the unix build: pyb.mpy, tcphost.mpy, uscard.mpy. The bytecode `bin/mpy-cross` makes does not depend on the target. The old simulator's binary against the board: 124 of 140 identical, 16 different, 12 modules only in that binary (8 under `keystore/`: the Java Card applets and the card keystores; and pyb, tcphost, test_mode, uscard) and 2 only in the board's (boot.mpy, trace_board.mpy): the application of another commit, and none of it ran (finding 11).
14. **The header of the user modules is not rewritten.** The unix build writes `build/genhdr/moduledefs.h` from the sources it knows, once, and rewrites it only when one of them changes. The first build of the same-commit simulator (2026-12-07 22:58, `build-simulator-unix-1.log` in the evidence) included the user modules but did not write the header: one written at 22:57, which named a single module (`uarray`), stayed. The binary linked, and at its first story it stopped with `ImportError: no module named 'lvgl'`: none of the user modules was registered. The build of 00:01 (`build-simulator-unix-2.log`) linked the same header again. A clean build (`build-simulator-unix-3-clean.log`) wrote the header with all 9 modules (`SDL`, `hashlib`, `hmac`, `lvgl`, `qrcode`, `secp256k1`, `uarray`, `udisplay`, `uembit`) and its binary ran the six stories. A simulator built in a tree that was built before is to be distrusted until `sim_identity.py` shows the modules.

## Negative checks

The board-side code is plain text that the offline test executes on the unix build of the interpreter with a stub of `machine`, `uctypes` and `gc` (`tools/legacy_sim/test_fb_dump.py`, 12 tests, 3 s). It dumps 13 synthetic images, checks every one three ways (the records decode to the image again, the decoded bytes equal the image, and the PNG the harness makes shows the pixels), and repeats the smallest one with large allocations refused. The images: a solid frame (runs at the limit of 65536), 480 rows of one colour each (runs that end at the row end and cross it), text (short runs and long ones), noise (every pixel its own run, 160 parts of 600 bytes), a frame at `0xC0000000` (the register that arrives signed), runs of 254 and 255 pixels (the record changes shape), pixels with alpha (the compositing path of the host), a staircase of runs 1 to 80 pixels long, four rows in which neighbouring pixels differ in exactly one byte (a search that ignores a byte merges pixels there), and one-line images of one, two and three runs (the last base64 group is short). Four geometries are refused instead: the layer off, an odd pitch, a framebuffer outside the SDRAM, and RGB565. One scenario makes every `bytearray` over 200 bytes fail: the dump must fall back to the smallest part, 75 bytes, and still decode.

Four defects were put into the code on purpose, and each one fails the suite (`mutants.py` and `mutants.txt` in the evidence): the fallback to smaller parts removed; the last byte test of a run skipped; the halving search moving the wrong end; the alpha byte left out of the pixel test. A fifth, the run cap removed, passed the suite: the cap was dead code, since the search never looks further than the cap, and it was deleted.

## What is not proven

- Speed. One capture is 6 550 to 22 686 ms; the floor at 115200 baud is the number of bytes, and two ways to cut them are designed but not built: a second record kind, a vertical run ("the next k pixels are the pixel one row up"), simulated on the 46 board captures of build Q's pass, which gives 73 % of the bytes, 74 % of the records (`vertical_runs_simulation.py`); and a palette of recent pixel values, estimated at a further fifth, not simulated. A run-length search in C would make the search's share vanish. A faster console would need the serial server's baud and the board's to change together.
- Coverage. Six stories of the two suites: 46 screens of the eleven kinds the six stories reach. The other 91 story lines were not captured.
- Alpha. Whether any real screen has a pixel with alpha other than 255 was not measured; the host's compositing path ran on synthetic images only.
- The heap after a screen. The ack's `gc_mem_free` of build R is after a collection with the dump's two buffers alive; what the application itself holds per screen was not investigated.
- The 89 % of the nominal rate inside `uart.write` is measured, not explained.
- Why some sparse menus dump slower on R than on N (the table in finding 3) was not investigated.
- That the 29 shots which differ in every pass differ by nature only. Their rows are the same in all three passes and their overlays of the first pass were read against the pictures; the overlays of the two control passes were not.
- Why the simulator shows "unknown" as the firmware version when it runs the board's commit, from source or from bytecode: not investigated.
- The state of the old checkout's source tree on 2026-12-07, at the time of the first pass. Nobody looked then; its reflog shows no checkout since 2026-11-26 and its working tree is clean now, apart from the submodule.
- The board on bytecode of feature byte `0x3`, and a unix binary without the cache: not built, not tried.
- The disassembler is my own. Every record of three builds decodes to its end, and where its listing meets a behaviour on the host (the wallet-type order) the two agree; it was not compared with another disassembler.
- Whether the trace of a story differs between the targets once the simulator runs frozen bytecode: only the screenshots were compared in the control passes. crawl.006's trace is the case to run (IMP-034).
- The verdicts in the table are those of `pairs_run.py`: the steps ran and every screen satisfied the story's expectation. The traces were not compared in this pass; that is the stories report's step2-board-stories.md.

## Corrections to earlier records (2026-12-07)

- In the session notes of this unit the PIN screen dump was first put down as "about 0.65 ms per run, 13 probes with four allocations each, 5.3 s of search" and "wire-bound at 5.3 KB/s". Both were inferences from timings taken on the host. Measured on the board (build R): 0.48 ms per run and 3.85 s of search for the PIN screen, and the line at about 89 % of the nominal rate inside `uart.write`. The first number overstated the search, the second understated the line.
- The same notes first said the thin blue line in row 0 of the simulator captures might be an X11 artifact. The board shows it too: it is the interface (finding 7).
- The ack of builds N to Q reported `gc_mem_free` after a dump without a collection; those figures (for example 2560 on the xpub screen) are the search's litter, not free memory. Build R reads the figure after a collection.
- The dump of build M read its geometry wrong (the signed register); corrected in build N with `fb_reg`.

## Corrections to earlier records (2026-12-08)

- My session notes put the old simulator's application at `564510f`, the commit its binary reports when it is asked. That is the commit of the bytecode in the binary; what the simulator ran on 2026-12-07 was the checkout's source, `docs/roadmap` at `8eab8c3`, as the inventory of step 0 has it (finding 11).
- This report first said that neither host binary loads the output of `bin/mpy-cross`, and left it there. They do, when it is made with `-mcache-lookup-bc` (finding 12); the probe of 2026-12-07 could not show the frozen-code path for that reason, and the report said so without chasing it.
- At the start of 2026-12-08 I took the 30 differing shots for an application version of the old simulator, on the strength of the bytecode embedded in its binary. Wrong twice over: the simulator does not run that bytecode, and the board's own commit differs on the same shots (the control).

## For the port

- **The bar for a renderer of the port.** Two renderers of the same legacy code, SDL on the unix build and LTDC on the board, agree to the pixel on 17 static screens once the simulator runs the bytecode of the board's compiler, and on 16 while it compiles the source at run time: the wallet-type menu is the one in between. A port's renderer can be held to the same: zero differing pixels on the static screens, and on screens with content of their own the bands of that content masked. The tool is there: `compare_images` with thresholds 32 and 0, and `pairs_compare.py` for the bands.
- **Screens that differ by nature need a mask** in any comparison of two targets: the version line under a title, the About screen.
- **The order of the wallet types on the device is not the order in the source** (IMP-034); the port needs the owner's word on which order it follows. If the source order is wanted, the application can have it on both targets by building the `OrderedDict` from a list of pairs, a small change to the legacy application that I have not made.
- **One compiler for both targets.** A simulator that is to stand in for the device should run bytecode from the same compiler as the device (IMP-037), or differences like the wallet-type order will keep turning up as false ones. It can, today: the same simulator binary with `MICROPYPATH=:` runs its embedded bytecode and shows the board's order, to the pixel. The bytecode has to be rebuilt with the board's image, or the simulator stands in for another commit.
- **The dump code is Python and costs its line.** A firmware of the port can expose the same protocol from C: the search over 1.5 MB is a few milliseconds there, and a dump would take as long as its bytes.

## Next

1. The owner's word on IMP-034 (which order the port follows) and on IMP-035 (a card for the board); then the wallet-type order of the port and the five card lines.
2. The camera half of step 2: the S20 seat, the phone's position, pictures of the panel next to the captures of the framebuffer.
3. If dumps must be quicker: the vertical run record first (simulated gain known), measured on the board with `write_ms` and `ms` of the ack.
4. The owner's word on IMP-037: whether the harness runs the simulator on the bytecode of `bin/mpy-cross` by default (`MICROPYPATH=:` does it today with no change to the code; a line in the launcher or the harness would make it the rule), and whether the legacy application may change for IMP-034 (a list of pairs instead of a dict literal).

## How to run

```
# the board-side code and its offline test (specte-rs checkout)
.venv/bin/python tools/legacy_sim/test_fb_dump.py
.venv/bin/python tools/legacy_sim/gen_trace_board.py --out <specter-diy worktree>/hil
# in the specter-diy worktree root: the image
heavy make -j20 disco FROZEN_MANIFEST_DISCO=../../../../manifests/hil.py
# the pairs of a run (the two scripts of the evidence directory; the serial one needs SPECTER_BOARD_CONSOLE)
python3 pairs_run.py legacy_sim pairs/sim   crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008
python3 pairs_run.py serial     pairs/board crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008
python3 pairs_compare.py pairs sim board
# the control passes of 2026-12-08 (pairs2/board is a link to pairs/board). In the specter-diy worktree root, clean (finding 14):
make -C f469-disco/micropython/ports/unix USER_C_MODULES=../../../usermods FROZEN_MANIFEST=../../../../manifests/unix.py clean
heavy make -C f469-disco/micropython/ports/unix -j12 USER_C_MODULES=../../../usermods FROZEN_MANIFEST=../../../../manifests/unix.py CFLAGS_EXTRA="-Wno-dangling-pointer -Wno-enum-int-mismatch -DMICROPY_NLR_SETJMP=1"
cp f469-disco/micropython/ports/unix/micropython bin/micropython_unix
# then as for the first pass, with the worktree as SPECTER_LEGACY_ROOT, once from source and once on frozen bytecode.
# As run on 2026-12-08 the first was the default and the second came from MICROPYPATH=:; since the harness change of the same
# day (step2-compiler-parity.md) the first needs SPECTER_LEGACY_CODE=source, MICROPYPATH no longer reaches the simulator,
# and the second is the default:
SPECTER_LEGACY_ROOT=<worktree> SPECTER_LEGACY_CODE=source tools/netns-exec .venv/bin/python pairs_run.py legacy_sim pairs2/sim        crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008
SPECTER_LEGACY_ROOT=<worktree> tools/netns-exec .venv/bin/python pairs_run.py legacy_sim pairs2/sim-frozen crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008
python3 pairs_compare.py pairs2 sim board            (writes compare.json, diffs/, side/; keep them under other names: compare-source.json, diffs-source, side-source)
python3 pairs_compare.py pairs2 sim-frozen board    (the same three names, for the frozen pass)
# which code the simulator runs, and the frozen-code path of OrderedDict on the host (files of the evidence directory)
SDL_VIDEODRIVER=dummy <root>/bin/micropython_unix where_from.py <root>            # the source tree
MICROPYPATH=: SDL_VIDEODRIVER=dummy <root>/bin/micropython_unix where_from.py <root>  # the embedded bytecode
sh ordered_dict_frozen_probe.sh <worktree>/bin/mpy-cross <worktree>/bin/micropython_unix <old checkout>/bin/micropython_unix
python3 sim_identity.py <old checkout> <worktree>
# the bytecode of the targets (bytecode/ of the evidence directory)
python3 bytecode/decode_all.py <board frozen_mpy> <unix frozen_mpy>
python3 bytecode/frozen_cmp.py <board frozen_mpy> <unix frozen_mpy>
python3 bytecode/mpydis.py <frozen_mpy>/apps/xpubs/xpubs.mpy create_wallet
# this report's tables: fb_report.py <evidence dir> step2-fb-template.md <output> <dir that holds pairs/ and pairs2/>
# one capture from Python (specte-rs checkout)
#   d = DeviceSession(target="serial", fresh=True, screenshots=True, artifacts="artifacts")
#   d.capture("pin")   # -> artifacts/screens/pin.png
#   d.close()
```
