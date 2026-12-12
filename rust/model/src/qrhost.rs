//! The camera as a host: the scan screen `qr.scan`, and the code it reads.
//!
//! The legacy shows "Scanning..." while its camera reads (`QRHost.get_data`,
//! src/hosts/qr.py:1060-1066). A code that is whole is written where the apps of the host
//! read a request (`data.txt`, :799), `process_host_request` runs it
//! (src/specter.py:379-387), and what the app answered goes back through the camera's host
//! (`send_data`, src/hosts/qr.py:1071-1100): the alert with the code of it.
//!
//! No camera is read here. A frame comes one at a time as [`super::Action::Scan`], as a
//! camera of the port hands it over (`{"cmd":"scan","frame":..}` on the console of a
//! device), and [`Scanner`] makes the code of them, as the legacy's `process_chunk` does
//! (:880-899): a frame that starts `UR:` is Legacy BC-UR or Crypto-psbt and goes through
//! the reader the workspace has (`PsbtQrDecoder`), a frame whose first word says where it
//! is in a code (`p<m>of<n> `) is a part of Text and goes through the same reader, and
//! any other frame is a code in one frame, read as the text it is.
//!
//! What the legacy does with a frame that belongs to no code being read depends on the
//! form: a part of Text with another count of parts raises `Invalid prefix`, one of
//! Legacy BC-UR with another digest `Checksum mismatch` (`process_normal`, :1030-1032;
//! `process_bcur`, :961-966), and the way ends with the alert of the host and no way back;
//! a frame the fountain decoder cannot use changes nothing (:903). A camera reads wrong,
//! and reads what stands next to the code, so the port refuses the frame and keeps what it
//! read: the scan goes on, the tool that hands the frames over sees on the
//! acknowledgement why a frame was not taken ([`Refused`]), and Cancel is what starts
//! over.
//!
//! The scan reads what is bounded: a frame, the parts a code says it has, and the frames
//! and the bytes of one scan. The legacy has the first alone (`READ_BUFFER_LEN`, :23).

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;

use base64::Engine as _;
use specte_qr_encode::{PsbtQrDecoder, QrFormat};
use zeroize::Zeroizing;

use crate::{Model, Snapshot, Var, sdhost};

/// The screen of a scan (`spec/flows/host.json`, `qr.scan`): "Scanning..." and its Cancel,
/// over the screen the scan opened on.
pub(crate) const SCAN: &str = "qr.scan";

/// The length of one frame. The camera of the legacy reads 4,096 bytes
/// (`READ_BUFFER_LEN`, src/hosts/qr.py:23); a frame here comes on the console of the
/// firmware, which reads a line of 4,096 bytes (`LineReader::<4096>`,
/// `rust/board/device/src/lines.rs`) with the command around it, so a frame is 4,000 at
/// most: what is longer than the line is dropped by the carrier before the model sees it.
pub const MAX_FRAME_BYTES: usize = 4000;

/// The parts a code may say it has. The encoders of the legacy make a part of 300
/// characters (`FRAME_SIZE`, src/gui/components/qrcode.py:27), so 256 parts hold a code
/// of 76,800 characters: a PSBT of 57 kilobytes in base64.
pub const MAX_PARTS: usize = 256;

/// The frames one scan takes, and how many bytes of them. A frame that was taken stays in
/// the fountain of Crypto-psbt until the scan is over (`ur::Decoder` keeps every fragment
/// it was fed), so the frames and the bytes are what bound it; a code of Text or Legacy
/// BC-UR keeps no more than it was fed either. The heap of the board is proved with 4
/// megabytes (`HEAP_PROBE_BYTES`, `rust/board/firmware/src/main.rs`).
pub const MAX_FRAMES: usize = 1024;
pub const MAX_BYTES: usize = 1 << 20;

/// What became of a frame the scan took.
#[derive(Debug, PartialEq, Eq)]
pub enum Read {
    /// A part of the code, and the code is not whole yet.
    Part,
    /// The code is whole: what it says. A PSBT as its bytes; a code of plain text as
    /// the text.
    Whole(Zeroizing<Vec<u8>>),
}

/// A frame the scan did not take. The scan stays as it was.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refused {
    /// The device is not on its scan screen.
    NoScan,
    /// Nothing to read.
    Empty,
    /// Longer than one frame is.
    TooLong(usize),
    /// Not a code the scan reads: read wrong, or a UR of a type it does not read.
    Unreadable,
    /// A frame of another code than the one being read, or of another form, while parts
    /// of a code are held.
    Conflict,
    /// The code says it has more parts than a scan takes.
    TooManyParts(usize),
    /// The scan took all the frames, or all the bytes, it takes.
    Spent,
}

impl Refused {
    /// Why the frame was not taken, as a word a tool reads.
    pub fn kind(&self) -> &'static str {
        match self {
            Refused::NoScan => "no scan",
            Refused::Empty => "empty",
            Refused::TooLong(_) => "too long",
            Refused::Unreadable => "unreadable",
            Refused::Conflict => "conflict",
            Refused::TooManyParts(_) => "too many parts",
            Refused::Spent => "spent",
        }
    }

    /// Why the frame was not taken, as the acknowledgement says it.
    pub fn line(&self) -> String {
        match self {
            Refused::NoScan => String::from("no scan is open: the device is not on its scan screen"),
            Refused::Empty => String::from("an empty frame"),
            Refused::TooLong(len) => format!("a frame of {len} bytes: {MAX_FRAME_BYTES} at most"),
            Refused::Unreadable => String::from("a frame that is not a code the scan reads"),
            Refused::Conflict => String::from(
                "a frame of another code, or of another form, while parts of a code are read",
            ),
            Refused::TooManyParts(total) => format!("a code of {total} parts: {MAX_PARTS} at most"),
            Refused::Spent => format!(
                "the scan took {MAX_FRAMES} frames or {MAX_BYTES} bytes: Cancel starts it over"
            ),
        }
    }
}

/// One scan, from the moment the scan screen is shown to the moment the device leaves it.
pub struct Scanner {
    decoder: PsbtQrDecoder,
    format: QrFormat,
    frames: usize,
    fed: usize,
}

impl Default for Scanner {
    fn default() -> Self {
        Self::new()
    }
}

fn format_of(frame: &str) -> QrFormat {
    let bytes = frame.as_bytes();
    if bytes.len() >= 15 && bytes[..15].eq_ignore_ascii_case(b"UR:CRYPTO-PSBT/") {
        QrFormat::CryptoPsbt
    } else if bytes.len() >= 9 && bytes[..9].eq_ignore_ascii_case(b"UR:BYTES/") {
        QrFormat::LegacyBcur
    } else {
        QrFormat::Text
    }
}

/// Whether a frame starts as the codes of the UR start (`UR:BYTES/`, `UR:CRYPTO-PSBT/`),
/// whatever the case, as the legacy's `process_chunk` tells them (:889-897).
fn is_ur(frame: &str) -> bool {
    frame.len() >= 3 && frame.as_bytes()[..3].eq_ignore_ascii_case(b"UR:")
}

/// Whether a frame says where it is in a code of Text: its first word starts as `p<m>of<n>`
/// starts, the first word and not longer than ten characters (`process_normal`,
/// src/hosts/qr.py:988-1004).
fn is_part(frame: &str) -> bool {
    let Some((head, _)) = frame.split_once(' ') else {
        return false;
    };
    head.len() <= 10 && head.starts_with('p') && head.contains("of")
}

impl Scanner {
    /// A scan that read nothing.
    pub fn new() -> Scanner {
        Scanner {
            decoder: PsbtQrDecoder::new(),
            format: QrFormat::Text,
            frames: 0,
            fed: 0,
        }
    }

    pub fn format(&self) -> QrFormat {
        self.format
    }

    /// How many parts of the code are read and how many it has; `(0, 0)` where nothing is.
    /// Of the fountain of Crypto-psbt: the fragments the frames taken say whole, and the
    /// count of its sequence.
    pub fn progress(&self) -> (usize, usize) {
        self.decoder.progress()
    }

    /// A frame of the camera, without the whitespace around it.
    pub fn feed(&mut self, frame: &str) -> Result<Read, Refused> {
        let frame = frame.trim();
        if frame.is_empty() {
            return Err(Refused::Empty);
        }
        if frame.len() > MAX_FRAME_BYTES {
            return Err(Refused::TooLong(frame.len()));
        }
        if self.frames >= MAX_FRAMES || self.fed + frame.len() > MAX_BYTES {
            return Err(Refused::Spent);
        }
        // a code in one frame: any frame that is neither UR nor a part, as the legacy reads
        // it whole (`process_normal`, :990-1028). It stands only where no part is held
        if !is_ur(frame) && !is_part(frame) {
            if self.decoder.progress() != (0, 0) {
                return Err(Refused::Conflict);
            }
            self.take(frame);
            self.format = QrFormat::Text;
            return Ok(Read::Whole(Zeroizing::new(frame.as_bytes().to_vec())));
        }
        self.take(frame);
        match self.decoder.receive(frame) {
            Ok(Some(bytes)) => {
                self.format = format_of(frame);
                Ok(Read::Whole(Zeroizing::new(bytes)))
            }
            // a code of more parts than a scan takes is not read: what it said is let go of
            Ok(None) => match self.within_parts() {
                Ok(()) => Ok(Read::Part),
                Err(refused) => {
                    self.decoder.reset();
                    Err(refused)
                }
            },
            // what the reader held before the frame it holds after it: a part that was not
            // kept changes nothing, a code whole that does not decode is let go of
            Err(_) => self.within_parts().and(Err(self.blame(frame))),
        }
    }

    /// The frame is taken: counted, whatever the reader makes of it.
    fn take(&mut self, frame: &str) {
        self.frames += 1;
        self.fed += frame.len();
    }

    /// The code being read is one a scan takes.
    fn within_parts(&self) -> Result<(), Refused> {
        let (_, total) = self.decoder.progress();
        if total > MAX_PARTS {
            Err(Refused::TooManyParts(total))
        } else {
            Ok(())
        }
    }

    /// Why the reader took no frame: one it reads on its own is of another code than the
    /// one being read, or of another form; one it reads nowhere was read wrong.
    fn blame(&self, frame: &str) -> Refused {
        if PsbtQrDecoder::new().receive(frame).is_ok() {
            Refused::Conflict
        } else {
            Refused::Unreadable
        }
    }
}

/// What the code says, as the text of a request: a PSBT as its base64, which is what a
/// host sends over USB and what the wallets app of the legacy reads from a stream
/// (`parse_stream`, src/apps/wallets/manager.py); anything else as the text it is.
fn request_of(payload: &[u8]) -> Zeroizing<String> {
    if payload.starts_with(b"psbt\xff") || payload.starts_with(b"pset\xff") {
        return Zeroizing::new(base64::engine::general_purpose::STANDARD.encode(payload));
    }
    Zeroizing::new(String::from_utf8_lossy(payload).into_owned())
}

impl Model {
    /// One frame of the camera, while the device is on its scan screen ([`SCAN`]). A part
    /// read changes what the screen says of the scan and nothing else; a code read whole
    /// ends the scan, and what it says is a request of the host ([`Model::qr_request`]).
    /// A frame not taken changes nothing, and says why.
    pub fn scan_frame(&mut self, frame: &str) -> Result<Snapshot, Refused> {
        if self.state != SCAN {
            return Err(Refused::NoScan);
        }
        let (read, format) = {
            let scanner = self.scanner.get_or_insert_with(Scanner::new);
            let read = scanner.feed(frame)?;
            (read, scanner.format())
        };
        match read {
            Read::Part => {
                self.show_scan_progress();
                Ok(self.emit())
            }
            // the scan is over where the request opens: the screen it leaves takes the
            // scan with it
            Read::Whole(payload) => match self.qr_request(&payload, format) {
                Ok(snap) => Ok(snap),
                Err(line) => Ok(self.qr_alert(&line)),
            },
        }
    }

    /// How far the scan is: the parts of the code read and how many it has. `None` where
    /// no scan is open.
    pub fn scan_progress(&self) -> Option<(usize, usize)> {
        self.scanner
            .as_ref()
            .filter(|_| self.state == SCAN)
            .map(Scanner::progress)
    }

    /// The scan screen says how far the code is, where one is being read.
    fn show_scan_progress(&mut self) {
        let (done, total) = self.scan_progress().unwrap_or((0, 0));
        if total == 0 {
            self.vars.remove("progress");
        } else {
            self.vars
                .insert("progress".into(), Var::Str(format!("Part {done} of {total}.")));
        }
    }

    /// The code is whole, and the scan is over: what it says is the request of any host,
    /// through the same screens as over USB and from a file of the card
    /// (`process_host_request`, src/specter.py:385). The popup of the scan closes on the
    /// screen the scan opened over, where Cancel leaves it too (`coro`,
    /// src/gui/specter.py:56-71), and the request opens there.
    fn qr_request(&mut self, payload: &[u8], format: QrFormat) -> Result<Snapshot, String> {
        let request = request_of(payload);
        self.state = self.stack.pop().unwrap_or_else(|| "menu.main".into());
        self.as_popup = false;
        let kept = self.trace.len();
        let first = self.host_begin(&request);
        if first.is_some() {
            // the request is the camera's: what it is answered goes to its alert in the same form
            self.scan_request = Some(format);
            self.trace.truncate(kept);
            return Ok(self.emit());
        }
        // a request with no screen is answered at once
        self.qr_answer_end().map(|shown| shown.unwrap_or_else(|| self.emit()))
    }

    /// The request of a scan is over before any screen: an error is the alert of the host,
    /// as the exception of the legacy is (`handle_exception`, src/specter.py:125-154).
    /// `Ok(None)` where nothing is to be shown. What a table command answers (the
    /// fingerprint, the label) is not shown as a code here: the legacy shows it under
    /// "Your data:" (`send_data`, :1071-1082), the port has the alert of the signed
    /// transaction alone.
    fn qr_answer_end(&mut self) -> Result<Option<Snapshot>, String> {
        let Some(answer) = self.host_result.clone() else {
            return Ok(None);
        };
        if answer == sdhost::CANCELLED || answer == sdhost::SUCCESS {
            return Ok(None);
        }
        match answer.strip_prefix("error: ") {
            Some(message) => Err(sdhost::host_error(message)),
            None => Ok(None),
        }
    }

    /// The last screen of the review of a transaction the camera brought is the alert with
    /// the code of what was signed, as `send_data` shows it (src/hosts/qr.py:1071-1100):
    /// the wallet signed with the confirmation the user gave, and its answer is what the
    /// code says, in the same form the camera read (Text, Legacy BCUR, or Crypto-psbt).
    /// The alert stays up until the user closes it.
    pub(crate) fn qr_sign_end(&mut self) -> Snapshot {
        if let Some(format) = self.scan_request {
            self.sd_qr_format = format;
        }
        if let Some(answer) = self.answer_signed.as_deref() {
            self.set_signed_psbt(sdhost::code_bytes(answer));
        }
        // the screen of the alert is as it was entered; which part of the code it shows is
        // of the screen, as the time goes, and of no state (`tests/qr_animated.rs`)
        self.snapshot()
    }

    /// An error ends the way of the camera as an exception ends the way of the legacy:
    /// the alert of the error, and the way back is gone (src/specter.py:204-218).
    pub(crate) fn qr_alert(&mut self, line: &str) -> Snapshot {
        self.leave_request();
        self.scan_request = None;
        self.stack.clear();
        self.enter("error", 1, "", Some(line))
    }
}

#[cfg(test)]
mod tests {
    use super::{Read, Scanner};
    use specte_qr_encode::{Base64Encoder, CryptoPsbtEncoder, LegacyBcurEncoder};

    /// A PSBT: the magic, and bytes that differ.
    fn psbt(size: usize) -> Vec<u8> {
        let mut bytes = b"psbt\xff".to_vec();
        bytes.extend((0..size).map(|at| (at * 7 % 251) as u8));
        bytes
    }

    /// The next of a shuffle that starts from `seed`: a number below `n`.
    fn next(seed: &mut u64, n: usize) -> usize {
        *seed = seed
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        ((*seed >> 33) as usize) % n
    }

    /// Every frame of `count`, in the order of the shuffle, each again and again until
    /// the code is whole: what the code says is what it was made of, from any order and
    /// with any number of readings again.
    fn read_in_any_order(seeds: u64, count: usize, frame: impl Fn(usize) -> String, bytes: &[u8]) {
        for seed in 0..seeds {
            let mut scanner = Scanner::new();
            let mut seed = seed.wrapping_mul(0x9E3779B97F4A7C15) | 1;
            let mut readings = 0;
            loop {
                let read = scanner
                    .feed(&frame(next(&mut seed, count)))
                    .expect("a frame of the code");
                readings += 1;
                if let Read::Whole(got) = read {
                    assert_eq!(got.as_slice(), bytes);
                    break;
                }
                let (done, total) = scanner.progress();
                assert!(done < total, "{done} of {total}: the code would be whole");
                assert!(readings < 200 * count, "the code never became whole");
            }
            assert!(readings >= count, "seed {seed}");
        }
    }

    #[test]
    fn parts_of_text_read_in_any_order_again_and_again_make_the_code() {
        let bytes = psbt(700);
        let code = Base64Encoder::new(&bytes, 40);
        assert!(code.len() > 10);
        read_in_any_order(16, code.len(), |at| code.part(at), &bytes);
    }

    #[test]
    fn parts_of_legacy_bcur_read_in_any_order_again_and_again_make_the_code() {
        let bytes = psbt(700);
        let code = LegacyBcurEncoder::new(&bytes, 60);
        assert!(code.len() > 2);
        read_in_any_order(16, code.len(), |at| code.part(at), &bytes);
    }

    #[test]
    fn fragments_of_the_fountain_read_in_any_order_again_and_again_make_the_code() {
        let bytes = psbt(700);
        let code = CryptoPsbtEncoder::new(&bytes, 50).unwrap();
        assert!(code.seq_len() > 10);
        // the first fragments of the sequence are the ones the fountain is made of
        read_in_any_order(16, code.seq_len(), |at| code.frame(at), &bytes);
    }

    /// The order of the legacy: a frame that is neither UR nor a part is a code in one
    /// frame, whatever it says; it stands only where no part is held.
    #[test]
    fn a_frame_that_is_neither_ur_nor_a_part_is_a_code_in_one_frame() {
        for text in ["abandon abandon about", "wpkh([fingerprint/84h]xpub/*)", "x", "p1of2"] {
            let mut scanner = Scanner::new();
            let Read::Whole(got) = scanner.feed(&format!("  {text}\r\n")).expect("one code") else {
                panic!("a part");
            };
            assert_eq!(got.as_slice(), text.as_bytes());
            assert_eq!(scanner.progress(), (0, 0));
        }
        let code = Base64Encoder::new(&psbt(300), 40);
        let mut scanner = Scanner::new();
        scanner.feed(&code.part(0)).expect("a part");
        assert_eq!(scanner.feed("abandon abandon about"), Err(super::Refused::Conflict));
        assert_eq!(scanner.progress(), (1, code.len()));
    }
}
