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
//! {"cmd":"digits"}, {"cmd":"mnemonic"}, {"cmd":"screen"} (re-emit), {"cmd":"quit"}.
//! Events out: {"event":"screen",...,"seq":N} and {"event":"ack","cmd":..,"ok":..}.
//! USB port 8789: request line, "ACK", response line (the legacy host protocol).

use specte_model::{Action, Model, Snapshot, Spec, Var};
use serde_json::{Value as J, json};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

mod png;
mod render;

thread_local! {
    /// labels of on-screen button presses (desktop variant), consumed by the command loop
    static QUEUE: std::cell::RefCell<std::collections::VecDeque<String>> =
        const { std::cell::RefCell::new(std::collections::VecDeque::new()) };
}

const GUI_PORT: u16 = 8787;
const USB_PORT: u16 = 8789;
const PLACEHOLDER_SIGNED: &str = "SIGNED-PSBT-PLACEHOLDER";

struct App {
    model: Model,
    seq: u64,
    gui: Mutex<Option<Sender<String>>>,
    render: bool,
    width: u32,
    height: u32,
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
fn the_model(spec: Spec, vars: std::collections::BTreeMap<String, Var>) -> Model {
    #[cfg(feature = "wallet")]
    if real_wallet() {
        let network = match vars.get("network") { Some(Var::Str(name)) => name.clone(), _ => String::from("regtest") };
        let wallet = specte_crypto::Network::from_name(&network)
            .map(|network| specte_crypto::RealCrypto::with_entropy(network, Box::new(specte_crypto::OsEntropy)))
            .expect("a network the device knows");
        return Model::with_crypto(spec, "boot", vars, Box::new(specte_model::SystemClock), Box::new(wallet));
    }
    Model::new(spec, "boot", vars)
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
    if do_render {
        render::init(width, height);
    }
    let app = Arc::new(Mutex::new(App { model: the_model(spec, vars), seq: 0, gui: Mutex::new(None), render: do_render, width, height }));
    let gui = TcpListener::bind(("127.0.0.1", GUI_PORT)).expect("GUI port 8787 (run inside a network namespace)");
    let usb = TcpListener::bind(("127.0.0.1", USB_PORT)).expect("USB port 8789");
    let a2 = app.clone();
    thread::spawn(move || serve_usb(usb, a2));
    serve_gui(gui, app);
    std::process::exit(0);
}
