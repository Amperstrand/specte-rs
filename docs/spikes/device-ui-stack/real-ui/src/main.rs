//! One crate, two builds of the *same* Slint features and the *same* `probe`/`fill` code:
//!  - `--target thumbv7em-none-eabihf` (Cortex-M4F, STM32F469I-DISCO memory map): `#![no_std]`,
//!    a bump allocator and a full-frame RGB565 buffer in SDRAM, a bare-metal reset vector, then
//!    the six representative screens rendered in an endless loop (a size probe: it is never run).
//!  - host: `std` is available for the harness around the render; every screen is written as a
//!    PPM file and its pixels are counted so the result can be inspected.
#![cfg_attr(target_os = "none", no_std)]
#![cfg_attr(target_os = "none", no_main)]

extern crate alloc;

#[path = "../../common/probe.rs"]
mod probe;
#[path = "../../common/fill.rs"]
mod fill;

#[cfg(target_os = "none")]
#[path = "../../common/mcu.rs"]
mod mcu;

/// The three callbacks of the window, connected the way `specte_sim::render::init` does
/// (the handlers read the row the tap refers to; here the index is only accumulated).
pub fn connect_callbacks(ui: &probe::DeviceWindow) {
    use core::sync::atomic::{AtomicUsize, Ordering};
    static TAPS: AtomicUsize = AtomicUsize::new(0);
    let bump = |i: i32| {
        TAPS.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |v| Some(v.wrapping_mul(31).wrapping_add(i.max(0) as usize + 1))).ok();
    };
    ui.on_button_clicked(bump);
    ui.on_switch_clicked(bump);
    ui.on_key_clicked(bump);
}

/// MCU super loop: render the representative screens forever into a buffer that would be the
/// panel's frame buffer (RGB565, 480x800 = 768,000 bytes, placed in SDRAM by the linker script).
#[cfg(target_os = "none")]
fn app_main() -> ! {
    use slint::platform::software_renderer::Rgb565Pixel;

    #[link_section = ".sdram"]
    static mut FRAME: [Rgb565Pixel; probe::FRAME_PIXELS] = [Rgb565Pixel(0); probe::FRAME_PIXELS];

    /// Keeps the render result observable so the optimiser cannot drop the work.
    #[no_mangle]
    pub static mut REPAINTED_PIXELS: u64 = 0;

    let ui = probe::init();
    connect_callbacks(&ui.window);
    let screens = fill::screens();
    let mut shown: u64 = 0;
    loop {
        for s in &screens {
            fill::apply(&ui.window, s);
            // SAFETY: single-threaded super loop; nothing else touches FRAME.
            let frame = unsafe {
                core::slice::from_raw_parts_mut(
                    core::ptr::addr_of_mut!(FRAME).cast::<Rgb565Pixel>(),
                    probe::FRAME_PIXELS,
                )
            };
            let (_x, _y, w, h) = probe::render(&ui, frame);
            // Volatile read of every pixel: keeps the whole rendering live under LTO and gives a
            // value a debugger could inspect on a real board (sum of all RGB565 pixels).
            let mut checksum: u64 = 0;
            for p in frame.iter() {
                // SAFETY: as above.
                checksum = checksum.wrapping_add(u64::from(unsafe { core::ptr::read_volatile(&p.0) }));
            }
            shown = shown.wrapping_add(1);
            // SAFETY: as above.
            unsafe {
                core::ptr::write_volatile(
                    core::ptr::addr_of_mut!(REPAINTED_PIXELS),
                    checksum ^ (u64::from(w) << 32) ^ u64::from(h) ^ (shown << 48) ^ (mcu::heap_used() as u64),
                )
            };
            core::hint::spin_loop();
        }
    }
}

/// Host-only counting allocator (the MCU build uses the bump allocator in `mcu`).
#[cfg(not(target_os = "none"))]
mod heap_stats {
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicUsize, Ordering};
    pub static IN_USE: AtomicUsize = AtomicUsize::new(0);
    pub static PEAK: AtomicUsize = AtomicUsize::new(0);
    pub static ALLOCS: AtomicUsize = AtomicUsize::new(0);
    /// Size of the largest single allocation made so far.
    pub static MAX_ALLOC: AtomicUsize = AtomicUsize::new(0);
    pub struct Counting;
    fn bump(n: usize) {
        let now = IN_USE.fetch_add(n, Ordering::Relaxed) + n;
        PEAK.fetch_max(now, Ordering::Relaxed);
        MAX_ALLOC.fetch_max(n, Ordering::Relaxed);
    }
    unsafe impl GlobalAlloc for Counting {
        unsafe fn alloc(&self, l: Layout) -> *mut u8 {
            let p = System.alloc(l);
            if !p.is_null() {
                bump(l.size());
                ALLOCS.fetch_add(1, Ordering::Relaxed);
            }
            p
        }
        unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
            IN_USE.fetch_sub(l.size(), Ordering::Relaxed);
            System.dealloc(p, l)
        }
        unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
            let r = System.realloc(p, l, n);
            if !r.is_null() {
                IN_USE.fetch_sub(l.size(), Ordering::Relaxed);
                bump(n);
                ALLOCS.fetch_add(1, Ordering::Relaxed);
            }
            r
        }
    }
}

#[cfg(not(target_os = "none"))]
#[global_allocator]
static A: heap_stats::Counting = heap_stats::Counting;

#[cfg(not(target_os = "none"))]
#[path = "../../common/host.rs"]
mod host;

#[cfg(not(target_os = "none"))]
fn main() {
    host::run();
}
