//! The image in the flash, as its own chip tells it from itself.
//!
//! At boot the CRC unit of the chip reads the image it is part of: from the first byte of the
//! flash to the end of the initial values of the data, where the linker puts the end of the
//! image. What comes out is the port's `ImageIdentity`, for `!identity`: a host that computes
//! the same CRC over an image file knows whether the board runs that file, and does not flash
//! it again. The unit is checked first against the software model (`specte_device::identity`),
//! on the example of the reference manual: a unit that disagrees makes the identity say so.

use core::ptr::addr_of;
use embassy_stm32::crc::Crc;
use embassy_time::Instant;
use specte_device::identity::{crc32_of_flash, ImageIdentity};

/// Where the flash is, and so where the image begins.
const FLASH: usize = 0x0800_0000;
/// How much flash the chip has.
const FLASH_BYTES: usize = 2 * 1024 * 1024;
extern "C" {
    // the linker's marks: where the initial values of `.data` are loaded from, and where
    // `.data` begins and ends in memory
    static __sidata: u8;
    static __sdata: u8;
    static __edata: u8;
}

/// What the boot found out about the image.
#[derive(Clone, Debug)]
pub struct Digest {
    /// The image's length and CRC, or why the unit could not read it.
    pub identity: Result<ImageIdentity, &'static str>,
    /// How long the unit took over the image, in milliseconds.
    pub ms: u64,
    /// Whether the unit agrees with the software model on the example of the manual.
    pub unit_agrees: bool,
}

impl Digest {
    /// As an identity line says it.
    pub fn json(&self) -> serde_json::Value {
        use serde_json::json;
        json!({
            "image": match &self.identity {
                Ok(identity) => identity.json(),
                Err(why) => json!({ "error": why }),
            },
            "image_unit": if self.unit_agrees { "PASS" } else { "FAIL" },
            "image_ms": self.ms,
        })
    }
}

/// How many bytes of the flash the image fills: up to the end of the initial values of
/// `.data`. `Err` when the linker's marks are outside the flash.
fn image_bytes() -> Result<usize, &'static str> {
    // the addresses of three symbols the linker defines; nothing is read through them
    let (load, begin, end) = (
        addr_of!(__sidata) as usize,
        addr_of!(__sdata) as usize,
        addr_of!(__edata) as usize,
    );
    let bytes = load
        .checked_sub(FLASH)
        .and_then(|code| end.checked_sub(begin).map(|data| code + data));
    match bytes {
        Some(bytes) if bytes > 0 && bytes <= FLASH_BYTES => Ok(bytes),
        _ => Err("the linker's marks are outside the flash"),
    }
}

/// Hand the unit bytes as the image lies in memory: a word at a time, each byte-swapped so
/// the unit reads it from its first byte. A last group short of four is made up with zero
/// bytes, as the software model makes it up.
fn feed(crc: &mut Crc<'_>, bytes: &[u8]) {
    let (whole, tail) = bytes.as_chunks::<4>();
    for group in whole {
        crc.feed_word(u32::from_le_bytes(*group).swap_bytes());
    }
    if !tail.is_empty() {
        let mut made_up = [0u8; 4];
        made_up[..tail.len()].copy_from_slice(tail);
        crc.feed_word(u32::from_le_bytes(made_up).swap_bytes());
    }
}

/// Start the unit over, and wait until it has. A word written to `DR` in the first cycle or two
/// after the write that resets the unit is lost by it, at most phases of the clock of the bus,
/// and a read of the unit in that time does not help. The barrier waits for the write without
/// touching the unit (the experiment of 2026-12-09, in the evidence of report 5).
fn start_over(crc: &mut Crc<'_>) {
    crc.reset();
    cortex_m::asm::dsb();
}

/// The image, read with the chip's CRC unit: the unit is checked against the software model
/// first, then it reads the whole image.
pub fn digest(crc: &mut Crc<'_>) -> Digest {
    let example = b"123456789";
    start_over(crc);
    feed(crc, example);
    // the example is 9 bytes: as every group short of four, it is made up with zero bytes
    let unit_agrees = crc.read() == crc32_of_flash(example);

    let began = Instant::now();
    let identity = image_bytes().map(|bytes| {
        // SAFETY: the flash is memory-mapped at `FLASH`, read-only, and holds the running
        // image: the range was just shown to lie inside it.
        let image = unsafe { core::slice::from_raw_parts(FLASH as *const u8, bytes) };
        start_over(crc);
        feed(crc, image);
        ImageIdentity {
            bytes,
            crc32: crc.read(),
        }
    });
    Digest {
        identity,
        ms: began.elapsed().as_millis(),
        unit_agrees,
    }
}
