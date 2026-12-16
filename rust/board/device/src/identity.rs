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
//! host computes from an image file to see that the board runs that image. What the board
//! may then say of its image is decided here too ([`verdict`]): a unit that disagrees with
//! the model makes the board say that it cannot say which image it runs, and no figure of
//! it is published (`INV.identity-refused-when-the-unit-disagrees`).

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

/// The example of the reference manual, on which the unit is checked against this model at
/// boot, as a word made up with zero bytes is handed to it.
pub const EXAMPLE: &[u8] = b"123456789";

/// What the board says when its CRC unit disagrees with the software model: it cannot say
/// which image it runs.
pub const CANNOT_SAY: &str =
    "the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs";

/// The bytes of the boot line of the image: `image: ` and the image as [`ImageSaid::json`]
/// says it, at its longest, which is what a unit that disagrees says. The console of the
/// firmware leaves out a piece that does not fit its line whole, and keeps 160 bytes: the
/// line of a unit that disagrees is longer, so it is built by [`ImageSaid::boot_line`], in
/// a buffer of this many bytes.
pub const LINE_BYTES: usize = 192;

/// What the boot found out about the image, as the identity line says it. It is made by
/// [`verdict`] alone, and nothing in it is public: a figure is published by the line only
/// as the verdict of a unit that agrees.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ImageSaid {
    /// The image's length and CRC, when the board can say which image it runs.
    identity: Option<ImageIdentity>,
    /// Why the board cannot say which image it runs.
    error: Option<&'static str>,
    /// Whether the unit agrees with the software model on the example of the manual.
    unit_agrees: bool,
    /// How long the unit took over the image, in milliseconds: nothing when no image was read.
    ms: u64,
}

impl ImageSaid {
    /// As an identity line says it. `image` is the identity, or an error: a board that
    /// cannot say which image it runs publishes no figure, so that no host takes one for an
    /// identity. The figure is taken for an identity only of a unit that agrees, whatever
    /// else this holds.
    pub fn json(&self) -> J {
        let image = match (self.unit_agrees, self.identity) {
            (true, Some(identity)) => identity.json(),
            _ => json!({ "error": self.error.unwrap_or(CANNOT_SAY) }),
        };
        json!({
            "image": image,
            "image_unit": if self.unit_agrees { "PASS" } else { "FAIL" },
            "image_ms": self.ms,
        })
    }

    /// The line of the boot report: `image: ` and the image as the identity line says it,
    /// built whole in a buffer of [`LINE_BYTES`] bytes. [`LineBuf::is_truncated`] says
    /// whether it did not fit; the longest line does, and a test holds it so.
    pub fn boot_line(&self) -> crate::lines::LineBuf<LINE_BYTES> {
        use core::fmt::Write as _;
        let mut line = crate::lines::LineBuf::<LINE_BYTES>::new();
        let _ = write!(line, "image: {}", self.json());
        line
    }
}

/// The verdict of the boot on its image: what the board may say. The unit is checked first,
/// on [`EXAMPLE`]: `unit_gave` is what it answered, and it agrees only when that is the CRC
/// of the model. A unit that disagrees makes the board say that it cannot say which image it
/// runs ([`CANNOT_SAY`]), whatever reading came after: the figure of a unit that disagrees
/// is no identity, and is not published beside `image_unit: FAIL`.
pub fn verdict(
    unit_gave: u32,
    identity: Result<ImageIdentity, &'static str>,
    ms: u64,
) -> ImageSaid {
    let unit_agrees = unit_gave == crc32_of_flash(EXAMPLE);
    match (unit_agrees, identity) {
        (false, _) => ImageSaid {
            identity: None,
            error: Some(CANNOT_SAY),
            unit_agrees: false,
            ms,
        },
        (true, Ok(identity)) => ImageSaid {
            identity: Some(identity),
            error: None,
            unit_agrees: true,
            ms,
        },
        (true, Err(why)) => ImageSaid {
            identity: None,
            error: Some(why),
            unit_agrees: true,
            ms,
        },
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
    /// A figure, as a unit gives one.
    fn figure() -> ImageIdentity {
        ImageIdentity {
            bytes: 700_084,
            crc32: 0x1234_5678,
        }
    }

    /// What a unit that agrees with the model gives for the example.
    fn agreed() -> u32 {
        crc32_of_flash(EXAMPLE)
    }

    /// A unit that disagrees with the model makes the board say that it cannot say which
    /// image it runs: its figure is published as no identity.
    #[test]
    fn a_unit_that_disagrees_with_the_model_is_no_identity() {
        let said = verdict(0xdead_beef, Ok(figure()), 7);
        assert!(!said.unit_agrees);
        let line = said.json();
        assert_eq!(line["image_unit"], json!("FAIL"));
        assert_eq!(line["image"]["error"], json!(CANNOT_SAY));
        assert_eq!(line["image_ms"], json!(7));
        // and nowhere in the line, as it goes on the wire, a figure
        let wire = alloc::string::ToString::to_string(&line);
        assert!(!wire.contains("crc32"), "{wire}");
        assert!(!wire.contains("700084"), "{wire}");
        assert!(!wire.contains("12345678"), "{wire}");
    }

    /// A figure published beside the refusal of the unit is no identity of anything, so
    /// the line does not trust what it is handed: it gives a figure only of a unit that
    /// agrees. `verdict` makes no such thing; this is made by hand, as a change could.
    #[test]
    fn the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds() {
        let said = ImageSaid {
            identity: Some(figure()),
            error: None,
            unit_agrees: false,
            ms: 0,
        };
        let line = said.json();
        assert_eq!(line["image_unit"], json!("FAIL"));
        assert_eq!(line["image"]["error"], json!(CANNOT_SAY));
        assert_eq!(line["image"]["crc32"], json!(null));
        let said = ImageSaid {
            identity: None,
            error: None,
            unit_agrees: true,
            ms: 0,
        };
        assert!(said.json()["image"].get("crc32").is_none());
    }

    /// The boot line of the image fits the buffer it is built in, at its longest: a unit
    /// that disagrees, and the longest count of milliseconds. A line that did not fit whole
    /// would go out without its figure or without its reason. And the line is the identity
    /// line's image, whole: not a piece of it.
    #[test]
    fn the_boot_line_of_the_image_fits_whole_whatever_the_unit_said() {
        let said = [
            verdict(0, Ok(figure()), u64::MAX),
            verdict(0, Err("the linker's marks are outside the flash"), u64::MAX),
            verdict(agreed(), Ok(figure()), u64::MAX),
            verdict(
                agreed(),
                Err("the linker's marks are outside the flash"),
                u64::MAX,
            ),
        ];
        for said in &said {
            let line = said.boot_line();
            let whole = format!("image: {}", said.json());
            assert!(!line.is_truncated(), "the line does not fit: {whole}");
            assert_eq!(line.as_str(), whole);
        }
        let longest = format!("image: {}", said[0].json());
        assert!(longest.contains(CANNOT_SAY));
        assert!(
            longest.len() > 160,
            "the line a console of 160 bytes cuts: {longest}"
        );
    }

    /// A unit that agrees, and an image read: the figure is the identity.
    #[test]
    fn a_unit_that_agrees_with_the_model_says_its_image() {
        let line = verdict(agreed(), Ok(figure()), 9).json();
        assert_eq!(line["image"], figure().json());
        assert_eq!(line["image_unit"], json!("PASS"));
        assert_eq!(line["image_ms"], json!(9));
        assert_eq!(line["image"]["error"], json!(null));
    }

    /// A unit that agrees and a flash it cannot measure: an error, and no figure.
    #[test]
    fn a_unit_that_agrees_and_a_flash_it_cannot_measure_is_an_error_not_a_figure() {
        let line = verdict(agreed(), Err("the linker's marks are outside the flash"), 0).json();
        assert_eq!(
            line["image"],
            json!({ "error": "the linker's marks are outside the flash" })
        );
        assert_eq!(line["image_unit"], json!("PASS"));
    }

    /// The unit is checked against the example as the firmware hands it to the unit, made
    /// up with zero bytes: no other figure of its own passes it.
    #[test]
    fn only_the_crc_of_the_example_as_the_unit_reads_it_passes() {
        assert!(!verdict(0x0376_e6e7, Ok(figure()), 0).unit_agrees);
        assert!(!verdict(agreed() ^ 1, Ok(figure()), 0).unit_agrees);
        assert!(verdict(agreed(), Ok(figure()), 0).unit_agrees);
    }
}
