//! The screenshots of the renderer as PNG files, written by the `png` crate: the same crate
//! as the evidence pictures of `rust/board/render`, and the two adapters differ only in what
//! they are given (a Slint frame here, a `Canvas` there). The crate needs `std`: the firmware
//! takes neither.

use png::{BitDepth, ColorType, Compression, Encoder, EncodingError};

/// The pixels of the frame as a PNG file: `width * height * 3` bytes, row major, the red,
/// the green and the blue of a pixel. A buffer of another length is an error, not a file.
pub fn encode(width: u32, height: u32, pixels: &[u8]) -> Result<Vec<u8>, EncodingError> {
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

    /// The file is the frame it was given, read back by the decoder of the crate.
    #[test]
    fn the_file_is_the_frame_it_was_given() {
        let (width, height) = (320, 240);
        let frame: Vec<u8> = (0..width * height * 3).map(|i| (i * 7 % 251) as u8).collect();
        let file = encode(width, height, &frame).expect("the file");
        let mut reader =
            png::Decoder::new(std::io::Cursor::new(&file[..])).read_info().expect("the header");
        let mut back = vec![0u8; frame.len()];
        reader.next_frame(&mut back).expect("the pixels of the file");
        assert_eq!(back, frame);
    }

    #[test]
    fn a_buffer_that_is_not_the_frame_is_refused() {
        assert!(encode(2, 2, &[0; 11]).is_err());
        assert!(encode(2, 2, &[0; 12]).is_ok());
        assert!(encode(2, 2, &[0; 13]).is_err());
    }
}
