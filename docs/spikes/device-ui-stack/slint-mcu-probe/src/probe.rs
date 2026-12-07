//! Shared by the MCU build and the host build: the no_std Slint platform and one render pass.
//! Only `core` + `alloc` are used here, so this file compiles identically for
//! thumbv7em-none-eabihf and for the host.
use alloc::boxed::Box;
use alloc::rc::Rc;
use core::cell::Cell;
use core::time::Duration;

use slint::platform::software_renderer::{MinimalSoftwareWindow, RepaintBufferType, Rgb565Pixel};
use slint::platform::{Platform, PlatformError, WindowAdapter};
use slint::{ComponentHandle, PhysicalSize};

// The Rust code generated from ui/probe.slint by build.rs (slint-build 1.15.1).
slint::include_modules!();

/// Panel size of the STM32F469I-DISCO, in the orientation specter-diy uses.
pub const WIDTH: usize = 480;
pub const HEIGHT: usize = 800;
pub const FRAME_PIXELS: usize = WIDTH * HEIGHT;

/// The bare minimum Slint needs from a platform without an OS: one window adapter and a clock.
pub struct ProbePlatform {
    window: Rc<MinimalSoftwareWindow>,
    /// Microseconds since boot, as a HAL timer would provide them. The probe never advances it.
    micros: Cell<u64>,
}

impl Platform for ProbePlatform {
    fn create_window_adapter(&self) -> Result<Rc<dyn WindowAdapter>, PlatformError> {
        // Only one window exists on the device: hand out the one we own.
        Ok(self.window.clone())
    }

    fn duration_since_start(&self) -> Duration {
        Duration::from_micros(self.micros.get())
    }

    fn debug_log(&self, _arguments: core::fmt::Arguments) {
        // no console on the target
    }
}

/// Installs the platform, instantiates the UI, shows it and renders exactly one frame into
/// `frame` (RGB565, `WIDTH` x `HEIGHT`, row-major) with the Slint software renderer.
///
/// Returns the bounding box (x, y, width, height) in physical pixels of the region the
/// renderer reported as repainted.
pub fn render_one_frame(frame: &mut [Rgb565Pixel]) -> (i32, i32, u32, u32) {
    assert_eq!(frame.len(), FRAME_PIXELS, "frame buffer has the wrong size");

    let window = MinimalSoftwareWindow::new(RepaintBufferType::NewBuffer);
    slint::platform::set_platform(Box::new(ProbePlatform { window: window.clone(), micros: Cell::new(0) }))
        .expect("set_platform must be called exactly once");
    // Make sure the window covers the entire panel.
    window.set_size(PhysicalSize::new(WIDTH as u32, HEIGHT as u32));

    // The UI, exactly as the generated code exposes it (in 1.15.1 `new()` returns a Result).
    let ui = ProbeWindow::new().expect("instantiate ProbeWindow");
    ui.show().expect("show");

    // Let Slint run its timer hooks once, as the super loop in mcu.md does.
    slint::platform::update_timers_and_animations();

    let mut repainted: Option<(i32, i32, u32, u32)> = None;
    let drew = window.draw_if_needed(|renderer| {
        let region = renderer.render(frame, WIDTH);
        let origin = region.bounding_box_origin();
        let size = region.bounding_box_size();
        repainted = Some((origin.x as i32, origin.y as i32, size.width, size.height));
    });
    assert!(drew, "the window did not request a redraw");
    let _ = ui.hide();
    repainted.expect("render callback ran")
}
