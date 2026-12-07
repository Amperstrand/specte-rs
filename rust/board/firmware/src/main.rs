//! specte-board: specte-rs on the STM32F469I-DISCO board.
//!
//! What this binary proves first (milestone 1a): it boots through clocks, SDRAM and
//! display, draws a diagnostic screen on the panel, reports on the ST-LINK virtual COM
//! port (USART3: PB10 sends, PB11 receives, 115200 8N1), and turns a touch into a
//! pointer event: a crosshair on the panel and a line on the console.
//!
//! The device side that touches no hardware lives in `specte-device` and is tested on
//! the host. This crate only wires hardware. SDRAM holds the panel first (the LTDC scans
//! it from address zero of SDRAM) and the heap behind it.

#![no_std]
#![no_main]

extern crate alloc;

use core::fmt::Write as _;
use core::sync::atomic::{AtomicBool, Ordering};

use cortex_m::interrupt::free as in_critical_section;
use embassy_executor::Spawner;
use embassy_stm32::gpio::{Level, Output, Speed};
use embassy_stm32::i2c;
use embassy_stm32::usart::{self, BufferedUart};
use embassy_stm32::{bind_interrupts, peripherals};
use embassy_stm32f469i_disco::{
    config_180, sdram_init, BoardHint, DisplayCtrl, EdgeFilter, TouchCtrl, FB_HEIGHT, FB_WIDTH,
};
use embassy_time::{Duration, Timer};
use embedded_graphics::{
    mono_font::{ascii::FONT_10X20, ascii::FONT_9X18_BOLD, MonoTextStyle},
    pixelcolor::{Rgb888, WebColors},
    prelude::{DrawTarget, Drawable, Point, Primitive, RgbColor, Size},
    primitives::{Circle, Line, PrimitiveStyle, Rectangle},
    text::{Baseline, Text},
};
use embedded_io_async::Write as _;
use linked_list_allocator::LockedHeap;
use specte_device::lines::{LineBuf, EOL};
use specte_device::pointer::{Phase, Pointer, PointerEvent, Sample};
use static_cell::StaticCell;
use stm32_metapac::USART3 as CONSOLE_REGS;

/// The panel is 480 by 800 pixels, four bytes each.
const FB_BYTES: usize = FB_WIDTH as usize * FB_HEIGHT as usize * 4;
/// The heap is proved with this many bytes before anything depends on it.
const HEAP_PROBE_BYTES: usize = 4 * 1024 * 1024;
/// A finger must travel this many pixels before it counts as a move.
const MOVE_THRESHOLD_PX: i32 = 8;
const TOUCH_POLL: Duration = Duration::from_millis(20);
const HEARTBEAT_POLLS: u32 = 25;

bind_interrupts!(struct Irqs {
    USART3 => usart::BufferedInterruptHandler<peripherals::USART3>;
});

#[global_allocator]
static ALLOCATOR: LockedHeap = LockedHeap::empty();

/// Set once the console UART is configured, so a panic does not wait on a silent peripheral.
static CONSOLE_UP: AtomicBool = AtomicBool::new(false);

/// Write bytes by polling the UART's registers: no driver and no interrupt, so it is the
/// one way to speak once something has panicked. Never waits forever.
fn put_raw(bytes: &[u8]) {
    for &byte in bytes.iter().chain(EOL) {
        for _ in 0..4_000_000 {
            if CONSOLE_REGS.sr().read().txe() {
                break;
            }
        }
        CONSOLE_REGS.dr().write(|w| w.set_dr(byte as u16));
    }
    for _ in 0..4_000_000 {
        if CONSOLE_REGS.sr().read().tc() {
            break;
        }
    }
}

#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    if CONSOLE_UP.load(Ordering::Relaxed) {
        let mut line = LineBuf::<192>::new();
        let _ = write!(line, "[specte-board] panic: {info}");
        // The console's own interrupt handler must not touch the UART while this does.
        in_critical_section(|_| put_raw(line.as_bytes()));
    }
    loop {
        cortex_m::asm::wfi()
    }
}

/// The console on the ST-LINK virtual COM port.
struct Console {
    uart: BufferedUart<'static>,
}

impl Console {
    /// Write one line, ended as a terminal expects it.
    async fn line(&mut self, args: core::fmt::Arguments<'_>) {
        let mut buf = LineBuf::<160>::new();
        let _ = buf.write_fmt(args);
        let _ = self.uart.write_all(buf.as_bytes()).await;
        let _ = self.uart.write_all(EOL).await;
    }
}

/// What the board found out about itself at boot, for the console and the panel.
struct Report {
    sdram_ok: bool,
    heap_bytes: usize,
    heap_ok: bool,
    touch: LineBuf<64>,
    events: u64,
    last: Option<PointerEvent>,
}

/// Fill the heap with a pattern and read it back: SDRAM that is not wired right fails here.
fn heap_probe(bytes: usize) -> bool {
    let mut probe = alloc::vec![0u8; bytes];
    for (i, byte) in probe.iter_mut().enumerate() {
        *byte = (i % 251) as u8;
    }
    probe
        .iter()
        .enumerate()
        .all(|(i, byte)| *byte == (i % 251) as u8)
}

fn row<D>(fb: &mut D, y: &mut i32, style: MonoTextStyle<'_, Rgb888>, text: &str)
where
    D: DrawTarget<Color = Rgb888>,
{
    let _ = Text::with_baseline(text, Point::new(24, *y), style, Baseline::Top).draw(fb);
    *y += style.font.character_size.height as i32 + 12;
}

fn crosshair<D>(fb: &mut D, at: Point, color: Rgb888)
where
    D: DrawTarget<Color = Rgb888>,
{
    let style = PrimitiveStyle::with_stroke(color, 3);
    let arms = [
        (Point::new(at.x - 56, at.y), Point::new(at.x - 16, at.y)),
        (Point::new(at.x + 16, at.y), Point::new(at.x + 56, at.y)),
        (Point::new(at.x, at.y - 56), Point::new(at.x, at.y - 16)),
        (Point::new(at.x, at.y + 16), Point::new(at.x, at.y + 56)),
    ];
    for (from, to) in arms {
        let _ = Line::new(from, to).into_styled(style).draw(fb);
    }
    let _ = Circle::new(Point::new(at.x - 24, at.y - 24), 48)
        .into_styled(style)
        .draw(fb);
}

/// Draw the diagnostic screen from scratch: simple, and it leaves no traces of an
/// earlier crosshair.
fn draw<D>(fb: &mut D, report: &Report)
where
    D: DrawTarget<Color = Rgb888>,
{
    let _ = fb.clear(Rgb888::BLACK);
    let _ = Rectangle::new(Point::new(8, 8), fb.bounding_box().size - Size::new(16, 16))
        .into_styled(PrimitiveStyle::with_stroke(
            Rgb888::new(0x33, 0x33, 0x33),
            1,
        ))
        .draw(fb);

    let title = MonoTextStyle::new(&FONT_9X18_BOLD, Rgb888::WHITE);
    let body = MonoTextStyle::new(&FONT_10X20, Rgb888::new(0xC8, 0xC8, 0xC8));
    let dim = MonoTextStyle::new(&FONT_10X20, Rgb888::new(0x80, 0x80, 0x80));

    let mut y = 32;
    row(fb, &mut y, title, "specte-rs on the STM32F469I-DISCO");
    row(fb, &mut y, dim, "milestone 1a: boot, panel, touch");
    y += 12;

    let mut line = LineBuf::<48>::new();
    let _ = write!(
        line,
        "sdram    quick test {}",
        if report.sdram_ok { "PASS" } else { "FAIL" }
    );
    row(fb, &mut y, body, line.as_str());
    line.clear();
    let _ = write!(
        line,
        "heap     {} bytes, probe {}",
        report.heap_bytes,
        if report.heap_ok { "PASS" } else { "FAIL" }
    );
    row(fb, &mut y, body, line.as_str());
    line.clear();
    let _ = write!(line, "touch    {}", report.touch.as_str());
    row(fb, &mut y, body, line.as_str());
    y += 12;
    line.clear();
    let _ = write!(line, "events   {}", report.events);
    row(fb, &mut y, body, line.as_str());
    if let Some(ev) = report.last {
        line.clear();
        let _ = write!(
            line,
            "last     {} at ({}, {}){}",
            phase_name(ev.phase),
            ev.x,
            ev.y,
            if ev.tap { ", a tap" } else { "" }
        );
        row(fb, &mut y, body, line.as_str());
        let color = if ev.phase == Phase::Up {
            Rgb888::new(0x80, 0x80, 0x80)
        } else {
            Rgb888::CSS_YELLOW
        };
        crosshair(fb, Point::new(ev.x, ev.y), color);
    }
}

fn phase_name(phase: Phase) -> &'static str {
    match phase {
        Phase::Down => "down",
        Phase::Move => "move",
        Phase::Up => "up",
    }
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32::init(config_180());

    // The console comes first: every step after it can report.
    static TX_BUF: StaticCell<[u8; 512]> = StaticCell::new();
    static RX_BUF: StaticCell<[u8; 1024]> = StaticCell::new();
    let mut config = usart::Config::default();
    config.baudrate = 115_200;
    let uart = BufferedUart::new(
        p.USART3,
        p.PB11,
        p.PB10,
        TX_BUF.init([0; 512]),
        RX_BUF.init([0; 1024]),
        Irqs,
        config,
    )
    .expect("console UART");
    CONSOLE_UP.store(true, Ordering::Relaxed);
    let mut console = Console { uart };
    console
        .line(format_args!("specte-board: booting, sysclk 180 MHz"))
        .await;

    // The green LED (PG6, on when low) stays off until the board has proved itself.
    let mut green = Output::new(p.PG6, Level::High, Speed::Low);

    let mut sdram = sdram_init!(p);
    let sdram_base = sdram.base_address();
    let sdram_ok = sdram.test_quick();
    let sdram_bytes = sdram.into_bytes();
    let (fb_bytes, heap_bytes) = sdram_bytes.split_at_mut(FB_BYTES);
    let heap_addr = heap_bytes.as_mut_ptr() as usize;
    // SAFETY: the heap gets the SDRAM behind the panel and nothing else holds that range:
    // `heap_bytes` is not used again.
    unsafe {
        ALLOCATOR
            .lock()
            .init(heap_bytes.as_mut_ptr(), heap_bytes.len())
    };
    let heap_ok = heap_probe(HEAP_PROBE_BYTES);
    console
        .line(format_args!(
            "sdram: {} at {sdram_base:#010x}, quick test {}; heap {} bytes at {heap_addr:#010x}, probe {}",
            FB_BYTES + heap_bytes.len(),
            if sdram_ok { "PASS" } else { "FAIL" },
            heap_bytes.len(),
            if heap_ok { "PASS" } else { "FAIL" },
        ))
        .await;

    console
        .line(format_args!(
            "display: NT35510 480x800 ARGB8888, {} bytes of framebuffer",
            FB_BYTES
        ))
        .await;
    let mut display = DisplayCtrl::new(
        fb_bytes,
        p.LTDC,
        p.DSIHOST,
        p.PJ2,
        p.PH7,
        BoardHint::ForceNt35510,
    );
    let mut fb = display.fb();

    let i2c = i2c::I2c::new_blocking(p.I2C1, p.PB8, p.PB9, i2c::Config::default());
    let mut touch = TouchCtrl::new(i2c).with_filter(EdgeFilter::default_ft6x06());
    let mut touch_line = LineBuf::<64>::new();
    match (touch.read_vendor_id(), touch.read_chip_model()) {
        (Ok(vendor), Ok(model)) => {
            let _ = write!(
                touch_line,
                "FT6X06 vendor {vendor:#04x}, model {model:#04x}"
            );
        }
        (vendor, model) => {
            let _ = write!(touch_line, "no answer ({vendor:?}, {model:?})");
        }
    }
    console
        .line(format_args!("touch: {}", touch_line.as_str()))
        .await;

    let mut report = Report {
        sdram_ok,
        heap_bytes: heap_bytes.len(),
        heap_ok,
        touch: touch_line,
        events: 0,
        last: None,
    };
    draw(&mut fb, &report);
    green.set_low();
    console
        .line(format_args!("specte-board: up; touch the panel"))
        .await;

    let mut pointer = Pointer::new(MOVE_THRESHOLD_PX);
    let mut polls = 0u32;
    loop {
        let reading = touch.get_touch().ok().flatten().map(|t| Sample {
            x: t.x as i32,
            y: t.y as i32,
        });
        if let Some(ev) = pointer.sample(reading) {
            report.events += 1;
            report.last = Some(ev);
            draw(&mut fb, &report);
            console
                .line(format_args!(
                    "{{\"event\":\"pointer\",\"phase\":\"{}\",\"x\":{},\"y\":{},\"tap\":{},\"n\":{}}}",
                    phase_name(ev.phase),
                    ev.x,
                    ev.y,
                    ev.tap,
                    report.events,
                ))
                .await;
        }
        polls = polls.wrapping_add(1);
        if polls.is_multiple_of(HEARTBEAT_POLLS) {
            green.toggle();
        }
        Timer::after(TOUCH_POLL).await;
    }
}
