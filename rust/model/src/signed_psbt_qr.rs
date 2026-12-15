//! The code of the signed transaction on `alert.tx_signed`: [`QrFrame`], what the code
//! says and what the screen says of it; [`SignedPsbtQr`], the encoder armed for the form
//! chosen on `menu.sd_qr_format` and the part it shows at a tick of the clock; and the
//! methods of the model that hold the transaction handed by a host, arm the encoder as the
//! alert is entered and let go of it where the model leaves the way to it
//! (`src/gui/components/qrcode.py` of the legacy).

use super::*;

/// `FRAME_SIZE` of the QR code of the legacy (src/gui/components/qrcode.py:27): the
/// length of a part its encoders are made with, for each of the three forms.
const QR_FRAME_SIZE: usize = 300;
/// `MAX_SIZE` of the QR code of the legacy (src/gui/components/qrcode.py:22,30): the
/// longest text one code of it holds.
const QR_MAX_SINGLE_LEN: usize = 858;

/// One frame of the code of a signed transaction on `alert.tx_signed`: what the code
/// says and what the screen says of it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct QrFrame {
    /// The text the code is drawn from.
    pub text: String,
    /// What the screen says under its title: `Part i of n.` where parts follow each
    /// other, nothing where one code holds all. The fountain of Crypto-psbt counts on
    /// and is never whole, so it says nothing either (`is_infinite`,
    /// src/gui/components/qrcode.py:246-275). The legacy adds " Click to expand and
    /// control." to both, the control its QR code has and the port has not.
    pub note: String,
    /// The part on the screen, from 1. Of the fountain: the number of its sequence, as
    /// the fragment says it (`UR:CRYPTO-PSBT/<seq>-<seq_len>/`).
    pub part: usize,
    /// How many parts there are: `n`, or the length of the sequence of the fountain.
    pub total: usize,
}

/// An armed signed-transaction QR encoder together with whether its whole single-frame
/// representation fits under [`QR_MAX_SINGLE_LEN`]. Computing `whole` once when armed lets
/// [`SignedPsbtQr::index_at`] answer `(part, total)` without allocating or formatting a
/// frame, while [`SignedPsbtQr::frame_at`] builds directly on `index_at` so the index and
/// the frame share one rule.
pub(crate) struct SignedPsbtQr {
    qr: PsbtQr,
    whole: bool,
}

impl SignedPsbtQr {
    fn new(qr: PsbtQr) -> Self {
        let whole = qr
            .full(Some(QR_MAX_SINGLE_LEN))
            .map(Zeroizing::new)
            .is_some();
        Self { qr, whole }
    }

    fn index_at(&self, tick: usize) -> (usize, usize) {
        if self.whole {
            return (1, 1);
        }
        let total = self.qr.seq_len();
        if total <= 1 {
            return (1, 1);
        }
        let part = if self.qr.format() == QrFormat::CryptoPsbt {
            tick.saturating_add(1)
        } else {
            tick % total + 1
        };
        (part, total)
    }

    fn frame_at(&self, tick: usize) -> QrFrame {
        let (part, total) = self.index_at(tick);
        if total == 1 {
            let text = if self.whole {
                self.qr
                    .full(Some(QR_MAX_SINGLE_LEN))
                    .unwrap_or_else(|| self.qr.part_at(0))
            } else {
                self.qr.part_at(0)
            };
            return QrFrame {
                text,
                note: String::new(),
                part,
                total,
            };
        }
        let note = if self.qr.format() == QrFormat::CryptoPsbt {
            String::new()
        } else {
            format!("Part {part} of {total}.")
        };
        QrFrame {
            text: self.qr.part_at(tick),
            note,
            part,
            total,
        }
    }
}

impl Model {
    /// Hands the model the transaction that was signed, for the code `alert.tx_signed`
    /// shows of it: what the hosts of the legacy hand `send_data` after they saved it
    /// (the card, src/hosts/sd.py:114-142; the camera, src/hosts/qr.py:1071). The bytes
    /// are the transaction itself, as a file of the card holds it or as `_show_qr`
    /// decodes a base64 of it. The screen shows them in the form chosen on
    /// `menu.sd_qr_format`, in Text until one is.
    ///
    /// The model keeps them from the prompt that offers the code to the alert that shows
    /// it, and lets go of them wiped where that alert is left or the request ends. Over
    /// USB the answer is the PSBT itself and no alert stays up, so nothing is handed to
    /// the model there and no code is made. Nothing handed, the alert is as it was.
    pub fn set_signed_psbt(&mut self, psbt: impl Into<Vec<u8>>) {
        let psbt = psbt.into();
        if psbt.is_empty() {
            self.release_signed_psbt();
            return;
        }
        self.signed_psbt = Some(Zeroizing::new(psbt));
        self.psbt_qr = None;
        if self.state == "alert.tx_signed" {
            self.arm_signed_psbt_qr();
        }
    }

    /// True while the model holds a transaction for the code of `alert.tx_signed`.
    pub fn has_signed_psbt(&self) -> bool {
        self.signed_psbt.is_some()
    }

    /// The frame of the code of the signed transaction that `alert.tx_signed` shows now:
    /// the code, and which part it is. `None` on any other screen, and on the alert where
    /// no transaction was handed to it ([`Model::set_signed_psbt`]).
    ///
    /// A function of the clock of the model alone: a part follows the one before it every
    /// [`DEFAULT_RATE_MS`], counted from the moment the alert was entered, as the QR code
    /// of the legacy animates (`RATE`, `animate`, src/gui/components/qrcode.py:26,145-153).
    /// The same time gives the same frame, and nothing moves on a timer of the model's
    /// own: the screen asks whenever it is drawn.
    pub fn signed_psbt_frame(&self) -> Option<QrFrame> {
        let (qr, tick, _) = self.signed_psbt_clock()?;
        Some(qr.frame_at(tick))
    }

    /// Which part and total of the signed transaction's code `alert.tx_signed` shows now,
    /// without building the code or its note. `None` wherever [`Model::signed_psbt_frame`]
    /// is `None`, and the same `(part, total)` whenever it is `Some`.
    pub fn signed_psbt_frame_index(&self) -> Option<(usize, usize)> {
        let (qr, tick, _) = self.signed_psbt_clock()?;
        Some(qr.index_at(tick))
    }

    /// Milliseconds until the next frame of an animated code on `alert.tx_signed` by the
    /// model's clock now; `None` off the alert, with no signed transaction, or where one
    /// frame holds the whole code (`total <= 1`).
    pub fn signed_psbt_next_frame_ms(&self) -> Option<u64> {
        let (qr, tick, until_next_ms) = self.signed_psbt_clock()?;
        (qr.index_at(tick).1 > 1).then_some(until_next_ms)
    }

    /// Milliseconds until the frame after `shown` is due on `alert.tx_signed`, read from a
    /// single sample of the clock so a boundary crossed between two checks cannot be
    /// missed: `Some(0)` when the clock is already past `shown`, `None` when not animating.
    pub fn signed_psbt_next_frame_after(&self, shown: (usize, usize)) -> Option<u64> {
        let (qr, tick, until_next_ms) = self.signed_psbt_clock()?;
        let now = qr.index_at(tick);
        if now.1 <= 1 {
            return None;
        }
        Some(if now != shown { 0 } else { until_next_ms })
    }

    fn signed_psbt_clock(&self) -> Option<(&SignedPsbtQr, usize, u64)> {
        if self.state != "alert.tx_signed" {
            return None;
        }
        let qr = self.psbt_qr.as_ref()?;
        let elapsed_ms = self.now_ns().saturating_sub(self.qr_opened_ns) / 1_000_000;
        let tick = usize::try_from(elapsed_ms / DEFAULT_RATE_MS).unwrap_or(usize::MAX);
        let until_next_ms = DEFAULT_RATE_MS - (elapsed_ms % DEFAULT_RATE_MS);
        Some((qr, tick, until_next_ms))
    }

    /// The code of the signed transaction as the screen the model came to asks for it:
    /// made as `alert.tx_signed` is entered, its clock starting there; let go of where the
    /// model is on none of the three screens of the way to it, the prompt that offers the
    /// code, the menu of its forms and the alert itself.
    pub(crate) fn show_signed_psbt(&mut self) {
        if self.state == "alert.tx_signed" {
            if self.signed_psbt.is_some() && self.psbt_qr.is_none() {
                self.arm_signed_psbt_qr();
            }
        } else if !matches!(self.state.as_str(), "prompt.sd_saved" | "menu.sd_qr_format") {
            self.release_signed_psbt();
        }
    }

    /// Makes the encoder of the code for the form chosen, with the length of a part the
    /// legacy makes its encoders with (`FRAME_SIZE`; `specte-qr-encode` balances it for
    /// each form as the legacy does), and starts its clock.
    fn arm_signed_psbt_qr(&mut self) {
        self.psbt_qr = self
            .signed_psbt
            .as_deref()
            .and_then(|psbt| PsbtQr::new(self.sd_qr_format, psbt, QR_FRAME_SIZE).ok())
            .map(SignedPsbtQr::new);
        self.qr_opened_ns = self.now_ns();
    }

    /// The transaction held for the code is nobody's any more, and the form is the one
    /// the next code starts from.
    pub(crate) fn release_signed_psbt(&mut self) {
        self.signed_psbt = None;
        self.psbt_qr = None;
        self.sd_qr_format = QrFormat::Text;
    }

    /// Whether the payload is a PSBT, as the card host of the legacy tells one from the
    /// first bytes of the stream (`_show_qr`, src/hosts/sd.py:155-163): a base64 of one
    /// (`cHNi`, `cHNl`), which it decodes before it looks for the magic, or the magic
    /// itself.
    pub(crate) fn payload_is_psbt(&self) -> bool {
        let payload = self.str_var("payload");
        ["cHNi", "cHNl", "psbt", "pset"]
            .iter()
            .any(|head| payload.starts_with(head))
    }
}
