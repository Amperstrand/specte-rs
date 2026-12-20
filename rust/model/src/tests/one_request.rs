//! One request at a time on the device, whichever host brought it: while a request waits for the
//! user, a request of another host is not begun, the host is answered `Device is busy`, and the
//! first goes on to its end as if nothing came. The legacy loads the second over the screen of the
//! first and never answers the first (`DIV.one-request-at-a-time`).

use super::*;

/// A request while one waits is not begun: the model keeps the screen of the first, what it
/// reviewed and what was confirmed of it, and says `Device is busy` for the host that asked.
/// The first goes on: its Confirm signs what it reviewed, and the wallet is asked for that
/// digest alone. With nothing waiting, the same request is begun.
#[test]
fn a_request_while_one_waits_is_not_begun_and_the_first_goes_on() {
    let (mut model, asked) = over("sign psbt-a");
    let first = model.state.clone();

    for request in ["sign psbt-b", "fingerprint", "getlabel", "nonsense"] {
        assert!(model.host_begin(request).is_none(), "{request}: not begun");
        assert_eq!(model.busy_answer(), Some(Model::BUSY), "{request}");
        assert_eq!(
            model.host_result, None,
            "{request}: the first is not answered"
        );
        assert!(model.in_host_request, "{request}");
        assert_eq!(model.state, first, "{request}");
        assert_eq!(
            model.reviewed.as_ref().map(|r| r.digest),
            Some(digest("psbt-a")),
            "{request}"
        );
        assert_eq!(model.take_busy_answer(), Some(Model::BUSY), "{request}");
        assert_eq!(model.busy_answer(), None);
    }

    // driven by a label, the request is refused the same way
    let refused = model
        .host("sign psbt-b", Some("Confirm"))
        .expect_err("refused");
    assert_eq!(refused, "Device is busy");
    assert_eq!(model.take_busy_answer(), Some(Model::BUSY));
    assert_eq!(model.state, first);
    assert!(model.in_host_request);

    // the first goes on
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.host_result.as_deref(), Some("signed"));
    assert_eq!(*asked.lock().unwrap(), [digest("psbt-a")]);
    assert_eq!(model.state, "alert.tx_signed");

    // the alert of the signature is still the request's: closed, the device is free
    assert_eq!(
        model
            .act(&Action::Click("Close".into()))
            .expect("closed")
            .state,
        "menu.main"
    );
    assert!(!model.in_host_request);

    // with nothing waiting, a request is begun again
    assert!(model.host_begin("fingerprint").is_none(), "from the tables");
    assert_eq!(model.busy_answer(), None);
    assert!(model.host_result.is_some());
    assert!(!model.in_host_request);
}

/// The refusal is the same for a request that needs no screen: a line the tables answer does
/// not slip in under a request that waits, as it would take the panel's next answer.
#[test]
fn a_request_of_the_tables_while_one_waits_is_refused_and_leaves_the_panel_to_the_first() {
    let (mut model, _asked) = over("sign psbt-a");
    let popup = model.as_popup;
    assert!(popup, "a request of the host is a popup");
    assert!(model.host_begin("listwallets").is_none());
    assert_eq!(model.busy_answer(), Some(Model::BUSY));
    assert_eq!(model.host_result, None);
    assert!(model.as_popup, "still the popup of the first");
    assert_eq!(
        model.stack.len(),
        1,
        "the screen under the first is still under it"
    );
    assert_eq!(
        model
            .act(&Action::Click("Cancel".into()))
            .expect("cancelled")
            .state,
        "menu.main",
        "the first ends on the screen it opened over"
    );
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
}
