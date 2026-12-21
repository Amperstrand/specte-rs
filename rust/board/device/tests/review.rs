//! The review of a transaction as the board shows it, read back from the pixels.
//!
//! The session is the one the firmware runs (the line protocol, and the real wallet behind
//! the model's `Crypto` seam), the renderer is the one of the board (`specte-render`), and
//! what a test asserts it reads from the pixels that were drawn, with the font the renderer
//! drew them with. A line that was not drawn, cut with dots, or drawn over another is not
//! read as that line. Nothing here asks the model what it holds.
//!
//! A transaction is shown page by page and scroll position by scroll position; every
//! position keeps the way out (Cancel and Confirm), and every line the transaction is
//! expected to show is read at one of them. The screens are written as pictures to
//! `SPECTE_RENDER_OUT` (a folder of the system's temporary directory otherwise), one file
//! per screen.
//!
//! The content is the legacy's (`src/gui/screens/transaction.py`, `src/apps/wallets/
//! manager.py`), which stays the reference. Where the legacy leaves a line out of reach the
//! test wants the line all the same: the page of its summary starts under a title that grew
//! and under the switch of the details, and ends a line above the buttons
//! (transaction.py:32-33), so a transaction with a long title or many outputs shows few
//! lines at a time; the test asks that every line is reached before the confirmation.

use std::collections::{BTreeMap, HashMap};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, Fingerprint};
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::{Secp256k1, SecretKey};
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use embedded_graphics::geometry::{Point, Size};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::primitives::Rectangle;
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::pointer::{Pointer, Sample, Slide};
use specte_device::tap::{hit, Tap};
use specte_device::{Flow, Session};
use specte_model::{char_px, Clock, Crypto, Model, PageVm, ScreenWidgets, Spec, Var};
use specte_qr_encode::{PsbtQr, PsbtQrDecoder, QrFormat, DEFAULT_RATE_MS};
use specte_render::{
    draw, draw_text, font_for, line_height, parse_color, Align, Canvas, TextStyle, VAlign, Wrap,
};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The account key of the test mnemonic at `m/44h/1h/0h` (as `rust/crypto/tests/recorded.rs`
/// holds it): the wallet `Legacy` of the stories.
const TPUB44: &str = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";

/// The account of the default wallet, `84h/1h/0h`.
const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];

/// The account of the `Legacy` wallet, `44h/1h/0h`.
const LEGACY: [u32; 3] = [44 + HARDENED, 1 + HARDENED, HARDENED];

const WIDTH: i32 = 480;
const HEIGHT: i32 = 800;

/// The same entropy every time: the key comes from the words, nothing else needs it.
struct Fixed;

impl Entropy for Fixed {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

/// A clock that goes on a nanosecond at a time.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// A clock the test sets: it moves only when the test moves it.
struct Set(Arc<AtomicU64>);

impl Clock for Set {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// The wallet with the key of the test mnemonic, on regtest as the stories are.
fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed));
    crypto
        .load_words(WORDS)
        .expect("the key of the test mnemonic");
    crypto
}

/// An input of a transaction: what it spends, and the derivation it names.
#[derive(Clone)]
struct Spend {
    script: ScriptBuf,
    key: PublicKey,
    fingerprint: [u8; 4],
    path: Vec<u32>,
    sat: u64,
}

/// An address of an account of the key of the device: what it spends at `branch`/`index`.
fn mine(wallet: &RealCrypto, account: &[u32], branch: u32, index: u32, sat: u64) -> Spend {
    let key = wallet.key().expect("the key of the test mnemonic");
    let mut path = account.to_vec();
    path.extend([branch, index]);
    let public = key
        .derive(&path)
        .expect("derived")
        .public_key_with(&Secp256k1::new())
        .expect("the public key");
    Spend {
        script: p2wpkh(&public),
        key: public,
        fingerprint: key.fingerprint(),
        path,
        sat,
    }
}

/// A key of a seed the device does not hold, the same for the same `seed`.
fn other(seed: u8) -> PublicKey {
    let secret = SecretKey::from_slice(&[seed; 32]).expect("a secret key");
    PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ))
}

/// An input of no wallet of the device, named with the fingerprint of another device.
fn theirs(seed: u8, sat: u64) -> Spend {
    Spend {
        key: other(seed),
        script: p2wpkh(&other(seed)),
        fingerprint: [seed; 4],
        path: vec![0, u32::from(seed)],
        sat,
    }
}

/// An output to an address nobody of the device knows: never change.
fn pay(sat: u64, seed: u8) -> TxOut {
    TxOut {
        value: Amount::from_sat(sat),
        script_pubkey: p2wpkh(&other(seed)),
    }
}

/// An output paid to the address a [`Spend`] names, at its value.
fn to(spend: &Spend) -> TxOut {
    TxOut {
        value: Amount::from_sat(spend.sat),
        script_pubkey: spend.script.clone(),
    }
}

/// The address an output pays to.
fn address(output: &TxOut) -> String {
    Network::Regtest
        .address(&output.script_pubkey)
        .expect("an address the network knows")
        .to_string()
}

/// A transaction as a host sends it: every input funded with a witness utxo and named with
/// a derivation, nothing signed.
struct Tx {
    version: i32,
    locktime: u32,
    /// The inputs, each with its sequence (`None`: locktime disabled).
    inputs: Vec<(Spend, Option<u32>)>,
    outputs: Vec<TxOut>,
    /// The outputs that carry the derivation of the wallet they are said to pay, as a host
    /// that knows the wallet sends them: (output, what the derivation names).
    belongs: Vec<(usize, Spend)>,
}

impl Tx {
    fn new(inputs: Vec<Spend>, outputs: Vec<TxOut>) -> Tx {
        Tx {
            version: 2,
            locktime: 0,
            inputs: inputs.into_iter().map(|spend| (spend, None)).collect(),
            outputs,
            belongs: Vec::new(),
        }
    }

    fn spent(&self) -> u64 {
        self.inputs.iter().map(|(spend, _)| spend.sat).sum()
    }

    fn paid(&self) -> u64 {
        self.outputs
            .iter()
            .map(|output| output.value.to_sat())
            .sum()
    }

    fn fee(&self) -> u64 {
        self.spent() - self.paid()
    }

    /// The PSBT, base64, as the host sends it on the `sign` line.
    fn psbt(&self) -> String {
        let unsigned = Transaction {
            version: Version::non_standard(self.version),
            lock_time: LockTime::from_consensus(self.locktime),
            input: self
                .inputs
                .iter()
                .enumerate()
                .map(|(at, (_, sequence))| TxIn {
                    previous_output: OutPoint {
                        txid: Txid::from_raw_hash(sha256d::Hash::hash(&[at as u8 + 1; 32])),
                        vout: 0,
                    },
                    script_sig: ScriptBuf::new(),
                    sequence: sequence.map_or(Sequence::MAX, Sequence::from_consensus),
                    witness: bitcoin::Witness::default(),
                })
                .collect(),
            output: self.outputs.clone(),
        };
        let mut psbt = Psbt::from_unsigned_tx(unsigned).expect("a PSBT");
        let derivation = |spend: &Spend| {
            (
                Fingerprint::from(spend.fingerprint),
                spend
                    .path
                    .iter()
                    .map(|index| ChildNumber::from(*index))
                    .collect(),
            )
        };
        for (at, (spend, _)) in self.inputs.iter().enumerate() {
            psbt.inputs[at] = Input {
                witness_utxo: Some(TxOut {
                    value: Amount::from_sat(spend.sat),
                    script_pubkey: spend.script.clone(),
                }),
                ..Input::default()
            };
            psbt.inputs[at]
                .bip32_derivation
                .insert(spend.key.inner, derivation(spend));
        }
        for (at, spend) in &self.belongs {
            psbt.outputs[*at]
                .bip32_derivation
                .insert(spend.key.inner, derivation(spend));
        }
        psbt::encode_base64(&psbt)
    }
}

/// An amount as the pages print it, with the unit of regtest.
/// A partial signature as the wire has it: DER, then the sighash type.
fn der(signature: &bitcoin::ecdsa::Signature) -> Vec<u8> {
    let mut bytes = signature.signature.serialize_der().to_vec();
    bytes.push(signature.sighash_type.to_u32() as u8);
    bytes
}

fn coins(sat: u64) -> String {
    format!("{}.{:08} tBTC", sat / 100_000_000, sat % 100_000_000)
}

/// The device with the key of the test mnemonic, at its main menu, and the wallets `extra`
/// next to the default one.
fn device(extra: &[(&str, String)]) -> Session {
    device_with(extra, Box::new(Ticking(0)))
}

/// The device as [`device`] makes it, with the clock of the caller behind it.
fn device_with(extra: &[(&str, String)], clock: Box<dyn Clock>) -> Session {
    let mut crypto = wallet();
    for (name, descriptor) in extra {
        crypto
            .add_wallet(name, descriptor)
            .unwrap_or_else(|refused| panic!("{name}: {refused}"));
    }
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    Session::new(Model::with_crypto(
        Spec::load(),
        "menu.main",
        vars,
        clock,
        Box::new(crypto),
    ))
}

/// The `Legacy` wallet of the stories next to the default one.
fn with_legacy() -> Session {
    device(&[(
        "Legacy",
        format!(
            "wpkh([{}]{TPUB44}/0/*)",
            wallet().key().expect("the key").fingerprint_text()
        )
        .replace("]", "/44h/1h/0h]"),
    )])
}

/// One line of the harness, and what the device answers, as JSON values.
fn send(session: &mut Session, line: &serde_json::Value) -> Vec<serde_json::Value> {
    let mut out = Vec::new();
    let flow = session.command(line.to_string().as_bytes(), &mut out, &mut ());
    assert_eq!(flow, Flow::Open, "{line}");
    out.iter()
        .map(|l| serde_json::from_str(l).expect("one JSON value per line"))
        .collect()
}

/// The host asks for the signature of `tx`: the prompts of the review are answered on the
/// way, up to the confirmation. What the device answered is returned, to be looked at.
fn ask(session: &mut Session, tx: &Tx) -> Vec<serde_json::Value> {
    let line = serde_json::json!({ "cmd": "host", "request": format!("sign {}", tx.psbt()) });
    let mut answers = send(session, &line);
    // the legacy asks first where an input is no wallet's (manager.py:389)
    for _ in 0..3 {
        if session.screen().template != "prompt" {
            break;
        }
        answers.extend(send(
            session,
            &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
        ));
    }
    assert_eq!(
        session.screen().template,
        "transaction",
        "at the confirmation: the device answered {answers:?}"
    );
    answers
}

/// The screen as the panel holds it.
struct Picture {
    pixels: Vec<Rgb888>,
}

impl Picture {
    /// The pixel at (`x`, `y`); black outside the screen.
    fn at(&self, x: i32, y: i32) -> Rgb888 {
        if x < 0 || y < 0 || x >= WIDTH || y >= HEIGHT {
            return Rgb888::BLACK;
        }
        self.pixels[(y as usize * WIDTH as usize) + x as usize]
    }
}

/// The screen drawn as the firmware's `show` draws it: the view model of the session, the
/// renderer of the board, a panel of the board's size.
fn panel(session: &Session) -> Picture {
    let mut pixels = vec![Rgb888::BLACK; (WIDTH * HEIGHT) as usize];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(WIDTH as u32, HEIGHT as u32))
            .expect("the panel's size"),
        session.screen(),
    );
    Picture { pixels }
}

/// The directory the pictures go to.
fn out_dir() -> PathBuf {
    std::env::var_os("SPECTE_RENDER_OUT")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("specte-render"))
}

/// The pictures of a review, one file per screen.
fn save(picture: &Picture, name: &str) -> PathBuf {
    let path = out_dir().join(format!("{name}.png"));
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).expect("the folder of the pictures");
    }
    let mut pixels = picture.pixels.clone();
    let canvas =
        Canvas::new(&mut pixels, Size::new(WIDTH as u32, HEIGHT as u32)).expect("the panel's size");
    std::fs::write(
        &path,
        specte_render::png::encode(&canvas).expect("the picture written"),
    )
    .expect("the picture written");
    path
}

/// The ink of a cell of the font: one bit per pixel.
type Ink = Vec<u8>;

/// Reads what the renderer wrote, with the font it wrote it with: every character of the
/// font is drawn once into a cell of its own, and a cell of the screen is the character
/// whose ink it has. A cell with ink that is no character's is an error: that is text drawn
/// over text, or cut.
struct Reader {
    glyphs: HashMap<Ink, char>,
    size: i32,
    advance: i32,
    pitch: i32,
    /// the ground the text of a page stands on, and the ground of a button's text
    background: Rgb888,
    button: Rgb888,
}

impl Reader {
    /// The reader for a font size of the theme.
    fn new(size: i32) -> Reader {
        let font = font_for(size);
        let advance = (font.character_size.width + font.character_spacing) as i32;
        let mut glyphs = HashMap::new();
        for c in ' '..='~' {
            let mut pixels = vec![Rgb888::BLACK; (advance * size) as usize];
            let mut canvas =
                Canvas::new(&mut pixels, Size::new(advance as u32, size as u32)).expect("a cell");
            draw_text(
                &mut canvas,
                Rectangle::new(Point::zero(), Size::new(advance as u32, size as u32)),
                TextStyle {
                    text: &c.to_string(),
                    size,
                    color: Rgb888::WHITE,
                    align: Align::Left,
                    valign: VAlign::Top,
                    wrap: Wrap::None,
                    spacing: 0,
                    alpha: u8::MAX,
                },
            );
            glyphs.insert(
                ink(&pixels, advance, size, 0, 0, advance, size, Rgb888::BLACK),
                c,
            );
        }
        let colors = &Spec::load().theme["colors"];
        Reader {
            glyphs,
            size,
            advance,
            pitch: line_height(size),
            background: parse_color(colors["background"].as_str().unwrap_or("#000000")),
            button: parse_color(colors["button"].as_str().unwrap_or("#000000")),
        }
    }

    /// The characters of the `cells` cells that start at (`x`, `top`) on a ground: a cell
    /// without ink is a space. The spaces after the last character are not part of the line.
    fn line(
        &self,
        picture: &Picture,
        x: i32,
        top: i32,
        cells: usize,
        ground: Rgb888,
    ) -> Result<String, String> {
        let mut text = String::new();
        for at in 0..cells {
            let left = x + at as i32 * self.advance;
            let seen = ink(
                &picture.pixels,
                WIDTH,
                HEIGHT,
                left,
                top,
                self.advance,
                self.size,
                ground,
            );
            if seen.iter().all(|byte| *byte == 0) {
                text.push(' ');
                continue;
            }
            let c = self.glyphs.get(&seen).ok_or_else(|| {
                format!("ink at x {left}, row top {top}, that is no character of the font")
            })?;
            text.push(*c);
        }
        Ok(text.trim_end().to_string())
    }

    /// The rows of a region of the screen from its top to `bottom`, one line of this font
    /// each, `cells` wide.
    fn rows(
        &self,
        picture: &Picture,
        x: i32,
        top: i32,
        bottom: i32,
        cells: usize,
        ground: Rgb888,
    ) -> Vec<String> {
        let mut rows = Vec::new();
        let mut at = top;
        while at + self.size <= bottom {
            rows.push(
                self.line(picture, x, at, cells, ground)
                    .unwrap_or_else(|refused| panic!("row at y {at}: {refused}")),
            );
            at += self.pitch;
        }
        rows
    }

    /// The characters of one line of text that stands somewhere between `left` and `right`
    /// in the line that starts at `top` (a text the screen centres): found by its ink, and
    /// read from the left of its cells, which is the left of the ink or a few pixels before
    /// it (a glyph may leave its first column empty). Nothing drawn is an empty line.
    fn line_at_ink(
        &self,
        picture: &Picture,
        top: i32,
        left: i32,
        right: i32,
        ground: Rgb888,
    ) -> String {
        let column_of = |x: i32| (top..top + self.size).any(|y| picture.at(x, y) != ground);
        let Some(first) = (left..right).find(|x| column_of(*x)) else {
            return String::new();
        };
        let last = (left..right)
            .rev()
            .find(|x| column_of(*x))
            .expect("the right of the text");
        (0..self.advance)
            .filter_map(|back| {
                let x = first - back;
                let cells = ((last - x) as usize / self.advance as usize) + 1;
                self.line(picture, x, top, cells, ground).ok()
            })
            .find(|text| !text.trim().is_empty())
            .unwrap_or_else(|| panic!("a line at y {top} that does not read"))
    }

    /// The rows of the page that are on the screen, from its top.
    fn page(&self, picture: &Picture, page: &PageVm) -> Vec<String> {
        let rows = self.rows(
            picture,
            page.x as i32,
            page.y as i32,
            (page.y + page.shown as i64 * page.line_h) as i32,
            (page.w / self.advance as i64) as usize,
            self.background,
        );
        // the rows the pixels hold are the rows the view model says are on the screen, and
        // nothing is drawn in the rest of the page
        let visible: Vec<&str> = page.visible().iter().map(|row| row.text.as_str()).collect();
        let (content, rest) = rows.split_at(visible.len());
        assert_eq!(
            content.iter().map(String::as_str).collect::<Vec<_>>(),
            visible,
            "the rows the pixels hold are the rows the view model says are on the screen (first {})",
            page.first
        );
        assert!(
            rest.iter().all(String::is_empty),
            "drawn under the rows of the page: {rest:?}"
        );
        content.to_vec()
    }

    /// The text of a button is drawn in its box: found by its ink, which stands wherever
    /// the centring of the button put it, and read from the left of that ink.
    fn button(&self, picture: &Picture, screen: &ScreenWidgets, wanted: &str) {
        let Some(button) = screen.buttons.iter().find(|b| b.text == wanted) else {
            panic!(
                "no button {wanted:?} in the view model: {:?}",
                screen.buttons
            );
        };
        // the band inside the rounded corners of the button
        let (left, top) = (button.x as i32, button.y as i32 + 11);
        let (right, bottom) = (
            (button.x + button.w) as i32,
            (button.y + button.h) as i32 - 11,
        );
        let ink_at = |x: i32, y: i32| picture.at(x, y) != self.button;
        let column_of = |x: i32| (top..bottom).any(|y| ink_at(x, y));
        let Some(first) = (left..right).find(|x| column_of(*x)) else {
            panic!("no text drawn in the button {wanted:?}");
        };
        let last = (left..right)
            .rev()
            .find(|x| column_of(*x))
            .expect("the right of the text");
        // the text stands in the middle of the height of the button, one line of the font;
        // its cells start at the left of its ink or a few pixels before it (a glyph may
        // leave its first column empty)
        let cell_top = button.y as i32 + (button.h as i32 - self.pitch) / 2;
        let read = (0..self.advance)
            .filter_map(|back| {
                let x = first - back;
                let cells = ((last - x) as usize / self.advance as usize) + 1;
                self.line(picture, x, cell_top, cells, self.button).ok()
            })
            .find(|text| !text.trim().is_empty());
        assert_eq!(
            read.as_deref().map(str::trim),
            Some(wanted),
            "the button as it is drawn"
        );
    }
}

/// The ink of the cell (`x`, `top`), `w` by `h` pixels, on a screen `width` wide: a bit for
/// every pixel that is not the ground. What lies outside the screen is nothing.
fn ink(
    pixels: &[Rgb888],
    width: i32,
    height: i32,
    x: i32,
    top: i32,
    w: i32,
    h: i32,
    ground: Rgb888,
) -> Ink {
    let mut bits = vec![0u8; ((w * h) as usize).div_ceil(8)];
    for row in 0..h {
        for column in 0..w {
            let (px, py) = (x + column, top + row);
            if px < 0 || py < 0 || px >= width || py >= height {
                continue;
            }
            if pixels[py as usize * width as usize + px as usize] != ground {
                let bit = (row * w + column) as usize;
                bits[bit / 8] |= 1 << (bit % 8);
            }
        }
    }
    bits
}

/// What a review showed: the rows read on each page, over every scroll position, and the
/// pictures of the positions.
#[derive(Default)]
struct Shown {
    summary: Vec<String>,
    details: Vec<String>,
    pictures: Vec<PathBuf>,
}

impl Shown {
    /// The rows of a page as one text, the rows joined by a space: a line the page cut in
    /// two reads as one line again.
    fn text(&self, details: bool) -> String {
        self.rows(details).join(" ")
    }

    fn rows(&self, details: bool) -> &Vec<String> {
        if details {
            &self.details
        } else {
            &self.summary
        }
    }
}

/// The host asks to sign `tx`, and the review is read.
fn show(session: &mut Session, tx: &Tx, name: &str, reader: &Reader) -> Shown {
    let answers = ask(session, tx);
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "nothing is answered to the host before the confirmation: {answers:?}"
    );
    read_review(session, name, reader)
}

/// Reads the review at the confirmation: every line of both pages, each scroll position
/// with Cancel and Confirm on it. The pictures are the files `{name}-{page}-{n}.png`, `n`
/// counting the scroll positions of the page from its top; with `SPECTE_REVIEW_ROWS` set,
/// what each of them holds is printed as it is read.
fn read_review(session: &mut Session, name: &str, reader: &Reader) -> Shown {
    assert_eq!(session.screen().template, "transaction");
    let mut shown = Shown::default();
    for (details, page) in [(false, "summary"), (true, "details")] {
        if details {
            toggle(session, reader);
        }
        let (mut read, mut total): (usize, usize) = (0, 0);
        let mut at = 0;
        while session.take_screen().is_some() {
            let picture = panel(session);
            shown
                .pictures
                .push(save(&picture, &format!("{name}-{page}-{at}")));
            at += 1;
            let screen = session.screen();
            let [up] = screen.pages.as_slice() else {
                panic!("one page is up: {}", screen.pages.len())
            };
            if std::env::var_os("SPECTE_REVIEW_ROWS").is_some() {
                eprintln!("{} {page} {at} of {}:", name, up.rows.len());
                for row in up.visible() {
                    eprintln!("    {}{}", if row.warning { "!" } else { " " }, row.text);
                }
            }
            total = up.rows.len();
            let up = up.clone();
            assert_eq!(screen.switches[0].on, details, "the switch of the details");
            // the way out is on every position: what is shown here is shown before it
            reader.button(&picture, screen, "Cancel");
            reader.button(&picture, screen, "Confirm");
            let rows = reader.page(&picture, &up);
            // the last window ends at the last row, so it starts higher than a whole
            // window's worth down: what was read already is not read twice
            let again = read.saturating_sub(up.first);
            assert!(
                again <= rows.len(),
                "{name}, {page}: the windows follow one another"
            );
            read = up.first + rows.len();
            shown.rows_mut(details).extend_from_slice(&rows[again..]);
            if !session.scroll(up.shown as i64) {
                break;
            }
        }
        assert_eq!(
            read, total,
            "{name}, {page}: every row of the page was on the screen"
        );
    }
    assert!(
        session.model().in_host_request(),
        "the request is still open"
    );
    shown
}

impl Shown {
    fn rows_mut(&mut self, details: bool) -> &mut Vec<String> {
        if details {
            &mut self.details
        } else {
            &mut self.summary
        }
    }
}

/// The switch of the details, as a tap on the panel takes it: what a tap hits where the
/// switch is drawn is the switch, its caption is drawn next to it, and the click it stands
/// for shows the other page.
fn toggle(session: &mut Session, reader: &Reader) {
    let caption = {
        let screen = session.screen();
        let switch = screen
            .switches
            .iter()
            .find(|s| s.action == "toggle")
            .expect("the switch of the details in the view model");
        let at = (switch.x + switch.w / 2, switch.y + switch.h / 2);
        assert!(
            matches!(hit(screen, at.0, at.1), Some(Tap::Switch(_))),
            "a tap at {at:?} takes the switch"
        );
        let caption = screen
            .labels
            .iter()
            .find(|l| l.text == "Show detailed information")
            .expect("the caption of the switch in the view model");
        (caption.x, caption.y, switch.x - caption.x)
    };
    let picture = panel(session);
    let read = reader
        .line(
            &picture,
            caption.0 as i32,
            caption.1 as i32,
            (caption.2 / reader.advance as i64) as usize,
            reader.background,
        )
        .unwrap_or_else(|refused| panic!("the caption of the switch: {refused}"));
    assert_eq!(
        read, "Show detailed information",
        "the caption as it is drawn"
    );
    let answers = send(
        session,
        &serde_json::json!({ "cmd": "click", "text": "toggle" }),
    );
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "the switch answers nothing to the host: {answers:?}"
    );
    assert!(
        session.model().in_host_request(),
        "the request is still open"
    );
}

/// What the title of the screen says, read from the pixels: every row of the box the view
/// model gives the title (a title that grew has a taller one).
fn title_of(session: &Session) -> String {
    let title = session
        .screen()
        .labels
        .iter()
        .find(|l| l.size == 28 && l.y == 20)
        .expect("the title in the view model");
    let reader = Reader::new(title.size as i32);
    let picture = panel(session);
    // the title is centred: each of its lines stands where its width puts it
    ((title.y as i32)..(title.y + title.h) as i32 - reader.size)
        .step_by(reader.pitch as usize)
        .map(|top| {
            reader.line_at_ink(
                &picture,
                top,
                title.x as i32,
                (title.x + title.w) as i32,
                reader.background,
            )
        })
        .filter(|line| !line.is_empty())
        .collect::<Vec<_>>()
        .join("\n")
}

/// `wanted` is in `text` (a line the page cut in two is one line again).
fn read(text: &str, wanted: &str) {
    assert!(
        text.contains(wanted),
        "not drawn: {wanted:?}\n--- drawn ---\n{text}"
    );
}

/// The address of `output` is in `text`, whatever its groups.
fn address_is(text: &str, output: &TxOut) {
    let compact = text.replace(' ', "");
    assert!(
        compact.contains(&address(output)),
        "the address of the output is not drawn: {}\n--- drawn ---\n{text}",
        address(output)
    );
}

/// The address of `output` is in none of `text`.
fn address_is_not(text: &str, output: &TxOut) {
    assert!(
        !text.replace(' ', "").contains(&address(output)),
        "the address of the output is drawn: {}\n--- drawn ---\n{text}",
        address(output)
    );
}

/// The reader for the font the pages are drawn in: the body of the theme.
fn reader() -> Reader {
    let spec = Spec::load();
    let font = spec.theme["styles"]["body"]["font"]
        .as_str()
        .unwrap_or("roboto_22");
    Reader::new(spec.theme["fonts"][font]["px"].as_i64().unwrap_or(22) as i32)
}

/// The transaction with more outputs than one screen holds: seven payments and the change of
/// the wallet for its eighth, the input of the default wallet; version 1, a locktime, RBF.
fn seven_payments(wallet: &RealCrypto) -> (Tx, Vec<TxOut>, Spend, Spend) {
    let input = mine(wallet, &DEFAULT, 0, 0, 100_000_000);
    let mut outputs: Vec<TxOut> = (0..7)
        .map(|at| pay(10_000_000 + at, 0x11 + at as u8))
        .collect();
    // the change of the wallet: its second branch, the derivation on the output
    let change = mine(wallet, &DEFAULT, 1, 5, 29_000_000);
    outputs.push(to(&change));
    let mut tx = Tx::new(vec![input.clone()], outputs.clone());
    tx.belongs.push((7, change.clone()));
    tx.version = 1;
    tx.locktime = 800_000;
    tx.inputs[0].1 = Some(0xFFFFFFFD);
    (tx, outputs, input, change)
}

/// Every output and destination, the amounts, the fee, what is change and what is not, the
/// inputs, the locktime and the version: read from the pixels, over the scroll positions,
/// for a transaction with more outputs than one screen holds.
#[test]
fn a_transaction_with_more_outputs_than_a_screen_holds_is_read_to_its_last_line() {
    let reader = reader();
    let wallet = wallet();
    let (tx, outputs, input, change) = seven_payments(&wallet);
    let mut session = device(&[]);
    let shown = show(&mut session, &tx, "01-more-outputs-than-a-screen", &reader);

    let (summary, details) = (shown.text(false), shown.text(true));
    assert!(shown.pictures.len() >= 4, "screens: {:?}", shown.pictures);
    for (at, output) in outputs[..7].iter().enumerate() {
        read(&summary, &format!("{} to", coins(output.value.to_sat())));
        address_is(&summary, output);
        read(&details, &format!("{at}: {}", coins(output.value.to_sat())));
        address_is(&details, output);
    }
    read(&summary, &format!("Fee: {} satoshi", tx.fee()));
    read(&details, &format!("Fee: {} satoshi", tx.fee()));
    // the change is on the page of the details only, and says that it is change
    read(&details, &format!("7: {}", coins(change.sat)));
    read(&details, "Default change #5");
    address_is(&details, &outputs[7]);
    address_is_not(&summary, &outputs[7]);
    read(&details, "1 INPUT");
    read(&details, &format!("0: {} from Default", coins(input.sat)));
    read(&details, "Seq: 0xFFFFFFFD (RBF enabled)");
    read(&details, "8 OUTPUTS");
    read(&details, "Transaction Version: 1");
    read(&details, "Locktime: 800000 (Block Height)");
    // nothing is wrong with this transaction
    assert!(!summary.contains("WARNING!"), "{summary}");
    assert!(!details.contains("WARNING!"), "{details}");
    let title = title_of(&session);
    assert_eq!(
        title,
        format!("Inputs:\n{}\nfrom \"Default\"", coins(input.sat))
    );
}

/// The `slide` command of the console is a finger: on a request of the host, the page moves
/// the same rows as under a finger on the panel, and the panel shows the same pixels; the
/// command answers the screen and how far the window moved, asks the host for nothing and
/// confirms nothing; at an end of the page it is refused, and the panel does not change.
#[test]
fn the_slide_command_moves_the_page_as_a_finger_does_and_confirms_nothing() {
    let reader = reader();
    let (tx, _, input, ..) = seven_payments(&wallet());
    let mut tool = device(&[]);
    let mut hand = device(&[]);
    assert!(ask(&mut tool, &tx).iter().all(|a| a["event"] != "host"));
    assert!(ask(&mut hand, &tx).iter().all(|a| a["event"] != "host"));
    assert_eq!(
        page_up(&tool).rows.len(),
        29,
        "a review longer than a screen holds"
    );
    let (mut pointer, mut slide) = (Pointer::new(8), Slide::new());
    let (x, row) = (240, page_up(&hand).line_h as i32);

    /// The console makes a finger slide `rows` rows on the page.
    fn by_command(tool: &mut Session, rows: i64) -> Vec<serde_json::Value> {
        let said = send(tool, &serde_json::json!({ "cmd": "slide", "rows": rows }));
        assert!(
            said.iter().all(|a| a["event"] != "host"),
            "a slide asks the host for nothing: {said:?}"
        );
        assert!(tool.model().in_host_request(), "the request is still open");
        assert_eq!(tool.model().confirmation(), None, "nothing was confirmed");
        said
    }

    /// A finger on the panel slides `slides` times two rows down the page.
    fn by_finger(
        hand: &mut Session,
        pointer: &mut Pointer,
        slide: &mut Slide,
        x: i32,
        row: i32,
        slides: usize,
    ) {
        for _ in 0..slides {
            let was = page_up(hand).first;
            finger(hand, pointer, slide, Some((x, 400)));
            finger(hand, pointer, slide, Some((x, 400 - row * 2)));
            finger(hand, pointer, slide, None);
            assert_eq!(page_up(hand).first, was + 2, "a finger: two rows a slide");
        }
    }
    // a row at a time to the end of the page: the tool and the hand show the same panel
    let last = page_up(&tool).last();
    for first in 1..=last {
        let said = by_command(&mut tool, 1);
        assert_eq!(
            said.len(),
            2,
            "the screen, then the acknowledgement: {said:?}"
        );
        assert_eq!(
            (
                said[0]["event"].clone(),
                said[0]["seq"].clone(),
                said[1]["moved"].clone()
            ),
            (
                serde_json::json!("screen"),
                said[1]["seq"].clone(),
                serde_json::json!(1)
            )
        );
        assert!(
            tool.take_screen().is_some(),
            "the panel is given the screen again"
        );
        if first % 2 == 0 {
            by_finger(&mut hand, &mut pointer, &mut slide, x, row, 1);
            assert_eq!(
                page_up(&hand).first,
                first,
                "the finger is where the command is"
            );
            assert_eq!(
                panel(&tool).pixels,
                panel(&hand).pixels,
                "the same pixels at row {first}"
            );
        }
        let up = page_up(&tool);
        let shown = reader.page(&panel(&tool), &up);
        assert_eq!(
            shown.first().map(String::as_str),
            up.rows.get(first).map(|row| row.text.as_str())
        );
        assert_eq!(
            shown.last().map(String::as_str),
            up.rows
                .get(first + up.shown - 1)
                .map(|row| row.text.as_str())
        );
    }
    // the hand is a row behind where the loop left it: a row more brings it to the end too
    if page_up(&hand).first < last {
        finger(&mut hand, &mut pointer, &mut slide, Some((x, 400)));
        finger(&mut hand, &mut pointer, &mut slide, Some((x, 400 - row)));
        finger(&mut hand, &mut pointer, &mut slide, None);
        assert_eq!(page_up(&hand).first, last);
    }
    let hand_at_end = panel(&hand).pixels;
    // at the end: the command is refused, the sequence stays, the panel does not change
    let (seq, before) = (tool.seq(), panel(&tool).pixels);
    assert_eq!(
        before, hand_at_end,
        "the tool and the hand show the same last screen"
    );
    let said = by_command(&mut tool, 1);
    assert_eq!(said.len(), 1, "{said:?}");
    assert_eq!(
        (said[0]["ok"].clone(), said[0]["error"].clone()),
        (
            serde_json::json!(false),
            serde_json::json!("the page is at that end")
        )
    );
    assert_eq!(
        (tool.seq(), panel(&tool).pixels),
        (seq, before.clone()),
        "nothing changed"
    );
    // nor does a finger move the page past its end
    finger(&mut hand, &mut pointer, &mut slide, Some((x, 400)));
    finger(
        &mut hand,
        &mut pointer,
        &mut slide,
        Some((x, 400 - row * 2)),
    );
    finger(&mut hand, &mut pointer, &mut slide, None);
    assert_eq!(
        page_up(&hand).first,
        last,
        "nor does a finger move the page past its end"
    );
    assert_eq!(
        panel(&hand).pixels,
        before,
        "the same pixels at the end of the page"
    );
    // the way back: three rows
    by_command(&mut tool, -3);
    assert_eq!(page_up(&tool).first, last - 3);
    finger(&mut hand, &mut pointer, &mut slide, Some((x, 300)));
    finger(
        &mut hand,
        &mut pointer,
        &mut slide,
        Some((x, 300 + row * 3)),
    );
    finger(&mut hand, &mut pointer, &mut slide, None);
    assert_eq!(page_up(&hand).first, last - 3, "a finger: three rows back");
    assert_eq!(
        panel(&tool).pixels,
        panel(&hand).pixels,
        "the same pixels on the way back"
    );
    assert_eq!(tool.screen().template, "transaction");
    assert!(
        tool.model().in_host_request(),
        "nothing was confirmed by a slide"
    );
    // a click works after the slides: Confirm signs, and the host has its signature
    let said = send(
        &mut tool,
        &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
    );
    let signed = said
        .iter()
        .find(|l| l["event"] == "host")
        .expect("the host is answered");
    let result = signed["result"].as_str().unwrap_or_default();
    let answered = psbt::decode_base64(result).expect("the answer is a PSBT");
    let signature = answered.inputs[0].partial_sigs[&input.key];
    assert!(
        psbt::verify_signature(&answered, 0, &input.key, &der(&signature)).expect("verifiable"),
        "the signature of the device over the transaction: {result}"
    );
    assert!(answered.inputs[0].non_witness_utxo.is_none());
    assert!(answered.inputs[0].bip32_derivation.is_empty());
}

/// The page that is up on the screen of the session.
fn page_up(session: &Session) -> PageVm {
    let [up] = session.screen().pages.as_slice() else {
        panic!("one page is up: {}", session.screen().pages.len())
    };
    up.clone()
}

/// The panel tells the touch controller that the finger is at (`x`, `y`), or that it left
/// (`None`): one reading, as the loop of the firmware hands it to the device. What the tap
/// of the reading made the device say is returned.
fn finger(
    session: &mut Session,
    pointer: &mut Pointer,
    slide: &mut Slide,
    at: Option<(i32, i32)>,
) -> Vec<serde_json::Value> {
    let reading = at.map(|(x, y)| Sample { x, y });
    let mut out = Vec::new();
    session.touch(pointer, slide, reading, &mut out);
    out.iter()
        .map(|l| serde_json::from_str(l).expect("one JSON value per line"))
        .collect()
}

/// A finger slides on the panel: the page follows it, a row of the page for a row of its
/// way, to its last row and never past it, and the way back starts at once; what is on the
/// screen is read from the pixels at every step. A finger that slid taps nothing: a slide
/// that begins on Confirm confirms nothing, and the hold that follows confirms.
#[test]
fn a_slide_on_the_panel_scrolls_the_review_and_confirms_nothing() {
    let reader = reader();
    let (tx, _, input, ..) = seven_payments(&wallet());
    // the clock of the device is the test's: under a request a press counts once the screen
    // had time to be seen
    let now = Arc::new(AtomicU64::new(0));
    let mut session = device_with(&[], Box::new(Set(now.clone())));
    let answers = ask(&mut session, &tx);
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "{answers:?}"
    );
    assert!(
        session.take_screen().is_some(),
        "the first screen of the review"
    );
    let (mut pointer, mut slide) = (Pointer::new(8), Slide::new());
    let up = page_up(&session);
    assert_eq!(
        (up.first, up.shown, up.rows.len()),
        (0, 22, 29),
        "the page from its top"
    );
    let row = up.line_h as usize;
    // the finger comes down in the page and goes up half a row at a time: every second
    // reading is a row down the page, and the panel shows the rows of that window
    assert!(finger(&mut session, &mut pointer, &mut slide, Some((240, 400))).is_empty());
    for step in 1..=6 {
        let said = finger(
            &mut session,
            &mut pointer,
            &mut slide,
            Some((240, 400 - (row * step / 2) as i32)),
        );
        assert!(said.is_empty(), "a slide says nothing: {said:?}");
        let up = page_up(&session);
        assert_eq!(up.first, step / 2, "a row of the page for a row of the way");
        assert_eq!(
            session.take_screen().is_some(),
            step.is_multiple_of(2),
            "the panel shows the page again when a row went by"
        );
        let picture = panel(&session);
        let shown = reader.page(&picture, &up);
        assert_eq!(
            shown[0], up.rows[up.first].text,
            "the first row on the screen"
        );
        reader.button(&picture, session.screen(), "Cancel");
        reader.button(&picture, session.screen(), "Confirm");
    }
    // far past the end: the last row of the page is the last on the screen, and it stays so
    for _ in 0..40 {
        finger(&mut session, &mut pointer, &mut slide, None);
        finger(&mut session, &mut pointer, &mut slide, Some((240, 400)));
        finger(&mut session, &mut pointer, &mut slide, Some((240, 100)));
    }
    let up = page_up(&session);
    assert_eq!(
        up.first + up.shown,
        up.rows.len(),
        "never past the last row: {}",
        up.first
    );
    assert_eq!(
        reader.page(&panel(&session), &up).last(),
        up.rows.last().map(|row| &row.text)
    );
    // the page is at its end: the way back starts at once, one row
    finger(&mut session, &mut pointer, &mut slide, None);
    finger(&mut session, &mut pointer, &mut slide, Some((240, 300)));
    finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((240, 300 + row as i32)),
    );
    assert_eq!(page_up(&session).first, up.first - 1);
    // a push of less than a row past an end moves nothing and is forgotten: the way back
    // starts at once there too, a row of the page for a row of the way, not a row and a half
    finger(&mut session, &mut pointer, &mut slide, None);
    finger(&mut session, &mut pointer, &mut slide, Some((240, 300)));
    finger(&mut session, &mut pointer, &mut slide, Some((240, 100)));
    assert_eq!(
        page_up(&session).first,
        up.first,
        "the end of the page again"
    );
    finger(&mut session, &mut pointer, &mut slide, Some((240, 88)));
    assert_eq!(
        page_up(&session).first,
        up.first,
        "past the end nothing moves"
    );
    finger(&mut session, &mut pointer, &mut slide, Some((240, 100)));
    assert_eq!(
        page_up(&session).first,
        up.first,
        "half a row of the way back is no row"
    );
    finger(&mut session, &mut pointer, &mut slide, Some((240, 112)));
    assert_eq!(
        page_up(&session).first,
        up.first - 1,
        "and a row of it is one"
    );
    // the same at the top of the page
    finger(&mut session, &mut pointer, &mut slide, None);
    finger(&mut session, &mut pointer, &mut slide, Some((240, 100)));
    finger(&mut session, &mut pointer, &mut slide, Some((240, 500)));
    assert_eq!(page_up(&session).first, 0, "the top of the page");
    finger(&mut session, &mut pointer, &mut slide, Some((240, 512)));
    assert_eq!(page_up(&session).first, 0, "past the top nothing moves");
    finger(&mut session, &mut pointer, &mut slide, Some((240, 500)));
    assert_eq!(
        page_up(&session).first,
        0,
        "half a row of the way back is no row"
    );
    finger(&mut session, &mut pointer, &mut slide, Some((240, 488)));
    assert_eq!(page_up(&session).first, 1, "and a row of it is one");
    // a finger that goes sideways does not move the page
    finger(&mut session, &mut pointer, &mut slide, None);
    finger(&mut session, &mut pointer, &mut slide, Some((100, 300)));
    let before = page_up(&session).first;
    finger(&mut session, &mut pointer, &mut slide, Some((400, 300)));
    assert_eq!(page_up(&session).first, before);
    // a slide that begins on Confirm is no confirmation, not even where the finger moves
    // less than a row and leaves over the button: the request is still open, and the
    // device said nothing
    finger(&mut session, &mut pointer, &mut slide, None);
    let confirm = session
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Confirm")
        .expect("the Confirm button");
    let (x, y) = (confirm.x + confirm.w / 2, confirm.y + confirm.h / 2);
    assert!(finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32))
    )
    .is_empty());
    let said = finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32 - 10)),
    );
    assert!(
        said.is_empty(),
        "a finger that moved taps nothing: {said:?}"
    );
    let said = finger(&mut session, &mut pointer, &mut slide, None);
    assert!(
        said.is_empty(),
        "and taps nothing where it leaves over the button: {said:?}"
    );
    // nor one that goes on from the button
    assert!(finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32))
    )
    .is_empty());
    let said = finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32 - 60)),
    );
    assert!(said.is_empty(), "a slide says nothing: {said:?}");
    let said = finger(&mut session, &mut pointer, &mut slide, None);
    assert!(said.is_empty(), "a finger that slid taps nothing: {said:?}");
    assert_eq!(session.screen().template, "transaction");
    assert!(session.model().in_host_request(), "nothing was confirmed");
    assert_eq!(session.model().confirmation(), None);
    // the press on Confirm after the slides, once the screen had time to be seen, is made by
    // holding it (#535): the finger comes down, the count passes with it still there, and the
    // host has its signature. The answer has the maps the legacy answers with
    // (`psbt::strip_for_response`): the signature and the witness utxo, neither the
    // non-witness utxo nor the derivation of the request, so a shorter text than the request:
    // the signature is read in the PSBT, not guessed from its length
    now.fetch_add(400_000_000, Ordering::SeqCst);
    let said = finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32)),
    );
    assert!(said.is_empty(), "a finger that comes down says nothing");
    now.fetch_add(1_000_000_000, Ordering::SeqCst);
    let said = finger(
        &mut session,
        &mut pointer,
        &mut slide,
        Some((x as i32, y as i32)),
    );
    let signed = said
        .iter()
        .find(|l| l["event"] == "host")
        .expect("the host is answered");
    let result = signed["result"].as_str().unwrap_or_default();
    let answered = psbt::decode_base64(result).expect("the answer is a PSBT");
    let signature = answered.inputs[0].partial_sigs[&input.key];
    assert!(
        psbt::verify_signature(&answered, 0, &input.key, &der(&signature)).expect("verifiable"),
        "the signature of the device over the transaction: {result}"
    );
    assert!(answered.inputs[0].non_witness_utxo.is_none());
    assert!(answered.inputs[0].bip32_derivation.is_empty());
    let said = finger(&mut session, &mut pointer, &mut slide, None);
    assert!(said.is_empty(), "the lift after the press says nothing");
}

/// Inputs of two wallets of the device: the title names both, and both pages warn.
#[test]
fn inputs_of_two_wallets_of_the_device_are_named_and_warned_about() {
    let reader = reader();
    let mut session = with_legacy();
    let wallet = wallet();
    // an address of the `Default` wallet on its change branch: not change while two wallets
    // spend, so a payment on the first page, named as the wallet's own
    let own = mine(&wallet, &DEFAULT, 1, 1, 10_000);
    let (default, legacy) = (
        mine(&wallet, &DEFAULT, 0, 0, 100_000),
        mine(&wallet, &LEGACY, 0, 0, 50_000),
    );
    let mut tx = Tx::new(
        vec![default.clone(), legacy.clone()],
        vec![pay(120_000, 0x21), to(&own), pay(19_000, 0x22)],
    );
    tx.belongs.push((1, own.clone()));
    tx.locktime = 600_000_000;
    tx.inputs[0].1 = Some(0xFFFFFFFE);
    let shown = show(&mut session, &tx, "02-two-wallets-mixed", &reader);
    let (summary, details) = (shown.text(false), shown.text(true));
    for text in [&summary, &details] {
        read(text, "WARNING!");
        read(text, "Mixed inputs from different wallets!");
    }
    read(&details, &format!("0: {} from Default", coins(default.sat)));
    read(&details, &format!("1: {} from Legacy", coins(legacy.sat)));
    read(&details, &format!("Fee: {} satoshi", tx.fee()));
    read(&details, "Seq: 0xFFFFFFFE (RBF \"disabled\")");
    read(&details, "Locktime: 600000000 (Timestamp)");
    address_is(&summary, &tx.outputs[0]);
    address_is(&summary, &tx.outputs[1]);
    read(&summary, "This wallet (Default) branch 1 #1");
    address_is(&summary, &tx.outputs[2]);
    assert_eq!(
        title_of(&session),
        format!(
            "Inputs:\n{}\nfrom \"Default\"\n{}\nfrom \"Legacy\"",
            coins(default.sat),
            coins(legacy.sat)
        )
    );
}

/// An input of no wallet of the device: the legacy asks about it first, with the reason on
/// the screen; then it is named on the page of the details, and warned about.
#[test]
fn an_input_of_no_wallet_is_asked_about_named_and_warned_about() {
    let reader = reader();
    let wallet = wallet();
    let default = mine(&wallet, &DEFAULT, 0, 0, 100_000);
    let other = theirs(9, 50_000);
    let tx = Tx::new(
        vec![default.clone(), other.clone()],
        vec![pay(140_000, 0x31)],
    );
    let mut session = device(&[]);
    let line = serde_json::json!({ "cmd": "host", "request": format!("sign {}", tx.psbt()) });
    let mut answers = send(&mut session, &line);
    // the legacy asks first (manager.py:389): the question and its reason are read
    assert_eq!(session.screen().template, "prompt");
    let picture = panel(&session);
    save(&picture, "03-input-of-no-wallet-prompt");
    let screen = session.screen();
    // the message of the prompt, a line of the font under the other, from under the title
    // to over the buttons
    let rows: Vec<String> = (60..700 - reader.size)
        .step_by(reader.pitch as usize)
        .map(|top| reader.line_at_ink(&picture, top, 20, 460, reader.background))
        .collect();
    let prompt = rows.join(" ");
    read(&prompt, "Unknown wallet in inputs!");
    read(
        &prompt,
        "The source wallet for some inputs is unknown! This means we can't verify change address.",
    );
    read(
        &prompt,
        "You can cancel this transaction and import the wallet by scanning it's descriptor.",
    );
    read(&prompt, "Proceed to the transaction confirmation?");
    reader.button(&picture, screen, "Cancel");
    reader.button(&picture, screen, "Confirm");
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "{answers:?}"
    );
    answers.extend(send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
    ));
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "{answers:?}"
    );
    assert_eq!(session.screen().template, "transaction");
    let shown = read_review(&mut session, "03-input-of-no-wallet", &reader);
    let (summary, details) = (shown.text(false), shown.text(true));
    for text in [&summary, &details] {
        read(text, "WARNING!");
        read(text, "Mixed inputs from different wallets!");
    }
    read(&details, &format!("0: {} from Default", coins(default.sat)));
    read(
        &details,
        &format!("1: {} from Unknown wallet", coins(other.sat)),
    );
    address_is(&summary, &tx.outputs[0]);
    read(&summary, &format!("Fee: {} satoshi", tx.fee()));
}

/// Two inputs of no wallet of the device: the warning the legacy has for them.
#[test]
fn unknown_inputs_are_warned_about_as_the_legacy_warns() {
    let reader = reader();
    let tx = Tx::new(
        vec![theirs(1, 30_000), theirs(2, 20_000)],
        vec![pay(45_000, 0x41)],
    );
    let mut session = device(&[]);
    let shown = show(&mut session, &tx, "04-two-unknown-inputs", &reader);
    for details in [false, true] {
        let text = shown.text(details);
        read(&text, "WARNING!");
        read(
            &text,
            "Multiple unknown inputs may be from different wallets!",
        );
    }
    read(&shown.text(true), "0: 0.00030000 tBTC from Unknown wallet");
    read(&shown.text(true), "1: 0.00020000 tBTC from Unknown wallet");
    address_is(&shown.text(false), &tx.outputs[0]);
    assert!(
        title_of(&session).contains("from \"Unknown wallet\""),
        "{}",
        title_of(&session)
    );
}

/// The confirmation answers the host only when it is confirmed, and a cancellation is an
/// answer that signs nothing.
#[test]
fn the_confirmation_answers_the_host_only_after_confirm() {
    let reader = reader();
    let wallet = wallet();
    let input = mine(&wallet, &DEFAULT, 0, 0, 100_000);
    let tx = Tx::new(vec![input.clone()], vec![pay(90_000, 0x51)]);
    // cancelled after the review was read
    let mut session = device(&[]);
    show(&mut session, &tx, "05-cancelled", &reader);
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Cancel" }),
    );
    let answered: Vec<&serde_json::Value> =
        answers.iter().filter(|a| a["event"] == "host").collect();
    assert_eq!(answered.len(), 1, "{answers:?}");
    assert_eq!(answered[0]["result"], "error: User cancelled");
    assert!(!session.model().in_host_request());

    // confirmed after the review was read, from the last position of the second page
    let mut session = device(&[]);
    show(&mut session, &tx, "06-confirmed", &reader);
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
    );
    let answered: Vec<&serde_json::Value> =
        answers.iter().filter(|a| a["event"] == "host").collect();
    assert_eq!(answered.len(), 1, "{answers:?}");
    let signed = answered[0]["result"].as_str().expect("the PSBT");
    assert!(signed.starts_with("cHNi"), "a PSBT: {signed}");
    // the answer has the maps the legacy answers with (`psbt::strip_for_response`): the
    // signature is read in the PSBT, not guessed from a length over the request's
    let answered = psbt::decode_base64(signed).expect("the answer is a PSBT");
    let signature = answered.inputs[0].partial_sigs[&input.key];
    assert!(
        psbt::verify_signature(&answered, 0, &input.key, &der(&signature)).expect("verifiable"),
        "a signature was added: {signed}"
    );
    assert!(!session.model().in_host_request());
}

/// A transaction the camera brought is reviewed and signed as one over USB (#294; the `qr`
/// line of the console, `Session::scan`): its code is read in the three forms, in the frames
/// the encoders of the port make; the way to the confirmation is the way of `sign` over USB,
/// screen for screen; and the code of the answer is the transaction the wallet signed, with
/// a signature that verifies over what was read from the code.
#[test]
fn a_transaction_read_from_a_code_is_reviewed_and_signed_as_one_read_over_usb() {
    /// The screens on the way, as the console hears of them: what they say, without the
    /// number of the line and without whether each came as a popup (a request of USB is a
    /// popup, the camera's is not).
    fn said(answers: &[serde_json::Value]) -> Vec<serde_json::Value> {
        answers
            .iter()
            .filter(|line| line["event"] == "screen")
            .map(|line| {
                serde_json::json!({
                    "screen": line["screen"],
                    "template": line["template"],
                    "title": line["title"],
                    "note": line["note"],
                    "message": line["message"],
                    "labels": line["labels"],
                    "buttons": line["buttons"],
                })
            })
            .collect()
    }
    /// The prompts the legacy asks before the confirmation, answered on the way (`ask`).
    fn through_the_prompts(session: &mut Session) -> Vec<serde_json::Value> {
        let mut answers = Vec::new();
        for _ in 0..3 {
            if session.screen().template != "prompt" {
                break;
            }
            answers.extend(send(
                session,
                &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
            ));
        }
        assert_eq!(
            session.screen().template,
            "transaction",
            "at the confirmation: {answers:?}"
        );
        answers
    }

    let wallet = wallet();
    let input = mine(&wallet, &DEFAULT, 0, 0, 100_000);
    let change = mine(&wallet, &DEFAULT, 1, 0, 60_000);
    let mut tx = Tx::new(vec![input.clone()], vec![pay(30_000, 0x61), to(&change)]);
    tx.belongs = vec![(1, change.clone())];
    let read = psbt::decode_base64(&tx.psbt()).expect("the PSBT a host sends");

    // over USB: the way to the confirmation
    let mut usb = device(&[]);
    let over_usb = said(&ask(&mut usb, &tx));
    assert!(
        !over_usb.is_empty(),
        "over USB the request shows its screens"
    );

    for form in [QrFormat::Text, QrFormat::LegacyBcur, QrFormat::CryptoPsbt] {
        let now = Arc::new(AtomicU64::new(0));
        let mut session = device_with(&[], Box::new(Set(now.clone())));
        send(
            &mut session,
            &serde_json::json!({ "cmd": "click", "text": "Scan QR code" }),
        );
        assert_eq!(session.model().state, "qr.scan", "{form:?}");

        // the frames of the code as the encoder of the form makes them (`FRAME_SIZE`,
        // src/gui/components/qrcode.py:27), one at a time, until the code is read whole
        let qr = PsbtQr::new(form, &read.serialize(), 300).expect("a code of the PSBT");
        let mut heard = Vec::new();
        let mut at = 0;
        while session.model().state == "qr.scan" {
            assert!(at < 400, "{form:?}: the code is never whole");
            heard.extend(send(
                &mut session,
                &serde_json::json!({ "cmd": "qr", "frame": qr.part_at(at) }),
            ));
            at += 1;
        }
        heard.extend(through_the_prompts(&mut session));

        // the review is the one `sign` opens over USB: the screens of the scan are not
        // among them
        let reviewed: Vec<serde_json::Value> = said(&heard)
            .into_iter()
            .filter(|screen| screen["template"] != "progress")
            .collect();
        assert_eq!(reviewed, over_usb, "{form:?}");

        // confirmed: the alert of the code, and nothing said to a host over the console
        let answered = send(
            &mut session,
            &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
        );
        heard.extend(answered.iter().cloned());
        assert_eq!(
            session.model().state,
            "alert.tx_signed",
            "{form:?}: {answered:?}"
        );
        assert!(
            session.model().has_signed_psbt(),
            "{form:?}: no code is held"
        );
        assert!(
            heard.iter().all(|line| line["event"] != "host"),
            "{form:?}: the camera's answer is the code alone"
        );

        // the code of the answer, a tick of its clock at a time, read back by the decoder
        let opened = now.load(Ordering::SeqCst);
        let mut decoder = PsbtQrDecoder::new();
        let mut tick = 0_u64;
        let (signed, shown_in) = loop {
            now.store(
                opened + tick * DEFAULT_RATE_MS * 1_000_000,
                Ordering::SeqCst,
            );
            let frame = session
                .model()
                .signed_psbt_frame()
                .expect("the alert shows a code")
                .text;
            if let Some(bytes) = decoder
                .receive(&frame)
                .expect("a frame of the code of the answer")
            {
                break (
                    Psbt::deserialize(&bytes).expect("the code says a PSBT"),
                    decoder.format().expect("the form of the code"),
                );
            }
            tick += 1;
            assert!(
                tick < 200,
                "{form:?}: the code of the answer is never whole"
            );
        };
        assert_eq!(
            shown_in, form,
            "{form:?}: the answer is a code in the form that came in"
        );
        // what was signed is what was read, and the signature verifies over it
        assert_eq!(signed.unsigned_tx, read.unsigned_tx, "{form:?}");
        let signature = signed.inputs[0].partial_sigs[&input.key].clone();
        assert!(
            psbt::verify_signature(&signed, 0, &input.key, &der(&signature)).expect("verifiable"),
            "{form:?}: the signature does not verify over the transaction read from the code"
        );
    }
}

/// The confirmation is bound to the transaction that was reviewed. The review of one
/// transaction is on the panel, read from its pixels; the host asks for another transaction
/// while this one waits, and the device stays with the one it shows; Confirm signs that
/// one: what the host gets back holds the outputs the panel showed. And a transaction the
/// user backed out of is signed by nothing that follows.
#[test]
fn a_confirmation_is_bound_to_the_transaction_that_was_reviewed() {
    let reader = reader();
    let wallet = wallet();
    let (tx, outputs, input, ..) = seven_payments(&wallet);
    let reviewed = psbt::decode_base64(&tx.psbt()).expect("the PSBT that was reviewed");
    // another transaction of the same wallet: one other payment, and no change of the wallet
    let other = Tx::new(
        vec![mine(&wallet, &DEFAULT, 0, 1, 100_000)],
        vec![pay(1_000, 0x33)],
    );
    let mut session = device(&[]);
    let answers = ask(&mut session, &tx);
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "{answers:?}"
    );
    assert!(
        session.take_screen().is_some(),
        "the first screen of the review"
    );
    assert_eq!(
        session.model().confirmation(),
        None,
        "nothing is confirmed yet"
    );
    let (up, title) = (page_up(&session), title_of(&session));
    let rows = reader.page(&panel(&session), &up);
    assert_eq!(rows[0], format!("{} to", coins(10_000_000)), "{rows:?}");
    // the host asks for another transaction while this one waits: the device refuses the
    // request, and the panel keeps the transaction it shows
    let said = send(
        &mut session,
        &serde_json::json!({ "cmd": "host", "request": format!("sign {}", other.psbt()) }),
    );
    assert!(
        said.iter().any(|l| l["event"] == "ack" && l["ok"] == false),
        "{said:?}"
    );
    assert!(said.iter().all(|l| l["event"] != "host"), "{said:?}");
    assert!(
        session.take_screen().is_none(),
        "the panel is given no other screen"
    );
    assert_eq!(page_up(&session), up);
    assert_eq!(
        reader.page(&panel(&session), &page_up(&session)),
        rows,
        "the same rows, from the pixels"
    );
    assert_eq!(title_of(&session), title);
    // Confirm signs the transaction that was on the panel: the answer holds its outputs
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
    );
    let answered: Vec<&serde_json::Value> =
        answers.iter().filter(|a| a["event"] == "host").collect();
    assert_eq!(answered.len(), 1, "{answers:?}");
    let signed =
        psbt::decode_base64(answered[0]["result"].as_str().expect("the PSBT")).expect("a PSBT");
    assert_eq!(signed.unsigned_tx.output.len(), outputs.len());
    for (signed, output) in signed.unsigned_tx.output.iter().zip(&outputs) {
        assert_eq!(
            (signed.value, &signed.script_pubkey),
            (output.value, &output.script_pubkey)
        );
    }
    // and the signature is for that transaction: the key of its input verifies it over the
    // transaction of the answer, which is the one the panel showed, input for input
    assert_eq!(signed.inputs.len(), 1);
    assert_eq!(
        signed.unsigned_tx.input[0].previous_output,
        reviewed.unsigned_tx.input[0].previous_output
    );
    assert_eq!(
        (signed.unsigned_tx.version, signed.unsigned_tx.lock_time),
        (reviewed.unsigned_tx.version, reviewed.unsigned_tx.lock_time)
    );
    let signature = signed.inputs[0].partial_sigs[&input.key];
    assert!(
        psbt::verify_signature(&signed, 0, &input.key, &der(&signature)).expect("verifiable"),
        "the signature does not verify over the transaction that was on the panel"
    );
    assert!(!session.model().in_host_request());
    assert_eq!(
        session.model().confirmation(),
        None,
        "the confirmation is spent by the signature"
    );

    // a transaction the user backed out of: the host has its refusal, and nothing that
    // follows on the console is a signature
    let mut session = device(&[]);
    let answers = ask(&mut session, &other);
    assert!(
        answers.iter().all(|answer| answer["event"] != "host"),
        "{answers:?}"
    );
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Cancel" }),
    );
    assert_eq!(
        answers.iter().filter(|a| a["event"] == "host").count(),
        1,
        "{answers:?}"
    );
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "click", "text": "Confirm" }),
    );
    assert!(answers.iter().all(|a| a["event"] != "host"), "{answers:?}");
    assert_eq!(session.model().confirmation(), None);
}

/// What cannot be checked to be change, because an input is no wallet's, is shown as a
/// payment with its destination, and says why.
#[test]
fn an_output_that_may_be_change_is_shown_as_a_payment_and_says_so() {
    let reader = reader();
    let wallet = wallet();
    let change = mine(&wallet, &DEFAULT, 1, 3, 30_000);
    let mut tx = Tx::new(
        vec![mine(&wallet, &DEFAULT, 0, 0, 100_000), theirs(7, 50_000)],
        vec![to(&change), pay(100_000, 0x61)],
    );
    tx.belongs.push((0, change));
    let mut session = device(&[]);
    let shown = show(
        &mut session,
        &tx,
        "07-change-that-cannot-be-checked",
        &reader,
    );
    let summary = shown.text(false);
    read(&summary, "0.00030000 tBTC to");
    address_is(&summary, &tx.outputs[0]);
    read(
        &summary,
        "WARNING! This output goes to your wallet's change address (branch 1, #3), but the transaction contains unknown inputs. It is being treated as a regular wallet output because it cannot be verified as change. Review the destination.",
    );
    read(&summary, "Mixed inputs from different wallets!");
    address_is(&summary, &tx.outputs[1]);
    read(&summary, &format!("Fee: {} satoshi", tx.fee()));
}

/// An output the host says is the change of the wallet, paid somewhere else: the wallet
/// refuses the request before there is anything to confirm (a false change claim is one of
/// the findings that stop a request, `rust/wallet/src/signing.rs`; the legacy shows a
/// warning and lets the user decide, manager.py:555). There is no review of it to read: the
/// host gets the refusal, and the device shows none of the transaction.
#[test]
fn a_false_change_claim_is_refused_before_there_is_a_confirmation() {
    let wallet = wallet();
    let claimed = mine(&wallet, &DEFAULT, 1, 4, 0);
    let mut tx = Tx::new(
        vec![mine(&wallet, &DEFAULT, 0, 0, 100_000)],
        vec![pay(40_000, 0x71), pay(50_000, 0x72)],
    );
    // the derivation names the change branch of the wallet, the script is another address's
    tx.belongs.push((0, claimed));
    let mut session = device(&[]);
    let answers = send(
        &mut session,
        &serde_json::json!({ "cmd": "host", "request": format!("sign {}", tx.psbt()) }),
    );
    let answered: Vec<&serde_json::Value> =
        answers.iter().filter(|a| a["event"] == "host").collect();
    assert_eq!(answered.len(), 1, "{answers:?}");
    assert_eq!(
        answered[0]["result"],
        "error: false-change: output 0: claims a derivation of the wallet, pays another script"
    );
    assert_eq!(
        session.screen().template,
        "menu",
        "no confirmation was shown"
    );
    assert!(
        session.screen().pages.is_empty(),
        "no page of the review is on the screen"
    );
    assert!(!session.model().in_host_request());
}

/// The font the board draws a page with is as wide as the model lays the page out for, size
/// by size: a row the model cut to the page is a row the font draws whole.
#[test]
fn the_font_of_the_board_is_as_wide_as_the_model_lays_out_pages() {
    for size in [12, 16, 22, 28] {
        let font = font_for(size);
        assert_eq!(
            char_px(size as i64),
            i64::from(font.character_size.width + font.character_spacing),
            "size {size}"
        );
    }
}
