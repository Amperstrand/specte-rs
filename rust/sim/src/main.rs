//! specte-sim: the specte-rs core speaking the harness protocol.
//!
//! The same Robot suites that run against the legacy firmware and the spec
//! model run against this binary (`--variable SPECTER_TARGET:rust_sim`). It is
//! the first executable piece of the port: the navigation core, without a
//! renderer, plus the Slint adapter (src/render.rs, ui/app.slint). The renderer
//! draws the toolkit-neutral view model that specte-model derives from the spec
//! (template widget tree + theme), so another toolkit can render the same data.
//! Set SPECTER_RENDER=0 to run without it. Built with the feature `wallet`, a run with
//! SPECTER_WALLET=real has the real wallet behind the model's Crypto seam (specte-crypto)
//! instead of the recorded answers; the default is the recorded answers.
//!
//! GUI port 8787: JSON lines. Commands in: {"cmd":"click","text":"Wallets"},
//! {"cmd":"pin","value":"1234"}, {"cmd":"key","value":"<OK>"}, {"cmd":"type"},
//! {"cmd":"digits"}, {"cmd":"mnemonic"}, {"cmd":"screen"} (re-emit), {"cmd":"quit"},
//! {"cmd":"qr","frame":"<what the code says>"} (or `"scan"`, a frame of the camera, on the
//! scan screen alone, as the console of a device takes it in `Session::scan`),
//! {"cmd":"tick","ms":N} (steps the clock where SPECTER_CLOCK=step made it one that stands
//! still, and sends the screen again: the frame of an animated code, on demand),
//! and {"cmd":"slide","rows":N}: a finger that is not on the panel slides N rows of the
//! page that is up, through the pointer and the slide of the board, as the device's console
//! takes it. A drag of the mouse on a page of the window goes the same way.
//! Events out: {"event":"screen",...,"seq":N} and {"event":"ack","cmd":..,"ok":..}.
//! USB port 8789: request line, "ACK", response line (the legacy host protocol).
//! SPECTER_GUI_PORT and SPECTER_USB_PORT give other ports than the legacy simulator's, for a
//! run beside another.

use specte_model::{Action, Clock, Model, Snapshot, Spec, Var};
use serde_json::{Value as J, json};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

mod png;
mod render;

/// The gesture of the board: the file of the device crate that holds the pointer and the
/// slide (`rust/board/device/src/pointer.rs`), compiled here from its own source. The board
/// is a workspace of its own and inherits its dependencies from its root, which cargo
/// resolves from the workspace it is loaded in: the simulator cannot depend on the crate.
/// The file depends on nothing, so it is the board's code and not a copy of it.
#[path = "../../board/device/src/pointer.rs"]
mod pointer;

thread_local! {
    /// labels of on-screen button presses (desktop variant), consumed by the command loop
    static QUEUE: std::cell::RefCell<std::collections::VecDeque<String>> =
        const { std::cell::RefCell::new(std::collections::VecDeque::new()) };
}

const PLACEHOLDER_SIGNED: &str = "SIGNED-PSBT-PLACEHOLDER";

/// A port of the simulator: the legacy simulator's, or what the environment names.
fn port(named: &str, legacy: u16) -> u16 {
    std::env::var(named).ok().and_then(|said| said.parse().ok()).unwrap_or(legacy)
}

/// The gesture of the board, as the loop of the firmware holds it: the pointer and the slide
/// a reading goes through.
struct Gesture {
    pointer: pointer::Pointer,
    slide: pointer::Slide,
}

impl Gesture {
    fn new() -> Gesture {
        Gesture { pointer: pointer::Pointer::new(pointer::MOVE_PX), slide: pointer::Slide::new() }
    }
}

struct App {
    model: Model,
    seq: u64,
    gui: Mutex<Option<Sender<String>>>,
    render: bool,
    width: u32,
    height: u32,
    gesture: Gesture,
    /// the clock of the model where SPECTER_CLOCK=step made it one a command steps
    stepped: Option<Stepped>,
}

/// The clock of the model where SPECTER_CLOCK=step said so: it says the time the `tick`
/// commands made, and never moves on its own, so that the frame of an animated code is
/// what a test asks for.
#[derive(Clone, Default)]
struct Stepped(Arc<AtomicU64>);

impl Clock for Stepped {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// The clock the environment asks for: one a command steps with SPECTER_CLOCK=step, else
/// none (the clock of the system).
fn stepped_clock() -> Option<Stepped> {
    (std::env::var("SPECTER_CLOCK").as_deref() == Ok("step")).then(Stepped::default)
}

/// Push the snapshot to the renderer (main thread only: Slint requires it).
fn present(app: &App, snap: &Snapshot) {
    if app.render {
        let vm = specte_model::snapshot_widgets(&app.model.spec, &app.model, snap);
        if std::env::var_os("SPECTE_DEBUG_VM").is_some() {
            eprintln!("[vm] state={} template={} labels={} buttons={}", snap.state, snap.template, vm.labels.len(), vm.buttons.len());
            for l in vm.labels.iter().take(6) {
                eprintln!("[vm]   label ({},{},{},{}) size={} color={} center={} {:?}", l.x, l.y, l.w, l.h, l.size, l.color, l.center, l.text);
            }
        }
        render::show(&vm, app.width, app.height);
    }
}

fn screen_event(app: &App, snap: &Snapshot) -> String {
    json!({
        "event": "screen", "seq": app.seq, "screen": snap.legacy_class, "template": snap.template,
        "title": snap.title, "note": snap.note, "message": snap.message, "labels": snap.labels,
        "buttons": snap.buttons.iter().map(|b| json!({"text": b.text, "value": b.value})).collect::<Vec<_>>(),
        "popup": snap.popup,
    }).to_string()
}

fn ack(cmd: &str, seq: u64, ok: bool, error: Option<&str>) -> String {
    json!({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq}).to_string()
}

fn run_command(app: &mut App, cmd: &J) -> Option<String> {
    let kind = cmd["cmd"].as_str().unwrap_or("").to_string();
    let result: Result<Snapshot, String> = match kind.as_str() {
        "click" => app.model.act(&Action::Click(cmd["text"].as_str().unwrap_or("").to_string())),
        "set" => app.model.act(&Action::Click(cmd["value"].to_string().trim_matches('"').to_string())),
        "pin" => app.model.act(&Action::Pin(cmd["value"].as_str().unwrap_or("").to_string())),
        "type" => app.model.act(&Action::Text(cmd["value"].as_str().unwrap_or("").to_string())),
        "mnemonic" => app.model.act(&Action::Mnemonic(cmd["value"].as_str().unwrap_or("").to_string())),
        "digits" => app.model.act(&Action::Digits(cmd["value"].as_str().unwrap_or("").to_string())),
        "key" => {
            let value = cmd["value"].as_str().unwrap_or("").to_string();
            match app.model.act(&Action::Key(value.clone())) {
                Ok(s) => Ok(s),
                Err(_) => {
                    // "<OK> Done" style keys act as buttons on screens without a keyboard callback
                    app.model.act(&Action::Click(value.chars().next().map(|c| c.to_string()).unwrap_or_default()))
                        .or_else(|_| app.model.act(&Action::Click(value)))
                }
            }
        }
        "screen" => Ok(app.model.snapshot()),
        "slide" => return Some(slide(app, cmd["rows"].as_i64().unwrap_or(0))),
        "qr" | "scan" => return Some(scan(app, &kind, cmd["frame"].as_str().unwrap_or(""))),
        "tick" => return Some(tick(app, cmd["ms"].as_u64().unwrap_or(0))),
        "screenshot" => {
            let path = cmd["path"].as_str().unwrap_or("").to_string();
            return Some(match render::screenshot(&path, app.width, app.height) {
                Ok(()) => ack(&kind, app.seq, true, None),
                Err(e) => ack(&kind, app.seq, false, Some(&e)),
            });
        }
        "cancel" => app.model.act(&Action::Click("\u{F053} Cancel".into())),
        "quit" => return Some("quit".into()),
        other => return Some(ack(other, app.seq, false, Some("unknown command"))),
    };
    match result {
        Ok(snap) => {
            app.seq += 1;
            present(app, &snap);
            let ev = screen_event(app, &snap);
            Some(ev + "\n" + &ack(&kind, app.seq, true, None))
        }
        Err(e) => Some(ack(&kind, app.seq, false, Some(&e))),
    }
}

/// The `qr` / `scan` command: a frame of the camera, taken on the scan screen alone and
/// answered as the console of a device answers it (`Session::scan`): a part read is said
/// with how far the code is, a code read whole shows the first screen of the request it is,
/// and a frame not taken says why (`"refused"`).
fn scan(app: &mut App, name: &str, frame: &str) -> String {
    let held = app.model.scan_progress().unwrap_or((0, 0));
    let result = app.model.scan_frame(frame);
    let mut said = json!({"event": "ack", "cmd": name, "ok": true, "error": null});
    if let Some(kind) = app.model.scan_refused() {
        said["ok"] = json!(false);
        said["refused"] = json!(kind);
        said["part"] = json!(held.0);
        said["of"] = json!(held.1);
        if let Ok(snap) = &result {
            said["error"] = json!(snap.message);
        }
    } else {
        match app.model.scan_progress() {
            Some((done, total)) => {
                said["part"] = json!(done);
                said["of"] = json!(total);
            }
            None => said["complete"] = json!(true),
        }
    }
    match result {
        Ok(snap) => {
            app.seq += 1;
            present(app, &snap);
            said["seq"] = json!(app.seq);
            screen_event(app, &snap) + "\n" + &said.to_string()
        }
        Err(e) => {
            said["ok"] = json!(false);
            said["error"] = json!(e);
            said["seq"] = json!(app.seq);
            said.to_string()
        }
    }
}

/// The `tick` command: the clock of the model steps by `ms`, where it is one a command
/// steps, and the screen is sent again, with which part of the code it shows.
fn tick(app: &mut App, ms: u64) -> String {
    let Some(clock) = app.stepped.clone() else {
        return ack("tick", app.seq, false, Some("the clock of this simulator is not one a command steps: SPECTER_CLOCK=step"));
    };
    if ms == 0 {
        return ack("tick", app.seq, false, Some("a tick wants ms: above zero"));
    }
    clock.0.fetch_add(ms.saturating_mul(1_000_000), Ordering::SeqCst);
    let snap = app.model.snapshot();
    app.seq += 1;
    present(app, &snap);
    let mut said = json!({"event": "ack", "cmd": "tick", "ok": true, "error": null, "seq": app.seq, "ms": ms});
    if let Some(frame) = app.model.signed_psbt_frame() {
        said["part"] = json!(frame.part);
        said["of"] = json!(frame.total);
    }
    screen_event(app, &snap) + "\n" + &said.to_string()
}

/// The page that is up on the window, as [`Slide::follow`] takes it: its first row, how
/// many rows the screen holds, how many rows it has, and the height of a row.
fn page_up(app: &App) -> Option<(usize, usize, usize, i64)> {
    let vm = specte_model::snapshot_widgets(&app.model.spec, &app.model, &app.model.snapshot());
    vm.pages.first().map(|p| (p.first, p.shown, p.rows.len(), p.line_h))
}

/// One reading of a pointer over the window, as the loop of the firmware hands it one of the
/// touch controller: through the pointer and the slide of the board, the page that is up
/// follows it a row for a row. Said: whether the page moved.
fn touch(app: &mut App, reading: Option<pointer::Sample>) -> bool {
    let page = page_up(app);
    let Some(event) = app.gesture.pointer.sample(reading) else { return false };
    let mut moved = false;
    app.gesture.slide.follow(event, page, |rows| {
        moved = app.model.scroll(rows);
        moved
    });
    moved
}

/// The `slide` command: a finger that is not on the panel comes down on the page that is
/// up, goes `rows` rows of it up or down, and leaves, a reading at a time through [`touch`]:
/// the same finger the device's console makes (`Session::slide`), and answered the same.
fn slide(app: &mut App, rows: i64) -> String {
    let Some((_, _, _, line_h)) = page_up(app) else {
        return ack("slide", app.seq, false, Some("no page on this screen"));
    };
    if rows == 0 {
        return ack("slide", app.seq, false, Some("a slide wants rows: above zero, or below"));
    }
    let vm = specte_model::snapshot_widgets(&app.model.spec, &app.model, &app.model.snapshot());
    let page = &vm.pages[0];
    let (x, y) = ((page.x + page.w / 2) as i32, (page.y + page.h / 2) as i32);
    let (first, room) = (page.first as i64, page.rows.len() as i64 + 1);
    drop(vm);
    // further than the page is long goes as far as its last row
    for reading in pointer::drag(x, y, rows.clamp(-room, room), line_h) {
        touch(app, reading);
    }
    let moved = page_up(app).map_or(first, |page| page.0 as i64) - first;
    if moved == 0 {
        return ack("slide", app.seq, false, Some("the page is at that end"));
    }
    app.seq += 1;
    let snap = app.model.snapshot();
    present(app, &snap);
    let said = json!({ "event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": app.seq, "moved": moved });
    format!("{}\n{}", screen_event(app, &snap), said)
}

/// A finger on the window of the simulator, the mouse on a page: `Some` is where it is,
/// `None` that it left. The reading goes through the gesture of the board, and a page that
/// moved is said as the `slide` command says it, so that a console log reads the same whether
/// the command or the mouse acted.
fn finger(app: &Arc<Mutex<App>>, reading: Option<(f32, f32)>) {
    let mut a = app.lock().unwrap();
    let before = page_up(&a).map_or(0, |page| page.0 as i64);
    let moved = touch(&mut a, reading.map(|(x, y)| pointer::Sample { x: x as i32, y: y as i32 }));
    if !moved {
        return;
    }
    a.seq += 1;
    let snap = a.model.snapshot();
    present(&a, &snap);
    let said = json!({ "event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": a.seq, "moved": page_up(&a).map_or(0, |page| page.0 as i64) - before });
    emit(&a, &format!("{}\n{}", screen_event(&a, &snap), said));
}

fn emit(app: &App, line: &str) {
    if let Some(tx) = app.gui.lock().unwrap().as_ref() {
        let _ = tx.send(line.to_string());
    }
}

fn serve_gui(listener: TcpListener, app: Arc<Mutex<App>>) {
    for stream in listener.incoming() {
        let Ok(stream) = stream else { continue };
        let (rd, mut wr) = match stream.try_clone() {
            Ok(s) => (BufReader::new(s), stream),
            Err(_) => continue,
        };
        let (tx, rx) = std::sync::mpsc::channel::<String>();
        *app.lock().unwrap().gui.lock().unwrap() = Some(tx);
        let writer = thread::spawn(move || {
            for line in rx {
                if wr.write_all((line + "\n").as_bytes()).and_then(|_| wr.flush()).is_err() {
                    break;
                }
            }
        });
        for line in rd.lines().map_while(Result::ok) {
            let line = line.trim().to_string();
            if line == "quit" {
                break;
            }
            let Ok(cmd) = serde_json::from_str::<J>(&line) else { continue };
            let out = { let mut a = app.lock().unwrap(); run_command(&mut a, &cmd) };
            match out {
                Some(text) if text == "quit" => {}
                Some(text) => emit(&app.lock().unwrap(), &text),
                None => {}
            }
        }
        let mut a = app.lock().unwrap();
        if let Some(tx) = a.gui.lock().unwrap().take() {
            drop(tx);
        }
        drop(a);
        let _ = writer.join();
    }
}

fn serve_usb(listener: TcpListener, app: Arc<Mutex<App>>) {
    for stream in listener.incoming() {
        let Ok(stream) = stream else { continue };
        let _ = handle_usb(stream, &app);
    }
}

fn handle_usb(stream: TcpStream, app: &Arc<Mutex<App>>) -> std::io::Result<()> {
    let mut wr = stream.try_clone()?;
    let mut reader = BufReader::new(stream);
    let mut line = String::new();
    loop {
        line.clear();
        if reader.read_line(&mut line)? == 0 {
            return Ok(());
        }
        let request = line.trim().to_string();
        if request.is_empty() {
            continue;
        }
        wr.write_all(b"ACK\r\n")?;
        wr.flush()?;
        let (interactive, cmd_id) = {
            let mut a = app.lock().unwrap();
            let first = a.model.host_begin(&request);
            let cmd = a.model.host_cmd().to_string();
            a.seq += 1;
            if let Some(snap) = &first {
                emit(&a, &screen_event(&a, snap));
            }
            (first.is_some(), cmd)
        };
        if interactive {
            let started = Instant::now();
            loop {
                thread::sleep(Duration::from_millis(40));
                let mut a = app.lock().unwrap();
                let done = !a.model.in_host_request() || a.model.host_result.is_some();
                // USB answers with the PSBT itself: the screen that says so is closed and
                // the answer is sent. The recorded answers stand in for the PSBT; what the
                // real wallet signed, or its refusal, is the answer.
                let signed_alert = cmd_id == "sign" && a.model.state == "alert.tx_signed";
                if signed_alert {
                    if !real_wallet() {
                        a.model.host_result = Some(PLACEHOLDER_SIGNED.to_string());
                    }
                    a.seq += 1;
                    let snap = a.model.close_host_popup();
                    emit(&a, &screen_event(&a, &snap));
                }
                if done || signed_alert || started.elapsed() > Duration::from_secs(60) {
                    if a.model.host_result.is_none() {
                        a.model.host_result = Some("error: Device is busy".into());
                    }
                    break;
                }
            }
        }
        let answer = {
            let a = app.lock().unwrap();
            a.model.host_result.clone().unwrap_or_else(|| "success".into())
        };
        wr.write_all((answer + "\r\n").as_bytes())?;
        wr.flush()?;
    }
}

/// Whether the model runs the real wallet: SPECTER_WALLET=real, with the feature `wallet`
/// compiled in.
fn real_wallet() -> bool {
    #[cfg(feature = "wallet")]
    { std::env::var("SPECTER_WALLET").as_deref() == Ok("real") }
    #[cfg(not(feature = "wallet"))]
    { false }
}

/// The model with the wallet the environment asks for: the recorded answers, or with
/// SPECTER_WALLET=real (the feature `wallet` compiled in) the real wallet, making its keys
/// from the entropy of the host.
fn the_model(spec: Spec, vars: std::collections::BTreeMap<String, Var>, stepped: Option<Stepped>) -> Model {
    let stepped = stepped.map(|clock| Box::new(clock) as Box<dyn Clock>);
    #[cfg(feature = "wallet")]
    if real_wallet() {
        let network = match vars.get("network") { Some(Var::Str(name)) => name.clone(), _ => String::from("regtest") };
        let wallet = specte_crypto::Network::from_name(&network)
            .map(|network| specte_crypto::RealCrypto::with_entropy(network, Box::new(specte_crypto::OsEntropy)))
            .expect("a network the device knows");
        let clock = match stepped {
            Some(clock) => clock,
            None => Box::new(specte_model::SystemClock),
        };
        return Model::with_crypto(spec, "boot", vars, clock, Box::new(wallet));
    }
    match stepped {
        Some(clock) => Model::with_clock(spec, "boot", vars, clock),
        None => Model::new(spec, "boot", vars),
    }
}

fn main() {
    let spec = Spec::load();
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(std::env::var("SPECTER_NETWORK").unwrap_or_else(|_| "regtest".into())));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let width = spec.theme["display"]["width"].as_u64().unwrap_or(480) as u32;
    let height = spec.theme["display"]["height"].as_u64().unwrap_or(800) as u32;
    let do_render = std::env::var("SPECTER_RENDER").map(|v| v != "0").unwrap_or(true);
    let stepped = stepped_clock();
    let app = Arc::new(Mutex::new(App {
        model: the_model(spec, vars, stepped.clone()),
        seq: 0,
        gui: Mutex::new(None),
        render: do_render,
        width,
        height,
        gesture: Gesture::new(),
        stepped,
    }));
    if do_render {
        render::init(width, height);
        let of = app.clone();
        render::set_finger(move |reading| finger(&of, reading));
    }
    let (gui_port, usb_port) = (port("SPECTER_GUI_PORT", 8787), port("SPECTER_USB_PORT", 8789));
    let gui = TcpListener::bind(("127.0.0.1", gui_port)).expect("the GUI port (run inside a network namespace)");
    let usb = TcpListener::bind(("127.0.0.1", usb_port)).expect("the USB port");
    let a2 = app.clone();
    thread::spawn(move || serve_usb(usb, a2));
    serve_gui(gui, app);
    std::process::exit(0);
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The confirmation of a review longer than two screens hold: a page of 60 rows, as the
    /// test of the window makes one (with 29).
    fn vars() -> std::collections::BTreeMap<String, Var> {
        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("inputs summary".to_string(), Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()));
        vars.insert("page lines".to_string(), Var::List((0..60).map(|at| format!("{at}: 0.10000000 tBTC to")).collect()));
        vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
        vars
    }

    fn app_at_review() -> App {
        App {
            model: Model::new(Spec::load(), "tx.confirm", vars()),
            seq: 1,
            gui: Mutex::new(None),
            render: false,
            width: 480,
            height: 800,
            gesture: Gesture::new(),
            stepped: None,
        }
    }

    fn first(model: &Model) -> serde_json::Value {
        json!(specte_model::snapshot_widgets(&model.spec, model, &model.snapshot()).pages[0].first)
    }

    /// The lines of one answer.
    fn lines(said: &str) -> Vec<J> {
        said.split('\n').map(|line| serde_json::from_str(line).expect("JSON")).collect()
    }

    #[test]
    fn the_slide_command_answers_as_the_device_does() {
        // the lines are the device's (`Session::slide`, and its test
        // `a_slide_command_scrolls_the_page_by_the_rows_it_asks`): the screen, then the
        // acknowledgement with how far the window moved; a slide that moves nothing is the
        // acknowledgement alone, refused, and the sequence stays
        let mut app = app_at_review();
        let shown = specte_model::snapshot_widgets(&app.model.spec, &app.model, &app.model.snapshot()).pages[0].shown;
        let last = 60 - shown;
        for (rows, moved, at, seq) in [
            (3, 3, 3, 2),
            (22, 22, 25, 3),
            (-5, -5, 20, 4),
            (1000, last as i64 - 20, last, 5),
            (1, 0, last, 5),
            (-1000, -(last as i64), 0, 6),
            (-1, 0, 0, 6),
            (0, 0, 0, 6),
            (1, 1, 1, 7),
        ] {
            let got = lines(&run_command(&mut app, &json!({ "cmd": "slide", "rows": rows })).expect("answered"));
            if moved == 0 {
                let error = if rows == 0 { "a slide wants rows: above zero, or below" } else { "the page is at that end" };
                assert_eq!(got, [json!({ "event": "ack", "cmd": "slide", "ok": false, "error": error, "seq": seq })], "a slide of {rows}");
            } else {
                assert_eq!(got.len(), 2, "a slide of {rows}: {got:?}");
                assert_eq!((got[0]["event"].clone(), got[0]["seq"].clone()), (json!("screen"), json!(seq)));
                assert_eq!(got[1], json!({ "event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": seq, "moved": moved }), "a slide of {rows}");
            }
            assert_eq!(first(&app.model), at, "the window after a slide of {rows}");
        }
    }

    /// A simulator whose clock a command steps (`SPECTER_CLOCK=step`), on its main menu.
    fn stepped_app() -> App {
        let stepped = Stepped::default();
        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
        vars.insert("wallets".to_string(), Var::List(vec!["Default".into()]));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        App {
            model: Model::with_clock(Spec::load(), "menu.main", vars, Box::new(stepped.clone())),
            seq: 0,
            gui: Mutex::new(None),
            render: false,
            width: 480,
            height: 800,
            gesture: Gesture::new(),
            stepped: Some(stepped),
        }
    }

    /// The `scan` line and the `tick` line answer as the console of the device answers them
    /// (`Session::scan`, `Session::tick`, and their tests): a frame not taken is the
    /// acknowledgement alone and says why; a part read is said with how far the code is; a
    /// code read whole is complete. A tick is refused unless the clock is one a command
    /// steps, and steps it then, sending the screen again.
    #[test]
    fn the_scan_and_tick_commands_answer_as_the_device_does() {
        let spec = Spec::load();
        let example = &spec.commands["sign"]["example"];
        let text = example["request"].as_str().expect("a request").trim_start_matches("sign ");
        let chunks: Vec<&str> = text.as_bytes().chunks(24).map(|c| std::str::from_utf8(c).expect("ASCII")).collect();
        let n = chunks.len();
        assert!(n > 2);

        let mut app = stepped_app();
        let frame = |name: &str, at: usize| json!({"cmd": name, "frame": format!("p{}of{} {}", at + 1, n, chunks[at])});
        // no scan is open: the acknowledgement alone, under either name
        for name in ["scan", "qr"] {
            let got = lines(&run_command(&mut app, &frame(name, 0)).expect("answered"));
            assert_eq!(got.len(), 1, "{got:?}");
            assert_eq!(
                got[0],
                json!({"event": "ack", "cmd": name, "ok": false, "error": "no scan is open: the scanner reads nothing here", "refused": "no scan", "part": 0, "of": 0, "seq": 0}),
                "{name}"
            );
        }
        run_command(&mut app, &json!({"cmd": "click", "text": "Scan QR code"})).expect("the scan opens");
        for at in 0..n - 1 {
            let name = if at % 2 == 0 { "scan" } else { "qr" };
            let got = lines(&run_command(&mut app, &frame(name, at)).expect("answered"));
            assert_eq!(got.len(), 2, "{got:?}");
            assert_eq!((got[0]["event"].clone(), got[0]["template"].clone()), (json!("screen"), json!("progress")));
            assert_eq!(
                got[1],
                json!({"event": "ack", "cmd": name, "ok": true, "error": null, "seq": got[0]["seq"], "part": at + 1, "of": n}),
                "part {}",
                at + 1
            );
        }
        let got = lines(&run_command(&mut app, &frame("scan", n - 1)).expect("answered"));
        assert_eq!(got[0]["template"], "transaction", "the code is whole: the review");
        assert_eq!(got[1], json!({"event": "ack", "cmd": "scan", "ok": true, "error": null, "seq": got[0]["seq"], "complete": true}));

        // a tick steps the clock and sends the screen again; one that steps nothing is the
        // acknowledgement alone
        let seq = app.seq;
        for bad in [json!({"cmd": "tick"}), json!({"cmd": "tick", "ms": 0})] {
            let got = lines(&run_command(&mut app, &bad).expect("answered"));
            assert_eq!((got.len(), got[0]["ok"].clone()), (1, json!(false)), "{bad}");
            assert!(got[0]["error"].as_str().unwrap().contains("above zero"), "{bad}");
        }
        let got = lines(&run_command(&mut app, &json!({"cmd": "tick", "ms": 500})).expect("answered"));
        assert_eq!(got.len(), 2, "{got:?}");
        assert_eq!(
            (got[0]["event"].clone(), got[0]["seq"].clone(), got[0]["template"].clone()),
            (json!("screen"), json!(seq + 1), json!("transaction"))
        );
        assert_eq!(got[1], json!({"event": "ack", "cmd": "tick", "ok": true, "error": null, "seq": seq + 1, "ms": 500}));
        assert_eq!(app.seq, seq + 1, "a tick refused leaves the sequence where it was");

        // a simulator whose clock runs on has no clock a command steps
        let got = lines(&run_command(&mut app_at_review(), &json!({"cmd": "tick", "ms": 500})).expect("answered"));
        assert_eq!((got.len(), got[0]["ok"].clone()), (1, json!(false)));
        assert!(got[0]["error"].as_str().unwrap().contains("SPECTER_CLOCK=step"));
    }

    #[test]
    fn a_finger_on_the_window_moves_the_page_as_the_command_does() {
        let held = Arc::new(Mutex::new(app_at_review()));
        let (x, y) = (240.0, 400.0);
        finger(&held, Some((x, y)));
        assert_eq!(first(&held.lock().unwrap().model), 0, "the finger comes down");
        for step in 1..=3 {
            finger(&held, Some((x, y - 24.0 * step as f32)));
            assert_eq!(first(&held.lock().unwrap().model), step, "a row of the page for a row of the way");
        }
        finger(&held, None);
        let mut a = held.lock().unwrap();
        let said = run_command(&mut a, &json!({ "cmd": "slide", "rows": 2 })).expect("answered");
        assert_eq!(lines(&said)[1]["moved"], 2, "{said}");
        assert_eq!(first(&a.model), 5, "the command goes on from where the finger left");
    }
}
