//! Host harness: render every representative screen once, write each as PPM, count the pixels
//! that differ from the screen's base colour, probe a few pixels against the theme colour they
//! must show, and report Slint's heap use per screen (counting allocator in main.rs).
#![allow(clippy::needless_range_loop)]

use crate::{fill, heap_stats, probe};
use slint::platform::software_renderer::Rgb565Pixel;
use std::collections::BTreeMap;
use std::sync::atomic::Ordering::Relaxed;

fn to888(p: Rgb565Pixel) -> [u8; 3] {
    let v = p.0;
    let r = ((v >> 11) & 0x1f) << 3 | ((v >> 11) & 0x1f) >> 2;
    let g = ((v >> 5) & 0x3f) << 2 | ((v >> 5) & 0x3f) >> 4;
    let b = (v & 0x1f) << 3 | (v & 0x1f) >> 2;
    [r as u8, g as u8, b as u8]
}

#[allow(dead_code)]
fn rgb888(rgb: u32) -> [u8; 3] {
    [(rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8]
}

/// The colour as the renderer stores it: RGB888 -> RGB565 (truncation) -> RGB888 (bit replication).
fn to565(rgb: u32) -> Rgb565Pixel {
    let (r, g, b) = ((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8);
    Rgb565Pixel(((r >> 3) as u16) << 11 | ((g >> 2) as u16) << 5 | (b >> 3) as u16)
}

fn q(rgb: u32) -> [u8; 3] {
    to888(to565(rgb))
}

/// The message box overlay: black at `overlay` = 0.5 halves every RGB565 channel of the background.
fn dim565(rgb: u32) -> [u8; 3] {
    let v = to565(rgb).0;
    to888(Rgb565Pixel((((v >> 11) & 0x1f) / 2) << 11 | (((v >> 5) & 0x3f) / 2) << 5 | ((v & 0x1f) / 2)))
}

/// The software renderer blends in the target pixel format: compare against the quantised colour.
fn near(a: [u8; 3], b: [u8; 3]) -> bool {
    a.iter().zip(b).all(|(x, y)| x.abs_diff(y) <= 2)
}

/// A pixel probe: (what, x, y, theme colour it must show).
fn probes(s: &fill::Screen) -> Vec<(&'static str, usize, usize, u32)> {
    match s.name {
        "menu" => vec![("network top bar", 240, 2, fill::TOPBAR), ("menu button fill", 40, 115, fill::BUTTON), ("title row background", 6, 35, fill::BACKGROUND)],
        "pin" => vec![("key fill", 20, 240, fill::KEY_BG), ("blank cell", 400, 640, fill::KEY_BG), ("no network bar (background colour)", 240, 2, fill::BACKGROUND)],
        "xpub" => vec![
            ("QR finder pattern centre (dark)", 152, 152, fill::QR_MODULE),
            ("QR quiet zone (card)", 104, 104, fill::QR_CARD),
            ("QR card outside the code (card)", 96, 96, fill::QR_CARD),
            ("switch 1 track, ON (left of the knob)", 375, 512, fill::SUCCESS),
            ("switch 1 knob (right)", 415, 512, fill::TEXT),
            ("switch 2 track, OFF (right of the knob)", 415, 572, fill::BUTTON),
            ("switch 2 knob (left)", 385, 572, fill::TEXT),
        ],
        "progress" => if cfg!(window_has_path) {
            vec![("ring track", 150, 250, fill::BUTTON), ("ring segment", 328, 234, fill::TEXT), ("ring middle", 240, 250, fill::BACKGROUND)]
        } else {
            // without the Path element (the no_std build) nothing is drawn where the spinner would be
            vec![("ring track position: nothing drawn", 150, 250, fill::BACKGROUND), ("ring segment position: nothing drawn", 328, 234, fill::BACKGROUND), ("ring middle", 240, 250, fill::BACKGROUND)]
        },
        "exit_dialog" => vec![("overlay-dimmed background", 240, 100, u32::MAX), ("message box panel", 60, 300, fill::BUTTON), ("dialog button", 60, 445, fill::BUTTON)],
        "mnemonic" => vec![("left of the first word", 240, 100, fill::BACKGROUND), ("below the table", 240, 420, fill::BACKGROUND)],
        _ => vec![],
    }
}

/// The base colour of a screen: the background, halved (in RGB565) where the message box overlays it.
fn base888(s: &fill::Screen) -> [u8; 3] {
    if s.mboxes.is_empty() { q(fill::BACKGROUND) } else { dim565(fill::BACKGROUND) }
}

fn hex(c: [u8; 3]) -> String {
    format!("{:02x}{:02x}{:02x}", c[0], c[1], c[2])
}

pub fn run() {
    let out_dir = std::env::args().nth(1).unwrap_or_else(|| ".".to_string());
    let mut frame = vec![Rgb565Pixel(0); probe::FRAME_PIXELS];
    let frame_bytes = heap_stats::IN_USE.load(Relaxed);
    let ui = probe::init();
    crate::connect_callbacks(&ui.window);
    let live_empty = heap_stats::IN_USE.load(Relaxed) - frame_bytes;
    let screens = fill::screens();
    // the screen data the harness holds (strings, Vecs, the QR image): not Slint's heap
    let harness_data = heap_stats::IN_USE.load(Relaxed) - frame_bytes - live_empty;

    println!("frame: {}x{} pixels, {} bytes RGB565, RepaintBufferType::NewBuffer", probe::WIDTH, probe::HEIGHT, frame.len() * 2);
    println!("screens: {}", screens.iter().map(|s| format!("{} ({} labels, {} buttons, {} switches, {} areas, {} keys, {} qrs, {} arcs, {} mboxes)", s.name, s.labels.len(), s.buttons.len(), s.switches.len(), s.areas.len(), s.keys.len(), s.qrs.len(), s.arcs.len(), s.mboxes.len())).collect::<Vec<_>>().join("; "));
    println!("heap (host, {}-bit pointers, std System allocator counted): empty window live = {live_empty} B; harness screen data = {harness_data} B", core::mem::size_of::<usize>() * 8);

    let mut max_live = 0usize;
    let mut max_peak = 0usize;
    let mut failures = 0usize;
    for (i, s) in screens.iter().enumerate() {
        let peak_before = heap_stats::PEAK.load(Relaxed);
        let allocs_before = heap_stats::ALLOCS.load(Relaxed);
        let live_before = heap_stats::IN_USE.load(Relaxed);
        fill::apply(&ui.window, s);
        let live_filled = heap_stats::IN_USE.load(Relaxed) - frame_bytes - harness_data;
        let (x, y, w, h) = probe::render(&ui, &mut frame);
        let live = heap_stats::IN_USE.load(Relaxed) - frame_bytes - harness_data;
        let peak_delta = heap_stats::PEAK.load(Relaxed) - peak_before;
        let max_alloc = heap_stats::MAX_ALLOC.load(Relaxed);
        let allocs = heap_stats::ALLOCS.load(Relaxed) - allocs_before;
        max_live = max_live.max(live);
        max_peak = max_peak.max(peak_delta);
        let _ = live_before;

        // the base colour of the screen: the background, halved where the message box overlays it
        let base = base888(s);
        let non_base = frame.iter().filter(|p| !near(to888(**p), base)).count();
        let white = frame.iter().filter(|p| p.0 == 0xffff).count();
        let black = frame.iter().filter(|p| p.0 == 0x0000).count();
        let mut hist: BTreeMap<u16, usize> = BTreeMap::new();
        for p in &frame {
            *hist.entry(p.0).or_default() += 1;
        }
        let mut top: Vec<_> = hist.iter().map(|(c, n)| (*c, *n)).collect();
        top.sort_by(|a, b| b.1.cmp(&a.1));
        let top_s: Vec<String> = top.iter().take(5).map(|(c, n)| format!("0x{c:04x}:{n}")).collect();

        let pr = probes(s);
        for (what, px, py, want) in &pr {
            let got = to888(frame[py * probe::WIDTH + px]);
            // u32::MAX stands for "the overlay-dimmed background"
            let expect = if *want == u32::MAX { dim565(fill::BACKGROUND) } else { q(*want) };
            let ok = near(got, expect);
            if !ok {
                failures += 1;
            }
            println!("  probe {:>12} ({px:3},{py:3}) {what:<40} {}  got {} want {}", s.name, if ok { "ok  " } else { "FAIL" }, hex(got), hex(expect));
        }
        // the keys of the PIN keypad: a digit draws its glyph; the delete key's glyph (U+2715) is not
        // in the compiler's embedded character set unless a .slint string literal contains it
        if s.name == "pin" {
            let key_bg = q(fill::KEY_BG);
            let count = |x0: usize, x1: usize, y0: usize, y1: usize| {
                (y0..y1).flat_map(|yy| (x0..x1).map(move |xx| (xx, yy))).filter(|(xx, yy)| !near(to888(frame[yy * probe::WIDTH + xx]), key_bg)).count()
            };
            let digit = count(160, 320, 220, 340);
            let glyph = count(0, 160, 580, 700);
            let blank = count(320, 480, 580, 700);
            println!("  keypad: pixels drawn in the cell of the digit '7' (row 0, col 1) = {digit}; in the cell of the delete key U+2715 (row 3, col 0) = {glyph}; in the blank cell (row 3, col 2) = {blank}");
        }

        let path = format!("{out_dir}/screen_{i}_{}.ppm", s.name);
        let mut ppm = Vec::with_capacity(15 + 3 * frame.len());
        ppm.extend_from_slice(format!("P6\n{} {}\n255\n", probe::WIDTH, probe::HEIGHT).as_bytes());
        for p in &frame {
            ppm.extend_from_slice(&to888(*p));
        }
        std::fs::write(&path, &ppm).expect("write PPM");

        println!(
            "screen {i} {:>12}: repainted x={x} y={y} w={w} h={h}; pixels differing from the base colour {}: {non_base} of {}; pure white {white}, pure black {black}; distinct RGB565 colours {}; top {top_s:?}; heap live after fill = {live_filled} B, after render = {live} B; transient peak above the previous peak = {peak_delta} B; {allocs} allocation calls; largest single allocation so far = {max_alloc} B; wrote {path}",
            s.name,
            hex(base),
            frame.len(),
            hist.len()
        );
    }
    println!("heap (host): max live over the filled screens = {max_live} B; largest transient peak during a screen = {max_peak} B above the peak before it (Slint side: window, item trees and the models of the current screen; the frame buffer and the harness data are subtracted)");
    println!("pixel probes: {} failed", failures);
    assert!(failures == 0, "{failures} pixel probes failed");
}
