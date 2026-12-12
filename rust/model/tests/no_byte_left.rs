//! What the model leaves in the memory it used (`INV.no-byte-left`): the text of its
//! variables is wiped where it was when a variable is let go of, and what lets go of a
//! secret the model held (a wipe, the model itself) leaves no byte of it in a block let
//! go.
//!
//! The dump of the memory is `rust/crypto/tests/support/freed.rs`, which the tests of the
//! wallet and of the device have too (`rust/crypto/src/no_byte_left.rs`,
//! `rust/board/device/tests/no_byte_left.rs`): what this thread let go, as it was at that
//! moment, at its address. What is left on the stack, in the copy a caller kept of what it
//! handed the model (the text of an `Action`), and in the text of a screen once the device
//! drew it, is not read here.

mod freed {
    include!("../../crypto/tests/support/freed.rs");
}
#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

use freed::Freed;
use specte_model::*;
use std::collections::BTreeMap;

/// The words of a key, as the screens of the model hold them: not the test mnemonic of the
/// spec, which the spec holds in strings of its own that are let go with the model.
const WORDS: &str =
    "mirror paddle cabin tiger cabbage borrow basket loud damp tornado ketchup virgin";

/// A PIN no screen shows and no table of the spec holds.
const PIN: &str = "515279813462";

/// What the screen of the passphrase holds.
const PASSPHRASE: &str = "correct horse battery staple";

/// The secrets the dump is armed for.
const SECRETS: [&str; 3] = [PIN, PASSPHRASE, WORDS];

/// The variables that hold a secret here.
const HELD: [&str; 5] = [
    "pin",
    "pin_tmp",
    "passphrase",
    "recover_text",
    "new key words",
];

/// A model on `start` whose variables hold the PIN, the passphrase and the words of a key.
fn holding(start: &str) -> Model {
    let mut vars = BTreeMap::new();
    for (name, text) in [
        ("pin", PIN),
        ("pin_tmp", PIN),
        ("passphrase", PASSPHRASE),
        ("recover_text", WORDS),
    ] {
        vars.insert(name.to_string(), Var::Str(text.to_string()));
    }
    let mut model = Model::new(Spec::load(), start, vars);
    model
        .vars
        .insert("new key words".to_string(), Var::Str(WORDS.to_string()));
    model
}

/// Where the text of each variable named is, and how long it is, while the model holds it.
fn places(model: &Model, of: &[&str]) -> Vec<(usize, usize)> {
    of.iter()
        .map(|name| match model.vars.get(*name) {
            Some(Var::Str(text)) => (text.as_ptr() as usize, text.len()),
            held => panic!("{name} is not a string: {held:?}"),
        })
        .collect()
}

/// Keep what is let go from now on: a block that holds one of the secrets, or that is at
/// one of the addresses.
fn arm(addresses: &[usize]) {
    Freed::arm(&SECRETS.map(|secret| secret.as_bytes()), &[], addresses);
}

/// Each place was let go of, as zeros.
fn let_go_as_zeros(places: &[(usize, usize)]) {
    for (at, len) in places {
        assert_eq!(
            Freed::at(*at),
            Some(vec![0; *len]),
            "the block at {at:#x} was not let go of wiped"
        );
    }
}

/// How the test speaks of each secret, in the order of [`SECRETS`].
const NAMED: [&str; 3] = ["the PIN", "the passphrase", "the words"];

/// No block let go holds one of the secrets.
fn nothing_let_go_holds_a_secret() {
    for (named, found) in NAMED.iter().zip(Freed::holding()) {
        assert!(
            found.is_empty(),
            "{named} is left in {} block(s) let go: {found:?}",
            found.len()
        );
    }
}

/// A variable let go of leaves its text as zeros in the block that held it: a string, and
/// every string of a list.
#[test]
fn a_variable_let_go_of_leaves_its_text_as_zeros_where_it_was() {
    let text = WORDS.to_string();
    let of_text = (text.as_ptr() as usize, text.len());
    let held = Var::Str(text);
    arm(&[of_text.0]);
    drop(held);
    Freed::disarm();
    let_go_as_zeros(&[of_text]);
    nothing_let_go_holds_a_secret();

    let first = WORDS.to_string();
    let second = PIN.to_string();
    let of_list = [
        (first.as_ptr() as usize, first.len()),
        (second.as_ptr() as usize, second.len()),
    ];
    let held = Var::List(vec![first, second]);
    arm(&[of_list[0].0, of_list[1].0]);
    drop(held);
    Freed::disarm();
    let_go_as_zeros(&of_list);
    nothing_let_go_holds_a_secret();
}

/// The model let go of wipes what its variables held: the PIN, the passphrase and the
/// words of a key are let go of as zeros where they were.
#[test]
fn a_model_let_go_of_leaves_nothing_of_what_its_variables_held() {
    let model = holding("settings");
    let of = places(&model, &HELD);
    arm(&of.iter().map(|(at, _)| *at).collect::<Vec<_>>());
    drop(model);
    Freed::disarm();
    let_go_as_zeros(&of);
    nothing_let_go_holds_a_secret();
}

/// The words typed on the recover screen are the model's only while it holds them: let go
/// of there, the model leaves no block with them. (The record of 2026-12-10 found three
/// blocks left this way, with the words whole.)
#[test]
fn the_words_typed_on_the_recover_screen_leave_with_the_model() {
    let mut model = Model::new(Spec::load(), "mnemonic.recover", BTreeMap::new());
    model
        .act(&Action::Mnemonic(WORDS.to_string()))
        .expect("the words are taken");
    assert_eq!(model.state, "mnemonic.recover");
    let of = places(&model, &["recover_text"]);
    arm(&of.iter().map(|(at, _)| *at).collect::<Vec<_>>());
    drop(model);
    Freed::disarm();
    let_go_as_zeros(&of);
    nothing_let_go_holds_a_secret();
}

/// The wipe lets go of the secrets the model held, wiped: the PIN goes with the key, and
/// the words and the passphrase with it. The copies the model makes of its variables to
/// read a row go the same way.
#[test]
fn the_wipe_lets_go_of_the_secrets_the_model_held_wiped() {
    let mut model = holding("prompt.wipe");
    let of = places(&model, &HELD);
    arm(&of.iter().map(|(at, _)| *at).collect::<Vec<_>>());
    model
        .act(&Action::Click("Confirm".into()))
        .expect("the wipe");
    Freed::disarm();
    assert_ne!(model.state, "prompt.wipe", "the device starts over");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    for name in HELD {
        assert_eq!(model.str_var(name), "", "{name} stays after the wipe");
    }
    let_go_as_zeros(&of);
    nothing_let_go_holds_a_secret();
}

/// What an action gives the row (the PIN of a `Pin` action) is not left behind by the row:
/// the flags the row read it from are let go of wiped.
#[test]
fn the_pin_an_action_gives_is_not_left_behind_by_the_row() {
    let mut model = Model::new(Spec::load(), "pin.setup.choose", BTreeMap::new());
    let action = Action::Pin(PIN.to_string());
    Freed::arm(&[PIN.as_bytes()], &[], &[]);
    model.act(&action).expect("the PIN is taken");
    Freed::disarm();
    assert_eq!(model.state, "pin.setup.confirm");
    assert!(
        Freed::holding()[0].is_empty(),
        "the PIN is left in a block let go"
    );
    drop(action);
}
