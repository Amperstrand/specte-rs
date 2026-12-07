/* specte-rs wallet spike: minimal bare-metal linker script for the probe binary.
 *
 * No cortex-m-rt is used; the vector table is synthesised here (initial MSP + reset vector)
 * and the reset handler is written in Rust (src/mcu.rs). Memory map = STM32F469I-DISCO:
 *   FLASH  2 MiB   @ 0x08000000
 *   RAM   320 KiB  @ 0x20000000   (the SRAM of the board lane's memory.x; the 64 KiB CCM at
 *                               0x10000000 is not used)
 *   SDRAM 16 MiB   @ 0xC0000000   (FMC SDRAM, where a 4 MiB heap can go: feature `heap-4m`)
 * Sections named .heap are placed in SDRAM.
 *
 * `-C link-arg=-Wl,--defsym=MPS2=1` selects the memory map of QEMU's `mps2-an386` (code in RAM
 * at 0x00000000, 4 MiB of SSRAM at 0x20000000, where `.heap` lands too), so that a heap larger
 * than the SRAM of the board can be measured in the emulator.
 */
ENTRY(Reset);

MEMORY
{
  FLASH (rx)  : ORIGIN = DEFINED(MPS2) ? 0x00000000 : 0x08000000, LENGTH = DEFINED(MPS2) ? 4096K : 2048K
  RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = DEFINED(MPS2) ? 128K : 320K
  HEAP  (rwx) : ORIGIN = DEFINED(MPS2) ? 0x20020000 : 0xC0000000, LENGTH = DEFINED(MPS2) ? 3968K : 16M
}

SECTIONS
{
  .vector_table ORIGIN(FLASH) :
  {
    LONG(_estack);         /* 0: initial stack pointer (MSP) */
    LONG(Reset);           /* 1: reset vector */
    LONG(HardFault);       /* 2: NMI */
    LONG(HardFault);       /* 3: hard fault: prints the stacked frame and leaves with 108 */
    . = ALIGN(128);        /* the other system exceptions are not used by the probe */
  } > FLASH

  .text :
  {
    *(.text .text.*)
  } > FLASH

  .rodata :
  {
    *(.rodata .rodata.*)
    *(.rel.ro .rel.ro.*)
  } > FLASH

  .data :
  {
    _sdata = .;
    *(.data .data.*)
    . = ALIGN(4);
    _edata = .;
  } > RAM AT > FLASH
  _sidata = LOADADDR(.data);

  .bss (NOLOAD) :
  {
    _sbss = .;
    *(.bss .bss.*)
    *(COMMON)
    . = ALIGN(4);
    _ebss = .;
  } > RAM

  .heap (NOLOAD) :
  {
    *(.heap .heap.*)
    . = ALIGN(4);
  } > HEAP

  _estack = ORIGIN(RAM) + LENGTH(RAM);
  _sstack = _ebss;

  /DISCARD/ :
  {
    *(.ARM.exidx*)
    *(.ARM.extab*)
    *(.comment)
    *(.debug_*)
  }
}
