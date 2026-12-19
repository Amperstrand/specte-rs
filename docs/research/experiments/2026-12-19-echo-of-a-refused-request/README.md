# The echo of a request no app knows: what follows the first 240 bytes (2026-12-19)

The lane `parity/differential-fuzz` (an opencode session), on the owner's direction of the day
("plan and execute the next things"), after the digest of #508. The issue is #176, found by
the lane `vusb` on 2026-12-10 and triaged on 2026-12-13 (three places: the Rust model, the
wallet crate, the spec model). Two pull requests: #509 (the Rust model, the wallet crate, the
vectors of the wire, the ledger of the differential tool) and #510 (the spec model, from an
infrastructure worktree). The base is `main` at `8d08372e` (#474). The oracle is `fa39eb7`
(`bin/micropython_unix`, sha256 `110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0`),
read only.

## What differed

For a request that no app of the legacy knows, the host of the device answers
`error: Can't find matching app for this request:`, two line feeds, and an echo in the `%r`
of MicroPython. The legacy comes to it in `Specter.process_host_request`
(src/specter.py:679-729): no app takes the request, `maybe_import_mnemonic` reads 240 bytes of
it (`stream.read(240)`, src/specter.py:653) and raises, and the `HostError` shows what the
stream holds then, a hundred bytes at most (`stream.read(100)`, src/specter.py:707). The echo
is the bytes from the 240th to the 340th of the request: `b''` for a request of 240 bytes or
fewer.

The port printed the first hundred bytes of the request, in both models: `no_app_knows_line`
(rust/model/src/hostlines.rs) for the Rust model and the wallet crate, and
`python/specter_harness/spec.py` for the spec model. The difference was held in three places:
the ten vectors of the wire (rust/board/device/tests/wire_vectors.json, `"issue": "#176"` with
the port's answer in `the_port`), the README of the wallet crate, and the entry
`import-refused-text` of the ledger of the differential tool.

## The change

- #509: `no_app_knows_line` prints `python_quoted` of the bytes from the 240th to the 340th
  of the request. `python_quoted` (rust/model/src/crypto.rs) is the printer of `%r` measured
  on the simulator: the escapes of Python for a quote of its own kind, a backslash, a line
  break, a return and a tab; every other byte outside the printable ASCII as `\xNN`; double
  quotes where the bytes hold a single quote and no double one. The model
  (`Model::no_app_knows`) and the wallet crate (`answer`, rust/crypto/src/lib.rs, where the
  command and its arguments are joined again as the host sent them) write the same line
  through it.
- #510: the spec model prints `request.encode()[240:340]`.

## The oracle, asked what it prints

`echo.py` reads 240 bytes of a request and prints `%r` of the next hundred, as the legacy
does; `echo-of-the-oracle.txt` is what `bin/micropython_unix` wrote for its eighteen
requests.

| the request | the echo |
|---|---|
| nothing; `hello`; `backup`; `sign cHNidP8B`; 240 `x`; 239 `x` | `b''` |
| 240 `x`, then `0123456789abcdef` seven times | `b'0123456789abcdef…0123'`, 100 bytes |
| `it's`, then 236 `x` | `b''` |
| 240 `x`, then `it's rest` | `b"it's rest"` |
| 239 `x`, then `é`, then `zzzzz` | `b'\xa9zzzzz'` |
| 240 `x`, then `a`, a line feed, `b` | `b'a\nb'` |
| 240 `x`, then `a`, a backslash, `b`, `'c"d` | `b'a\\b\'c"d'` |
| 240 `x`, then the bytes 0x00 to 0x27 | `b'\x00\x01\x02…\x08\t\n\x0b\x0c\r\x0e…\x1f !"#$%&\''` |
| 240 `y`, 100 `z`, 60 `w` | `b'zzz…z'`, 100 bytes |
| 240 `x`, 99 `z`, `é`, `q` | `b'zzz…z\xc3'` |
| 240 `x`, then `ff fe 80 a0 7f 00 09` | `b'\xff\xfe\x80\xa0\x7f\x00\t'` |
| 240 `x`, then `a`, a return, `b`, a tab, `c` | `b'a\rb\tc'` |
| 240 `x`, then `c2 a0 e2 80 83` | `b'\xc2\xa0\xe2\x80\x83'` |

The test of the model says these lines (rust/model/src/hostlines.rs), and one more: 240 `x`,
then `\x7f\x00\t`. The cut is at a byte, so the second byte of a character of two can be
printed alone, and the last of the hundred can be the first byte of one.

## The tests turned

None was deleted; each says what the oracle writes.

- rust/model/src/hostlines.rs: `the_line_of_a_request_no_app_knows_is_the_legacy_s`, the
  table above.
- rust/model/tests/crypto.rs: `the_bare_word_backup_is_the_request_of_no_app` (`backup`
  alone and `backup` with words: `b''`; a request of 245 bytes: its five last bytes) and
  `an_import_reads_the_first_line_of_the_request` (a digital form: `b''`).
- rust/model/tests/qr_scan.rs: `a_code_no_app_knows_is_the_alert_of_the_host_with_the_line_of_the_legacy`
  (`b''`).
- rust/crypto/src/tests/host_requests.rs: three `b''`, and a request of 250 bytes whose echo
  is its ten last.
- tools/differential/test_orchestrator.py and test_orchestrator_run.py: the two sides refuse
  with the same line, so parity claims nothing and no entry does.
- #510: tools/specgen/test_host_commands.py (six requests of the table: `b''`; the test that
  pinned the first hundred bytes pins what follows the 240th byte, on four lengths) and
  tools/specgen/test_request_end.py (`b''`).

## The vectors of the wire

Ten cases were held for #176 (`wire-replay.txt` names them); they are let go, with the port's
answer each carried. `rust/board/tools/usb_wire.py replay` against the loopback built from
the branch of #509: 32 cases, 31 the same bytes as the oracle's, 1 the same shape (a long
answer in pieces of 32 bytes, held before this change too), 0 a known difference, 0 new.
`rust/board/tools/test_usb_wire.py` (the nightly, not of the gate), 177 s: 20 tests, OK,
1 skipped.

## The run, before and after

The differential tool on the seed `2026-12-19-morning`, 1,000 cases of each of its 27 kinds:
the run before is the one of `2026-12-19-differential-model-doors` (on `main` `267b675d`,
whose port says this line as `8d08372e` does), the run after was made with the driver built
from #509 (`f33681b8`; `summary-run.json` names the binary). The seed gives the cases again:
27,000 rows, the same ids and the same cases (`rows_moved.py` compares them, `rows-moved.txt`
is what it says).

| | before | after |
|---|---|---|
| parity | 22,810 | 23,633 |
| known | 3,239 | 2,416 |
| unreachable-input | 951 | 951 |
| `host_import_mnemonic` | 1,000 known | 489 parity, 511 known |
| `host_backup` | 661 parity, 339 known | 995 parity, 5 known |
| exit status (strict) | 0 | 0 |

823 rows move, all to parity, none the other way; the answers of the device changed on no
row. The rows moved, by the entry that claimed them before:

| claimed before, as refusal-text | rows | claimed after |
|---|---|---|
| `import-refused-text`, `host_import_mnemonic` | 454 | nothing: parity |
| `import-refused-text`, `host_backup` | 334 | nothing: parity |
| `door-routing-by-shape`, `host_import_mnemonic` | 21 | nothing: parity |
| `door-routing-by-word`, `host_import_mnemonic` | 14 | nothing: parity |

The 35 rows of the two families of routing moved because the model refused them by its door
of the mnemonic too, as the device does, and only the echo differed. The port's answer changed
on 993 rows, the `line` alone: the 823, and 170 that stay on `import-other-forms` with the
verdict `screen-mismatch` (the device opens its screen for the other form, then refuses or
answers `error: User cancelled`; the model refuses the request as one no app knows).

What is left on the two kinds, after: `import-answer` 246 (accepted, #150),
`import-other-forms` 177 (open, #88), `door-routing-by-shape` 70 and `door-routing-by-word`
23 (open, #506). The entry `import-refused-text` left the ledger, which has 19 entries.

Of the rows moved, 32 are requests over 240 bytes, so the echo is not empty: a run of blanks
in each, for the generator pads a long request with blanks.

## Limits

- The run shows an echo of text only through the unit tests: the requests of the generator
  over 240 bytes carry blanks there. The escapes, a quote and the cut of a character are
  pinned by the tests on the lines of the oracle (the table above), not by the run.
- The device answers such a request over the wire through its USB host, which reads a command
  to its end of line and starts over on a second (src/hosts/usb.py:66-89, :103-150); the two
  models receive what the codec hands them. The vectors of the wire cover the codec, the run
  and the unit tests the door.
- The door of the mnemonic reads 240 bytes and no more; the models read the first line whole.
  No request shows a difference there: embit judges a mnemonic word by word split on the
  space (embit/bip39.py:13), so a text with anything after its last word is no mnemonic on
  either side. Asked of the port and of the oracle on five requests built to show it (a
  valid mnemonic padded to 240 bytes, then text; then blanks; a thirteenth word; a character
  cut at the 240th byte; a line feed inside the 240 bytes): four at parity, the fifth on
  `import-answer`, the accepted difference.
- `python_bytes` stays what it was: the QR host prints a field it refuses by its first
  hundred bytes (rust/model/src/qrhost.rs), which is its own line of the legacy.
- `cargo fmt --check -p specte-model` reports two diffs in rust/model/src/hostlines.rs, in
  the code #474 added (`card_session_lost` and its test); the gate runs no rustfmt. Not
  touched here.
