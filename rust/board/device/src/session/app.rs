//! The frontend behind the session: the Specter-DIY model, or the SeedSigner frontend. The
//! session speaks to the one it was given through this one type, and knows no screen: what
//! the frontend answers is a snapshot ([`Snapshot`]) and the widgets of it
//! ([`ScreenWidgets`]), the lines the console hears and the panel draws.
//!
//! The Specter arm delegates every call to the model as the session did before this type
//! existed: nothing of its behaviour is here. The SeedSigner arm ([`specte_seedsigner::Ui`])
//! is compiled when the device is built with the feature `seedsigner`: a build of the Specter
//! frontend alone links none of it (README, "One backend, several faces"); the Krux arm
//! ([`specte_krux::Ui`]) with the feature `krux`, the same way.

#[cfg(any(feature = "seedsigner", feature = "krux"))]
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
#[cfg(any(feature = "seedsigner", feature = "krux"))]
use core::cell::RefCell;

use specte_model::input::Key;
use specte_model::{snapshot_widgets, Action, Model, ScreenWidgets, Snapshot};

/// The frontend the device boots into.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Frontend {
    Specter,
    SeedSigner,
    /// The Krux frontend (`specte-krux`), behind the feature `krux` (D24).
    Krux,
}

impl Frontend {
    pub fn name(&self) -> &'static str {
        match self {
            Frontend::Specter => "specter-diy",
            Frontend::SeedSigner => "seedsigner",
            Frontend::Krux => "krux",
        }
    }

    /// The frontend a name says, as `--frontend=<name>` gives it; `None` where the name is
    /// no frontend, or one this build was not made with.
    pub fn from_name(name: &str) -> Option<Frontend> {
        match name.trim().to_ascii_lowercase().as_str() {
            "specter" | "specter-diy" => Some(Frontend::Specter),
            #[cfg(feature = "seedsigner")]
            "seedsigner" => Some(Frontend::SeedSigner),
            #[cfg(feature = "krux")]
            "krux" => Some(Frontend::Krux),
            _ => None,
        }
    }

    /// Whether this build was made with the frontend.
    pub fn built(self) -> bool {
        match self {
            Frontend::Specter => true,
            #[cfg(feature = "seedsigner")]
            Frontend::SeedSigner => true,
            #[cfg(not(feature = "seedsigner"))]
            Frontend::SeedSigner => false,
            #[cfg(feature = "krux")]
            Frontend::Krux => true,
            #[cfg(not(feature = "krux"))]
            Frontend::Krux => false,
        }
    }
}

pub enum App {
    Specter(Model),
    #[cfg(feature = "seedsigner")]
    SeedSigner(RefCell<specte_seedsigner::Ui>),
    /// The Krux frontend ([`specte_krux::Ui`]), compiled with the feature `krux`, the
    /// same way.
    #[cfg(feature = "krux")]
    Krux(RefCell<specte_krux::Ui>),
}

/// The display the frontend draws on: the Specter frontend the panel of the board, the
/// SeedSigner frontend the 240 by 240 its screens are made for (`specte_seedsigner::theme`).
pub fn display_of(frontend: Frontend) -> (u32, u32) {
    match frontend {
        Frontend::Specter => (480, 800),
        Frontend::SeedSigner => {
            #[cfg(feature = "seedsigner")]
            return (specte_seedsigner::theme::WIDTH as u32, specte_seedsigner::theme::HEIGHT as u32);
            #[cfg(not(feature = "seedsigner"))]
            (240, 240)
        }
        Frontend::Krux => {
            #[cfg(feature = "krux")]
            return (specte_krux::theme::WIDTH as u32, specte_krux::theme::HEIGHT as u32);
            #[cfg(not(feature = "krux"))]
            (320, 480)
        }
    }
}

pub const SEEDSIGNER_NOT_BUILT: &str = "this build was not made with the SeedSigner frontend (feature `seedsigner`)";

pub const KRUX_NOT_BUILT: &str = "this build was not made with the Krux frontend (feature `krux`)";

impl App {
    pub fn frontend(&self) -> Frontend {
        match self {
            App::Specter(_) => Frontend::Specter,
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => Frontend::SeedSigner,
            #[cfg(feature = "krux")]
            App::Krux(_) => Frontend::Krux,
        }
    }

    /// The Specter model, where this is the Specter frontend. The SeedSigner frontend has
    /// none: a host that serves both asks [`App::frontend`] first.
    pub fn model(&self) -> &Model {
        match self {
            App::Specter(model) => model,
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => panic!("the SeedSigner frontend has no Specter model"),
            #[cfg(feature = "krux")]
            App::Krux(_) => panic!("the SeedSigner frontend has no Specter model"),
        }
    }

    pub fn model_mut(&mut self) -> &mut Model {
        match self {
            App::Specter(model) => model,
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => panic!("the SeedSigner frontend has no Specter model"),
            #[cfg(feature = "krux")]
            App::Krux(_) => panic!("the SeedSigner frontend has no Specter model"),
        }
    }

    pub fn now_ns(&self) -> u64 {
        match self {
            App::Specter(model) => model.now_ns(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().now_ns(),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().now_ns(),
        }
    }

    pub fn snapshot(&self) -> Snapshot {
        match self {
            App::Specter(model) => model.snapshot(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().snapshot(),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().snapshot(),
        }
    }

    /// The widgets of a snapshot of this frontend: the Specter frontend lays its spec out,
    /// the SeedSigner frontend lays its own screen out.
    pub fn widgets(&self, snap: &Snapshot) -> ScreenWidgets {
        match self {
            App::Specter(model) => snapshot_widgets(&model.spec, model, snap),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().widgets(),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().widgets(),
        }
    }

    pub fn state(&self) -> &str {
        match self {
            App::Specter(model) => &model.state,
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().view().state(),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().view().state(),
        }
    }

    /// How many screens of the way the frontend keeps.
    pub fn trace_len(&self) -> usize {
        match self {
            App::Specter(model) => model.trace.len(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => 0,
            #[cfg(feature = "krux")]
            App::Krux(_) => 0,
        }
    }

    /// Lets the oldest `count` screens of the way go.
    pub fn trace_forget(&mut self, count: usize) {
        match self {
            App::Specter(model) => {
                model.trace.drain(..count);
            }
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => {}
            #[cfg(feature = "krux")]
            App::Krux(_) => {}
        }
    }

    /// The screens shown since `before` of the way.
    pub fn trace_since(&self, before: usize) -> Vec<Snapshot> {
        match self {
            App::Specter(model) => model.trace[before..].to_vec(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => Vec::new(),
            #[cfg(feature = "krux")]
            App::Krux(_) => Vec::new(),
        }
    }

    pub fn scroll(&mut self, rows: i64) -> bool {
        match self {
            App::Specter(model) => model.scroll(rows),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => false,
            #[cfg(feature = "krux")]
            App::Krux(_) => false,
        }
    }

    pub fn typed(&self) -> String {
        match self {
            App::Specter(model) => model.typed(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => String::new(),
            #[cfg(feature = "krux")]
            App::Krux(_) => String::new(),
        }
    }

    pub fn in_host_request(&self) -> bool {
        match self {
            App::Specter(model) => model.in_host_request(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => false,
            #[cfg(feature = "krux")]
            App::Krux(_) => false,
        }
    }

    pub fn host_cmd(&self) -> &str {
        match self {
            App::Specter(model) => model.host_cmd(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => "",
            #[cfg(feature = "krux")]
            App::Krux(_) => "",
        }
    }

    /// The answer to a request a second host brought while one waited for the user
    /// ([`Model::BUSY`]), once.
    pub fn take_busy_answer(&mut self) -> Option<String> {
        match self {
            App::Specter(model) => model.take_busy_answer().map(String::from),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    pub fn host_result(&self) -> Option<String> {
        match self {
            App::Specter(model) => model.host_result.clone(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    /// A request of a host with a screen the user confirms: the Specter frontend has them
    /// (USB); the SeedSigner frontend takes no request of a host today (its transactions come
    /// by the camera), and refuses.
    pub fn host(&mut self, request: &str, confirm: Option<&str>) -> Result<Snapshot, String> {
        match self {
            App::Specter(model) => model.host(request, confirm),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => Err("the SeedSigner frontend takes no request of a host".to_string()),
            #[cfg(feature = "krux")]
            App::Krux(_) => Err("the SeedSigner frontend takes no request of a host".to_string()),
        }
    }

    /// Whether the frontend takes requests of a host at all: a request it takes not is
    /// refused, never answered ([`Session::host`]).
    pub fn takes_host(&self) -> bool {
        match self {
            App::Specter(_) => true,
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => false,
            #[cfg(feature = "krux")]
            App::Krux(_) => false,
        }
    }

    pub fn host_begin(&mut self, request: &str) -> Option<Snapshot> {
        match self {
            App::Specter(model) => model.host_begin(request),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    pub fn close_host_popup(&mut self) -> Snapshot {
        match self {
            App::Specter(model) => model.close_host_popup(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().snapshot(),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().snapshot(),
        }
    }

    /// The device starts over: the Specter frontend asks its keystore to erase its medium;
    /// the SeedSigner frontend holds its seeds in memory alone, and lets them go
    /// ([`specte_seedsigner::Ui::start_over`] is called by the session's reset).
    pub fn wipe_keystore(&mut self) -> Result<(), String> {
        match self {
            App::Specter(model) => model.wipe_keystore().map_err(|e| e.to_string()),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => Ok(()),
            #[cfg(feature = "krux")]
            App::Krux(_) => Ok(()),
        }
    }

    /// The progress of the scan that is open: `None` where none is, which is what the camera
    /// asks before it hands a frame over ([`crate::Scanner::read`]). The SeedSigner frontend
    /// reads one frame on its scan screen, so a scan open is `(0, 1)`.
    pub fn scan_progress(&self) -> Option<(usize, usize)> {
        match self {
            App::Specter(model) => model.scan_progress(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow().scan_open().then_some((0, 1)),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow().scan_open().then_some((0, 1)),
        }
    }

    /// A frame of the camera. The SeedSigner frontend takes a frame on its scan screen and
    /// closes it; elsewhere the frame is not taken.
    pub fn scan_frame(&mut self, frame: &str) -> Result<Snapshot, String> {
        match self {
            App::Specter(model) => model.scan_frame(frame),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => {
                let scanned = ui.borrow_mut().scan(frame);
                match scanned {
                    specte_seedsigner::ui::Scanned::Taken => Ok(ui.borrow().snapshot()),
                    specte_seedsigner::ui::Scanned::NoScan => Err("no scan is open".to_string()),
                }
            }
            #[cfg(feature = "krux")]
            App::Krux(ui) => {
                let scanned = ui.borrow_mut().scan(frame);
                match scanned {
                    specte_krux::ui::Scanned::Taken => Ok(ui.borrow().snapshot()),
                    specte_krux::ui::Scanned::NoScan => Err("no scan is open".to_string()),
                }
            }
        }
    }

    pub fn scan_refused(&self) -> Option<&'static str> {
        match self {
            App::Specter(model) => model.scan_refused(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    pub fn signed_psbt_frame_index(&self) -> Option<(usize, usize)> {
        match self {
            App::Specter(model) => model.signed_psbt_frame_index(),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    pub fn signed_psbt_next_frame_after(&self, shown: (usize, usize)) -> Option<u64> {
        match self {
            App::Specter(model) => model.signed_psbt_next_frame_after(shown),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(_) => None,
            #[cfg(feature = "krux")]
            App::Krux(_) => None,
        }
    }

    /// What the user does, as the console names it. The SeedSigner frontend takes a click
    /// on a button by its text, a press of a button of the device by its name (`UP`,
    /// `PRESS`, `KEY2`...), a frame of the camera, and the words of a mnemonic whole (the
    /// shortcut of a harness; a person types them a letter at a time on the screen).
    pub fn act(&mut self, action: &Action) -> Result<Snapshot, String> {
        match self {
            App::Specter(model) => model.act(action),
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => {
                let mut ui = ui.borrow_mut();
                match action {
                    Action::Click(text) => {
                        let snap = ui.snapshot();
                        let at = snap.buttons.iter().position(|b| b.text == *text);
                        match at {
                            Some(i) if ui.tap(specte_seedsigner::ui::Tap::Choose(i)) => Ok(ui.snapshot()),
                            _ => Err(format!("no button `{text}` on this screen")),
                        }
                    }
                    Action::Key(name) => match Key::from_name(name) {
                        Some(key) if ui.key(key) => Ok(ui.snapshot()),
                        Some(_) => Err("the frontend could not take the press".to_string()),
                        None => Err(format!("`{name}` is no button of the device")),
                    },
                    Action::Scan(frame) => {
                        let scanned = ui.scan(frame);
                        match scanned {
                            specte_seedsigner::ui::Scanned::Taken => Ok(ui.snapshot()),
                            specte_seedsigner::ui::Scanned::NoScan => Err("no scan is open".to_string()),
                        }
                    }
                    Action::Mnemonic(words) => match ui.load_words(words) {
                        Ok(()) => Ok(ui.snapshot()),
                        Err(e) => Err(e),
                    },
                    Action::Pin(_) | Action::Text(_) | Action::Digits(_) => {
                        Err("the SeedSigner frontend takes no typed text by the console".to_string())
                    }
                    Action::Host { .. } => Err("the SeedSigner frontend takes no request of a host".to_string()),
                }
            }
            #[cfg(feature = "krux")]
            App::Krux(ui) => {
                let mut ui = ui.borrow_mut();
                match action {
                    Action::Click(text) => {
                        let snap = ui.snapshot();
                        let at = snap.buttons.iter().position(|b| b.text == *text);
                        match at {
                            Some(i) if ui.tap(specte_krux::ui::Tap::Choose(i)) => Ok(ui.snapshot()),
                            _ => Err(format!("no button `{text}` on this screen")),
                        }
                    }
                    Action::Key(name) => match Key::from_name(name) {
                        Some(key) if ui.key(key) => Ok(ui.snapshot()),
                        Some(_) => Err("the frontend could not take the press".to_string()),
                        None => Err(format!("`{name}` is no button of the device")),
                    },
                    Action::Scan(frame) => {
                        let scanned = ui.scan(frame);
                        match scanned {
                            specte_krux::ui::Scanned::Taken => Ok(ui.snapshot()),
                            specte_krux::ui::Scanned::NoScan => Err("no scan is open".to_string()),
                        }
                    }
                    Action::Mnemonic(words) => match ui.load_words(words) {
                        Ok(()) => Ok(ui.snapshot()),
                        Err(e) => Err(e),
                    },
                    Action::Pin(_) | Action::Text(_) | Action::Digits(_) => {
                        Err("the Krux frontend takes no typed text by the console".to_string())
                    }
                    Action::Host { .. } => Err("the Krux frontend takes no request of a host".to_string()),
                }
            }
        }
    }

    /// A press of a button of the device, as the joystick and the buttons beside it give
    /// it: the SeedSigner frontend moves its focus with them; the Specter frontend has no
    /// buttons beside its panel, and the press is refused.
    pub fn press(&mut self, key: Key) -> bool {
        match self {
            App::Specter(_) => {
                let _ = key;
                false
            }
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => ui.borrow_mut().key(key),
            #[cfg(feature = "krux")]
            App::Krux(ui) => ui.borrow_mut().key(key),
        }
    }

    /// A tap landed on the `at`-th button (or key) of the screen: the SeedSigner frontend
    /// says what each thing it drew is for; the Specter frontend is asked through its
    /// actions, as before.
    pub fn tap_button(&mut self, at: usize) -> Option<Snapshot> {
        match self {
            App::Specter(_) => {
                let _ = at;
                None
            }
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => {
                let mut ui = ui.borrow_mut();
                let tap = ui.tap_of_button(at)?;
                ui.tap(tap).then(|| ui.snapshot())
            }
            #[cfg(feature = "krux")]
            App::Krux(ui) => {
                let mut ui = ui.borrow_mut();
                let tap = ui.tap_of_button(at)?;
                ui.tap(tap).then(|| ui.snapshot())
            }
        }
    }

    pub fn tap_key(&mut self, at: usize) -> Option<Snapshot> {
        match self {
            App::Specter(_) => {
                let _ = at;
                None
            }
            #[cfg(feature = "seedsigner")]
            App::SeedSigner(ui) => {
                let mut ui = ui.borrow_mut();
                let tap = ui.tap_of_key(at)?;
                ui.tap(tap).then(|| ui.snapshot())
            }
            #[cfg(feature = "krux")]
            App::Krux(ui) => {
                let mut ui = ui.borrow_mut();
                let tap = ui.tap_of_key(at)?;
                ui.tap(tap).then(|| ui.snapshot())
            }
        }
    }
}
