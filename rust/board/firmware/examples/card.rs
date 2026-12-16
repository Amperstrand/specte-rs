//! The card for the board: `specte-card` built and linked where `target_os` is `none`, over
//! a block device in memory, with the memory layout of the firmware (`memory.x`). Built by
//! hand and measured, and never flashed: the firmware does not use the card and does not
//! depend on `specte-card`; the feature `card-proof` brings it in, for this example alone.
//!
//! ```text
//! cargo build --release -p specte-board --features card-proof --example card
//! arm-none-eabi-size "$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/examples/card"
//! ```
//!
//! Every call of the seam goes through `dyn Storage`, so that nothing of the card is cut
//! from the binary as unused. Run on the board, it leaves in `SAID` what the calls
//! answered: 0 where each answered what it should, the number of the first step that did
//! not, and `u32::MAX` where it panicked.

#![no_std]
#![no_main]

extern crate alloc;

use alloc::string::ToString;
use alloc::vec;
use alloc::vec::Vec;
use core::ops::Range;
use core::panic::PanicInfo;
use core::sync::atomic::{AtomicU32, Ordering};

use cortex_m::asm::wfi;
use cortex_m_rt::entry;
use linked_list_allocator::LockedHeap;
use specte_card::{BlockDevice, Fat, Stream};
use specte_model::{Entry, Storage, StorageError};
// linked for the interrupt vectors of the chip alone, which `cortex-m-rt` looks for
use stm32_metapac as _;

/// The card in memory: 256 KiB, in blocks of 512 bytes.
const CARD_BYTES: usize = 256 * 1024;
const BLOCK: usize = 512;
/// What the card asks of the heap.
const HEAP_BYTES: usize = 16 * 1024;

#[global_allocator]
static ALLOCATOR: LockedHeap = LockedHeap::empty();

static mut CARD: [u8; CARD_BYTES] = [0; CARD_BYTES];
static mut HEAP: [u8; HEAP_BYTES] = [0; HEAP_BYTES];

/// What the calls answered.
#[no_mangle]
static SAID: AtomicU32 = AtomicU32::new(u32::MAX);

/// A call on the card in memory that cannot be: there is no other failure it has.
#[derive(Debug)]
enum Fault {
    PastTheEnd,
}

/// The place of a block of the card.
fn place(block: u64) -> Result<Range<usize>, Fault> {
    let at = usize::try_from(block)
        .ok()
        .and_then(|block| block.checked_mul(BLOCK))
        .ok_or(Fault::PastTheEnd)?;
    at.checked_add(BLOCK)
        .ok_or(Fault::PastTheEnd)
        .map(|end| at..end)
}

/// A card as the board holds one in its slot: whole blocks, read and written in place.
struct Memory {
    held: &'static mut [u8],
}

impl BlockDevice for Memory {
    type Error = Fault;

    fn block_size(&self) -> u32 {
        BLOCK as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        Ok((self.held.len() / BLOCK) as u64)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        into.copy_from_slice(self.held.get(place(block)?).ok_or(Fault::PastTheEnd)?);
        Ok(())
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.held
            .get_mut(place(block)?)
            .ok_or(Fault::PastTheEnd)?
            .copy_from_slice(from);
        Ok(())
    }
}

/// A slot with no card in it.
struct Empty;

impl BlockDevice for Empty {
    type Error = Fault;

    fn present(&mut self) -> bool {
        false
    }

    fn block_size(&self) -> u32 {
        BLOCK as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        Err(Fault::PastTheEnd)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        let _ = (block, into);
        Err(Fault::PastTheEnd)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        let _ = (block, from);
        Err(Fault::PastTheEnd)
    }
}

/// 0 where every call answered what it should; else the number of the first step that
/// did not.
fn prove() -> u32 {
    let file: Vec<u8> = (0..9000).map(|at| (at % 251) as u8).collect();
    let mut step = 0;
    macro_rules! holds {
        ($what:expr) => {{
            step += 1;
            if !($what) {
                return step;
            }
        }};
    }
    // SAFETY: the card is used from this function alone, which takes the only reference to it.
    let held = unsafe {
        core::slice::from_raw_parts_mut(core::ptr::addr_of_mut!(CARD).cast(), CARD_BYTES)
    };
    let mut device = Memory { held };
    holds!(fatfs::format_volume(
        &mut Stream::new(&mut device),
        fatfs::FormatVolumeOptions::new()
    )
    .is_ok());
    let mut fat = Fat::new(device);
    let card: &mut dyn Storage = &mut fat;
    holds!(card.present());
    holds!(card.list() == Ok(Vec::new()));
    holds!(card.exists("Default.json") == Ok(false));
    holds!(card.write("Default.json", &file) == Ok(()));
    holds!(card.exists("default.json") == Ok(true));
    holds!(card.read("Default.json") == Ok(file.clone()));
    holds!(
        card.list()
            == Ok(vec![Entry {
                name: "Default.json".to_string(),
                directory: false,
                size: file.len() as u32
            }])
    );
    holds!(card.remove("Default.json") == Ok(()));
    holds!(card.exists("Default.json") == Ok(false));
    let mut fat = Fat::new(Empty);
    let empty: &mut dyn Storage = &mut fat;
    holds!(!empty.present());
    holds!(empty.list() == Err(StorageError::Absent));
    holds!(empty.write("Default.json", &file) == Err(StorageError::Absent));
    0
}

#[entry]
fn main() -> ! {
    // SAFETY: the heap is given its memory once, before anything allocates, and no other
    // reference to it is taken.
    unsafe {
        let heap =
            core::slice::from_raw_parts_mut(core::ptr::addr_of_mut!(HEAP).cast(), HEAP_BYTES);
        ALLOCATOR.lock().init(heap.as_mut_ptr(), heap.len());
    }
    let said = prove();
    SAID.store(said, Ordering::Relaxed);
    loop {
        wfi();
    }
}

#[panic_handler]
fn panic(_: &PanicInfo) -> ! {
    SAID.store(u32::MAX, Ordering::Relaxed);
    loop {
        wfi();
    }
}
