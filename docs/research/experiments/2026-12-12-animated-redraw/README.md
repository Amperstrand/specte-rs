# Autonomous time-driven redraws of animated QR codes (2026-12-12, #303)

Evidence for closing `DIV.qr-code-drawn-once` (#303): the shared `specte-device::Session`
now refreshes an animated QR code on `alert.tx_signed` whenever the model's clock crosses a
500 ms frame boundary (`DEFAULT_RATE_MS`, matching legacy `RATE = 500 ms`,
`src/gui/components/qrcode.py:145-153`). All three devices — `loopback`, desktop `window`,
and `specte-board` firmware — call the single method `Session::refresh(&mut self) -> bool`.

Built and captured on branch `device/animated-redraw` from `origin/main` `370b733` (release
`loopback` and `window` binaries, `--locked`, real wallet, private Bitcoin Core regtest
node). The legacy tree is read, never modified (`fa39eb7f9787c59a2a7f47e7970b2f281be606cd`).
The words are the test mnemonic of the stories; the addresses are regtest.

## Mechanism (`Session::refresh`)

- `rust/board/device/src/session.rs`: `Session::refresh(&mut self) -> bool` checks
  `animated_part(&self.model)` (`Model::signed_psbt_frame().filter(|f| f.total > 1)`). On
  any non-animated screen (`state != "alert.tx_signed"` or `total <= 1`) or while the
  current `(part, total)` matches `self.shown_frame`, it returns `false` without rebuilding
  widgets or drawing. When the clock crosses into a new frame, it rebuilds `self.screen`
  and marks `self.fresh = true` without emitting a console event or advancing `seq`.
- **Loopback** (`rust/board/device/examples/loopback.rs`): its wait for a line blocks as before
  while nothing animates ([`Session::animating`] is false), and ends every `20 ms`
  (`inbox.recv_timeout(POLL)`) while an animated code is on the panel; each turn calls
  `session.refresh()` first, so an idle `!fb` or a line in flight both see the current frame.
  An idle device uses no processor for it (`test_an_idle_loopback_sleeps_until_an_animated_code_is_up`).
- **Desktop window** (`rust/board/device/examples/window.rs`): calls `session.refresh()` on
  each iteration of its 5 ms main loop, redrawing `panel`, `frame_buf`, and `--dump` PNGs
  when a new frame arrives.
- **Firmware** (`rust/board/firmware/src/main.rs`): the main loop already wakes every
  `TOUCH_POLL = 20 ms` (`Ticker::every(TOUCH_POLL)` at `:590`, `select(console.rx.read(..),
  ticker.next()).await` at `:603`). Line `:644` calls `session.refresh();` immediately
  before `if session.take_screen().is_some() { show(&session, &mut pixels, &mut fb, &mut
  facts); }` (`:646-648`). None of the three devices keeps a timer rule of its own for the
  500 ms QR cadence.

## `three-dumps/`: three dumps 550 ms apart, no `screen` or `tick` asked (PASS)

This is the capture that stopped on `main` (`docs/research/experiments/2026-12-12-qr-sign/stale-panel/`).
Captured via `test_animated_redraw.py` (`test_wall_clock_loopback_three_dumps_550ms_apart_advance_without_screen_or_tick`)
on the default wall-clock loopback (`!identity` `"clock": "wall"`), scanning
`fixtures/seven-payment.psbt.base64` as Crypto-psbt and confirming:

| dump | picture | after `Confirm` | part | version / EC | zbarimg | zxing-cpp | agreed | framebuffer sha256 (prefix) |
|---|---|---|---|---|---|---|---|---|
| 1 | `wall-dump-01.png` | +78 ms | `1-4` | 16 / M | read | read | true | `ee690dc43aff` |
| 2 | `wall-dump-02.png` | +678 ms | `2-4` | 16 / M | read | read | true | `5dcb81a0f00b` |
| 3 | `wall-dump-03.png` | +1280 ms | `3-4` | 16 / M | read | read | true | `c57a6180d529` |

- `distinct_frames: 3`, `distinct_texts: 3`, `screen_commands_sent: 0`, `tick_commands_sent: 0`.
- Frames are unmodified raw dumps from `!fb`; `console.log` contains zero `{"cmd":"screen"}` or `{"cmd":"tick"}` lines.
- Made twice on this branch (before and after the loopback's wait was made to block again while
  nothing animates): the same three framebuffers byte for byte, 600 ms apart each time.

## `loopback-qr-sign/`: full `qr-sign` journey in all three forms, `--redraw` removed (PASS)

Commands:

```
TMPDIR=<scratch> SPECTE_LOOPBACK=<LOOPBACK> PYTHONDONTWRITEBYTECODE=1 \
  .venv/bin/python rust/board/tools/journey.py --loopback --real --journey qr-sign \
    --rpc-port 7453 --out docs/research/experiments/2026-12-12-animated-redraw/loopback-qr-sign
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/story_report.py \
  docs/research/experiments/2026-12-12-animated-redraw/loopback-qr-sign \
  --title "A signature by the camera, end to end, with autonomous animated QR redraws (loopback, regtest)" --rebot
```

| form | codes in (legacy) | answer on panel (266 bytes) | dumps, both decoders | Core |
|---|---|---|---|---|
| Text | 2 (`p1of2`, `p2of2`) | 1 code, version 14, level M | 1 (+49 ms), agree | finalized, mempool, block 105, `4e572e3eb8ec536e4e90abb5ddf47ae6ef16d48660c79975645b027418a35618` |
| Legacy BC-UR | 3 (`UR:BYTES/1OF3/` ...) | 1 code, version 16, level M | 1 (+50 ms), agree | finalized, mempool, block 107, `1f0de9e07df9bcea12c20c4462c3009be3f188d3800f1a123e1bd224155fe43a` |
| Crypto-psbt | 3 (`UR:CRYPTO-PSBT/1-3/` ...) | 2 fragments (`1-2`, `2-2`), version 13, level M | 2 (+49 ms, +645 ms), agree | finalized, mempool, block 109, `61aa8742c725ecbf0f709aa4e582e3c766aada96297cc9ec596ea718b9a67d02` |

- Text bytes match `sign` over console byte for byte (`sha256: 2924d3a57c3c5b9a49b4e05f9c26457c78b33abc8a4f75632f2dd6832a53e4f0`).
- Review OCR amounts exact in all three forms; address similarities: Text 0.841/0.818 (next best 0.136/0.136), Legacy BC-UR 0.864/0.841 (0.114/0.091), Crypto-psbt 0.886/0.818 (0.136/0.136).
- `qr-sign`: 52/52 checks PASS in 15.905 s; overall 64/64 checks PASS; zero `{"cmd":"screen"}` commands in `console.log`.
- `story_report.py --rebot`: PASS, 45 steps (45 PASS, 0 FAIL, 0 SKIP), 64/64 checks, 24 device frames, `rebot rc=0` (`report/robot/` omitted as in `2026-12-12-qr-sign/`).

## `on-main.txt`: the same host tests on `main` (3 of 4 fail, as they must)

The `loopback` and `window` examples of `origin/main` at `a8533dd`, built in release and
`--locked` in a worktree of their own (gone with the run), driven by the test file of this
branch:

| test of `rust/board/tools/test_animated_redraw.py` | on `main` `a8533dd` | on this branch |
|---|---|---|
| `test_wall_clock_loopback_three_dumps_550ms_apart_advance_without_screen_or_tick` | FAIL: `expected 3 distinct panels, got ['1-4', '1-4', '1-4']` | PASS |
| `test_window_wall_clock_dumps_distinct_animated_frames_without_screen_or_tick` | FAIL: `1 not greater than or equal to 3` | PASS |
| `test_an_idle_loopback_sleeps_until_an_animated_code_is_up` | FAIL: the panel did not move in a second | PASS |
| `test_stepped_clock_fountain_three_ticks_give_three_distinct_frames_without_screen` | PASS | PASS |

The last is the road of #306 (`tick`, then `!fb`), which this unit keeps as it was: it is
here so that the on-demand capture stays green beside the clock-driven one. The tests of the
crate (`Session::refresh`, `refresh_redraws_crypto_psbt_fountain_without_screen_command`)
do not compile on `main`: there is no `Session::refresh` there.

## Firmware sizes (`arm-none-eabi-size`, release, `--locked`)

Built in `rust/board` via `heavy cargo build --release --locked -p specte-board --target thumbv7em-none-eabihf` (without and with `--features wallet`):

| build | before (`370b733`) text / data / bss | after (`device/animated-redraw`) text / data / bss | delta |
|---|---|---|---|
| without `wallet` | `632,568` / `80` / `9,896` | `632,632` / `80` / `9,904` | `+64` text, `+0` data, `+8` bss |
| with `--features wallet` | `1,471,204` / `84` / `10,488` | `1,471,220` / `84` / `10,496` | `+16` text, `+0` data, `+8` bss |

## What was not run

- Physical STM32F469I-DISCO board (hardware is owner-gated, D6/D10). The firmware build and link succeeded cleanly, and the main loop's wakeup and `session.refresh()` call site were verified by source inspection (`rust/board/firmware/src/main.rs:590,603,644-648`).
- `tools/gate.sh all` (reserved for the coordinator's `tools/land.sh gate`).
