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
