//! Bare-metal scaffolding for the probe binaries: panic handler, bump allocator in SDRAM,
//! and the reset vector (data copy + bss zero + jump into the application).
//!
//! Same as the device-ui-stack probe's mcu.rs, with a 4 MiB heap instead of 1 MiB: the real
//! window rebuilds its item tree for every screen shown, and a bump allocator never frees.
#![allow(clippy::missing_safety_doc)]

use core::alloc::{GlobalAlloc, Layout};
use core::cell::UnsafeCell;
use core::ptr::addr_of;

/// Probe heap, placed in the `.sdram` section by `#[link_section]`, i.e. in the 16 MiB FMC
/// SDRAM of the board; the 192 KiB SRAM could not hold it.
pub const HEAP_SIZE: usize = 4 * 1024 * 1024;

#[used]
#[link_section = ".sdram"]
static mut HEAP: [u8; HEAP_SIZE] = [0; HEAP_SIZE];

/// Linear (bump) allocator: never frees. Good enough for a size probe; a real firmware
/// needs a real allocator (e.g. an embedded heap with free lists).
pub struct BumpAlloc {
    offset: UnsafeCell<usize>,
}

unsafe impl Sync for BumpAlloc {}

unsafe impl GlobalAlloc for BumpAlloc {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let base = addr_of!(HEAP) as usize;
        let start = base + *self.offset.get();
        let aligned = (start + layout.align() - 1) & !(layout.align() - 1);
        let end = aligned + layout.size();
        if end > base + HEAP_SIZE {
            return core::ptr::null_mut();
        }
        *self.offset.get() = end - base;
        aligned as *mut u8
    }

    unsafe fn dealloc(&self, _ptr: *mut u8, _layout: Layout) {
        // bump allocator: memory is reclaimed only at reset
    }
}

#[global_allocator]
static ALLOC: BumpAlloc = BumpAlloc { offset: UnsafeCell::new(0) };

#[panic_handler]
fn panic(_info: &core::panic::PanicInfo) -> ! {
    loop {
        core::hint::spin_loop();
    }
}

// Symbols from link_probe.ld.
extern "C" {
    static _sidata: u8; // .data load address (flash)
    static _sdata: u8; // .data start (ram)
    static _edata: u8; // .data end (ram)
    static _sbss: u8; // .bss start
    static _ebss: u8; // .bss end
}

/// Reset handler: the vector table in link_probe.ld points here.
#[no_mangle]
pub extern "C" fn Reset() -> ! {
    unsafe {
        // link script symbols are defined as addresses, so their own address is their value.
        let mut src = addr_of!(_sidata) as usize;
        let mut dst = addr_of!(_sdata) as usize;
        let data_end = addr_of!(_edata) as usize;
        while dst < data_end {
            core::ptr::write_volatile(dst as *mut u32, core::ptr::read_volatile(src as *const u32));
            src += 4;
            dst += 4;
        }
        let mut p = addr_of!(_sbss) as usize;
        let bss_end = addr_of!(_ebss) as usize;
        while p < bss_end {
            core::ptr::write_volatile(p as *mut u32, 0);
            p += 4;
        }
    }
    crate::app_main()
}

/// Bytes of heap handed out so far (observable for the probe; the host build does not use this).
pub fn heap_used() -> usize {
    unsafe { *ALLOC.offset.get() }
}
