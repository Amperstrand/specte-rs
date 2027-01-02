//! The look of the SeedSigner screens, as data: the colours, the sizes and the names of the
//! fonts of the upstream's `GUIConstants` (src/seedsigner/gui/components.py:25-110), read
//! once so that a screen of this frontend is laid out and painted from one place.
//!
//! The colours are the upstream's; the fonts are not. The upstream draws with OpenSans and
//! Inconsolata (SIL OFL) and the icons of Font Awesome; those files are not carried into
//! this tree (README, "A mirror, not a fork"), so the sizes here are what the renderer's
//! bitmap fonts stand in for, chosen for the 240-pixel panel the upstream boots on.

/// The panel the upstream boots on: the Waveshare 1.3" ST7789, 240 by 240
/// (`DISPLAY_CONFIGURATION__ST7789__240x240`, settings_definition.py:363). The same screens
/// lay out on any size the device hands over.
pub const WIDTH: i64 = 240;
pub const HEIGHT: i64 = 240;

pub const BACKGROUND: &str = "#000000";
pub const INACTIVE: &str = "#414141";
pub const ACCENT: &str = "#FF9F0A";
pub const WARNING: &str = "#FFD60A";
pub const DIRE_WARNING: &str = "#FF5700";
pub const ERROR: &str = "#FF1B0A";
pub const SUCCESS: &str = "#30D158";
pub const INFO: &str = "#409CFF";
pub const TESTNET: &str = "#00F100";
pub const REGTEST: &str = "#00CAF1";
pub const BUTTON_FONT: &str = "#FCFCFC";
pub const BUTTON_BACKGROUND: &str = "#2C2C2C";
pub const BUTTON_SELECTED_FONT: &str = "#000000";
pub const LABEL_FONT: &str = "#777777";
/// The words of the candidate list that are not the highlighted one (seed_screens.py:211).
pub const CANDIDATE: &str = "#DDDDDD";
/// The letters a keyboard will not take (keyboard.py:145-194).
pub const KEY_INACTIVE_FONT: &str = "#333333";

pub const EDGE_PADDING: i64 = 8;
pub const COMPONENT_PADDING: i64 = 8;
pub const LIST_ITEM_PADDING: i64 = 4;
pub const TOP_NAV_HEIGHT: i64 = 48;
pub const TOP_NAV_BUTTON: i64 = 32;
pub const BUTTON_HEIGHT: i64 = 32;
/// The text entry over a keyboard (keyboard.py: `TextEntryDisplay`, 30 px).
pub const TEXT_ENTRY_HEIGHT: i64 = 30;

/// The height one row of a list takes, with the space under it.
pub const LIST_PITCH: i64 = BUTTON_HEIGHT + LIST_ITEM_PADDING;

/// Font sizes, in the units of the theme of the Specter frontend (the renderer picks the
/// bitmap font that is not taller): the title of the top bar, a button, a body text, a word
/// of the candidate list and a key of a keyboard.
pub const TITLE_SIZE: i64 = 18;
pub const BUTTON_SIZE: i64 = 14;
pub const BODY_SIZE: i64 = 14;
pub const CANDIDATE_SIZE: i64 = 13;
pub const KEY_SIZE: i64 = 14;
pub const ENTRY_SIZE: i64 = 18;
pub const NAV_SIZE: i64 = 16;

/// The rows of the candidate list beside the mnemonic keyboard (seed_screens.py:190-192):
/// eleven, the fourth (index 3) the highlighted one.
pub const CANDIDATE_ROWS: usize = 11;
pub const CANDIDATE_HIGHLIGHT_ROW: usize = 3;

/// The keyboard of a mnemonic word: five rows of six (seed_screens.py:52-65), the last row
/// `y`, `z` and a delete key four cells wide.
pub const MNEMONIC_ROWS: usize = 5;
pub const MNEMONIC_COLS: usize = 6;

/// The colour of the network the device is on, as the upstream colours its amounts
/// (components.py:1111-1120): nothing on mainnet.
pub fn network_color(network: &str) -> &'static str {
    match network {
        "testnet" => TESTNET,
        "regtest" => REGTEST,
        _ => "",
    }
}
