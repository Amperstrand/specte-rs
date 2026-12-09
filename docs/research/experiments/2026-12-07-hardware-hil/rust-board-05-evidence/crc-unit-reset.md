# The CRC unit of the chip: a word written just after its reset is lost

What this window found on the STM32F469I-DISCO, and what the forum of the vendor had
before. Read on 2026-12-09; quoted in short, with the place each sentence is from.

## The thread of the vendor's forum

"CRC data ignored after CRC reset", Jan Waclawek (a user of the forum), started in 2017
and reconstructed on 2023-08-06:
<https://community.st.com/stm32-mcus-products-25/crc-data-ignored-after-crc-reset-119461>

> If immediately after this data are written into CRC_DR by the processor (i.e. the two
> writes are in consecutive str instructions), the written data are ignored and CRC_DR
> reads 0xFFFFFFFF.

and, with an experiment in assembly on an STM32F407 (2018-01-30):

> - one nop is not enough, two are needed
> - one dsb is enough instead of nops
> - the loadback is not enough, it required the same two nops after it
> - the same applies for the write-RCC_AHB1ENR--to--write-CRC_DR delay, one nop is not
>   enough

An employee of the vendor answered (2018-02-08): "You have to wait for reset bit to go
back to 0 before you can start using CRC peripheral again", and: "RM is confused and I
will check this."

"CRC data ignored after CRC reset - revisited", the same user, 2020-05-21:
<https://community.st.com/stm32-mcus-security-36/crc-data-ignored-after-crc-reset-revisited-63076>

> A newer version of gcc optimized this more aggressively than previous gcc version, and
> as from the signature test it "knew" that the first word of array is equal to a constant
> (which it already held in a register), it generated a write from that register
> immediately after the write to CRC reset
>
> I've checked RM0090 which is currently in version 18, and there's still no mention that
> I'd have to wait until the reset bit gets autocleared, or any specified time after
> writing the reset.

The reference manual of the family (RM0090, the chapter of the CRC calculation unit, the
description of `CRC_CR`): "Bit 0 RESET: Resets the CRC calculation unit and sets the data
register to 0xFFFF FFFF. This bit can only be set, it is automatically cleared by
hardware." No time is named.

## What this window adds

The chip: an STM32F469 of revision `0x1000` (`DBGMCU_IDCODE` `0x10006434`, read through
the debugger, writing nothing: `crc-unit/chip-revision.log`), a Cortex-M4 r0p1, at 180 MHz
with the clock of `APB1` at a quarter of it.

- It is on the F469 of this board too, and it came with `opt-level = 2` out of the compiler
  the same way as in the thread of 2020: the first word of the example was a constant the
  compiler held in a register, and it stored it one instruction after the reset write.
- Measured, not only seen: with one instruction between the reset write and the word, the
  word is lost at all eight phases of the clock of the bus that were tried; with none
  between, at six; with two or three, at none (`crc-unit/experiment-3-console.log`, 64
  tries each).
- The read-back is measured too: a read of `DR` between the reset and the word leaves the
  word lost at four phases of eight when the word follows the read at once, and keeps it
  when one to three instructions follow the read.
- A `dsb` after the reset write: no word lost at any of the thirty-two pairs of phase and
  gap, 64 tries each, on two boots.
- What is read in that time: `CR` still says its reset bit set, and `DR` still says what it
  said before the reset, within three instructions after the write, at every phase. So the
  bit is cleared by hardware, as the manual says, but not at once, and a word that arrives
  before it is cleared is lost.
