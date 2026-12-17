//! The smartcard behind the seam: no row of the keystore's menu ends on a success without a
//! card that answers, a card that is recorded answers what was recorded and nothing else, and
//! the port says where it does not pack or read what the card holds (#137).
//!
//! The legacy reads the card in `check_card` and in every flow of `storage_menu`
//! (src/keystore/memorycard.py:279-332, :359-446). Before the seam each of these rows went on
//! to its alert with no card anywhere.

mod support {
    include!("support/commands.rs");
}
use specte_model::*;
use std::sync::{Arc, Mutex};
use support::*;

fn recorded(spec: &Spec) -> Box<dyn Crypto> {
    Box::new(VectorCrypto::new(spec))
}

fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

const SAVE: &str = "Save key to the card";
const LOAD: &str = "Load key from the card";
const DELETE: &str = "Delete key from the card";
const INFO: &str = "Get card info";

/// An unlocked device on the menu of its smartcard, with `card` in its reader when it is
/// given one, and none otherwise: the keystore of the device is the smartcard's, as
/// `to_card_switch` makes it.
fn at_the_card(card: Option<Box<dyn Smartcard>>) -> Model {
    let mut model = at(Place::Unlocked, &recorded, clock);
    if let Some(card) = card {
        model.set_smartcard(card);
    }
    model.vars.insert(
        "keystore.storage_button".to_string(),
        Var::Str("Smartcard storage".into()),
    );
    tap(&mut model, "Settings");
    tap(&mut model, "Smartcard storage");
    assert_eq!(model.state, "storage.smartcard");
    model
}

/// What the device shows: its state, and the title and the message of its screen.
fn shown(model: &Model) -> (String, String, String) {
    let snap = model.snapshot();
    (model.state.clone(), snap.title, snap.message)
}

fn screen(state: &str, title: &str, message: &str) -> (String, String, String) {
    (state.into(), title.into(), message.into())
}

/// The screen of an error for a line of the port: the title and the message it names; for the
/// line the legacy answers its host with (`Unknown error`), the alert it gives an error it did
/// not expect (`handle_exception`, src/specter.py:149-154): `Error!`, and the reason.
fn alert_screen(title: &str, message: &str) -> (String, String, String) {
    if title == "Unknown error" {
        screen(
            "error",
            "Error!",
            &format!("Something unexpected happened...\n\n{message}"),
        )
    } else {
        screen("error", title, message)
    }
}

/// The lines the journal has of the smartcard.
fn lines_of_the_card(model: &Model) -> Vec<(&'static str, &'static str, String)> {
    model
        .fallbacks()
        .into_iter()
        .filter(|line| line.asked.starts_with("smartcard"))
        .map(|line| (line.kind.name(), line.asked, line.what))
        .collect()
}

/// A card for the tests that answers what it is told, behind handles the test keeps.
#[derive(Clone, Default)]
struct Told {
    /// Whether a card is in the reader.
    there: bool,
    /// How every call but `present` fails.
    fails: Option<SmartcardError>,
    /// What the card holds.
    held: Arc<Mutex<Vec<u8>>>,
    /// Every `save_secret` the model asked for, taken or refused.
    writes: Arc<Mutex<Vec<Vec<u8>>>>,
    /// What `read_key` answers; `None` reads nothing, as a stand-in does.
    reads: Option<Result<Option<String>, SmartcardError>>,
    /// What `save_key` does once it has the words: `None` packs nothing, as a stand-in
    /// does; `Some(said)` packs and answers `said`.
    packs: Option<Result<(), SmartcardError>>,
    /// Every `save_key` the model asked for: the words of the wallet and the form.
    saves: Arc<Mutex<Vec<(String, bool)>>>,
}

impl Told {
    /// A card that is in the reader and holds `holds`.
    fn holding(holds: &[u8]) -> Told {
        Told {
            there: true,
            held: Arc::new(Mutex::new(holds.to_vec())),
            ..Told::default()
        }
    }

    fn taken(&self, fails: SmartcardError) -> Told {
        Told {
            fails: Some(fails),
            ..self.clone()
        }
    }

    /// A card that answers `read_key` with `answer`.
    fn reading(self, answer: Result<Option<String>, SmartcardError>) -> Told {
        Told {
            reads: Some(answer),
            ..self
        }
    }

    /// A card that packs the key it is asked to save.
    fn packing(self) -> Told {
        Told {
            packs: Some(Ok(())),
            ..self
        }
    }

    /// A card that is asked for the words of the save and refuses them with `said`.
    fn refusing_save(self, said: SmartcardError) -> Told {
        Told {
            packs: Some(Err(said)),
            ..self
        }
    }

    fn saves(&self) -> Vec<(String, bool)> {
        self.saves.lock().expect("the saves").clone()
    }

    fn held(&self) -> Vec<u8> {
        self.held.lock().expect("the card").clone()
    }

    fn writes(&self) -> Vec<Vec<u8>> {
        self.writes.lock().expect("the writes").clone()
    }
}

impl Smartcard for Told {
    fn present(&mut self) -> bool {
        self.there
    }

    fn fingerprint(&mut self) -> Result<String, SmartcardError> {
        match &self.fails {
            Some(refused) => Err(refused.clone()),
            None if self.there => Ok(String::from(J3R180_HEXID)),
            None => Err(SmartcardError::Absent),
        }
    }

    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError> {
        match &self.fails {
            Some(refused) => Err(refused.clone()),
            None if self.there => Ok(self.held()),
            None => Err(SmartcardError::Absent),
        }
    }

    fn save_secret(&mut self, data: &[u8]) -> Result<(), SmartcardError> {
        self.writes.lock().expect("the writes").push(data.to_vec());
        match &self.fails {
            Some(refused) => Err(refused.clone()),
            None if self.there => {
                *self.held.lock().expect("the card") = data.to_vec();
                Ok(())
            }
            None => Err(SmartcardError::Absent),
        }
    }

    fn save_key(
        &mut self,
        words: &mut dyn FnMut() -> Result<String, String>,
        encrypted: bool,
    ) -> Result<(), SmartcardError> {
        let Some(answer) = self.packs.clone() else {
            return Err(SmartcardError::Failed(String::from(
                "the port makes no data for this save",
            )));
        };
        let words = words().map_err(SmartcardError::Failed)?;
        self.saves
            .lock()
            .expect("the saves")
            .push((words, encrypted));
        answer
    }

    fn read_key(&mut self) -> Result<Option<String>, SmartcardError> {
        self.reads.clone().unwrap_or(Ok(None))
    }
}

/// The virtual card as it is today: there, without the applet of the legacy. Its SELECT is
/// refused (`6A82`) and the key is not answered (`6D00`): `rust/board/tools/test_card_record.py`.
const VIRTUAL_CARD: &str = r#"{"card":{"atr":"3B858131FE458073C8211084","reader":"vJavaCard sim 00 00"},"exchanges":[{"name":"select the applet of the legacy keystore","request":"00A4040006B00B5111CB01","response":"","sw":"6A82"},{"name":"the public key of the card, in the clear","request":"B0B20000","response":"","sw":"6D00"}]}"#;

/// No card: the legacy waits for one on save, load and delete (`check_card`), its applet
/// raises on info, and no row sets anything. Before the seam these were the prompts
/// `card_encrypt` and `card_delete`, and the alerts `card_key_loaded` and `card_info`.
#[test]
fn without_a_card_no_row_of_the_smartcard_ends_on_a_success() {
    // the model by default has no smartcard, and the menu knows it
    let model = at_the_card(None);
    assert_eq!(
        model.vars.get("card_inserted"),
        Some(&Var::Bool(false)),
        "no card is in"
    );
    assert_eq!(
        model.str_var("card hexid"),
        "",
        "and no fingerprint is shown"
    );

    let waits = screen(
        "progress.card_wait",
        "Smartcard is not inserted",
        "Please insert the smartcard...",
    );
    for row in [SAVE, LOAD] {
        let mut model = at_the_card(None);
        tap(&mut model, row);
        assert_eq!(shown(&model), waits, "{row}: the legacy waits for the card");
        assert!(
            model.snapshot().buttons.is_empty(),
            "{row}: the screen of the wait has no button"
        );
    }

    // delete asks the user first, and the card at the confirm
    let mut model = at_the_card(None);
    tap(&mut model, DELETE);
    assert_eq!(
        model.state, "prompt.card_delete",
        "the legacy asks before it deletes"
    );
    tap(&mut model, "Confirm");
    assert_eq!(
        model.state, "progress.card_wait",
        "the card is asked at the confirm"
    );
    assert_eq!(
        model.vars.get("key_saved"),
        Some(&Var::Bool(false)),
        "and nothing of the row is set: key_saved was false and stays so"
    );

    // info reads the card before it shows anything, and without `check_card`: the exception
    // the applet raises, written as the legacy shows one it did not expect
    let mut model = at_the_card(None);
    tap(&mut model, INFO);
    assert_eq!(
        shown(&model),
        alert_screen("Unknown error", "Card is not present")
    );
    // the journal says the card was a stand-in: once, when the model asked whether one is in
    assert_eq!(
        lines_of_the_card(&model),
        [("placeholder", "smartcard", String::from("no card"))]
    );
}

/// The card of the fixture: it is there, it has the applet and the key of the transcript, and
/// nothing inside the secure channel was ever recorded. Every row that needs the channel is
/// refused, never answered with a made-up shape.
#[test]
fn the_recorded_card_is_the_card_of_the_transcript_and_nothing_more() {
    let mut card = RecordedSmartcard::j3r180();
    assert_eq!(
        (card.atr.as_str(), card.reader.as_str()),
        (
            "3BD518FF8191FE1FC38073C821100A",
            "Gemalto PC Twin Reader (BCF852F0) 00 00"
        )
    );
    assert!(card.present());
    assert_eq!(
        card.applet
            .as_ref()
            .map(|applet| (applet.pubkey.len(), applet.pubkey[0])),
        Some((65, 4))
    );
    assert_eq!(card.fingerprint(), Ok(String::from(J3R180_HEXID)));
    assert_eq!(card.secret(), Err(SmartcardError::Unrecorded));
    assert_eq!(card.save_secret(b"a key"), Err(SmartcardError::Unrecorded));
    assert_eq!(
        lines_of_the_card(&Model::with_smartcard(
            Spec::load(),
            "boot",
            Default::default(),
            clock(),
            recorded(&Spec::load()),
            Box::new(AbsentCard::new()),
            Box::new(card)
        )),
        [
            ("recorded", "smartcard", String::from("a recorded card")),
            (
                "recorded",
                "smartcard.fingerprint",
                String::from(J3R180_HEXID)
            )
        ]
    );

    fn fresh() -> Model {
        at_the_card(Some(Box::new(RecordedSmartcard::j3r180())))
    }
    let model = fresh();
    assert_eq!(
        model.vars.get("card_inserted"),
        Some(&Var::Bool(true)),
        "the card of the transcript is in"
    );
    assert_eq!(
        model.str_var("card hexid"),
        J3R180_HEXID,
        "the menu shows the fingerprint of the card"
    );

    // what was not recorded is refused with the line that says so
    let unrecorded = alert_screen(
        "Unknown error",
        "the transcript of the card holds no answer for this call",
    );
    let mut model = fresh();
    tap(&mut model, SAVE);
    assert_eq!(
        shown(&model),
        unrecorded,
        "save asks what the card holds first"
    );
    let mut model = fresh();
    tap(&mut model, LOAD);
    assert_eq!(shown(&model), unrecorded, "load reads the card");
    let mut model = fresh();
    tap(&mut model, DELETE);
    tap(&mut model, "Confirm");
    assert_eq!(
        shown(&model),
        unrecorded,
        "delete writes to the card: no key is said deleted"
    );
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(false)));
    let mut model = fresh();
    tap(&mut model, INFO);
    assert_eq!(shown(&model), unrecorded, "info reads the card");
}

/// A transcript whose SELECT was refused is a card without the applet, as the virtual card is
/// today: there, and everything the keystore does with it is what `check_card` says when it
/// cannot select the applet.
#[test]
fn a_transcript_without_the_applet_is_a_card_that_cannot_be_selected() {
    let mut card =
        RecordedSmartcard::from_transcript(VIRTUAL_CARD).expect("a transcript of the card");
    assert_eq!((card.present(), card.applet.is_none()), (true, true));
    assert_eq!(card.fingerprint(), Err(SmartcardError::NoApplet));
    assert_eq!(card.secret(), Err(SmartcardError::NoApplet));
    assert_eq!(card.save_secret(&[]), Err(SmartcardError::NoApplet));

    let mut model = at_the_card(Some(Box::new(card)));
    assert_eq!(
        model.vars.get("card_inserted"),
        Some(&Var::Bool(true)),
        "the card is in"
    );
    assert_eq!(
        model.str_var("card hexid"),
        "",
        "and shows no fingerprint: the applet is not there to give one"
    );
    tap(&mut model, LOAD);
    assert_eq!(
        shown(&model),
        screen("error", "Keystore error", "Failed to select the applet")
    );
}

/// A card that is there and answers is asked, and what the port cannot do yet is said: the
/// delete is whole, the save and the load end on the line that says the port makes no data
/// for the card and reads none from it, and nothing is written.
#[test]
fn a_card_that_answers_is_asked_and_the_port_refuses_what_it_cannot_do_yet() {
    // delete: the empty write of the legacy, and nothing else
    let card = Told::holding(b"a key");
    let mut model = at_the_card(Some(Box::new(card.clone())));
    tap(&mut model, DELETE);
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "alert.card_key_deleted");
    tap(&mut model, "OK");
    assert_eq!(
        model.vars.get("key_saved"),
        Some(&Var::Bool(false)),
        "the row says the key is gone"
    );
    assert_eq!(
        card.writes(),
        vec![Vec::<u8>::new()],
        "one write, and it is the empty one"
    );
    assert_eq!(
        card.held(),
        Vec::<u8>::new(),
        "the card holds nothing after it"
    );

    // save: the card is asked what it holds, for the prompt the legacy shows there; then the
    // port makes no data for the card
    let card = Told::holding(b"a key");
    let mut model = at_the_card(Some(Box::new(card.clone())));
    tap(&mut model, SAVE);
    assert_eq!(
        model.state, "prompt.card_overwrite",
        "the card holds a key: the legacy asks before it writes"
    );
    tap(&mut model, "Continue");
    assert_eq!(model.state, "prompt.card_encrypt");
    tap(&mut model, "Encrypt");
    assert_eq!(
        shown(&model),
        alert_screen("Unknown error", "the port makes no data for this save")
    );
    assert_eq!(card.held(), b"a key".to_vec(), "nothing was written");
    assert!(
        card.writes().is_empty(),
        "and nothing was asked of the card"
    );
    assert_eq!(
        model.vars.get("key_saved"),
        Some(&Var::Bool(false)),
        "no success was set"
    );

    // a card that holds nothing: the other prompt, and the same line
    let card = Told::holding(b"");
    let mut model = at_the_card(Some(Box::new(card.clone())));
    tap(&mut model, SAVE);
    assert_eq!(
        model.state, "prompt.card_encrypt",
        "an empty card is not asked about overwriting"
    );
    tap(&mut model, "Keep as plain text");
    assert_eq!(model.state, "error");
    assert!(card.writes().is_empty());

    // load: nothing on the card is the error of the legacy, and something on it is what the
    // port cannot read yet
    let mut model = at_the_card(Some(Box::new(Told::holding(b""))));
    tap(&mut model, LOAD);
    assert_eq!(
        shown(&model),
        screen("error", "Keystore error", "Key is not saved")
    );
    let mut model = at_the_card(Some(Box::new(Told::holding(b"a key"))));
    tap(&mut model, LOAD);
    assert_eq!(
        shown(&model),
        alert_screen(
            "Unknown error",
            "the port cannot read what the card holds yet"
        ),
        "and the alert that loads the key is never reached"
    );

    // info: the fingerprint the legacy shows, on the screen of the spec
    let mut model = at_the_card(Some(Box::new(Told::holding(b"a key"))));
    tap(&mut model, INFO);
    assert_eq!(model.state, "alert.card_info");
    assert_eq!(model.str_var("hexid"), J3R180_HEXID);
}

/// A card that is there and does not answer gives the line of the legacy, and no success.
#[test]
fn a_card_that_does_not_answer_gives_the_line_of_the_legacy() {
    for (fails, title, message) in [
        (
            SmartcardError::Unreachable,
            "Keystore error",
            "Failed to communicate with the card.",
        ),
        (
            SmartcardError::NoApplet,
            "Keystore error",
            "Failed to select the applet",
        ),
        (
            SmartcardError::Refused(String::from("0501")),
            "Unknown error",
            "the card answered 0501",
        ),
    ] {
        for row in [LOAD, INFO] {
            let mut model =
                at_the_card(Some(Box::new(Told::holding(b"a key").taken(fails.clone()))));
            tap(&mut model, row);
            assert_eq!(
                shown(&model),
                alert_screen(title, message),
                "{row}, the card {fails:?}"
            );
        }
        let mut model = at_the_card(Some(Box::new(Told::holding(b"a key").taken(fails.clone()))));
        tap(&mut model, SAVE);
        assert_eq!(
            shown(&model),
            alert_screen(title, message),
            "save, the card {fails:?}"
        );
        assert_eq!(
            model.vars.get("key_saved"),
            Some(&Var::Bool(false)),
            "nothing of the row was set"
        );
    }
}

/// The way to another smartcard is the keystore's lock and the PIN pad, as before: the card
/// is not asked there, and nothing of the seam changed that way (`session_authz` walks it).
#[test]
fn the_way_to_another_smartcard_still_closes_the_device_without_asking_the_card() {
    let card = Told::holding(b"a key");
    let writes = card.writes.clone();
    let mut model = at(Place::Unlocked, &recorded, clock);
    model.set_smartcard(Box::new(card));
    to_card_switch(&mut model);
    assert_eq!(model.state, "prompt.card_switch");
    assert!(!model.host_closed());
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.enter");
    assert!(model.host_closed());
    assert!(
        writes.lock().expect("the writes").is_empty(),
        "nothing was written to the card"
    );
    pin(&mut model, PIN);
    assert!(!model.host_closed(), "the PIN opens the device again");
}

/// A card that packs and reads what the legacy does is asked by the rows: the save takes the
/// phrase of the wallet in the form the button said and answers the row, so that what the
/// row sets is set; the load takes the words the card gives into the wallet. A refusal of
/// either is the line of the legacy for it, and nothing is set.
#[test]
fn a_card_that_packs_and_reads_as_the_legacy_does_is_asked_by_the_rows() {
    // save: the words of the wallet and the form of the button go to the card
    let card = Told::holding(b"").packing();
    let mut model = at_the_card(Some(Box::new(card.clone())));
    tap(&mut model, SAVE);
    tap(&mut model, "Encrypt");
    assert_eq!(model.state, "alert.card_saved");
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(true)));
    assert_eq!(model.vars.get("encrypted"), Some(&Var::Bool(true)));
    let plain = Told::holding(b"").packing();
    let mut model = at_the_card(Some(Box::new(plain.clone())));
    tap(&mut model, SAVE);
    tap(&mut model, "Keep as plain text");
    assert_eq!(model.state, "alert.card_saved");
    assert_eq!(model.vars.get("encrypted"), Some(&Var::Bool(false)));
    // the recorded wallet of the stories gives the empty phrase; the form is the button's
    assert_eq!(card.saves(), vec![(String::new(), true)]);
    assert_eq!(plain.saves(), vec![(String::new(), false)]);

    // a card that refuses the save: its line, and nothing of the row is set
    for (fails, title, message) in [
        (
            SmartcardError::Refused(String::from("0501")),
            "Unknown error",
            "the card answered 0501",
        ),
        (
            SmartcardError::Failed(String::from("Invalid padding")),
            "Unknown error",
            "Invalid padding",
        ),
        (SmartcardError::Failed(String::new()), "Unknown error", ""),
        (
            SmartcardError::Keystore(String::from("Key is not saved")),
            "Keystore error",
            "Key is not saved",
        ),
    ] {
        let mut model = at_the_card(Some(Box::new(Told::holding(b"").refusing_save(fails))));
        tap(&mut model, SAVE);
        assert_eq!(
            model.state, "prompt.card_encrypt",
            "the card is asked for the words only at the save"
        );
        tap(&mut model, "Encrypt");
        assert_eq!(shown(&model), alert_screen(title, message));
        assert_eq!(
            model.vars.get("key_saved"),
            Some(&Var::Bool(false)),
            "nothing of the row was set"
        );
    }

    // load: the words of the card are what the wallet is given
    let words = String::from("zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong");
    let mut model = at_the_card(Some(Box::new(
        Told::holding(b"a key").reading(Ok(Some(words))),
    )));
    tap(&mut model, LOAD);
    assert_eq!(
        model.state, "alert.card_key_loaded",
        "the card gave words: the alert of the legacy is reached"
    );
    tap(&mut model, "OK");
    assert_eq!(
        model.vars.get("mnemonic_loaded"),
        Some(&Var::Bool(true)),
        "and the words were loaded"
    );
    // a card that refuses the read: its line, and the alert is never reached
    let other = String::from("Looks like stored data is created on a different device.");
    for (said, title, message) in [
        (
            Err(SmartcardError::Keystore(other.clone())),
            "Keystore error",
            other.as_str(),
        ),
        (
            Err(SmartcardError::Failed(String::from("Invalid padding"))),
            "Unknown error",
            "Invalid padding",
        ),
        (
            Ok(None),
            "Unknown error",
            "the port cannot read what the card holds yet",
        ),
    ] {
        let mut model = at_the_card(Some(Box::new(Told::holding(b"a key").reading(said))));
        tap(&mut model, LOAD);
        assert_eq!(shown(&model), alert_screen(title, message));
    }
}
