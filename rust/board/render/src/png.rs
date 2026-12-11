//! The review pictures the tests write on the host, as PNG files, written by the `png` crate
//! (the same crate as the screenshots of `rust/sim`). The firmware does not build this
//! module: the crate needs `std`.

use alloc::vec::Vec;
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use png::{BitDepth, ColorType, Compression, Encoder, EncodingError};

use crate::canvas::Canvas;

/// The picture as an RGB PNG file.
pub fn encode(canvas: &Canvas<'_, Rgb888>) -> Result<Vec<u8>, EncodingError> {
    let size = canvas.size();
    let mut rgb = Vec::with_capacity(canvas.as_pixels().len() * 3);
    for pixel in canvas.as_pixels() {
        rgb.extend_from_slice(&[pixel.r(), pixel.g(), pixel.b()]);
    }
    png(size.width, size.height, &rgb)
}

/// The pixels as a PNG file: `width * height * 3` bytes, row major, the red, the green and
/// the blue of a pixel. A buffer of another length is an error, not a file.
fn png(width: u32, height: u32, pixels: &[u8]) -> Result<Vec<u8>, EncodingError> {
    let mut out = Vec::new();
    {
        let mut encoder = Encoder::new(&mut out, width, height);
        encoder.set_color(ColorType::Rgb);
        encoder.set_depth(BitDepth::Eight);
        encoder.set_compression(Compression::Fast);
        encoder.write_header()?.write_image_data(pixels)?;
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::vec;

    /// A screen of the shape of the review pictures: a white field, a band at the top, a
    /// margin on the left, and lines of words as dark bars of different lengths.
    fn picture(width: u32, height: u32) -> Vec<u8> {
        let bar = |x: u32, y: u32| {
            if y < 48 || x < 72 || x >= width - 24 || y >= height - 24 {
                return false;
            }
            let line = (y - 48) / 36;
            let word = (x - 72) / 84;
            (y - 48) % 36 < 14 && (x - 72) % 84 < 40 + (word * 37 + line * 11) % 40
        };
        let mut rgb = Vec::with_capacity((width * height * 3) as usize);
        for y in 0..height {
            for x in 0..width {
                let pixel = if y < 40 || x < 60 || bar(x, y) {
                    [0, 0, 0]
                } else {
                    [255u8, 255, 255]
                };
                rgb.extend_from_slice(&pixel);
            }
        }
        rgb
    }

    /// The file the crate writes is the picture it was given, read back by the crate's decoder.
    #[test]
    fn the_file_is_the_picture_it_was_given() {
        let (width, height) = (320, 240);
        let rgb = picture(width, height);
        let file = png(width, height, &rgb).expect("the file");
        let mut reader = png::Decoder::new(std::io::Cursor::new(&file[..]))
            .read_info()
            .expect("the header of the file");
        let info = reader.info();
        assert_eq!((info.width, info.height), (width, height));
        assert_eq!(info.color_type, ColorType::Rgb);
        assert_eq!(info.bit_depth, BitDepth::Eight);
        let mut back = vec![0u8; rgb.len()];
        reader.next_frame(&mut back).expect("the pixels of the file");
        assert_eq!(back, rgb);
    }

    /// The container as the book of the format says it, read here and not by the crate that
    /// wrote it: the signature, `IHDR` with the size, eight bits and the colour type 2, and
    /// `IEND` last with the check sum of its four letters.
    #[test]
    fn the_file_is_a_png_of_eight_bit_rgb() {
        let file = png(2, 1, &[1, 2, 3, 4, 5, 6]).expect("the file");
        assert_eq!(&file[..8], b"\x89PNG\r\n\x1a\n");
        assert_eq!(&file[8..16], &[0, 0, 0, 13, b'I', b'H', b'D', b'R']);
        assert_eq!(&file[16..26], &[0, 0, 0, 2, 0, 0, 0, 1, 8, 2]);
        assert!(file.ends_with(&[
            0, 0, 0, 0, b'I', b'E', b'N', b'D', 0xae, 0x42, 0x60, 0x82
        ]));
    }

    /// A screen is a small fraction of its pixels. The encoder this one replaces stored the
    /// pixels as they were: 1,152,953 bytes for a review picture of the tests, 22,101 bytes
    /// for the smallest of them now.
    #[test]
    fn a_screen_takes_a_fraction_of_its_pixels() {
        let (width, height) = (480, 800);
        let rgb = picture(width, height);
        let file = png(width, height, &rgb).expect("the file");
        assert!(
            file.len() * 20 < rgb.len(),
            "{} bytes for {} bytes of pixels",
            file.len(),
            rgb.len()
        );
    }

    #[test]
    fn a_buffer_that_is_not_the_picture_is_refused() {
        assert!(png(2, 2, &[0; 11]).is_err());
        assert!(png(2, 2, &[0; 12]).is_ok());
        assert!(png(2, 2, &[0; 13]).is_err());
    }
}
