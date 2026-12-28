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
