//! The command `card`: a host speaks to the card of the board as a reader does.

use super::*;

/// A board with a card: what it was asked, in order, and what it answers to each.
struct CardBoard {
    asked: Vec<CardAsk>,
    answers: Vec<Result<Vec<u8>, &'static str>>,
}

impl Board for CardBoard {
    fn status(&mut self) -> J {
        J::Null
    }

    fn identity(&mut self) -> J {
        J::Null
    }

    fn card(&mut self, ask: CardAsk) -> Result<Vec<u8>, String> {
        self.asked.push(ask);
        self.answers.remove(0).map_err(|why| why.to_string())
    }
}

fn card_board(answers: Vec<Result<Vec<u8>, &'static str>>) -> CardBoard {
    CardBoard {
        asked: Vec::new(),
        answers,
    }
}

#[test]
fn an_apdu_goes_to_the_card_and_its_answer_comes_back_in_hex() {
    let mut s = session("menu.main");
    let mut board = card_board(vec![Ok(vec![0x6F, 0x00, 0x90, 0x00])]);
    let mut out = Vec::new();
    let flow = s.command(
        br#"{"cmd":"card","apdu":"00 A4 04 00 06 a0 00 00 00 03 00"}"#,
        &mut out,
        &mut board,
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(
        board.asked,
        [CardAsk::Transmit(vec![
            0x00, 0xA4, 0x04, 0x00, 0x06, 0xA0, 0x00, 0x00, 0x00, 0x03, 0x00
        ])]
    );
    assert_eq!(
        parsed(out),
        [
            json!({"event": "card", "seq": 1, "hex": "6f009000"}),
            json!({"event": "ack", "cmd": "card", "ok": true, "error": null, "seq": 1}),
        ]
    );
}

#[test]
fn the_card_is_taken_from_cold_and_asked_whether_one_is_seated() {
    let mut s = session("menu.main");
    let mut board = card_board(vec![Ok(vec![0x3B, 0xD5]), Ok(vec![1])]);
    let mut out = Vec::new();
    s.command(br#"{"cmd":"card","reset":true}"#, &mut out, &mut board);
    s.command(br#"{"cmd":"card","present":true}"#, &mut out, &mut board);
    assert_eq!(board.asked, [CardAsk::Reset, CardAsk::Present]);
    let said = parsed(out);
    assert_eq!(said[0], json!({"event": "card", "seq": 1, "hex": "3bd5"}));
    assert_eq!(said[2], json!({"event": "card", "seq": 2, "hex": "01"}));
    assert!(said[1]["ok"].as_bool().unwrap() && said[3]["ok"].as_bool().unwrap());
}

#[test]
fn why_the_board_could_not_is_the_answer_of_the_card_event() {
    let mut s = session("menu.main");
    let mut board = card_board(vec![Err("failed to communicate with card")]);
    let mut out = Vec::new();
    s.command(br#"{"cmd":"card","apdu":"00"}"#, &mut out, &mut board);
    assert_eq!(
        parsed(out),
        [
            json!({"event": "card", "seq": 1, "error": "failed to communicate with card"}),
            json!({"event": "ack", "cmd": "card", "ok": true, "error": null, "seq": 1}),
        ]
    );
}

#[test]
fn a_board_without_a_card_a_host_can_speak_to_says_so() {
    let mut s = session("menu.main");
    let (flow, said) = ask(&mut s, r#"{"cmd":"card","apdu":"00a4040000"}"#);
    assert_eq!(flow, Flow::Open);
    assert_eq!(
        said,
        [
            json!({"event": "card", "seq": 1, "error": "this board has no card a host can speak to"}),
            json!({"event": "ack", "cmd": "card", "ok": true, "error": null, "seq": 1}),
        ]
    );
}

#[test]
fn a_line_that_asks_nothing_of_the_card_is_refused_and_the_board_is_not_asked() {
    let mut s = session("menu.main");
    let mut board = card_board(Vec::new());
    for (line, why) in [
        (
            r#"{"cmd":"card"}"#,
            "a card command wants apdu, reset or present",
        ),
        (r#"{"cmd":"card","apdu":"00 zz"}"#, "the apdu is not hex: z"),
        (r#"{"cmd":"card","apdu":"90-00"}"#, "the apdu is not hex: -"),
        (
            r#"{"cmd":"card","apdu":"abc"}"#,
            "the apdu is not hex: a byte of one digit",
        ),
        (
            r#"{"cmd":"card","apdu":42}"#,
            "a card command wants apdu, reset or present",
        ),
    ] {
        let mut out = Vec::new();
        s.command(line.as_bytes(), &mut out, &mut board);
        assert_eq!(
            parsed(out),
            [json!({"event": "ack", "cmd": "card", "ok": false, "error": why, "seq": 0})],
            "{line}"
        );
    }
    assert!(board.asked.is_empty());
    assert_eq!(s.seq(), 0);
}

#[test]
fn the_event_of_the_card_is_what_a_host_waiting_for_an_acknowledgement_collects() {
    // the way a port of the harness reads: the acknowledgement ends the exchange, and the
    // event before it is the answer
    let mut s = session("menu.main");
    let mut board = card_board(vec![Ok(vec![0x61, 0x10])]);
    let mut out = Vec::new();
    s.command(br#"{"cmd":"card","apdu":"FF 00"}"#, &mut out, &mut board);
    assert_eq!(out.len(), 2);
    let ack: J = serde_json::from_str(out.last().unwrap()).unwrap();
    assert_eq!(ack["event"], "ack");
    assert_eq!(board.asked, [CardAsk::Transmit(vec![0xFF, 0x00])]);
}
