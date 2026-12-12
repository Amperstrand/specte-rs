use core::cell::RefCell;

use critical_section::Mutex;
use embassy_executor::InterruptExecutor;
use embassy_stm32::dma;
use embassy_stm32::gpio::{Input, Pull};
use embassy_stm32::interrupt::{self, InterruptExt, Priority};
use embassy_stm32::sdmmc::sd::{Addressable, CmdBlock, DataBlock, StorageDevice};
use embassy_stm32::sdmmc::{self, Sdmmc};
use embassy_stm32::time::Hertz;
use embassy_stm32::{bind_interrupts, peripherals, Peri};
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::signal::Signal;
use embassy_time::{with_timeout, Duration, Instant};
use specte_card::BlockDevice;
use specte_device::slot::{
    CardSaid, Client, DriverError, Host, Mailbox, Reply, Request, Shared, SlotError, Worker,
    BLOCK_BYTES,
};
use static_cell::StaticCell;
use stm32_metapac::interrupt as irq_handler;

const CARD_BUS_FREQ: Hertz = Hertz::mhz(24);
const DATA_TRANSFER_TIMEOUT_CLOCKS: u32 = 12_000_000;
const WORKER_ACQUIRE_TIMEOUT: Duration = Duration::from_millis(2500);
const WORKER_IO_TIMEOUT: Duration = Duration::from_millis(1500);

bind_interrupts!(struct SdioIrqs {
    SDIO => sdmmc::InterruptHandler<peripherals::SDIO>;
    DMA2_STREAM3 => dma::InterruptHandler<peripherals::DMA2_CH3>;
});

static CARD_EXECUTOR: InterruptExecutor = InterruptExecutor::new();
static MAILBOX: Mutex<RefCell<Mailbox>> = Mutex::new(RefCell::new(Mailbox::new()));
static DETECT: Mutex<RefCell<Option<Input<'static>>>> = Mutex::new(RefCell::new(None));
static WORKER_SIGNAL: Signal<CriticalSectionRawMutex, ()> = Signal::new();

#[irq_handler]
unsafe fn CAN2_TX() {
    CARD_EXECUTOR.on_interrupt();
}

#[derive(Clone, Copy)]
struct StaticMailbox;

impl Shared for StaticMailbox {
    fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
        critical_section::with(|cs| f(&mut MAILBOX.borrow_ref_mut(cs)))
    }
}

struct BoardHost;

impl Host for BoardHost {
    fn present(&self) -> bool {
        detect_present()
    }

    fn now_us(&self) -> u64 {
        Instant::now().as_micros()
    }

    fn wake_worker(&self) {
        WORKER_SIGNAL.signal(());
    }

    fn wait(&self) {
        cortex_m::asm::wfe();
    }
}

pub fn detect_present() -> bool {
    critical_section::with(|cs| {
        DETECT
            .borrow_ref(cs)
            .as_ref()
            .is_some_and(|pin| pin.is_low())
    })
}

fn map_error(err: sdmmc::Error) -> SlotError {
    let mapped = match err {
        sdmmc::Error::Timeout => DriverError::Timeout,
        sdmmc::Error::SoftwareTimeout => DriverError::SoftwareTimeout,
        sdmmc::Error::UnsupportedCardVersion => DriverError::UnsupportedCardVersion,
        sdmmc::Error::UnsupportedCardType => DriverError::UnsupportedCardType,
        sdmmc::Error::UnsupportedVoltage => DriverError::UnsupportedVoltage,
        sdmmc::Error::Crc => DriverError::Crc,
        sdmmc::Error::NoCard => DriverError::NoCard,
        sdmmc::Error::BusWidth => DriverError::BusWidth,
        sdmmc::Error::BadClock => DriverError::BadClock,
        sdmmc::Error::SignalingSwitchFailed => DriverError::SignalingSwitchFailed,
        sdmmc::Error::Underrun => DriverError::Underrun,
        sdmmc::Error::StBitErr => DriverError::StBitErr,
        _ => DriverError::Timeout,
    };
    SlotError::Driver(mapped)
}

#[embassy_executor::task]
async fn card_task(
    mut sdmmc: Sdmmc<'static>,
    cmd_block: &'static mut CmdBlock,
    data_block: &'static mut DataBlock,
) {
    let worker = Worker::new(StaticMailbox);
    let mut storage = StorageDevice::new_uninit_sd_card(&mut sdmmc);
    let mut acquired = false;

    loop {
        WORKER_SIGNAL.wait().await;
        while let Some(job) = worker.take(&mut *data_block) {
            let (reply, has_read) = match job.request {
                Request::Acquire => {
                    match with_timeout(
                        WORKER_ACQUIRE_TIMEOUT,
                        storage.reacquire(cmd_block, CARD_BUS_FREQ),
                    )
                    .await
                    {
                        Ok(Ok(())) => {
                            acquired = true;
                            let blocks = storage.card().size() / (BLOCK_BYTES as u64);
                            (Reply::Acquired { blocks }, false)
                        }
                        Ok(Err(err)) => {
                            acquired = false;
                            (Reply::Err(map_error(err)), false)
                        }
                        Err(_) => {
                            acquired = false;
                            (Reply::Err(SlotError::Timeout), false)
                        }
                    }
                }
                Request::Release => {
                    acquired = false;
                    stm32_metapac::SDIO
                        .power()
                        .modify(|w| w.set_pwrctrl(0));
                    (Reply::Ok, false)
                }
                Request::Read { block } => {
                    if !acquired {
                        (Reply::Err(SlotError::NotAcquired), false)
                    } else {
                        match with_timeout(
                            WORKER_IO_TIMEOUT,
                            storage.read_block(block, data_block),
                        )
                        .await
                        {
                            Ok(Ok(())) => (Reply::ReadOk, true),
                            Ok(Err(err)) => (Reply::Err(map_error(err)), false),
                            Err(_) => (Reply::Err(SlotError::Timeout), false),
                        }
                    }
                }
                Request::Write { block } => {
                    if !acquired {
                        (Reply::Err(SlotError::NotAcquired), false)
                    } else {
                        match with_timeout(
                            WORKER_IO_TIMEOUT,
                            storage.write_block(block, data_block),
                        )
                        .await
                        {
                            Ok(Ok(())) => (Reply::Ok, false),
                            Ok(Err(err)) => (Reply::Err(map_error(err)), false),
                            Err(_) => (Reply::Err(SlotError::Timeout), false),
                        }
                    }
                }
            };
            let read_slice: Option<&[u8; BLOCK_BYTES]> = if has_read {
                Some(&*data_block)
            } else {
                None
            };
            worker.finish(job.id, reply, read_slice);
            cortex_m::asm::sev();
        }
    }
}

pub struct Pins {
    pub sdio: Peri<'static, peripherals::SDIO>,
    pub dma: Peri<'static, peripherals::DMA2_CH3>,
    pub clk: Peri<'static, peripherals::PC12>,
    pub cmd: Peri<'static, peripherals::PD2>,
    pub d0: Peri<'static, peripherals::PC8>,
    pub d1: Peri<'static, peripherals::PC9>,
    pub d2: Peri<'static, peripherals::PC10>,
    pub d3: Peri<'static, peripherals::PC11>,
    pub detect: Peri<'static, peripherals::PG2>,
}

pub struct BoardSlot {
    client: Client<StaticMailbox, BoardHost>,
}

impl BoardSlot {
    pub fn probe(&mut self) -> CardSaid {
        CardSaid::probe(&mut self.client)
    }
}

impl BlockDevice for BoardSlot {
    type Error = SlotError;

    fn present(&mut self) -> bool {
        self.client.present()
    }

    fn acquire(&mut self) -> Result<(), Self::Error> {
        self.client.acquire().map(|_| ())
    }

    fn release(&mut self) {
        self.client.release();
    }

    fn block_size(&self) -> u32 {
        BLOCK_BYTES as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        self.client.blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.client.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.client.write(block, from)
    }
}

pub fn start(pins: Pins) -> BoardSlot {
    let detect = Input::new(pins.detect, Pull::Up);
    critical_section::with(|cs| {
        *DETECT.borrow_ref_mut(cs) = Some(detect);
    });

    let mut cfg = sdmmc::Config::default();
    cfg.data_transfer_timeout = DATA_TRANSFER_TIMEOUT_CLOCKS;
    let sdmmc = Sdmmc::new_4bit(
        pins.sdio,
        pins.dma,
        SdioIrqs,
        pins.clk,
        pins.cmd,
        pins.d0,
        pins.d1,
        pins.d2,
        pins.d3,
        cfg,
    );

    static CMD_BLOCK: StaticCell<CmdBlock> = StaticCell::new();
    static DATA_BLOCK: StaticCell<DataBlock> = StaticCell::new();
    let cmd_block = CMD_BLOCK.init(CmdBlock::new());
    let data_block = DATA_BLOCK.init(DataBlock::new());

    interrupt::CAN2_TX.set_priority(Priority::P8);
    let spawner = CARD_EXECUTOR.start(interrupt::CAN2_TX);
    spawner.spawn(card_task(sdmmc, cmd_block, data_block).expect("card_task token"));

    BoardSlot {
        client: Client::new(StaticMailbox, BoardHost),
    }
}
