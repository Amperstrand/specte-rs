//! What the keystore at rest leaves in the memory of the host (`INV.no-byte-left`, #523):
//! the buffers the filesystem of the card reads and writes the files through are wiped
//! before they are let go.
//!
//! `keystore/secret` is 32 bytes in clear on the flash, and every byte of a file of the card
//! passes through the block cache of the stream (`specte_card::Stream`) and through the
//! image of the sector that the NOR cache keeps in RAM (`specte_card::NorCache`). Let go as
//! they were, they left the secret in the memory after the keystore that read it was gone,
//! where the next allocation found it: the test of the device
//! `no_byte_of_the_keystore_leaves_by_the_console_or_stays_in_the_memory` saw it on a hosted
//! runner in a block that never held a secret of its own.
//!
//! The dump of the memory is `rust/crypto/tests/support/freed.rs`, as the tests of the
//! device and of the wallet have it (`rust/board/device/tests/no_byte_left.rs`): what this
//! thread let go, as it was at that moment. What is not read here: the stack, and the bytes
//! that stay in the image of the flash (the erase of the sectors is the step of the board).

mod freed {
    include!("../../../crypto/tests/support/freed.rs");
}
#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

use std::fs;
use std::path::{Path, PathBuf};

use specte_card::{open_flash, ImageSectors};
use specte_model::{Attempt, FlashKeyStore, KeyStore, Opened, RandomBytes, Storage};

use freed::Freed;

const PIN: &str = "1234";
const NEW: &str = "4321";
const WRONG: &str = "0000";

fn scratch(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("specte-wiped-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

/// A source whose every byte says its place.
struct Placed(usize);

impl RandomBytes for Placed {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            *b = (self.0 & 0xff) as u8;
            self.0 += 1;
        }
        true
    }
}

/// The image of the flash as a device leaves it that chose a PIN, and the secret of its
/// keystore, read through the seam alone (`FlashKeyStore::storage_mut`): the needle of the
/// test. The keystore that made the image is gone when this returns.
fn with_a_pin(dir: &Path) -> (PathBuf, Vec<u8>) {
    let flash = dir.join("flash.img");
    let storage = open_flash(ImageSectors::create_erased(&flash).expect("the erased image"))
        .expect("the volume is made");
    let mut keystore = FlashKeyStore::new(storage, Placed(0));
    assert_eq!(keystore.open(), Ok(Opened::Fresh));
    assert_eq!(keystore.set_pin(PIN), Ok(()));
    let secret = keystore
        .storage_mut()
        .read("keystore/secret")
        .expect("`keystore/secret` is on the flash");
    assert_eq!(secret.len(), 32);
    (flash, secret)
}

/// The dump kept all it saw: no place of its was taken from a block it had kept, whose
/// bytes this test would not read.
fn nothing_let_go_of_the_dump() {
    assert_eq!(
        Freed::evicted(),
        0,
        "the dump let a kept block go: what it held was not read"
    );
}

/// A device starts on the flash with a PIN, is told a wrong one, unlocks, and changes its
/// PIN: the secret is read from the flash and the files of the keystore are written, through
/// the buffers of the filesystem. Nothing the thread let go from the first read of the
/// secret to the keystore being dropped holds it as it was let go.
#[test]
fn no_byte_of_the_secret_is_left_in_what_the_filesystem_lets_go() {
    let dir = scratch("keystore");
    let (flash, secret) = with_a_pin(&dir);

    Freed::arm(&[&secret], &[], &[]);
    let storage = open_flash(ImageSectors::open(&flash).expect("the image")).expect("the volume");
    let mut keystore = FlashKeyStore::new(storage, Placed(0));
    assert_eq!(
        keystore.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: Vec::new(),
        })
    );
    assert_eq!(
        keystore.verify(WRONG),
        Ok(Attempt::Wrong { left: 9, max: 10 })
    );
    assert_eq!(keystore.verify(PIN), Ok(Attempt::Verified));
    assert_eq!(keystore.change_pin(PIN, NEW), Ok(()));
    drop(keystore);
    Freed::disarm();

    let found = &Freed::holding()[0];
    for (at, len) in found {
        eprintln!("a block let go as it was holds the secret: {at}, {len} bytes");
    }
    assert!(
        found.is_empty(),
        "blocks let go as they were hold the secret: {found:?}"
    );
    nothing_let_go_of_the_dump();
    let _ = fs::remove_dir_all(&dir);
}
