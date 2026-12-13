//! The scanner of the camera host: a GM65 on USART6 (PG14 sends, PG9 receives, 115200 8N1),
//! through the crate of the organization for the module (`gm65-scanner`).
//!
//! The crate owns the protocol, the ladder of the bauds that finds a module which is not
//! where the host listens (115200, then the 9600 of its factory settings, then the 57600
//! an M3Y keeps), and the read path that lets the responses a command leaked go of a
//! frame. The firmware owns what is of the board alone: the UART with its pins, the task
//! the ladder runs in, and the hand-over of every frame to what the device does with it
//! (`specte_device::scanner`, tested on the host).
//!
//! The ladder runs apart from the boot, in [`task`]: it takes seconds, about seven when
//! nothing is where the scanner would be, and a board without the rig boots as it did.
//! The loop of the console hears what the scanner is once the ladder is over
//! ([`News::Said`]) and reads every frame from the same channel ([`News::Frame`]). Where
//! the module is not there, or does not start, the task ends: the ladder runs again at
//! the next boot (`!reset` starts the chip over).

use alloc::boxed::Box;
use alloc::vec::Vec;

use embassy_stm32::usart::{self, BufferedUart};
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::channel::{Channel, Receiver};
use embassy_time::{Duration, Timer};
use embedded_io_async::{ErrorType, Read, Write};
use gm65_scanner::driver::BaudSwitch;
use gm65_scanner::{
    init_scanner_multi_baud, Gm65ScannerAsync, ScanPolicy, ScannerDriver, ScannerError,
    ScannerModel, ScannerState,
};
use specte_device::ScannerSaid;

/// The module wants a moment after the UART comes up before it answers (micronuts, on the
/// same board and the same module, waits as long).
const SETTLE: Duration = Duration::from_millis(500);
/// How long the task waits after an error of the UART before it reads again: an error
/// that stays would turn the loop into one that never waits.
const AFTER_UART_ERROR: Duration = Duration::from_millis(50);

/// How many frames and pieces of news wait for the loop of the console while it answers
/// a line. A frame that comes when the channel is full is let go of: the loop is busy
/// with something else, and the module reads the code again.
const NEWS_DEPTH: usize = 4;

/// From the task of the scanner to the loop of the console.
static NEWS: Channel<CriticalSectionRawMutex, News, NEWS_DEPTH> = Channel::new();

/// Where the loop of the console hears the scanner.
pub fn news() -> Receiver<'static, CriticalSectionRawMutex, News, NEWS_DEPTH> {
    NEWS.receiver()
}

/// What the task of the scanner tells the loop of the console.
pub enum News {
    /// The ladder is over: what the scanner is.
    Said(ScannerSaid),
    /// A frame the scanner read, without the end of line the module sends with it.
    Frame(Vec<u8>),
    /// A code longer than the reader holds was let go of: the reader was started again.
    TooLong,
    /// An error of the UART of the scanner: the driver reads on.
    UartError,
}

/// The UART of the scanner with the hook the ladder needs to change its baud. A type of
/// its own: neither the trait of the crate nor the UART of the HAL is this crate's.
struct BaudUart(BufferedUart<'static>);

impl ErrorType for BaudUart {
    type Error = usart::Error;
}

impl Read for BaudUart {
    async fn read(&mut self, buf: &mut [u8]) -> Result<usize, Self::Error> {
        self.0.read(buf).await
    }
}

impl Write for BaudUart {
    async fn write(&mut self, buf: &[u8]) -> Result<usize, Self::Error> {
        self.0.write(buf).await
    }

    async fn flush(&mut self) -> Result<(), Self::Error> {
        self.0.flush().await
    }
}

impl BaudSwitch for BaudUart {
    fn set_baud(&mut self, baud: u32) -> bool {
        self.0.set_baudrate(baud).is_ok()
    }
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
/// The one who calls it puts it on the heap: its state machine is as large as the buffer
/// of the reader several times over, it runs for seconds at the boot and after a code too
/// long, and a task keeps what it holds for as long as the device runs.
async fn bring_up(
    uart: BufferedUart<'static>,
) -> (ScannerSaid, Option<Gm65ScannerAsync<BaudUart>>) {
    let failed = match init_scanner_multi_baud(BaudUart(uart)).await {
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
    // the scanner goes out of scope with the UART in it: the HAL turns the interrupt of the
    // UART off when both of its halves are gone
    let (error, _scanner) = failed.into_parts();
    let said = match error {
        ScannerError::NotDetected => ScannerSaid::Absent,
        error => ScannerSaid::DidNotAnswer(went_wrong(error)),
    };
    (said, None)
}

/// Read codes without end and hand each one to the loop of the console.
#[embassy_executor::task]
pub async fn task(uart: BufferedUart<'static>) {
    let news = NEWS.sender();
    Timer::after(SETTLE).await;
    let (said, scanning) = Box::pin(bring_up(uart)).await;
    let _ = news.send(News::Said(said)).await;
    let Some(mut scanning) = scanning else {
        return;
    };
    loop {
        match scanning.read_scan().await {
            Some(frame) => {
                let _ = news.try_send(News::Frame(frame));
            }
            // A code longer than the buffer of the reader fills it, and from then the
            // driver of the crate reads nothing more: `ScannerCore::handle_scan_byte`
            // refuses every byte while the buffer is full and nothing clears it. The
            // reader is made anew over the same UART, which drains what is left of the
            // code and starts reading again. The crate is asked to let such a code go of
            // itself (Amperstrand/gm65-scanner#119); then this arm goes.
            None if scanning.state() == ScannerState::Error(ScannerError::BufferOverflow) => {
                let _ = news.try_send(News::TooLong);
                let (uart, ..) = scanning.into_parts();
                let (said, again) = Box::pin(bring_up(uart.0)).await;
                let _ = news.send(News::Said(said)).await;
                let Some(again) = again else {
                    return;
                };
                scanning = again;
            }
            // an error of the UART: the driver reads on, and so does the task
            None => {
                let _ = news.try_send(News::UartError);
                Timer::after(AFTER_UART_ERROR).await;
            }
        }
    }
}
