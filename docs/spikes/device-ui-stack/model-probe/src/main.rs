//! Links the real `specte-model` crate, built without `std`, into a firmware image for the
//! board target (the linker script and the release profile of this folder). At reset it would
//! parse the embedded spec, replay two committed stories, encode one QR code, and then show a
//! checksum forever. A size and link probe: nothing here ran on a board.
//!
//! The host build of this probe is `src/bin/host_replay.rs`.
#![cfg_attr(target_os = "none", no_std)]
#![cfg_attr(target_os = "none", no_main)]

#[cfg(target_os = "none")]
extern crate alloc;

mod replay;

#[cfg(target_os = "none")]
#[path = "../../common/mcu.rs"]
mod mcu;

/// Observable from a debugger, and what keeps the model's work in the image under LTO.
#[cfg(target_os = "none")]
#[no_mangle]
pub static mut MODEL_PROBE: u64 = 0;

/// MCU entry: after the reset handler of `mcu` has set up .data and .bss.
#[cfg(target_os = "none")]
fn app_main() -> ! {
    // Two stories, so three parsed specs: one per model and one to read the stories (every
    // model owns its parsed spec, about 450 KB of JSON before parsing), and the allocator of
    // this probe never frees.
    let tally = replay::replay(Some(2));
    // the encoder is not reached by a story: link it with a payload of the length of an xpub
    let code = specte_model::qr::encode("xpub6BosfCnifzxcFwrSzQiqu2DBVTshkCBac0oYoQP7rg4afejBjLF8DeUCBKnhs8qcHDKvFtXxXqgC8PoZoqlg4ZV0Uj");
    let dark: usize = code.iter().map(|row| row.iter().filter(|b| **b).count()).sum();
    let mut checksum: u64 = (tally.stories as u64) << 48 | (tally.steps as u64) << 32 | (tally.failures.len() as u64) << 24 | (code.len() as u64) << 12 | dark as u64;
    for f in &tally.failures {
        checksum = checksum.wrapping_mul(31).wrapping_add(f.len() as u64);
    }
    loop {
        // SAFETY: single-threaded; nothing else writes MODEL_PROBE.
        unsafe {
            core::ptr::write_volatile(core::ptr::addr_of_mut!(MODEL_PROBE), checksum ^ (mcu::heap_used() as u64));
        }
        core::hint::spin_loop();
    }
}

#[cfg(not(target_os = "none"))]
fn main() {
    eprintln!("a probe for thumbv7em-none-eabihf; on the host run `cargo run -p model-probe --bin host_replay`");
}
