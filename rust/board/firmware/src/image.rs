//! The image in the flash, as its own chip tells it from itself.
//!
//! At boot the CRC unit of the chip reads the image it is part of: from the first byte of the
//! flash to the end of the initial values of the data, where the linker puts the end of the
//! image. What comes out is the port's `ImageIdentity`, for `!identity`: a host that computes
//! the same CRC over an image file knows whether the board runs that file, and does not flash
//! it again. The unit is checked first against the software model (`specte_device::identity`),
//! on the example of the reference manual; what a unit that disagrees makes the board say is
//! decided there too (`verdict`, where a test of the host reads the line): that it cannot
//! say which image it runs. No figure of such a unit is published.

use core::ptr::addr_of;
use embassy_stm32::crc::Crc;
use embassy_time::Instant;
use specte_device::identity::{
    image_bytes, verdict, ImageIdentity, ImageSaid, CANNOT_SAY, EXAMPLE,
};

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

/// How many bytes of the flash the image fills: up to the end of the initial values of
/// `.data`, from the marks of the linker. The arithmetic is `image_bytes` of
/// `specte_device::identity`, where it is tested on the host.
fn image_len() -> Result<usize, &'static str> {
    // the addresses of three symbols the linker defines; nothing is read through them
    image_bytes(
        FLASH,
        addr_of!(__sidata) as usize,
        addr_of!(__sdata) as usize,
        addr_of!(__edata) as usize,
        FLASH_BYTES,
    )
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
/// first, and only a unit that agrees reads the whole image. What the board may say of it is
/// `verdict`'s.
pub fn digest(crc: &mut Crc<'_>) -> ImageSaid {
    start_over(crc);
    feed(crc, EXAMPLE);
    // the example is 9 bytes: as every group short of four, it is made up with zero bytes
    let unit_gave = crc.read();
    // the image is read by a unit that agrees with the model alone: what a unit that
    // disagrees would read is no identity, and is not looked for
    if unit_gave != specte_device::identity::crc32_of_flash(EXAMPLE) {
        // no image was read, so nothing is said of how long one took
        return verdict(unit_gave, Err(CANNOT_SAY), 0);
    }
    let began = Instant::now();
    let identity = image_len().map(|bytes| {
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
    // nothing is said of how long an image took when none was read
    let ms = if identity.is_ok() {
        began.elapsed().as_millis()
    } else {
        0
    };
    verdict(unit_gave, identity, ms)
}
