//! The camera as a host: a request read from the codes the scanner sees, and the answer
//! shown as a code again, as the QR host of the legacy does it (`QRHost`, src/hosts/qr.py,
//! and the main menu that calls it, src/specter.py:379-387).
//!
//! Until this module the model had the screen of the scan (`qr.scan`: "Scanning..." over
//! the menu, with its Cancel) and the three rows the spec gives it, and nothing behind
//! them: a frame the scanner read had nowhere to go.
//!
//! What the legacy does, from its source (the oracle, `specter-diy` at `fa39eb7`):
//!
//! | step | legacy |
//! |---|---|
//! | the button on the menu | `host.get_data()` (src/specter.py:379): the screen of the scan over the menu (`show_progress`, src/gui/specter.py:47-54) |
//! | one code, not in parts | `update` reads it whole and the scan is over; what it says is the request as it is (src/hosts/qr.py:821-855) |
//! | one code in parts | a code in UR, or whose first word is `pMofN` (`check_animated`, :802-813): a part at a time, in Text (`process_normal`), Legacy BC-UR (`process_bcur`) or Crypto-psbt (`process_bcur2`) |
//! | the read-out | `progress` (:1105-1118): a mark for each part, a share for a fountain |
//! | the request | what was read, to `process_host_request(stream, popup=False)` (src/specter.py:385), as any request of a host |
//! | the answer | what is neither `True`, `False` nor `None` goes to `send_data` (:387): a signed transaction as a code, in the form the request came in (src/hosts/qr.py:1091-1099) |
//! | a frame the host refuses | the scan is over and the alert of the host says its line (`update_loop`, src/hosts/core.py:111-124; `host_exception_handler`, src/specter.py:193-202) |
//! | a frame beyond what a scan takes | the legacy raises for the one bound it has, a frame longer than its buffer (`READ_BUFFER_LEN`, src/hosts/qr.py:840-841), and its way ends as above; the frames and the bytes of a scan are bounded here, the parts of a code and what it decodes to by the decoder (`DecoderLimits`, `specte-qr-encode`), and all end the scan the same way |
//!
//! A frame not taken says why ([`ScanRefused`]): one that changes nothing is refused alone,
//! one the host refuses or that is beyond a bound ends the scan.
//!
//! The parts of a code are read by `PsbtQrDecoder` (`specte-qr-encode`), made for this
//! and held to the frames the legacy made: nothing here reads a part. What is here is
//! what the host of the legacy does around that: whether a frame is a code on its own,
//! the read-out, the request the code becomes, and where the answer goes.
//!
//! Not in this build: a code the list of the sources of an import brings (`import_mnemonic`
//! reads words alone there, src/specter.py:299-326), and an answer that is not a signed
//! transaction, which `send_data` shows as a code too (src/hosts/qr.py:1086-1089).

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use base64::Engine as _;
use specte_qr_encode::{Error, PsbtQrDecoder, QrFormat, DEFAULT_MAX_PARTS};

use crate::{python_bytes, sdhost, Model, Snapshot, Var};

/// The screen of the scan (`spec/flows/host.json`, `qr.scan`).
pub(crate) const SCAN: &str = "qr.scan";

/// The length of one frame. The camera of the legacy reads 4,096 bytes
/// (`READ_BUFFER_LEN`, src/hosts/qr.py:23); a frame here comes on the console of the
/// firmware, which reads a line of 4,096 bytes (`LineReader::<4096>`,
/// `rust/board/device/src/lines.rs`) with the command around it, so a frame is 4,000 at
/// most: what is longer than the line is dropped by the carrier before the model sees it.
pub const MAX_FRAME_BYTES: usize = 4000;

/// The parts a code may say it has: the number the decoder holds a code to
/// ([`DEFAULT_MAX_PARTS`], which says why it is 256). A code that says it has more is
/// refused by the decoder before any of it is kept, and ends the scan as a frame beyond
/// what a scan takes does.
pub const MAX_PARTS: usize = DEFAULT_MAX_PARTS;

/// The frames one scan takes, and how many bytes of them. A frame that was taken stays in
/// the fountain of Crypto-psbt until the scan is over (`ur::Decoder` keeps every fragment
/// it was fed), so the frames and the bytes are what bound it; a code of Text or Legacy
/// BC-UR keeps no more than it was fed either. The heap of the board is proved with 4
/// megabytes (`HEAP_PROBE_BYTES`, `rust/board/firmware/src/main.rs`).
pub const MAX_FRAMES: usize = 1024;
pub const MAX_BYTES: usize = 1 << 20;

/// Why a frame was not taken as part of the code being scanned.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ScanRefused {
    NoScan,
    NotInThisBuild,
    Empty,
    TooLong,
    TooManyParts,
    Spent,
    Conflict,
    Unreadable,
}

impl ScanRefused {
    /// Why the frame was not taken, as a word a tool reads.
    pub fn kind(self) -> &'static str {
        match self {
            ScanRefused::NoScan => "no scan",
            ScanRefused::NotInThisBuild => "not in this build",
            ScanRefused::Empty => "empty",
            ScanRefused::TooLong => "too long",
            ScanRefused::TooManyParts => "too many parts",
            ScanRefused::Spent => "spent",
            ScanRefused::Conflict => "conflict",
            ScanRefused::Unreadable => "unreadable",
        }
    }
}

/// The menu a code is read as a request of the host from (`mainmenu`, src/specter.py:379).
const MENU: &str = "menu.main";

/// The answers the main menu of the legacy sends nowhere.
const CANCELLED: &str = "error: User cancelled";
const SUCCESS: &str = "success";

/// The marks the screen of a scan shows for the parts of a code: green where a part is
/// read, orange where it is not (`set_progress`, src/gui/screens/progress.py), around the
/// LVGL symbols, which have no font outside LVGL.
const READ: &str = "#00F100 \u{F00C}# ";
const MISSING: &str = "#FF9A00 \u{F00D}# ";

/// The alert of the legacy for an error of its host (`raise HostError(str(e))`): the name
/// of its class, and the message alone, as a `BaseError` prints it (src/errors.py).
fn host_error(message: impl AsRef<str>) -> String {
    format!("Host error: {}", message.as_ref())
}

/// The alert of the legacy for an error it did not expect (`gui.error`): what was said.
fn unexpected(said: &str) -> String {
    format!("Unknown error: {said}")
}

/// `m` and `n` of a word that says `p<m>of<n>`, as `parse_prefix` reads them
/// (src/hosts/qr.py:1049-1058): `None` where the word does not start with `p`, has no
/// `of`, or where its numbers are no numbers. Whether the numbers stand is for the one
/// who asks: the legacy refuses `n < m` and a negative one.
fn part_numbers(word: &str) -> Option<(i64, i64)> {
    let (m, n) = word.strip_prefix('p')?.split_once("of")?;
    Some((m.parse().ok()?, n.parse().ok()?))
}

/// Whether the numbers of a part are where the legacy keeps them (`parse_prefix`).
fn stands(m: i64, n: i64) -> bool {
    n >= m && m >= 0 && n >= 0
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

/// Why the reader took no frame: one it reads on its own (or a plain one-frame code while
/// parts are held) is of another code or another form; one it reads nowhere was read wrong.
fn blame(frame: &str, held: usize) -> ScanRefused {
    if held > 0 && !is_ur(frame) && !is_part(frame) {
        return ScanRefused::Conflict;
    }
    if held > 0 && PsbtQrDecoder::new().receive(frame).is_ok() {
        return ScanRefused::Conflict;
    }
    ScanRefused::Unreadable
}

/// The bound of the host a limit of the decoder stands for. The decoder holds a frame
/// against its limits (`DecoderLimits`, `specte-qr-encode`) before it keeps anything of
/// it, and says what it saw and the limit; a frame so refused ends the scan as a frame
/// beyond what a scan takes does, by the kind of the bound. A frame longer than
/// [`MAX_FRAME_BYTES`] and a scan of more than [`MAX_FRAMES`] frames or [`MAX_BYTES`]
/// bytes is refused by the host before the decoder sees it; a code that decodes to more
/// than the decoder takes, inside what a scan may hold, is refused by the decoder.
fn beyond(said: &Error) -> Option<ScanRefused> {
    match said {
        Error::FrameTooLarge { .. } => Some(ScanRefused::TooLong),
        Error::TooManyParts { .. } => Some(ScanRefused::TooManyParts),
        Error::PayloadTooLarge { .. } | Error::TooManyFountainFrames { .. } => {
            Some(ScanRefused::Spent)
        }
        _ => None,
    }
}

/// Whether a frame is a code in parts, as the legacy tells it before anything is read
/// (`check_animated`, src/hosts/qr.py:802-813): a code in UR, or one whose first word
/// says where a part of it is.
fn animated(frame: &str) -> bool {
    if frame.to_ascii_lowercase().starts_with("ur:") {
        return true;
    }
    frame
        .split(' ')
        .next()
        .and_then(part_numbers)
        .is_some_and(|(m, n)| stands(m, n))
}

/// What the screen of the scan shows of how far the code is, as `Progress.set_progress`
/// writes it (src/gui/screens/progress.py): a mark for each part of a code in parts, and
/// a share for a fountain, as its UR decoder rounds it (`progress`,
/// f469-disco/libs/common/microur/decoder.py:132-144). Nothing before a part is read.
fn read_out(decoder: &PsbtQrDecoder) -> String {
    let (read, total) = decoder.progress();
    match decoder.format() {
        None => String::new(),
        Some(QrFormat::CryptoPsbt) => {
            (read > 0 && total > 0).then(|| format!("{}%", read * 100 / total)).unwrap_or_default()
        }
        Some(QrFormat::Text | QrFormat::LegacyBcur) => decoder
            .parts_read()
            .iter()
            .map(|there| if *there { READ } else { MISSING })
            .collect::<Vec<_>>()
            .join(" "),
    }
}

/// The alert of the legacy's host for a frame the decoder refused, by what the frame says
/// of itself: the lines `process_normal` and `process_bcur` raise where parts of a code
/// are held. `held` is how many parts the code has: nothing where the frame is the first
/// of the scan. Where the legacy raises nothing for such a frame and only the decoder
/// refuses it (the characters it reads strictly, a part read again with another text, a
/// code in one frame its apps fail on later), the scan ends with the alert of an error
/// the legacy did not expect, which says what the decoder said.
fn refused(frame: &str, said: Error, held: usize) -> String {
    let encoding = |field: &str| host_error(format!("Invalid QR code part encoding: {}", python_bytes(field)));
    let other = || unexpected(&said.to_string());
    let lower = frame.to_ascii_lowercase();
    if lower.starts_with("ur:bytes/") {
        // a part of Legacy BC-UR: the word that says where it is, then the digest, printed
        // as it was read (src/hosts/qr.py:923-966)
        let word = &frame["UR:BYTES/".len()..];
        let word = word.split('/').next().unwrap_or_default();
        return match part_numbers(&format!("p{}", word.to_ascii_lowercase())) {
            // a code in one frame: the legacy writes it as it is and reads on; what it
            // decodes to is for its app to fail on
            None if held == 0 && !word.to_ascii_uppercase().contains("OF") => other(),
            // a word with `OF` and no numbers in it: the legacy's own parse fails there,
            // and raises nothing of its host
            None if held > 0 && word.to_ascii_uppercase().contains("OF") => other(),
            None => encoding(word),
            Some((m, n)) if held == 0 => {
                if stands(m, n) {
                    other()
                } else {
                    encoding(word)
                }
            }
            Some((m, n)) if !stands(m, n) => host_error("Invalid prefix"),
            Some((_, n)) if n as usize != held => host_error("Invalid prefix"),
            Some(_) if said == Error::InvalidLegacyBcur => host_error("Checksum mismatch"),
            Some(_) => other(),
        };
    }
    if lower.starts_with("ur:") {
        // the decoder of UR of the legacy raises no `HostError` (`process_bcur2`)
        return other();
    }
    // a part in Text: its first word, ten characters at most (src/hosts/qr.py:988,
    // :990-999, :1030-1032)
    let bytes = frame.as_bytes();
    let head = String::from_utf8_lossy(&bytes[..bytes.len().min(10)]).into_owned();
    return match head.split_once(' ') {
        // no space in what was read: a part was expected (`char is None`)
        None if held > 0 => encoding(&head),
        None => other(),
        Some((word, _)) => match part_numbers(word) {
            // no `p`, or no `of` in small letters (`parse_prefix`, :1050-1051)
            None if held > 0 && (!word.starts_with('p') || !word.contains("of")) => {
                host_error("Invalid prefix, should be in pMofN format")
            }
            // numbers that are no numbers: the legacy's own parse fails there, and raises
            // nothing of its host
            None => other(),
            Some((m, n)) if held == 0 || stands(m, n) && n as usize == held => other(),
            Some(_) => host_error("Invalid prefix"),
        },
    };
}

impl Model {
    /// One frame the scanner read, on the screen of the scan: the text of a code without
    /// the end of line the scanner sends (`EOL`, src/hosts/qr.py:161-164). A code that is not
    /// in parts is the request as it is; one in parts is read a frame at a time by the
    /// decoder of codes, and the read-out of the screen follows its parts. A code read
    /// whole is the request of the host, as the main menu of the legacy hands what its
    /// camera read to its apps (`process_host_request`, src/specter.py:385): the PSBT of
    /// it, in base64, through the same screens as over USB and from the card. The answer
    /// of a signing request is the code of the signed transaction on `alert.tx_signed`,
    /// in the form the request came in.
    ///
    /// `Err` is a frame that changes nothing: no scan is open, it is empty, or the scan
    /// was opened from where this build reads no code (see the module). A frame the host
    /// refuses, and a frame beyond what a scan takes ([`MAX_FRAME_BYTES`], [`MAX_PARTS`],
    /// [`MAX_FRAMES`], [`MAX_BYTES`]), ends the scan with the alert of the host, which says
    /// the line; the line of a bound names its kind first, and
    /// [`Model::scan_refused`] says it for every frame not taken, a frame the decoder holds
    /// against a limit of its own included. `Ok` is the screen the device came to.
    pub fn scan_frame(&mut self, frame: &str) -> Result<Snapshot, String> {
        self.qr_last_refused = None;
        if self.state != SCAN {
            self.qr_last_refused = Some(ScanRefused::NoScan);
            return Err(String::from("no scan is open: the scanner reads nothing here"));
        }
        // the list of the sources of an import reads a code as words alone: not in this build
        if self.stack.last().map(String::as_str) != Some(MENU) {
            self.qr_last_refused = Some(ScanRefused::NotInThisBuild);
            return Err(String::from("not in this build: a code is read as a request of the host from the main menu alone"));
        }
        let frame = frame.trim();
        if frame.is_empty() {
            self.qr_last_refused = Some(ScanRefused::Empty);
            return Err(String::from("the scanner read nothing"));
        }
        // what is beyond what a scan takes is refused before it is read, and ends the scan
        // as a frame the host refuses does
        if frame.len() > MAX_FRAME_BYTES {
            let said = format!("a frame of {} bytes: {MAX_FRAME_BYTES} at most", frame.len());
            return Ok(self.scan_over(ScanRefused::TooLong, &said));
        }
        if self.qr_frames >= MAX_FRAMES || self.qr_fed + frame.len() > MAX_BYTES {
            let said = format!("the scan took {MAX_FRAMES} frames or {MAX_BYTES} bytes");
            return Ok(self.scan_over(ScanRefused::Spent, &said));
        }
        self.qr_frames += 1;
        self.qr_fed += frame.len();
        let read = |this: &mut Self, frame: &str| this.scan_read(frame).or_else(|line| Ok(this.qr_alert(&line)));
        // one code that is not in parts is the request as it is (`update`, src/hosts/qr.py:821-855)
        if self.qr_decoder.format().is_none() && !animated(frame) {
            return read(self, frame);
        }
        let held = self.qr_decoder.progress().1;
        match self.qr_decoder.receive(frame) {
            // the PSBT of the code, as the apps of the legacy read it: in base64
            Ok(Some(bytes)) => read(self, &base64::engine::general_purpose::STANDARD.encode(&bytes)),
            Ok(None) => {
                self.set("progress", Var::Str(read_out(&self.qr_decoder)));
                Ok(self.emit())
            }
            Err(said) => match beyond(&said) {
                Some(kind) => Ok(self.scan_over(kind, &said.to_string())),
                None => {
                    self.qr_last_refused = Some(blame(frame, held));
                    Ok(self.qr_alert(&refused(frame, said, held)))
                }
            },
        }
    }

    /// A frame beyond what a scan takes ends the scan with the alert of the host, as a
    /// frame the host refuses does. The legacy raises for the one bound it has, a frame
    /// longer than its buffer (`ValueError("QR length exceeds READ_BUFFER_LEN=…")`,
    /// src/hosts/qr.py:840-841), and its way ends with the error it did not expect; the
    /// other bounds are the port's. The line names the kind first.
    fn scan_over(&mut self, kind: ScanRefused, said: &str) -> Snapshot {
        self.qr_last_refused = Some(kind);
        self.qr_alert(&unexpected(&format!("{}: {said}", kind.kind())))
    }

    /// How far the scan is: the parts of the code read and how many it has. `None` where
    /// no scan is open.
    pub fn scan_progress(&self) -> Option<(usize, usize)> {
        (self.state == SCAN).then(|| self.qr_decoder.progress())
    }

    /// Why the last `scan_frame` call refused its frame, if it did.
    pub fn scan_refused(&self) -> Option<&'static str> {
        self.qr_last_refused.map(ScanRefused::kind)
    }

    pub(crate) fn qr_reset_scan(&mut self) {
        self.qr_decoder.reset();
        self.qr_frames = 0;
        self.qr_fed = 0;
        self.vars.remove("progress");
    }

    /// The scan is over and a code was read whole: it is the request of the host, opened
    /// over the menu the scan was opened from, as the legacy's is. The form of the code
    /// is kept for the answer. A request that needs no screen is answered at once, and
    /// the answer goes where the main menu of the legacy sends it. `Err` is the line of the
    /// legacy for an answer that is an error.
    fn scan_read(&mut self, request: &str) -> Result<Snapshot, String> {
        let format = self.qr_decoder.format().unwrap_or(QrFormat::Text);
        self.qr_reset_scan();
        self.stack.pop();
        self.state = String::from(MENU);
        let kept = self.trace.len();
        let first = self.host_begin(request);
        self.qr_code = Some(format);
        // The screens of a request the camera brought are screens, not popups
        // (`process_host_request(stream, popup=False)`, src/specter.py:385)
        self.as_popup = false;
        if first.is_some() {
            self.trace.truncate(kept);
            return Ok(self.emit());
        }
        // a request with no screen is answered at once
        let end = self.qr_answer_end();
        self.qr_code = None;
        end.map(|shown| shown.unwrap_or_else(|| self.emit()))
    }

    /// The confirmation of the review of a transaction the camera brought: the wallet
    /// signs with it, and the signed transaction is handed to the screen of the alert in
    /// the form the request came in (`send_data`, src/hosts/qr.py:1091-1099), before the
    /// alert is entered. A refusal of the wallet is the line of the host.
    pub(crate) fn qr_sign_shown(&mut self) -> Result<(), String> {
        let format = self.qr_code.unwrap_or(QrFormat::Text);
        if !self.sign_reviewed() {
            let answer = self.host_result.clone().unwrap_or_default();
            return Err(host_error(answer.strip_prefix("error: ").unwrap_or(&answer)));
        }
        let answer = self.host_result.clone().unwrap_or_default();
        self.set_signed_psbt(sdhost::code_bytes(&answer));
        // `set_signed_psbt` lets go of the form only where it is given nothing
        self.sd_qr_format = format;
        Ok(())
    }

    /// The request the camera brought is over: what the main menu of the legacy does with
    /// the answer (src/specter.py:385-387). `success`, a cancel and no answer go nowhere,
    /// an error is the alert of the host. `Ok(None)` where nothing is to be shown.
    pub(crate) fn qr_answer_end(&mut self) -> Result<Option<Snapshot>, String> {
        let Some(answer) = self.host_result.clone() else {
            return Ok(None);
        };
        if answer == CANCELLED || answer == SUCCESS {
            return Ok(None);
        }
        match answer.strip_prefix("error: ") {
            Some(message) => Err(host_error(message)),
            // an answer that is not a signed transaction is a code on the legacy: not in this build
            None => Ok(None),
        }
    }

    /// A frame the camera host refused, or an answer that is an error, ends the scan as an
    /// exception ends the way of the legacy: the alert says the line, and the way back is
    /// gone: its OK returns to the menu the scan was opened from.
    pub(crate) fn qr_alert(&mut self, line: &str) -> Snapshot {
        self.qr_reset_scan();
        self.leave_request();
        self.qr_code = None;
        self.stack.clear();
        self.enter("error", 1, "", Some(line))
    }

    /// Nothing is the camera host's: a request of another host begins, or the device is
    /// wiped.
    pub(crate) fn qr_forget(&mut self) {
        self.qr_code = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Each limit of the decoder is the kind of the bound of the host it stands for, and
    /// what the decoder said is the line of the alert.
    #[test]
    fn the_limits_of_the_decoder_are_the_bounds_of_the_host() {
        let cases = [
            (
                Error::FrameTooLarge {
                    bytes: 4_001,
                    max: 4_000,
                },
                ScanRefused::TooLong,
                "too long: a frame of 4001 bytes: 4000 at most",
            ),
            (
                Error::TooManyParts {
                    parts: 356,
                    max: 256,
                },
                ScanRefused::TooManyParts,
                "too many parts: a code of 356 parts: 256 at most",
            ),
            (
                Error::PayloadTooLarge {
                    bytes: 300_000,
                    max: 262_144,
                },
                ScanRefused::Spent,
                "spent: a code of 300000 bytes: 262144 at most",
            ),
            (
                Error::TooManyFountainFrames {
                    frames: 1_024,
                    max: 1_024,
                },
                ScanRefused::Spent,
                "spent: a fountain of 1024 frames: 1024 at most",
            ),
        ];
        for (said, kind, line) in cases {
            assert_eq!(beyond(&said), Some(kind));
            assert_eq!(format!("{}: {said}", kind.kind()), line);
        }
        assert_eq!(beyond(&Error::InvalidBase64), None);
        assert_eq!(beyond(&Error::UrDecode), None);
    }

    #[test]
    fn the_two_lines_of_an_error_are_the_legacy_s() {
        assert_eq!(host_error("Invalid prefix"), "Host error: Invalid prefix");
        assert_eq!(host_error(String::from("Invalid prefix")), "Host error: Invalid prefix");
        assert_eq!(unexpected("Checksum mismatch"), "Unknown error: Checksum mismatch");
        assert_eq!(unexpected(&String::from("invalid base64 QR payload")), "Unknown error: invalid base64 QR payload");
    }
}
