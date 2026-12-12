//! What the crate leaves in the memory it used (`INV.no-byte-left`): the text of a WIF key
//! is made in one buffer that is wiped, so no block let go while the text is made holds the
//! key.
//!
//! The dump of the memory is `rust/crypto/tests/support/freed.rs`, as the tests of the
//! wallet (`rust/crypto/src/no_byte_left.rs`) and of the device
//! (`rust/board/device/tests/no_byte_left.rs`) have it. What is on the stack, and in the text
//! the caller asked for (the key in base58), is not read here.

mod freed {
    include!("../../crypto/tests/support/freed.rs");
}
#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

use bitcoin::secp256k1::SecretKey;
use freed::Freed;
use specte_wallet::key::Wif;
use zeroize::Zeroizing;

/// The text of a WIF key is made without letting go of a block that holds the key, the key
/// compressed or not: a buffer that grew after the key was in it would let go of the block
/// as it was.
#[test]
fn the_text_of_a_wif_leaves_no_byte_of_the_key_in_a_block_let_go() {
    let secret = [0x5a; 32];
    for (compressed, prefix) in [(true, 0x80), (false, 0xef)] {
        let wif = Wif {
            secret: SecretKey::from_slice(&secret).expect("a scalar"),
            compressed,
            prefix,
        };
        Freed::arm(&[&secret[..]], &[], &[]);
        let text = Zeroizing::new(wif.to_string());
        Freed::disarm();
        assert!(
            Freed::holding()[0].is_empty(),
            "compressed: {compressed}: the key is left in {} block(s) let go: {:?}",
            Freed::holding()[0].len(),
            Freed::holding()[0]
        );
        assert_eq!(Wif::parse(&text).expect("the key again"), wif);
    }
}
