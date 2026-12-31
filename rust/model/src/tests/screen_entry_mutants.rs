//! The tests that kill the mutants of `screen_entry.rs` (SPECTER-DIFF-FUZZ, specte-rs#442):
//! the plan is `docs/research/experiments/2026-12-31-diff-fuzz-mutants/kill-plan.md`, and the
//! comment of a test names the rows of the plan it observes, by mutant id (line, column and
//! operator, as `tools/research/mutate_model.py` writes them). Written where nothing could be
//! run: the HP verifies that each passes on the unmutated tree and kills its mutants.

use super::*;

/// The left arrow of a keypad (LVGL SYMBOL.LEFT): the key that takes the last character.
const LEFT: &str = "\u{F053}";
/// The close key of a keypad (LVGL SYMBOL.CLOSE): on a derivation screen it empties the entry,
/// on a masked pad it starts the entry over; on a numeric screen it is no key (the pad's last
/// glyph is the OK).
const CLOSE: &str = "\u{F00D}";

/// The model on `state`, the recorded answers of the spec behind it, and a clock that stands
/// still: two models made this way draw the same shuffled pad.
fn on(state: &str) -> Model {
    on_with(state, BTreeMap::new())
}

/// The model on `state` with `vars` behind it, the clock standing still.
fn on_with(state: &str, vars: BTreeMap<String, Var>) -> Model {
    Model::with_clock(Spec::load(), state, vars, Box::new(FixedClock(1)))
}

/// A key of the keypad is tapped: what `Model::act` answers.
fn key(model: &mut Model, k: &str) -> Result<Snapshot, String> {
    model.act(&Action::Key(k.to_string()))
}

/// Types `d` the way a device feeds a tap on a digit (the `digits` command).
fn digits(model: &mut Model, d: &str) {
    model
        .act(&Action::Digits(d.to_string()))
        .expect("the digits command is taken on every screen");
}

/// The model on `state` after `keys` were tapped one after the other, and what it holds.
fn typed_after(state: &str, keys: &[&str]) -> (Model, String) {
    let mut model = on(state);
    for k in keys {
        key(&mut model, k).unwrap_or_else(|e| panic!("{state}: the key {k:?} is taken: {e}"));
    }
    let typed = model.typed();
    (model, typed)
}

/// The text areas a screen draws: their text and whether they are masked.
fn areas_of(model: &Model) -> Vec<(String, bool)> {
    snapshot_widgets(&model.spec, model, &model.snapshot())
        .areas
        .into_iter()
        .map(|a| (a.text, a.masked))
        .collect()
}

/// Whether a key of a keypad is one of its digits.
fn is_digit(k: &str) -> bool {
    !k.is_empty() && k.chars().all(|c| c.is_ascii_digit())
}

/// A wallet whose card holds a PIN with two of its three tries left; everything else is what
/// the [`Bound`] wallet answers. `card_pin_tries` is what the boot of `enter` reads, and no
/// wallet of the crate answers it with a PIN.
struct Card(Bound);

impl Crypto for Card {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.0.answer(command, args, network)
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.0.sign_message(request, network)
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.0.show_message(request, network)
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.0.wallet_address(wallet, index, branch, network)
    }
    fn show_address(&self, command: &str, args: &str, network: &str) -> Result<Option<ShownAddress>, String> {
        self.0.show_address(command, args, network)
    }
    fn slip77(&self) -> Result<String, String> {
        self.0.slip77()
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.0.check_wallet(name, descriptor)
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.0.add_wallet(name, descriptor)
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.0.rename_wallet(from, to)
    }
    fn remove_wallet(&mut self, name: &str) {
        self.0.remove_wallet(name)
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.0.generate(words)
    }
    fn phrase(&self) -> Result<String, String> {
        self.0.phrase()
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.0.load_mnemonic(words)
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.0.set_passphrase(passphrase)
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.0.mnemonic_is_valid(words)
    }
    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        self.0.load_kept(from)
    }
    fn unload(&mut self) {
        self.0.unload()
    }
    fn lock(&mut self) {
        self.0.lock()
    }
    fn unlock(&mut self) {
        self.0.unlock()
    }
    fn is_locked(&self) -> bool {
        self.0.is_locked()
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.0.review(psbt, network)
    }
    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.0.sign(sighash, confirmed)
    }
    fn cancel(&mut self) {
        self.0.cancel()
    }
    fn card_pin_tries(&mut self) -> Option<(u8, u8)> {
        Some((2, 3))
    }
}

/// A source of random bytes for a shuffled pad: the bytes it was made with, in order, and a
/// refusal past their end.
struct Bytes {
    bytes: Vec<u8>,
    at: usize,
}

impl Bytes {
    fn new(bytes: &[u8]) -> Self {
        Self {
            bytes: bytes.to_vec(),
            at: 0,
        }
    }
}

impl RandomBytes for Bytes {
    fn fill(&mut self, out: &mut [u8]) -> bool {
        if self.at + out.len() > self.bytes.len() {
            return false;
        }
        out.copy_from_slice(&self.bytes[self.at..self.at + out.len()]);
        self.at += out.len();
        true
    }
}

// --------------------------------------------------------------- enter ($pop, $pipeline, $self, error)

/// #1 `18:19`: `$pop` returns to the screen under it and takes that screen off the stack; a
/// named entry goes to its screen and leaves the stack as it was; a pop with nothing under
/// it lands on the main menu.
#[test]
fn a_pop_returns_under_the_screen_and_only_a_pop_pops() {
    let mut model = on("numeric.account");
    model.stack.push("menu.main".into());
    let snap = model.enter("numeric.account", 1, "", None);
    assert_eq!(snap.state, "numeric.account");
    assert_eq!(model.stack, vec!["menu.main".to_string()], "a named entry does not pop");
    let snap = model.enter("$pop", 1, "", None);
    assert_eq!(snap.state, "menu.main", "the pop returns under the screen");
    assert!(model.stack.is_empty(), "and takes that screen off the stack");
    let snap = model.enter("$pop", 1, "", None);
    assert_eq!(snap.state, "menu.main", "a pop with nothing under it lands on the main menu");
}

/// #2 `28:25`: a closed popup is no popup. What "OK" on the last alert of a request does
/// (`close_host_popup`) uncovers a screen that is not a popup: `request_over` does not reset
/// the flag, only the pop does.
#[test]
fn a_closed_popup_is_no_popup() {
    let (mut model, _asked) = over("sign psbt-a");
    assert!(model.snapshot().popup, "the request stands over the menu as a popup");
    assert!(model.in_host_request());
    let snap = model.close_host_popup();
    assert_eq!(snap.state, "menu.main");
    assert!(!snap.popup, "the menu under the closed request is not a popup");
    assert!(!model.snapshot().popup);
    assert!(!model.in_host_request());
}

/// #3 `32:26`: `$pipeline` starts the pipeline it names (the first stage whose `when` holds is
/// shown, the rest wait for `next_stage`); no other entry starts one, whatever name it carries.
#[test]
fn a_pipeline_entry_starts_the_pipeline_and_no_other_entry_does() {
    let stages = |model: &Model| -> Vec<String> {
        model.spec.pipelines["tx.sign"]["stages"]
            .as_array()
            .expect("tx.sign lists its stages")
            .iter()
            .filter(|s| {
                s.get("when")
                    .map(|w| eval(w, &model.vars, &model.host_flags))
                    .unwrap_or(true)
            })
            .filter_map(|s| s["state"].as_str().map(str::to_string))
            .collect()
    };
    let mut model = on("menu.main");
    let snap = model.enter("numeric.account", 1, "tx.sign", None);
    assert_eq!(snap.state, "numeric.account", "a named entry is no pipeline");
    assert!(model.pipeline_stages.is_empty());
    let expected = stages(&model);
    assert!(
        expected.iter().any(|s| s == "tx.confirm"),
        "the confirmation is a stage of tx.sign"
    );
    let snap = model.enter("$pipeline", 1, "tx.sign", None);
    assert_eq!(snap.state, expected[0], "a pipeline entry shows its first stage whose when holds");
    assert_eq!(model.pipeline_stages, expected[1..].to_vec(), "and keeps the rest");
}

/// #4 `35:26`: `$self` shows the screen again — a masked entry starts empty at every showing,
/// as at the first — and a named entry goes where it is told.
#[test]
fn a_self_entry_shows_the_same_screen_again_and_a_named_entry_goes_there() {
    let mut model = on("pin.enter");
    digits(&mut model, "12");
    assert_eq!(model.typed(), "12");
    let snap = model.enter("$self", 1, "", None);
    assert_eq!(snap.state, "pin.enter");
    assert_eq!(model.typed(), "", "a masked entry starts empty at every showing");
    let snap = model.enter("numeric.account", 1, "", None);
    assert_eq!(snap.state, "numeric.account", "a named entry goes to its screen");
}

/// #5 `37:26`: an error entry names its title and its message (what stands before and after
/// `": "`); no other entry touches the two variables.
#[test]
fn an_error_entry_sets_its_title_and_message_and_no_other_entry_touches_them() {
    let mut model = on("menu.main");
    model.vars.insert("error_title".into(), Var::Str("kept title".into()));
    model.vars.insert("error_message".into(), Var::Str("kept message".into()));
    let snap = model.enter("menu.main", 1, "", None);
    assert_eq!(snap.state, "menu.main");
    assert_eq!(model.str_var("error_title"), "kept title", "a named entry is no error");
    assert_eq!(model.str_var("error_message"), "kept message");
    let snap = model.enter("error", 1, "", Some("Broken thing: why it broke"));
    assert_eq!(snap.state, "error");
    assert_eq!(model.str_var("error_title"), "Broken thing");
    assert_eq!(model.str_var("error_message"), "why it broke");
}

/// #6 `46:41`: an error the port did not expect — "Unknown error", or no text — is the alert
/// `Error!` of the legacy, "Something unexpected happened..." and the reason (`Specter.
/// handle_exception`, src/specter.py:125-156; src/hosts/usb.py:174-177); an error that carries
/// a name keeps it.
#[test]
fn an_unknown_error_is_the_alert_of_the_unexpected() {
    let mut model = on("menu.main");
    for text in [None, Some("Unknown error")] {
        let snap = model.enter("error", 1, "", text);
        assert_eq!(snap.state, "error");
        assert_eq!(model.str_var("error_title"), "Error!");
        assert_eq!(model.str_var("error_message"), "Something unexpected happened...\n\n");
    }
    model.enter("error", 1, "", Some("Broken: why"));
    assert_eq!(model.str_var("error_title"), "Broken");
    assert_eq!(model.str_var("error_message"), "why");
}

/// #7 `58:23`, #8 `60:47`, #9 `61:50`: the boot of a device whose card holds a PIN reads what
/// the card keeps: the PIN is set, it is the first boot, two of three tries are left; and the
/// first boot with tries behind it stands on the warning of the attempts (src/keystore/ram.py:
/// 278).
#[test]
fn the_boot_shows_the_tries_of_the_card() {
    let mut model = Model::with_crypto(
        Spec::load(),
        "boot",
        BTreeMap::new(),
        Box::new(FixedClock(1)),
        Box::new(Card(Bound::new().0)),
    );
    let snap = model.enter("boot", 1, "", None);
    assert!(matches!(model.vars.get("pin_set"), Some(Var::Bool(true))), "the PIN of the card is set");
    assert!(matches!(model.vars.get("first_boot"), Some(Var::Bool(true))), "the first boot");
    assert!(matches!(model.vars.get("attempts_left"), Some(Var::Int(2))));
    assert!(matches!(model.vars.get("attempts_max"), Some(Var::Int(3))));
    assert_eq!(snap.state, "alert.pin_attempts_warning");
}

/// #10 `73:28`: an automatic row runs from the state it is `from`, and from no other.
#[test]
fn an_automatic_row_runs_from_its_own_state_only() {
    let mut model = on("menu.main");
    let boot = model
        .spec
        .transitions
        .iter()
        .find(|t| t.from == "boot" && t.do_.as_deref() == Some("auto"))
        .cloned()
        .expect("the spec has the automatic rows of the boot");
    let mut row = boot;
    row.from = "numeric.account".into();
    row.to = Some("pin.enter".into());
    row.push = None;
    row.when = None;
    row.set.clear();
    model.spec.transitions.insert(0, row);
    let snap = model.enter("menu.main", 1, "", None);
    assert_eq!(snap.state, "menu.main", "a row of another screen does not run here");
    let snap = model.enter("numeric.account", 1, "", None);
    assert_eq!(snap.state, "pin.enter", "the automatic row of the screen runs by itself");
}

/// #11 `74:21`, #12 `74:31`, #13 `75:25`: only a row that is `auto` runs by itself, only from
/// its own screen, and only when its `when` holds. Entering a screen without an automatic row
/// stays on it whatever rows of clicks and keys the screen has (the PIN screen's first row is
/// a row to `$pop`).
#[test]
fn entering_a_screen_without_an_automatic_row_stays_there() {
    for state in ["pin.enter", "numeric.account", "menu.main"] {
        let mut model = on(state);
        let stack = model.stack.clone();
        let snap = model.enter(state, 1, "", None);
        assert_eq!(snap.state, state, "{state} has no automatic row and stays");
        assert_eq!(model.stack, stack, "{state}: nothing was pushed or popped");
    }
}

/// #13 `75:25`: the `when` of an automatic row gates it: a boot with a PIN set does not take
/// the row of a device without one, and with nothing of the first boot goes to the PIN.
#[test]
fn a_boot_with_a_pin_set_goes_straight_to_the_pin_screen() {
    let mut vars = BTreeMap::new();
    vars.insert("pin_set".to_string(), Var::Bool(true));
    let mut model = on_with("boot", vars);
    let snap = model.enter("boot", 1, "", None);
    assert_eq!(snap.state, "pin.enter");
}

// ------------------------------------------------------ text_row_buffer (the `text` row of a screen)

/// #14 `119:30`, #15 `119:39`, #16 `119:61`, #17 `123:40`, #18 `123:67`: the buffer of the
/// `text` row of a screen is read from that screen's own row — the row whose operation is
/// `set_from` the text — and a screen without such a row has none. The text rows are moved
/// behind every other row of their screen first: the first row of the screen is not one.
#[test]
fn the_text_row_names_the_buffer_of_its_own_screen() {
    fn buffer_of(row: &Transition) -> String {
        row.set
            .iter()
            .find(|s| s["op"] == "set_from" && s["from"] == "text")
            .and_then(|s| s["key"].as_str())
            .expect("a text row fills its buffer from the text")
            .to_string()
    }
    let spec = Spec::load();
    let rows: Vec<(String, String)> = spec
        .transitions
        .iter()
        .filter(|t| t.do_.as_deref() == Some("text"))
        .map(|t| (t.from.clone(), buffer_of(t)))
        .collect();
    assert!(rows.len() >= 2, "the spec has text rows on more than one screen");
    let mut model = Model::with_clock(spec, "menu.main", BTreeMap::new(), Box::new(FixedClock(1)));
    let (text, rest): (Vec<Transition>, Vec<Transition>) = model
        .spec
        .transitions
        .iter()
        .cloned()
        .partition(|t| t.do_.as_deref() == Some("text"));
    model.spec.transitions = rest;
    model.spec.transitions.extend(text);
    assert_eq!(model.text_row_buffer("menu.main"), None, "the main menu has no text row");
    for (state, buffer) in rows {
        assert_eq!(model.text_row_buffer(&state), Some(buffer), "the buffer of the text row of {state}");
    }
}

// --------------------------------------------------------------- key_taken (the keys of a screen)

/// #20 `149:25`, #21 `149:37`, #23 `155:22`, #24 `155:27`: a digit key of a keypad screen goes
/// into its entry; a digit is exactly one ASCII digit — a key of two characters that starts
/// with one is no digit and no key of the screen.
#[test]
fn a_digit_key_goes_into_the_entry_of_its_screen() {
    for state in ["numeric.account", "derivation.input"] {
        let (mut model, typed) = typed_after(state, &["5", "7"]);
        assert_eq!(typed, "57", "{state}");
        assert!(key(&mut model, "5x").is_err(), "{state}: a key of two characters is no digit");
        assert_eq!(model.typed(), "57", "{state}: nothing was pushed for it");
    }
}

/// #19 `148:36`, #27 `159:37`, #29 `163:37`: on a derivation screen `h` goes after a digit as
/// `h/`, and `/` after a digit or after an `h`; neither goes after the other's end
/// (`DerivationScreen.cb`, src/gui/screens/input.py:363-391).
#[test]
fn the_derivation_screen_takes_h_after_a_digit_and_slash_after_a_digit_or_an_h() {
    let (_model, typed) = typed_after("derivation.input", &["1", "/"]);
    assert_eq!(typed, "1/");
    let (_model, typed) = typed_after("derivation.input", &["1", "h", "h"]);
    assert_eq!(typed, "1h/", "a second h adds nothing after the slash the first one brought");
    let (mut model, typed) = typed_after("derivation.input", &["1", "h", "/", "2", "h", "/"]);
    assert_eq!(typed, "1h/2h/");
    let snap = key(&mut model, "/").expect("a key of the screen that changes nothing is taken all the same");
    assert_eq!(snap.state, "derivation.input", "the screen stays");
    assert_eq!(model.typed(), "1h/2h/", "a slash after a slash adds nothing");
}

/// #30 `164:56`, #31 `164:61`: a slash goes after a digit or after an `h` — an `h` that is the
/// first character included — and after nothing else.
#[test]
fn a_slash_goes_after_an_h_and_after_nothing_else() {
    let starts_with = |held: &str| -> Model {
        let mut vars = BTreeMap::new();
        vars.insert("account_input".to_string(), Var::Str(held.into()));
        on_with("derivation.input", vars)
    };
    for held in ["5", "5h", "h"] {
        let mut model = starts_with(held);
        key(&mut model, "/").expect("a slash after a digit or an h is taken");
        assert_eq!(model.typed(), format!("{held}/"), "after {held:?}");
    }
    for held in ["5x", "/", ""] {
        let mut model = starts_with(held);
        let snap = key(&mut model, "/").expect("a key of the screen that changes nothing is taken all the same");
        assert_eq!(model.typed(), held, "after {held:?} a slash adds nothing");
        assert_eq!(snap.state, "derivation.input");
    }
}

/// #24 `155:27`, #26 `159:30`, #28 `163:30`, #32 `167:30`: the numeric screen takes its digits,
/// its left arrow and its OK alone: `h`, `/` and the close key are keys of the derivation
/// screen and are refused here, the entry unchanged; the pad's last glyph is the OK, which
/// takes the number and leaves (`NumericScreen.cb`, src/gui/screens/input.py:448-465).
#[test]
fn the_numeric_screen_takes_neither_h_nor_slash_nor_the_clear_key() {
    let (mut model, typed) = typed_after("numeric.account", &["1", "2"]);
    assert_eq!(typed, "12");
    for foreign in ["h", "/", CLOSE] {
        assert!(key(&mut model, foreign).is_err(), "{foreign:?} is no key of the numeric screen");
        assert_eq!(model.typed(), "12", "and the entry stays");
    }
    let ok = model
        .theme_keys("numeric.account")
        .into_iter()
        .rev()
        .find(|k| !k.is_empty())
        .expect("the numeric pad has keys");
    assert_ne!(ok, CLOSE, "the OK of the numeric pad is not the close key");
    let snap = key(&mut model, &ok).expect("the OK key of the numeric screen takes the number and leaves");
    assert_ne!(snap.state, "numeric.account", "the OK key takes the number and leaves");
}

/// #25 `157:23`: the left arrow takes the last character of the entry; no other key that is
/// not a digit takes one. On an empty entry the left arrow changes nothing and is taken all the
/// same.
#[test]
fn the_left_arrow_takes_the_last_character_and_only_the_left_arrow_does() {
    let (mut model, typed) = typed_after("numeric.account", &["1", "2"]);
    assert_eq!(typed, "12");
    let snap = key(&mut model, LEFT).expect("the left arrow is taken");
    assert_eq!(snap.state, "numeric.account");
    assert_eq!(model.typed(), "1");
    assert!(key(&mut model, "x").is_err(), "no other key takes a character back");
    assert_eq!(model.typed(), "1");
    key(&mut model, LEFT).expect("taken");
    assert_eq!(model.typed(), "");
    key(&mut model, LEFT).expect("the left arrow on an empty entry is taken all the same");
    assert_eq!(model.typed(), "");
}

/// #33 `167:37`, #34 `170:20`: the close key empties the derivation entry and the screen
/// stays; a key that is not on the screen is left to the rows, which refuse it and change
/// nothing.
#[test]
fn the_clear_key_empties_the_derivation_entry_and_no_other_key_does() {
    let (mut model, typed) = typed_after("derivation.input", &["1", "2"]);
    assert_eq!(typed, "12");
    let snap = key(&mut model, CLOSE).expect("the close key is taken");
    assert_eq!(snap.state, "derivation.input", "the screen stays");
    assert_eq!(model.typed(), "", "the entry is emptied");
    digits(&mut model, "34");
    assert!(key(&mut model, "x").is_err(), "a key that is not on the screen is refused by the rows");
    assert_eq!(model.typed(), "34", "and changes nothing");
}

/// #21 `149:37`, #22 `150:20`: a screen without a keypad takes no key: nothing is written into
/// any buffer, and the rows decide — on the main menu they refuse every key.
#[test]
fn a_screen_without_a_keypad_takes_no_key() {
    let mut model = on("menu.main");
    let entry = model.str_var("account_input");
    for k in ["5", "h", LEFT, CLOSE] {
        assert!(key(&mut model, k).is_err(), "{k:?} is no key of the main menu");
    }
    assert_eq!(model.state, "menu.main");
    assert_eq!(model.str_var("account_input"), entry, "no entry was written on a screen without a keypad");
}

/// #35 `173:9`: a key the screen took answers `Ok` with the screen as it stands and the entry
/// changed; no row runs after it.
#[test]
fn a_taken_key_returns_ok_and_leaves_the_screen() {
    let mut model = on("numeric.account");
    let before = model.trace.len();
    let snap = key(&mut model, "5").expect("a digit is taken");
    assert_eq!(snap.state, "numeric.account");
    assert_eq!(model.typed(), "5");
    assert_eq!(model.trace.len(), before + 1, "one showing for the one key");
    let snap = key(&mut model, LEFT).expect("the left arrow is taken");
    assert_eq!(snap.state, "numeric.account");
    assert_eq!(model.typed(), "");
    let (mut model, _typed) = typed_after("derivation.input", &["1"]);
    let snap = key(&mut model, "h").expect("h after a digit is taken");
    assert_eq!(snap.state, "derivation.input");
    assert_eq!(model.typed(), "1h/");
}

// ----------------------------------------------------------------- show_screen (what a showing does)

/// No site of the tool, but the plant `pin-drawn-unmasked` of the tier and its invariant
/// `pin-unmasked`: a masked entry shows one mask character per character typed and no digit;
/// two entries of one length typed with different digits draw the same area (the pairing of
/// the masked pad); and it starts empty at every showing.
#[test]
fn the_mask_shows_one_character_per_digit_and_nothing_of_the_digits() {
    let mut ones = on("pin.enter");
    let mut nines = on("pin.enter");
    for d in ["1", "1", "1", "1"] {
        digits(&mut ones, d);
    }
    for d in ["9", "9", "9", "9"] {
        digits(&mut nines, d);
    }
    assert_eq!(ones.typed(), "1111");
    assert_eq!(nines.typed(), "9999");
    let mask = ones.spec.theme["layout"]["text_areas"]["pin"]["mask"]
        .as_str()
        .expect("the PIN area is masked")
        .to_string();
    let (drawn_ones, drawn_nines) = (areas_of(&ones), areas_of(&nines));
    assert!(!drawn_ones.is_empty(), "the PIN screen draws its entry");
    assert_eq!(drawn_ones, drawn_nines, "the area depends on how many were typed, not on which");
    for (text, masked) in &drawn_ones {
        assert!(*masked, "the entry of a PIN is masked");
        assert_eq!(text, &mask.repeat(4), "one mask character per character typed");
    }
    let snap = ones.enter("$self", 1, "", None);
    assert_eq!(snap.state, "pin.enter");
    assert_eq!(ones.typed(), "", "a masked entry starts empty at every showing");
    assert_eq!(areas_of(&ones), drawn_ones.iter().map(|(_, m)| (String::new(), *m)).collect::<Vec<_>>());
}

/// #37 `190:49`, #38 `194:34`, #39 `194:53`: a shuffled pad rolls its digits from the random
/// source and nothing else moves: the clear key and the blank keep their cells, and the tenth
/// digit goes behind the clear key (`shuffle_keys_from_bytes`; input.py:227-236). Every byte
/// zero takes the first of what is left, in sorted order.
#[test]
fn a_shuffled_pad_rolls_its_digits_and_keeps_the_clear_key_and_the_blank() {
    let spec = Spec::load();
    let crypto = Box::new(VectorCrypto::new(&spec));
    let mut model = Model::with_random_bytes(
        spec,
        "pin.enter",
        BTreeMap::new(),
        Box::new(FixedClock(1)),
        crypto,
        Box::new(MemoryCard::new()),
        Box::new(Bytes::new(&[0u8; 32])),
    );
    model.enter("$self", 1, "", None);
    let theme = model.theme_keys("pin.enter");
    let cells: Vec<usize> = (0..theme.len()).filter(|&i| is_digit(&theme[i])).collect();
    assert_eq!(cells.len(), 10, "ten digits on the PIN pad");
    let mut expected = theme.clone();
    for (n, &cell) in cells.iter().enumerate() {
        expected[cell] = char::from(b'0' + n as u8).to_string();
    }
    let pad = model.pad_keys("pin.enter");
    assert_eq!(pad, expected, "the digits in the cells of the digits, 0 to 8 in front and the 9 behind the clear key");
    for (i, k) in theme.iter().enumerate() {
        if !is_digit(k) {
            assert_eq!(pad[i], *k, "the cell {i} keeps its key");
        }
    }
}

/// #36 `190:46`: a keypad the theme does not shuffle shows the keys of the theme, whatever the
/// clock says, at the first showing and at the next.
#[test]
fn the_keys_of_an_unshuffled_keypad_are_the_theme_keys_whatever_the_clock() {
    for state in ["numeric.account", "derivation.input"] {
        for clock in [1u64, 2, 1_000_000_000] {
            let mut model = Model::with_clock(Spec::load(), state, BTreeMap::new(), Box::new(FixedClock(clock)));
            let theme = model.theme_keys(state);
            assert!(theme.len() >= 12, "{state} has a keypad");
            assert_eq!(model.pad_keys(state), theme, "{state} at clock {clock}");
            model.enter("$self", 1, "", None);
            assert_eq!(model.pad_keys(state), theme, "{state} shown again at clock {clock}");
        }
    }
}

// ------------------------------------------------------------------- start_pipeline, next_stage

/// #40 `227:40`: a pipeline runs its stages in order, those whose `when` holds; a stage
/// without a `when` always runs; after the last, a pipeline without an after ends on the alert
/// of the signed transaction. The pipeline is injected: the one pipeline of the spec names a
/// `when` on every one of its stages, so the mutant changes nothing a story sees.
#[test]
fn a_pipeline_runs_its_stages_whose_when_holds_and_one_without_a_when_always() {
    let mut model = on("menu.main");
    model.spec.pipelines.insert(
        "test.pipe".into(),
        serde_json::json!({"stages": [
            {"state": "numeric.account"},
            {"state": "numeric.account_start", "when": false},
            {"state": "pin.enter"},
        ]}),
    );
    let snap = model.enter("$pipeline", 1, "test.pipe", None);
    assert_eq!(snap.state, "numeric.account", "a stage without a when runs");
    assert_eq!(model.pipeline_stages, vec!["pin.enter".to_string()], "one whose when fails is skipped");
    assert_eq!(model.next_stage().state, "pin.enter");
    assert!(model.pipeline_stages.is_empty());
    assert_eq!(model.next_stage().state, "alert.tx_signed", "the end of a pipeline without an after");
}
