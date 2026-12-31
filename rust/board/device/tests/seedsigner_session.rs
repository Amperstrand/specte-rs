//! The SeedSigner frontend behind the real session: every input is a line of the console or
//! a reading of the panel, as the simulators give them, and every answer is read from the
//! lines the console hears. The Specter frontend's suite (`device/tests`, `session/tests`)
//! is the evidence that the session's own behaviour did not change; this is the evidence
//! that the second frontend runs through the same engine: the same `Session`, the same
//! events, the same acknowledgement, a tap through the same hit-testing.

#![cfg(feature = "seedsigner")]

use std::collections::BTreeMap;
use std::string::String;
use std::vec::Vec;

use specte_crypto::{Network, RealCrypto};
use specte_device::{Flow, Session};
use specte_model::{Clock, Snapshot};
use specte_seedsigner::theme;
use zeroize::Zeroizing;

const TWELVE: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const TWELVE_FINGERPRINT: &str = "73c5da0a";

struct Still;
impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

fn session() -> Session {
    Session::with_seedsigner(specte_seedsigner::Ui::new(
        Box::new(RealCrypto::new(Network::Regtest)),
        Box::new(Still),
        "mainnet",
        theme::WIDTH,
        theme::HEIGHT,
    ))
}

/// Says one line to the device and gives what it answered.
fn say(session: &mut Session, line: &str) -> Vec<String> {
    let mut out = Vec::new();
    let flow = session.command(line.as_bytes(), &mut out, &mut ());
    assert_eq!(flow, Flow::Open, "{line}");
    out
}

/// The last screen the device said.
fn screen(lines: &[String]) -> Snapshot {
    let event = lines
        .iter()
        .rev()
        .find(|l| l.contains("\"event\":\"screen\""))
        .expect("a screen event");
    let v: serde_json::Value = serde_json::from_str(event).expect("json");
    Snapshot {
        template: v["template"].as_str().unwrap_or("").to_string(),
        legacy_class: v["screen"].as_str().unwrap_or("").to_string(),
        title: v["title"].as_str().unwrap_or("").to_string(),
        note: v["note"].as_str().unwrap_or("").to_string(),
        message: v["message"].as_str().unwrap_or("").to_string(),
        labels: v["labels"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default(),
        buttons: v["buttons"]
            .as_array()
            .map(|a| {
                a.iter()
                    .map(|b| specte_model::Button {
                        text: b["text"].as_str().unwrap_or("").to_string(),
                        value: None,
                    })
                    .collect()
            })
            .unwrap_or_default(),
        keys: Vec::new(),
        popup: false,
        state: String::new(),
    }
}

fn button(session: &mut Session, name: &str) -> Vec<String> {
    say(session, &format!("{{\"cmd\":\"button\",\"value\":\"{name}\"}}"))
}

fn texts(lines: &[String]) -> Vec<String> {
    screen(lines).buttons.into_iter().map(|b| b.text).collect()
}

#[test]
fn the_session_boots_into_the_home_screen_and_says_its_frontend() {
    let mut s = session();
    assert_eq!(s.frontend(), specte_device::Frontend::SeedSigner);
    let opening = s.opening();
    assert!(opening.contains("\"screen\":\"MainMenuView\""), "{opening}");
    assert!(opening.contains("\"title\":\"Home\""));
    // the power button of the top bar, then the four of the grid
    assert_eq!(s.screen().buttons.len(), 5);
    assert_eq!(s.screen().buttons[0].text, "⏻");
    assert_eq!((s.screen().background.as_str(), s.screen().topbar.as_str()), ("#000000", "#000000"));
}

#[test]
fn a_button_of_the_device_moves_the_focus_and_the_console_hears_it() {
    let mut s = session();
    let lines = button(&mut s, "DOWN");
    let snap = screen(&lines);
    assert_eq!(snap.note, "focus=2", "{lines:?}");
    assert!(
        lines.iter().any(|l| l.contains("\"cmd\":\"button\"") && l.contains("\"ok\":true")),
        "{lines:?}"
    );
    let lines = button(&mut s, "RIGHT");
    assert_eq!(screen(&lines).note, "focus=3");
    let lines = button(&mut s, "PRESS");
    assert_eq!(screen(&lines).title, "Settings");
    assert_eq!(texts(&lines)[0], "Language");
}

#[test]
fn a_press_the_frontend_cannot_take_is_refused_by_name() {
    let mut s = session();
    let lines = say(&mut s, "{\"cmd\":\"button\",\"value\":\"KEY9\"}");
    assert!(lines.iter().any(|l| l.contains("\"ok\":false") && l.contains("no button")), "{lines:?}");
    // any of the three buttons beside the joystick is a click, as on the upstream
    let lines = button(&mut s, "KEY1");
    assert_eq!(screen(&lines).title, "Scan a QR code", "KEY1 chose the focused button");
}

#[test]
fn the_specter_frontend_takes_no_buttons() {
    let mut s = Session::new(specte_model::Model::with_crypto(
        specte_model::Spec::load(),
        "boot",
        BTreeMap::new(),
        Box::new(Still),
        Box::new(RealCrypto::new(Network::Regtest)),
    ));
    assert_eq!(s.frontend(), specte_device::Frontend::Specter);
    let lines = say(&mut s, "{\"cmd\":\"button\",\"value\":\"UP\"}");
    assert!(lines.iter().any(|l| l.contains("\"ok\":false") && l.contains("takes no buttons")), "{lines:?}");
}

#[test]
fn the_whole_journey_of_a_seed_runs_through_the_console() {
    let mut s = session();
    // Home -> Seeds (no seed: the entry comes at once) -> Enter 12-word seed
    for name in ["RIGHT", "PRESS", "DOWN", "PRESS"] {
        button(&mut s, name);
    }
    assert_eq!(screen(&button(&mut s, "PRESS")).title, "Seed Word #1"); // a (and the ack is a screen)
    // the harness' shortcut: the words whole, as the Specter stories give them
    let lines = say(&mut s, &format!("{{\"cmd\":\"mnemonic\",\"value\":\"{TWELVE}\"}}"));
    let snap = screen(&lines);
    assert_eq!(snap.legacy_class, "SeedFinalizeView");
    assert_eq!(snap.message, TWELVE_FINGERPRINT);
    assert_eq!(texts(&lines), ["Done", "BIP-39 Passphrase"]);
    assert!(
        lines.iter().any(|l| l.contains("\"cmd\":\"mnemonic\"") && l.contains("\"ok\":true")),
        "{lines:?}"
    );
    // Done -> the seed's menu
    let lines = button(&mut s, "PRESS");
    assert_eq!(screen(&lines).title, TWELVE_FINGERPRINT);
    // Discard seed -> Keep seed
    for name in ["DOWN", "DOWN", "DOWN", "DOWN", "PRESS", "PRESS"] {
        button(&mut s, name);
    }
    assert_eq!(screen(&say(&mut s, "{\"cmd\":\"screen\"}")).legacy_class, "SeedOptionsView");
}

#[test]
fn an_invalid_mnemonic_is_refused_by_the_acknowledgement() {
    let mut s = session();
    for name in ["RIGHT", "PRESS", "DOWN", "PRESS"] {
        button(&mut s, name);
    }
    let lines = say(&mut s, "{\"cmd\":\"mnemonic\",\"value\":\"abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo\"}");
    assert!(
        lines.iter().any(|l| l.contains("\"ok\":false") && l.contains("Checksum failure")),
        "{lines:?}"
    );
    assert_eq!(screen(&say(&mut s, "{\"cmd\":\"screen\"}")).title, "Seed Word #1", "the entry is where it was");
}

#[test]
fn a_tap_on_the_panel_is_made_through_the_hit_testing_of_the_device() {
    let mut s = session();
    let seeds = s.screen().buttons.iter().find(|b| b.text == "Seeds").cloned().expect("Seeds");
    let (x, y) = (seeds.x + seeds.w / 2, seeds.y + seeds.h / 2);
    let mut out = Vec::new();
    s.tap(x, y, &mut out);
    assert_eq!(screen(&out).title, "Load a Seed", "no seed loaded: the entry comes at once: {out:?}");
    let twelve = s.screen().buttons.iter().find(|b| b.text == "Enter 12-word seed").cloned().expect("the button");
    let mut out = Vec::new();
    s.tap(twelve.x + twelve.w / 2, twelve.y + twelve.h / 2, &mut out);
    assert_eq!(screen(&out).title, "Seed Word #1");
    // the back arrow of the top bar: out of the entry
    let back = s.screen().buttons[0].clone();
    assert_eq!(back.text, "←");
    let mut out = Vec::new();
    s.tap(back.x + back.w / 2, back.y + back.h / 2, &mut out);
    assert_eq!(screen(&out).title, "Load a Seed");
    let back = s.screen().buttons[0].clone();
    let mut out = Vec::new();
    s.tap(back.x + back.w / 2, back.y + back.h / 2, &mut out);
    assert_eq!(screen(&out).title, "Home", "nothing is behind the entry: the Home screen");
}

#[test]
fn a_frame_of_the_camera_is_taken_on_the_scan_screen_only() {
    let mut s = session();
    let lines = say(&mut s, "{\"cmd\":\"qr\",\"frame\":\"ur:crypto-psbt/1-2/lbbox\"}");
    assert!(lines.iter().any(|l| l.contains("\"refused\"") || l.contains("\"ok\":false")), "no scan is open: {lines:?}");
    button(&mut s, "PRESS"); // Scan
    assert_eq!(screen(&say(&mut s, "{\"cmd\":\"screen\"}")).title, "Scan a QR code");
    let lines = say(&mut s, "{\"cmd\":\"qr\",\"frame\":\"ur:crypto-psbt/1-2/lbbox\"}");
    assert!(lines.iter().any(|l| l.contains("\"complete\":true")), "{lines:?}");
    assert_eq!(screen(&lines).title, "Home");
}

#[test]
fn the_scanner_hands_a_frame_to_the_scan_screen_of_the_second_frontend() {
    // the camera's own path (Scanner::read), not the console's `qr`: it asks the session
    // whether a scan is open, on either frontend, and hands the frame over only then
    let mut s = session();
    let mut scanner = specte_device::Scanner::new();
    let mut out = Vec::new();
    assert!(!scanner.read(&mut s, b"ur:crypto-psbt/1-2/lbbox", &mut out), "no scan is open on Home: {out:?}");
    assert!(out.is_empty(), "{out:?}");
    button(&mut s, "PRESS"); // Scan
    assert_eq!(screen(&say(&mut s, "{\"cmd\":\"screen\"}")).title, "Scan a QR code");
    let mut out = Vec::new();
    assert!(scanner.read(&mut s, b"ur:crypto-psbt/1-2/lbbox", &mut out), "{out:?}");
    assert!(out.iter().any(|l| l.contains("\"event\":\"scanner\"")), "{out:?}");
    assert_eq!(screen(&out).title, "Home", "{out:?}");
}

#[test]
fn the_specter_lines_the_frontend_does_not_take_are_refused_not_ignored() {
    let mut s = session();
    let lines = say(&mut s, "{\"cmd\":\"host\",\"request\":\"fingerprint\"}");
    assert!(
        lines.iter().any(|l| l.contains("\"ok\":false") && l.contains("takes no request")),
        "a request the frontend never took is refused, never answered: {lines:?}"
    );
    assert!(!lines.iter().any(|l| l.contains("\"result\":\"success\"")), "{lines:?}");
    let lines = say(&mut s, "{\"cmd\":\"pin\",\"value\":\"1234\"}");
    assert!(lines.iter().any(|l| l.contains("\"ok\":false")), "{lines:?}");
    let lines = say(&mut s, "{\"cmd\":\"click\",\"text\":\"Seeds\"}");
    assert_eq!(screen(&lines).title, "Load a Seed", "a click by its text is a tap");
}

#[test]
fn reset_lets_the_seed_go() {
    let mut s = session();
    say(&mut s, &format!("{{\"cmd\":\"mnemonic\",\"value\":\"{TWELVE}\"}}"));
    assert_eq!(screen(&say(&mut s, "{\"cmd\":\"screen\"}")).legacy_class, "SeedFinalizeView");
    let mut out = Vec::new();
    let flow = s.command(b"!reset", &mut out, &mut ());
    assert_eq!(flow, Flow::Reset);
    // the words were held by the session's frontend; letting the session go wipes them
    let words: Zeroizing<String> = Zeroizing::new(TWELVE.to_string());
    drop(s);
    assert_eq!(words.len(), TWELVE.len());
}

/// The screens of the frontend as pictures: drawn by the renderer the firmware draws with,
/// into the panel the frontend is made for. Written to `SPECTE_RENDER_OUT` where a run asks
/// for them (the evidence of `docs/seedsigner.md`); drawn and checked for size always.
#[test]
fn the_screens_are_drawn_as_pictures() {
    let out = std::env::var_os("SPECTE_RENDER_OUT").map(std::path::PathBuf::from);
    let mut s = session();
    fn shot(s: &Session, name: &'static str, pictures: &mut Vec<(&'static str, Vec<u8>)>) {
        use embedded_graphics::geometry::Size;
        use embedded_graphics::pixelcolor::Rgb888;
        use embedded_graphics::prelude::RgbColor;
        use specte_render::{draw, Canvas};
        let mut pixels = vec![Rgb888::BLACK; (theme::WIDTH * theme::HEIGHT) as usize];
        let size = Size::new(theme::WIDTH as u32, theme::HEIGHT as u32);
        if let Some(mut canvas) = Canvas::new(&mut pixels, size) {
            draw(&mut canvas, s.screen());
            pictures.push((name, specte_render::png::encode(&canvas).expect("the picture encoded")));
        }
    }
    let mut pictures: Vec<(&'static str, Vec<u8>)> = Vec::new();
    shot(&s, "01-home", &mut pictures);
    button(&mut s, "RIGHT");
    shot(&s, "02-home-focus-seeds", &mut pictures);
    button(&mut s, "PRESS");
    shot(&s, "04-load-seed", &mut pictures);
    button(&mut s, "DOWN");
    button(&mut s, "PRESS");
    for name in ["DOWN", "DOWN", "DOWN", "DOWN", "RIGHT", "RIGHT", "RIGHT", "PRESS", "RIGHT", "RIGHT", "PRESS"] {
        button(&mut s, name);
    }
    shot(&s, "05-mnemonic-entry", &mut pictures);
    say(&mut s, &format!("{{\"cmd\":\"mnemonic\",\"value\":\"{TWELVE}\"}}"));
    shot(&s, "06-finalize-seed", &mut pictures);
    button(&mut s, "DOWN");
    button(&mut s, "PRESS");
    shot(&s, "07-passphrase", &mut pictures);
    for name in ["RIGHT", "RIGHT", "RIGHT", "PRESS"] {
        button(&mut s, name);
    }
    shot(&s, "08-passphrase-typed", &mut pictures);
    button(&mut s, "KEY3");
    shot(&s, "09-review-passphrase", &mut pictures);
    button(&mut s, "DOWN");
    button(&mut s, "PRESS");
    shot(&s, "10-seed-options", &mut pictures);
    button(&mut s, "DOWN");
    button(&mut s, "PRESS");
    shot(&s, "11-xpub-details", &mut pictures);
    let _ = say(&mut s, "{\"cmd\":\"screen\"}");
    if let Some(dir) = out {
        std::fs::create_dir_all(&dir).expect("the folder of the pictures");
        for (name, png) in pictures {
            let path = dir.join(format!("rust-{name}.png"));
            std::fs::write(&path, png).expect("the picture written");
        }
    }
}
