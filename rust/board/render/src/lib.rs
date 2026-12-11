//! specte-render: draws the view model that `specte_model::snapshot_widgets` derives from the
//! spec, with embedded-graphics.
//!
//! Nothing here knows about individual screens: the boxes, the colours and the texts come from
//! the compiled spec. The simulator draws the same view model with Slint
//! (`rust/sim/ui/app.slint`); this crate follows that window widget for widget, in the same
//! order, so a screen reads the same through both.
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

#![no_std]
#![forbid(unsafe_code)]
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
pub use draw::{draw, parse_color, present, TOP_BAR};
pub use text::{draw_text, font_for, line_height, Align, TextStyle, VAlign, Wrap};
