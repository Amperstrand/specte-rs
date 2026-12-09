//! specte-rs wallet spike: the wallet stack (`specte-wallet`) on a Cortex-M4 without std,
//! linked for the STM32F469I-DISCO and run in QEMU through semihosting.
//!
//! One operation per command line argument (`-semihosting-config arg=<operation>`), `all` for
//! the sequence in which a device signs a transaction, `list` for the names. The binary built
//! with `--no-default-features` has no wallet: it is the floor the stack is measured against.
//! Each operation prints one line:
//! `name | heap live | heap peak | allocations | largest allocation | allocations over 1 KiB |
//! stack depth | result`.
#![no_std]
#![no_main]

extern crate alloc;

mod mcu;
#[cfg(feature = "wallet")]
mod ops;

fn app_main() -> ! {
    // The operation: the QEMU `arg=` text, else the text the binary was built for
    // (`WALLET_PROBE_OP=all cargo build ...`), else `all`. QEMU 8.2 answers SYS_GETARGS
    // with an empty string, hence the build-time choice.
    let mut buffer = [0u8; 32];
    let length = mcu::args(&mut buffer);
    let built_in = option_env!("WALLET_PROBE_OP").unwrap_or("all").as_bytes();
    let operation = if length > 0 { &buffer[..length] } else { built_in };
    let failures = match operation {
        #[cfg(not(feature = "wallet"))]
        _ => {
            mcu::reset();
            mcu::report("floor", Ok(alloc::string::String::from("no wallet in this binary")));
            0
        }
        #[cfg(feature = "wallet")]
        other => ops::run(other),
    };
    let usage = mcu::heap();
    mcu::write(alloc::format!(
        "exit: heap live {} peak {} of {}\n",
        usage.live,
        usage.peak,
        mcu::HEAP_SIZE
    ).as_bytes());
    mcu::exit(failures.min(125))
}
