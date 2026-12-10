//! What the wallet leaves in the memory it used after the unload of a key, after a wallet is
//! let go of with its key (what the wipe does), and after the lock (`INV.no-byte-left`): the
//! bytes that stay, not what is answered afterwards.
//!
//! Two instruments read the memory:
//!
//! * [`Place`] reads the wallet's own memory where it is: the address of a buffer of the key
//!   while the key is loaded, and the bytes at that address afterwards;
//! * [`Freed`] is the dump of what this thread let go (`tests/support/freed.rs`): a block
//!   is read at the moment it is let go, the last moment it is the wallet's to wipe, at its
//!   address.
//!
//! Every test shows first that it reads the memory the key used: the key is found where the
//! test reads, and the first test shows that the dump sees a block let go as it was.
//!
//! The key is in a block of its own (`Box<Loaded>`) because of what the test of `unload`
//! found: with the key in place, `None` assigned over it wrote the bytes of a temporary of
//! the stack where the key was, after the key had wiped itself. What stayed was not the
//! key, and was not zeros either. The record of 2026-12-10 has both outputs
//! (`docs/research/experiments/2026-12-10-four-invariants-and-their-tests.md`).
//!
//! What the tests do not read, and why:
//!
//! * the stack: the seed is a buffer of the stack in `Loaded::load_with`, and the crates that
//!   derive it (`bip39`, `bitcoin_hashes`) have frames of their own, which are not the
//!   wallet's to wipe. The record says what a scan of the stack found;
//! * the copies the model keeps of the words it is given (`rust/model`: plain `String`s of
//!   its variables);
//! * what the wallet hands out as an answer: the words of a new key, the WIF of the master
//!   blinding key. They are `String`s to the caller, and wiping them is the caller's work;
//! * under the lock the key stays where it was, by design: the lock of the legacy is a flag
//!   too, and `unlock` gives the key back without the words again. The test of the lock
//!   reads what the lock lets go, and that no copy was made.

use crate::{Entropy, RealCrypto};
use alloc::string::String;
use alloc::vec::Vec;
use core::mem::size_of;
use specte_model::Crypto;
use specte_wallet::mnemonic;
use specte_wallet::network::Network;
use zeroize::Zeroizing;

mod freed {
    include!("../tests/support/freed.rs");
}
use freed::Freed;

#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

/// The test mnemonic of the spec: twelve words, test material.
const WORDS: &str = crate::tests::WORDS;

/// What must not stay: the words, the seed they give, the root key as memory holds it, and
/// the master blinding key, which is the wallet's own, read through `blinding()`.
struct Secrets {
    words: String,
    seed: Zeroizing<[u8; 64]>,
    root: Zeroizing<Vec<u8>>,
    blinding: Zeroizing<[u8; 32]>,
}

impl Secrets {
    /// The four, named as the tests speak of them.
    const NAMED: [&'static str; 4] = [
        "the words",
        "the seed",
        "the root key",
        "the master blinding key",
    ];

    /// Of the key of `words`, as `wallet` holds it.
    fn of(words: &str, wallet: &RealCrypto) -> Secrets {
        let seed = Zeroizing::new(mnemonic::to_seed(words, "").expect("the words are a key"));
        // the root key in base58, decoded as the wallet decodes a key it is given
        let text = Zeroizing::new(
            mnemonic::root_key(words, "")
                .expect("the root key")
                .to_base58(None)
                .expect("base58"),
        );
        let root =
            Zeroizing::new(bitcoin::base58::decode_check(&text).expect("base58 with its checksum"));
        assert_eq!(root.len(), 78, "an extended key is 78 bytes in memory");
        let blinding = wallet.key().expect("the key is loaded").blinding();
        Secrets {
            words: words.to_string(),
            seed,
            root,
            blinding,
        }
    }

    /// The four, as the dump compares them.
    fn needles(&self) -> Vec<&[u8]> {
        vec![
            self.words.as_bytes(),
            &self.seed[..],
            &self.root[..],
            &self.blinding[..],
        ]
    }
}

/// A place in memory: where a buffer of the key is, and how long.
struct Place {
    at: usize,
    len: usize,
}

impl Place {
    /// Where the bytes of `value` are. `T` is its bytes and nothing more: an array, or a
    /// type of one field.
    fn of<T>(value: &T) -> Place {
        Place {
            at: value as *const T as usize,
            len: size_of::<T>(),
        }
    }

    /// Where the bytes of `text` are.
    fn of_text(text: &str) -> Place {
        Place {
            at: text.as_ptr() as usize,
            len: text.len(),
        }
    }

    /// The bytes at the place, now. The caller holds to it that the block is still the
    /// wallet's: the wallet is alive and has not let the buffer go. What a wallet let go of
    /// is read through [`Freed`], never here.
    fn read(&self) -> Vec<u8> {
        // SAFETY: the place is the `len` bytes of a value that is live, in a block the
        // wallet still owns, and a type read here has no byte that was not written.
        unsafe { core::slice::from_raw_parts(self.at as *const u8, self.len) }.to_vec()
    }
}

/// Where the key of a loaded wallet is.
struct WhereItIs {
    /// The block of the key: the root key and the master blinding key are in it.
    block: Place,
    root: Place,
    blinding: Place,
    /// The words, in a buffer of their own.
    words: Place,
}

/// Where the key of `wallet` is, having shown that the test reads the memory the key used.
fn where_it_is(wallet: &RealCrypto, secrets: &Secrets) -> WhereItIs {
    let loaded = wallet.key().expect("a key is loaded");
    let places = WhereItIs {
        block: Place::of(loaded),
        root: Place::of(&loaded.root),
        blinding: Place::of(&loaded.blinding),
        words: Place::of_text(&loaded.words),
    };
    assert_eq!(
        places.root.read(),
        secrets.root[..],
        "the root key is where this reads"
    );
    assert_eq!(
        places.blinding.read(),
        secrets.blinding[..],
        "the master blinding key is where this reads"
    );
    assert_eq!(
        places.words.read(),
        secrets.words.as_bytes(),
        "the words are where this reads"
    );
    for inside in [&places.root, &places.blinding] {
        assert!(
            places.block.at < inside.at
                && inside.at + inside.len <= places.block.at + places.block.len,
            "the key is in the block of the key"
        );
    }
    assert!(
        places.words.at + places.words.len <= places.block.at
            || places.words.at >= places.block.at + places.block.len,
        "the words are in a buffer of their own"
    );
    places
}

/// The dump kept all it saw: none of its places was taken from a block it had kept, whose
/// bytes a test would not read.
fn nothing_let_go_of_the_dump() {
    assert_eq!(
        Freed::evicted(),
        0,
        "the dump let a kept block go: what it held was not read"
    );
}

/// The dump saw none of the four in what the thread let go.
fn nothing_left(holding: &[Vec<(usize, usize)>]) {
    nothing_let_go_of_the_dump();
    assert_eq!(
        holding.len(),
        Secrets::NAMED.len(),
        "the dump was armed for the four"
    );
    for (named, found) in Secrets::NAMED.iter().zip(holding) {
        assert!(
            found.is_empty(),
            "{named} is left in {} block(s) let go: {:x?}",
            found.len(),
            found
        );
    }
}

/// The block of the key, as it was let go: zeros where the root key and the master blinding
/// key were.
fn key_let_go_wiped(places: &WhereItIs) {
    let block = Freed::at(places.block.at).expect("the block of the key was let go");
    assert_eq!(block.len(), places.block.len, "the block was kept whole");
    for (named, inside) in [
        ("the root key", &places.root),
        ("the master blinding key", &places.blinding),
    ] {
        let at = inside.at - places.block.at;
        let left = block[at..at + inside.len]
            .iter()
            .filter(|&&byte| byte != 0)
            .count();
        assert!(left == 0, "{named}: {left} bytes are left where it was");
    }
}

/// The words' buffer, as it was let go: zeros, at its address.
fn words_let_go_wiped(places: &WhereItIs) {
    assert_eq!(
        Freed::at(places.words.at),
        Some(vec![0; places.words.len]),
        "the words are left in the buffer they used"
    );
}

/// The places of the key, named to the dump: the block of the key and the buffer of the
/// words, to be read as they are let go.
fn watched(places: &WhereItIs) -> Vec<usize> {
    vec![places.block.at, places.words.at]
}

/// A wallet with the key of `words`, as the firmware holds it: in a box of its own.
fn loaded(words: &str) -> Box<RealCrypto> {
    let mut wallet = Box::new(RealCrypto::new(Network::Regtest));
    wallet.load_words(words).expect("the key is loaded");
    wallet
}

/// Twenty-four words from a source that gives zeroes: another key than the mnemonic of the
/// spec, of the longest count there is.
fn twenty_four() -> String {
    struct Zeroes;
    impl Entropy for Zeroes {
        fn fill(&self, bytes: &mut [u8]) -> bool {
            bytes.fill(0);
            true
        }
    }
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(Zeroes));
    let made = wallet.generate(24).expect("a key of 24 words");
    assert_eq!(made.split_whitespace().count(), 24);
    made
}

/// The PSBT of the `sign` example of the spec, as the wallet reads it.
fn example_psbt() -> String {
    let spec: serde_json::Value =
        serde_json::from_str(include_str!("../../model/spec.json")).expect("the spec");
    spec["commands"]["sign"]["example"]["request"]
        .as_str()
        .expect("the example")
        .strip_prefix("sign ")
        .expect("the command word")
        .to_string()
}

/// The dump sees a block let go as it was: the words, in a string nobody wiped. Without
/// this, nothing found by the tests below says anything.
#[test]
fn a_block_let_go_as_it_was_is_seen_with_what_it_held() {
    let secrets = Secrets::of(WORDS, &loaded(WORDS));
    let plain = WORDS.to_string();
    let at = plain.as_ptr() as usize;
    Freed::arm(&secrets.needles(), &[], &[]);
    drop(plain);
    Freed::disarm();
    assert_eq!(
        Freed::holding(),
        vec![vec![(at, WORDS.len())], vec![], vec![], vec![]],
        "the words let go as they were are seen, at their address"
    );
    assert_eq!(Freed::at(at), Some(WORDS.as_bytes().to_vec()));
    nothing_let_go_of_the_dump();
}

/// After `unload` no byte of the key is left where the key was: the block of the key and the
/// buffer of the words were let go as zeros, and nothing let go held any of the four.
#[test]
fn the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used() {
    for words in [WORDS.to_string(), twenty_four()] {
        let mut wallet = loaded(&words);
        let secrets = Secrets::of(&words, &wallet);
        let places = where_it_is(&wallet, &secrets);

        Freed::arm(&secrets.needles(), &[], &watched(&places));
        wallet.unload();
        Freed::disarm();

        key_let_go_wiped(&places);
        words_let_go_wiped(&places);
        nothing_left(&Freed::holding());
        assert!(!wallet.has_key());
    }
}

/// A wallet let go of with its key, as the wipe and the start-over let the session go of it,
/// leaves no byte of it: the block of the key was let go with zeros where the key was, the
/// buffer of the words as zeros, and nothing let go held any of the four.
#[test]
fn a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it() {
    let wallet = loaded(WORDS);
    let secrets = Secrets::of(WORDS, &wallet);
    let places = where_it_is(&wallet, &secrets);

    Freed::arm(&secrets.needles(), &[], &watched(&places));
    drop(wallet);
    Freed::disarm();

    key_let_go_wiped(&places);
    words_let_go_wiped(&places);
    nothing_left(&Freed::holding());
}

/// The lock keeps the key for the unlock, as the keystore of the legacy does. What it lets
/// go is the transaction read for the signature, and it holds no byte of the key, as nothing
/// else the lock let go does: the lock copies nothing.
#[test]
fn the_lock_lets_go_no_byte_of_the_key() {
    let mut wallet = loaded(WORDS);
    let secrets = Secrets::of(WORDS, &wallet);
    wallet
        .review(&example_psbt(), "regtest")
        .expect("read for the signature");
    let places = where_it_is(&wallet, &secrets);

    Freed::arm(&secrets.needles(), &[], &[]);
    wallet.lock();
    Freed::disarm();

    assert!(wallet.is_locked());
    assert!(
        wallet.held().is_none(),
        "a transaction read for the signature is not signed after the lock"
    );
    nothing_left(&Freed::holding());
    // copied nothing: each is where it was
    assert_eq!(
        places.root.read(),
        secrets.root[..],
        "the root key is where it was"
    );
    assert_eq!(
        places.blinding.read(),
        secrets.blinding[..],
        "the master blinding key is where it was"
    );
    assert_eq!(
        places.words.read(),
        secrets.words.as_bytes(),
        "the words are where they were"
    );
}

/// The entropy a new key is made of is let go as zeros.
#[test]
fn the_entropy_a_key_is_made_of_is_let_go_wiped() {
    /// A source whose every byte says its place: a pattern no block of the wallet has.
    struct Placed;
    impl Entropy for Placed {
        fn fill(&self, bytes: &mut [u8]) -> bool {
            for (i, byte) in bytes.iter_mut().enumerate() {
                *byte = (i % 251) as u8 ^ 0xa5;
            }
            true
        }
    }
    let pattern: Vec<u8> = (0..32).map(|i| (i % 251) as u8 ^ 0xa5).collect();
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(Placed));

    Freed::arm(&[&pattern], &[], &[]);
    let made = wallet.generate(24).expect("a key of 24 words");
    Freed::disarm();
    assert_eq!(made.split_whitespace().count(), 24);
    assert!(
        Freed::holding()[0].is_empty(),
        "the entropy a key was made of is left in {} block(s) let go",
        Freed::holding()[0].len()
    );
    nothing_let_go_of_the_dump();

    // the same bytes let go as they were are seen
    Freed::arm(&[&pattern], &[], &[]);
    drop(pattern.clone());
    Freed::disarm();
    assert_eq!(Freed::holding()[0].len(), 1);
}
