//! specte-render: draws the view model that `specte_model::snapshot_widgets` derives from the
//! spec, with embedded-graphics.
//!
//! Nothing here knows about individual screens: the boxes, the colours and the texts come from
//! the compiled spec.
//!
//! The same code runs on the host and on the board. It draws into a [`Canvas`], pixels the
//! caller owns: the renderer reads them back for the one thing that has to be blended (the
//! dark overlay of a message box), a test on the host writes them to a file, and the board
//! hands them to the panel with [`present`].
//!
//! Text is drawn with the monospaced bitmap fonts of embedded-graphics, the tallest that is not
//! taller than the font size of the theme. They stand in for the theme's Roboto, which the
//! legacy firmware holds as outlines: the places are the same, the shapes of the letters are
//! not. The glyphs the display texts use outside ASCII (a filled dot, a check mark, a cross, a
//! left arrow) are drawn as shapes.
//!
//! A hold on a button (`specte_model::HoldVm`: what the device makes of a finger that stays on
//! the Confirm button of a screen that signs) is drawn with its button: a bar along its bottom,
//! and the words of a short tap in place of its text. The bar can be drawn again alone
//! ([`bar`]) and handed to the panel alone ([`present_part`]), so that a device shows it
//! without drawing the whole screen.

#![no_std]
#![forbid(unsafe_code)]
#[cfg(feature = "png")]
extern crate alloc;

/// The unit tests run on the host, and the PNG files of the evidence are written on the host
/// only: both may use `std`. The firmware takes neither.
#[cfg(any(test, feature = "png"))]
extern crate std;

pub mod canvas;
mod draw;
#[cfg(feature = "png")]
pub mod png;
mod text;

pub use canvas::{Canvas, Tint, TrueColor};
pub use draw::{bar, draw, parse_color, present, present_part, TOP_BAR};
pub use text::{draw_text, font_for, line_height, Align, TextStyle, VAlign, Wrap};
