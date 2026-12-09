# The framebuffer of the board through the console, one PNG per screen

What this is: the test console of the legacy firmware answers `!fb` with the picture the display controller of the STM32F469 board is scanning out, run-length coded and base64 in JSON lines; the harness of specte-rs decodes it into a PNG. Six stories ran once on the simulator and once on the board with a capture after every step, {{SHOTS}} screens, and every pair is compared pixel by pixel. Two control passes on a simulator from the board's commit show which differences are the targets' and which the simulator's compiler's.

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
| Date | 2026-12-07: simulator pass {{SIM_TIME}} CET, board passes {{N_TIME}} (build N), {{Q_TIME}} (build Q), {{R_TIME}} (build R). 2026-12-08: two control passes on the simulator against the same board pass, {{CTRL_SRC_TIME}} (the board's commit, from source) and {{CTRL_FRZ_TIME}} (the board's commit, frozen bytecode) |

Method: every story starts from `!wipe`, as in the stories report. After every step the tool waits for the screen the story expects, then sends `!fb` and waits for the ack; the whole dump is one exchange, nothing else is sent meanwhile. A capture takes {{WALL}} on the host's clock; what the captures cost a story is the sum of its captures ({{CAPTURE_COST}} per story in the table below).

### The builds of this unit

| build | image | firmware digest | what changed | PIN screen |
|---|---|---|---|---|
{{BUILD_ROWS}}

The image sizes and digests are in `builds.json`; every image lies in `/opt/bench/backups/specter-hil-<first 8 hex>.bin` on the bench host.

## How the dump works

1. The board reads the registers of display layer 1 (`LTDC_L1_*`, offsets from `stm32f469xx.h`): address, pitch, lines, window width, pixel format, background colour, whether the layer is on. On the board this is `0xC0000000`, 480 × 800, pitch 1920, ARGB8888, bytes in the order B, G, R, A.
2. It refuses what it cannot read, with a `ValueError` that reaches the host as `{"where": "fb", "event": "error", ...}`: layer off, a pixel format other than ARGB8888, a pitch that is not a multiple of 4, a framebuffer outside the SDRAM.
3. After `gc.collect()` it takes two buffers, once per dump: `out` for the records (the part size plus 8) and `line` for the JSON line with the base64. It tries part sizes 600, 300, 150, 75 bytes and takes the first whose two buffers fit; the ack names it in `part_bytes`. The console log of the last story is in the evidence (`acks-build-r.json`, {{SPLIT_N}} dumps): every ack names 600, and the part counts of all {{SHOTS}} captures fit no larger part (a part takes one more record after 600 bytes, so it can hold 606).
4. The search writes records into `out`: the length of a run of equal pixels (1 to 254, or 255 followed by the length as two bytes little-endian for 255 to 65536), then the four bytes of the pixel. A run may cross the end of a row. A run is measured from its first pixel: four pixels byte by byte, then spans compared through memoryviews, doubled until one differs and halved again down to four pixels, then byte by byte once more.
5. Whenever `out` holds a part, the board writes one line: `{"event": "fb", "part": n, "data": "<base64>"}`, {{PART_LINE}} bytes at most including its line end, in one `uart.write`.
6. The last line is the ack: `{"event": "ack", "cmd": "fb", "ok": true, "parts", "runs", "bytes", "part_bytes", "ms", "write_ms", "gc_mem_free"}`. `write_ms` is the part of `ms` spent inside `uart.write`; `gc_mem_free` is taken after a collection (finding 6).
7. The host joins the parts by number, decodes the records into pitch × lines bytes, and reads them with Pillow as "BGRA". Where every pixel has alpha 255 the PNG is RGB; otherwise the pixels are composited over the controller's background colour.

The header, sent before the parts, is the geometry as read: on every screen of the pass `{"base":"0xc0000000","event":"fb","bg":"0x0","lines":800,"pf":0,"pixels":384000,"w":480,"pitch":1920,"fmt":"rle","bpp":4}`.

## Results

### The dump on the board, build R: {{PASS_COUNT}} of {{STORY_COUNT}} stories, {{SHOTS}} captures, no error on the console

| story | steps | without captures (build L, the stories report) | with captures, build R | captures | of which the captures, host's clock | simulator, with captures |
|---|---|---|---|---|---|---|
{{PASS_ROWS}}

The columns "without captures" and "with captures" are the story's own `seconds` in `run_stories.py`: that clock starts after the fresh start and after the capture of the first screen, and ends with the story. The last column is the sum of the captures taken after the steps; the capture of the first screen comes before the clock.

One capture takes {{MS_MIN}} to {{MS_MAX}} ms on the board's own clock, {{BYTES_MIN}} to {{BYTES_MAX}} bytes as records, {{RUNS_MIN}} to {{RUNS_MAX}} runs. By screen:

| screen | captures | ms | bytes | runs |
|---|---|---|---|---|
{{KIND_ROWS}}

The two captures of build N's pass that failed are among them: the keyboard ("Name your wallet") and "Your master public key" on build R take {{KEYBOARD_MS}} and {{XPUB_MS}} ms.

### Simulator against board, shot by shot: {{SAME}} shots, the same screen every time, {{IDENTICAL}} pixel-identical, {{DIFFERENT}} different in their content only

Both sides deliver 480 × 800. "over 32" counts pixels in which some channel differs by more than 32 of 255, "at all" any difference; both are percentages of the 384,000 pixels, given for the shots of the row as a range where they differ.

| what differs | shots | over 32 | at all |
|---|---|---|---|
{{WHY_ROWS}}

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
    - Where the simulator's code comes from. The launcher runs as a script, so the first entry of `sys.path` is the launcher's directory and not the empty entry; the modules frozen into a binary are looked up by their relative name and are found only through an empty entry; the launcher appends the source tree, and the tree is on disk. So the simulator compiles the source of `SPECTER_LEGACY_ROOT` at run time (`where_from.py` and its output in the evidence). The pass of 2026-12-07 ran the checkout as it stood then, `{{SIM_OLD_BRANCH}}` at `{{SIM_OLD_HEAD}}`; the bytecode in that binary is of `{{SIM_OLD_EMBEDDED}}`, the tip of `feature/hil` when it was built.
- **"Save to SD card"** is an enabled button in the simulator and a disabled one on the board: the board has no card (IMP-035), and the application gives the entry its action only when a card is present.
- **The firmware version** under a title: "unknown" in the simulator, "1.10.5" on the board; the About screen differs in the same way by nature (commit, mode, read and write protection, build type).

### The control: a simulator from the board's commit, from source and on frozen bytecode

Every difference of the pass above has two candidate causes: the simulator's application is not the board's, or the two targets differ. To tell them apart the same six stories ran on two more simulators, against the same board pass (build R), with the same two scripts:

| pass | simulator binary | the application it ran | stories | pixel-identical | different |
|---|---|---|---|---|---|
| the pass above | the old checkout's, `{{SIM_OLD_SHA}}`, built {{SIM_OLD_BUILT}} | the checkout's source, compiled at run time: `{{SIM_OLD_BRANCH}}` at `{{SIM_OLD_HEAD}}` | {{CTRL_OLD_PASS}} | {{IDENTICAL}} | {{DIFFERENT}} |
| same commit, from source (2026-12-08, {{CTRL_SRC_TIME}} CET) | rebuilt from the worktree: `{{SIM_NEW_SHA}}`, {{SIM_NEW_BYTES}} bytes | the worktree's source, compiled at run time: `{{SIM_NEW_HEAD}}`, the commit of the board's firmware | {{CTRL_SRC_PASS}} | {{CTRL_SRC_IDENT}} | {{CTRL_SRC_DIFF}} |
| same commit, frozen bytecode (2026-12-08, {{CTRL_FRZ_TIME}} CET) | the same binary | the bytecode embedded in it, made by `bin/mpy-cross` from the same commit | {{CTRL_FRZ_PASS}} | {{CTRL_FRZ_IDENT}} | {{CTRL_FRZ_DIFF}} |

Shot by shot, in the rows of the table above, "over 32":

| what differs | shots | old simulator | same commit, from source | same commit, frozen bytecode |
|---|---|---|---|---|
{{CTRL_ROWS}}

- **From source, the commit changes nothing.** The simulator rebuilt from the worktree is identical to the board on the same {{CTRL_SRC_IDENT}} shots as the old simulator, and the wallet-type menu differs by the same {{CTRL_WALLET_SRC}}: it is compiled by the unix binary, with the special case, whatever the commit.
- **On frozen bytecode, the wallet-type menu joins the identical shots.** With the application loaded from the bytecode of `bin/mpy-cross`, the same binary shows the board's order: `crawl.006.08` is pixel-identical ({{CTRL_WALLET_FRZ}}, against {{CTRL_WALLET_OLD}} in the first pass). The two side-by-side PNGs are in the evidence (`side-by-side-wallet-type-order-same-commit.png` and `-same-commit-frozen.png`).
- **The other {{CTRL_FRZ_DIFF}} shots differ in every pass**, "at all" {{CTRL_FRZ_ANY}}: the secrets the device draws (the recovery phrase, the shuffled digits and the anti-phishing word, the keys behind the QR codes), the version line, the About screen, the card button. Their percentages move from pass to pass with the secrets; no overlay of these passes was read against the pictures a second time.
- **How the third pass was had.** `MICROPYPATH=:` in the environment of the simulator puts an empty entry into `sys.path` before the launcher's paths; nothing in the launcher or the harness changed. `where_from.txt` shows the switch working for both binaries: with the empty entry, `specter` comes from `specter.py`, the frozen name, and the old binary answers that it has `_supports_taproot`, which its source tree lacks.

## Findings on the way

1. **A register arrives signed.** `machine.mem32[0x400168AC]` is −1073741824 on the board, where `0xC0000000` was meant (build M read the framebuffer from a wrong address for that reason). The board is 32-bit and the register comes back as a signed int. `fb_reg` masks negative values to 32 bits and leaves other values alone, so the same code reads a 64-bit host address on the unix build.
2. **The heap fragments, it does not empty.** On build N two screens failed with `memory allocation failed, allocating 864 bytes` and `gc_mem_free` 23856 (keyboard), and 856 bytes with 28208 free (the xpub screen). The coder of build N grew one record buffer append by append (every growth is a new allocation and a copy), let `binascii.b2a_base64` return a second copy of the part, and held the base64 result of 600 bytes, 812 characters, as one block. The application's keyboard and xpub screens leave the heap in smaller pieces than the PIN screen does, and no piece of 856 bytes was left. Since build O the dump takes two buffers once, after a collection, writes into them by index, encodes in place, and falls back to smaller parts when a buffer does not fit. The two screens have been captured on every build since.
3. **The dump is wire-bound.** In the {{SPLIT_N}} dumps of the last story of the pass, {{SPLIT}} of the board's milliseconds went into `uart.write`. 115200 baud carry 11.52 KB/s; a PIN screen is {{PIN_WIRE}} bytes on the wire in {{PIN_PARTS}} parts, so about {{PIN_LINE}} s of its {{PIN_MS}} s are the line. What the search costs on top is {{PIN_SEARCH}} s for {{PIN_RUNS}} runs, about {{PIN_PER_RUN}} ms per run. Three rounds on the search brought the PIN screen from 10.45 s (N) to 9.77 s (O) to 9.55 s (P) to {{PIN_MS}} s (R). On the {{NQR_COUNT}} screens whose picture is the same in all three passes the board's clock shows {{NQR_RANGE}} for R against N per screen, {{NQR_SUM}} over all of them; on three of them it is slower:

    | screen | records, bytes | build N, ms | build Q, ms | build R, ms | R against N |
    |---|---|---|---|---|---|
    {{NQR}}

    The slower ones are {{NQR_SLOWER_ROWS}}, the two smallest menus of the pass; I did not chase why. The rest is the wire, and it does not move without fewer bytes or a faster console.
4. **What a Python-level search costs on this interpreter.** Three ideas were tried and measured, two of them wrong. (a) "The span probes are slow because each one makes four objects; replace them with byte tests": with sixteen byte tests at both ends of a run (build O) the dump was no faster than with thirteen probes. A byte test is about a hundred bytecodes on this interpreter, which costs as much as a probe's four objects. With four unrolled byte tests (build P) it got faster. (b) "Reuse the views and pre-cut slice objects between probes": impossible, `slice(...)` raises `TypeError: cannot create 'slice' instances` on this interpreter; slices exist only as the compiler makes them. (c) "Measure on the unix build": meaningless for speed, because the unix build copies a memoryview slice where the board's is a view (a heap-locked loop over slices exhausted a 64 MB unix heap where on the board no byte is copied). Results are identical on both; timing is not.
5. **The console server delivers in steps of 50 ms.** Chunks reach the host every 50 ms, up to 576 bytes each, which is exactly 50 ms at 115200 baud; so the link runs at its nominal rate while the board writes, and inside `uart.write` the board sees about {{PIN_RATE}} % of the nominal rate ({{PIN_WIRE}} bytes in {{PIN_WRITE}} s). Small answers carry a flat 50 to 100 ms. Timed from the host, a dump therefore looks slower than the board's own `ms` says by a fixed half second or so, and the rate "on the wire" is not the baud rate.
6. **`gc_mem_free` after a dump is garbage until the next collection.** This interpreter frees nothing when an object goes out of scope; the search's short-lived objects stay on the heap until a collection runs. On build Q the acks of the last story reported between {{GC_Q_MIN}} and {{GC_Q_MAX}} bytes free (`acks-build-q.json` in the evidence): the litter of the search, not the screen. Build R collects before it reads the figure; its acks of the same story read {{GC_R}} bytes (`acks-build-r.json`), going down as the story goes on. The ack of build N's failures was read in the error path, after the frames of the dump were gone, so those numbers (23856, 28208) are real.
7. **The stripe at the top of every screen is part of the interface.** The simulator captures of the stories report showed a thin blue line in row 0, noted there as a possible X11 artifact. The board renders the same stripe in the same rows: it is not an artifact of either side.
8. **The records did not change with the search.** For a screen whose content is the same in every pass (the menus) builds N, Q and R put the same bytes on the wire (the main menu 54874 bytes, the menu with the accounts 70652, the small menu 22234): the format was kept and the rewrite is a pure change of speed.
9. **A bug of my own, caught by the offline test before it reached the board.** The in-place base64 encoder computed the third character of a group before it had read the third byte, so the top two bits of every third byte of a full group were lost (`ff` became `3f`). A round trip of ten images found it in the first run; the encoder now agrees with `binascii` on every length of a fixed sequence and on 300 random blobs, and a fourth mutant (the alpha byte left out of the pixel test) was needed before a dropped byte comparison would fail the suite.
10. **The simulator and the board do not get their bytecode from the same compiler.** The simulator compiles the application from source when it imports it, with its unix binary; the board runs bytecode that `bin/mpy-cross` made at build time. The two compilers are built from the same tree but not with the same options (`mpy-cross/` leaves `MICROPY_PY_COLLECTIONS_ORDEREDDICT` at its default, 0; the unix port sets 1), and at least one visible behaviour hangs on that: the order of the wallet types (the bullet above). The worktree's `bin/mpy-cross` is a copy that came with the tree: built from the fork's older commit, not rebuilt when the submodule moved on, with no difference in `py/` between the two. The unix binary loads the output of `bin/mpy-cross` only when it is made with `-mcache-lookup-bc` (finding 12), which is why the first probe could not show the frozen-code path. The control pass above closes the account: a simulator on that bytecode shows the board's order of the wallet types, to the pixel. IMP-037 is measured and its remedy is demonstrated; whether the harness runs the simulator that way is the owner's decision (Next, item 4).
11. **The simulator runs the source tree on disk, not the bytecode in its binary.** The unix interpreter finds a frozen module by comparing the path it is looking for with the relative names in its list, so only an empty entry in `sys.path` leads to it. Run with `-c`, it has that entry; run with the launcher as a script, the first entry is the launcher's directory, the launcher appends the source tree, and every module of the application is read from `<root>/src` and compiled at run time. `where_from.py` in the evidence shows it for both binaries: `specter.__file__` is `/root/src/specter-diy/src/specter.py` with the launcher's path, and `specter.py`, the frozen name, with an empty entry in front. Three consequences. The screenshots of a simulator pass depend on the state of the checkout at run time, which no manifest recorded; `sim_identity.py` (in the evidence, `simulators.json` is its output) records the binary, its bytecode and the source tree. The pass of 2026-12-07 did not run what I took for the old simulator's application: the checkout is on `{{SIM_OLD_BRANCH}}` at `{{SIM_OLD_HEAD}}` (and has been since 2026-11-26 by its reflog), with the four-key literal and no `_supports_taproot`, while its binary embeds `{{SIM_OLD_EMBEDDED}}`. And the switch to the embedded bytecode is one variable in the environment, `MICROPYPATH=:` (the unix main turns a leading colon into an empty entry), with no change to the launcher or the harness.
12. **An `.mpy` carries a feature byte, and a build insists on its own.** The byte says whether the code was compiled with the cache for map lookups (`MICROPY_OPT_CACHE_MAP_LOOKUP_IN_BYTECODE`). The unix build enables the cache and its Makefile gives `-mcache-lookup-bc` to `bin/mpy-cross` for the frozen modules: feature byte `0x{{BC_UNIX_FLAG}}`. The board's modules carry `0x{{BC_BOARD_FLAG}}`. A unix binary refuses the other byte with `ValueError: incompatible .mpy file` (`ordered_dict_frozen_probe.txt`: the probe module made without the flag is refused by both binaries), which is why the board's frozen modules cannot be loaded on the host as they are, and why `bin/mpy-cross` without the flag makes bytecode for the board, not for the host. The cache is a cache of name lookups; the third pass ran with it and is pixel-identical to the board on the wallet-type menu, the screen where the two compilers part. The board on bytecode of the other byte was not tried.
13. **The bytecode of the two targets is the same.** A disassembler for the fork's bytecode is in the evidence (`bytecode/mpydis.py`, with `decode_all.py` and `frozen_cmp.py`). Every module of the board's build, of the same-commit simulator and of the old binary decodes to the end of its record ({{BC_DECODED}} modules, none failed). The board's frozen modules against the same-commit simulator's: {{BC_NEW_COMMON}} common, {{BC_NEW_SAME}} identical once the cache annotations and the jump distances are dropped, one different, `display.mpy`; only in the board's build: {{BC_NEW_ONLY_A}}; only in the unix build: {{BC_NEW_ONLY_B}}. The bytecode `bin/mpy-cross` makes does not depend on the target. The old simulator's binary against the board: {{BC_OLD_SAME}} of {{BC_OLD_COMMON}} identical, {{BC_OLD_DIFF}} different, {{BC_OLD_ONLY_B_COUNT}} modules only in that binary ({{BC_OLD_ONLY_B_KEYSTORE}} under `keystore/`: the Java Card applets and the card keystores; and {{BC_OLD_ONLY_B_OTHER}}) and {{BC_OLD_ONLY_A_COUNT}} only in the board's ({{BC_OLD_ONLY_A}}): the application of another commit, and none of it ran (finding 11).
14. **The header of the user modules is not rewritten.** The unix build writes `build/genhdr/moduledefs.h` from the sources it knows, once, and rewrites it only when one of them changes. The first build of the same-commit simulator (2026-12-07 22:58, `build-simulator-unix-1.log` in the evidence) included the user modules but did not write the header: one written at 22:57, which named a single module (`uarray`), stayed. The binary linked, and at its first story it stopped with `ImportError: no module named 'lvgl'`: none of the user modules was registered. The build of 00:01 (`build-simulator-unix-2.log`) linked the same header again. A clean build (`build-simulator-unix-3-clean.log`) wrote the header with all {{SIM_NEW_MODULES}} modules (`SDL`, `hashlib`, `hmac`, `lvgl`, `qrcode`, `secp256k1`, `uarray`, `udisplay`, `uembit`) and its binary ran the six stories. A simulator built in a tree that was built before is to be distrusted until `sim_identity.py` shows the modules.

## Negative checks

The board-side code is plain text that the offline test executes on the unix build of the interpreter with a stub of `machine`, `uctypes` and `gc` (`tools/legacy_sim/test_fb_dump.py`, 12 tests, 3 s). It dumps 13 synthetic images, checks every one three ways (the records decode to the image again, the decoded bytes equal the image, and the PNG the harness makes shows the pixels), and repeats the smallest one with large allocations refused. The images: a solid frame (runs at the limit of 65536), 480 rows of one colour each (runs that end at the row end and cross it), text (short runs and long ones), noise (every pixel its own run, 160 parts of 600 bytes), a frame at `0xC0000000` (the register that arrives signed), runs of 254 and 255 pixels (the record changes shape), pixels with alpha (the compositing path of the host), a staircase of runs 1 to 80 pixels long, four rows in which neighbouring pixels differ in exactly one byte (a search that ignores a byte merges pixels there), and one-line images of one, two and three runs (the last base64 group is short). Four geometries are refused instead: the layer off, an odd pitch, a framebuffer outside the SDRAM, and RGB565. One scenario makes every `bytearray` over 200 bytes fail: the dump must fall back to the smallest part, 75 bytes, and still decode.

Four defects were put into the code on purpose, and each one fails the suite (`mutants.py` and `mutants.txt` in the evidence): the fallback to smaller parts removed; the last byte test of a run skipped; the halving search moving the wrong end; the alpha byte left out of the pixel test. A fifth, the run cap removed, passed the suite: the cap was dead code, since the search never looks further than the cap, and it was deleted.

## What is not proven

- Speed. One capture is {{MS_MIN}} to {{MS_MAX}} ms; the floor at 115200 baud is the number of bytes, and two ways to cut them are designed but not built: a second record kind, a vertical run ("the next k pixels are the pixel one row up"), simulated on the 46 board captures of build Q's pass, which gives {{VERTICAL}} (`vertical_runs_simulation.py`); and a palette of recent pixel values, estimated at a further fifth, not simulated. A run-length search in C would make the search's share vanish. A faster console would need the serial server's baud and the board's to change together.
- Coverage. Six stories of the two suites: {{SHOTS}} screens of the eleven kinds the six stories reach. The other 91 story lines were not captured.
- Alpha. Whether any real screen has a pixel with alpha other than 255 was not measured; the host's compositing path ran on synthetic images only.
- The heap after a screen. The ack's `gc_mem_free` of build R is after a collection with the dump's two buffers alive; what the application itself holds per screen was not investigated.
- The {{PIN_RATE}} % of the nominal rate inside `uart.write` is measured, not explained.
- Why some sparse menus dump slower on R than on N (the table in finding 3) was not investigated.
- That the {{CTRL_FRZ_DIFF}} shots which differ in every pass differ by nature only. Their rows are the same in all three passes and their overlays of the first pass were read against the pictures; the overlays of the two control passes were not.
- Why the simulator shows "unknown" as the firmware version when it runs the board's commit, from source or from bytecode: not investigated.
- The state of the old checkout's source tree on 2026-12-07, at the time of the first pass. Nobody looked then; its reflog shows no checkout since 2026-11-26 and its working tree is clean now, apart from the submodule.
- The board on bytecode of feature byte `0x3`, and a unix binary without the cache: not built, not tried.
- The disassembler is my own. Every record of three builds decodes to its end, and where its listing meets a behaviour on the host (the wallet-type order) the two agree; it was not compared with another disassembler.
- Whether the trace of a story differs between the targets once the simulator runs frozen bytecode: only the screenshots were compared in the control passes. crawl.006's trace is the case to run (IMP-034).
- The verdicts in the table are those of `pairs_run.py`: the steps ran and every screen satisfied the story's expectation. The traces were not compared in this pass; that is the stories report's step2-board-stories.md.

## Corrections to earlier records (2026-12-07)

- In the session notes of this unit the PIN screen dump was first put down as "about 0.65 ms per run, 13 probes with four allocations each, 5.3 s of search" and "wire-bound at 5.3 KB/s". Both were inferences from timings taken on the host. Measured on the board (build R): {{PIN_PER_RUN}} ms per run and {{PIN_SEARCH}} s of search for the PIN screen, and the line at about {{PIN_RATE}} % of the nominal rate inside `uart.write`. The first number overstated the search, the second understated the line.
- The same notes first said the thin blue line in row 0 of the simulator captures might be an X11 artifact. The board shows it too: it is the interface (finding 7).
- The ack of builds N to Q reported `gc_mem_free` after a dump without a collection; those figures (for example 2560 on the xpub screen) are the search's litter, not free memory. Build R reads the figure after a collection.
- The dump of build M read its geometry wrong (the signed register); corrected in build N with `fb_reg`.

## Corrections to earlier records (2026-12-08)

- My session notes put the old simulator's application at `{{SIM_OLD_EMBEDDED}}`, the commit its binary reports when it is asked. That is the commit of the bytecode in the binary; what the simulator ran on 2026-12-07 was the checkout's source, `{{SIM_OLD_BRANCH}}` at `{{SIM_OLD_HEAD}}`, as the inventory of step 0 has it (finding 11).
- This report first said that neither host binary loads the output of `bin/mpy-cross`, and left it there. They do, when it is made with `-mcache-lookup-bc` (finding 12); the probe of 2026-12-07 could not show the frozen-code path for that reason, and the report said so without chasing it.
- At the start of 2026-12-08 I took the {{DIFFERENT}} differing shots for an application version of the old simulator, on the strength of the bytecode embedded in its binary. Wrong twice over: the simulator does not run that bytecode, and the board's own commit differs on the same shots (the control).

## For the port

- **The bar for a renderer of the port.** Two renderers of the same legacy code, SDL on the unix build and LTDC on the board, agree to the pixel on {{CTRL_FRZ_IDENT}} static screens once the simulator runs the bytecode of the board's compiler, and on {{CTRL_SRC_IDENT}} while it compiles the source at run time: the wallet-type menu is the one in between. A port's renderer can be held to the same: zero differing pixels on the static screens, and on screens with content of their own the bands of that content masked. The tool is there: `compare_images` with thresholds 32 and 0, and `pairs_compare.py` for the bands.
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
