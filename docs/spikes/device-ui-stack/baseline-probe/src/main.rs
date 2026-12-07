//! specte-rs device spike: the baseline for the size numbers.
//!
//! Same bare-metal scaffolding (allocator, panic handler, reset vector, linker script) and the
//! same 1 MiB heap + 480x800 RGB565 frame buffer in SDRAM as slint-mcu-probe, but without
//! Slint: this is the floor the toolkit's increment is measured against.
#![no_std]
#![no_main]

extern crate alloc;

// Identical scaffolding for both probes (one source file).
#[path = "../../slint-mcu-probe/src/mcu.rs"]
mod mcu;

const WIDTH: usize = 480;
const HEIGHT: usize = 800;
const FRAME_PIXELS: usize = WIDTH * HEIGHT;

#[link_section = ".sdram"]
static mut FRAME: [u16; FRAME_PIXELS] = [0; FRAME_PIXELS];

#[no_mangle]
pub static mut OBSERVED: u64 = 0;

fn app_main() -> ! {
    // One heap allocation so the allocator is linked in and used, exactly like the Slint probe.
    let v: alloc::boxed::Box<u32> = alloc::boxed::Box::new(7);
    let observed = u64::from(*v) + mcu::heap_used() as u64;
    drop(v);

    loop {
        // SAFETY: single-threaded super loop; nothing else touches FRAME / OBSERVED.
        unsafe {
            core::ptr::write_volatile((*core::ptr::addr_of_mut!(FRAME)).as_mut_ptr(), 0xffff);
            core::ptr::write_volatile(core::ptr::addr_of_mut!(OBSERVED), observed);
        }
        core::hint::spin_loop();
    }
}
