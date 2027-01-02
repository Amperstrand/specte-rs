//! specte-krux: the Krux frontend of the device.
//!
//! The third face of the one backend (README, "One backend, several faces"): the pages,
//! the menus, the keypads and the screens of Krux, mirrored from its source
//! (selfcustody/krux at `v26.11.0`, the commit `docs/krux.md` names) on what the tree
//! already has. What is the frontend's own is here, and nothing else is:
//!
//! - the screens and the frames of a flow ([`view`]), as the upstream's pages and the call
//!   stack its login holds (src/krux/pages/*.py, src/boot.py);
//! - the menus as data ([`menus`]), which is the inventory of what is built and what is not;
//! - the focus of a menu, the cursor of a keypad and the word search ([`nav`]), as
//!   `Menu.run_loop`, `Keypad` and `MnemonicEditor` (src/krux/pages/__init__.py,
//!   keypads.py, mnemonic_editor.py);
//! - the look, as data ([`theme`]), the texts as the upstream lays them ([`format`]), and
//!   the layout of a screen into the widgets the renderer draws ([`layout`]).
//!
//! What is not the frontend's is taken from the rest of the tree: the wallet behind the
//! `Crypto` seam (`specte-model`), the BIP-39 word list (`specte_model::wordlist`) and the
//! QR encoder (`specte_model::qr`), the buttons of the device (`specte_model::input`), the
//! screen a renderer draws and a tap hits (`specte_model::Snapshot`,
//! `specte_model::ScreenWidgets`), the drawing itself (`specte-render`) and the engine that
//! takes a touch, a button and a line of the console (`specte-device::Session`). The
//! Specter-DIY and SeedSigner frontends are untouched by this crate: the three share a
//! backend and never a workflow.
//!
//! This is not an official Krux firmware distribution: it is a mirror of what the user
//! sees and does, drawn by the tree's own renderer, with nothing of the upstream carried
//! into the tree (README, "A mirror, not a fork"; D24, `docs/coordination/DECISIONS.md`).

#![no_std]
#![forbid(unsafe_code)]
extern crate alloc;

/// The unit tests run on the host and may use `std`.
#[cfg(test)]
extern crate std;

pub mod format;
pub mod layout;
pub mod menus;
pub mod nav;
pub mod theme;
pub mod ui;
pub mod view;

pub use ui::Ui;
