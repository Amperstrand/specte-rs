//! The framebuffer of the panel as the legacy trace console's `!fb` sends it.
//!
//! The dump of either firmware is meant to be decoded by one code, so this is that wire
//! format and nothing else: a header with the geometry as the display controller has it, the
//! pixels run-length coded and in base64 parts numbered from 1, then the acknowledgement with
//! the count of parts. A record is never cut: a part holds whole records and takes one more
//! when it is full. `tools/fb.py` decodes it with a decoder of its own.
//!
//! Nothing here knows hardware. The board is asked for the pixels and the geometry
//! (`session::Board::framebuffer`); this module checks the one against the other and writes.
//! Whether the pixels lie where they may be read, inside the SDRAM, is decided here too, on
//! the geometry alone ([`inside`], [`read`]): the firmware gives the slice, and gives it only
//! to a range that was shown to lie inside (`INV.framebuffer-inside-sdram`).

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::ops::Range;

use serde_json::{json, Value as J};

/// A pixel of ARGB8888 as memory holds it: four bytes, B, G, R, A.
pub const BYTES_PER_PIXEL: usize = 4;

/// How many bytes of records go into one part. A part is a line of the console; at this size
/// it is 851 bytes at most.
pub const PART_BYTES: usize = 600;

/// The framebuffer as the display controller scans it out.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Geometry {
    /// Where the pixels are.
    pub base: u32,
    /// The width of the layer's window, in pixels.
    pub width: u32,
    /// How many lines the layer shows.
    pub lines: u32,
    /// The bytes from the start of a line to the start of the next.
    pub pitch: u32,
    /// The controller's code for the pixel format; 0 is ARGB8888.
    pub pixel_format: u32,
    /// The colour the controller shows where no layer covers.
    pub background: u32,
}

/// The pixels behind a geometry: `pitch * lines` bytes, rows top to bottom.
pub struct Frame<'a> {
    pub geometry: Geometry,
    pub pixels: &'a [u8],
}

/// What the acknowledgement of a dump says about it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Tally {
    pub parts: u32,
    pub runs: u32,
    /// The bytes of the records, before base64.
    pub bytes: u32,
    pub part_bytes: u32,
}

/// The header line: the geometry as it was read.
pub fn header(g: &Geometry) -> J {
    json!({
        "event": "fb",
        "base": format!("{:#x}", g.base),
        "bg": format!("{:#x}", g.background),
        "lines": g.lines,
        "pf": g.pixel_format,
        "pixels": g.width * g.lines,
        "w": g.width,
        "pitch": g.pitch,
        "fmt": "rle",
        "bpp": BYTES_PER_PIXEL,
    })
}

/// Say what is wrong with a framebuffer and its geometry, in words; `Ok` when it can be read.
pub fn check(pixels: &[u8], g: &Geometry) -> Result<(), String> {
    if g.pixel_format != 0 {
        return Err(format!(
            "pixel format {}: only ARGB8888 can be read",
            g.pixel_format
        ));
    }
    if !g.pitch.is_multiple_of(4) {
        return Err(format!("pitch {}: not a multiple of 4", g.pitch));
    }
    if u64::from(g.width) * 4 > u64::from(g.pitch) {
        return Err(format!(
            "width {} does not fit the pitch {}",
            g.width, g.pitch
        ));
    }
    // counted wider than a pointer: nothing wraps, whatever the registers say
    let needed = u128::from(g.pitch) * u128::from(g.lines);
    if u128::from(pixels.len() as u64) < needed {
        return Err(format!(
            "{} bytes of framebuffer; the geometry needs {needed}",
            pixels.len()
        ));
    }
    Ok(())
}

/// How many bytes the framebuffer covers, `pitch * lines`, counted wider than a pointer.
fn covers(g: &Geometry) -> usize {
    (u128::from(g.pitch) * u128::from(g.lines)) as usize
}

/// The bytes the framebuffer covers, when they lie inside the SDRAM: every byte from `base`
/// to the end of the last line is inside `sdram`, or nothing may be read (`Ok` says how many
/// bytes there are to read). Counted as [`covers`] is, so that an address from the register
/// that would wrap around, or a length that runs past the end, is a range outside: never one
/// that passes for inside.
pub fn inside(g: &Geometry, sdram: Range<usize>) -> Result<usize, String> {
    let bytes = u128::from(g.pitch) * u128::from(g.lines);
    let base = u128::from(g.base);
    if base >= sdram.start as u128 && base + bytes <= sdram.end as u128 {
        Ok(bytes as usize)
    } else {
        Err(format!(
            "a framebuffer of {bytes} bytes at {:#010x} is not inside the SDRAM",
            g.base
        ))
    }
}

/// The framebuffer behind a geometry, read through `from_raw` once it was shown to lie
/// inside the SDRAM, and not at all when it does not: `from_raw` is given the base and the
/// count of bytes, and makes the slice. Nothing outside the SDRAM is ever read.
pub fn read<'a>(
    g: &Geometry,
    sdram: Range<usize>,
    from_raw: &dyn Fn(usize, usize) -> &'a [u8],
) -> Result<Frame<'a>, String> {
    let bytes = inside(g, sdram)?;
    Ok(Frame {
        geometry: *g,
        pixels: from_raw(g.base as usize, bytes),
    })
}

/// The lines of a dump without its acknowledgement: the header, then the parts from 1.
pub fn dump(frame: &Frame<'_>) -> Result<(Vec<String>, Tally), String> {
    dump_in(frame, PART_BYTES)
}

fn dump_in(frame: &Frame<'_>, part_bytes: usize) -> Result<(Vec<String>, Tally), String> {
    check(frame.pixels, &frame.geometry)?;
    // exact here: `check` saw that the pixels count more than the frame covers
    let needed = covers(&frame.geometry);
    let pixels = &frame.pixels[..needed];
    let mut lines = Vec::from([header(&frame.geometry).to_string()]);
    let mut part: Vec<u8> = Vec::with_capacity(part_bytes + 7);
    let mut parts = 0u32;
    let (runs, bytes) = records(pixels, |record| {
        if !part.is_empty() && part.len() + record.len() > part_bytes {
            parts += 1;
            lines.push(part_line(parts, &part));
            part.clear();
        }
        part.extend_from_slice(record);
    });
    if !part.is_empty() {
        parts += 1;
        lines.push(part_line(parts, &part));
    }
    Ok((
        lines,
        Tally {
            parts,
            runs,
            bytes,
            part_bytes: part_bytes as u32,
        },
    ))
}

fn part_line(number: u32, records: &[u8]) -> String {
    json!({"event": "fb", "part": number, "data": base64(records)}).to_string()
}

/// The pixels as records, each passed to `emit`: the length of a run of equal pixels (1 to
/// 254, or 255 followed by the length less one as two bytes little-endian, for 255 to 65536),
/// then the four bytes of the pixel. A run may cross the end of a row. Says how many runs
/// there were and how many bytes they took.
fn records(pixels: &[u8], mut emit: impl FnMut(&[u8])) -> (u32, u32) {
    let mut runs = 0u32;
    let mut bytes = 0u32;
    let mut record = [0u8; 7];
    let mut at = 0;
    while at < pixels.len() {
        let pixel = &pixels[at..at + BYTES_PER_PIXEL];
        let mut end = at + BYTES_PER_PIXEL;
        while end < pixels.len() && pixels[end..end + BYTES_PER_PIXEL] == *pixel {
            end += BYTES_PER_PIXEL;
        }
        let length = ((end - at) / BYTES_PER_PIXEL).min(65_536);
        end = at + length * BYTES_PER_PIXEL;
        record[1..5].copy_from_slice(pixel);
        let sized = if length <= 254 {
            record[0] = length as u8;
            &record[..5]
        } else {
            record[0] = 255;
            let less = (length - 1) as u16;
            record[1] = less as u8;
            record[2] = (less >> 8) as u8;
            record[3..7].copy_from_slice(pixel);
            &record[..7]
        };
        emit(sized);
        runs += 1;
        bytes += sized.len() as u32;
        at = end;
    }
    (runs, bytes)
}

/// Standard base64 with padding, as `base64.b64decode` reads it.
fn base64(data: &[u8]) -> String {
    const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for group in data.chunks(3) {
        let n = (u32::from(group[0]) << 16)
            | (u32::from(*group.get(1).unwrap_or(&0)) << 8)
            | u32::from(*group.get(2).unwrap_or(&0));
        let letter = |shift: u32| ALPHABET[(n >> shift) as usize & 63] as char;
        out.push(letter(18));
        out.push(letter(12));
        out.push(if group.len() > 1 { letter(6) } else { '=' });
        out.push(if group.len() > 2 { letter(0) } else { '=' });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The decoder's side of the format, as `decode_frame` reads it.
    fn decode(lines: &[String]) -> (J, Vec<u8>, u32) {
        let mut header = None;
        let mut records: Vec<u8> = Vec::new();
        let mut parts = 0;
        for line in lines {
            let ev: J = serde_json::from_str(line).unwrap();
            assert_eq!(ev["event"], "fb");
            match ev.get("part") {
                None => header = Some(ev),
                Some(number) => {
                    parts += 1;
                    assert_eq!(
                        number.as_u64(),
                        Some(u64::from(parts)),
                        "parts count from 1"
                    );
                    let text = ev["data"].as_str().unwrap();
                    assert!(text.len().is_multiple_of(4), "padded base64");
                    records.extend(unbase64(text));
                }
            }
        }
        (header.unwrap(), records, parts)
    }

    fn unbase64(text: &str) -> Vec<u8> {
        let value = |c: char| match c {
            'A'..='Z' => c as u8 - b'A',
            'a'..='z' => c as u8 - b'a' + 26,
            '0'..='9' => c as u8 - b'0' + 52,
            '+' => 62,
            '/' => 63,
            '=' => 0,
            _ => panic!("not base64: {c:?}"),
        };
        let mut out = Vec::new();
        for group in text.as_bytes().chunks(4) {
            let n = (u32::from(value(group[0] as char)) << 18)
                | (u32::from(value(group[1] as char)) << 12)
                | (u32::from(value(group[2] as char)) << 6)
                | u32::from(value(group[3] as char));
            out.push((n >> 16) as u8);
            if group[2] != b'=' {
                out.push((n >> 8) as u8);
            }
            if group[3] != b'=' {
                out.push(n as u8);
            }
        }
        out
    }

    /// Expand the records the way `decode_frame` does.
    fn expand(records: &[u8], bpp: usize) -> Vec<u8> {
        let mut out = Vec::new();
        let mut i = 0;
        while i < records.len() {
            let mut n = usize::from(records[i]);
            i += 1;
            if n == 255 {
                n = 1 + usize::from(records[i]) + (usize::from(records[i + 1]) << 8);
                i += 2;
            }
            assert!(n > 0);
            let end = i + bpp;
            out.extend(records[i..end].repeat(n));
            i = end;
        }
        out
    }

    fn geometry(width: u32, lines: u32, pitch: u32) -> Geometry {
        Geometry {
            base: 0xc000_0000,
            width,
            lines,
            pitch,
            pixel_format: 0,
            background: 0,
        }
    }

    fn frame(pixels: &[u8]) -> Frame<'_> {
        Frame {
            geometry: geometry(3, 2, 12),
            pixels,
        }
    }

    fn pixel(b: u8, g: u8, r: u8) -> [u8; 4] {
        [b, g, r, 255]
    }

    #[test]
    fn base64_is_the_standard_one_at_every_length() {
        let bytes: Vec<u8> = (0..=200).collect();
        for n in 0..=bytes.len() {
            let text = base64(&bytes[..n]);
            assert_eq!(text.len(), n.div_ceil(3) * 4);
            assert_eq!(unbase64(&text), bytes[..n]);
        }
        assert_eq!(base64(&[0xfb, 0xff]), "+/8=");
        assert_eq!(base64(&[]), "");
    }

    #[test]
    fn the_lines_are_a_header_then_parts_from_1_and_the_pixels_come_back() {
        let mut pixels = Vec::new();
        for pixel in [
            pixel(1, 2, 3),
            pixel(1, 2, 3),
            pixel(9, 8, 7),
            pixel(0, 0, 0),
            [0xff; 4],
            [0xff; 4],
        ] {
            pixels.extend_from_slice(&pixel);
        }
        let (lines, tally) = dump(&frame(&pixels)).unwrap();
        assert_eq!(lines.len(), 2, "a header and one part");
        assert_eq!(
            tally,
            Tally {
                parts: 1,
                runs: 4,
                bytes: 20,
                part_bytes: 600
            }
        );
        let (header, records, parts) = decode(&lines);
        assert_eq!(
            header,
            json!({
                "base": "0xc0000000", "bg": "0x0", "bpp": 4, "event": "fb", "fmt": "rle",
                "lines": 2, "pf": 0, "pitch": 12, "pixels": 6, "w": 3,
            })
        );
        assert_eq!(parts, 1);
        let back = expand(&records, 4);
        assert_eq!(back, pixels);
    }

    #[test]
    fn a_run_counts_its_length_and_changes_shape_twice() {
        for (length, shaped) in [(1usize, 1usize), (254, 1), (255, 3), (65_536, 3)] {
            let pixels: Vec<u8> = pixel(4, 5, 6).repeat(length);
            let (runs, bytes) = records(&pixels, |_| {});
            assert_eq!((runs as usize, bytes as usize), (1, shaped + 4), "{length}");
        }
        // more than the longest record says: two records, the first the longest there is
        let pixels: Vec<u8> = pixel(4, 5, 6).repeat(65_536 + 3);
        let mut got = Vec::new();
        let (runs, bytes) = records(&pixels, |record| got.extend_from_slice(record));
        assert_eq!((runs, bytes), (2, 3 + 4 + 1 + 4));
        assert_eq!(expand(&got, 4), pixels);
    }

    #[test]
    fn a_part_holds_whole_records_and_one_more_when_full() {
        // a run of one pixel is a record of 5 bytes: a 12-byte part holds two and takes no third
        let pixels: Vec<u8> = (0..12u8).flat_map(|n| pixel(n, n, n)).collect();
        let f = Frame {
            geometry: geometry(12, 1, 48),
            pixels: &pixels,
        };
        let (lines, tally) = dump_in(&f, 12).unwrap();
        assert_eq!(tally.parts, 6);
        let (_, records, parts) = decode(&lines);
        assert_eq!(parts, 6);
        assert_eq!(expand(&records, 4), pixels);
        // the same with a part size no record reaches: every record is a part of its own,
        // and a record is never cut
        let (lines, tally) = dump_in(&f, 4).unwrap();
        assert_eq!(tally.parts, 12);
        let first: J = serde_json::from_str(&lines[1]).unwrap();
        assert_eq!(unbase64(first["data"].as_str().unwrap()), [1, 0, 0, 0, 255]);
    }

    #[test]
    fn a_run_may_cross_the_end_of_a_row() {
        let pixels: Vec<u8> = pixel(7, 7, 7).repeat(9);
        let (runs, _) = records(&pixels, |_| {});
        assert_eq!(runs, 1);
    }

    #[test]
    fn what_cannot_be_read_is_refused_in_words() {
        let pixels: Vec<u8> = pixel(0, 0, 0).repeat(6);
        let f = frame(&pixels);
        assert_eq!(dump(&f).unwrap().0.len(), 2);

        let mut other = f.geometry;
        other.pixel_format = 2;
        assert_eq!(
            dump(&Frame {
                geometry: other,
                pixels: &pixels
            })
            .unwrap_err(),
            "pixel format 2: only ARGB8888 can be read"
        );

        let mut other = f.geometry;
        other.pitch = 13;
        assert_eq!(
            dump(&Frame {
                geometry: other,
                pixels: &pixels
            })
            .unwrap_err(),
            "pitch 13: not a multiple of 4"
        );

        let mut other = f.geometry;
        other.width = 4;
        assert_eq!(
            dump(&Frame {
                geometry: other,
                pixels: &pixels
            })
            .unwrap_err(),
            "width 4 does not fit the pitch 12"
        );

        let mut other = f.geometry;
        other.lines = 3;
        assert_eq!(
            dump(&Frame {
                geometry: other,
                pixels: &pixels
            })
            .unwrap_err(),
            "24 bytes of framebuffer; the geometry needs 36"
        );
    }

    #[test]
    fn a_frame_is_never_empty_on_the_wire() {
        let pixels: Vec<u8> = pixel(0, 0, 0).to_vec();
        let (lines, tally) = dump(&Frame {
            geometry: geometry(1, 1, 4),
            pixels: &pixels,
        })
        .unwrap();
        assert_eq!(tally.parts, 1);
        assert_eq!(lines.len(), 2);
    }
    /// The SDRAM of the board, as the BSP brings it up: 16 MiB from `0xC000_0000`.
    fn sdram() -> Range<usize> {
        0xc000_0000..0xc100_0000
    }

    /// A layer as the display controller of the board has it: ARGB8888, a pitch of 1920
    /// bytes, 480 pixels on a line.
    fn layer(base: u32, lines: u32) -> Geometry {
        Geometry {
            base,
            width: 480,
            lines,
            pitch: 1920,
            pixel_format: 0,
            background: 0,
        }
    }

    /// The framebuffers that are not inside the SDRAM: before it, past its end by a byte
    /// and by a line, at its end, at the top of the address space, and two whose length
    /// would wrap around were it counted in 32 bits.
    ///
    /// The panel's own framebuffer is at the start of the SDRAM and fills a tenth of it: a
    /// line more is still inside, so "a line past" starts where the panel's framebuffer
    /// ends.
    fn outside() -> Vec<Geometry> {
        let (start, end) = (sdram().start, sdram().end);
        alloc::vec![
            layer((start - 1) as u32, 800),
            layer((end - 1920 * 800 + 1) as u32, 800),
            layer((end - 1920 * 800) as u32, 801),
            layer(end as u32, 800),
            layer(0xffff_ff00, 800),
            Geometry {
                pitch: 0x1_0000,
                lines: 0x1_0000,
                ..layer(start as u32, 0)
            },
            Geometry {
                base: 0xffff_0000,
                pitch: 0x1_0000,
                lines: 0x100,
                ..layer(start as u32, 0)
            },
        ]
    }

    #[test]
    fn the_framebuffer_of_the_board_is_inside_the_sdram_whole() {
        let bytes = 1920 * 800;
        assert_eq!(inside(&layer(sdram().start as u32, 800), sdram()), Ok(bytes));
        // the last byte of the last line is the last byte of the SDRAM
        let last = (sdram().end - bytes) as u32;
        assert_eq!(inside(&layer(last, 800), sdram()), Ok(bytes));
    }

    /// An address from the register that would wrap, or a length that runs past the end, is
    /// an error: in the words of the firmware, and with the bytes it asked for.
    #[test]
    fn a_framebuffer_outside_the_sdram_is_an_error_whatever_side() {
        for g in outside() {
            let bytes = u128::from(g.pitch) * u128::from(g.lines);
            assert_eq!(
                inside(&g, sdram()),
                Err(format!(
                    "a framebuffer of {bytes} bytes at {:#010x} is not inside the SDRAM",
                    g.base
                )),
                "{g:?}"
            );
        }
        // an SDRAM of nothing holds no framebuffer
        assert!(inside(&layer(0, 800), 0..0).is_err());
    }

    /// Nothing outside the SDRAM is ever read: the closure that makes the slice is not
    /// called at all for a framebuffer that is not inside.
    #[test]
    fn nothing_of_a_framebuffer_outside_the_sdram_is_read() {
        let asked: core::cell::RefCell<Vec<(usize, usize)>> = core::cell::RefCell::new(Vec::new());
        let from_raw = |base: usize, bytes: usize| {
            asked.borrow_mut().push((base, bytes));
            &[][..]
        };
        for g in outside() {
            assert!(read(&g, sdram(), &from_raw).is_err(), "{g:?}");
        }
        assert!(
            asked.borrow().is_empty(),
            "the slice was asked for: {:x?}",
            asked.borrow()
        );
    }

    /// A framebuffer inside the SDRAM is read whole, and only it: the slice is asked for at
    /// the base of the layer and for the bytes of the last line.
    #[test]
    fn a_framebuffer_inside_the_sdram_is_read_whole_and_only_it() {
        let mut pixels = alloc::vec![0u8; 1920 * 800];
        pixels[1920 * 800 - 1] = 0x5a;
        let from_raw = |base: usize, bytes: usize| {
            assert_eq!((base, bytes), (sdram().start, 1920 * 800));
            &pixels[..]
        };
        let frame = read(&layer(sdram().start as u32, 800), sdram(), &from_raw).expect("inside");
        assert_eq!(frame.geometry, layer(sdram().start as u32, 800));
        assert_eq!(frame.pixels.len(), 1920 * 800);
        assert_eq!(frame.pixels[1920 * 800 - 1], 0x5a);
    }

    /// Numbers too big to count are refused in words: the check does not count a width or
    /// a length as the registers are wide, which would wrap them, or panic.
    #[test]
    fn a_geometry_of_numbers_too_big_is_refused_not_wrapped() {
        let widest = u32::MAX - 3;
        let g = Geometry {
            width: u32::MAX,
            lines: 2,
            pitch: widest,
            ..layer(0, 0)
        };
        assert_eq!(
            check(&[], &g),
            Err(format!("width {} does not fit the pitch {}", u32::MAX, widest))
        );
        let g = Geometry {
            width: 1,
            lines: u32::MAX,
            pitch: widest,
            ..layer(0, 0)
        };
        assert_eq!(
            check(&[], &g),
            Err(format!(
                "0 bytes of framebuffer; the geometry needs {}",
                u128::from(widest) * u128::from(u32::MAX)
            ))
        );
    }
}
