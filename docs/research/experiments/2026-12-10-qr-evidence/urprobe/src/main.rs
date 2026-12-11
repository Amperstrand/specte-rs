//! The frames the legacy showed for "Crypto-psbt" and "Legacy BCUR" (atlas.json, the moments
//! `sd.psbt.crypto` and `sd.psbt.bcur`) through the decoder of gm65-scanner 0.2.0: does the crate
//! of the organization put the PSBT together from them?
//!
//!     cd urprobe && cargo run -q < frames.txt
//!
//! `Cargo.toml` names the crate by its path: put the checkout of Amperstrand/gm65-scanner there
//! (the crate is not on crates.io under that name on 2026-12-11). The frames are on stdin, one a
//! line; a line that starts with `#` is not a frame. The output of 2026-12-11 is `urprobe.out.txt`.
use gm65_scanner::decoder::{classify_payload, parse_ur_fragment, UrDecoder};

fn main() {
    use std::io::Read;
    let mut text = String::new();
    std::io::stdin().read_to_string(&mut text).unwrap();
    let frames: Vec<&str> = text.lines().filter(|line| !line.trim().is_empty() && !line.starts_with('#')).collect();
    let mut decoder = UrDecoder::new();
    let mut parsed_count = 0;
    for frame in &frames {
        let parsed = parse_ur_fragment(frame.as_bytes());
        let assembled = decoder.feed(frame.as_bytes());
        parsed_count += usize::from(parsed.is_some());
        let head: String = frame.chars().take(36).collect();
        println!("{head:<36} {:?} parsed={}", classify_payload(frame.as_bytes()), parsed.is_some());
        if let Some(data) = assembled {
            println!("  -> assembled {} bytes: {:?}", data.len(), String::from_utf8_lossy(&data[..40.min(data.len())]));
        }
    }
    println!("frames: {}, parsed by the crate: {}", frames.len(), parsed_count);
}
