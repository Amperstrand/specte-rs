//! The scanner of the camera host: a GM65 on USART6 (PG14 sends, PG9 receives, 115200 8N1),
//! through the crate of the organization for the module (`gm65-scanner`).
//!
//! The crate owns the protocol, the ladder of the bauds that finds a module which is not
//! where the host listens (115200, then the 9600 of its factory settings, then the 57600
//! an M3Y keeps), and the read path, which lets the responses a command leaked go of a
//! frame and a code too long for the reader go of itself. `specte_device::gm65` owns the
//! hardware-free glue over any async UART with [`BaudSwitch`] (the ladder, the continuous
//! policy, and the telling of each answer as [`News`]), tested on the host against a
//! virtual module. The firmware keeps only what is of the board: the UART of the HAL with
//! its pins, the settle and post-error timers, and the channel to the console loop.
//!
//! The ladder runs apart from the boot, in [`task`]: where nothing is where the scanner
//! would be, the ladder's timeouts add up to 6.3 s (6.8 s with the 0.5 s settle; not
//! measured on a board), and a board without the rig boots as it did.
//! The loop of the console hears what the scanner is once the ladder is over
//! ([`News::Said`]) and reads every frame from the same channel ([`News::Frame`]). Where
//! the module is not there, or does not start, the task ends: the ladder runs again at
//! the next boot (`!reset` starts the chip over).

use alloc::boxed::Box;

use embassy_stm32::usart::{self, BufferedUart};
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::channel::{Channel, Receiver};
use embassy_time::{Duration, Timer};
use embedded_io_async::{ErrorType, Read, Write};
use gm65_scanner::driver::BaudSwitch;
pub use specte_device::gm65::News;
use specte_device::gm65::{bring_up, next_news};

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

/// Read codes without end and hand each one to the loop of the console.
#[embassy_executor::task]
pub async fn task(uart: BufferedUart<'static>) {
    let news = NEWS.sender();
    Timer::after(SETTLE).await;
    let (said, scanning) = Box::pin(bring_up(BaudUart(uart))).await;
    let _ = news.send(News::Said(said)).await;
    let Some(mut scanning) = scanning else {
        return;
    };
    loop {
        let item = next_news(&mut scanning).await;
        let uart_error = matches!(item, News::UartError);
        let _ = news.try_send(item);
        if uart_error {
            Timer::after(AFTER_UART_ERROR).await;
        }
    }
}
