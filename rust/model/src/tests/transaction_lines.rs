//! The lines of the pages of the confirmation of a signature in what the device says of the
//! screen. The legacy's simulator lists the labels of both pages of `TransactionScreen`, the
//! one the switch of the details hides too; the device said the one label of the template and
//! no line, where every amount and every address of the request is.

use super::*;

/// The summary of the request, as the wallet writes it for the page: the output, its address
/// as the legacy writes it (one label of three lines, the last padded), the fee.
const SUMMARY: [&str; 3] = [
    "0.10000000 tBTC to",
    "bcrt1q 9sf2z3 x74jfv \ndcm7ez jld4sh crs9k8 \n4yew26 2e            ",
    "Fee: 11139 satoshi (0.11%)",
];

/// The page of the details: the inputs and the outputs of the request.
const DETAILS: [&str; 3] = ["1 INPUT", "0: 0.98998026 tBTC from Default", "2 OUTPUTS"];

fn lines_of(lines: &[&str]) -> Vec<String> {
    lines.iter().map(|l| l.to_string()).collect()
}

/// The model on the confirmation, the pages as the wallet wrote them.
fn confirmed() -> Model {
    let (mut model, _) = vm_of("tx.confirm");
    model.set("page lines", Var::List(lines_of(&SUMMARY)));
    model.set("page2 lines", Var::List(lines_of(&DETAILS)));
    model
}

/// The lines of the pages among what the device says: the label of the template is left out,
/// whether the device says it being the matter of another cause.
fn the_lines(labels: &[String]) -> Vec<String> {
    labels
        .iter()
        .filter(|l| *l != "Show detailed information")
        .cloned()
        .collect()
}

fn said_and_drawn(model: &Model) -> (Vec<String>, Vec<String>) {
    let snap = model.snapshot();
    let page = snapshot_widgets(&model.spec, model, &snap)
        .pages
        .into_iter()
        .next()
        .expect("a page on the confirmation");
    let rows = page
        .rows
        .iter()
        .map(|r| r.text.trim_end().to_string())
        .collect();
    (snap.labels, rows)
}

/// The confirmation says the lines of its two pages, the summary then the details, after the
/// label of its template; and the page that is up draws the lines said of it, the address in
/// its three lines.
#[test]
fn the_confirmation_says_the_lines_of_its_two_pages() {
    let model = confirmed();
    let (labels, rows) = said_and_drawn(&model);
    let mut want = lines_of(&SUMMARY);
    want.extend(lines_of(&DETAILS));
    assert_eq!(the_lines(&labels), want);
    assert_eq!(
        rows,
        [
            "0.10000000 tBTC to",
            "bcrt1q 9sf2z3 x74jfv",
            "dcm7ez jld4sh crs9k8",
            "4yew26 2e",
            "Fee: 11139 satoshi (0.11%)",
        ],
        "the page breaks the address where its line breaks, and draws no padding"
    );

    // the switch of the details on: the other page is up and draws its lines
    let mut model = model;
    model.set("details", Var::Bool(true));
    let (labels, rows) = said_and_drawn(&model);
    assert_eq!(
        the_lines(&labels),
        want,
        "the device says both pages either way"
    );
    assert_eq!(rows, lines_of(&DETAILS));
}

/// A screen with no page says no line, whatever holds one; and the prompts a request goes
/// through before its confirmation, which have the page of the template and draw none, say
/// none: the legacy shows them as screens of their own, and its registry holds their labels
/// alone.
#[test]
fn a_screen_without_a_page_says_no_line() {
    for state in [
        "alert.tx_signed",
        "prompt.sighash",
        "prompt.already_signed",
        "prompt.unknown_wallet",
    ] {
        let (mut model, _) = vm_of(state);
        model.set("page lines", Var::List(lines_of(&SUMMARY)));
        model.set("page2 lines", Var::List(lines_of(&DETAILS)));
        let labels = model.snapshot().labels;
        assert!(
            !labels.iter().any(|l| l == "1 INPUT" || l == "Fee: 11139 satoshi (0.11%)"),
            "the lines of a page are said on {state}: {labels:?}"
        );
    }
}

/// A warning is said as the label the legacy registers: "WARNING!" over the warnings of the
/// transaction, the rest one under the other; "WARNING! <the first>" over those of an output
/// (transaction.py:68-72, 97-99, 279-285). The glyph the wallet marks the lines with is not
/// said.
#[test]
fn a_warning_is_said_as_the_label_the_legacy_registers() {
    let (mut model, _) = vm_of("tx.confirm");
    let warning = format!("{WARNED}Mixed inputs from different wallets!");
    model.set(
        "page lines",
        Var::List(vec![
            format!("{WARNED}WARNING!"),
            warning.clone(),
            "0.10000000 tBTC to".to_string(),
            format!("{WARNED}WARNING! Unverified input"),
            format!("{WARNED}An unusual fee"),
        ]),
    );
    model.set(
        "page2 lines",
        Var::List(vec![format!("{WARNED}WARNING!"), warning, "1 INPUT".to_string()]),
    );
    assert_eq!(
        the_lines(&model.snapshot().labels),
        [
            "WARNING!\nMixed inputs from different wallets!",
            "0.10000000 tBTC to",
            "WARNING! Unverified input\nAn unusual fee",
            "WARNING!\nMixed inputs from different wallets!",
            "1 INPUT",
        ]
    );
}
