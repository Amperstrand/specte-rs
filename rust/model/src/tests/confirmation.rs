//! The confirmation of a transaction: what it names, how long it lives, and what is signed without one or against another transaction.

use super::*;

/// The signature is asked for with the digest of the transaction the review showed, and
/// the confirmation is spent by it.
#[test]
fn a_confirmation_names_the_transaction_that_was_reviewed() {
    let (mut model, asked) = over("sign psbt-a");
    assert_eq!(
        model.confirmation(),
        None,
        "nothing is confirmed before the user confirms"
    );
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.state, "alert.tx_signed");
    assert_eq!(model.host_result.as_deref(), Some("signed"));
    assert_eq!(
        *asked.lock().unwrap(),
        [digest("psbt-a")],
        "the wallet is asked with the digest the review gave"
    );
    assert_eq!(model.confirmation(), None, "spent by the signature");
}

/// The confirmation says where the user stood: the page that was up, and its row at the
/// top of the screen.
#[test]
fn a_confirmation_says_where_the_user_stood() {
    let (mut model, _asked) = over("sign psbt-a");
    let confirm = Action::Click("Confirm".into());
    assert_eq!(
        model.confirmation_given("tx.confirm", &confirm),
        Some(Confirmation {
            digest: digest("psbt-a"),
            details: false,
            first: 0
        })
    );
    model.scroll(2);
    assert_eq!(
        model
            .confirmation_given("tx.confirm", &confirm)
            .map(|c| c.first),
        Some(2)
    );
    model
        .act(&Action::Click("toggle".into()))
        .expect("the details");
    model.scroll(1);
    assert_eq!(
        model.confirmation_given("tx.confirm", &confirm),
        Some(Confirmation {
            digest: digest("psbt-a"),
            details: true,
            first: 1
        })
    );
    // not the confirmation of a transaction, or not Confirm: nothing
    assert_eq!(
        model.confirmation_given("prompt.unknown_wallet", &confirm),
        None
    );
    assert_eq!(
        model.confirmation_given("tx.confirm", &Action::Click("Cancel".into())),
        None
    );
    assert_eq!(
        model.confirmation_given("tx.confirm", &Action::Key("x".into())),
        None
    );
}

/// The signing path answers no signature where no confirmation names the transaction:
/// the request was cancelled, or the lock of the device or the end of the request took
/// the confirmation with it.
#[test]
fn nothing_is_signed_where_no_confirmation_names_the_transaction() {
    let (mut model, asked) = over("sign psbt-a");
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    assert_eq!(model.confirmation(), None);
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );

    // the end of the signing path with no confirmation: nothing is signed, and the
    // host has the line that says so
    let (mut model, asked) = over("sign psbt-a");
    model.state = "alert.tx_signed".into();
    assert!(!model.signed());
    assert_eq!(
        model.host_result.as_deref(),
        Some(format!("error: {UNCONFIRMED}").as_str())
    );
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );
    // a new request of the host: what the one before confirmed is not a confirmation for it
    assert_eq!(model.confirmation(), None);
}

/// The signing path answers no signature where the confirmation names another
/// transaction than the one the wallet holds: the wallet says so, and the screen that
/// says the transaction is signed does not come up.
#[test]
fn nothing_is_signed_where_the_confirmation_names_another_transaction() {
    let (mut model, asked) = over("sign psbt-a");
    // the wallet read another transaction since the review (a stand-in for the two
    // getting out of step: the model names what it showed, the wallet signs what it read)
    model.crypto.review("psbt-b", "regtest").expect("read");
    model
        .act(&Action::Click("Confirm".into()))
        .expect("refused");
    assert_eq!(*asked.lock().unwrap(), [digest("psbt-a")]);
    assert_eq!(
        model.host_result.as_deref(),
        Some(format!("error: {ANOTHER_TRANSACTION}").as_str())
    );
    assert_ne!(model.state, "alert.tx_signed");
    assert_eq!(model.confirmation(), None);
}

/// What the user confirmed has to be the review: where the pages on the screen are not
/// those the wallet gave, the confirmation names nothing, and nothing is signed.
#[test]
fn nothing_is_signed_where_the_screen_is_not_the_review() {
    let (mut model, asked) = over("sign psbt-a");
    model.set(
        "page lines",
        Var::List(vec![String::from("0.00000001 tBTC to")]),
    );
    model
        .act(&Action::Click("Confirm".into()))
        .expect("refused");
    assert_eq!(
        model.host_result.as_deref(),
        Some(format!("error: {UNCONFIRMED}").as_str())
    );
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );
}

/// A confirmation lives for the action that gave it: any other action, a lock of the
/// device included, finds none and leaves none.
#[test]
fn a_confirmation_does_not_outlive_the_action_that_gave_it() {
    let (mut model, _asked) = over("sign psbt-a");
    model.confirmed = Some(Confirmation {
        digest: digest("psbt-a"),
        details: false,
        first: 0,
    });
    model
        .act(&Action::Click("toggle".into()))
        .expect("the details");
    assert_eq!(
        model.confirmation(),
        None,
        "another action starts without one"
    );

    let (wallet, _asked) = Bound::new();
    let mut model = model_with("menu.main", Box::new(wallet));
    model.confirmed = Some(Confirmation {
        digest: digest("psbt-a"),
        details: false,
        first: 0,
    });
    model
        .act(&Action::Click("Lock device".into()))
        .expect("locked");
    assert!(model.host_closed());
    assert_eq!(
        model.confirmation(),
        None,
        "the lock leaves no confirmation"
    );

    // a new request of the host while one waits is not begun (one request at a time,
    // `tests/one_request.rs`): nothing of the first changes, its confirmation included
    let (mut model, _asked) = over("sign psbt-a");
    let confirmation = Confirmation {
        digest: digest("psbt-a"),
        details: false,
        first: 0,
    };
    model.confirmed = Some(confirmation.clone());
    assert!(model.host_begin("sign psbt-b").is_none(), "not begun");
    assert_eq!(model.busy_answer(), Some(Model::BUSY));
    assert!(model.in_host_request, "the first still waits");
    assert_eq!(model.confirmation(), Some(confirmation));
    assert_eq!(
        model.reviewed.as_ref().map(|r| r.digest),
        Some(digest("psbt-a"))
    );

    // an action that has no transition of its own ends it too: the signing path that
    // would follow finds no confirmation
    let (mut model, asked) = over("sign psbt-a");
    model.confirmed = Some(Confirmation {
        digest: digest("psbt-a"),
        details: false,
        first: 0,
    });
    let _ = model.act(&Action::Click("No such button".into()));
    assert_eq!(
        model.confirmation(),
        None,
        "an action that changes nothing ends the confirmation that was there"
    );
    model.state = "alert.tx_signed".into();
    assert!(!model.signed());
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );
}

/// A screen that shows no row of the page is not a review: a title that takes the place
/// of the page leaves nothing that was read, and Confirm there confirms nothing.
#[test]
fn nothing_is_signed_where_the_screen_shows_no_row_of_the_review() {
    let (mut model, asked) = over("sign psbt-a");
    let confirm = Action::Click("Confirm".into());
    assert!(model.confirmation_given("tx.confirm", &confirm).is_some());
    let title = (0..40)
        .map(|at| format!("0.0000000{at} tBTC\nfrom \"Wallet {at}\""))
        .collect::<Vec<_>>()
        .join("\n");
    model.set("inputs summary", Var::Str(title));
    assert_eq!(
        model.confirmation_given("tx.confirm", &confirm),
        None,
        "no row of the page is on the screen"
    );
    model.act(&confirm).expect("refused");
    assert_eq!(
        model.host_result.as_deref(),
        Some(format!("error: {UNCONFIRMED}").as_str())
    );
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );
}

/// What the user confirmed has to be the review, shown: where a page of the review is on
/// the screen as anything but a list, the confirmation names nothing, and nothing is
/// signed (`Model::confirmation_given` says so of a page that is not there, as of a page
/// that is another one).
#[test]
fn nothing_is_signed_where_a_page_of_the_review_is_not_a_list() {
    let confirm = Action::Click("Confirm".into());
    for (page, what) in [
        ("page lines", Var::Str(String::new())),
        ("page lines", Var::Bool(false)),
        ("page2 lines", Var::Bool(false)),
        ("page2 lines", Var::Int(7)),
    ] {
        let (mut model, asked) = over("sign psbt-a");
        model.set(page, what.clone());
        assert_eq!(
            model.confirmation_given("tx.confirm", &confirm),
            None,
            "{page} = {what:?}: no page of the review is on the screen"
        );
        model.act(&confirm).expect("refused");
        assert_eq!(
            model.host_result.as_deref(),
            Some(format!("error: {UNCONFIRMED}").as_str()),
            "{page} = {what:?}"
        );
        assert!(
            asked.lock().unwrap().is_empty(),
            "{page} = {what:?}: the wallet is asked for nothing"
        );
    }
}
