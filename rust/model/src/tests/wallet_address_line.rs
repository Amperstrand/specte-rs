//! The line of the address on the screen of a wallet: the `message` row of `wallet_address`,
//! to which the state gives no message, filled with the address as the legacy writes it
//! (`format_addr`, src/gui/common.py:195-210; `src/apps/wallets/screens.py:18-21`).

use super::*;

/// The first address of the test wallet: the one the legacy's simulator shows in the captures
/// of the campaign (story `qr.wallet_export`), and the one the wallet derives for it.
const A0: &str = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";

/// The model on the screen of a wallet that shows `address`.
fn on_the_wallet(address: &str) -> Model {
    let (mut model, _) = vm_of("wallet.address");
    model
        .vars
        .insert("address".into(), Var::Str(address.into()));
    model
}

#[test]
fn an_address_is_written_as_the_legacy_writes_it() {
    // the strings are what the legacy's own `format_addr(addr, words=4)` gives for public addresses
    assert_eq!(
        format_addr("bcrt1q8asgdxv3v0qavca3d9mqy20x57kvkemry2p8pm", 6, 4),
        "bcrt1q 8asgdx v3v0qa vca3d9 \nmqy20x 57kvke mry2p8 pm     "
    );
    assert_eq!(
        format_addr("bcrt1qj8cmp0kp7dghgh8mwlcep43fxg6zlnel64tkmw", 6, 4),
        "bcrt1q j8cmp0 kp7dgh gh8mwl \ncep43f xg6zln el64tk mw     "
    );
    // the vector of BIP-173, 42 letters: the last line is padded to the length of a line
    assert_eq!(
        format_addr("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", 6, 4),
        "bc1qw5 08d6qe jxtdg4 y5r3za \nrvary0 c5xw7k v8f3t4        "
    );
    // 62 letters take three lines
    assert_eq!(
        format_addr(
            "bc1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3qccfmv3",
            6,
            4
        ),
        "bc1qrp 33g0q5 c5txsp 9arysr \nx4k6zd kfs4nc e4xj0g dcccef \nvpysxf 3qccfm v3            "
    );
    assert_eq!(format_addr("", 6, 4), "");
}

#[test]
fn the_screen_of_a_wallet_shows_its_address_in_groups_of_six() {
    let model = on_the_wallet(A0);
    // the text the legacy's simulator lists on this screen
    let line = "bcrt1q 6rz28m cfaxtm d6v789 \nl9rrlr usdprr 9pz3cp pk     ";
    assert_eq!(format_addr(A0, 6, 4), line);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // under the code, in the box of its row: white, centered, in the mono font of 22 px
    // (`self.message.set_style`, src/apps/wallets/screens.py:27-32); the spaces the legacy
    // pads its lines with are not drawn (the view model ends each line at its last letter)
    let drawn = vm
        .labels
        .iter()
        .find(|l| l.y == 478)
        .expect("the address is drawn");
    assert_eq!(
        drawn.text,
        "bcrt1q 6rz28m cfaxtm d6v789\nl9rrlr usdprr 9pz3cp pk"
    );
    assert_eq!(
        (
            drawn.x,
            drawn.w,
            drawn.h,
            drawn.size,
            drawn.color.as_str(),
            drawn.center
        ),
        (20, 440, 48, 22, "#FFFFFF", true)
    );
    // and the device says it, whole, as the simulator of the legacy lists the message of the screen
    assert_eq!(model.snapshot().labels, [line]);
}

/// A P2WSH address, the vector of BIP-173: 62 letters, three lines on the screen.
const A3: &str = "bc1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3qccfmv3";

/// The warning the legacy shows under an address beyond the gap of its wallet
/// (`update_address`, src/apps/wallets/screens.py:113-117).
const GAP: &str = "This address exceeds the gap limit.\nYour watching wallet may not track balance received to it!";

/// The model on the screen of a wallet that shows `address`, with the warning of a gap.
fn on_the_wallet_beyond_the_gap(address: &str) -> Model {
    let (mut model, _) = vm_of("wallet.address");
    model
        .vars
        .insert("address".into(), Var::Str(address.into()));
    model.vars.insert("warning".into(), Var::Str(GAP.into()));
    model
}

/// Where the address and the warning stand: (y, height) of each.
fn address_and_warning(vm: &ScreenWidgets, address: &str) -> ((i64, i64), (i64, i64)) {
    let at = |text: &str| {
        let l = vm
            .labels
            .iter()
            .find(|l| l.text == text)
            .unwrap_or_else(|| panic!("{text:?} is drawn: {:?}", vm.labels));
        (l.y, l.h)
    };
    (
        at(&format_addr(address, 6, 4)
            .lines()
            .map(str::trim_end)
            .collect::<Vec<_>>()
            .join("\n")),
        at(GAP),
    )
}

#[test]
fn the_warning_stands_under_the_address_by_the_height_the_address_takes() {
    // the legacy aligns the warning under the message by the height the label of the
    // message takes, 15 px below it (src/apps/wallets/screens.py:44), and that label is as
    // high as its lines (add_label sets its width alone, src/gui/common.py:131-134)
    let model = on_the_wallet_beyond_the_gap(A0);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // two lines: the address fills its box of 48, the warning 15 px under it. The places
    // are the theme's, 24 px a line; the legacy's simulator measures the warning at 545
    // and at 572 (`DIV.label-lines-without-the-space-between`)
    assert_eq!(address_and_warning(&vm, A0), ((478, 48), (541, 36)));
    let model = on_the_wallet_beyond_the_gap(A3);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // three lines: the label grows to 72, and the warning follows it, over no line of the
    // address; its two lines (36) end above the button of Settings (610), as on the legacy
    assert_eq!(address_and_warning(&vm, A3), ((478, 72), (565, 36)));
    // the legacy's side, read on its simulator by the second reader of #601: the mono font
    // of 22 is 25 px a line and LVGL keeps 2 px between the lines of a label
    // (`DIV.label-lines-without-the-space-between`). The rule and its numbers, side by
    // side; a record of the simulator that a test could read is not in the tree
    assert_eq!(
        (478 + 2 * 25 + 2 + 15, 478 + 3 * 25 + 2 * 2 + 15),
        (545, 572)
    );
    // one line: the label is as high as that line, and the warning follows it; the legacy
    // gives a line 25 px and the warning 518. No address takes one line at 27 letters a
    // line (the shortest are 34 characters), and the template's box is no floor
    const A1: &str = "bcrt1qabcdef";
    let one = on_the_wallet_beyond_the_gap(A1);
    let vm = snapshot_widgets(&one.spec, &one, &one.snapshot());
    assert_eq!(address_and_warning(&vm, A1), ((478, 24), (517, 36)));
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let warning = vm
        .labels
        .iter()
        .find(|l| l.text == GAP)
        .expect("the warning");
    assert_eq!((warning.x, warning.w), (20, 440));
    assert!(warning.y + warning.h <= 610);
    // as the legacy styles it: in the font of the note above the code (16 px), in the
    // colour of a warning, centred as every label of add_label (screens.py:41-47,
    // common.py:135); a row of no style drew it in the size of the body, in no colour
    // named, from the left
    assert_eq!(
        (warning.size, warning.color.as_str(), warning.center),
        (16, "#FF9A00", true)
    );
    // and the device says the address as the legacy writes it, padded, then the warning
    assert_eq!(
        model.snapshot().labels,
        [format_addr(A3, 6, 4), GAP.to_string()]
    );
}

#[test]
fn the_warning_of_the_gap_is_cut_where_the_legacy_shows_it_whole() {
    // the second line of the warning is 58 characters. In the legacy's font of 16, which
    // is proportional, it is 407 px and one line (src/apps/wallets/screens.py:116-117);
    // the port's font is a mono bitmap, 9 px a glyph (rust/board/render/src/text.rs,
    // `font_for`), and a label of a row does not wrap: the line is 522 px in a row of 440
    // and is cut with three dots. Pinned here until a row wraps, and on the pixels of the
    // panel by the test of the device; the ledger says it
    // (`DIV.label-cut-where-the-legacy-wraps`, specte-rs #623)
    let model = on_the_wallet_beyond_the_gap(A3);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let warning = vm
        .labels
        .iter()
        .find(|l| l.text == GAP)
        .expect("the warning");
    assert!(!warning.wrap);
    assert_eq!(
        (
            GAP.lines().nth(1).expect("two lines").chars().count(),
            warning.w
        ),
        (58, 440)
    );
}

#[test]
fn a_row_follows_the_message_alone() {
    // `follows` and `gap` are carried into the compiled spec for any label
    // (tools/compile_spec.py), and the model knows one value: a row that follows another
    // row, or a misspelt one, would compile and place nothing. The validator of the spec
    // is a file of D1; the templates are read here instead
    let (model, _) = vm_of("wallet.address");
    for (name, tpl) in &model.spec.templates {
        for w in tpl["widgets"].as_array().into_iter().flatten() {
            if let Some(follows) = w.get("follows") {
                assert_eq!(
                    follows.as_str(),
                    Some("message"),
                    "{name}: a row follows {follows}"
                );
            }
        }
    }
}

#[test]
fn without_an_address_the_screen_shows_no_line_and_says_none() {
    let model = on_the_wallet("");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(vm.labels.iter().all(|l| l.y != 478));
    assert!(model.snapshot().labels.is_empty());
}

#[test]
fn a_state_with_a_message_of_its_own_shows_that_message() {
    let (model, vm) = vm_of("xpub.show");
    let st = &model.spec.states["xpub.show"];
    assert!(st.message.as_deref().is_some_and(|m| !m.is_empty()));
    assert_eq!(model.row_message(st), "");
    // the message row shows the message of the state, never the text of its own row
    assert!(vm
        .labels
        .iter()
        .all(|l| !l.text.contains("fingerprint/path")));
}
