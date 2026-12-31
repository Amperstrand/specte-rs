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
//!
//! The Confirm button of the screens that sign is pressed by holding it (#535): a press on it
//! begins a hold, and the press is made on the first reading, after [`HOLD_NS`], that finds the
//! finger still on the button of the screen it went down on. A lift before it confirms nothing,
//! and the button says "hold to confirm". The hold is judged after what each reading did to the
//! page: a slide that moves the page under the finger ends it, on the reading after the count
//! as on any other. The console hears of a hold only what a tap on the button would have said,
//! when the press is made.

use super::*;
use crate::pointer::{Phase, Pointer, PointerEvent, Sample, Slide, MOVE_PX};
use specte_model::HoldVm;

/// A sign request without a confirm label: its screen is sent, and the request waits for the user.
const SIGN: &str = r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#;

/// A request to sign a message: its screen is the other one that signs.
const SIGN_MESSAGE: &str =
    r#"{"cmd":"host","request":"signmessage m/84h/1h/0h/0/0 ascii:hello specter"}"#;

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
    let now = s.model().now_ns() + ms * 1_000_000;
    s.model_mut().set_clock(Box::new(Ticking(now)));
}

/// The answer to the host among the lines the device said, if there is one.
fn told_host(said: &[J]) -> Option<&J> {
    said.iter().find(|e| e["event"] == "host")
}

/// The hold by which the Confirm button of a screen that signs is pressed (#535), in
/// milliseconds: the rule's own number.
const HOLD_MS: u64 = HOLD_NS / 1_000_000;

/// The rank of the Confirm button among the buttons of the screen that is up.
fn confirm_rank(s: &Session) -> usize {
    s.screen()
        .buttons
        .iter()
        .position(|b| b.text == "Confirm")
        .expect("a Confirm button")
}

/// A finger holds the button at (`x`, `y`) for the count, and the press is made: the finger
/// goes down, the clock stands the count later, a reading finds the finger still there, and
/// it comes up. What the device said when the press was made: a finger that rests tells the
/// pointer nothing, so no event carries these lines.
fn hold(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide, at: (i64, i64)) -> Vec<J> {
    let (down, said) = finger(s, pointer, slide, Some(at));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );
    later(s, HOLD_MS);
    let (rest, said) = finger(s, pointer, slide, Some(at));
    assert!(
        rest.is_none(),
        "a finger that rests tells the pointer nothing: {rest:?}"
    );
    let (up, more) = finger(s, pointer, slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the lift after the press is no tap"
    );
    assert!(more.is_empty(), "and it says nothing: {more:?}");
    said
}

/// `#515`. A finger comes down on the home screen where the Confirm button of a sign request
/// will be, and stays. The host asks for a signature: the transaction screen comes up under the
/// finger. The finger comes up. Nothing is confirmed: the host has no signature, the device is
/// still in the request, and the lift is returned as no tap. A finger that comes down on the
/// request's screen, and holds Confirm for the count, confirms it.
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

    // the finger stays on Confirm past the settle and past the count: no hold began, as
    // the finger did not go down on this screen
    later(&mut s, SETTLE_MS + HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert!(
        said.is_empty() && s.model().in_host_request(),
        "no signature: {said:?}"
    );
    assert!(s.screen().hold.is_none(), "and no bar: no hold began");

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

    // 4. A finger that comes down on the request, once the screen had time to be seen, and
    //    holds Confirm for the count, confirms it.
    later(&mut s, SETTLE_MS);
    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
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

    // it stays on Confirm past the settle and past the count: no hold began, as the press
    // was no press on this screen
    later(&mut s, SETTLE_MS + HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert!(
        said.is_empty() && s.model().in_host_request(),
        "no signature: {said:?}"
    );
    assert!(s.screen().hold.is_none(), "and no bar: no hold began");

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the finger may have come down before the panel showed this screen"
    );
    assert!(said.is_empty(), "no signature: {said:?}");
    assert!(s.model().in_host_request(), "the request still waits");
    assert!(
        s.screen().hold.is_none(),
        "and nothing is said on the button: the press was no press on this screen"
    );

    // a press that begins after a reading found the panel empty, and once the screen had
    // time to be seen, is one on this screen: held for the count, it confirms
    later(&mut s, SETTLE_MS);
    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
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
/// finger that goes down on Confirm and holds it confirms.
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

    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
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
    assert!(
        s.screen().hold.is_none(),
        "and nothing is said on the button: the press was no press on this screen"
    );

    later(&mut s, 1);
    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert_eq!(s.model().state, "menu.main");
}

/// A press is judged when it goes down: one that goes down inside the settle begins no hold,
/// however long the finger stays on Confirm, and the request still waits for a press that
/// begins in time.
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
    // the finger stays on Confirm past the settle and past the count: nothing, as the press
    // began inside the settle
    later(&mut s, SETTLE_MS + HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert!(
        said.is_empty() && s.model().in_host_request(),
        "no signature: {said:?}"
    );
    assert!(
        s.screen().hold.is_none(),
        "and nothing is said on the button: the press was no press on this screen"
    );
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

    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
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
/// asked, a second request of the host is refused and changes no screen, so the screen under
/// the finger stays the one the hold began on, and the count confirms the first request.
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

    later(&mut s, HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(
        rest.is_none(),
        "the screen did not change under the finger: {rest:?}"
    );
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    let (up, more) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(more.is_empty(), "{more:?}");
    assert!(!s.model().in_host_request());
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
/// finger holds Confirm, the page scrolls under it, and the hold ended with the screen it began
/// on: the count confirms nothing, the lift presses nothing, and nothing is said on the button.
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
    assert_eq!(
        s.screen().hold.map(|h| h.button),
        Some(confirm_rank(&s)),
        "the hold began on Confirm"
    );

    // the page scrolls under the finger, as the console's `slide` moves it
    let (_, said) = ask(&mut s, r#"{"cmd":"slide","rows":1}"#);
    assert_eq!(said.last().unwrap()["ok"], true, "{said:?}");
    assert_eq!(s.screen().pages[0].first, 1, "the page moved a row");
    assert!(
        s.take_screen().is_some(),
        "the panel is given the page as it stands"
    );

    // the hold ended with the screen the finger went down on: past the count, a reading that
    // finds the finger on Confirm presses nothing, and says nothing on the button
    later(&mut s, HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert!(said.is_empty(), "Confirm is not pressed: {said:?}");
    assert_eq!(s.model().state, "tx.confirm");
    assert!(
        s.screen().hold.is_none() && s.take_screen().is_none(),
        "and nothing is said on the button: the screen changed under the finger"
    );

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| e.tap),
        Some(false),
        "the page that is up is not the one the finger went down on"
    );
    assert!(said.is_empty(), "Confirm is not pressed: {said:?}");

    // a press that begins where the page is now is a real one: held for the count, it
    // confirms
    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
    assert!(
        said.iter()
            .any(|e| e["event"] == "ack" && e["cmd"] == "click" && e["ok"] == true),
        "{said:?}"
    );
    assert_ne!(s.model().state, "tx.confirm", "{said:?}");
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

/// A session on the screen of the sign request, with the panel read empty and the settle
/// passed, as a person finds it who comes to it after it came up: the hold tests begin here.
fn at_the_sign_screen() -> (Session, Pointer, Slide, (i64, i64), String) {
    let (x, y) = place_of("Confirm");
    let (_, signed) = example_sign();
    let mut s = session("menu.main");
    ask(&mut s, SIGN);
    let (pointer, slide) = (Pointer::new(MOVE_PX), Slide::new());
    (s, pointer, slide, (x, y), signed)
}

/// The screen of the request is given to the panel, and the settle passes.
fn seen_and_settled(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide) {
    finger(s, pointer, slide, None);
    assert!(s.take_screen().is_some(), "the screen of the request");
    later(s, SETTLE_MS);
}

/// #535. The Confirm button of a screen that signs is pressed by holding it: the finger comes
/// down on it, the clock stands the count later, and the reading that finds it still there
/// makes the press. The device says what a tap on the button says, with no pointer event to
/// carry it, and the lift after it is no tap. The bar follows the clock on the panel alone:
/// the whole screen is not given again for it.
#[test]
fn the_confirm_button_of_a_screen_that_signs_is_pressed_by_holding_it() {
    let (mut s, mut pointer, mut slide, (x, y), signed) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );
    assert_eq!(
        s.screen().hold,
        Some(HoldVm {
            button: confirm_rank(&s),
            done: 0,
            words: None
        }),
        "the bar is empty"
    );
    assert!(
        s.take_screen().is_none() && s.take_bar().is_none(),
        "and nothing is given to the panel yet"
    );

    // half the count: the bar is half way, and the bar alone is given again
    later(&mut s, HOLD_MS / 2);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    assert_eq!(s.screen().hold.map(|h| h.done), Some(500));
    assert_eq!(s.take_bar(), Some(confirm_rank(&s)), "the bar alone");
    assert!(s.take_screen().is_none(), "not the whole screen");
    assert_eq!(s.take_bar(), None, "and once");

    // a reading at once: the bar did not move a step, and nothing is given
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    assert!(
        s.take_bar().is_none() && s.take_screen().is_none(),
        "nothing moved a step"
    );
    assert!(s.model().in_host_request());

    // the count: the press is made where the finger is
    later(&mut s, HOLD_MS / 2);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(
        rest.is_none(),
        "a finger that rests tells the pointer nothing: {rest:?}"
    );
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert!(
        said.iter()
            .any(|e| e["event"] == "ack" && e["cmd"] == "click" && e["ok"] == true),
        "{said:?}"
    );
    assert_eq!(s.model().state, "menu.main");
    assert!(!s.model().in_host_request());
    assert!(
        s.take_screen().is_some(),
        "the panel is given the screen the press brought"
    );
    assert!(s.screen().hold.is_none(), "and the bar is gone with it");

    // the lift after the press is no tap
    let (up, more) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| (e.phase, e.tap)), Some((Phase::Up, false)));
    assert!(more.is_empty(), "{more:?}");
}

/// #535. A short tap on Confirm confirms nothing: the request waits, the device says nothing,
/// and the button reads "hold to confirm" until the screen is shown again. The words are the
/// panel's alone.
#[test]
fn a_short_tap_on_confirm_confirms_nothing_and_the_button_says_why() {
    let (mut s, mut pointer, mut slide, (x, y), _) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);

    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "a short tap is no tap on this button: {said:?}"
    );
    assert!(said.is_empty(), "and the device says nothing: {said:?}");
    assert!(s.model().in_host_request(), "the request waits");
    assert_eq!(
        s.screen().hold,
        Some(HoldVm {
            button: confirm_rank(&s),
            done: 0,
            words: Some(HOLD_WORDS)
        }),
        "the button says why"
    );
    assert!(
        s.take_screen().is_some(),
        "the panel is given the screen with the words"
    );

    // the words stay while the screen is up, and go when the screen is shown again
    later(&mut s, HOLD_MS);
    finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(s.screen().hold.map(|h| h.words), Some(Some(HOLD_WORDS)));
    assert!(s.take_screen().is_none(), "nothing new for the panel");
    let (_, said) = ask(&mut s, r#"{"cmd":"click","text":"Cancel"}"#);
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!("error: User cancelled"))
    );
    assert!(
        s.screen().hold.is_none(),
        "another screen: no words on its buttons"
    );
    assert_eq!(s.model().state, "menu.main");
}

/// #535. The words of a short tap stay while a finger holds the button after it, and the
/// screen is not given again for a hold that begins: the bar is empty and the pixels are
/// the same.
#[test]
fn the_words_stay_while_a_finger_holds_the_button_after_a_short_tap() {
    let (mut s, mut pointer, mut slide, (x, y), signed) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    finger(&mut s, &mut pointer, &mut slide, None);
    let button = confirm_rank(&s);
    assert!(s.take_screen().is_some(), "the words come");

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(
        s.screen().hold,
        Some(HoldVm {
            button,
            done: 0,
            words: Some(HOLD_WORDS)
        })
    );
    assert!(
        s.take_screen().is_none(),
        "the pixels did not change: the panel is not given the screen again"
    );

    // a fifth of the count: five steps of the bar
    later(&mut s, HOLD_MS / 5);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    assert_eq!(
        s.screen().hold.map(|h| (h.done, h.words)),
        Some((200, Some(HOLD_WORDS))),
        "the bar grows under the words"
    );
    assert_eq!(s.take_bar(), Some(button));
    assert!(s.take_screen().is_none());

    later(&mut s, HOLD_MS * 4 / 5);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
    assert!(
        s.screen().hold.is_none(),
        "the words are gone with the screen"
    );
}

/// #535. The press is made on a reading after the count that finds the finger on the button,
/// not by the clock alone: a finger that comes up at the count, before the device read it
/// there, confirms nothing.
#[test]
fn a_lift_at_the_count_before_a_reading_found_the_finger_confirms_nothing() {
    let (mut s, mut pointer, mut slide, (x, y), _) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));

    later(&mut s, HOLD_MS - 1);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(
        rest.is_none() && said.is_empty(),
        "a reading before the count presses nothing: {rest:?} {said:?}"
    );
    assert_eq!(s.screen().hold.map(|h| h.done), Some(980));

    // the clock passes the count, and the finger is gone before the device read it there
    later(&mut s, 1);
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| (e.phase, e.tap)), Some((Phase::Up, false)));
    assert!(
        said.is_empty() && s.model().in_host_request(),
        "no signature: {said:?}"
    );
    assert_eq!(s.screen().hold.map(|h| h.words), Some(Some(HOLD_WORDS)));
}

/// #535. A finger that leaves the Confirm button before the count ends the hold: nothing is
/// confirmed, the button says why, and the finger that comes up over Cancel presses nothing,
/// as it went down on Confirm.
#[test]
fn a_finger_that_leaves_confirm_before_the_count_confirms_nothing() {
    let (mut s, mut pointer, mut slide, (x, y), _) = at_the_sign_screen();
    let (cx, cy) = place_of("Cancel");
    seen_and_settled(&mut s, &mut pointer, &mut slide);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));

    // the finger slides over to Cancel
    let (moved, said) = finger(&mut s, &mut pointer, &mut slide, Some((cx, cy)));
    assert_eq!(moved.map(|e| e.phase), Some(Phase::Move), "{moved:?}");
    assert!(said.is_empty(), "nothing is confirmed: {said:?}");
    assert_eq!(
        s.screen().hold,
        Some(HoldVm {
            button: confirm_rank(&s),
            done: 0,
            words: Some(HOLD_WORDS)
        }),
        "the hold ended on the button: it says why"
    );
    assert!(s.model().in_host_request());

    // the count passes with the finger on Cancel, and it comes up there
    later(&mut s, HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((cx, cy)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "the finger went down on Confirm: its lift is no tap on Cancel"
    );
    assert!(said.is_empty(), "{said:?}");
    assert!(s.model().in_host_request());
}

/// #535. A finger that moves within the Confirm button still holds it: the hold is on the
/// button, not on a point of it.
#[test]
fn a_finger_that_moves_within_confirm_still_holds_it() {
    let (mut s, mut pointer, mut slide, (x, y), signed) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));

    // a tremble the pointer does not tell of, and a move it does
    let (none, said) = finger(&mut s, &mut pointer, &mut slide, Some((x + 2, y + 1)));
    assert!(none.is_none() && said.is_empty(), "{none:?} {said:?}");
    let (moved, said) = finger(
        &mut s,
        &mut pointer,
        &mut slide,
        Some((x + i64::from(MOVE_PX), y + i64::from(MOVE_PX))),
    );
    assert_eq!(moved.map(|e| e.phase), Some(Phase::Move), "{moved:?}");
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(
        s.screen().hold.map(|h| h.button),
        Some(confirm_rank(&s)),
        "the hold goes on"
    );
    assert!(s.model().in_host_request());

    later(&mut s, HOLD_MS);
    let (rest, said) = finger(
        &mut s,
        &mut pointer,
        &mut slide,
        Some((x + i64::from(MOVE_PX), y + i64::from(MOVE_PX))),
    );
    assert!(rest.is_none(), "{rest:?}");
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!(signed))
    );
}

/// #535. A hold is judged after what its reading did to the page. A finger that slides a row
/// up while it holds Confirm, and stays within the button, moves the review and ends the
/// hold, whether the slide is read one poll before the count or on the first reading after
/// it: no reading that moved the page under the finger makes the press.
#[test]
fn a_page_that_slides_under_a_holding_finger_ends_the_hold_on_any_reading() {
    let mut s = review(60);
    let (x, low, high) = {
        let confirm = s
            .screen()
            .buttons
            .iter()
            .find(|b| b.text == "Confirm")
            .expect("Confirm");
        let line_h = s.screen().pages[0].line_h;
        // low in the button, so that a row up from there is within it still
        assert!(
            line_h < confirm.h - 16,
            "a row is {line_h} px, the button {} px tall",
            confirm.h
        );
        (
            confirm.x + confirm.w / 2,
            confirm.y + confirm.h - 8,
            confirm.y + confirm.h - 8 - line_h,
        )
    };
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    assert_eq!(s.screen().pages[0].first, 0);

    // a slide on the first reading after the count: the page moves and the hold ends, as it
    // does before the count, and nothing is confirmed
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, low)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );
    assert_eq!(
        s.screen().hold.map(|h| h.button),
        Some(confirm_rank(&s)),
        "the hold began on Confirm"
    );
    later(&mut s, HOLD_MS);
    let (moved, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, high)));
    assert_eq!(moved.map(|e| e.phase), Some(Phase::Move), "{moved:?}");
    assert_eq!(s.screen().pages[0].first, 1, "the page moved a row");
    assert!(
        said.is_empty() && s.model().state == "tx.confirm",
        "nothing is confirmed: {said:?}"
    );
    assert!(
        s.screen().hold.is_none(),
        "and the hold ended with the page"
    );

    // the finger stays, and comes up where it is: nothing more
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, high)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty(), "{said:?}");

    // the same slide one poll before the count ends the hold the same way
    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, low)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");
    later(&mut s, HOLD_MS / 2);
    let (moved, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, high)));
    assert_eq!(moved.map(|e| e.phase), Some(Phase::Move), "{moved:?}");
    assert_eq!(s.screen().pages[0].first, 2, "the page moved a row again");
    assert!(
        said.is_empty() && s.model().state == "tx.confirm",
        "nothing is confirmed: {said:?}"
    );
    assert!(s.screen().hold.is_none());
    later(&mut s, HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, high)));
    assert!(rest.is_none() && said.is_empty(), "{rest:?} {said:?}");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty(), "{said:?}");

    // and a finger that holds still makes the press: the screen the spec gives a click on
    // Confirm of the review
    let said = hold(&mut s, &mut pointer, &mut slide, (x, low));
    assert!(
        said.iter()
            .any(|e| e["event"] == "ack" && e["cmd"] == "click" && e["ok"] == true),
        "the press is made: {said:?}"
    );
    assert_ne!(s.model().state, "tx.confirm", "{said:?}");
}
/// #535. A screen that comes up under a finger holding Confirm is nobody's: the hold ended
/// with the screen it began on, and the finger that stays on it and comes up presses nothing
/// on the screen that came up.
#[test]
fn a_hold_ends_with_the_screen_it_began_on() {
    let (mut s, mut pointer, mut slide, (x, y), _) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(s.screen().hold.map(|h| h.button), Some(confirm_rank(&s)));

    // the request is cancelled from the console while the finger holds: the home screen
    // comes up under it
    let (_, said) = ask(&mut s, r#"{"cmd":"click","text":"Cancel"}"#);
    assert!(told_host(&said).is_some(), "{said:?}");
    assert_eq!(s.model().state, "menu.main");
    assert!(
        s.screen().hold.is_none(),
        "no bar and no words on the screen that came up"
    );
    assert!(s.take_screen().is_some());

    // the finger stays past the count, where a button of the home screen may lie, and comes up
    later(&mut s, HOLD_MS);
    let (rest, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert!(rest.is_none(), "{rest:?}");
    assert!(
        said.is_empty(),
        "nothing is pressed on the screen that came up under the finger: {said:?}"
    );
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(s.model().state, "menu.main");
}

/// #535. The other screen that signs, a message, is held as the transaction's is; and the
/// console's `click` on Confirm stays a tap, as the legacy's is.
#[test]
fn the_confirm_of_a_message_to_sign_is_held_too_and_the_console_s_click_stays_a_tap() {
    let mut probe = session("menu.main");
    let (_, said) = ask(&mut probe, SIGN_MESSAGE);
    assert!(
        said.iter()
            .any(|e| e["event"] == "screen" && e["template"] == "prompt"),
        "{said:?}"
    );
    assert_eq!(probe.model().state, "prompt.signmessage");
    let confirm = probe
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Confirm")
        .expect("Confirm");
    let (x, y) = centre(confirm.x, confirm.y, confirm.w, confirm.h);

    let mut s = session("menu.main");
    ask(&mut s, SIGN_MESSAGE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    seen_and_settled(&mut s, &mut pointer, &mut slide);

    // a short tap confirms nothing
    finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty() && s.model().in_host_request(), "{said:?}");
    assert_eq!(s.screen().hold.map(|h| h.words), Some(Some(HOLD_WORDS)));

    // the hold makes the press: the host has its signature
    let said = hold(&mut s, &mut pointer, &mut slide, (x, y));
    let result = told_host(&said)
        .map(|e| e["result"].clone())
        .expect("the host is answered");
    assert!(
        result.as_str().is_some_and(|r| !r.starts_with("error")),
        "{result}"
    );
    assert_eq!(s.model().state, "menu.main");
    assert!(!s.model().in_host_request());

    // the console's click is a tap
    let mut tool = session("menu.main");
    ask(&mut tool, SIGN_MESSAGE);
    let (_, said) = ask(&mut tool, r#"{"cmd":"click","text":"Confirm"}"#);
    assert!(
        said.iter()
            .any(|e| e["event"] == "ack" && e["cmd"] == "click" && e["ok"] == true),
        "{said:?}"
    );
    assert!(!tool.model().in_host_request());
    assert!(tool.screen().hold.is_none(), "no finger: no words");
}

/// #535. Cancel is not held: a tap on it cancels a screen that is held, as a tap.
#[test]
fn cancel_on_a_screen_that_is_held_stays_a_tap() {
    let (cx, cy) = place_of("Cancel");
    let (mut s, mut pointer, mut slide, _, _) = at_the_sign_screen();
    seen_and_settled(&mut s, &mut pointer, &mut slide);

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((cx, cy)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");
    assert!(s.screen().hold.is_none(), "no hold on Cancel");

    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true), "{said:?}");
    assert_eq!(
        told_host(&said).map(|e| e["result"].clone()),
        Some(json!("error: User cancelled"))
    );
    assert_eq!(s.model().state, "menu.main");
}

/// #535. Only the screens that sign are held: on any other screen Confirm is a tap.
#[test]
fn on_a_screen_that_signs_nothing_confirm_is_a_tap() {
    let mut probe = session("menu.main");
    ask(&mut probe, r#"{"cmd":"host","request":"setlabel Bar"}"#);
    assert_eq!(probe.model().state, "prompt.setlabel");
    let confirm = probe
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Confirm")
        .expect("Confirm");
    let (x, y) = centre(confirm.x, confirm.y, confirm.w, confirm.h);

    let mut s = session("menu.main");
    ask(&mut s, r#"{"cmd":"host","request":"setlabel Bar"}"#);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    seen_and_settled(&mut s, &mut pointer, &mut slide);

    let (down, said) = finger(&mut s, &mut pointer, &mut slide, Some((x, y)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    assert!(said.is_empty(), "{said:?}");
    assert!(s.screen().hold.is_none(), "no hold begins");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(true), "{said:?}");
    assert!(
        said.iter()
            .any(|e| e["event"] == "ack" && e["cmd"] == "click" && e["ok"] == true),
        "{said:?}"
    );
}
