// The dump of the memory a test reads to see what a wipe left: what a thread let go of, as
// it was at the moment it was let go (`INV.no-byte-left`).
//
// The allocator of a test binary is [`Dumping`]: everything goes to the system's allocator,
// and a thread that armed [`Freed`] keeps a block it lets go when the block held one of the
// secrets the thread named, is one of the lengths it named, or is at one of the addresses it
// named. A block wiped before it was let go is kept as zeros; one let go as it was is kept
// with what it held. Nothing is kept of a thread that did not arm, and nothing is allocated
// while a block is let go.
//
// What this cannot see: the stack (the frame of a function that returned), memory nothing
// let go of, and what the allocator does to a block after it is let go.
//
// A test binary takes it with `mod freed { include!("…/crypto/tests/support/freed.rs"); }`
// and `#[global_allocator] static DUMP: freed::Dumping = freed::Dumping;` at its root.

use std::alloc::{GlobalAlloc, Layout, System};
use std::backtrace::Backtrace;
use std::cell::{Cell, RefCell};
use std::collections::BTreeMap;

/// How many secrets, lengths and addresses a thread can name.
const NAMED: usize = 8;
/// The bytes of a secret that are compared, from its first.
const LONGEST: usize = 256;
/// How many blocks a thread keeps of what it let go: the latest.
const SLOTS: usize = 64;
/// A block longer than this is kept by its first bytes alone; it is still compared whole.
const MOST: usize = 4096;
/// A block at least this long, handed out while armed, keeps where it was handed out: the
/// backtrace of its allocation, for the tests that ask what a block let go was (#523).
const SITED: usize = 1024;

/// A block a thread let go: what made it worth keeping, and where its bytes are kept.
#[derive(Clone, Copy)]
struct Kept {
    /// The secrets the block held, a bit for each of the named.
    hits: u8,
    at: usize,
    len: usize,
    /// Where its bytes are in [`Bin::bytes`], and how many.
    from: usize,
    kept: usize,
}

/// A slot never written: no block has a length of zero.
const NONE: Kept = Kept {
    hits: 0,
    at: 0,
    len: 0,
    from: 0,
    kept: 0,
};

/// What a thread watches, and what it kept. It is thread-local, so that nothing is locked
/// and nothing is shared while a block is let go.
struct Bin {
    secrets: [[u8; LONGEST]; NAMED],
    secret_lens: [usize; NAMED],
    n: usize,
    lengths: [usize; NAMED],
    addresses: [usize; NAMED],
    bytes: [u8; SLOTS * MOST],
    slots: [Kept; SLOTS],
    next: usize,
    wrote: usize,
    /// How many blocks kept were let go of since, to keep the latest: what they held is no
    /// longer read by anyone.
    evicted: usize,
}

impl Bin {
    const fn new() -> Bin {
        Bin {
            secrets: [[0; LONGEST]; NAMED],
            secret_lens: [0; NAMED],
            n: 0,
            lengths: [usize::MAX; NAMED],
            addresses: [usize::MAX; NAMED],
            bytes: [0; SLOTS * MOST],
            slots: [NONE; SLOTS],
            next: 0,
            wrote: 0,
            evicted: 0,
        }
    }

    /// The secret at `place`, by its length.
    fn secret(&self, place: usize) -> &[u8] {
        &self.secrets[place][..self.secret_lens[place]]
    }

    /// Keep a block let go now: a bit for each secret it holds.
    fn hits(&self, block: &[u8]) -> u8 {
        let mut hits = 0;
        for place in 0..self.n {
            if holds(block, self.secret(place)) {
                hits |= 1 << place;
            }
        }
        hits
    }

    /// Keep what a block let go now held.
    fn keep(&mut self, hits: u8, at: usize, len: usize, block: &[u8]) {
        let kept = len.min(MOST);
        let from = if self.wrote + kept > self.bytes.len() {
            0
        } else {
            self.wrote
        };
        if self.slots[self.next].len != 0 {
            self.evicted += 1;
        }
        self.bytes[from..from + kept].copy_from_slice(&block[..kept]);
        self.slots[self.next] = Kept {
            hits,
            at,
            len,
            from,
            kept,
        };
        self.next = (self.next + 1) % SLOTS;
        self.wrote = from + kept;
    }
}

thread_local! {
    static ARMED: Cell<bool> = const { Cell::new(false) };
    static SITING: Cell<bool> = const { Cell::new(false) };
    static SITES: RefCell<BTreeMap<usize, String>> = RefCell::new(BTreeMap::new());
    static BIN: RefCell<Bin> = const { RefCell::new(Bin::new()) };
}

/// The allocator of a test binary: the system's, behind the dump of [`Freed`].
pub struct Dumping;

// SAFETY: every call goes to the system's allocator as it came; the dump reads a block
// before it is let go of and writes nowhere but its own thread-local storage.
/// Where a block was handed out, for the blocks long enough to be worth asking of. The
/// backtrace allocates itself: the flag keeps that off this path, and nothing is kept of a
/// block handed out while the thread is disarmed.
fn site(ptr: *const u8, len: usize) {
    if ptr.is_null() || len < SITED {
        return;
    }
    if !ARMED.try_with(|armed| armed.get()).unwrap_or(false) {
        return;
    }
    if SITING
        .try_with(|siting| siting.replace(true))
        .unwrap_or(true)
    {
        return;
    }
    let text = Backtrace::force_capture().to_string();
    let _ = SITES.try_with(|sites| {
        if let Ok(mut sites) = sites.try_borrow_mut() {
            sites.insert(ptr as usize, text);
        }
    });
    let _ = SITING.try_with(|siting| siting.set(false));
}

unsafe impl GlobalAlloc for Dumping {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let pointer = System.alloc(layout);
        site(pointer, layout.size());
        pointer
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        keep(ptr, layout.size());
        System.dealloc(ptr, layout)
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        keep(ptr, layout.size());
        let moved = System.realloc(ptr, layout, new_size);
        site(moved, new_size);
        moved
    }
}

/// Whether `block` holds `secret` as it is: the first byte first, then the whole of it.
fn holds(block: &[u8], secret: &[u8]) -> bool {
    !secret.is_empty()
        && block.len() >= secret.len()
        && block
            .windows(secret.len())
            .filter(|at| at[0] == secret[0])
            .any(|at| at == secret)
}

/// The dump of one block let go by an armed thread.
fn keep(ptr: *const u8, len: usize) {
    if !ARMED.try_with(|armed| armed.get()).unwrap_or(false) {
        return;
    }
    let _ = BIN.try_with(|bin| {
        let Ok(mut bin) = bin.try_borrow_mut() else {
            // let go of by the dump itself, as it answers a test: not kept
            return;
        };
        // SAFETY: the block is allocated up to its length until its owner lets go of it,
        // which is now.
        let block = unsafe { core::slice::from_raw_parts(ptr, len) };
        let at = ptr as usize;
        let hits = bin.hits(block);
        let named = len <= MOST && (bin.lengths.contains(&len) || bin.addresses.contains(&at));
        if hits != 0 || named {
            bin.keep(hits, at, len, block);
        }
    });
}

/// What a thread let go since it armed, for the tests that read what a wipe left.
pub struct Freed;

impl Freed {
    /// From now on keep what this thread lets go when a block holds one of `secrets`, is one
    /// of `lengths` bytes long, or is at one of `addresses`. What was kept is forgotten.
    pub fn arm(secrets: &[&[u8]], lengths: &[usize], addresses: &[usize]) {
        ARMED.with(|armed| armed.set(false));
        BIN.try_with(|bin| {
            let mut bin = bin.borrow_mut();
            bin.n = secrets.len().min(NAMED);
            for (place, secret) in secrets.iter().take(bin.n).enumerate() {
                let len = secret.len().min(LONGEST);
                bin.secret_lens[place] = len;
                bin.secrets[place] = [0; LONGEST];
                bin.secrets[place][..len].copy_from_slice(&secret[..len]);
            }
            bin.lengths = [usize::MAX; NAMED];
            for (slot, len) in bin.lengths.iter_mut().zip(lengths) {
                *slot = *len;
            }
            bin.addresses = [usize::MAX; NAMED];
            for (slot, at) in bin.addresses.iter_mut().zip(addresses) {
                *slot = *at;
            }
            bin.slots = [NONE; SLOTS];
            bin.next = 0;
            bin.wrote = 0;
            bin.evicted = 0;
        })
        .expect("the dump of this thread");
        // the sites are the window's: nothing handed out before this arm is asked of
        let _ = SITES.try_with(|sites| sites.borrow_mut().clear());
        ARMED.with(|armed| armed.set(true));
    }

    /// Keep nothing more.
    pub fn disarm() {
        ARMED.with(|armed| armed.set(false));
    }

    /// How many blocks kept since the arming the dump let go of again, to keep the latest
    /// ones: it keeps no more than it has places for. A test that reads what was let go and
    /// sees any here has not read everything, and says so.
    pub fn evicted() -> usize {
        BIN.try_with(|bin| bin.borrow().evicted).unwrap_or(0)
    }

    /// What was kept since the arming, the block let go first first: the secrets the block
    /// held, a bit for each, where it was, how long it was, and the bytes kept of it.
    fn kept() -> Vec<(u8, usize, usize, Vec<u8>)> {
        BIN.try_with(|bin| {
            let bin = bin.borrow();
            let mut kept = Vec::new();
            // the ring is written from the first slot, and from the next one to write when
            // it went round; a slot never written since the arming is `NONE`
            let mut at = if bin.slots[bin.next].len != 0 {
                bin.next
            } else {
                0
            };
            while bin.slots[at].len != 0 && kept.len() < SLOTS {
                let slot = bin.slots[at];
                kept.push((
                    slot.hits,
                    slot.at,
                    slot.len,
                    bin.bytes[slot.from..slot.from + slot.kept].to_vec(),
                ));
                at = (at + 1) % SLOTS;
            }
            kept
        })
        .unwrap_or_default()
    }

    /// For each secret named to [`Self::arm`], in that order: the blocks let go that held
    /// it as they were let go, the first let go first, as where each was and how long.
    ///
    /// Asked once disarmed: what this lets go of itself would be kept if it were not.
    pub fn holding() -> Vec<Vec<(usize, usize)>> {
        let secrets = BIN.try_with(|bin| bin.borrow().n).unwrap_or(0);
        let mut held = vec![Vec::new(); secrets];
        for (hits, at, len, _) in Self::kept() {
            for (place, found) in held.iter_mut().enumerate().take(secrets) {
                if hits & (1 << place) != 0 {
                    found.push((at, len));
                }
            }
        }
        held
    }

    /// The first block let go at `address`, as it was let go: the bytes that were kept of
    /// it. `None` when no block was let go there.
    pub fn at(address: usize) -> Option<Vec<u8>> {
        Self::kept()
            .into_iter()
            .find(|(_, at, _, _)| *at == address)
            .map(|(_, _, _, bytes)| bytes)
    }

    /// Where the block handed out at `address` was handed out: the backtrace of its
    /// allocation, for a block at least [`SITED`] long handed out while armed. `None`
    /// otherwise. The sites are the last window's, and forgotten at the next [`Self::arm`]:
    /// an address is one block's while that block lives, so a block let go during the
    /// window finds its own site, and nothing handed out before the window is asked of.
    pub fn site(address: usize) -> Option<String> {
        SITES
            .try_with(|sites| sites.borrow().get(&address).cloned())
            .unwrap_or(None)
    }

    /// The blocks of `len` bytes let go, the first let go first: where each was and its
    /// bytes as it was let go.
    pub fn of_len(len: usize) -> Vec<(usize, Vec<u8>)> {
        Self::kept()
            .into_iter()
            .filter(|(_, _, found, _)| *found == len)
            .map(|(_, at, _, bytes)| (at, bytes))
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::{Freed, LONGEST, MOST, SITED, SLOTS};

    /// A block long enough, handed out while armed, keeps where it was handed out: the
    /// backtrace of the allocation names this test's frame. A short block, and a block handed
    /// out while disarmed, keep none (#523's instrument).
    #[test]
    fn a_long_block_handed_out_while_armed_keeps_where() {
        let secret = [0x5au8; 32];
        Freed::arm(&[&secret], &[], &[]);
        let mut long = vec![0x3cu8; SITED];
        long[..32].copy_from_slice(&secret);
        let at = long.as_ptr() as usize;
        let mut short = vec![0x5au8; 64];
        let at_short = short.as_ptr() as usize;
        drop(long);
        drop(short);
        Freed::disarm();
        let held = Freed::holding();
        assert_eq!(
            held[0].len(),
            2,
            "the long block and the short one both held it: {held:?}"
        );
        let site = Freed::site(at).expect("where the long block was handed out");
        assert!(
            site.contains("a_long_block_handed_out_while_armed_keeps_where"),
            "the backtrace names the frame that asked for it:\n{site}"
        );
        assert!(
            Freed::site(at_short).is_none(),
            "a block shorter than {SITED} keeps no site"
        );
        // the sites are the window's: arming again forgets them
        Freed::arm(&[&secret], &[], &[]);
        assert!(
            Freed::site(at).is_none(),
            "nothing handed out before this arm is asked of"
        );
        Freed::disarm();
    }

    /// The dump keeps the latest blocks let go, as many as it has places for: when it lets
    /// one go to keep another, it says how many.
    #[test]
    fn a_dump_that_lets_a_kept_block_go_says_so() {
        let secret = [0x5au8; 32];
        Freed::arm(&[&secret], &[], &[]);
        for _ in 0..SLOTS {
            drop(vec![0x5au8; 32]);
        }
        assert_eq!(Freed::evicted(), 0, "none yet: every place was free");
        drop(vec![0x5au8; 32]);
        Freed::disarm();
        assert_eq!(
            Freed::holding()[0].len(),
            SLOTS,
            "still no more than the places"
        );
        assert_eq!(
            Freed::evicted(),
            1,
            "the first block let go is not read any more"
        );
    }

    /// A block let go as it was is kept as it was; one wiped before it was let go is kept
    /// as zeros; and what names nothing is not kept.
    #[test]
    fn the_dump_keeps_what_a_thread_lets_go_as_it_was() {
        let secret = [0x5a; 40];
        let plain = vec![0x5au8; 40];
        let at = plain.as_ptr() as usize;
        let mut wiped = vec![0x5au8; 40];
        wiped.fill(0);
        Freed::arm(&[&secret], &[40], &[]);
        drop(plain);
        drop(wiped);
        drop(vec![0x3cu8; 41]);
        Freed::disarm();
        assert_eq!(
            Freed::holding(),
            vec![vec![(at, 40)]],
            "the one block that held the secret, as it was let go"
        );
        let sized = Freed::of_len(40);
        assert_eq!(
            sized.len(),
            2,
            "both blocks of 40 bytes, and the third of 41 is not kept"
        );
        assert_eq!(sized[0], (at, vec![0x5a; 40]));
        assert_eq!(
            sized[1].1,
            vec![0; 40],
            "the block wiped before it was let go"
        );
        assert_eq!(
            Freed::at(at),
            Some(vec![0x5a; 40]),
            "the block is found by its address"
        );

        // let go with the dump disarmed: nothing more is kept; armed again: all is forgotten
        let mut again = vec![0x5au8; 40];
        again.fill(0);
        drop(again);
        assert_eq!(
            Freed::holding()[0].len(),
            1,
            "a thread that did not arm keeps nothing"
        );
        Freed::arm(&[&secret], &[], &[]);
        assert!(Freed::holding()[0].is_empty(), "what was kept is forgotten");
        assert!(Freed::of_len(40).is_empty());
        Freed::disarm();
    }

    /// A block longer than those kept whole is compared whole and kept by its first bytes;
    /// a secret is compared by its first [`LONGEST`] bytes.
    #[test]
    fn a_long_block_is_compared_whole() {
        let long = MOST + 50_000;
        let mut block = vec![0x3cu8; long];
        let at = block.as_ptr() as usize;
        block[long - 3..].copy_from_slice(&[0xa5, 0x5a, 0xa5]);
        let secret = [0xa5, 0x5a, 0xa5];
        let wide = vec![0x77u8; LONGEST * 2];
        let wide_at = wide.as_ptr() as usize;
        Freed::arm(&[&secret, &wide], &[], &[at, wide_at]);
        drop(block);
        drop(wide);
        Freed::disarm();
        assert_eq!(
            Freed::holding()[0],
            vec![(at, long)],
            "found near the end of a long block"
        );
        assert_eq!(
            Freed::holding()[1],
            vec![(wide_at, LONGEST * 2)],
            "a secret is compared by its first bytes"
        );
        let kept = Freed::at(at).expect("kept by its address");
        assert_eq!(kept.len(), MOST, "the first bytes alone");
        assert_eq!(
            Freed::at(wide_at),
            Some(vec![0x77; LONGEST * 2]),
            "a block of this size is kept whole"
        );
    }
}
