//! The card as a host: a request opened from a file of the card, and the answer written
//! next to it, as the SD host of the legacy does it (`SDHost`, src/hosts/sd.py, and the
//! main menu that calls it, src/specter.py:379-387).
//!
//! Until this module the model had the rows of the way (`menu.main` → `alert.sd_no_files`
//! or `sd.select_file`, then `prompt.sd_saved`, `menu.sd_qr_format`, `alert.tx_signed`)
//! and nothing behind them: the first row taken was the one without a guard, so a click on
//! `Open SD card file` ended on the alert of a card without a file whatever the card held,
//! and the list of files showed the wallets of the device (#136).
//!
//! What the legacy does, from its source (the oracle, `specter-diy` at `fa39eb7`):
//!
//! | step | legacy |
//! |---|---|
//! | the button on the menu | `host.get_data()` (src/specter.py:379) |
//! | the card first | `reset_and_mount` (src/hosts/sd.py:26-33): no card → `HostError("SD card is not inserted")` |
//! | the files | `select_file` (:71-100): the files of the root whose name ends with `.psbt`, `.txt` or `.json` whatever the case, one sort on them all, shown by extension in that order; none → `HostError` (:80-82) |
//! | the file chosen | copied to the frame, and a `.psbt` gets `sign ` before it unless it starts with it (:53-60) |
//! | the request | `process_host_request`, as any request of a host (src/specter.py:385) |
//! | the answer | what is neither `True`, `False` nor `None` goes to `send_data` (:387) |
//! | the name | `completed_filename` (:102-111) |
//! | the write | a file of that name there already → `Overwrite?` (:123-126); then the write, then `Success!` and `Show as QR code?` (:128-141) |
//!
//! The rows of the spec say where each way starts and where it ends; what is between is
//! the card's and the host's, and is here.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use base64::Engine as _;
use serde_json::Value as J;
use zeroize::Zeroizing;

use alloc::collections::BTreeMap;

use crate::{Button, Entry, Menu, MenuItem, Model, Snapshot, State, StorageError, Var, eval, normalize_label};

/// The extensions the legacy lets the user choose from, in the order it asks for them and
/// shows them (`select_file([".psbt", ".txt", ".json"])`, src/hosts/sd.py:49).
pub const EXTENSIONS: [&str; 3] = [".psbt", ".txt", ".json"];

/// The button of the card host on the menus (`SDHost.button`, src/hosts/sd.py:16).
pub(crate) const OPEN: &str = "Open SD card file";

/// The menus that offer the button: the main menu and the list of the sources of an import.
/// The second is the legacy's road to a key kept in a file (`Specter.import_mnemonic`,
/// src/specter.py:299-326), which writes nothing back: the spec has its alert of a card
/// without a file alone, and that row is left as it is.
pub(crate) const MENUS: [&str; 2] = ["menu.main", "import.source"];

/// Where the legacy mounts the card (`sdpath=fpath("/sd")`, src/hosts/sd.py:19): the
/// value of a file of the list is its path there (:94).
const MOUNT: &str = "/sd";

/// What the repeated entries of the menu of the list stand for (`spec/menus.json`,
/// `sd.select_file`), one section per extension.
pub(crate) const FILES: &str = "files on the card";

/// Whether a title names a kind of file: `.psbt`, `.txt`, `.json`, a dot and no space.
fn is_extension(title: &str) -> bool {
    title.starts_with('.') && title.len() > 1 && !title.contains(char::is_whitespace)
}

/// The guard of the row of the main menu that leads to the list, as the spec names it
/// (`spec/flows/core.json:767-775`).
pub(crate) const HAS_FILE: &str = "the SD card has a file with an allowed extension";

pub(crate) const NO_FILES: &str = "alert.sd_no_files";
pub(crate) const SELECT: &str = "sd.select_file";
pub(crate) const SAVED: &str = "prompt.sd_saved";
pub(crate) const CODE: &str = "alert.tx_signed";

/// The prompt of the card host for a file that is there already (src/hosts/sd.py:123-126).
/// The spec has no state for it: the text is not the one of the prompts of the saves
/// (`File <name> already exists on the SD card. Overwrite?`), so it is made here as the
/// alert of an error is (`dyn.error`).
pub(crate) const OVERWRITE: &str = "dyn.sd_overwrite";

/// The answer of a request the user backed out of, and the one that says nothing is to
/// go anywhere: the `False` and the `True` of the legacy's rule.
pub(crate) const CANCELLED: &str = "error: User cancelled";
pub(crate) const SUCCESS: &str = "success";

/// The alert of the legacy for an error of a host (`raise HostError(str(e))`): the name
/// of its class, and the message alone, as a `BaseError` prints it (src/errors.py).
pub(crate) fn host_error(message: &str) -> String {
    format!("Host error: {message}")
}

/// The alert of the legacy for an error it did not expect: a call on the card that is
/// there raises in it, and what it says is what the card said.
pub(crate) fn unexpected(failed: &StorageError) -> String {
    format!("Unknown error: {failed}")
}

/// The line of the legacy for a card that is not there where the card host looks for one
/// (`reset_and_mount`, src/hosts/sd.py:31-32).
pub(crate) fn not_inserted() -> String {
    String::from("Host error: SD card is not inserted")
}

/// A name of the list as the legacy shows it: whole under 34 characters, and the first
/// 18, `...`, the last 12 from there (`truncate`, src/hosts/sd.py:66-69).
fn truncated(name: &str) -> String {
    let count = name.chars().count();
    if count <= 33 {
        return name.to_string();
    }
    let mut shown: String = name.chars().take(18).collect();
    shown.push_str("...");
    shown.extend(name.chars().skip(count - 12));
    shown
}

/// The name of the file the answer is written under (`completed_filename`,
/// src/hosts/sd.py:102-111): `<name>.signed.<fingerprint>.psbt` for a `.psbt`, and
/// `completed.<fingerprint>` before the last part of any other name. Two quirks of the
/// legacy are kept: every `.psbt` of the name is replaced, and `endswith` has regard to
/// the case, so `X.PSBT` is a file to sign in the list and is not one here.
fn completed_name(file: &str, fingerprint: &str) -> String {
    let suffix = format!(".{fingerprint}");
    if file.ends_with(".psbt") {
        return file.replace(".psbt", &format!(".signed{suffix}.psbt"));
    }
    let completed = format!("completed{suffix}");
    let mut parts: Vec<&str> = file.split('.').collect();
    if parts.len() == 1 {
        parts.push(&completed);
    } else {
        let last = parts.len() - 1;
        parts.insert(last, &completed);
    }
    parts.join(".")
}

/// What the code of the answer holds (`_show_qr`, src/hosts/sd.py:148-163): the bytes
/// of the answer, and for a base64 of a PSBT the PSBT itself, which the legacy decodes
/// to a file of its own first. Nothing where the answer is a base64 that decodes to
/// nothing: the legacy raises there, after the write.
pub(crate) fn code_bytes(answer: &str) -> Vec<u8> {
    if answer.starts_with("cHNi") || answer.starts_with("cHNl") {
        let bare: String = answer.split_whitespace().collect();
        if let Ok(decoded) = base64::engine::general_purpose::STANDARD.decode(bare.as_bytes()) {
            return decoded;
        }
    }
    answer.as_bytes().to_vec()
}

/// The prompt of the legacy for a file that is there already (`gui.prompt("Overwrite?",
/// "File %s exists. Overwrite?" % basename)`, src/hosts/sd.py:123-126), in the form of
/// a state of the spec.
fn overwrite_prompt() -> State {
    State {
        screen: Some("prompt".into()),
        title: Some("Overwrite?".into()),
        note: None,
        message: Some("File {{file}} exists. Overwrite?".into()),
        modal: false,
        menu: None,
        buttons: vec!["Cancel".into(), "Confirm".into()],
        with_cancel: false,
    }
}

impl Model {
    /// The files of the root of the card the legacy lists: the files whose name ends with
    /// one of its extensions whatever the case, as its one sort has them
    /// (`files.sort()`, src/hosts/sd.py:78-83).
    fn card_listing(&mut self) -> Result<Vec<String>, StorageError> {
        let entries: Vec<Entry> = self.storage.list()?;
        let mut files: Vec<String> = entries
            .iter()
            .filter(|entry| !entry.directory)
            .filter(|entry| EXTENSIONS.iter().any(|ext| entry.name.to_lowercase().ends_with(ext)))
            .map(|entry| entry.name.clone())
            .collect();
        files.sort();
        Ok(files)
    }

    /// The card host begins: the card is mounted and listed before anything is shown
    /// (`get_data`, src/hosts/sd.py:43-45). `Err` is why the card could not be asked.
    pub(crate) fn card_host_opens(&mut self) -> Result<(), StorageError> {
        self.card_files = self.card_listing()?;
        Ok(())
    }

    /// The file of the list the click names, by the value of its button. The click is
    /// matched by the name as the screen shows it first, so two files whose names differ
    /// in a space (`my file.txt`, `myfile.txt`) are each the one the user tapped; what is
    /// compared then is the name without its spaces, as a tap sends no space that is not
    /// there (`normalize_label`).
    pub(crate) fn card_file_chosen(&self, typed: &str, label: &str) -> Option<String> {
        let buttons = self.buttons_of(&self.spec.states[&self.state]);
        let file = |button: &Button| {
            button
                .value
                .as_ref()
                .and_then(|value| value.as_str())
                .and_then(|path| path.strip_prefix(MOUNT)?.strip_prefix('/'))
                .filter(|name| !name.is_empty() && !name.contains('/'))
                .map(str::to_string)
        };
        let button = buttons
            .iter()
            .find(|button| crate::plain(&button.text) == typed.trim())
            .or_else(|| buttons.iter().find(|button| normalize_label(&crate::plain(&button.text)) == label))?;
        file(button)
    }

    /// The section the `nth` entry shown of a menu is repeated under: its title and the
    /// extension it names (`.psbt files` → `.psbt`), the last section shown before it.
    fn section_of<'a>(&self, menu: &'a Menu, nth: usize) -> Option<(&'a str, &'a str)> {
        let shown = |item: &MenuItem| item.when.as_ref().map(|when| eval(when, &self.vars, &BTreeMap::new())).unwrap_or(true);
        let mut count = 0usize;
        let mut section: Option<&'a str> = None;
        for item in &menu.items {
            if !shown(item) {
                continue;
            }
            if let Some(title) = item.section.as_deref() {
                section = Some(title);
            }
            if count == nth {
                return section.map(|title| (title.strip_suffix(" files").unwrap_or_default(), title));
            }
            count += 1;
        }
        None
    }

    /// Whether the `nth` entry shown of a menu repeats the files of the card, and under
    /// which section: there by its `repeat` where the compiled spec says so, and by the
    /// section it is repeated under where it does not. `spec/menus.json` says
    /// `files on the card` for the three entries of `sd.select_file`; the compiler keeps
    /// that for the files the keystore saved alone and folds every other repeated entry
    /// into `wallets` (`tools/compile_spec.py:163-173`), so what tells these from a list
    /// of wallets is the section above them, a kind of file and `files`.
    pub(crate) fn files_section<'a>(&self, menu: &'a Menu, nth: usize) -> Option<(&'a str, &'a str)> {
        let items = self.menu_items(menu);
        let repeat = items.get(nth)?.repeat.as_deref()?;
        if repeat != FILES && repeat != "wallets" {
            return None;
        }
        let section = self.section_of(menu, nth)?;
        (repeat == FILES || is_extension(section.0)).then_some(section)
    }

    /// Whether the entry shown right after the `nth` one repeats the files of the card and
    /// its section has none to show: the legacy shows the line of that section in place of
    /// its title, not under it (`buttons += [(None, "%s files - No files" % ext)]`,
    /// src/hosts/sd.py:91-92).
    pub(crate) fn card_section_without_files_after(&self, menu: &Menu, nth: usize) -> bool {
        self.files_section(menu, nth + 1)
            .map(|(extension, _)| self.card_files_of(extension).next().is_none())
            .unwrap_or(false)
    }

    /// The files of the list that end with `extension`, in the order of the list.
    fn card_files_of<'a>(&'a self, extension: &'a str) -> impl Iterator<Item = &'a String> + 'a {
        self.card_files.iter().filter(move |name| name.to_lowercase().ends_with(extension))
    }

    /// The buttons a repeated entry of the menu of the list stands for: one per file of
    /// its extension, named as the legacy truncates the name and worth its path
    /// (`truncate(f)`, `self.sdpath + "/" + f`, src/hosts/sd.py:94).
    pub(crate) fn card_buttons(&self, extension: &str) -> Vec<Button> {
        self.card_files_of(extension)
            .map(|name| Button { text: truncated(name), value: Some(J::from(format!("{MOUNT}/{name}"))) })
            .collect()
    }

    /// The entry repeats the files of the card, and its section has none to show: the
    /// line of the legacy says so (`%s files - No files`, src/hosts/sd.py:91-92), and it
    /// stands where the title of the section would. The spec gives the line; where the
    /// compiled spec lost it (`empty_section`), it is made as the legacy makes it, from the
    /// title of the section.
    pub(crate) fn card_section_empty_line(&self, menu: &Menu, nth: usize, empty_section: Option<&str>) -> Option<String> {
        let (extension, section) = self.files_section(menu, nth)?;
        self.card_files_of(extension).next().is_none().then(|| {
            empty_section.map(str::to_string).unwrap_or_else(|| format!("{section} - No files"))
        })
    }

    /// A file of the list is chosen: the card host runs what it holds as a request of the
    /// host. The file is read whole and a `.psbt` gets `sign ` before it unless it starts
    /// with it (`get_data`, src/hosts/sd.py:53-60); from there it is the request of any
    /// host, through the same screens. The list is done with the choice: the request
    /// opens over the main menu, where the legacy's coroutine of the menu goes on from
    /// its loop, and no way comes back to the list. `Err` is the line of the legacy for
    /// what went wrong before a screen was shown.
    pub(crate) fn card_open(&mut self, path: &str) -> Result<Snapshot, String> {
        let name = path.to_string();
        let bytes = Zeroizing::new(match self.storage.read(&name) {
            // the file is gone since the list: the legacy raises before its menu
            // (src/hosts/sd.py:80-82), as the row of the spec says
            Ok(bytes) => bytes,
            Err(StorageError::NotFound) => return Err(host_error("No matching files found on the SD card")),
            Err(failed) => return Err(unexpected(&failed)),
        });
        let request = Zeroizing::new(String::from_utf8_lossy(&bytes).into_owned());
        let request = if name.ends_with(".psbt") && !bytes.starts_with(b"sign ") {
            let mut said = String::from("sign ");
            said.push_str(&request);
            Zeroizing::new(said)
        } else {
            request
        };
        self.stack.pop();
        self.card_files.clear();
        self.vars.remove("payload");
        self.state = String::from("menu.main");
        let kept = self.trace.len();
        let first = self.host_begin(&request);
        self.sd_file = Some(name);
        // The screens of a request of the card are screens, not popups
        // (`process_host_request(stream, popup=False)`, src/specter.py:385)
        self.as_popup = false;
        if first.is_some() {
            self.trace.truncate(kept);
            return Ok(self.emit());
        }
        // a request with no screen is answered at once
        self.card_answer_end().map(|shown| shown.unwrap_or_else(|| self.emit()))
    }

    /// The request of a file of the card is over: what the app answered goes where the
    /// main menu of the legacy sends it (src/specter.py:385-387). An error is the alert
    /// of the host, `success` and a cancel go nowhere, and anything else is an answer
    /// the card gets. `Ok(None)` where nothing is to be shown.
    pub(crate) fn card_answer_end(&mut self) -> Result<Option<Snapshot>, String> {
        let Some(file) = self.sd_file.clone() else {
            return Ok(None);
        };
        let Some(answer) = self.host_result.clone() else {
            self.sd_file = None;
            return Ok(None);
        };
        if answer == CANCELLED || answer == SUCCESS {
            self.sd_file = None;
            return Ok(None);
        }
        if let Some(message) = answer.strip_prefix("error: ") {
            self.sd_file = None;
            return Err(host_error(message));
        }
        self.card_send(&file, &answer)
    }

    /// The answer the card gets, as `send_data` puts it there (src/hosts/sd.py:114-142):
    /// under the name the legacy gives the file; asked of the user first where a file of
    /// that name is there already, and then the prompt that tells of the write.
    fn card_send(&mut self, file: &str, answer: &str) -> Result<Option<Snapshot>, String> {
        // the name is made before the card is asked for it (`new_fname`, :120)
        let fingerprint = self.fingerprint().map_err(crate::saves::raised)?;
        let name = completed_name(file, &fingerprint);
        let answer = Zeroizing::new(answer.to_string());
        match self.storage.exists(&name) {
            Ok(true) => {
                self.set("file", Var::Str(name.clone()));
                self.sd_answer = Some((name, answer));
                self.spec.states.insert(OVERWRITE.into(), overwrite_prompt());
                Ok(Some(self.enter(OVERWRITE, 1, "", None)))
            }
            Ok(false) => {
                // the write raises in the legacy where the card fails: an error it did not expect
                self.storage.write(&name, answer.as_bytes()).map_err(|failed| {
                    self.sd_file = None;
                    unexpected(&failed)
                })?;
                self.card_saved(&name, &answer)
            }
            Err(StorageError::Absent) => {
                self.sd_file = None;
                Err(not_inserted())
            }
            Err(failed) => {
                self.sd_file = None;
                Err(unexpected(&failed))
            }
        }
    }

    /// The answer is written: the prompt of the legacy tells of the file and offers the
    /// code of what was saved (src/hosts/sd.py:128-141). `file` is the name the message
    /// shows and `payload` what the rows of the prompt read.
    fn card_saved(&mut self, name: &str, answer: &str) -> Result<Option<Snapshot>, String> {
        self.set("file", Var::Str(name.to_string()));
        self.set("payload", Var::Str(answer.to_string()));
        self.set_signed_psbt(code_bytes(answer));
        Ok(Some(self.enter(SAVED, 1, "", None)))
    }

    /// The user answers the prompt about the file that is there already: `Cancel` leaves
    /// the file as it is and shows nothing more, as the `return` of the legacy does
    /// (src/hosts/sd.py:125-126); `Confirm` writes over it and goes on to the prompt.
    pub(crate) fn card_overwrite_answered(&mut self, confirm: bool) -> Result<Snapshot, String> {
        // nothing asked of (a model set on the prompt by hand): nothing is written
        let Some((name, answer)) = self.sd_answer.take() else {
            self.card_answer_left();
            return Ok(self.enter("menu.main", 1, "", None));
        };
        if !confirm {
            self.card_answer_left();
            return Ok(self.enter("menu.main", 1, "", None));
        }
        match self.storage.write(&name, answer.as_bytes()) {
            // the open or the write raised in the legacy: an error it did not expect
            Err(failed) => Err(unexpected(&failed)),
            Ok(()) => self.card_saved(&name, &answer).map(|shown| shown.expect("the prompt is shown after the write")),
        }
    }

    /// The last screen of the review of a transaction the card brought is not the alert
    /// of the way over USB: the wallet signs with the confirmation the user gave, the
    /// request is over, and the card host saves the answer at once (src/specter.py:387).
    /// Nothing of the alert is shown. A refusal of the wallet is the line of the host.
    pub(crate) fn card_sign_end(&mut self) -> Result<Snapshot, String> {
        self.sign_reviewed();
        self.words_leave_with_their_screens();
        self.leave_request();
        // where the legacy stands meanwhile: the screen under the request, not shown
        if let Some(under) = self.stack.pop() {
            self.state = under;
        }
        self.as_popup = false;
        Ok(self.card_answer_end()?.unwrap_or_else(|| self.emit()))
    }

    /// An error ends the way of the card host as an exception ends the way of the legacy:
    /// the alert of the error, and the way back is gone (src/specter.py:204-218).
    pub(crate) fn card_alert(&mut self, line: &str) -> Snapshot {
        self.leave_request();
        self.sd_file = None;
        self.sd_answer = None;
        self.stack.clear();
        self.enter("error", 1, "", Some(line))
    }

    /// The answer the card got is let go of: the prompt that told of it or the code of
    /// it is left, and what was saved is nobody's here any more.
    pub(crate) fn card_answer_left(&mut self) {
        self.sd_file = None;
        self.sd_answer = None;
        self.vars.remove("payload");
    }

    /// Nothing is the card host's: a request of another host begins, the device is wiped
    /// or the card is another one.
    pub(crate) fn card_forget(&mut self) {
        self.sd_file = None;
        self.sd_answer = None;
    }
}
