//! The hardware-free half of the GM65 scanner glue: the baud ladder over any async UART
//! with a baud-switch hook, starting continuous scanning with the board's policy, and
//! turning each read of the driver into [`News`] for the console loop.
//!
//! Nothing here knows the board's UART, its timers, or its channel: the firmware keeps
//! those in `firmware/src/gm65.rs` (`BaudUart`, the settle and post-error delays, and the
//! embassy channel) so that host tests can run this exact glue against `gm65-scanner`'s
//! virtual module on its virtual clock (`device/tests/gm65_glue.rs`).

use alloc::vec::Vec;

use embedded_io_async::{Read, Write};
use gm65_scanner::driver::BaudSwitch;
use gm65_scanner::{
    init_scanner_multi_baud, Gm65ScannerAsync, ScanPolicy, ScannerDriver, ScannerError,
    ScannerModel,
};

use crate::ScannerSaid;

/// What the task of the scanner tells the loop of the console.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum News {
    /// The ladder is over: what the scanner is.
    Said(ScannerSaid),
    /// A frame the scanner read, without the end of line the module sends with it.
    Frame(Vec<u8>),
    /// A code longer than the reader holds was let go of: the reader reads on.
    TooLong,
    /// An error of the UART of the scanner: the driver reads on.
    UartError,
}

/// The model of the module as the line of the console and `!status` name it.
fn model(model: ScannerModel) -> &'static str {
    match model {
        ScannerModel::Gm65 => "GM65",
        ScannerModel::M3Y => "M3Y",
        ScannerModel::Generic => "a generic module",
        ScannerModel::Unknown => "a module of no known model",
    }
}

/// What went wrong, as the line of the console says it (`ScannerError` has no `&'static
/// str`, and a `String` would stay in the heap for as long as the device runs).
fn went_wrong(error: ScannerError) -> &'static str {
    match error {
        ScannerError::Timeout => "the module did not answer in time",
        ScannerError::InvalidResponse => "the module answered what is not a response of the GM65",
        ScannerError::ConfigFailed => "the module did not take its settings",
        ScannerError::UartError => "an error of the UART",
        ScannerError::NotDetected => "nothing answered where the scanner would be",
        ScannerError::NotInitialized => "the module was not initialized",
        ScannerError::BufferOverflow => "a code longer than the reader holds",
        ScannerError::Cancelled => "the read was cancelled",
    }
}

/// The ladder of the crate, then the policy that reads without end: what the scanner is,
/// and the scanner where it reads. The policy is the one the module of micronuts reads
/// with on this board: continuous, the aim light on while it reads, the buzzer off.
///
/// The firmware puts this future on the heap (`Box::pin`): its state machine is as large
/// as the buffer of the reader several times over, it runs for seconds at the boot, and a
/// task keeps what it holds for as long as the device runs.
pub async fn bring_up<U>(uart: U) -> (ScannerSaid, Option<Gm65ScannerAsync<U>>)
where
    U: Read + Write + BaudSwitch,
{
    let failed = match init_scanner_multi_baud(uart).await {
        Ok((mut scanner, found)) => {
            return match scanner.start_scanning(ScanPolicy::SilentContinuous).await {
                Ok(()) => (
                    ScannerSaid::Reading {
                        model: model(found),
                    },
                    Some(scanner),
                ),
                Err(error) => (ScannerSaid::DidNotAnswer(went_wrong(error)), None),
            };
        }
        Err(failed) => failed,
    };
    // the scanner goes out of scope with the UART in it: on the board the HAL turns the
    // interrupt of the UART off when both of its halves are gone
    let (error, _scanner) = failed.into_parts();
    let said = match error {
        ScannerError::NotDetected => ScannerSaid::Absent,
        error => ScannerSaid::DidNotAnswer(went_wrong(error)),
    };
    (said, None)
}

/// Read the next answer of the scanner and tell it as [`News`]: a frame without its end
/// of line, a code longer than the reader holds (by the overflow count of the crate, while
/// the reader keeps going), or an error of the UART.
pub async fn next_news<U>(scanner: &mut Gm65ScannerAsync<U>) -> News
where
    U: Read + Write,
{
    let overflows = scanner.overflows();
    match scanner.read_scan().await {
        Some(frame) => News::Frame(frame),
        // A code longer than the buffer of the reader: the crate lets the rest of it
        // go and reads on (Amperstrand/gm65-scanner#120); the scan stays open as it
        // was. The count of the crate says that it was this and not an error of the
        // UART, which the driver answers the same way.
        None if scanner.overflows() != overflows => News::TooLong,
        // an error of the UART: the driver reads on, and so does the caller
        None => News::UartError,
    }
}
