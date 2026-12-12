# Card slot backend on STM32F469I-DISCO (`card-slot`, 2026-12-12)

**Nothing in this directory or pull request ran on a board.** All checks below ran on the host (`x86_64-unknown-linux-gnu`) or via cross-compilation and ELF inspection for `thumbv7em-none-eabihf`. Hardware verification is queued in the bench list posted on #39.

## 1. Premises verified from sources

- **Slot pins and detect line (legacy oracle, read-only):**
  - `/root/src/specter-diy/f469-disco/micropython/ports/stm32/boards/STM32F469DISC/mpconfigboard.h:17` enables `MICROPY_HW_ENABLE_SDCARD (1)`.
  - `mpconfigboard.h:127-136` wires `SDMMC_CK = pin_C12`, `SDMMC_CMD = pin_D2`, `SDMMC_D0..D3 = pin_C8..pin_C11`, and card detect on `pin_G2` with internal pull-up (`GPIO_PIN_RESET` = low = card present). (`pins.csv:37-43` names `SD_D0..SD_CMD` on the same pins and `SD_SW,PC2` only as a Python-level pin name; the C detect driver uses `PG2`.)
- **Legacy slot power:**
  - `STM32F469DISC` defines no `MICROPY_BOARD_SDCARD_POWER` pin (only `boards/PYBD_SF2/mpconfigboard.h:47` does).
  - `/root/src/specter-diy/f469-disco/micropython/ports/stm32/sdcard.c:316-347` (`sdcard_power_on`) checks `sdcard_is_present()` and initializes SDIO (`sdmmc_init_sd()`); `sdcard_power_off` deinitializes SDIO. There is no external GPIO power switch to drive on this board; `acquire`/`release` control `SDIO` peripheral power (`SDIO.POWER.PWRCTRL`) and card initialization state.
- **Legacy bus width and clock:**
  - 4-bit bus (`ports/stm32/mpconfigboard_common.h:106-107`, `MICROPY_HW_SDMMC_BUS_WIDTH (4)`).
  - Init clock `SDIO_INIT_CLK_DIV 0x76` = 400 kHz (`lib/stm32lib/STM32F4xx_HAL_Driver/Inc/stm32f4xx_ll_sdmmc.h:726`); transfer clock `SDIO_TRANSFER_CLK_DIV 0x0` = 24 MHz (`sdcard.c:254`, `stm32f4xx_ll_sdmmc.h:729`).
- **Chip peripheral, DMA, pins, and unused check:**
  - `stm32-metapac` 21.0.0 (`src/chips/metadata_0232.rs:4120-4253`): `SDIO` at `0x40012c00` (`sdmmc_v1`), IRQ `SDIO` (49), AF12 on `PC8..PC12` and `PD2`, DMA request 4 on `DMA2_CH3` (`DMA2_STREAM3`) or `DMA2_CH6` (`DMA2_STREAM6`).
  - `rg` over `rust/board/firmware/src/` and `embassy-stm32f469i-disco` rev `1c0dd34` `src/` confirmed none of `PC8..PC12`, `PD2`, `PG2`, `SDIO`, `DMA2_CH3`, `DMA2_CH6`, or `CAN2_TX` are used. We chose `DMA2_CH3` (`DMA2_STREAM3`) rather than `DMA2_CH6` to avoid future contention with `USART6` Tx (`DMA2_CH6` req 5).
- **Clock tree (`config_180` and `DCKCFGR.SDIOSEL`):**
  - `embassy-stm32f469i-disco` rev `1c0dd34` `src/clock.rs:51-77` (`config_180`): HSE 8 MHz, `PLLSAI` (`prediv = DIV8`, `mul = MUL384`, `divq = DIV8` -> `pllsai1_q = 48 MHz`, `divr = DIV7` -> `54.86 MHz` LTDC), `config.rcc.mux.clk48sel = mux::Clk48sel::PLLSAI1_Q` (`DCKCFGR` bit 27, hardware-verified on STM32F469I-DISCO via RNG at 180 MHz, `clock.rs:29-31`), leaving `DCKCFGR.SDIOSEL` (bit 28) at reset `0` (`Sdiosel::CLK48`, `stm32-metapac` `rcc_f4.rs:7338-7343`).
  - `embassy-stm32` 0.6.0 generated `peripherals::SDIO::frequency()` reads `DCKCFGR.sdiosel()` (`Sdiosel::CLK48`) -> `DCKCFGR.clk48sel()` (`Clk48sel::PLLSAI1_Q`) -> `get_freqs().pllsai1_q` = **48 MHz**.
  - `embassy-stm32` `src/sdmmc/mod.rs:256-276`: `SDIO_CK = ker_ck / (CLKDIV + 2)`. Requesting `Hertz::mhz(24)` yields `CLKDIV = 0`, `bypass = false`, `SDIO_CK = 24 MHz` (exact match to legacy `SDIO_TRANSFER_CLK_DIV = 0`, stays in Default Speed <= 25 MHz so `sd.rs:230` does not attempt an SDR25 switch, and satisfies `mod.rs:928`: `48 MHz > 3 * (24 MHz * 4) / 32 = 9 MHz`).

## 2. Design

- **Hardware-free handshake and reporting (`rust/board/device/src/slot.rs`):**
  - `#![no_std]`, `#![forbid(unsafe_code)]`, zero new dependencies.
  - `Mailbox` implements a 4-state single-slot protocol (`Idle`, `Pending { id, request }`, `Running { id, abandoned }`, `Done { id, reply }`) with monotonically increasing request IDs and one 512-byte transfer buffer.
  - `Client` checks `Host::present()` before submitting any request, enforces 512-byte block length and `u32` block bounds, waits up to a bounded timeout (`ACQUIRE_TIMEOUT_US = 3_000_000`, `IO_TIMEOUT_US = 2_000_000`), cancels unstarted requests or marks in-flight timed-out requests abandoned so late replies are discarded and can never answer a subsequent call, and propagates every `DriverError` verbatim (never reporting success on an unwritten write).
  - `CardSaid` captures boot probe outcome (`Ready { blocks }`, `Absent`, `DidNotAnswer(SlotError)`), formats the boot console line, and drives `"sd"` in `!status` (gated on live detect) and `!identity` (`true` only when card was present and answered).
- **Board slot adapter (`rust/board/firmware/src/slot.rs`):**
  - Owns `SDIO`, `DMA2_CH3`, `PC8..PC12`, `PD2`, and `PG2` (pull-up input, active low).
  - Runs async `card_task` on `embassy_executor::InterruptExecutor` bound to unused `CAN2_TX` at `Priority::P8` (preempts thread mode; preempted by `Priority::P0` `SDIO`, `DMA2_STREAM3`, `TIM8_BRK_TIM12`, and `USART3`).
  - Worker wraps SDMMC operations in `embassy_time::with_timeout` (2.5 s acquire, 1.5 s block I/O — shorter than the caller's 3.0 s / 2.0 s deadline) so stalled transfers drop `WrappedTransfer` and abort SDIO/DMA cleanly. `Release` powers down `SDIO.POWER.PWRCTRL = 0`, reversed by `Sdmmc::init_idle()` on the next `Acquire`.
- **Firmware wiring (`rust/board/firmware/src/main.rs`):**
  - Probes the slot at boot: wires `Fat::new(board_slot)` into `Model::with_storage` when present and answering, otherwise `AbsentCard::new()`.
  - Reports `"sd"` in `!status` (`self.card.status_sd(slot::detect_present())`) and `!identity` (`self.card.is_ready()` plus `"card"` details).

## 3. Size, static RAM, stack, and heap bounds

Full measurements are in `size.txt` (same `CARGO_TARGET_DIR`, `opt-level = "s"` per D4, against `origin/main` `5241627dc0180b01894ab77f098ae1ea7c07fac0`).

| Build | `text` (B) | `data` (B) | `bss` (B) | Flash (`text+data`) | Delta flash | Static RAM (`data+bss`) | Delta RAM |
|---|---:|---:|---:|---:|---:|---:|---:|
| `origin/main` (`--features wallet`) | 1,326,012 | 84 | 8,320 | 1,326,096 | — | 8,404 | — |
| `card/sdmmc-slot` (`--features wallet`) | 1,375,308 | 84 | 10,192 | 1,375,392 | +49,296 | 10,276 | +1,872 |
| `origin/main` (no wallet) | 485,384 | 80 | 7,760 | 485,464 | — | 7,840 | — |
| `card/sdmmc-slot` (no wallet) | 534,936 | 80 | 9,632 | 535,016 | +49,552 | 9,712 | +1,872 |

- **Flash headroom (`--features wallet`):** 1,375,392 / 2,097,152 B (65.6% used, **721,760 B free**).
- **Static RAM breakdown (+1,872 B in internal SRAM at `0x2000_0000`, 327,680 B total -> 317,404 B free for MSP stack):**
  - `specte_board::slot::MAILBOX`: 552 B (`0x228`, 512 B transfer buffer + state/ID)
  - `specte_board::slot::start::DATA_BLOCK`: 516 B (`0x204`, `StaticCell<DataBlock>`, 4-byte aligned in internal SRAM, DMA2-accessible)
  - `specte_board::slot::card_task::POOL`: 416 B (`0x1a0`, Embassy task storage + `Sdmmc` + `StorageDevice` + async state)
  - `specte_board::slot::start::CMD_BLOCK`: 68 B (`0x44`, `StaticCell<CmdBlock>`, 4-byte aligned in internal SRAM)
  - `SDIO::STATE`: 16 B (`0x10`), `CARD_EXECUTOR`: 12 B (`0x0c`), `WORKER_SIGNAL`: 12 B (`0x0c`), `DETECT`: 5 B (`0x05`), plus ~275 B `embassy_stm32::dma` channel state and alignment.
- **Linked IRQ vectors verified in ELF (`size.txt`):** `CAN2_TX`, `DMA2_STREAM3`, `SDIO`, `USART3`, and `TIM8_BRK_TIM12` all resolve to distinct Thumb handlers (not `DefaultHandler`).
- **Executor stack bound:** `CARD_EXECUTOR` runs in handler mode on MSP (`CAN2_TX` ISR) when preempting thread mode during a synchronous `BlockDevice` call. Because `DATA_BLOCK`, `CMD_BLOCK`, `MAILBOX`, `Sdmmc`, and `StorageDevice` live in static `.bss` rather than on the stack, the ISR poll frame stays small (< 1 KiB) against 317,404 B of remaining internal SRAM.
- **Max heap bound (SDRAM heap is ~14.6 MiB behind the 1,536,000 B framebuffer):**
  - Persistent: `Box<Fat<BoardSlot>>` is ~24 B (`Client` holds zero-sized `StaticMailbox` and `BoardHost`, two `u64` timeouts, and `Option<u64>` blocks). `card_task` performs zero heap allocations.
  - Transient per `Storage` call (freed before returning on `Fat::mounted` unmount): `Stream::hold` (`rust/board/card/src/blocks.rs:165`) caches at most one 512 B block (`Vec<u8>`). A `write` holds one 512 B cache block plus the temporary filename `String` (< 1 KiB peak); a `read` holds the file bytes in `Vec<u8>` (< 4 KiB for wallet/mnemonic/xpub files); `list` holds `Vec<Entry>` (~100 B per root directory entry, ~50 KiB even for a full 512-entry FAT16 root).

## 4. Dependencies (ecosystem-first audit)

- **Zero new crates added to `rust/board/Cargo.lock`.**
- `rust/board/firmware/Cargo.toml` wires two crates already present in `Cargo.lock`:
  - `critical-section` 1.2.0 (`MIT OR Apache-2.0`, zero transitive deps, `no_std`)
  - `embassy-sync` 0.8.0 (`MIT OR Apache-2.0`, `no_std`, used for `Signal`)
- Enables `executor-interrupt` feature on existing workspace dep `embassy-executor` 0.10.0 (`MIT OR Apache-2.0`), and promotes existing `specte-card` path dep (`fatfs` 0.4.0, MIT) from `[dev-dependencies]` to `[dependencies]`.

## 5. Host test evidence

| Check | Output file | Result |
|---|---|---|
| `cargo host-test --workspace --exclude specte-board` (`rust/board`) | `board-host-tests.txt` | **214 passed, 0 failed** (`specte-card` 13; `specte-device` 151 unit incl. 11 new `slot` tests + 25 integration; `specte-render` 25) |
| `cargo test -p specte-model --test storage` (`rust`) | `storage-tests.txt` | **13 passed, 0 failed** |
| `.venv/bin/python -m unittest rust/board/tools/test_sdcard.py -v` | `test-sdcard.txt` | **11 passed, 0 failed** |
| `cargo build --release -p specte-board --features wallet` | `size.txt` | Links cleanly (1,375,392 B flash, 10,276 B static RAM) |
| `cargo build --release -p specte-board` | `size.txt` | Links cleanly (535,016 B flash, 9,712 B static RAM) |
| `cargo build --release -p specte-board --features card-proof --example card` | (verified) | Links cleanly (46,736 B flash, 278,560 B static RAM) |

Read-only check `.venv/bin/python tools/obligations.py --check` reports that `port/obligations.json` and `docs/coordination/OBLIGATIONS.md` need regeneration (`tools/obligations.py --write`) because `rust/board/firmware/src/main.rs` replaced `"sd": false` with dynamic `self.card.status_sd(slot::detect_present())` and shifted `fn status`/`fn identity` line numbers. Those generated files are untouched by this lane per lane rules and are left for the coordinator's gate/merge step.

## 6. Follow-up opportunities

- Once bench runs on #39 confirm real-hardware SDMMC writes and reads, consider adding an optional multi-block read/write path in `specte-card` / `slot` only if bench timings show single-block mount-per-call latency is noticeable.
- Consider factoring a small shared `CardReport` helper for loopback (`device/examples/loopback.rs`) and firmware (`firmware/src/main.rs`) once `#136` closes.
