# Frame index without building frames, and a loopback that waits for the next frame (2026-12-12, Refs #266)

Evidence for the follow-up identified in the review of #315 (`79b8624`):

1. `Model` answers which frame `(part, total)` the clock gives and when the next frame is due
   without allocating or building any QR string (`Model::signed_psbt_frame_index`,
   `Model::signed_psbt_next_frame_ms`, `Model::signed_psbt_next_frame_after`), sharing one
   rule (`SignedPsbtQr::index_at`) with `Model::signed_psbt_frame` (`SignedPsbtQr::frame_at`).
2. `Session::refresh` checks the index instead of building a `QrFrame` on every poll turn,
   allocating zero times between frame boundaries while still building widgets on redraw.
3. `loopback` waits until `Session::next_frame_in_ms()` (with a `5 ms` floor) on the wall
   clock and blocks indefinitely on non-animated screens and `--clock=step`, instead of waking
   every `20 ms` (50 Hz).

Baseline commit: `origin/main` `401e8681d9755bde9e038acb360fb18f4704f457`.
Branch: `perf/frame-index`. Nothing under `rust/qr-encode/` was modified.

## The lines of `animated_part`, before and after

The body of `Session::refresh` (`rust/board/device/src/session.rs:173-182`) is the same before
and after. What changed is what it asks per turn:

**Before (`401e868`, `session.rs:733-738`):**

```rust
fn animated_part(model: &Model) -> Option<(usize, usize)> {
    model
        .signed_psbt_frame()
        .filter(|frame| frame.total > 1)
        .map(|frame| (frame.part, frame.total))
}
```

**After (`perf/frame-index`, `session.rs:741-746`):**

```rust
fn animated_part(model: &Model) -> Option<(usize, usize)> {
    model
        .signed_psbt_frame_index()
        .filter(|&(_, total)| total > 1)
}
```

`Session::tick` (`session.rs:563-567`) likewise reads `signed_psbt_frame_index()` instead of
building a second `QrFrame` after the screen was already drawn. `Session::next_frame_in_ms`
(`session.rs:195-199`) asks the model for the delay until the frame after the one on the panel.

## The single rule and test (i): index equals frame across all boundaries

In `rust/model/src/lib.rs`, `SignedPsbtQr` (`lib.rs:107-165`) stores `qr: PsbtQr` and
`whole: bool` (checked once when `arm_signed_psbt_qr` constructs it, because
`PsbtQr::full(Some(QR_MAX_SINGLE_LEN))` uses the single-code ceiling `858` whereas
`PsbtQr::seq_len` counts parts at `QR_FRAME_SIZE = 300`).
`SignedPsbtQr::index_at(&self, tick)` (`lib.rs:121`) computes `(part, total)` from `self.whole`,
`self.qr.seq_len()`, and `self.qr.format()` with zero allocations, and
`SignedPsbtQr::frame_at(&self, tick)` (`lib.rs:137`) calls `let (part, total) = self.index_at(tick);`
first so the index and built frame cannot diverge.

Test: `rust/model/tests/qr_animated.rs::frame_index_and_next_frame_ms_match_built_frame_across_all_boundaries`
(PASS; 11/11 tests in `qr_animated.rs`, `qr-animated-tests.txt`).

Cases checked against `signed_psbt_frame()` at every tick (`0`, `1`, `total/2`, `total-1`,
`total`, `total+1`, `2*total+3`) and five sub-tick offsets (`+0 ns`, `+1 ms`, `+250.5 ms`,
`+499 ms`, `+499_999_999 ns`), plus clock behind alert opening (`now < qr_opened_ns`),
off-alert (`prompt.sd_saved`), and bare `alert.tx_signed` with no signed PSBT:

| form | case | bytes | single (`whole`) / multi | `total` | behavior verified |
|---|---|---:|---|---:|---|
| Text | `short-single-100B` | 100 | single (`seq_len = 1`) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Text | `atlas-whole-266B` (`TEXT_PSBT_HEX`) | 266 | single (`seq_len = 2`, 356 <= 858) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Text | `max-single-642B` | 642 | single (856 <= 858) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Text | `min-multi-643B` | 643 | multi (860 > 858) | 3 | wraps `1..=3`; `next_ms = Some(1..=500)` |
| Text | `long-788B` (`LONG_PSBT_HEX`) | 788 | multi | 4 | wraps `1..=4`; `next_ms = Some(1..=500)` |
| Legacy BCUR | `short-single-50B` | 50 | single (`seq_len = 1`) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Legacy BCUR | `atlas-whole-266B` (`BCUR_PSBT_HEX`) | 266 | single (`seq_len = 2`, 446 <= 858) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Legacy BCUR | `max-single-523B` | 523 | single (`UR:BYTES/` + 848 = 857 <= 858) | 1 | `(1, 1)` at every tick; `next_ms = None` |
| Legacy BCUR | `min-multi-524B` | 524 | multi (`UR:BYTES/` + 850 = 859 > 858) | 4 | wraps `1..=4`; `next_ms = Some(1..=500)` |
| Legacy BCUR | `long-788B` (`LONG_PSBT_HEX`) | 788 | multi | 6 | wraps `1..=6`; `next_ms = Some(1..=500)` |
| Crypto-psbt | `small-10B` | 10 | multi fountain | 2 | counts on past `2`; `next_ms = Some(1..=500)` |
| Crypto-psbt | `atlas-266B` (`CRYPTO_PSBT_HEX`) | 266 | multi fountain | 2 | counts on past `2`; `next_ms = Some(1..=500)` |
| Crypto-psbt | `long-788B` (`LONG_PSBT_HEX`) | 788 | multi fountain | 4 | counts on past `4`; `next_ms = Some(1..=500)` |

For every case and timestamp, `signed_psbt_next_frame_after(idx)` equals `signed_psbt_next_frame_ms()`,
and `signed_psbt_next_frame_after(stale)` returns `Some(0)` when `total > 1` and `None` when `total == 1`.

## Tests (ii) and (iii): allocations and cost of 100 unchanged `Session::refresh()` calls

Measured with `rust/board/device/tests/refresh_alloc.rs` (a `#[global_allocator]` counting
allocations per thread via `const` TLS `Cell`s) on `alert.tx_signed` with `LONG_PSBT_HEX`
(788 bytes) while the manual clock does not move, before (`401e868`) and after (`perf/frame-index`,
single-threaded `--test-threads=1`). Raw outputs: `refresh-100-before-{dev,release}.txt`,
`refresh-100-after-{dev,release}.txt`.

On `401e868`, `refresh_alloc.rs` **failed** (`exit=101`) because every unchanged call built the
frame (`300` / `500` / `100` allocations in 100 calls). On `perf/frame-index`, both tests in
`refresh_alloc.rs` **pass** (`0` allocations across 100 unchanged calls in all 3 animated forms
and both single-frame forms; `337` / `339` / `353` allocations when the clock crosses 500 ms
and `refresh()` redraws).

**Host release profile (`opt-level = "s"`, LTO, same optimization settings as the board):**

| format (`LONG_PSBT_HEX`, 788 B) | before allocs / 100 | after allocs / 100 | before ns / call | after ns / call | speedup (host ratio) | allocs on redraw |
|---|---:|---:|---:|---:|---:|---:|
| Text (4 parts) | 300 | 0 | 211.6 | 27.8 | 7.6x | 337 |
| Legacy BCUR (6 parts) | 500 | 0 | 294.3 | 25.8 | 11.4x | 339 |
| Crypto-psbt (fountain of 4) | 100 | 0 | 61.1 | 9.5 | 6.4x | 353 |

**Host dev/test profile (unoptimized):**

| format (`LONG_PSBT_HEX`, 788 B) | before allocs / 100 | after allocs / 100 | before ns / call | after ns / call | speedup (host ratio) |
|---|---:|---:|---:|---:|---:|
| Text (4 parts) | 300 | 0 | 559.8 | 89.3 | 6.3x |
| Legacy BCUR (6 parts) | 500 | 0 | 714.2 | 90.0 | 7.9x |
| Crypto-psbt (fountain of 4) | 100 | 0 | 214.6 | 93.8 | 2.3x |

The allocation counts are exact and repeatable. The times are one run each on a host other jobs
were sharing: an earlier run of the same release build gave `19.2` / `18.9` / `9.6` ns per call,
so the speed-up column is to be read as an order of magnitude (about seven to fifteen times),
not as a figure.

**Verification limitation:** the per-call time on the physical STM32F469I-DISCO board is **not**
measured (no board run; hardware is owner-gated, D6/D10). The host nanosecond figures establish
a relative ratio and zero-allocation proof, not board execution time.

## Firmware sizes (`arm-none-eabi-size`, release, `--locked`)

Built in `rust/board` with `heavy cargo build --release --locked -p specte-board` (plain and
`--features wallet`), target `thumbv7em-none-eabihf`. Raw output: `size-before.txt`,
`size-after.txt`.

| build | before (`401e868`) text / data / bss | after (`perf/frame-index`) text / data / bss | delta |
|---|---|---|---|
| without `wallet` | `632,584` / `80` / `9,904` | `632,712` / `80` / `9,904` | `+128` text, `+0` data, `+0` bss |
| with `--features wallet` | `1,471,260` / `84` / `10,496` | `1,471,500` / `84` / `10,496` | `+240` text, `+0` data, `+0` bss |

## Test (iv): loopback waits until the next frame boundary

How turns were counted:

1. **External before-vs-after measurement**, `loopback_wakeups.py` in this directory:
   main-thread `voluntary_ctxt_switches` and `nonvoluntary_ctxt_switches` from
   `/proc/{pid}/task/{pid}/status` over a 1.0 s idle window (first screen) and a 2.0 s window
   showing an animated Crypto-psbt fountain (`fixtures/seven-payment.psbt.base64`), with zero
   commands sent during a window; the part on the panel is read before and after (`!fb`,
   `zbarimg`) so a low count is known to be a panel that still moves. Raw outputs:
   `loopback-wakeups-{before,after}-{wall,step}.json`.
2. **In-example counter under `--count-turns`** (`rust/board/device/examples/loopback.rs`):
   says `{"event":"loop_stats","turns":N,"timeouts":M}` on stderr as it ends (a turn is one pass
   of the loop of the device; a timeout is a turn that began because the wait ran out with no
   line); kept by the same script under `loop_stats`, and judged in
   `rust/board/tools/test_animated_redraw.py::test_animating_loopback_wakes_at_frame_boundaries_not_50_hz`.

| clock mode | metric | before (`401e868`, 20 ms `POLL`) | after (`perf/frame-index`, waits for the next frame) |
|---|---|---:|---:|
| wall clock | idle 1.0 s, `voluntary_ctxt_switches` | 0 | 0 |
| wall clock | animated 2.0 s, `voluntary_ctxt_switches` | 96 | 4 (plus 1 nonvoluntary) |
| wall clock | `--count-turns` `timeouts` / `turns` | not in that build | 4 / 19 |
| wall clock | panel frame before -> after | `1-4` -> `5-4` | `1-4` -> `5-4` |
| `--clock=step` | idle 1.0 s, `voluntary_ctxt_switches` | 0 | 0 |
| `--clock=step` | animated 2.0 s, `voluntary_ctxt_switches` | 99 | 0 |
| `--clock=step` | `--count-turns` `timeouts` / `turns` | not in that build | 0 / 15 |
| `--clock=step` | panel frame before -> after | `1-4` -> `1-4` | `1-4` -> `1-4` |

Four wakes in two seconds is one for each boundary of 500 ms the loop waited through. (The
before binary takes no `--count-turns`: only the count from outside exists for it. In a first
run of the script, whose output was not kept, the before binary showed 1 wake in the idle
second.)

`rust/board/device/examples/window.rs` keeps its `minifb` loop (50 frames a second) unchanged,
so window events stay answered; each turn calls the now-zero-allocation `Session::refresh()`.
`rust/board/firmware/src/main.rs` keeps its 20 ms `Ticker` loop unchanged and benefits from
zero-allocation `Session::refresh()` on every turn.

## What was not run

- Physical STM32F469I-DISCO board (not flashed or timed on hardware; D6/D10).
- `tools/gate.sh all` (reserved for the coordinator's `tools/land.sh gate`).
- Full Tier C story suites (`loopback_shadow`).
