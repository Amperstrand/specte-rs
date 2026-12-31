//! specte-seedsigner: the SeedSigner frontend of the device.
//!
//! The second face of the one backend (README, "One backend, several faces"): the views,
//! the joystick navigation and the screens of SeedSigner, mirrored from its source
//! (SeedSigner/seedsigner at the commit `docs/seedsigner.md` names) on what the tree
//! already has. What is the frontend's own is here, and nothing else is:
//!
//! - the views and how one leads to the next ([`view`]), as the upstream's `View` classes
//!   and `Destination`s (src/seedsigner/views/*.py);
//! - the focus of a list, of a grid and of a keyboard under the joystick ([`nav`]), as
//!   `ButtonListScreen`, `LargeButtonScreen`, `Keyboard` and `SeedMnemonicEntryScreen`
//!   (src/seedsigner/gui/screens/*.py, gui/keyboard.py);
//! - the look, as data ([`theme`]), and the layout of a screen into the widgets the
//!   renderer draws ([`layout`]).
//!
//! What is not the frontend's is taken from the rest of the tree: the wallet behind the
//! `Crypto` seam (`specte-model`), the BIP-39 word list and the text being typed
//! (`specte_model::wordlist`, `specte_model::entry`), the buttons of the device
//! (`specte_model::input`), the screen a renderer draws and a tap hits
//! (`specte_model::Snapshot`, `specte_model::ScreenWidgets`), the drawing itself
//! (`specte-render`) and the engine that takes a touch, a button and a line of the console
//! (`specte-device::Session`). The Specter-DIY frontend (`specte-model`'s interpreter of
//! the spec) is untouched by this crate: the two share a backend and never a workflow.

#![no_std]
#![forbid(unsafe_code)]
extern crate alloc;

/// The unit tests run on the host and may use `std`.
#[cfg(test)]
extern crate std;

pub mod layout;
pub mod nav;
pub mod theme;
pub mod ui;
pub mod view;

pub use ui::Ui;
