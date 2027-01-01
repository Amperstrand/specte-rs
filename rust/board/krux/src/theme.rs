//! The look of the Krux screens, as data: the colours, the sizes and the metrics of the
//! upstream's display module (src/krux/display.py:30-50, src/krux/themes.py) for the one
//! panel this frontend is made for: the Amigo, its LCD of 480 by 320 turned to portrait
//! (`board.config["lcd"]` of `maixpy_amigo/builtin_py/board.py`), 320 wide and 480 tall,
//! with its font of 12 by 24 (`krux.display.font`).
//!
//! The colours are the upstream's dark theme (themes.py), its RGB565 values read as the
//! upstream's own simulator reads them for its screenshots (`kruxsim/mocks/lcd.py`,
//! `rgb565torgb888`), so that a frame of this frontend and a screenshot of the reference
//! say the same colour. The pixels themselves are drawn by `specte-render` with its own
//! fonts and are not judged (`docs/krux.md`, "The reference and the comparison").

/// The panel of the upstream's Amigo: 320 by 480 in portrait (`Display.width`/`height`,
/// src/krux/display.py:219-234, with the LCD rotated).
pub const WIDTH: i64 = 320;
pub const HEIGHT: i64 = 480;

/// The font the upstream draws with on the Amigo: 12 wide, 24 tall.
pub const FONT_WIDTH: i64 = 12;
pub const FONT_HEIGHT: i64 = 24;

/// `DEFAULT_PADDING`, `MINIMAL_PADDING` (display.py:30-31).
pub const DEFAULT_PADDING: i64 = 10;
pub const MINIMAL_PADDING: i64 = 5;

/// `TOTAL_LINES` is the lines the tall side holds (display.py:36); `BOTTOM_LINE` the top
/// of the last one; `BOTTOM_PROMPT_LINE` leaves room for the Yes/No buttons (display.py:37-42).
pub const TOTAL_LINES: i64 = 20;
pub const BOTTOM_LINE: i64 = (TOTAL_LINES - 1) * FONT_HEIGHT;
pub const BOTTOM_PROMPT_LINE: i64 = BOTTOM_LINE - 3 * FONT_HEIGHT;

/// `STATUS_BAR_HEIGHT` (display.py:45-47): the font and the minimal padding on a display
/// that is not minimal.
pub const STATUS_BAR_HEIGHT: i64 = FONT_HEIGHT + MINIMAL_PADDING;

/// `FLASH_MSG_TIME` (display.py:49): how long a flashed message is read.
pub const FLASH_MSG_TIME_MS: u64 = 2000;
/// `LONG_PRESS_PERIOD` (input.py:27): how long a button is held for a long press.
pub const LONG_PRESS_MS: u64 = 1000;
/// `SHUTDOWN_WAIT_TIME` (pages/__init__.py:39).
pub const SHUTDOWN_WAIT_MS: u64 = 300;

/// The colours of the dark theme (themes.py, `THEMES[DARK_THEME_NAME]`), as the panel
/// shows them: RGB565 read to the bytes the renderer takes.
pub const BLACK: &str = "#000000";
pub const LIGHTBLACK: &str = "#414041";
pub const DARKGREY: &str = "#7B7D7B";
pub const GREY: &str = "#A4A1A4";
pub const DARKWHITE: &str = "#E6E2E6";
pub const WHITE: &str = "#FFFFFF";
pub const GREEN: &str = "#00FF00";
pub const DARKGREEN: &str = "#00B200";
pub const DARKERGREEN: &str = "#008900";
pub const RED: &str = "#FF0000";
pub const DARKERRED: &str = "#C50000";
pub const LIGHT_PINK: &str = "#FF99FF";
pub const PINK: &str = "#FF00FF";
pub const DARKPINK: &str = "#D500D5";
pub const ORANGE: &str = "#FFA500";
pub const DARKORANGE: &str = "#CD5500";
pub const DARKERORANGE: &str = "#B45D00";
pub const YELLOW: &str = "#F6D229";
pub const BLUE: &str = "#001CC5";
pub const LIGHTBLUE: &str = "#08D6EE";
pub const CYAN: &str = "#00FFFF";

/// `MAIN_TXT_COLOR`, `TEST_TXT_COLOR` (themes.py): the colour of the network's name.
pub const MAIN_TXT_COLOR: &str = ORANGE;
pub const TEST_TXT_COLOR: &str = GREEN;

/// `theme` of the dark theme on the Amigo, whose grays are darker and get the lighter one
/// for the bar (`Theme.update`, themes.py: `if kboard.is_amigo`).
pub const BACKGROUND: &str = BLACK;
pub const INFO_BACKGROUND: &str = DARKGREY;
pub const FOREGROUND: &str = WHITE;
pub const FRAME: &str = GREY;
pub const DISABLED: &str = DARKGREY;
pub const GO: &str = GREEN;
pub const ESC_NO: &str = RED;
pub const DEL: &str = YELLOW;
pub const TOGGLE: &str = CYAN;
pub const ERROR: &str = RED;
pub const HIGHLIGHT: &str = LIGHTBLUE;

/// How long the upstream keeps a message on the panel before it goes on (`display.py`:
/// `FLASH_MSG_TIME`, `settings_page.py`: `PERSIST_MSG_TIME`), in milliseconds.
pub const FLASH_MS: u64 = 2000;
pub const PERSIST_MS: u64 = 2500;

/// The height of the top bar of a status screen, for a label.
pub const TITLE_SIZE: i64 = 24;
/// The renderer's unit for a text the size of the font.
pub const TEXT_SIZE: i64 = 24;
pub const SMALL_SIZE: i64 = 16;

/// The version the About page says (`src/krux/metadata.py` of the pinned upstream).
pub const VERSION: &str = "26.11.0";

/// The colour of a network's name, as the upstream colours it (`Utils.get_network_color`,
/// src/krux/pages/utils.py:198-210, in the dark theme).
pub fn network_color(network: &str) -> &'static str {
    match network {
        "main" | "mainnet" => MAIN_TXT_COLOR,
        _ => TEST_TXT_COLOR,
    }
}

/// The name of a network as the settings and the screens say it (`embit.networks.NETWORKS`:
/// "Mainnet", "Testnet"), from the name the device's settings use.
pub fn network_name(network: &str) -> &'static str {
    match network {
        "mainnet" | "main" => "Mainnet",
        "testnet" | "test" => "Testnet",
        _ => "Mainnet",
    }
}

/// The colour as the upstream's panel takes it: its RGB565 word, as the reference
/// executor records it. The palette is the upstream's (themes.py).
pub fn five_six(color: &str) -> u16 {
    match color {
        BLACK => 0x0000,
        LIGHTBLACK => 0x0842,
        DARKGREY => 0xEF7B,
        GREY => 0x14A5,
        DARKWHITE => 0x1CE7,
        WHITE => 0xFFFF,
        GREEN => 0xE007,
        DARKGREEN => 0x8005,
        DARKERGREEN => 0x4004,
        RED => 0x00F8,
        DARKERRED => 0x00C0,
        LIGHT_PINK => 0xDFFC,
        PINK => 0x1FF8,
        ORANGE => 0x20FD,
        DARKORANGE => 0xA0CA,
        DARKERORANGE => 0xE0B2,
        YELLOW => 0x85F6,
        BLUE => 0xF800,
        LIGHTBLUE => 0xBD0E,
        CYAN => 0xFF07,
        _ => 0xFFFF,
    }
}
