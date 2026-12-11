//! What the wipe leaves in the memory (`INV.no-byte-left`): `!wipe` is answered `wiping`
//! and the device starts over through [`specte_device::session::reset`], which lets the
//! session go of before the chip is told to reset. The memory of a board keeps its bytes
//! over a reset of the chip: the key of a session left alive would stay in it. Here the session is the firmware's, with the real
//! wallet behind the timed one, and the block of the key is read as it is let go.
//!
//! The dump of the memory is `rust/crypto/tests/support/freed.rs`, which the tests of the
//! wallet have too (`rust/crypto/src/no_byte_left.rs`): what this thread let go, as it was
//! at that moment, at its address. What a wipe leaves on the stack and in the copies of the
//! model is not read here; the record of 2026-12-10 says what it found
//! (`docs/research/experiments/2026-12-10-four-invariants-and-their-tests.md`).

mod freed {
    include!("../../../crypto/tests/support/freed.rs");
}
#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

use freed::Freed;
use specte_crypto::{Entropy, Loaded, Network, RealCrypto};
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{Flow, Session};
use specte_model::*;
use specte_wallet::mnemonic;
use std::collections::BTreeMap;
use std::mem::size_of;

/// Twelve words of a key made here from a source whose every byte says its place: the
/// test mnemonic of the spec will not do, the compiled spec holds it in a dozen strings of
/// its own, which are let go with the session.
fn words() -> String {
    /// A source whose every byte says its place.
    struct Placed;
    impl Entropy for Placed {
        fn fill(&self, bytes: &mut [u8]) -> bool {
            for (i, byte) in bytes.iter_mut().enumerate() {
                *byte = (i % 251) as u8 ^ 0xa5;
            }
            true
        }
    }
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(Placed));
    let made = wallet.generate(12).expect("a key of 12 words");
    assert_eq!(made.split_whitespace().count(), 12);
    made
}

/// What must not stay, named as the test speaks of it.
const NAMED: [&str; 4] = [
    "the words",
    "the seed",
    "the root key",
    "the master blinding key",
];

/// The clock of the host, as the tests of the session have it.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// A device as the firmware builds it (the compiled spec, the real wallet behind the timed
/// one, on its first screen), its wallet holding the key of the words: the session, where
/// the block of the key is, and the four that must not stay, computed apart from the wallet.
fn device_with_a_key() -> (Session, usize, Vec<Vec<u8>>) {
    let spec = Spec::load();
    let words = words();
    let mut wallet = Box::new(RealCrypto::new(Network::Regtest));
    wallet.load_words(&words).expect("the key is loaded");
    let loaded = wallet.key().expect("the key is loaded");
    // the block of the key, where the root key and the master blinding key are
    let block = loaded as *const Loaded as usize;
    let root = mnemonic::root_key(&words, "")
        .expect("the root key")
        .to_base58(None)
        .expect("base58");
    let root = bitcoin::base58::decode_check(&root).expect("base58 with its checksum");
    let secrets = vec![
        words.clone().into_bytes(),
        mnemonic::to_seed(&words, "")
            .expect("the words are a key")
            .to_vec(),
        root,
        loaded.blinding().to_vec(),
    ];
    // the figures of the wallet's calls outlive this frame, as on the firmware
    let stats: &'static Stats = Box::leak(Box::default());
    let wallet = Box::new(TimedCrypto::new(wallet, Box::new(|| 0), stats));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let model = Model::with_crypto(spec, "boot", vars, Box::new(Ticking(0)), wallet);
    (Session::new(model), block, secrets)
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

/// After `!wipe` the device starts over with the session let go of, and the block of the key
/// is let go as it was wiped: nothing let go held the words, the seed, the root key or the
/// master blinding key.
#[test]
fn the_wipe_lets_the_key_go_wiped() {
    let (mut session, block, secrets) = device_with_a_key();
    let needles: Vec<&[u8]> = secrets.iter().map(|secret| &secret[..]).collect();

    Freed::arm(&needles, &[], &[block]);
    let mut out = Vec::new();
    let flow = session.command(b"!wipe", &mut out, &mut ());
    assert_eq!(flow, Flow::Reset, "the device starts over");
    session.start_over();
    Freed::disarm();

    let let_go =
        Freed::at(block).expect("the block of the key was let go: the session was left alive");
    assert_eq!(
        let_go.len(),
        size_of::<Loaded>(),
        "the block was kept whole"
    );
    let holding = Freed::holding();
    assert_eq!(
        holding.len(),
        NAMED.len(),
        "the dump was armed for the four"
    );
    for (named, found) in NAMED.iter().zip(&holding) {
        assert!(
            found.is_empty(),
            "{named} is left in {} block(s) let go: {:x?}",
            found.len(),
            found
        );
    }
    nothing_let_go_of_the_dump();
}

/// The chip is told to reset only after the session is let go of: read at the very moment of
/// the reset, the block of the key is let go, and nothing let go holds one of the four. A
/// reset that came first would leave the key in the memory, which keeps its bytes.
#[test]
fn the_chip_resets_only_after_the_session_is_let_go_of() {
    let (mut session, block, secrets) = device_with_a_key();
    let needles: Vec<&[u8]> = secrets.iter().map(|secret| &secret[..]).collect();

    Freed::arm(&needles, &[], &[block]);
    let mut out = Vec::new();
    let flow = session.command(b"!wipe", &mut out, &mut ());
    assert_eq!(flow, Flow::Reset, "the device starts over");
    // what the memory is when the chip is told to reset: the dump is stopped first, so that
    // what this reading lets go of is not kept
    let at_the_reset = specte_device::session::reset(session, || {
        Freed::disarm();
        (Freed::at(block).is_some(), Freed::holding())
    });

    assert!(
        at_the_reset.0,
        "the block of the key was not let go before the chip was told to reset"
    );
    for (named, found) in NAMED.iter().zip(&at_the_reset.1) {
        assert!(
            found.is_empty(),
            "{named} is left in {} block(s) let go: {:x?}",
            found.len(),
            found
        );
    }
    nothing_let_go_of_the_dump();
}
