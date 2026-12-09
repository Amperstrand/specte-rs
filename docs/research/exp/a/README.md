# EXP-A, step 1: what the legacy firmware calls while the 55 stories run

Run on 2026-12-06 from 22:29 to 22:40 UTC on ai-legion, in the worktree on branch
`research/registry`. The legacy checkout was not written to. The tracer is
`tools/research/trace_firmware.py`; it swaps a traced copy of the launcher
`tools/legacy_sim/trace_sim.py` into the working tree for one run and restores it after
(`git status` was clean after every run that completed).

## Question

Which legacy functions do the Robot stories execute, with which arguments and results,
and which of them can become a function-level test contract?

## Method

1. `python3 tools/research/trace_firmware.py install`: a second thread inside the
   simulator wraps the module level functions and the methods of the firmware modules
   (20 top level module names, among them `apps`, `gui`, `keystore`, `hosts`, `rng`,
   `embit`) as soon as their module appears in `sys.modules`. One JSON line per call:
   module, function, arguments, result or exception, ticks. One line per host command.
2. `python3 tools/research/trace_firmware.py legacy-root --dir <scratch>/legacy-root`: the
   simulator binary reached through a symlink root, with `-X heapsize=16M`.
3. The `legacy_sim` suite, once per run:
   `SPECTER_LEGACY_ROOT=<scratch>/legacy-root SPECTER_TRACE_FILE=<scratch>/trace.jsonl
   tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE
   --outputdir <scratch>/out --variable SPECTER_TARGET:legacy_sim tests/robot/generated`
4. `python3 tools/research/trace_firmware.py restore`, then `summary --trace ... --robot
   <scratch>/out/output.xml --out docs/research/exp/a/trace-summary.json`.

The raw traces stay in scratch: they hold the mnemonic and the keys of the simulator's
test wallet. Only the summaries are committed: counts and at most three samples per
function, with mnemonics, extended keys, long base58 and hex strings and digit strings
masked. A sweep of the three committed files for those patterns finds nothing.

## Runs

| run | heap | result | what happened |
|---|---|---|---|
| 1 | 2 MB (default) | 0 passed, 9 failed, stopped | `MemoryError: memory allocation failed, allocating 10000 bytes` in `tcphost.TCPHost.read`, again and again; every test failed by timeout |
| 2 | 16 MB | stopped after about 30 tests | my own mistake: a `git stash` in the worktree swapped the traced launcher for the clean one during the run; not used |
| 3 | 16 MB | 54 passed, 1 failed | `crawl.011`: after the click on "Generate new key" no screen arrived for 20 s, then the device showed the alert "Error!"; the next test made the same click and passed |
| 4 | 16 MB | 55 passed | the trace behind `trace-summary.json` |

Run 4 is the evidence; run 3 is kept because of its one failure.

## Numbers of run 4 (55 of 55 tests passed under the tracer)

- 33,449 call records; 274 distinct functions in 43 modules (68 under `gui`, 93 under
  `embit`); 67.1 s of simulator time over 74 heartbeats; at least 24 simulator processes
  (a lower bound: this trace has no boot lines, the tracer writes them since this run).
- Host commands: `click` 239, `pin` 119, `screen` 61, `key` 8, `digits` 7, `mnemonic` 6,
  `type` 1.
- Free heap: never below 8,327,040 bytes of the 16 MB heap. In run 3 it fell to 678,816
  bytes during the 20 s without a screen.
- Most frequent calls: `gui.components.MnemonicTable.set_cell_value` 3799,
  `embit.script.EmbitBase.serialize` 2354, `hosts.QRHost.clean_uart` 1624,
  `embit.ec.PrivateKey.write_to` 1485, `embit.ec.PublicKey.sec` 1444.
- One function raised: `main.SDKeyStore.load_aead`, `OSError: [Errno 2] ENOENT`, 44 times.
- Calls whose arguments and result are all plain values: 7 functions, among them
  `embit.descriptor.checksum.polymod` (569 calls, 553 distinct argument pairs, for example
  `(1, 14) -> 46`) and `platform.file_exists` (351 calls, 8 distinct paths). No case of the
  same plain arguments with a different result.

## Module coverage (`module-coverage.json`)

77 Python modules under `src/` of the legacy tree; 58 have a `def` or an `async def`. Of
those, 24 were observed (a call was recorded) and 34 were never observed, among them
`gui.common`, `gui.decorators`, `gui.screens.menu`, `qrencoder`, `keystore.ram`. Of the
49 modules of the vendored `embit`, 15 were observed.

**This list does not say which code the stories leave unexercised.** The tracer wraps
module attributes and methods. A name bound with `from x import y` before the sweep keeps
the original function, and the firmware uses that form everywhere: `gui.common` is
certainly executed (every screen is built with it) and still absent. The 32 modules mix
code the stories do not reach with code they call through early bound names.

## Established by this run, and what stays open

Established (we ran it):

- The firmware can be traced from outside its tree; nothing in the legacy checkout and
  nothing in the committed launcher was changed.
- With the default 2 MB heap the tracer's memory makes the firmware fail; with a 16 MB
  heap the suite passed 55 of 55 (run 4). One run out of two with that heap lost one test
  to a 20 s wait; that did not repeat.
- Which functions the present stories call, how often, and with what kind of arguments:
  `trace-summary.json`.

Open:

- The contract yield of this run is small, and that is a property of the tracer, not of
  the firmware: bytes and objects are reduced to placeholders, so only 7 functions have
  plain values on both sides. Byte arguments have to be recorded as hex (capped) for the
  pure functions (`embit.base58.encode`, `embit.bech32.encode`, `helpers.tagged_hash`,
  `embit.compact.to_bytes`, ...) to become contracts.
- The blind spot above. Next step of EXP-A: patch every namespace that holds the same
  function object (the aliases created by `from x import y`), then measure the module
  coverage again.
- Then: attribute calls to tests through the command marks, emit contracts for the
  functions that have a counterpart in `rust/model`, and replay them with the vector
  dispatcher of the rewrite harness.

## Step 2 (2026-12-06T23:15Z): bytes as values, every namespace, closures, wrapping before the boot

Four changes to the tracer, each measured against the 55 stories (all four runs passed 55
of 55 with the 16 MB heap):

| run | change | result |
|---|---|---|
| 5 | bytes recorded as hex (at most 96 bytes); the same function object under another name (`from x import y`) pointed at one wrapper | 306 functions in 43 modules, 34,002 records; 17 functions with serialisable calls; module coverage unchanged (24 to 23 of 58): the binding by `from x import y` was not the blind spot |
| 6 | closures wrapped; the firmware modules imported and wrapped in the main thread before `import main` (pre-import: 122 modules in about 1.57 s per boot, 3 fail: `embit.util.ctypes_secp256k1` has CPython syntax, `embit.wordlists.ubip39` and `uslip39` need the C user module) | 339 functions in 43 modules, 58,253 records; 1,538 wrappers; 18 functions with serialisable calls (3,069 calls); free heap never below 6.6 MB |

**The blind spot, found with a debug channel.** MicroPython has two function types: a
function that closes over outer variables has the type name `closure`, not `function`. The
launcher replaces `on_release`, `cb_with_args`, `add_button`, `add_button_pair` and
`add_label` with its own closures; the tracer wrapped only `function`, so every screen
construction call through these five names went unrecorded in steps 1 and 2 up to run 5.
With closures wrapped they are recorded: {"add_label": 1461, "on_release": 1499, "add_button": 1436, "cb_with_args": 1163, "add_button_pair": 15}.

**What is still wrong with the module coverage.** A call is attributed to the module whose
namespace the sweeper met first, not to the module that defines the function. After run 6
seven modules that run 4 had observed show nothing (`app`, `main`, `gui.specter`,
`gui.screens.input`, `gui.screens.qralert`, `gui.screens.transaction`, `hosts.sd`) while five
others appeared: their functions are now filed under another holder (`platform.fpath` was
`hosts.sd.fpath`, `specter.get_version` was `platform.get_version`). The list of 36
modules never observed in `module-coverage.json` is therefore not a coverage statement.
Attributing a call to the defining module (a source index of `def` and `class`) is the next
step; only then does "which firmware code the 55 stories never execute" have an answer.

**Serialisable calls.** 18 functions have calls whose arguments and result are plain values
or complete byte strings, among them `embit.descriptor.checksum.polymod` (557 calls, 541
distinct argument pairs), `embit.bip39.mnemonic_is_valid`,
`embit.descriptor.checksum.checksum`, `helpers.gen_mnemonic` (it returns a new mnemonic: a
secret, masked in everything committed). None has been turned into a Rust contract yet.

**Two mistakes of this step, both fixed in the tool.** A debug line with a missing brace
passed `py_compile` under CPython and made the simulator refuse to start (55 failures in one
run); `install` now compiles the traced launcher with `mpy-cross` before it swaps anything
in. A local import in `install` shadowed `subprocess` and broke `restore`; the imports are
at module level again.

## Step 3: which module defines the functions the stories call

Step 2 left one question open: a call was attributed to the first namespace the tracer saw,
not to the module that defines the function. The summary now looks every recorded function up
in a source index of the legacy tree (`source_index`: a top level `def`, or a `def` under the
last class above it). A method a subclass inherits (`MemoryCard` inherits `get_xpub` from
`RAMKeyStore`) is looked up by its name alone when that name is defined in exactly one module.
Run 10, 55 of 55 stories, 58,315 call records, 337 functions, 55 simulator processes:

| | count |
|---|---|
| functions attributed to one defining module | 274 |
| functions whose name is defined in several modules (not attributable) | 25 |
| functions found nowhere in the source | 38 |
| modules with a definition (firmware and embit) | 93 |
| modules with at least one call of a function they define | 57 |
| modules reachable only through an ambiguous name | 5 |
| modules with a definition and no call | 31 (16 firmware, 15 embit) |

The 38 functions found nowhere are mostly LVGL methods that the firmware calls on its own
subclasses (`HintKeyboard.get_btn_ctrl`, `Modal.set_width`, `MnemonicTable.set_cell_value`):
C code under a Python class, not firmware logic. Three are not LVGL: `Pin.on`,
`SDKeyStore.storage_menu`, `CardConnection.isCardInserted`.

The 16 firmware modules without a call, with the number of definitions in each:
`qrencoder` 23, `keystore.memorycard` 19, `keystore.javacard.applets.securechannel` 8,
`hosts.sd` 6, `gui.screens.settings` 5, `keystore.javacard.applets.memorycard` 4,
`apps.xpubs.xpubs` 3, `gui.screens.progress` 3, `keystore.javacard.applets.applet` 3,
`apps.wallets.liquid.wallet` 2, `gui.screens.qralert` 2, `apps.wallets.embit_compat` 1,
`gui.screens.alert` 1, `gui.screens.prompt` 1, `keystore.core` 1, `main` 1.

What that means, and what it does not mean:

- **One hardware gate is established, with direct evidence: the memory card.**
  `specter.py:156` picks the keystore with `keystore.is_available()`; `MemoryCard.is_available`
  returns False at `keystore/memorycard.py:51` when no card is inserted; the trace holds 55
  calls of `uscard.CardConnection.isCardInserted`, every one returning `false`. So
  `keystore.memorycard` and the javacard applets (`keystore.javacard.applets.*`) cannot be
  reached by any story in this simulator. The keystore in use is a `RAMKeyStore` (its methods
  carry 1,263 records). Those modules need their own fakes and unit tests, not more tracing.
  This is the first firm split of the port map into "a story can prove it" and "only a unit
  test with a fake can prove it".
- **Correction (03:10Z).** The first version of this section listed `hosts.sd` under the same
  gate. That was not verified, and the trace contradicts it: the simulator mounts and opens an
  SD (`platform.SDCard.mount`, `open` and `file_exists` are traced), and the gate at
  `hosts/sd.py:31` was never shown to fail. The functions of `SDCardHost` are simply not
  called by the 55 stories. The module belongs with `qrencoder` and the screens below.
- **Not established** for `qrencoder`, `hosts.sd` and the five screens (`settings`, `alert`, `prompt`,
  `progress`, `qralert`): whether the stories never trigger them, or the calls take a path the
  tracer does not see (a callback stored in a C object before the tracer ran, a nested
  function, a classmethod or bound method, which are not wrapped). Hypothesis, not a result.
- **The label by first namespace is unreliable; use the defining module.** A method inherited
  by several classes is recorded under the first class scanned: `RAMKeyStore.get_auth_word`
  called on a `RAMKeyStore` instance appears in the trace as
  `keystore.memorycard.MemoryCard.get_auth_word`.
- **The sweep thread almost never finishes a pass.** Since the pre-import pass (run 6) the
  tracer's background thread, whose job is to wrap names that appear after the pre-import,
  reaches its 200th pass in 1 of 55 processes (a pass is 20 ms of sleep plus work); heartbeat
  lines fell from 112 and 74 per run (runs 3 and 4) to 16. Cause not established: either the
  thread is starved while the main thread is inside LVGL's C code with the interpreter lock,
  or it dies on memory. The summary reports `sweep` from now on, so the next change to the
  tracer shows at once whether it moved. Practically the pre-import pass carries the run:
  nothing after it gets wrapped.
- **One cause tested and rejected (01:45Z).** If the module scan were what made a pass slow,
  skipping it unless a module appeared would let passes finish. It does not: with the scan
  skipped the result is the same (1 of 55 processes reached 200 passes, 11 heartbeat lines,
  55 of 55 stories, 58,237 records, 338 functions). The thread is starved whatever a pass
  contains, which points at the interpreter lock being held by the firmware's main thread
  (LVGL's C code) rather than at the tracer's own work. That is a hypothesis again; the
  measurement only rules the scan out. The change was reverted, the tool is as in step 3.

**A regression of step 3, found by the suite and fixed.** A first attempt wrapped the button
callbacks the launcher registers while screens are built. The wrapper was not marked as one,
so every pass wrapped it again, fifty layers a second, until `crawl.009` failed with
`maximum recursion depth exceeded` (runs 8 and 9). The wrapping is gone: the firmware declares
no `@on_release` callback, and a callback built as `on_release(cb_with_args(self.method, ...))`
already goes through the wrapped method.

**A mistake of mine in reading results.** Two patch scripts had not been applied (a background
job stopped at an assertion) while I read output files left by an earlier run as the result of
a debug run that had not started. The numbers above are from run 10, after both were applied.
Lesson for the tool's users and for me: a tracer change is proven by a marker in the installed
launcher and a fresh trace file, never by the presence of an output file.

Not done in this step: no contract was emitted for a new function; the 16 modules above are
not yet marked in the port map; the sweep thread is not fixed.

## Step 4 (2026-12-08): candidate contracts and their replay in Rust

Tool: `tools/research/contracts_from_trace.py` (`emit`, `extra`, `replay`); the counterparts,
with the file and line read for each: `counterparts.json`; the masked result:
`2026-12-08-contracts.json`. The trace is run 10's (58,315 call records, 55 simulator
processes), read from scratch; the contract file holds the mnemonics and stays in scratch.

Commands (scratch paths abbreviated):

    python3 tools/research/contracts_from_trace.py emit --trace <scratch>/trace-prev.jsonl --robot <scratch>/out/output.xml --counterparts docs/research/exp/a/counterparts.json --out <scratch>/contracts.json --summary docs/research/exp/a/2026-12-08-contracts.json
    python3 tools/research/contracts_from_trace.py extra --out <scratch>/contracts.json --summary docs/research/exp/a/2026-12-08-contracts.json --function embit.bip39.mnemonic_is_valid --legacy-src /root/src/specter-diy/f469-disco/libs/common/embit/src --work <scratch>/shim
    python3 tools/research/contracts_from_trace.py replay --out <scratch>/contracts.json --summary docs/research/exp/a/2026-12-08-contracts.json --counterparts docs/research/exp/a/counterparts.json --work <scratch>/replay --timeout 300

`emit` turns the traced calls of the functions in `counterparts.json` into vectors in the
format of the rewrite harness (`tools/rewrite-harness/rewrite/vectors.py`): one vector per
distinct argument tuple, the recorded result, and the story. A call is attributed to a story
by order: the n-th boot line of the trace is the n-th test of `output.xml` (55 and 55; 0
calls unattributed). Run 10's `output.xml` was overwritten by a later run of the same suite
(2026-12-07 02:41 UTC, 55 of 55); only the test names and their order are used. `extra`
records generated inputs of the same shape from the legacy module in CPython, through the
harness's own shim and twice, as the harness records. `replay` builds the harness's
dispatcher (`dispatcher_source`, `_arm`, `_judge`) around one adapter per counterpart and
judges every comparable vector.

### Which functions got a contract (from the trace of run 10)

| function (as the tracer labels it) | calls | with keywords | distinct vectors | stories | Rust |
|---|---|---|---|---|---|
| `embit.bip39.mnemonic_is_valid` | 55 | 0 | 38 (all `true`) | 43 | `specte_wallet::mnemonic::is_valid` (rust/wallet/src/mnemonic.rs:16), driven |
| `embit.descriptor.checksum.polymod` | 588 | 0 | 572 | 3 | no port (descriptor.rs reads a checksum comment and computes none) |
| `apps.wallets.app.is_liquid` | 116 | 0 | 7 (3 `true`, 4 `false`) | 43 | no port |
| `embit.descriptor.checksum.checksum` | 3 | 0 | 3 | 3 | no port |
| `gui.screens.mnemonic.format_addr` (defined in `gui/common.py:205`) | 29 | 28 | 1 | 1 | private, two parameters instead of five (rust/crypto/src/sign.rs:762): not driven |
| `gui.screens.mnemonic.separate` (`gui/common.py:195`) | 58 | 58 | 0 | 0 | a helper of a test file only (rust/crypto/tests/recorded.rs:195): not driven |

The other 12 of the 18 serialisable functions of step 2 are platform, device and file
queries (`platform.*`, `specter.get_*`, `hosts.qr.file_exists`,
`apps.wallets.liquid.wallet.*`, `helpers.gen_mnemonic`); no counterpart was looked for.

### The one contract that replays

- From the trace: 38 vectors, all `true`. **The stories never pass an invalid mnemonic**, so
  a contract from the trace alone cannot tell a port that always answers `true` from the
  firmware.
- Generated (`extra`): 455 inputs (12 mutations of each of the 38 mnemonics, those equal
  to a traced vector left out, plus the empty string and `abandon` twelve times), answered by
  the legacy module in 2.4 s, two runs that agree: 448 `false`, 7 `true`
  (15 words: 2 of 38; the words sorted: 2; the last word swapped: 3. A 15-word mnemonic is a
  legal length, and each of the three keeps a valid checksum in about 1 of 16 cases).
- Replay: 493 comparable vectors, 379 agree (38 of 38 from the trace, 341 of 455 generated),
  **114 differ**, 0 unsupported. Build 0.4 s warm (the first build compiled the wallet
  crate's dependencies, about 14 s), run 0.4 s.
- The 114: `double_spaces` 38, `leading_space` 38, `trailing_space` 38. The legacy answers
  `false`, the port `true`: `specte_wallet::mnemonic::is_valid` goes through
  `bip39::Mnemonic::parse_in`, which splits on any whitespace; the firmware's
  `mnemonic_to_bytes` splits on single spaces and rejects the text. Both reject the upper
  case, the unknown word, the wrong word counts, the empty string and `abandon` twelve times.

**Established (we ran it):** a contract cut from the trace is one-sided for this function;
the boundary half costs one shim run of about 2 s. **Found:** the port accepts whitespace
variants the firmware rejects. Whether that is a divergence to fix (a host that sends a
doubled space over USB gets a key on the port and an error on the firmware) or a leniency to
record as intentional is the owner's decision; `rust/wallet` is another lane's crate and
nothing was changed there.

**Suite runtime with and without the tracer:** the sum of the per-test `elapsed` times is 153.2 s
with the tracer (the run of 2026-12-07 02:41 UTC, `output.xml` in scratch) and 68.9 s in
the last gate run of the shared checkout without it (`build/robot-legacy/output.xml`).

**Not done:** keyword arguments are counted, not carried (86 calls of `separate` and
`format_addr`); the dispatcher drives free functions with positional parameters only. 572
`polymod` and 7 `is_liquid` vectors wait for a port: the first port of the descriptor
checksum or of `is_liquid` gets its contract from this trace by one line in
`counterparts.json`. No paper or tool entry of the registry was read in this step.
