//! The lines of the confirmation of a signature, read back from the pixels of the board, and
//! what the device says of them. The wallet writes the summary of the request for one page of
//! the screen and its details for the other; the panel drew them, and the device said no line
//! of either, where every amount and every address of the request is.

use specte_device::{Board, Session};
use specte_model::{Clock, Model, Spec, Var, VectorCrypto};
use specte_render::{draw, parse_color, Canvas};
use std::collections::BTreeMap;

use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::RgbColor;
use serde_json::{json, Value as J};

/// A clock that does not move: no screen here waits for one.
struct Still;

impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

struct TestBoard;

impl Board for TestBoard {
    fn status(&mut self) -> J {
        json!({ "sd": false })
    }

    fn identity(&mut self) -> J {
        json!({ "board": "loopback", "wallet": false, "crypto": "vector" })
    }
}

/// The summary of the request, as the wallet writes it for the page.
const SUMMARY: [&str; 3] = [
    "0.10000000 tBTC to",
    "bcrt1q 9sf2z3 x74jfv \ndcm7ez jld4sh crs9k8 \n4yew26 2e            ",
    "Fee: 11139 satoshi (0.11%)",
];

/// The page of the details.
const DETAILS: [&str; 2] = ["1 INPUT", "2 OUTPUTS"];

/// The device on the confirmation, the pages as the wallet wrote them, and its screen as the
/// panel drew it.
fn on_the_confirmation() -> (Session, Vec<Rgb888>) {
    let spec = Spec::load();
    let crypto = VectorCrypto::new(&spec);
    let mut vars = BTreeMap::new();
    vars.insert(
        "page lines".to_string(),
        Var::List(SUMMARY.iter().map(|l| l.to_string()).collect()),
    );
    vars.insert(
        "page2 lines".to_string(),
        Var::List(DETAILS.iter().map(|l| l.to_string()).collect()),
    );
    let session = Session::new(Model::with_crypto(
        spec,
        "tx.confirm",
        vars,
        Box::new(Still),
        Box::new(crypto),
    ));
    let mut pixels = vec![Rgb888::BLACK; 480 * 800];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(480, 800)).expect("the panel's size"),
        session.screen(),
    );
    (session, pixels)
}

/// How many pixels of the cell (`x`, `y`, `w`, `h`) of the screen are not of the ground.
fn ink_in(pixels: &[Rgb888], cell: (usize, usize, usize, usize), ground: Rgb888) -> usize {
    let (x, y, w, h) = cell;
    (y..y + h)
        .flat_map(|row| (x..x + w).map(move |column| (column, row)))
        .filter(|(column, row)| pixels[row * 480 + column] != ground)
        .count()
}

/// The screen the console hears of, once the harness asks for it.
fn screen(session: &mut Session) -> J {
    let mut out = Vec::new();
    session.command(br#"{"cmd":"screen"}"#, &mut out, &mut TestBoard);
    let events: Vec<J> = out
        .iter()
        .map(|raw| serde_json::from_str(raw).expect("a json event"))
        .collect();
    events
        .into_iter()
        .find(|e| e["event"] == "screen")
        .expect("a screen event")
}

#[test]
fn the_panel_draws_the_lines_of_the_summary_and_the_device_says_them() {
    let (mut session, pixels) = on_the_confirmation();
    // the device says the label of its template and the lines of both pages
    let event = screen(&mut session);
    // (the label of the template, "Show detailed information", is the matter of another cause)
    let labels: Vec<&str> = event["labels"]
        .as_array()
        .expect("the labels")
        .iter()
        .map(|l| l.as_str().unwrap_or(""))
        .filter(|l| *l != "Show detailed information")
        .collect();
    assert_eq!(
        labels,
        [
            "0.10000000 tBTC to",
            "bcrt1q 9sf2z3 x74jfv \ndcm7ez jld4sh crs9k8 \n4yew26 2e            ",
            "Fee: 11139 satoshi (0.11%)",
            "1 INPUT",
            "2 OUTPUTS",
        ]
    );
    // and the panel draws them: each line of the summary a row of the page, under the row
    // before it, the address on three
    let ground = parse_color(&session.screen().background);
    let page = &session.screen().pages[0];
    assert_eq!(page.rows.len(), 5);
    let row = |at: usize| {
        (
            page.x as usize,
            (page.y + (at as i64) * page.line_h) as usize,
            page.w as usize,
            page.line_h as usize,
        )
    };
    for (at, text) in [
        "0.10000000 tBTC to",
        "bcrt1q 9sf2z3 x74jfv",
        "dcm7ez jld4sh crs9k8",
        "4yew26 2e",
        "Fee: 11139 satoshi (0.11%)",
    ]
    .iter()
    .enumerate()
    {
        assert_eq!(page.rows[at].text.trim_end(), *text);
        assert!(
            ink_in(&pixels, row(at), ground) > 20,
            "the row {text:?} is drawn"
        );
    }
    assert_eq!(
        ink_in(&pixels, row(6), ground),
        0,
        "nothing under the lines"
    );
}
