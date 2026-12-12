# The slot of the board: what the second pull request finds here (2026-12-12, lane `card-board`)

Not built, not tried on a board: a note of what was read in the sources of the tree and of
its dependencies, for the pull request that gives the card its backend on the STM32F469I-DISCO
(#172). What was read is cited; what was not read is said to be open.

## What the legacy has

`f469-disco/micropython/ports/stm32/boards/STM32F469DISC/mpconfigboard.h:126-136`: the slot is
on `SDMMC_CK = PC12`, `CMD = PD2`, `D0 = PC8`, `D1 = PC9`, `D2 = PC10`, `D3 = PC11` (a bus of
four bits), and its detect switch on `PG2`, pulled up: a card is in the slot when the line
reads `RESET` (low). `pins.csv:37-42` names the same pins (`SD_D0` … `SD_CMD`) and
line 43 names `SD_SW` on `PC2` (a pin the port has not looked into). `MICROPY_HW_ENABLE_SDCARD`
is 1. The legacy mounts the card raw at `/sd`, switching its power on before and off after
(`src/platform.py:72-85`: `self._sd.power(True)`, `os.mount(self._sd, "/sd")`; `unmount`:
`os.sync()`, `os.umount("/sd")`, `self._sd.power(False)`). Open: what `power()` does on this
board, in `sdcard.c` of the port (no pin of it is named in `mpconfigboard.h`).

## What the chip and the HAL give

- `stm32-metapac` 21.0.0, `stm32f469ni`: the peripheral is `SDIO` (the first version of the
  SDMMC IP, `sdmmc_v1` for embassy), at 0x40012C00, interrupt 49; the pins above are its,
  on alternate function 12; `DMA2_CH3` and `DMA2_CH6` carry its DMA requests (request 4).
- Its kernel clock is chosen by `DCKCFGR.SDIOSEL`, 0 at reset: the 48 MHz of `CK48`. The BSP
  (`embassy-stm32f469i-disco` rev `1c0dd34`, `src/clock.rs`) turns on the PLLs in
  `config_180` and leaves that bit alone, and `embassy-stm32` 0.6.0 has no call that changes
  it. Open: that `CK48` is really what leaves `PLLSAI` in this configuration (the display
  takes its pixel clock from the same PLL), and what bus clock the driver can then give the
  card (the frequency passed to `new_sd_card`, within what this IP divides).
- `embassy-stm32` 0.6.0, `src/sdmmc/`: `Sdmmc::new_4bit(sdmmc, dma, irq, clk, cmd, d0, d1,
  d2, d3, config)` (`mod.rs:480-513`; the driver of this IP needs a DMA channel), `Config`
  with `data_transfer_timeout`, then `StorageDevice::new_sd_card(&mut sdmmc, &mut block,
  frequency).await`, `read_block`/`write_block` with `DataBlock([u32; 128])` (512 bytes,
  aligned to 4), `Card::size()`; `Error` says `NoCard`, `Timeout`, `Crc` and others. The
  impls of `embedded_storage_async` (`sd.rs:715-736`) are asynchronous alone.
- Already in `rust/board/Cargo.lock`: `sdio-host 0.9.0`, `aligned 0.4.3`,
  `embedded-storage-async 0.4.2` (the dependencies of that module): a backend adds no crate.
- The BSP names nothing for the slot (no `sdmmc` or `sd` module in its `src/`): the firmware
  takes the peripheral and the pins itself, as `main.rs` already does with `stm32-metapac`
  where no driver speaks.

## What this pull request leaves the seam as

`BlockDevice` (`rust/board/card/src/blocks.rs`) is synchronous: `present`, `acquire`,
`release`, `block_size`, `blocks`, `read(block, &mut [u8])`, `write(block, &[u8])`; a
block is the 512 bytes the driver holds in a `DataBlock`. `present` is the detect line;
`acquire`/`release` are where power and a mount count go. `Fat<B>` mounts the volume afresh
for each call and unmounts after it (`fat.rs`, `mounted`): the boot sector, the FAT and the
root directory are read again before each call's own reads, several blocks on a card every
time. `Storage` is `Send` and `Fat<B>` is with it (`the_card_is_send`). The three hooks have
defaults on the trait, so the file image of the host overrides none.

## The question of the second pull request: an asynchronous driver behind a synchronous seam

`Storage` is synchronous in the model, and every call of it is awaited nowhere. The driver
is asynchronous. The ways seen:

1. **An executor on the interrupt.** `embassy_executor::InterruptExecutor`
   (`embassy-executor` 0.10.0, `src/platform/cortex_m.rs:147`) runs the futures of the
   driver on the SDIO interrupt, in a task of its own that owns the `Sdmmc` and its two
   blocks; the synchronous `BlockDevice` hands it a request and waits until the interrupt
   has answered. The waiting side needs no executor to be polled: the interrupt makes the
   progress, so a wait on a flag (sleep until event) ends. `Storage` does not change, the
   model does not change, and the tests of the host do not change. What it costs: the
   firmware has a second executor, with the priority questions that brings (the driver
   runs above, or below, the embassy task that draws), and a wait that must end by a
   timeout when the card stops answering.
2. **A task behind a queue.** The same ownership, on the thread executor: a request per
   block through a channel, answered through another. It waits for the thread executor to
   run the card task, which the thread that waits is itself blocking: a deadlock unless
   the waiting thread yields to the executor while it waits. More code, for the same
   seam.
3. **An asynchronous `Storage`.** The cleanest on the board, and a change of the seam of
   the model, of the device, of the image of the host and of every test that stands behind
   it: not a change for the backend of one slot.

The first is the way this note would take. It is the one `embassy` documents for exactly
this shape, and nothing that judges the work is touched.

## What that pull request has to prove, and what it can take from here

- On the host: the tests of the crate, of the model, the tools and the story suites,
  unchanged (they are this note's tables).
- On the board, which is the owner's word alone: a card in the slot, the five stories that
  save (`crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`), the cards read
  back with the DOS tools and `fsck.fat -n` clean; a card taken out while a save is under
  way; a slot left empty, `Absent` to every call.
- From this note: the card costs 46,008 bytes of flash at most, in a binary that also holds
  the formatter of volumes (the table in `README.md`), and nothing static in RAM. Open, and
  to measure there: what the card takes from the heap at its most (a save passes the bytes
  of the file through one block of cache; a read holds the file), the two blocks of the DMA
  (1 KiB) and the stack of the interrupt.
- To verify before any of it: that `DMA2_CH3` and `DMA2_CH6` are free in the firmware of
  today, and that `PC8`…`PC12`, `PD2` and `PG2` are taken by nothing else there (today
  `main.rs` and the BSP name none of them).
