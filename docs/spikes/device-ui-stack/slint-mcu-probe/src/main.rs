//! specte-rs device spike: Slint 1.15.1 no_std probe.
//!
//! One crate, two builds of the *same* Slint features and the *same* `probe::render_one_frame`:
//!  - `--target thumbv7em-none-eabihf` (Cortex-M4F, STM32F469I-DISCO memory map): `#![no_std]`,
//!    a 1 MiB bump allocator and a full-frame RGB565 buffer in SDRAM, a bare-metal reset
//!    vector, one render, then spin forever.
//!  - host (aarch64 Linux): `std` is available for the harness around the render; the frame
//!    is written to a PPM file and its pixels are counted so the result can be inspected.
#![cfg_attr(target_os = "none", no_std)]
#![cfg_attr(target_os = "none", no_main)]

extern crate alloc;

mod probe;

#[cfg(target_os = "none")]
mod mcu;

/// Host-only counting allocator (the MCU build uses the bump allocator in `mcu`).
#[cfg(not(target_os = "none"))]
mod heap_stats {
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicUsize, Ordering};
    pub static IN_USE: AtomicUsize = AtomicUsize::new(0);
    pub static PEAK: AtomicUsize = AtomicUsize::new(0);
    pub static ALLOCS: AtomicUsize = AtomicUsize::new(0);
    pub struct Counting;
    fn bump(n: usize) {
        let now = IN_USE.fetch_add(n, Ordering::Relaxed) + n;
        PEAK.fetch_max(now, Ordering::Relaxed);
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

/// MCU super loop: render the same frame forever into a buffer that would be the panel's
/// frame buffer (RGB565, 480x800 = 768,000 bytes, placed in SDRAM by the linker script).
#[cfg(target_os = "none")]
fn app_main() -> ! {
    use slint::platform::software_renderer::Rgb565Pixel;

    #[link_section = ".sdram"]
    static mut FRAME: [Rgb565Pixel; probe::FRAME_PIXELS] = [Rgb565Pixel(0); probe::FRAME_PIXELS];

    /// Keeps the render result observable so the optimiser cannot drop the work.
    #[no_mangle]
    pub static mut REPAINTED_PIXELS: u64 = 0;

    loop {
        // SAFETY: single-threaded super loop; nothing else touches FRAME.
        let frame = unsafe {
            core::slice::from_raw_parts_mut(
                core::ptr::addr_of_mut!(FRAME).cast::<Rgb565Pixel>(),
                probe::FRAME_PIXELS,
            )
        };
        let (_x, _y, w, h) = probe::render_one_frame(frame);
        // Volatile read of every pixel: keeps the whole rendering live under LTO and gives a
        // value a debugger could inspect on a real board (sum of all RGB565 pixels).
        let mut checksum: u64 = 0;
        for p in frame.iter() {
            // SAFETY: as above.
            checksum = checksum.wrapping_add(u64::from(unsafe { core::ptr::read_volatile(&p.0) }));
        }
        // SAFETY: as above.
        unsafe { core::ptr::write_volatile(core::ptr::addr_of_mut!(REPAINTED_PIXELS), checksum ^ (u64::from(w) << 32) ^ u64::from(h)) };
        core::hint::spin_loop();
    }
}

/// Host harness: render one frame, write it as PPM, count non-background pixels.
#[cfg(not(target_os = "none"))]
fn main() {
    use slint::platform::software_renderer::Rgb565Pixel;
    use std::collections::BTreeMap;
    use std::sync::atomic::Ordering::Relaxed;

    let mut frame = vec![Rgb565Pixel(0); probe::FRAME_PIXELS];
    let (x, y, w, h) = probe::render_one_frame(&mut frame);
    let live_after_frame = heap_stats::IN_USE.load(Relaxed);
    let peak = heap_stats::PEAK.load(Relaxed);
    let allocs = heap_stats::ALLOCS.load(Relaxed);

    // Colour histogram (RGB565 values). The Window background is #000000 -> 0x0000.
    let mut hist: BTreeMap<u16, usize> = BTreeMap::new();
    for p in &frame {
        *hist.entry(p.0).or_default() += 1;
    }
    let background = 0u16;
    let non_background = frame.len() - hist.get(&background).copied().unwrap_or(0);

    // PPM (P6, binary RGB888): 565 -> 888 with bit replication.
    let out = std::env::args().nth(1).unwrap_or_else(|| "probe_frame.ppm".to_string());
    let mut ppm = Vec::with_capacity(15 + 3 * frame.len());
    ppm.extend_from_slice(format!("P6\n{} {}\n255\n", probe::WIDTH, probe::HEIGHT).as_bytes());
    for p in &frame {
        let v = p.0;
        let r = ((v >> 11) & 0x1f) << 3 | ((v >> 11) & 0x1f) >> 2;
        let g = ((v >> 5) & 0x3f) << 2 | ((v >> 5) & 0x3f) >> 4;
        let b = (v & 0x1f) << 3 | (v & 0x1f) >> 2;
        ppm.extend_from_slice(&[r as u8, g as u8, b as u8]);
    }
    std::fs::write(&out, &ppm).expect("write PPM");

    println!("frame: {}x{} pixels, {} bytes RGB565", probe::WIDTH, probe::HEIGHT, frame.len() * 2);
    println!("renderer reported repainted bounding box: x={x} y={y} w={w} h={h} ({} px)", u64::from(w) * u64::from(h));
    println!("distinct RGB565 colours: {}", hist.len());
    println!("non-background pixels (RGB565 != 0x0000): {non_background} of {}", frame.len());
    println!("top colours (rgb565, approx rgb888, count):");
    let mut top: Vec<_> = hist.iter().map(|(c, n)| (*c, *n)).collect();
    top.sort_by(|a, b| b.1.cmp(&a.1));
    for (c, n) in top.iter().take(8) {
        let r = ((c >> 11) & 0x1f) << 3 | ((c >> 11) & 0x1f) >> 2;
        let g = ((c >> 5) & 0x3f) << 2 | ((c >> 5) & 0x3f) >> 4;
        let b = (c & 0x1f) << 3 | (c & 0x1f) >> 2;
        println!("  0x{c:04x}  #{r:02x}{g:02x}{b:02x}  {n}");
    }
    let white = frame.iter().filter(|p| p.0 == 0xffff).count();
    println!("pure white pixels (text colour #ffffff, 0xffff): {white}");
    println!(
        "heap (host, {}-bit pointers, std System allocator counted): live after one frame = {live_after_frame} B, peak = {peak} B, allocation calls = {allocs}",
        core::mem::size_of::<usize>() * 8
    );
    println!("wrote {out}");
    assert!(non_background > 0, "frame is entirely background: nothing was drawn");
    assert!(w > 0 && h > 0, "renderer repainted an empty region");
}
