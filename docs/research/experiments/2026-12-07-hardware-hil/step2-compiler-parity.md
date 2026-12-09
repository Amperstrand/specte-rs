# One compiler for both targets: the simulator on frozen bytecode, the wallet-type order fixed in the application

What this is: two changes that make the simulator and the board agree by construction. First, the `legacy_sim` executor of specte-rs runs the legacy application from the bytecode that `bin/mpy-cross` froze into `bin/micropython_unix`, the compiler of the board's image, instead of compiling the source tree at run time; a run records what it ran, and a binary that is older than a file of its tree is refused (IMP-037). Second, the application's `create_wallet` builds its `OrderedDict` from a list of pairs, so that the wallet-type menu has one order on every MicroPython build (IMP-034). With the first change alone the traces of the simulator equal the board's for every story that ran to its end on both targets, `crawl.006` included: 35 of the recorded suite, 57 of the edge suite. With both, on both targets, the order of the menu is the one the source has always shown, and the board's traces equal the fixed simulator's for every story that ran to its end: 35 of the recorded suite and 57 of the edge suite.

Where this stands: it follows the framebuffer report (`step2-framebuffer.md`, findings 11 to 14). The simulator compiled the application at run time from the source tree, the unix compiler orders an `OrderedDict` that is built from a dict literal as the source does, and `mpy-cross` does not: so the wallet-type menu differed between the targets (`crawl.006`, the one trace of the stories report that differed) while all the other screens agreed. The owner's decision of 2026-12-08 was to do both, IMP-037 and IMP-034, in the way that stays closest to specter-diy: the harness patches nothing in the specter-diy tree, and the application change is one hunk that applies to upstream `master` unchanged.

## What ran

| | |
|---|---|
| Simulator, application unchanged | `micropython_unix` `a2df2d06` of the worktree, built 2026-12-08 00:27 from `hil-spike/trace-console` at `df34917`, 143 frozen modules |
| Simulator, application fixed | `micropython_unix` `5c9701c2`, built 06:29 and again at 06:32 from the same tree with `fix-wallet-type-order.patch` applied and not committed; two builds, one digest |
| Board | STM32F469 Discovery of the bench, seat `f469-specter-film`, image **S `86e36c1b`** (1517396 bytes, firmware digest `72dd2c0974be2709`), the same tree and the same patch, `make disco`; the board of the stories report ran **L `97431901`** and the one of the framebuffer report **R `3380443c`**, both without the patch |
| Suites | `tools/run_stories.py`: the recorded suite (38 stories) and the edge suite (59 stories), on the simulator in a network namespace and on the board over its console, every story from `!wipe` |
| Screenshots | the six stories and 46 captures of the framebuffer report, `pairs_run.py` and `pairs_compare.py` from its evidence directory |
| The project's own tests | `test/run_tests.py` inside the unix interpreter, `test/run_native_tests.py` under CPython, the `compileall` of its CI and `test/integration` with a Bitcoin Core on regtest, before and after the patch |
| Date | 2026-12-08, CET: simulator, application unchanged, 06:15 to 06:21 and 06:21 to 06:28; simulator, fixed, 06:33 to 06:39 and 06:39 to 06:46; board S, 06:40 to 07:20 and 07:37 to 08:37 |

## The change to the harness

1. `tools/legacy_sim/trace_sim.py` reads `SPECTER_LEGACY_CODE` (`frozen`, the default, or `source`). With `frozen` it puts an empty entry in front of `sys.path`, through which the application's frozen modules are found first; the entry points of the launcher and the paths of the tree stay where they were. With `source` nothing changes from before. The change sits in the launcher, outside the parts that `gen_trace_board.py` copies into the board's console: the generator's output on the changed file differs from `hil/trace_board.py` of build S in the digest of its header line only (`gen-check.txt`).
2. The launcher answers the command `{"cmd": "identity"}` with where it loaded `specter` from (the frozen name `specter.py`, or the file of the source tree) and the commit `git_info` names. It is a wrapper around `TraceGUI._dispatch`, also outside the copied parts. The application is not touched.
3. `python/specter_harness/legacy_sim.py`: `LegacySim(code=...)`, read from `SPECTER_LEGACY_CODE` when not given; a `MICROPYPATH` in the environment never reaches the simulator (it switched the simulator to frozen bytecode in the control pass of the framebuffer report, and must not do so unasked). With `frozen`, `start()` refuses the binary before anything runs when a file that the unix build freezes (`src/`, `f469-disco/libs/`, `manifests/`) is newer than the binary: every `make` runs `makemanifest.py` again, so a binary older than a source file does not run that file, and one that is newer was built from what the tree holds, committed or not. `identity()` then reads the running application's answer and records it with the binary's digest, size and time, and the tree's head, its uncommitted changes under `src/` and whether the frozen application is current (`guards.txt` has the four cases).
4. `DeviceSession(..., legacy_code=...)` passes it through; `tools/run_stories.py` has `--legacy-code`, prints the simulator's line once per run and keeps the record in the summary under `simulator`; `README.md` says what the oracle runs.
5. Opt-in, `SPECTER_LEGACY_BOOT=<boot.py of the device>`: before the application starts, the launcher reads from that file the three lines it injects into the platform module on the device (`platform.version`, `platform.bootloader_locked`, `platform.build_type`) and sets them. The simulator has no `boot.py`: the project's own `simulate.py` leaves the defaults of `platform.py` (`unknown`, `unix`, unlocked), so the settings menus and the About screen say something else than the board. The identity record says what was mirrored. It is off by default: whether the oracle should report what the device reports is the owner's word (Next).

What the refusal found on the way: the default root of the harness, `/root/src/specter-diy`, holds a binary built on 2026-11-26 15:41 from `feature/hil` (`564510f`) while its tree is `docs/roadmap` at `8eab8c3`; started on frozen bytecode it mixes the two and dies at start with `NameError: name 'RAMKeyStore' isn't defined`. From source, as every run did before, it works and names the commit of a generated file that is not tracked. The guard names the newer files and the two ways out.

## The change to the application

`create_wallet` (`src/apps/xpubs/xpubs.py`) lists the wallet types that are left after the recommended one is popped, in the order of an `OrderedDict` that a dict literal fills. Through `mpy-cross` the literal is a hash table first, so the order is the table's. A list of pairs fills it in the order written, on every compiler: `wallet_type_order_probe.txt` runs both forms through both compilers and both binaries of the fork, four keys popped one at a time, and in 16 lines the list of pairs prints the written order. The dict literal does so only where the interpreter compiled it at run time.

- `fix-wallet-type-order.patch` (22 lines): applies to upstream `master` (`bec1ab108d65`), Amperstrand `master` (`8c1d2fd1c1ee`), `docs/roadmap` (`8eab8c3db924`), `hil-spike/trace-console` (`df3491737182`), checked with `patch --dry-run` on the file of each commit (`fix-wallet-type-order.check.txt`).
- `fix-wallet-type-order-v1.10.5.patch` (20 lines): the same for the lineage of `rebase-upstream-v1.10.5` (`5d7f5022fe6a`) and `feature/hil` (`564510f62cc1`), where taproot is added when the keystore supports it; a list of pairs keeps that insertion at the end, as before.
- The only `OrderedDict` that `src/` builds is this one (`grep`: its import and this call), so the patch is the whole of it. The patch is applied in the HIL worktree, where the builds were made, and not committed there; it is committed as `d860c7f` on `fix/wallet-type-order`, a branch off Amperstrand `master` (`8c1d2fd1c1ee`) in a worktree of its own, one commit on top of upstream `master`, not merged and not pushed. `draft-pr-wallet-type-order.md` is a text for a pull request to upstream, not posted.
- Why upstream can take it: the project's own `make test` runs `test/run_tests.py` from the source tree inside the unix interpreter, where the literal has the written order; a release image is frozen by `mpy-cross`, where it has not. The patch makes the device show what the project's tests run. Under CPython both forms have the written order, so nothing changes for host tools.

## Results

### 1. The simulator on frozen bytecode, the application unchanged: the traces are the board's

Compared with the board's traces of build L (`--against build/stories/traces`), on the simulator `a2df2d06`:

| suite | stories | pass | traces equal to the board's | shorter on the board | differing |
|---|---|---|---|---|---|
| recorded | 38 | 38 | 35 | 3: crawl.013, crawl.019, crawl.020 | 0 |
| edge | 59 | 59 | 57 | 2: edge.007, edge.036 | 0 |

"Shorter on the board" is the SD card: the bench board has none, so those stories stop as skipped there at their first step that needs one, and the simulator's trace goes on. `crawl.006`, the one trace that differed on 2026-12-07, is equal now, with the menu in the order `Native Segwit, Legacy, Taproot, Nested Segwit` on both targets. The stories pass with either order: their expectations name the buttons, not their order.

### 2. What the patch changes: one step in 97 stories

The two simulator runs differ in one trace: `crawl.006`, step 14, the buttons of "Select wallet type to create". Every other trace is the same, 96 of 97. Against the board of build L, which does not have the patch, the fixed simulator now differs in `crawl.006` and agrees on 34 recorded and 57 edge stories.

| target | the wallet-type menu with a Native Segwit key |
|---|---|
| simulator from source, any build | `Native Segwit, Nested Segwit, Legacy, Taproot` |
| simulator on frozen bytecode `a2df2d06`, no patch | `Native Segwit, Legacy, Taproot, Nested Segwit` |
| board L, no patch (R shows the same in its capture) | `Native Segwit, Legacy, Taproot, Nested Segwit` |
| simulator on frozen bytecode `5c9701c2`, with the patch | `Native Segwit, Nested Segwit, Legacy, Taproot` |
| board S, with the patch | `Native Segwit, Nested Segwit, Legacy, Taproot` |

### 3. The board with the patch, build S, against the fixed simulator

The board answers `!identity` with the firmware digest of the image file, `72dd2c0974be2709`, and the end of its application, `0x817274d` (`board-identity-s-boot.raw.txt`); the read-back of the flash is the image byte for byte over both loadable parts, and nothing but `0xff` behind the image (`flash-s-readback.txt`). The traces of the board against those of the fixed simulator:

| suite | stories | pass | skipped (SD card) | traces equal to the simulator's | differing | shorter on the board (SD card)
|---|---|---|---|---|---|---|
| recorded | 38 | 35 | 3 | 35 | 0 | crawl.013, crawl.019, crawl.020 |
| edge | 59 | 57 | 2 | 57 | 0 | edge.007, edge.036 |

`crawl.006` passes on the board with the written order: `Native Segwit, Nested Segwit, Legacy, Taproot`.

### 4. Screenshots: the six stories, the fixed simulator against board S

The six stories with a capture after every step, on the fixed simulator and on board S: 46 captures on each side, 46 pairs of the same screen (`compare-screens.json`). 17 pairs are pixel-identical. The wallet-type menu (`crawl.006.08.step.Menu`) is one of them with the patch (0.000 % of its pixels differ); without it, on 2026-12-07, the same pair differed in the labels of three buttons.

29 pairs differ, on 0.340 to 9.386 % of the pixels:

- 23 show what the device draws from the key it generated: the shuffled digits and the anti-phishing word of the PIN screens (12), the recovery phrase (4), the QR codes and the xpub screens (3), the wallet screen with its receiving address (4). No two runs of one target agree on them either.
- 4 are the settings menus, and the one line that differs in each is the version note: `Firmware version unknown` in the simulator, `Firmware version 1.10.5` on the board. With `SPECTER_LEGACY_BOOT` the simulator shows the board's line: in a pass of the same two stories with it, 6 of 11 pairs are pixel-identical, these four included (`compare-boot-on-vs-s.json`; against the captures of build R, which show the same text, `compare-boot-on-vs-r.txt`).
- 1 is the wallet menu with "Save to SD card": enabled in the simulator, which has a card, disabled on the board, which has none (IMP-035).
- 1 is the About screen: with `boot.py` mirrored it still differs in three lines that only the device has (firmware mode, read protection, write protection).

The side-by-side pictures of the wallet-type menu and of a settings menu are in `screens/`.

### 5. The project's own tests, before and after the patch

What the project's CI runs (`.github/workflows/test.yml`: `make test`, `run_native_tests.py`, `compileall`), and its integration tests, before and after the patch:

| | before | after |
|---|---|---|
| `test/run_tests.py` in `bin/micropython_unix` (from source) | 19 tests, OK | 19 tests, OK |
| `test/run_native_tests.py` under CPython | 80 tests, OK | 80 tests, OK |
| `python3 -m compileall ../src ../test` | 105 files, none fails | 106 files, none fails |
| `test/integration`, Bitcoin Core v27.1.0 on regtest | 16 tests, OK | 16 tests, OK |

None of them loads bytecode that `mpy-cross` made, so none of them sees the difference the patch makes; they say that the patch breaks nothing else. "Before" is the worktree at `HEAD` for the first three rows and the old checkout `/root/src/specter-diy` for the last, which has the same file; the worktree has one file more than its `HEAD`, the generated `src/git_info.py`. The integration tests are not in the project's CI and need a Bitcoin Core: they ran by hand, from a scratch copy of `test/integration`, with a throwaway `bitcoind` in a private network namespace, started by `run_with_core.py` (their runner with the two lines they left out; Core in a datadir of its own under a scratch home, authenticated by the cookie it writes, so that nothing of the caller's home is read, and with `-deprecatedrpc=create_bdb`, without which Core v27.1.0 refuses the legacy wallet `test_miniscript` makes).

### 6. The menu for the other keys a story can reach

`crawl.006` reaches the menu with a Native Segwit key only. `wallet_type_cases.py` reaches it with the Single Taproot and the Single Nested Segwit keys of "Show more keys" as well, three stories on both targets; their traces are equal, 3 of 3 (`compare-cases.json`, `traces/case.*`). The probe has the four keys through both compilers (`wallet_type_order_probe.txt`); the fourth, Legacy, is reached on the device only through the custom derivation screen, which no story walks.

Each cell is the menu as the target shows it: the recommended type, then the other three.

| key | recommended | before, the source | before, `mpy-cross` without the patch | after, simulator on frozen bytecode | after, board S |
|---|---|---|---|---|---|
| Single key, `m/84h` | Native Segwit | Native Segwit, Nested Segwit, Legacy, Taproot | Native Segwit, Legacy, Taproot, Nested Segwit | Native Segwit, Nested Segwit, Legacy, Taproot | Native Segwit, Nested Segwit, Legacy, Taproot |
| Single Taproot, `m/86h` | Taproot | Taproot, Native Segwit, Nested Segwit, Legacy | Taproot, Native Segwit, Legacy, Nested Segwit | Taproot, Native Segwit, Nested Segwit, Legacy | Taproot, Native Segwit, Nested Segwit, Legacy |
| Single Nested Segwit, `m/49h` | Nested Segwit | Nested Segwit, Native Segwit, Legacy, Taproot | Nested Segwit, Native Segwit, Legacy, Taproot | Nested Segwit, Native Segwit, Legacy, Taproot | Nested Segwit, Native Segwit, Legacy, Taproot |
| Legacy, `m/44h`: probe only | Legacy | Legacy, Native Segwit, Nested Segwit, Taproot | Legacy, Native Segwit, Taproot, Nested Segwit | Legacy, Native Segwit, Nested Segwit, Taproot | not run |

For the Nested Segwit key the two orders before the patch happen to be the same: the table of the literal holds zpub, legacy, taproot, ypub, and taking ypub out leaves the written order. That is the one case in which the patch changes nothing, and the reason why one story is not enough to tell the patch works.

### 7. The generated Robot suites on the simulator, with both changes

The step of `tools/gate.sh` for `legacy_sim`, run by hand on the fixed simulator: `6 tests, 6 passed, 0 failed; 17 tests, 17 passed, 0 failed; 38 tests, 38 passed, 0 failed; 61 tests, 61 passed, 0 failed`. The same command without `SPECTER_LEGACY_ROOT`, as the gate runs it, fails on every test with the refusal of the default root's binary (`robot-default-root-refused.txt`), which is why the harness change waits for the rollout below.

## What this does not prove

- The order on an upstream release image: the patch was shown on our build S, made by this fork's `make disco` with the `mpy-cross` of its submodule; an upstream release image goes through the same compiler, but that was not run.
- Other places where the application's behaviour depends on the compiler. `OrderedDict` is the one the traces found: a plain dict literal is a hash table on both compilers, so its order should be the same on both targets, and the port has to reproduce it as it is. The traces of the 92 stories that ran to their end on both targets without the patch agree. That order was not audited for stability across MicroPython versions.
- The SD card, the firmware version and the lines of the About screen: environment and `boot.py`, not the compiler. The defaults of the simulator are unchanged there; `SPECTER_LEGACY_BOOT` is opt-in, and the card is always present.
- The integration tests as the project runs them: theirs start Bitcoin Core on another port than their `util/rpc.py` looks at, and `core.start()` is commented out in their runner.

## For the port

- The spec model of this menu (`spec/menus.json`) lists a placeholder item, `{{recommended script}}`, and then the four types in the written order, each under `when: not recommended`, a condition the model does not evaluate yet (F1 of the generative migration report). The spec interpreter and the Rust simulator show all five buttons, whatever the key (`cases-spec.json`, `cases-rust.json`: the three stories of section 6 on both). The legacy device shows the recommended type, then the other three. With the patch the order behind the recommended type is the written one on the device, so nothing in the order of the model's list has to change, only its placeholder and its conditions. Without the patch the oracle on frozen bytecode would show the table's order, and the device with it.
- From here on the oracle is the simulator on frozen bytecode with a current binary: whatever the two targets still differ in is the environment (card, `boot.py`), not the compiler. A difference that appears on one of them is a finding, not a rounding error.
- To stay with specter-diy's framework: the application change is one hunk in their file, in their style, with their tests green before and after; the harness keeps its rule of not patching their tree.

## Rollout: what has to happen in which order

1. The patch into the lineage that the default root tracks (`docs/roadmap`). The commit exists on its own branch off Amperstrand `master` (`d860c7f` on `fix/wallet-type-order`); the merge into `docs/roadmap`, and the pull request to upstream once the owner signs the text off, are open.
2. Rebuild the simulator of the default root (`make unix` in `/root/src/specter-diy`) after that. Its binary is of another lineage than its tree today, and the harness refuses it by default; from source it keeps working as before.
3. Then the harness change. `tools/gate.sh` runs `legacy_sim` against the default root, so it needs the current binary of item 2. Its 61 generated tests name the buttons of the wallet-type menu without their order, and none of its 8 baseline screenshots shows that menu, so the gate's result does not depend on the patch: without it the oracle shows the table's order there and the gate stays green, with it the oracle shows the source's.

## Corrections to earlier records (2026-12-08)

- `step2-framebuffer.md`, "For the port" and Next item 4, left the choice between the two compilers to the owner. It is made: the harness runs frozen bytecode by default, and the application fix is prepared. Its "How to run" says so since this step: the two passes on source need `SPECTER_LEGACY_CODE=source`, the pass on frozen bytecode is the default.
- The bench board did not run the legacy firmware when this step began. At 06:34 it answered `!identity` with `spec 8eab8c3d…`, `version 0.1.0`: an image of the Rust port (the lane of `rust/board-on-hardware`, whose last commit is of 03:41). The whole flash was read back to `/opt/bench/backups/f469-specte-rs-rust-port-2026-12-08.bin` before image S was written; the board runs S now.
- `flash.sh` did not restart the board this time: its last step, `st-flash --connect-under-reset reset`, returned without an error and the board stayed silent; `openocd ... -c "reset run"` started it at 06:39:16. When the console is silent after `flash.sh`, issue that reset before looking elsewhere.
- An error of mine while trying the integration tests: at 07:49:51 I ran `pkill -x bitcoind` to stop my throwaway Core, which reaches every process of that name on the host. It stopped one that was not mine as well, the `regtest-bitcoind` container of the compose project `regtest-lab` (`/home/ubuntu/vls-m5`). The container shut down cleanly and its restart policy started it again one second later (`restarts=1`, healthy again); what ran against it in that second, if anything, I cannot tell. The runner that is kept, `run_with_core.py`, stops only the process it started.

## Next

1. Owner: the patch as a commit and the pull request to upstream (`draft-pr-wallet-type-order.md`), or the decision that the fork keeps the order of the table.
2. The simulator of the default root rebuilt, before the harness change reaches `main`: `tools/gate.sh` runs `legacy_sim` against the default root, and with this harness every one of its tests fails in the setup there. The harness change is committed with this report on `research/hardware-hil-spike` (`harness-change.diff` is its review copy); the board build tree keeps the patch uncommitted, as the evidence describes it.
3. The owner's word on two defaults of the oracle: whether it reports what `boot.py` gives the device (`SPECTER_LEGACY_BOOT` is opt-in today and makes 4 more of the 46 captures identical), and whether the simulator can run without a card (IMP-035), which the bench board never has.
4. Commit `hil/trace_board.py` regenerated from the changed `trace_sim.py` with the next board build, so that the digest in its header names the current launcher.
5. Two stories for the suites, from the steps of `wallet_type_cases.py`: the wallet-type menu with a Taproot and with a Nested Segwit key. They cover two of the three branches of `create_wallet` that `crawl.006` leaves alone.

## How to run

From the worktree of specte-rs (`/root/src/worktrees/specte-rs-hil-spike`), with `W=/root/src/worktrees/specter-diy-hil-spike`:

    # what the simulator runs, one story; the refusal for a binary older than its tree
    SPECTER_LEGACY_ROOT=$W tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.006 --out build/check
    SPECTER_LEGACY_ROOT=/root/src/specter-diy tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.006 --out build/check
    # the behaviour before this change
    SPECTER_LEGACY_CODE=source SPECTER_LEGACY_ROOT=$W tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.006 --out build/check

    # both suites on the simulator, against the board's traces (suites.sh, in the evidence directory, is the loop of both)
    SPECTER_LEGACY_ROOT=$W tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded --against build/stories-serial-s/traces --out build/stories-sim
    # on the board, against the simulator's traces
    SPECTER_BOARD_CONSOLE=rfc2217://192.168.13.221:<port>?ign_set_control .venv/bin/python tools/run_stories.py --target serial --suite recorded --image build-s.bin --against build/stories-sim/traces --out build/stories-serial-s

    # the builds in $W: the simulator (a clean build, finding 14 of the framebuffer report), then the image
    make -C f469-disco/micropython/ports/unix USER_C_MODULES=../../../usermods FROZEN_MANIFEST=../../../../manifests/unix.py clean
    heavy make -C f469-disco/micropython/ports/unix -j12 USER_C_MODULES=../../../usermods FROZEN_MANIFEST=../../../../manifests/unix.py CFLAGS_EXTRA="-Wno-dangling-pointer -Wno-enum-int-mismatch -DMICROPY_NLR_SETJMP=1"
    cp f469-disco/micropython/ports/unix/micropython bin/micropython_unix
    heavy make -j20 disco FROZEN_MANIFEST_DISCO=../../../../manifests/hil.py      # the image is bin/specter-diy.bin

    # the menu for the other keys a story can reach, on both targets, and the traces compared (files of the evidence directory)
    SPECTER_LEGACY_ROOT=$W tools/netns-exec .venv/bin/python wallet_type_cases.py legacy_sim build/cases-sim
    SPECTER_BOARD_CONSOLE=rfc2217://192.168.13.221:<port>?ign_set_control .venv/bin/python wallet_type_cases.py serial build/cases-serial
    python3 trace_compare.py build/cases-sim/traces build/cases-serial/traces compare-cases.json
    # what boot.py gives the device, opt-in: four settings menus identical with the board instead of differing in the version line
    SPECTER_LEGACY_BOOT=$W/boot/main/boot.py SPECTER_LEGACY_ROOT=$W tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.033 --out build/check
    # the gate's step for legacy_sim, by hand: 61 passed with the worktree's root, every test refused with the default root
    rm -rf build/robot-legacy && SPECTER_LEGACY_ROOT=$W SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir build/robot-legacy --variable SPECTER_TARGET:legacy_sim tests/robot/generated
    # the evidence, from the evidence directory
    python3 wallet_type_order_fix.py /root/src/specter-diy --out . [--apply $W]
    sh wallet_type_order_probe.sh $W/bin/mpy-cross $W/bin/micropython_unix /root/src/specter-diy/bin/micropython_unix
    (cd $W/test && PYTHONDONTWRITEBYTECODE=1 ../bin/micropython_unix run_tests.py && PYTHONDONTWRITEBYTECODE=1 python3 run_native_tests.py)
    python3 compile_check.py $W                                   # CI's compileall, in memory; the tree at HEAD: git archive HEAD src test | tar -x -C <dir>
    S=<scratch>; mkdir -p $S/test $S/home && cp -r $W/test/integration $S/test/ && ln -s $W/bin $W/src $W/f469-disco $S/ && cp run_with_core.py $S/test/integration/
    (cd $S/test/integration && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec python3 run_with_core.py $S/home)
    # the model and the Rust simulator on the same three stories
    tools/netns-exec .venv/bin/python wallet_type_cases.py spec build/cases-spec
    tools/netns-exec .venv/bin/python wallet_type_cases.py rust_sim build/cases-rust
    python3 trace_compare.py <traces of run A> <traces of run B> compare.json
