//! The image of a build, as its own chip tells it from its flash.
//!
//! A board that says which image it runs is asked over the console, and what it answers has
//! to come from the image itself, not from a number someone wrote into it: the port digests
//! its own flash at boot ([`ImageIdentity`]). The CRC is the one the STM32F4 computes in
//! hardware, here as software: the model is what the firmware's unit is checked against at
//! boot, and what a host computes from the image file to see that the board runs it.
//!
//! The unit takes a word at a time and reads it from its top byte down (RM0090, "CRC
//! calculation unit": polynomial `0x04C11DB7`, first value `0xFFFFFFFF`, nothing reflected,
//! nothing added at the end). So the firmware hands it every word of the image byte-swapped,
//! and the unit reads the image as the file lays it out: byte after byte from the first
//! address. [`crc32`] is the unit's CRC over bytes in that order, and [`crc32_of_flash`] is
//! what a board says of its image: the same over the image file, a last group short of four
//! bytes made up with zero bytes, as a word handed to the unit has to be whole.
//!
//! The software here is the model the firmware checks its unit against at boot, and what a
//! host computes from an image file to see that the board runs that image.

use alloc::format;

use serde_json::{json, Value as J};

const POLYNOMIAL: u32 = 0x04C1_1DB7;
const FIRST: u32 = 0xFFFF_FFFF;

/// One byte into the CRC.
fn step(crc: u32, byte: u8) -> u32 {
    let mut crc = crc ^ (u32::from(byte) << 24);
    for _ in 0..8 {
        crc = if crc & 0x8000_0000 != 0 {
            (crc << 1) ^ POLYNOMIAL
        } else {
            crc << 1
        };
    }
    crc
}

/// The CRC of the unit over bytes, most significant bit first, as a reference manual gives
/// them.
pub fn crc32(bytes: &[u8]) -> u32 {
    bytes.iter().fold(FIRST, |crc, byte| step(crc, *byte))
}

/// The CRC of a board's image: [`crc32`] over the bytes of the image file in their order,
/// a last group short of four bytes made up with zero bytes.
pub fn crc32_of_flash(bytes: &[u8]) -> u32 {
    let short = bytes.len() % 4;
    let made_up = if short == 0 { 0 } else { 4 - short };
    (0..made_up).fold(crc32(bytes), |crc, _| step(crc, 0))
}

/// What a board says of its own image: how many bytes of the flash it fills, and its CRC.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ImageIdentity {
    /// The bytes of the flash the image fills, from its first byte to the last of the
    /// read-only data and the initial values of the writable data.
    pub bytes: usize,
    /// [`crc32_of_flash`] over them, as the image file holds them.
    pub crc32: u32,
}

impl ImageIdentity {
    /// As an identity line says it. The CRC is eight hex digits, with the `0x`: a number of
    /// the serial line would lose its leading zeroes.
    pub fn json(&self) -> J {
        json!({
            "bytes": self.bytes,
            "crc32": format!("{:#010x}", self.crc32),
        })
    }
}

/// How many bytes of the flash an image fills, from [`ImageIdentity::bytes`]: what lies
/// before the initial values of the writable data in the flash (`load`, where the linker
/// has them), and those values themselves (`end` less `begin`). `Err` when the marks of the
/// linker are outside the flash or say an image of nothing: then no length is published.
pub fn image_bytes(
    flash: usize,
    load: usize,
    begin: usize,
    end: usize,
    flash_bytes: usize,
) -> Result<usize, &'static str> {
    let bytes = load.checked_sub(flash).and_then(|code| {
        end.checked_sub(begin)
            .and_then(|data| code.checked_add(data))
    });
    match bytes {
        Some(bytes) if bytes > 0 && bytes <= flash_bytes => Ok(bytes),
        _ => Err("the linker's marks are outside the flash"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The example of the reference manuals: the unit's CRC of `123456789`, top byte first.
    #[test]
    fn the_crc_is_the_one_of_the_manual() {
        assert_eq!(crc32(b"123456789"), 0x0376_E6E7);
        assert_eq!(crc32(b""), FIRST);
    }

    /// The image is read as the file lays it out, byte after byte: the firmware swaps every
    /// word for the unit, and a last group short of four is made up with zero bytes.
    #[test]
    fn the_image_is_read_as_the_file_lays_it_out() {
        assert_eq!(crc32_of_flash(b"123456789"), crc32(b"123456789\0\0\0"));
        assert_eq!(crc32_of_flash(b"12345678"), crc32(b"12345678"));
        assert_eq!(crc32_of_flash(b"12"), crc32(&[b'1', b'2', 0, 0]));
        assert_eq!(crc32_of_flash(b""), FIRST);
    }

    /// What the identity line says: the length, and the CRC with its leading zeroes.
    #[test]
    fn the_identity_is_said_in_hex() {
        let said = ImageIdentity {
            bytes: 2_082_228,
            crc32: 0x0012_3456,
        }
        .json();
        assert_eq!(said["bytes"], json!(2_082_228));
        assert_eq!(said["crc32"], json!("0x00123456"));
    }

    /// The image is measured from the first byte of the flash to the end of the initial
    /// values of the writable data: what lies before them, and themselves. Marks that do
    /// not lie in the flash, an image of nothing, and a sum that would run past the widest
    /// number are refused, not published.
    #[test]
    fn the_image_ends_where_the_initial_values_do() {
        const FLASH: usize = 0x0800_0000;
        const RAM: usize = 0x2000_0000;
        const FLASH_BYTES: usize = 2 * 1024 * 1024;
        let bytes = |load: usize, begin: usize, end: usize| {
            image_bytes(FLASH, load, begin, end, FLASH_BYTES)
        };
        assert_eq!(bytes(FLASH + 700_000, RAM, RAM + 84), Ok(700_084));
        assert_eq!(bytes(FLASH + 700_000, RAM, RAM), Ok(700_000));
        assert_eq!(
            bytes(FLASH + FLASH_BYTES - 84, RAM, RAM + 84),
            Ok(FLASH_BYTES)
        );
        let outside = Err("the linker's marks are outside the flash");
        assert_eq!(bytes(FLASH, RAM, RAM), outside);
        assert_eq!(bytes(FLASH - 1, RAM, RAM + 84), outside);
        assert_eq!(bytes(FLASH + FLASH_BYTES, RAM, RAM + 1), outside);
        assert_eq!(bytes(FLASH + 700_000, RAM + 84, RAM), outside);
        assert_eq!(
            image_bytes(0, usize::MAX, 0, usize::MAX, usize::MAX),
            outside
        );
    }
}
