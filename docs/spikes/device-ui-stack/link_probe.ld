/* specte-rs device spike: minimal bare-metal linker script for the two probe binaries.
 *
 * No cortex-m-rt is used; the vector table is synthesised here (initial MSP + reset vector)
 * and the reset handler is written in Rust (src/mcu.rs). Memory map = STM32F469I-DISCO:
 *   FLASH  2 MiB   @ 0x08000000
 *   RAM   192 KiB  @ 0x20000000   (SRAM1+SRAM2+SRAM3, CCM not used)
 *   SDRAM 16 MiB   @ 0xC0000000   (FMC SDRAM, where the heap and the frame buffer would live)
 * Sections named .sdram (heap, frame buffer) are placed in SDRAM.
 */
ENTRY(Reset);

MEMORY
{
  FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 2048K
  RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 192K
  SDRAM (rwx) : ORIGIN = 0xC0000000, LENGTH = 16M
}

SECTIONS
{
  .vector_table ORIGIN(FLASH) :
  {
    LONG(_estack);         /* 0: initial stack pointer (MSP) */
    LONG(Reset);           /* 1: reset vector */
    . = ALIGN(128);        /* the other 14 system exceptions are not used by the probe */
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

  .sdram (NOLOAD) :
  {
    *(.sdram .sdram.*)
    . = ALIGN(4);
  } > SDRAM

  _estack = ORIGIN(RAM) + LENGTH(RAM);

  /DISCARD/ :
  {
    *(.ARM.exidx*)
    *(.ARM.extab*)
    *(.comment)
    *(.debug_*)
  }
}
