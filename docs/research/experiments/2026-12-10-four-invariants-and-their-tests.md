# Four security invariants and the tests that prove them

2026-12-10. The lane `invariants` of the completion window: work units 3 to 6 of
`docs/coordination/OBLIGATIONS.md` (#145), and row 1 of #59. Branch
`tests/four-security-invariants`, pull request #184.

Four security invariants had the guard in the port and no test that fails when the property
is broken. Each has one now: a test on the host, in the crate where the property lives. Where
the decision sat in the firmware, against a register, it moved into the device crate as a
function of what the register gives, and the firmware calls it: nothing is read from the
board here, and nothing was (the bench was not this lane's).

## The method

- **The property holds.** The tests run in the checkout, from a build of the crates of the
  workspace that was made clean first (`cargo clean -p` of `specte-crypto`, `specte-wallet`,
  `specte-model`, `specte-device`, `specte-render`, `specte-board`), with the commands below.
  Host: x86_64 Linux, rustc 1.100.1, `-j 4` in the checkout.
- **The property is broken.** A copy of `rust/` in `/tmp/opencode/invariants/rust/`; one edit
  of the source per break (two for one break of unit 6, which says so), made by a script of
  the scratch (`break.py`, not in the tree: each edit is described below, so that it can be
  made again by hand), then the same command, `-j 3`. Exit 101 is the tests failing, which is
  what a break wants. No break passed its tests.
- **The scratch has a target directory of its own.** Two copies of the same packages must not
  share one: cargo cannot tell them apart, and takes the binary built from one for the other's.
  It happened in a first run (a binary of the scratch, with tests of the scratch in it, was
  run for the checkout). Every output below was taken again after that, from the two
  directories apart.
- **The scripts of the tests do not run for ever.** The registers a script plays fail the
  test in words when their status has been read more than 64 waits' worth of times (3,200,000
  readings), or their clock asked past 256 waits. So a generator that waits for ever fails
  a test, where on the board the firmware would hang.
- The line numbers in the messages of the broken runs are those of the broken copy.
- Commands are run in `rust/` for `specte-crypto` and in `rust/board/` for the rest;
  `CARGO_TARGET_DIR` is set outside the tree.

## 4. No byte left (`INV.no-byte-left`)

**The invariant.** After the unload of a key, the wipe or the lock, no byte of the words, of
the seed, of the key or of the master blinding key is left where a later session, or a dump
of the memory, can read it.

**Where it lives.** `rust/crypto`: `Loaded` (the root key, the words, the master blinding
key, each in a `Zeroizing`) and `RealCrypto::{unload, lock, generate}`; `rust/wallet`: `Drop`
of `HdKey`; `rust/board/device`: `Session::start_over`, and `session::reset`, through which
the firmware lets the session go and then resets the chip.

**What the tests read.** Not what the wallet answers afterwards (the two tests that did,
`unload_forgets_everything` and `nothing_is_kept`, stay), but the blocks the memory let go
of. `rust/crypto/tests/support/freed.rs` is an allocator for the tests, around `System`.
`Freed::arm(secrets, lengths, addresses)` names what to look for: the bytes of the root key
and of the master blinding key, the words as text, and lengths and addresses of the key's own
blocks. While a thread is armed, every block it lets go that holds one of the secrets (whole,
or its first 256 bytes), or that has a length or an address named, is kept with its first
4096 bytes: the latest 64 of them, and `Freed::evicted()` says when the dump let one go to
keep another, which every test of the key asserts to be 0. `Freed::holding()` says, per secret, which
blocks kept hold it; `Freed::at(address)` gives a block back to be read. The allocator has
three tests of its own.

The tests of the key (`rust/crypto/src/no_byte_left.rs`, in the crate: they read the private
fields of `Loaded` where they are) make a key whose words no other block holds, load it, note
where its bytes are, and then let it go in each manner the invariant names. The device tests
(`rust/board/device/tests/no_byte_left.rs`) do what the firmware does on `!wipe`: the
session, with the wallet behind `TimedCrypto` and the model, takes the line, answers
`Flow::Reset`, and the chip is told to reset through `session::reset`: one test reads the
memory after, the other at the very moment of the reset (the dump is stopped first, so that
the reading itself keeps nothing).


### The property holds

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 4
test no_byte_left::freed::tests::a_dump_that_lets_a_kept_block_go_says_so ok
test no_byte_left::freed::tests::the_dump_keeps_what_a_thread_lets_go_as_it_was ok
test no_byte_left::the_entropy_a_key_is_made_of_is_let_go_wiped ok
test no_byte_left::freed::tests::a_long_block_is_compared_whole ok
test no_byte_left::a_block_let_go_as_it_was_is_seen_with_what_it_held ok
test no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it ok
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ok
test no_byte_left::the_lock_lets_go_no_byte_of_the_key ok
test result: ok. 8 passed; 0 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.18s
```

```text
$ (in rust/board) cargo host-test -p specte-device --test no_byte_left -j 4
test freed::tests::a_dump_that_lets_a_kept_block_go_says_so ok
test freed::tests::the_dump_keeps_what_a_thread_lets_go_as_it_was ok
test freed::tests::a_long_block_is_compared_whole ok
test the_chip_resets_only_after_the_session_is_let_go_of ok
test the_wipe_lets_the_key_go_wiped ok
test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.20s
```

The three tests of the allocator count in each file: the support file is included by both.

### Two defects, found by writing the test and fixed in this branch

1. **The key was left under a `None`.** `RealCrypto` held its key in place, as
   `Option<Loaded>`. `unload` assigns `None` over it: the old value is dropped in place (its
   `Drop` zeroizes the root key's bytes), then the whole `Option<Loaded>` is copied over from
   a temporary of the stack that was never written. So the place of the key held, after the
   unload, whatever was on the stack below: in the debug build, 31 of the 78 bytes of the
   root key's place were not zero (addresses and lengths of the stack, in the run below), and
   18 of the 32 of the master blinding key's. Not the key, in that run: but what it is depends
   on what was on the stack, and a frame that had held a copy of key matter would leave it
   there. The key is in a block of its own now, `Option<Box<Loaded>>`: `unload` drops the
   block, the `Drop` zeroizes it, and the allocator of the firmware gets it back as zeros.
2. **The reset of the wipe kept the session alive.** On `!wipe` the firmware flushed the
   console and reset the chip; the session, the model and the wallet with the key in it were
   never dropped. The SDRAM keeps its bytes over a reset of the chip. The session is let go
   first now, then the chip resets: through `specte_device::session::reset(session, reset)`,
   a function of the device crate, which a test of the host reads at the moment of the reset.


The code of `0dd30f2` (the key in place), with a test of the scratch that reads the place of the root key in the wallet's block after `unload`:

```text
$ (in rust/) cargo test -p specte-crypto --lib scratch_the_key_in_place -j 3 -- --nocapture
test no_byte_left::scratch_the_key_in_place_under_none ... FAILED
test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 40 filtered out; finished in 0.04s
SCRATCH after `unload`, at the place of the root key in the wallet's block: 31 of 78 bytes are not zero; at the place of the master blinding key: 18 of 32
SCRATCH the place of the root key: [49, 7f, 00, 00, 01, 00, 00, 00, 00, 00, 00, 00, 20, 00, 00, 00, 00, 00, 00, 00, f7, 3b, 8d, 9d, f1, 5f, 00, 00, 40, 0c, 00, 18, 49, 7f, 00, 00, 5a, 1c, b1, 9d, f1, 5f, 00, 00, 01, 00, 00, 00, 00,  ...
thread 'no_byte_left::scratch_the_key_in_place_under_none' panicked at crypto/src/no_byte_left.rs:432:5:
the root key's place after the unload holds 31 bytes that are not zero
[exit 101, 1 s]
```

### The property is broken

Each break is one edit in the copy of the sources; the command is that of the test which sees
it. A break that the tests of the key see and the device tests do not is still a break: the
device tests read the block of the key at its address, and an edit inside `Loaded` changes
what is read there only through its own test.

**`u4_key_not_wiped`: `impl Drop for HdKey` is removed (`rust/wallet/src/key.rs`).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it ... FAILED
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ... FAILED
thread 'no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it' panicked at crypto/src/no_byte_left.rs:231:9:
the root key: 68 bytes are left where it was
thread 'no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used' panicked at crypto/src/no_byte_left.rs:231:9:
the root key: 68 bytes are left where it was
test result: FAILED. 6 passed; 2 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.17s
[exit 101, 2 s]
```

**`u4_words_not_wiped`: `Loaded.words` is a `String`, not a `Zeroizing<String>` (and its accessor with it).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it ... FAILED
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ... FAILED
thread 'no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it' panicked at crypto/src/no_byte_left.rs:237:5:
assertion `left == right` failed: the words are left in the buffer they used
  left: Some([97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97 ...
 right: Some([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, ...
thread 'no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used' panicked at crypto/src/no_byte_left.rs:237:5:
assertion `left == right` failed: the words are left in the buffer they used
  left: Some([97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97, 98, 97, 110, 100, 111, 110, 32, 97 ...
 right: Some([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, ...
test result: FAILED. 6 passed; 2 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.18s
[exit 101, 2 s]
```

**`u4_blinding_not_wiped`: `Loaded.blinding` is a `[u8; 32]`, not a `Zeroizing<[u8; 32]>` (and its accessor with it).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it ... FAILED
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ... FAILED
thread 'no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it' panicked at crypto/src/no_byte_left.rs:231:9:
the master blinding key: 32 bytes are left where it was
thread 'no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used' panicked at crypto/src/no_byte_left.rs:231:9:
the master blinding key: 32 bytes are left where it was
test result: FAILED. 6 passed; 2 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.17s
[exit 101, 1 s]
```

**`u4_lock_copies_the_words`: `RealCrypto::lock` makes a plain copy of the words and lets it go.**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::the_lock_lets_go_no_byte_of_the_key ... FAILED
thread 'no_byte_left::the_lock_lets_go_no_byte_of_the_key' panicked at crypto/src/no_byte_left.rs:208:9:
the words is left in 1 block(s) let go: [(7d86280089e0, 5d)]
test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.17s
[exit 101, 1 s]
```

**`u4_entropy_not_wiped`: in `generate`, the entropy a key is made of is kept in a `Vec` that does not wipe itself.**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::the_entropy_a_key_is_made_of_is_let_go_wiped ... FAILED
thread 'no_byte_left::the_entropy_a_key_is_made_of_is_let_go_wiped' panicked at crypto/src/no_byte_left.rs:402:5:
the entropy a key was made of is left in 1 block(s) let go
test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.16s
[exit 101, 1 s]
```

**`u4_unload_keeps_the_key`: `unload` takes the key and forgets it (`core::mem::forget`), so that nothing is dropped.**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ... FAILED
thread 'no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used' panicked at crypto/src/no_byte_left.rs:220:44:
the block of the key was let go
test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.18s
[exit 101, 1 s]
```

**`u4_session_left_alive`: `Session::start_over` forgets the session (`core::mem::forget(self)`), as a reset without the drop did.**

```text
$ (in rust/board) cargo host-test -p specte-device --test no_byte_left -j 3
test the_wipe_lets_the_key_go_wiped ... FAILED
test the_chip_resets_only_after_the_session_is_let_go_of ... FAILED
thread 'the_wipe_lets_the_key_go_wiped' panicked at device/tests/no_byte_left.rs:127:26:
the block of the key was let go: the session was left alive
thread 'the_chip_resets_only_after_the_session_is_let_go_of' panicked at device/tests/no_byte_left.rs:169:5:
the block of the key was not let go before the chip was told to reset
test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.06s
[exit 101, 1 s]
```

**`u4_reset_forgets_the_session`: `session::reset` forgets the session and resets with it
still alive.** The test reads the memory at the moment of the reset: the block of the key is
not let go then.

```text
$ (in rust/board) cargo host-test -p specte-device --test no_byte_left -j 3
test the_chip_resets_only_after_the_session_is_let_go_of ... FAILED
thread 'the_chip_resets_only_after_the_session_is_let_go_of' panicked at device/tests/no_byte_left.rs:169:5:
the block of the key was not let go before the chip was told to reset
test result: FAILED. 4 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.20s
[exit 101, 1 s]
```

The instrument is tested as the wallet is. A dump that keeps nothing would let every test
above pass; one that looked at the head of a long block alone would miss a key there; one
that let a kept block go without saying so would hide what it held.

**`u4_instrument_blind`: the dump keeps no block (`freed.rs`, `keep`).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::freed::tests::a_dump_that_lets_a_kept_block_go_says_so ... FAILED
test no_byte_left::freed::tests::the_dump_keeps_what_a_thread_lets_go_as_it_was ... FAILED
test no_byte_left::the_entropy_a_key_is_made_of_is_let_go_wiped ... FAILED
test no_byte_left::freed::tests::a_long_block_is_compared_whole ... FAILED
test no_byte_left::a_block_let_go_as_it_was_is_seen_with_what_it_held ... FAILED
test no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it ... FAILED
test no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used ... FAILED
thread 'no_byte_left::freed::tests::a_dump_that_lets_a_kept_block_go_says_so' panicked at crypto/src/../tests/support/freed.rs:308:9:
assertion `left == right` failed: still no more than the places
  left: 0
 right: 64
thread 'no_byte_left::freed::tests::the_dump_keeps_what_a_thread_lets_go_as_it_was' panicked at crypto/src/../tests/support/freed.rs:326:9:
assertion `left == right` failed: the one block that held the secret, as it was let go
  left: [[]]
 right: [[(128696346217536, 40)]]
thread 'no_byte_left::the_entropy_a_key_is_made_of_is_let_go_wiped' panicked at crypto/src/no_byte_left.rs:413:5:
assertion `left == right` failed
  left: 0
 right: 1
thread 'no_byte_left::freed::tests::a_long_block_is_compared_whole' panicked at crypto/src/../tests/support/freed.rs:379:9:
assertion `left == right` failed: found near the end of a long block
  left: []
 right: [(128696547554912, 54096)]
thread 'no_byte_left::a_block_let_go_as_it_was_is_seen_with_what_it_held' panicked at crypto/src/no_byte_left.rs:295:5:
assertion `left == right` failed: the words let go as they were are seen, at their address
  left: [[], [], [], []]
 right: [[(128696614654336, 93)], [], [], []]
thread 'no_byte_left::a_wallet_let_go_of_with_its_key_leaves_no_byte_of_it' panicked at crypto/src/no_byte_left.rs:220:44:
the block of the key was let go
thread 'no_byte_left::the_unload_leaves_no_byte_of_the_key_in_the_memory_it_used' panicked at crypto/src/no_byte_left.rs:220:44:
the block of the key was let go
test result: FAILED. 1 passed; 7 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.17s
[exit 101, 1 s]
```

**`u4_instrument_head_only`: the dump looks for a secret in the first 256 bytes of a block alone (`freed.rs`, `holds`).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::freed::tests::a_long_block_is_compared_whole ... FAILED
thread 'no_byte_left::freed::tests::a_long_block_is_compared_whole' panicked at crypto/src/../tests/support/freed.rs:379:9:
assertion `left == right` failed: found near the end of a long block
  left: []
 right: [(129839948369248, 54096)]
test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.17s
[exit 101, 1 s]
```

**`u4_eviction_not_counted`: the dump lets a kept block go without counting it (`freed.rs`, `keep`).**

```text
$ (in rust/) cargo test -p specte-crypto --lib no_byte_left -j 3
test no_byte_left::freed::tests::a_dump_that_lets_a_kept_block_go_says_so ... FAILED
thread 'no_byte_left::freed::tests::a_dump_that_lets_a_kept_block_go_says_so' panicked at crypto/src/../tests/support/freed.rs:309:9:
assertion `left == right` failed: the first block let go is not read any more
  left: 0
 right: 1
test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 32 filtered out; finished in 0.19s
[exit 101, 1 s]
```

### What is not covered

- **The lock keeps the key.** By design: `lock` refuses everything until `unlock`, and the
  key stays in memory, as in the legacy, whose keystore is a flag too. The test of the lock
  sees what the lock lets go, not what it keeps. The invariant says "or the lock"; that part
  of it is not met by the port, and the row of the ledger stays in course for it. Whether
  that is acceptable is the owner's call.
- **The stack.** The frames of BIP-39 and of the derivation keep their bytes after they
  return: measured in the scratch, on the test mnemonic, by a scan of 96 KiB below the
  caller. A debug build: after `load_words` returned, the seed twice, the root key 5 times,
  the master blinding key 4 times; after `unload`, the seed twice, the root key 3 times, the
  blinding key 4 times. A release build: no seed, the root key once, the blinding key twice,
  before and after `unload` the same. These are copies in third-party crates (`bip39`,
  `pbkdf2`, the `SecretKey` of secp256k1, which has no `Drop` that wipes) and in the frames
  of `load_words` itself. No test asserts it: a scan of the stack is not a property a test
  can hold on every build. It is the next work of this row.
- **The copies of the model.** The model keeps the words of a key in plain `String`s
  (`rust/model`: `recover_text`, the action `Mnemonic`, which calls `forget_words` by setting
  those variables, not by wiping them). Measured in the scratch: after the words were typed on
  the recover screen and the session was let go, 3 blocks of 76 bytes let go hold the words
  whole. `rust/model` was another lane's in this window; this is the other part of the row
  that stays.
  - *Follow-up of 2026-12-12 (branch `sec/lock-and-zeroize`).* This part is closed and
    tested: `Var` wipes its text where it is when it is let go (`impl Drop for Var` and
    `impl Drop for Val`, `rust/model/src/lib.rs`), and the wipe lets go of the PIN, the
    passphrase and the words the model held. `rust/model/tests/no_byte_left.rs` takes the
    measurement above as its test: no block let go holds the words typed on the recover
    screen, those of a model let go of, or those of a wipe, nor the PIN of an action; with
    the wipes disabled, each of its five tests fails. Not in it: the text of an `Action`
    (the caller's), and the text of a screen the device drew (the session keeps the last
    screens drawn). The `partial` of the row still names this part: it is the ledger's to
    narrow.
- **What the instrument keeps, and looks for.** A whole secret, or its first 256 bytes, in
  one block: a fragment of one in another block is not looked for. The latest 64 blocks a
  thread let go that hold a secret or sit at a place named: a byte left in an older one is
  not read. A test asserts that none was let go of the dump (`Freed::evicted()` is 0), so a
  path that made more than 64 such blocks before the test looks is seen as far as it goes,
  and not read past that.
- **Answers handed out.** What the wallet gives the host (an xpub, a signature, a descriptor)
  is a copy of the host's, and wiping it is the host's work. The tests do not look at it.
- **The seed** is never a field of the wallet: it is on the stack only (above).
- **The memory of the board.** The allocator of the instrument is not the allocator of the
  firmware (`embassy-stm32`'s, on the SDRAM), and nothing was dumped on the board: that a
  dump of the SDRAM after a wipe holds no byte of the key is for the bench to say. The line
  of the firmware that calls `session::reset` has no test of the host either: it is one line,
  and a reset is seen on the board only.
- One finding on the way, not a key: the test mnemonic of the stories (`abandon` eleven
  times and `about`) is in the compiled `Spec` itself, in 13 blocks let go un-wiped with the
  session. That is test material, published in the stories; it is why the tests of this unit
  make a key of their own.


## 3. The entropy of the chip, whole or not at all (`INV.entropy-whole-or-none`)

**The invariant.** A key the device makes comes from the entropy of the chip, whole or not at
all: a generator without a clock, one that reports an error, or one that gives a word of
zeroes refuses the key, instead of giving words that are not random.

**Where it lives now.** `rust/board/device/src/entropy.rs`: the decision, on what a generator
says of itself. `Registers` is what the firmware gives: `status()` (one word is ready, a seed
error, a clock error), `data()` (the word), `ticks()` (a clock that runs), `restart()`.
`Generator<R>` waits for a word at most `WORD_WAIT` ticks, reads the status before the word
and again after it, refuses a word of zeroes, gives out nothing of the first word after a
start, and on any refusal starts over and lets the next fill take fresh words alone. A fill
is whole or not at all: one that stops leaves the buffer as zeros, and answers `false`.
`rust/board/firmware/src/entropy.rs` is the adapter on the registers of the RNG now, and does
as it did, with one thing added: a fill that stops wipes what had come into the buffer. What
the device says of the generator is the `entropy` field of `!identity`, and it is said once,
at boot.

The tests of the module drive registers a script writes (`Scripted`: a status and a word per
reading, a clock that runs by a step). The tests of the chain
(`rust/board/device/tests/entropy_whole_or_none.rs`) put the generator behind the wallet, as
the firmware does, and ask for a key.


### The property holds

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 4
test entropy::tests::an_error_that_comes_after_the_word_refuses_it ok
test entropy::tests::a_word_that_is_ready_and_not_zeroes_is_entropy ok
test entropy::tests::a_word_of_zeroes_is_not_entropy ok
test entropy::tests::an_error_is_refused_before_its_word ok
test entropy::tests::asked_while_it_is_asked_it_refuses ok
test entropy::tests::nothing_asked_is_nothing_refused ok
test entropy::tests::the_first_word_after_the_start_is_not_given_out ok
test entropy::tests::a_group_short_of_four_takes_the_first_bytes_of_a_word ok
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ok
test entropy::tests::a_generator_without_a_clock_is_refused_in_bounded_time ok
test entropy::tests::a_generator_that_did_not_come_up_refuses_for_good ok
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ok
test result: ok. 12 passed; 0 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
```

```text
$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 4
test a_key_is_not_made_from_a_word_of_zeroes ok
test a_key_is_not_made_from_a_generator_that_gives_no_word ok
test a_key_is_not_made_from_a_generator_that_reports_an_error ok
test after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone ok
test result: ok. 4 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
```

### The property is broken

Each break is one edit of `rust/board/device/src/entropy.rs` in the copy. The two commands
are run for each, the tests of the module and those of the chain; the output of the chain is
shown where one of its tests failed.

**`u3_zero_word_taken`: `word` gives a word of zeroes out as entropy.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::a_word_of_zeroes_is_not_entropy ... FAILED
thread 'entropy::tests::a_word_of_zeroes_is_not_entropy' panicked at device/src/entropy.rs:371:9:
assertion `left == right` failed: and not entropy
  left: Ok(0)
 right: Err(ZeroWord)
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 1 s]

$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 3
test a_key_is_not_made_from_a_word_of_zeroes ... FAILED
thread 'a_key_is_not_made_from_a_word_of_zeroes' panicked at device/tests/entropy_whole_or_none.rs:200:5:
assertion `left == right` failed
  left: Ok("abandon abandon abandon dust captain baby mass dust captain baby mass dwarf")
 right: Err("error: Device has no source of entropy")
test result: FAILED. 3 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
[exit 101, 1 s]
```

**`u3_error_not_refused`: the error is not looked at before the word is taken.** The tests
of the module see it (the word was read beside an error). The chain does not, by itself: a
generator whose status says an error and no word ready still gives no word, and a status that
says both, as the script has it, is refused after the word instead. Each check has its test;
the chain holds with either one.

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::an_error_is_refused_before_its_word ... FAILED
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ... FAILED
thread 'entropy::tests::an_error_is_refused_before_its_word' panicked at device/src/entropy.rs:352:9:
assertion failed: registers.given.is_empty()
thread 'entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone' panicked at device/src/entropy.rs:445:9:
the second group finds the error
test result: FAILED. 10 passed; 2 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_error_after_not_refused`: the error is not looked at after the word is taken.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::an_error_that_comes_after_the_word_refuses_it ... FAILED
thread 'entropy::tests::an_error_that_comes_after_the_word_refuses_it' panicked at device/src/entropy.rs:361:9:
assertion `left == right` failed
  left: Ok(305419896)
 right: Err(Reported)
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]

$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 3
test a_key_is_not_made_from_a_generator_that_reports_an_error ... FAILED
thread 'a_key_is_not_made_from_a_generator_that_reports_an_error' panicked at device/tests/entropy_whole_or_none.rs:187:5:
assertion `left == right` failed: a word read just before an error makes no key
  left: Ok("captain baby mass grid creek often baby mass dust primary fetch prize")
 right: Err("error: Device has no source of entropy")
test result: FAILED. 3 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_waits_twice`: a word is waited for twice `WORD_WAIT`.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::a_generator_without_a_clock_is_refused_in_bounded_time ... FAILED
thread 'entropy::tests::a_generator_without_a_clock_is_refused_in_bounded_time' panicked at device/src/entropy.rs:339:9:
the wait is 100001 ticks
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_waits_for_ever`: the deadline never passes.** On the board the firmware would hang;
the registers of the script, asked for ever, fail the test in words.

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::a_generator_that_did_not_come_up_refuses_for_good ... FAILED
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ... FAILED
test entropy::tests::a_generator_without_a_clock_is_refused_in_bounded_time ... FAILED
thread 'entropy::tests::a_generator_that_did_not_come_up_refuses_for_good' panicked at device/src/entropy.rs:274:13:
the generator asks its registers for ever: 3200001 readings
thread 'entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing' panicked at device/src/entropy.rs:274:13:
the generator asks its registers for ever: 3200001 readings
thread 'entropy::tests::a_generator_without_a_clock_is_refused_in_bounded_time' panicked at device/src/entropy.rs:274:13:
the generator asks its registers for ever: 3200001 readings
test result: FAILED. 9 passed; 3 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.04s
[exit 101, 0 s]
```

**`u3_partial_fill_left`: a fill that stops keeps the words that had come in the buffer.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ... FAILED
test entropy::tests::asked_while_it_is_asked_it_refuses ... FAILED
test entropy::tests::a_generator_that_did_not_come_up_refuses_for_good ... FAILED
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ... FAILED
thread 'entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone' panicked at device/src/entropy.rs:449:9:
assertion `left == right` failed
  left: [34, 34, 34, 34, 170, 170, 170, 170]
 right: [0, 0, 0, 0, 0, 0, 0, 0]
thread 'entropy::tests::asked_while_it_is_asked_it_refuses' panicked at device/src/entropy.rs:491:9:
assertion `left == right` failed
  left: Some((false, [170, 170, 170, 170]))
 right: Some((false, [0, 0, 0, 0]))
thread 'entropy::tests::a_generator_that_did_not_come_up_refuses_for_good' panicked at device/src/entropy.rs:409:9:
assertion `left == right` failed: nothing stays of a refused fill
  left: [170, 170, 170, 170]
 right: [0, 0, 0, 0]
thread 'entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing' panicked at device/src/entropy.rs:424:9:
assertion `left == right` failed: the word that came before the stop is not left in the buffer
  left: [34, 34, 34, 34, 170, 170, 170, 170]
 right: [0, 0, 0, 0, 0, 0, 0, 0]
test result: FAILED. 8 passed; 4 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_not_started_over`: after a refusal the generator is not started over, and the next fill goes on where the other stopped.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ... FAILED
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ... FAILED
thread 'entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone' panicked at device/src/entropy.rs:451:9:
assertion `left == right` failed: one came in the fill, then the error; the start-over discarded one
  left: [286331153, 572662306]
 right: [286331153, 572662306, 858993459]
thread 'entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing' panicked at device/src/entropy.rs:427:9:
assertion `left == right` failed: started over at its making, and once more for the next time it is asked
  left: 1
 right: 2
test result: FAILED. 10 passed; 2 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]

$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 3
test after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone ... FAILED
thread 'after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone' panicked at device/tests/entropy_whole_or_none.rs:226:5:
assertion `left == right` failed: the key is the one made of the four fresh words alone
  left: "creek office smoke mass dust captain fetch primary fever creek office slow"
 right: "dust captain baby primary fetch primary office smoke grid roof tape use"
test result: FAILED. 3 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_first_word_given_out`: the start gives out its first word.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::a_generator_that_did_not_come_up_refuses_for_good ... FAILED
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ... FAILED
test entropy::tests::a_group_short_of_four_takes_the_first_bytes_of_a_word ... FAILED
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ... FAILED
test entropy::tests::nothing_asked_is_nothing_refused ... FAILED
test entropy::tests::the_first_word_after_the_start_is_not_given_out ... FAILED
thread 'entropy::tests::a_generator_that_did_not_come_up_refuses_for_good' panicked at device/src/entropy.rs:405:9:
assertion `left == right` failed
  left: Ok(())
 right: Err(NoWord)
thread 'entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing' panicked at device/src/entropy.rs:422:9:
assertion failed: !generator.fill(&mut bytes)
thread 'entropy::tests::a_group_short_of_four_takes_the_first_bytes_of_a_word' panicked at device/src/entropy.rs:389:9:
assertion `left == right` failed
  left: [17, 17, 17, 17, 34, 34]
 right: [34, 34, 34, 34, 51, 51]
thread 'entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone' panicked at device/src/entropy.rs:447:9:
the second group finds the error
thread 'entropy::tests::nothing_asked_is_nothing_refused' panicked at device/src/entropy.rs:398:9:
assertion `left == right` failed
  left: []
 right: [286331153]
thread 'entropy::tests::the_first_word_after_the_start_is_not_given_out' panicked at device/src/entropy.rs:380:9:
assertion failed: generator.fill(&mut bytes)
test result: FAILED. 6 passed; 6 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]

$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 3
test after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone ... FAILED
thread 'after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone' panicked at device/tests/entropy_whole_or_none.rs:226:5:
assertion `left == right` failed: the key is the one made of the four fresh words alone
  left: "creek office smoke mass dust captain fetch primary fever creek office slow"
 right: "dust captain baby primary fetch primary office smoke grid roof tape use"
test result: FAILED. 3 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u3_fill_says_it_filled`: a fill that stopped answers `true`.** The buffer is zeros,
and the wallet makes a key of it. This is the break the chain test of a generator that gives
no word sees: with the generator answering `false`, that key is refused before the chain
looks at why.

```text
$ (in rust/board) cargo host-test -p specte-device --lib entropy -j 3
test entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone ... FAILED
test entropy::tests::asked_while_it_is_asked_it_refuses ... FAILED
test entropy::tests::a_generator_that_did_not_come_up_refuses_for_good ... FAILED
test entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing ... FAILED
thread 'entropy::tests::after_a_fill_that_stopped_the_next_takes_fresh_words_alone' panicked at device/src/entropy.rs:449:9:
the second group finds the error
thread 'entropy::tests::asked_while_it_is_asked_it_refuses' panicked at device/src/entropy.rs:492:9:
assertion `left == right` failed
  left: Some((true, [0, 0, 0, 0]))
 right: Some((false, [0, 0, 0, 0]))
thread 'entropy::tests::a_generator_that_did_not_come_up_refuses_for_good' panicked at device/src/entropy.rs:409:9:
assertion failed: !generator.fill(&mut bytes)
thread 'entropy::tests::a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing' panicked at device/src/entropy.rs:424:9:
assertion failed: !generator.fill(&mut bytes)
test result: FAILED. 8 passed; 4 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]

$ (in rust/board) cargo host-test -p specte-device --test entropy_whole_or_none -j 3
test a_key_is_not_made_from_a_generator_that_gives_no_word ... FAILED
test a_key_is_not_made_from_a_generator_that_reports_an_error ... FAILED
test a_key_is_not_made_from_a_word_of_zeroes ... FAILED
test after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone ... FAILED
thread 'a_key_is_not_made_from_a_generator_that_gives_no_word' panicked at device/tests/entropy_whole_or_none.rs:143:5:
assertion `left == right` failed
  left: Ok("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
 right: Err("error: Device has no source of entropy")
thread 'a_key_is_not_made_from_a_generator_that_reports_an_error' panicked at device/tests/entropy_whole_or_none.rs:157:5:
assertion `left == right` failed
  left: Ok("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
 right: Err("error: Device has no source of entropy")
thread 'a_key_is_not_made_from_a_word_of_zeroes' panicked at device/tests/entropy_whole_or_none.rs:200:5:
assertion `left == right` failed
  left: Ok("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
 right: Err("error: Device has no source of entropy")
thread 'after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone' panicked at device/tests/entropy_whole_or_none.rs:221:5:
assertion `left == right` failed
  left: Ok("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
 right: Err("error: Device has no source of entropy")
test result: FAILED. 0 passed; 4 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
[exit 101, 0 s]
```

### What is not covered

- **What `!identity` says of the generator is said at boot.** A generator that stops later
  in the session is not reported there: the key is refused, and the generator started over.
  A word of zeroes met in a fill is refused in the same way, and never said: `start` looks at
  whether a word is ready, not at the word, and after a refusal in a fill the state is that
  of the start-over.
- **The registers themselves.** What the RNG of the chip says and gives exists on the board
  only; the firmware's adapter is the one place the tests do not reach. In particular: that
  `WORD_WAIT` ticks are 50 ms is the clock of the chip's; that the first word after a reset is
  not good is what the firmware assumed before (#108) and the decision keeps.
- **A clock that does not run.** `ticks()` that returns the same number for ever is a wait
  for ever. No test holds it: it is a property of the adapter, which the board has. The
  bounded time is measured on a clock that runs, as `ticks()` is asked to.
- **The wallet alone.** The wallet refuses a key without a source and a fill that says it
  did not fill (`a_new_key_needs_a_source_and_a_count_of_bip39`, and the test of the session
  in `timed.rs`); the tests of the chain close the way between the two.
- **`getrandom`** is not in the tests of the device crate: the device takes `specte-crypto`
  without its `std` features there.


## 5. The framebuffer is read from inside the SDRAM (`INV.framebuffer-inside-sdram`)

**The invariant.** `!fb` reads the framebuffer only from inside the SDRAM: an address from
the register that would wrap, or a length that runs past the end, is an error, and nothing
outside is ever read.

**Where it lives now.** `rust/board/device/src/frame.rs`: `inside(geometry, sdram)` says
whether the framebuffer lies inside, and how many bytes it covers; `read(geometry, sdram,
from_raw)` calls the closure that makes the slice only after `inside` said so, and gives it
the base and that count. Both count in numbers wider than the registers and than a pointer:
nothing wraps. The firmware reads the registers of the display controller as before, and
gives the closure that makes the slice from the base the register has.


### The property holds

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 4
test frame::tests::a_run_may_cross_the_end_of_a_row ok
test frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side ok
test frame::tests::a_geometry_of_numbers_too_big_is_refused_not_wrapped ok
test frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read ok
test frame::tests::the_framebuffer_of_the_board_is_inside_the_sdram_whole ok
test frame::tests::a_framebuffer_inside_the_sdram_is_read_whole_and_only_it ok
test frame::tests::a_frame_is_never_empty_on_the_wire ok
test frame::tests::what_cannot_be_read_is_refused_in_words ok
test frame::tests::the_lines_are_a_header_then_parts_from_1_and_the_pixels_come_back ok
test frame::tests::a_part_holds_whole_records_and_one_more_when_full ok
test frame::tests::base64_is_the_standard_one_at_every_length ok
test frame::tests::a_run_counts_its_length_and_changes_shape_twice ok
test result: ok. 12 passed; 0 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
```

Five tests are this unit's (`the_framebuffer_of_the_board_is_inside_the_sdram_whole`,
`a_framebuffer_outside_the_sdram_is_an_error_whatever_side`,
`nothing_of_a_framebuffer_outside_the_sdram_is_read`,
`a_framebuffer_inside_the_sdram_is_read_whole_and_only_it`,
`a_geometry_of_numbers_too_big_is_refused_not_wrapped`); the seven others were there.
The SDRAM is taken as the BSP brings it up (16 MiB from `0xC000_0000`), and the layer as the
display controller of the board has it (ARGB8888, a pitch of 1920 bytes, 800 lines).

### The property is broken

Each break is one edit of `rust/board/device/src/frame.rs` in the copy.

**`u5_past_the_end_read`: the end of the SDRAM is not looked at.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side ... FAILED
test frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read ... FAILED
thread 'frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side' panicked at device/src/frame.rs:552:13:
assertion `left == right` failed: Geometry { base: 3236466689, width: 480, lines: 800, pitch: 1920, pixel_format: 0, background: 0 }
  left: Ok(1536000)
 right: Err("a framebuffer of 1536000 bytes at 0xc0e89001 is not inside the SDRAM")
thread 'frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read' panicked at device/src/frame.rs:575:13:
test result: FAILED. 10 passed; 2 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 1 s]
```

**`u5_before_the_sdram_read`: the start of the SDRAM is not looked at.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side ... FAILED
test frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read ... FAILED
thread 'frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side' panicked at device/src/frame.rs:552:13:
assertion `left == right` failed: Geometry { base: 3221225471, width: 480, lines: 800, pitch: 1920, pixel_format: 0, background: 0 }
  left: Ok(1536000)
 right: Err("a framebuffer of 1536000 bytes at 0xbfffffff is not inside the SDRAM")
thread 'frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read' panicked at device/src/frame.rs:575:13:
test result: FAILED. 10 passed; 2 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u5_length_counted_in_32_bits`: the length is `pitch * lines` counted as the registers are wide, so that 65536 times 65536 is nothing.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side ... FAILED
test frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read ... FAILED
thread 'frame::tests::a_framebuffer_outside_the_sdram_is_an_error_whatever_side' panicked at device/src/frame.rs:552:13:
assertion `left == right` failed: Geometry { base: 3221225472, width: 480, lines: 65536, pitch: 65536, pixel_format: 0, background: 0 }
  left: Ok(0)
 right: Err("a framebuffer of 4294967296 bytes at 0xc0000000 is not inside the SDRAM")
thread 'frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read' panicked at device/src/frame.rs:575:13:
test result: FAILED. 10 passed; 2 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u5_slice_before_the_check`: `read` asks for the slice before `inside` said yes.** The
closure of the test records what it is asked for: the base and the count, in hexadecimal.

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read ... FAILED
thread 'frame::tests::nothing_of_a_framebuffer_outside_the_sdram_is_read' panicked at device/src/frame.rs:578:9:
the slice was asked for: [(bfffffff, 177000), (c0e89001, 177000), (c0e89000, 177000), (c1000000, 177000), (ffffff00, 177000), (c0000000, 177000), (ffff0000, 177000)]
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u5_one_byte_more`: `read` asks `from_raw` for one byte more than `inside` said.** For a framebuffer that ends at the last byte of the SDRAM, that byte is outside.

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::a_framebuffer_inside_the_sdram_is_read_whole_and_only_it ... FAILED
thread 'frame::tests::a_framebuffer_inside_the_sdram_is_read_whole_and_only_it' panicked at device/src/frame.rs:591:13:
assertion `left == right` failed
  left: (3221225472, 1536001)
 right: (3221225472, 1536000)
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u5_last_byte_not_inside`: the last byte of the SDRAM is not taken for SDRAM: a framebuffer that ends there is refused.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::the_framebuffer_of_the_board_is_inside_the_sdram_whole ... FAILED
thread 'frame::tests::the_framebuffer_of_the_board_is_inside_the_sdram_whole' panicked at device/src/frame.rs:543:9:
assertion `left == right` failed
  left: Err("a framebuffer of 1536000 bytes at 0xc0e89000 is not inside the SDRAM")
 right: Ok(1536000)
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u5_check_wraps`: the check of a dump counts `width * 4` as the registers are wide, which panics on a width that does not fit.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib frame:: -j 3
test frame::tests::a_geometry_of_numbers_too_big_is_refused_not_wrapped ... FAILED
thread 'frame::tests::a_geometry_of_numbers_too_big_is_refused_not_wrapped' panicked at device/src/frame.rs:89:8:
test result: FAILED. 11 passed; 1 failed; 0 ignored; 0 measured; 98 filtered out; finished in 0.00s
[exit 101, 0 s]
```

### What is not covered

- **The registers.** That the controller's registers hold the geometry of the board (a pitch
  of 1920 bytes, 800 lines, the framebuffer at the start of the SDRAM) is the BSP's, and
  what they say is read on the board only. The decision is on the geometry, whatever gave it.
- **The slice itself.** `from_raw` is the firmware's: the tests give one that reads a `Vec`
  of the host, or records and reads nothing. That the SDRAM is there to be read is checked
  at boot (`sdram_init`, `test_quick`), before anything is drawn.
- **A 32-bit host.** The board is a 32-bit target; the host is 64-bit. The arithmetic is
  the same on both (`u128`), but the run where `pitch * lines` overflows a `usize` is the
  board's, which has no test here.


## 6. A CRC unit that disagrees is no identity (`INV.identity-refused-when-the-unit-disagrees`)

**The invariant.** When the CRC unit of the chip disagrees with its software model, the board
says that it cannot say which image it runs, and no host takes its figure for an identity.

**Where it lives now.** `rust/board/device/src/identity.rs`: `verdict(unit_gave, identity,
ms)` takes what the unit answered on the example of the manual, and the image read (or why
it could not be), and says what the board may publish: `ImageSaid::json` is the line. A unit
that disagrees makes `image` an error and no figure, with `image_unit: FAIL`; a unit that
agrees publishes the identity it read. Nothing of `ImageSaid` is public, and the line gives
a figure only of a unit that agrees, whatever it holds: it is made by `verdict` alone. The
firmware checks the unit first, as before, and only a unit that agrees reads the image.

**The line of `!identity` changes** on a unit that disagrees:

```text
before  "image": {"bytes": 701234, "crc32": "0x0123abcd"}, "image_unit": "FAIL"
after   "image": {"error": "the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs"}, "image_unit": "FAIL"
```

That is not a board the bench never saw: the image of `66d823a` built at `opt-level = 2`
failed the check of the unit at every boot (`rust/board/README.md`, "Traps"), before a
barrier was put after the reset of the unit.

**A defect of this branch, found by the review and fixed here.** The boot report sends its
lines through a buffer of 160 bytes, and leaves out a piece that does not fit whole. The
line above is longer: on a board whose unit disagrees, the boot report would have said
`image: ` and nothing else. The line is now built by `ImageSaid::boot_line`, in a buffer of
`identity::LINE_BYTES` bytes, the function the firmware calls; a test holds that the longest
line fits there.

`image_ms` is what it was on a good board: how long the image took the unit. When no image
was read it is 0.

The tools that read the line, none of them changed here (`rust/board/tools/` is the bench's):

- `hw_worker.py` (302, 350): `identity["image"]["crc32"]` against the image's. A board
  without a figure is one that runs something else: its flash is read whole and kept, the
  image is written up to twice, and if it still does not say the figure the tool gives up and
  leaves the board alone (350-374).
- `journey.py` (1222-1228): the check `unit_agrees_with_the_model` reads `image_unit`; the
  check of the image reads `bytes` and `crc32` through `.get`, and fails with the error said.
- `commands.py` (565-580): the report takes `image` as it comes, compares `bytes` and
  `crc32` through `.get`, and raises "the board does not run …" with the error in it. At
  line 522, `report['image']['crc32']` is read without `.get`: on the new line of a unit that
  disagrees it would raise `KeyError` where the three others say it in words. It is the
  report of a board that fails the check of the unit at every boot, which the bench saw once;
  it is named here for whoever owns the tools.
- `firmware.py` computes the figure of an image file; it does not read the line.
- Outside `rust/board/tools/`, three read the line too, all through `.get`, and none breaks
  on the new one: `tools/manifest.py` (349, 539), `tools/obligations.py` (440),
  `tools/timings.py` (258).


### The property holds

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 4
test identity::tests::only_the_crc_of_the_example_as_the_unit_reads_it_passes ok
test identity::tests::the_crc_is_the_one_of_the_manual ok
test identity::tests::the_image_ends_where_the_initial_values_do ok
test identity::tests::the_image_is_read_as_the_file_lays_it_out ok
test identity::tests::the_identity_is_said_in_hex ok
test identity::tests::a_unit_that_agrees_and_a_flash_it_cannot_measure_is_an_error_not_a_figure ok
test identity::tests::a_unit_that_agrees_with_the_model_says_its_image ok
test identity::tests::the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds ok
test identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said ok
test identity::tests::a_unit_that_disagrees_with_the_model_is_no_identity ok
test result: ok. 10 passed; 0 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
```

Six tests are this unit's (`a_unit_that_disagrees_with_the_model_is_no_identity`,
`a_unit_that_agrees_with_the_model_says_its_image`,
`a_unit_that_agrees_and_a_flash_it_cannot_measure_is_an_error_not_a_figure`,
`only_the_crc_of_the_example_as_the_unit_reads_it_passes`,
`the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds`,
`the_boot_line_of_the_image_fits_whole_whatever_the_unit_said`); the four others were there.

### The property is broken

Each break is one edit of `rust/board/device/src/identity.rs` in the copy, except the first,
which is two: since the line gives no figure of a unit that disagrees, publishing one needs
the verdict to keep it and the line to print it.

**`u6_figure_beside_fail`: the verdict keeps the figure a unit that disagrees read, and the line prints what it holds: `image_unit: FAIL` with a figure beside it, the line of `0dd30f2`.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 3
test identity::tests::a_unit_that_disagrees_with_the_model_is_no_identity ... FAILED
test identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said ... FAILED
test identity::tests::the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds ... FAILED
thread 'identity::tests::a_unit_that_disagrees_with_the_model_is_no_identity' panicked at device/src/identity.rs:273:9:
assertion `left == right` failed
  left: Null
 right: String("the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs")
thread 'identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said' panicked at device/src/identity.rs:325:9:
assertion failed: longest.contains(CANNOT_SAY)
thread 'identity::tests::the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds' panicked at device/src/identity.rs:295:9:
assertion `left == right` failed
  left: Null
 right: String("the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs")
test result: FAILED. 7 passed; 3 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u6_never_checked`: the unit is never checked against the model.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 3
test identity::tests::only_the_crc_of_the_example_as_the_unit_reads_it_passes ... FAILED
test identity::tests::a_unit_that_disagrees_with_the_model_is_no_identity ... FAILED
test identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said ... FAILED
thread 'identity::tests::only_the_crc_of_the_example_as_the_unit_reads_it_passes' panicked at device/src/identity.rs:357:9:
assertion failed: !verdict(0x0376_e6e7, Ok(figure()), 0).unit_agrees
thread 'identity::tests::a_unit_that_disagrees_with_the_model_is_no_identity' panicked at device/src/identity.rs:270:9:
assertion failed: !said.unit_agrees
thread 'identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said' panicked at device/src/identity.rs:325:9:
assertion failed: longest.contains(CANNOT_SAY)
test result: FAILED. 7 passed; 3 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u6_always_refuses`: the verdict refuses whatever the unit gave: a unit that agrees gets no identity.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 3
test identity::tests::a_unit_that_agrees_and_a_flash_it_cannot_measure_is_an_error_not_a_figure ... FAILED
test identity::tests::a_unit_that_agrees_with_the_model_says_its_image ... FAILED
test identity::tests::only_the_crc_of_the_example_as_the_unit_reads_it_passes ... FAILED
thread 'identity::tests::a_unit_that_agrees_and_a_flash_it_cannot_measure_is_an_error_not_a_figure' panicked at device/src/identity.rs:346:9:
assertion `left == right` failed
  left: Object {"error": String("the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs")}
 right: Object {"error": String("the linker's marks are outside the flash")}
thread 'identity::tests::a_unit_that_agrees_with_the_model_says_its_image' panicked at device/src/identity.rs:336:9:
assertion `left == right` failed
  left: Object {"error": String("the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs")}
 right: Object {"bytes": Number(700084), "crc32": String("0x12345678")}
thread 'identity::tests::only_the_crc_of_the_example_as_the_unit_reads_it_passes' panicked at device/src/identity.rs:359:9:
assertion failed: verdict(agreed(), Ok(figure()), 0).unit_agrees
test result: FAILED. 7 passed; 3 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u6_line_trusts_what_it_holds`: the line prints the figure it holds, whoever agreed.**
Made by `verdict`, nothing holds a figure beside a refusal; the test makes one by hand.

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 3
test identity::tests::the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds ... FAILED
thread 'identity::tests::the_line_gives_no_figure_of_a_unit_that_disagrees_whatever_it_holds' panicked at device/src/identity.rs:295:9:
assertion `left == right` failed
  left: Null
 right: String("the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs")
test result: FAILED. 9 passed; 1 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
[exit 101, 0 s]
```

**`u6_line_cut`: the line of the image is built in 160 bytes, as many as the console of the firmware keeps.**

```text
$ (in rust/board) cargo host-test -p specte-device --lib identity:: -j 3
test identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said ... FAILED
thread 'identity::tests::the_boot_line_of_the_image_fits_whole_whatever_the_unit_said' panicked at device/src/identity.rs:321:13:
the line does not fit: image: {"image":{"error":"the CRC unit of the chip disagrees with its software model: the board cannot say which image it runs"},"image_ms":18446744073709551615,"image_unit":"FAIL"}
test result: FAILED. 9 passed; 1 failed; 0 ignored; 0 measured; 100 filtered out; finished in 0.00s
[exit 101, 0 s]
```

### What is not covered

- **The unit.** A CRC unit that disagrees is made by what the tests give `verdict`; the chip
  makes its own, on the board. That the firmware publishes `verdict`'s line is seen at the
  next run on the board: `image_unit` is `PASS` there, and `image` the figure the tools
  compute from the same file.
- **A host that takes a figure for an identity.** The invariant names no host; what the
  tools of the bench do with the line is above. Nothing under `rust/board/tools/` was run.


## The ledger

`port/ledger.json` names the tests above in `proof` for the four rows, and
`tools/obligations.py --write` gives `port/obligations.json` and
`docs/coordination/OBLIGATIONS.md` from it. The four rows are in course, not closed: each
keeps a `partial` that says what stays, as the three sections above do (the registers for 3
and 5, the unit for 6, the lock, the stack and the copies of the model for 4).

## For the board

The firmware changes, so the image of the union is the one to run. What it must show:

- **Unit 3.** `!identity` says `"entropy":"stm32-rng"` at boot. A key made on the device has
  words (the journeys `generate`, `again` and `reset`). On a board whose generator gave no
  word in 50 ms, or reported an error, at boot, `!identity` says which (`the generator gives
  no word`, `the generator reports an error`). A generator that stops later, or gives a word
  of zeroes, is not reported: the key is refused, and the wallet's error is on the panel.
  A regression: no `entropy` in `!identity`, a key of words that repeat, or a board that
  hangs waiting for the generator.
- **Unit 4.** On a device with a key loaded, `!wipe` answers the acknowledgement with
  `"wiping":true`; `quit` and `!reset` answer their acknowledgement; and the boot banner
  comes again after each. Nothing on the console can show a byte left: that is for a dump of
  the SDRAM after a wipe, which is the bench's to read. A regression: the board does not
  come back, or `!identity` is not what it was after a key was loaded and let go.
- **Unit 5.** `!fb` answers the header (`"base":"0xc0000000"`, `"lines":800`, `"pitch":1920`,
  `"w":480`, `"pf":0`), then the parts from 1, then the acknowledgement with the count of
  parts; `tools/fb.py` decodes it to the image of the panel. A regression: an error where
  the dump was (`a framebuffer of … bytes at 0x… is not inside the SDRAM`), a fault of the
  bus, or a dump that is not the panel.
- **Unit 6.** `!identity` says `"image":{"bytes":…,"crc32":"0x…"}` with `"image_unit":"PASS"`,
  and the figure is that of `tools/firmware.py` for the image flashed; the boot report says
  the same line after `image: `. On a board whose unit disagrees, `image` is the error above
  and no figure is in the line, and the boot report says so whole. A regression:
  `image_unit: FAIL` with a figure beside it, an `image` without `bytes`, or a boot report
  whose `image:` line is cut.

What would show a regression among what exists: the journeys `identity`, `generate`, `again`
and `reset` of `tools/journey.py` (the check `unit_agrees_with_the_model` and the check of
the image in `identity`); the table of the host's commands (`tools/commands.py`, which
refuses a board that does not run the image, and its rows that make a key); the stories of a
wipe of the recorded suite; the screenshot journeys that decode `!fb`.

## The reviews

Before the pull request was called done, a reader apart (a subagent) read the diff against
the brief, twice: once the branch, once the answer to the first reading. No finding blocked.
Each was fixed here, or is written in the pull request.

**The first reading.**

1. The boot line of a unit that disagrees was cut by the buffer of the console (above,
   unit 6): fixed, with the test that holds it.
2. Four tests named as proof in the ledger were failed by no recorded break: each has one
   now (`u3_fill_says_it_filled`, `u5_one_byte_more`, `u5_last_byte_not_inside`,
   `u6_always_refuses`), and the three tests of the instrument and the control of the dump
   have theirs (`u4_instrument_blind`, `u4_instrument_head_only`,
   `u4_eviction_not_counted`).
3. A break that hung (`u3_waits_for_ever`) is a test that fails in words now.
4. The call of the firmware that lets the session go before the reset had no test: the reset
   goes through `session::reset`, which the device tests read.
5. `entropy` is a field of `!identity`, not of `!status`: said right in three places.
6. The dump says when it lets a kept block go, and every test of the key asserts it does
   not; what it looks for is said (unit 4, "what is not covered").
7. The line of the image is made by `verdict` alone, and gives no figure beside a refusal
   whatever it holds.
8. Two comments said what was not so: fixed.

**The second reading, of the answer to the first.**

1. The body of the pull request was stale: written again from this record, with the checks
   run at the head.
2. "For the board" said more of the generator than the firmware does: it says at boot what
   the generator is, and nothing later (unit 3, "what is not covered").
3. The test of the reset read the dump while it was still armed: the dump is stopped first.
4. The line of the boot report is built in the device crate (`ImageSaid::boot_line`), the
   function the firmware calls: the test holds what runs.
5. `image_ms` is 0 when no image was read, whoever refused it.
6. The limits of the scripts are per script, and looser than they were (64 waits of
   readings): said right.
7. Three readers of the line outside `rust/board/tools/` are in the list (unit 6).
8. **The gate runs none of it.** `tools/gate.sh` runs `cargo test` in `rust/` alone, and
   `rust/board` is a workspace of its own: 23 of the 28 proofs the ledger names for the four
   invariants (all those of units 3, 5 and 6, and the device tests of 4) run by hand only.
   The gate judges the work, so it is the owner's to change: #192 asks for it.

For the owner, outside this branch, found on the way by the second reading: the panic
handler of the firmware halts for ever (`wfi`), and a session with a key loaded stays alive
in the SDRAM with it until the chip is reset; and the `touch:` line of the boot report is
built in 64 bytes, where the line that says the controller does not answer is 68 by the
reading's count.
