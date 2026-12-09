//! Bare-metal scaffolding of the probe binary: reset vector, a counting free-list heap,
//! semihosting console, and the stack high-water mark. No cortex-m-rt: the vector table is
//! written in link_probe.ld, as in the device-ui-stack spike.
//!
//! The heap counters are read after each operation. The probe takes no interrupt and runs
//! one thread, so relaxed order is enough. Every counter is a count of what the allocator
//! was asked for: `realloc` goes through the trait's default (a new allocation, a copy, a
//! free), as it would for any firmware that wraps its allocator this way.
#![allow(clippy::missing_safety_doc)]

use alloc::string::{String, ToString};
use core::alloc::{GlobalAlloc, Layout};
use core::ptr::{addr_of, read_volatile, write_volatile};
use core::sync::atomic::{AtomicUsize, Ordering::Relaxed};

use embedded_alloc::Heap;

/// Heap of the probe: 64 KiB of SRAM, or 4 MiB elsewhere with the feature `heap-4m`.
#[cfg(not(feature = "heap-4m"))]
pub const HEAP_SIZE: usize = 64 * 1024;
#[cfg(feature = "heap-4m")]
pub const HEAP_SIZE: usize = 4 * 1024 * 1024;

/// Bytes below the stack pointer that `stack_mark` fills with its pattern, or less where the
/// stack of the link is smaller: the window never reaches `.bss` (the heap and its counters
/// live there).
pub const STACK_WINDOW: usize = 96 * 1024;

const MARK: u32 = 0xa5a5_a5a5;

#[cfg_attr(feature = "heap-4m", link_section = ".heap")]
#[used]
static mut HEAP_SPACE: [u8; HEAP_SIZE] = [0; HEAP_SIZE];

static HEAP: Heap = Heap::empty();

/// The probe takes no interrupt: a critical section is empty.
struct Nothing;

critical_section::set_impl!(Nothing);

unsafe impl critical_section::Impl for Nothing {
    unsafe fn acquire() {}

    unsafe fn release(_: ()) {}
}

struct Counting;

static LIVE: AtomicUsize = AtomicUsize::new(0);
static PEAK: AtomicUsize = AtomicUsize::new(0);
static ALLOCS: AtomicUsize = AtomicUsize::new(0);
static LARGEST: AtomicUsize = AtomicUsize::new(0);
static OVER_1K: AtomicUsize = AtomicUsize::new(0);
static CYCLES_AT_RESET: AtomicUsize = AtomicUsize::new(0);

fn note(size: usize) {
    let live = LIVE.fetch_add(size, Relaxed) + size;
    PEAK.fetch_max(live, Relaxed);
    ALLOCS.fetch_add(1, Relaxed);
    LARGEST.fetch_max(size, Relaxed);
    if size > 1024 {
        OVER_1K.fetch_add(1, Relaxed);
    }
}

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let pointer = HEAP.alloc(layout);
        if !pointer.is_null() {
            note(layout.size());
        }
        pointer
    }

    unsafe fn dealloc(&self, pointer: *mut u8, layout: Layout) {
        LIVE.fetch_sub(layout.size(), Relaxed);
        HEAP.dealloc(pointer, layout);
    }
}

#[global_allocator]
static ALLOC: Counting = Counting;

/// What the allocator did since `reset` or the start.
#[derive(Clone, Copy)]
pub struct Usage {
    /// Bytes handed out and not freed.
    pub live: usize,
    /// The most bytes handed out at once.
    pub peak: usize,
    /// Number of allocations.
    pub allocs: usize,
    /// Size of the largest allocation.
    pub largest: usize,
    /// Allocations above 1 KiB (a secp256k1 context is one).
    pub over_1k: usize,
}

pub fn heap() -> Usage {
    Usage {
        live: LIVE.load(Relaxed),
        peak: PEAK.load(Relaxed),
        allocs: ALLOCS.load(Relaxed),
        largest: LARGEST.load(Relaxed),
        over_1k: OVER_1K.load(Relaxed),
    }
}

/// Starts a new measurement: the peak, the counts and the stack pattern start from here.
pub fn reset() {
    PEAK.store(LIVE.load(Relaxed), Relaxed);
    ALLOCS.store(0, Relaxed);
    LARGEST.store(0, Relaxed);
    OVER_1K.store(0, Relaxed);
    CYCLES_AT_RESET.store(cycles() as usize, Relaxed);
    stack_mark();
}

/// DWT cycle counter, for the run on the board: QEMU does not implement the DWT and
/// reads zero. Off unless the feature `dwt` is on.
pub fn cycles() -> u32 {
    #[cfg(feature = "dwt")]
    {
        // SAFETY: the debug watchpoint trace unit of the Cortex-M4: enable it, then read the
        // cycle counter. Writing an unmapped address on an emulator that lacks the unit
        // would fault, hence the feature.
        unsafe {
            write_volatile(0xe000_edfcusize as *mut u32, 0x0100_0000);
            let mut control = read_volatile(0xe000_1000usize as *const u32);
            control |= 1;
            write_volatile(0xe000_1000usize as *mut u32, control);
            write_volatile(0xe000_1004usize as *mut u32, 0);
            read_volatile(0xe000_1004usize as *const u32)
        }
    }
    #[cfg(not(feature = "dwt"))]
    0
}

extern "C" {
    static _sstack: u8; // lowest address of the stack: the end of `.bss`
}

/// The addresses `stack_mark` fills: below the stack pointer, above `.bss`.
fn window() -> core::ops::Range<usize> {
    let probe = 0u32;
    let top = &probe as *const u32 as usize;
    (top - STACK_WINDOW).max(addr_of!(_sstack) as usize + 64)..top
}

/// Fills the stack below the stack pointer with the pattern. Never inlined: the address it
/// takes as the top of the marked range must lie in this function's own frame, below
/// everything its caller still uses.
#[inline(never)]
pub fn stack_mark() {
    for address in window().step_by(4) {
        // SAFETY: RAM between the stack pointer and the end of `.bss`.
        unsafe { write_volatile(address as *mut u32, MARK) };
    }
}

/// The deepest the stack has gone since the last `stack_mark`, in bytes (to within the
/// few bytes the two functions themselves use). Never inlined, as `stack_mark`.
#[inline(never)]
pub fn stack_used() -> usize {
    let range = window();
    for address in range.clone().step_by(4) {
        // SAFETY: as `stack_mark`.
        if unsafe { read_volatile(address as *const u32) } != MARK {
            return range.end - address;
        }
    }
    0
}

/// The line of one operation: what the allocator and the stack did since `reset`, and
/// the operation's own result. Returns 1 for a failed operation.
pub fn report(name: &str, note: Result<String, String>) -> usize {
    let usage = heap();
    let stack = stack_used();
    let text = match &note {
        Ok(text) => text.clone(),
        Err(text) => alloc::format!("FAIL {text}"),
    };
    write(alloc::format!(
        "{name} | live {} | peak {} | allocs {} | largest {} | over1k {} | stack {} | cycles {} | {}\n",
        usage.live,
        usage.peak,
        usage.allocs,
        usage.largest,
        usage.over_1k,
        stack,
        cycles() as usize - CYCLES_AT_RESET.load(Relaxed),
        text
    ).as_bytes());
    note.is_err() as usize
}

fn semihost(operation: usize, parameter: usize) -> usize {
    let mut result = 0usize;
    // SAFETY: the ARM semihosting trap; it touches no register but r0 and r1.
    unsafe {
        core::arch::asm!(
            "bkpt #0xAB",
            in("r0") operation,
            in("r1") parameter,
            lateout("r0") result,
            options(nostack, preserves_flags)
        );
    }
    result
}

/// SYS_WRITE0 (0x04): the text, copied behind a NUL. QEMU prints it on its stderr and its
/// log; lines of the probe are far shorter than the buffer.
pub fn write(bytes: &[u8]) {
    static BUFFER: [AtomicUsize; 128] = [const { AtomicUsize::new(0) }; 128];
    let length = bytes.len().min(BUFFER.len() * 4 - 1);
    for (index, word) in BUFFER.iter().enumerate() {
        let mut value = 0usize;
        for offset in 0..4 {
            let at = index * 4 + offset;
            if at < length {
                value |= (bytes[at] as usize) << (8 * offset);
            }
        }
        word.store(value, Relaxed);
    }
    semihost(0x04, BUFFER.as_ptr() as usize);
}

/// SYS_GETARGS (0x08): the `arg=` of `-semihosting-config`, into the buffer. The number
/// of bytes copied (zero when the text does not fit).
pub fn args(buffer: &mut [u8]) -> usize {
    let block = [buffer.as_mut_ptr() as usize, buffer.len()];
    let length = semihost(0x08, block.as_ptr() as usize);
    if length > buffer.len() { 0 } else { length }
}

/// SYS_EXIT_EXTENDED (0x20) with ADP_Stopped_ApplicationExit: QEMU leaves with `code` as its
/// status. (The plain SYS_EXIT of the 32-bit semihosting carries no code.)
pub fn exit(code: usize) -> ! {
    let block = [0x2_0026usize, code];
    semihost(0x20, block.as_ptr() as usize);
    loop {
        core::hint::spin_loop();
    }
}

/// Where a fault happened: the frame the CPU stacked (r0 r1 r2 r3 r12 lr pc xpsr, in hex),
/// then exit 108.
#[no_mangle]
extern "C" fn HardFault() -> ! {
    let stacked: *const u32;
    // SAFETY: reading the stack pointer special register.
    unsafe {
        core::arch::asm!("mrs {}, msp", out(reg) stacked, options(nomem, nostack, preserves_flags));
        write(b"hard fault: r0 r1 r2 r3 r12 lr pc xpsr\n");
        for at in 0..8 {
            write(alloc::format!("{:08x} ", core::ptr::read(stacked.add(at))).as_bytes());
        }
    }
    write(b"\n");
    exit(108)
}

#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    if let Some(at) = info.location() {
        write(b"panic at ");
        write(at.file().as_bytes());
        write(b":");
        write(at.line().to_string().as_bytes());
        write(b": ");
        write(at.column().to_string().as_bytes());
        write(b"\n");
    }
    let usage = heap();
    write(alloc::format!("heap at panic: live {} peak {} allocs {}\n", usage.live, usage.peak, usage.allocs).as_bytes());
    exit(101)
}

// Symbols from link_probe.ld.
extern "C" {
    static _sidata: u8; // .data load address (flash)
    static _sdata: u8; // .data start (ram)
    static _edata: u8; // .data end (ram)
    static _sbss: u8; // .bss start
    static _ebss: u8; // .bss end
}

/// Reset handler: the vector table in link_probe.ld points here.
#[no_mangle]
pub extern "C" fn Reset() -> ! {
    // SAFETY: the link script symbols are defined as addresses, so their own address is
    // their value; nothing else runs while the sections are set up.
    unsafe {
        let mut src = addr_of!(_sidata) as usize;
        let mut dst = addr_of!(_sdata) as usize;
        let data_end = addr_of!(_edata) as usize;
        while dst < data_end {
            write_volatile(dst as *mut u32, read_volatile(src as *const u32));
            src += 4;
            dst += 4;
        }
        let mut p = addr_of!(_sbss) as usize;
        let bss_end = addr_of!(_ebss) as usize;
        while p < bss_end {
            write_volatile(p as *mut u32, 0);
            p += 4;
        }
        HEAP.init(addr_of!(HEAP_SPACE) as usize, HEAP_SIZE);
        // One use of the critical section keeps its implementation in the link with LTO.
        critical_section::with(|_| ());
    }
    crate::app_main()
}
