//! Slide command tests: scrolling review pages, bounds, screens without pages, and safety.

use super::*;

/// A session on the confirmation of a transaction whose review is longer than the
/// screen holds, as the test of the simulator's window makes one.
pub(super) fn review(lines: usize) -> Session {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert(
        "inputs summary".to_string(),
        Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()),
    );
    vars.insert(
        "page lines".to_string(),
        Var::List(
            (0..lines)
                .map(|at| format!("{at}: 0.10000000 tBTC to"))
                .collect(),
        ),
    );
    vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
    let mut s = Session::new(Model::with_clock(
        Spec::load(),
        "tx.confirm",
        vars,
        Box::new(Ticking(0)),
    ));
    s.opening();
    assert!(s.take_screen().is_some(), "the first screen");
    s
}

/// The window of the page that is up: its first row, and the last one it can be at.
fn window(s: &Session) -> (usize, usize) {
    let page = s.screen().pages.first().expect("a page on the screen");
    (page.first, page.last())
}

/// How many rows of the page the screen holds.
fn shown(s: &Session) -> usize {
    s.screen().pages[0].shown
}

#[test]
fn a_slide_command_scrolls_the_page_by_the_rows_it_asks() {
    let mut s = review(60);
    assert_eq!(window(&s), (0, 60 - shown(&s)));
    let (flow, out) = ask(&mut s, r#"{"cmd":"slide","rows":3}"#);
    assert_eq!(flow, Flow::Open);
    assert_eq!(out.len(), 2, "{out:?}");
    assert_eq!(out[0]["event"], "screen", "the screen again");
    assert_eq!(out[0]["seq"], 2);
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": 2, "moved": 3})
    );
    assert_eq!(window(&s).0, 3);
    assert!(
        s.take_screen().is_some(),
        "the panel is given the screen again"
    );
    assert!(s.take_screen().is_none(), "once");
    // a slide back goes up the page
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1}"#);
    assert_eq!(
        (out[1]["ok"].clone(), out[1]["moved"].clone()),
        (json!(true), json!(-1))
    );
    assert_eq!(window(&s).0, 2);
}

#[test]
fn a_slide_stops_at_the_end_of_the_page_and_one_more_is_refused() {
    let mut s = review(60);
    let last = window(&s).1;
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":1000}"#);
    assert_eq!(
        out[1]["moved"], last as i64,
        "as far as the last row, and said so"
    );
    assert_eq!(window(&s).0, last);
    assert!(
        s.take_screen().is_some(),
        "the panel draws the end of the page"
    );
    let seq = s.seq();
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":1}"#);
    assert_eq!(out.len(), 1, "{out:?}");
    assert_eq!(
        (out[0]["ok"].clone(), out[0]["error"].clone()),
        (json!(false), json!("the page is at that end"))
    );
    assert_eq!(s.seq(), seq, "the sequence stayed");
    assert!(s.take_screen().is_none(), "nothing new to draw");
    assert_eq!(window(&s).0, last, "the window stayed");
    // and the same at the top
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1000}"#);
    assert_eq!(out[1]["moved"], -(last as i64));
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1}"#);
    assert_eq!(out[0]["ok"], false);
    assert_eq!(window(&s).0, 0);
}

#[test]
fn nothing_scrolls_on_a_screen_without_a_page_and_nothing_is_clicked() {
    let mut s = session("menu.main");
    s.opening();
    let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":3}"#);
    assert_eq!(out.len(), 1, "{out:?}");
    assert_eq!(
        out[0],
        json!({"event": "ack", "cmd": "slide", "ok": false, "error": "no page on this screen", "seq": 1})
    );
    assert_eq!(s.model().state, "menu.main", "the slide pressed nothing");
    assert_eq!(s.seq(), 1);
}

#[test]
fn a_slide_without_rows_is_refused_and_leaves_the_page_where_it_is() {
    let mut s = review(60);
    for line in [r#"{"cmd":"slide","rows":0}"#, r#"{"cmd":"slide"}"#] {
        let (_, out) = ask(&mut s, line);
        assert_eq!(out.len(), 1, "{out:?}");
        assert_eq!(out[0]["ok"], false);
        assert_eq!(out[0]["error"], "a slide wants rows: above zero, or below");
    }
    assert_eq!(
        window(&s).0,
        0,
        "a finger that goes nowhere taps, and this one did not"
    );
    assert_eq!(s.model().state, "tx.confirm");
}

#[test]
fn a_slide_asks_the_host_for_nothing_and_confirms_nothing() {
    let mut s = review(60);
    let last = window(&s).1;
    for rows in [22, 22, -5] {
        let (_, out) = ask(&mut s, &format!(r#"{{"cmd":"slide","rows":{rows}}}"#));
        assert!(out.iter().all(|line| line["event"] != "host"), "{out:?}");
    }
    assert!(!s.model().in_host_request());
    assert!(s.model().host_result.is_none());
    assert_eq!(s.model().state, "tx.confirm", "still on the review");
    assert_eq!(window(&s).0, 44usize.min(last) - 5);
}
