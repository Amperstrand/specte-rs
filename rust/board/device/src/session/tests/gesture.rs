//! A gesture is made on one screen: the finger taps the screen it went down on. A screen that
//! comes up under a resting finger (`#515`: a request of the host under a finger on the menu) is
//! confirmed by nothing the finger does from then on: its lifting is no tap, and a press is one
//! when it begins on the screen that is up, after a reading found the panel empty of fingers.
//! The device does not read the finger while it answers on the console and draws the panel, so
//! a finger that is down at the first reading after a screen came up may have gone down before
//! the panel showed it: it is taken as one that did. A frame of an animated code is the same
//! screen; a page that moved is not. Under a request of the host a press counts only once the
//! screen has been up for a settle (#535): the host chooses when its request comes, and a tap
//! begun on the screen before can land one poll after the draw. Outside a request nothing
//! waits.

use super::*;
use crate::pointer::{Phase, Pointer, PointerEvent, Sample, Slide, MOVE_PX};

/// A sign request without a confirm label: its screen is sent, and the request waits for the user.
const SIGN: &str = r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#;

/// The middle of the button `text` of the screen a sign request comes to, read from a session of
/// its own: where the button will be on any session asked the same request.
fn place_of(text: &str) -> (i64, i64) {
    let mut probe = session("menu.main");
    ask(&mut probe, SIGN);
    let button = probe
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == text)
        .expect("the button");
    centre(button.x, button.y, button.w, button.h)
}

/// The panel tells the touch controller that the finger is at (`x`, `y`), or that it left
/// (`None`): one reading, as the loop of the firmware hands it to the device ([`Session::touch`]).
/// The event the device made of the reading, and what it said.
fn finger(
    s: &mut Session,
    pointer: &mut Pointer,
    slide: &mut Slide,
    at: Option<(i64, i64)>,
) -> (Option<PointerEvent>, Vec<J>) {
    let reading = at.map(|(x, y)| Sample {
        x: x as i32,
        y: y as i32,
    });
    let mut out = Vec::new();
    let event = s.touch(pointer, slide, reading, &mut out);
    (event, parsed(out))
}

/// The settle of a request's screen, in milliseconds: the rule's own number.
const SETTLE_MS: u64 = SETTLE_NS / 1_000_000;

/// The clock of the device stands `ms` later than it stood: the person has had the screen
/// before them for that long since the reading before.
fn later(s: &mut Session, ms: u64) {
    let now = s.model.now_ns() + ms * 1_000_000;
    s.model.set_clock(Box::new(Ticking(now)));
}

/// The answer to the host among the lines the device said, if there is one.
fn told_host(said: &[J]) -> Option<&J> {
    said.iter().find(|e| e["event"] == "host")
}

/// `#515`. A finger comes down on the home screen where the Confirm button of a sign request
/// will be, and stays. The host asks for a signature: the transaction screen comes up under the
/// finger. The finger comes up. Nothing is confirmed: the host has no signature, the device is
/// still in the request, and the lift is returned as no tap. A finger that comes down on the
/// request's screen confirms it.
#[test]
fn a_finger_at_rest_when_a_request_arrives_confirms_nothing_when_it_is_lifted() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());

    // 1. The finger comes down on the home screen, and stays.
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "nothing is there on the home screen: {said:?}"
    );

    // 2. While it is down, the host asks for a signature.
    let (_, said) = ask(&mut s, SIGN);
    assert!(
        said.iter()
            .any(|e| e["event"] == "screen" && e["template"] == "transaction"),
        "{said:?}"
    );
    assert!(s.model().in_host_request());
    let under_finger = s.model().state.clone();

    // 3. The finger comes up, where the Confirm button now is.
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.phase), Some(Phase::Up));
    assert_eq!(
        up.map(|e| e.tap),
        Some(false),
        "the lift is no tap: the finger did not go down on this screen"
    );
    assert!(said.is_empty(), "no answer, no screen: {said:?}");
    assert!(told_host(&said).is_none(), "the host has no signature");
    assert!(s.model().in_host_request(), "still in the request");
    assert_eq!(s.model().state, under_finger, "the screen did not move");

    // 4. A finger that comes down on the request, once the screen had time to be seen,
    //    confirms it.
    later(&mut s, SETTLE_MS);
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty());
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert_eq!(s.model().state, "menu.main");
    assert!(!s.model().in_host_request());
}

/// The device does not read the finger while it answers the request on the console and draws
/// the panel (about 200 to 260 ms on the board), so it cannot tell a finger that went down
/// before the panel showed the new screen from one that went down after: a host that times its
/// request to a tap the person begins on the screen before would have that tap land on Confirm.
/// A finger that is down at the first reading after a screen came up is taken as the first
/// kind: its lift is no tap, the request still waits, and a finger that goes down once a
/// reading found the panel empty confirms.
#[test]
fn a_finger_down_at_the_first_reading_after_a_screen_came_up_taps_nothing() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    finger(&mut s, &mut pointer, &mut slide, None);

    // the request comes, and the first reading after its screen is up finds a finger there
    let (_, said) = ask(&mut s, SIGN);
    assert!(
        said.iter()
            .any(|e| e["event"] == "screen" && e["template"] == "transaction"),
        "{said:?}"
    );
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the finger may have come down before the panel showed this screen"
    );
    assert!(said.is_empty(), "no signature: {said:?}");
    assert!(s.model().in_host_request(), "the request still waits");

    // a press that begins after a reading found the panel empty, and once the screen had
    // time to be seen, is one on this screen
    later(&mut s, SETTLE_MS);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert_eq!(s.model().state, "menu.main");
}

/// A finger that is still down through the change is covered twice: the lift is no tap because
/// the finger did not go down on this screen, and a press read before the device found the
/// panel empty is no press on it. However it trembles, nothing is confirmed.
#[test]
fn a_finger_down_through_the_change_and_one_read_before_an_empty_panel_tap_alike() {
    let (x, y) = place_of("Confirm");
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    ask(&mut s, SIGN);
    let (tremble, _) = finger(&mut s, &mut pointer, &mut slide, Some((x + 2, y + 1)));
    assert!(
        tremble.is_none() || tremble.map(|e| e.phase) == Some(Phase::Move),
        "{tremble:?}"
    );
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty() && s.model().in_host_request());
}

/// A press is one on a screen that a reading found with nothing on it, once the screen had
/// time to be seen: the request comes, the panel is read empty, the settle passes, and a
/// finger that goes down on it confirms.
#[test]
fn a_press_counts_once_a_reading_found_the_panel_empty() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    ask(&mut s, SIGN);
    let (none, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert!(none.is_none() && said.is_empty(), "{none:?} {said:?}");
    later(&mut s, SETTLE_MS);

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty());
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
}

/// The host chooses when its request comes. A tap the person began on the screen before can
/// land on the request's screen one poll after the draw, and the first empty reading cannot
/// tell it from a press that began there. So under a request a press counts only once the
/// screen has been up for the settle, counted from the first reading after it came up: a
/// press inside it is no press on the screen and the request still waits; a press after it
/// confirms (#535).
#[test]
fn a_press_under_a_request_in_its_first_moments_taps_nothing() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    ask(&mut s, SIGN);
    // the panel is drawn, and read empty: the clock of the screen starts
    finger(&mut s, &mut pointer, &mut slide, None);
    let screen = s.model().state.clone();

    later(&mut s, SETTLE_MS - 1);
    let (down, _) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the screen was up for less than the settle"
    );
    assert!(said.is_empty(), "no signature: {said:?}");
    assert!(s.model().in_host_request(), "the request still waits");
    assert_eq!(s.model().state, screen, "the screen did not move");

    later(&mut s, 1);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert_eq!(s.model().state, "menu.main");
}

/// A press is judged when it goes down: one that goes down inside the settle taps nothing
/// when it is lifted long after, and the request still waits for a press that begins in time.
#[test]
fn a_press_that_went_down_inside_the_settle_taps_nothing_when_it_is_lifted_after_it() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    ask(&mut s, SIGN);
    finger(&mut s, &mut pointer, &mut slide, None);

    later(&mut s, SETTLE_MS / 4);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    later(&mut s, SETTLE_MS);
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "{said:?}"
    );
    assert!(
        said.is_empty() && s.model().in_host_request(),
        "no signature: {said:?}"
    );

    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
}

/// Outside a request nothing waits: the person chose when the screen changed by a tap of
/// their own, and a press right after the panel was read empty is one at once.
#[test]
fn outside_a_request_a_press_counts_as_soon_as_the_panel_was_read_empty() {
    let probe = session("menu.main");
    let scan = probe
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Scan QR code")
        .expect("the button of the home screen");
    let (x, y) = centre(scan.x, scan.y, scan.w, scan.h);

    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    finger(&mut s, &mut pointer, &mut slide, None);
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true), "{said:?}");
    assert!(
        said.iter()
            .any(|e| e["event"] == "screen" && e["template"] == "progress"),
        "{said:?}"
    );
    assert_ne!(s.model().state, "menu.main");
}

/// A finger that was down when the screen changed taps nothing until it is lifted, however it
/// comes up: it may tremble where it is and come up in the middle of Confirm.
#[test]
fn a_finger_that_was_down_when_the_screen_changed_taps_nothing_how_it_comes_up() {
    let (x, y) = place_of("Confirm");
    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    ask(&mut s, SIGN);
    assert!(s.model().in_host_request());

    // a tremble: no event, nothing said
    let (none, said) = finger(&mut s, &mut pointer, &mut slide, Some((x + 3, y - 2)));
    assert!(none.is_none(), "{none:?}");
    assert!(said.is_empty(), "{said:?}");

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the finger came up in the middle of Confirm, and tapped nothing"
    );
    assert!(said.is_empty(), "{said:?}");
    assert!(s.model().in_host_request(), "still in the request");

    // lifted: the next press is a real one, on the Cancel button of the same screen, once
    // the screen had time to be seen
    let (x, y) = place_of("Cancel");
    later(&mut s, SETTLE_MS);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!("error: User cancelled"))
    );
    assert_eq!(s.model().state, "menu.main");
}

/// The request under a resting finger is the one the finger went down on: while the user is
/// asked, a second request of the host is refused and changes no screen, so the lift confirms
/// what the finger went down on.
#[test]
fn a_second_request_under_a_finger_is_refused_and_the_finger_still_confirms_the_first() {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    ask(&mut s, SIGN);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // the panel is read with nothing on it, as it is between the draw and a finger of a
    // person, and the screen has been up for the settle
    finger(&mut s, &mut pointer, &mut slide, None);
    later(&mut s, SETTLE_MS);

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );

    let (_, refused) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!((refused.len(), refused[0]["ok"].clone()), (1, json!(false)));
    assert!(s.model().in_host_request());

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| e.tap),
        Some(true),
        "the screen did not change under the finger"
    );
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
}

/// The other way round: a finger rests on a button of a screen, and the screen under it ends
/// without the finger. The finger comes up where a button of the menu is: the menu's button is
/// not pressed.
#[test]
fn a_finger_at_rest_when_the_screen_under_it_ends_taps_nothing_on_the_next_one() {
    // where a button of the home screen is, under a finger that went down on another screen
    let probe = session("menu.main");
    let home = probe
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Wallets")
        .expect("the button of the home screen");
    let (x, y) = centre(home.x, home.y, home.w, home.h);

    let mut s = session("menu.main");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    ask(
        &mut s,
        &json!({ "cmd": "host", "request": "setlabel Bar" }).to_string(),
    );
    let before = s.model().state.clone();
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");

    // the request is answered from the console, as a harness answers it: the home screen comes back
    let (_, said) = ask(
        &mut s,
        &json!({ "cmd": "click", "text": "Cancel" }).to_string(),
    );
    assert_eq!(said.last().unwrap()["ok"], true, "{said:?}");
    assert_eq!(s.model().state, "menu.main");
    assert_ne!(s.model().state, before);

    // the finger comes up on Wallets
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the finger went down on the request, not on the home screen"
    );
    assert!(
        said.is_empty(),
        "the home screen's button is not pressed: {said:?}"
    );
    assert_eq!(s.model().state, "menu.main");

    // a press that begins on the home screen is a real one
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
    assert_eq!(s.model().state, "wallets.list", "{said:?}");
}

/// A frame of an animated code is the same screen: a finger that went down on a button of the
/// alert with the signed PSBT, and is lifted after the code moved to its next frame, taps the
/// button.
#[test]
fn a_frame_of_an_animated_code_is_the_same_screen_for_a_finger() {
    use std::sync::atomic::{AtomicU64, Ordering};
    use std::sync::Arc;

    #[derive(Clone, Default)]
    struct ManualClock(Arc<AtomicU64>);
    impl Clock for ManualClock {
        fn now_ns(&mut self) -> u64 {
            self.0.load(Ordering::SeqCst)
        }
    }

    let clock = ManualClock::default();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let mut model = Model::with_clock(
        Spec::load(),
        "alert.tx_signed",
        vars,
        Box::new(clock.clone()),
    );
    model.set_signed_psbt(vec![0xAB; 700]);
    let mut s = Session::new(model);
    assert!(
        s.model().signed_psbt_frame().expect("a code").total > 1,
        "the code moves"
    );

    let close = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Close")
        .expect("Close");
    let (x, y) = centre(close.x, close.y, close.w, close.h);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty());

    clock.0.fetch_add(500_000_000, Ordering::SeqCst);
    assert!(s.refresh(), "the code moved to its next frame");
    assert_eq!(s.model().signed_psbt_frame().expect("the frame").part, 2);

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, true)),
        "a frame moved: the screen under the finger did not"
    );
    assert_eq!(s.model().state, "menu.main", "{said:?}");
}

/// A session on the confirmation of a transaction whose review is longer than the screen holds
/// (the session of the tests of `slide`).
fn review(lines: usize) -> Session {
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
    Session::new(Model::with_clock(
        Spec::load(),
        "tx.confirm",
        vars,
        Box::new(Ticking(0)),
    ))
}

/// A page that moved under a resting finger is not the screen the finger went down on: the
/// finger rests on Confirm, the page scrolls under it, and the lift presses nothing.
#[test]
fn a_page_that_moved_under_a_resting_finger_ends_its_tap() {
    let mut s = review(60);
    let (x, y) = {
        let confirm = s
            .screen()
            .buttons
            .iter()
            .find(|b| b.text == "Confirm")
            .expect("Confirm");
        centre(confirm.x, confirm.y, confirm.w, confirm.h)
    };
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );

    // the page scrolls under the finger, as the console's `slide` moves it
    let (_, said) = ask(&mut s, r#"{"cmd":"slide","rows":1}"#);
    assert_eq!(said.last().unwrap()["ok"], true, "{said:?}");
    assert_eq!(s.screen().pages[0].first, 1, "the page moved a row");

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| e.tap),
        Some(false),
        "the page that is up is not the one the finger went down on"
    );
    assert!(said.is_empty(), "Confirm is not pressed: {said:?}");
    assert_eq!(s.model().state, "tx.confirm");

    // a press that begins where the page is now is a real one
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, _) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true));
}

/// A lift whose press the device did not see is no tap: a tap is a press and a lift on one
/// screen, both read by the device.
#[test]
fn a_lift_whose_press_the_device_did_not_read_is_no_tap() {
    let (x, y) = place_of("Confirm");
    let mut s = session("menu.main");
    ask(&mut s, SIGN);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // the press reaches the controller's recogniser by another way than the device
    assert_eq!(
        pointer
            .sample(Some(Sample {
                x: x as i32,
                y: y as i32
            }))
            .map(|e| e.phase),
        Some(Phase::Down)
    );
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| (e.phase, e.tap)), Some((Phase::Up, false)));
    assert!(said.is_empty(), "no signature: {said:?}");
    assert!(s.model().in_host_request());
}
