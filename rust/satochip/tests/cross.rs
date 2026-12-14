//! The handshake and the channel against the vectors of the prototype client of 2026-11-15
//! (`satochip-research/rust-client`, k256 and its own code), which the farm of versions and
//! two cards signed with: the same inputs give the same wire bytes.

use secp256k1::{Secp256k1, SecretKey};
use specte_satochip::channel;

fn bytes(text: &str) -> Vec<u8> {
    text.split_whitespace()
        .map(|byte| u8::from_str_radix(byte, 16).unwrap())
        .collect()
}

fn check(host: u8, response: &str, inner: &[u8], random: u8, expected: &str) {
    let secp = Secp256k1::new();
    let host = SecretKey::from_slice(&[host; 32]).unwrap();
    let response = bytes(response);
    // the signature of the authentikey at the end, unchecked where none is pinned: the
    // prototype does not read it either
    let mut with_authentikey = response.clone();
    let signature = response[36..].to_vec();
    with_authentikey.extend_from_slice(&(signature.len() as u16).to_be_bytes());
    with_authentikey.extend_from_slice(&signature);
    let mut handshake = channel::init_response(&secp, &host, &with_authentikey, None).unwrap();
    let apdu = handshake.channel.wrap(inner, &[random; 12]).unwrap();
    assert_eq!(apdu, bytes(expected));
}

#[test]
fn the_channel_is_the_one_of_the_prototype_even_y() {
    check(
        0x33,
        "00 20 46 6D 7F CA E5 63 E5 CB 09 A0 D1 87 0B B5 80 34 48 04 61 78 79 A1 49 49 CF 22 28 5F 1B AE 3F 27 00 46 30 44 02 20 1D 05 C4 A4 BF 0E 58 EA 4F 08 0D BD FB 2A DA 27 DB 5E 08 A0 73 ED A1 C8 F9 8B EB B8 FF EB B4 56 02 20 36 A7 8A B3 D8 2E 66 99 74 8D BB 17 A5 76 C5 24 9A DE 2B DF 12 AA F9 28 19 2A 4A 92 D8 9A 4A D6",
        &[0xB0, 0x42, 0x00, 0x00, 0x04, 0x31, 0x32, 0x33, 0x34],
        3,
        "B0 82 00 00 38 03 03 03 03 03 03 03 03 03 03 03 03 00 00 00 01 00 10 6A 81 C3 76 50 76 D2 CF 66 D5 9B CE 12 08 3E FE 00 14 C5 5B 21 65 AD DD 08 85 B4 7B 57 4D 32 C7 5D 00 47 DE 91 44",
    );
}

#[test]
fn the_channel_is_the_one_of_the_prototype_odd_y() {
    check(
        0x55,
        "00 20 2C 0B 7C F9 53 24 A0 7D 05 39 8B 24 01 74 DC 0C 2B E4 44 D9 6B 15 9A A6 C7 F7 B1 E6 68 68 09 91 00 46 30 44 02 20 71 4F 2F 13 43 9A 5D 66 6C DB AE FC 22 30 87 24 4C 84 79 DB 98 5A D2 E3 DD 8C D9 C1 A8 D1 30 69 02 20 07 62 B5 25 75 D4 9D B5 85 29 89 63 B0 2A DE 81 0E 8D 54 9A 6E 81 82 7A 55 C0 C0 BF E5 80 A0 E1",
        &[0xB0, 0x6D, 0x03, 0x00, 0x0C, 0, 0, 0, 84 + 0x80, 0, 0, 0, 0x80, 0, 0, 0, 0],
        9,
        "B0 82 00 00 48 09 09 09 09 09 09 09 09 09 09 09 09 00 00 00 01 00 20 D4 42 2B 10 C5 1B 31 F5 2F 64 44 80 D5 11 AE B3 84 9A 30 B9 07 B6 D8 F1 58 72 32 48 97 90 D9 4C 00 14 73 95 D1 7B 57 61 62 A1 C6 DB 2E 41 43 34 E4 4D C2 5F 29 06",
    );
}
