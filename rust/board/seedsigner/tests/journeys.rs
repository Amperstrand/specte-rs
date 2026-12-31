//! The journeys of the SeedSigner frontend on the real wallet: every step is a press of a
//! button of the device through the public `Ui`, and every expectation is read from the
//! snapshot the console would hear. The words are the test mnemonic of the stories
//! (`abandon ... about`): synthetic, public, and the one the whole tree tests with.

use specte_crypto::{Network, RealCrypto};
use specte_model::{Clock, Crypto, Snapshot};
use specte_seedsigner::ui::Ui;
use specte_seedsigner::view::View;
use zeroize::Zeroizing;

const TWELVE: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const TWENTY_FOUR: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";
/// The master fingerprint of `TWELVE`: the value every wallet gives the test mnemonic.
const TWELVE_FINGERPRINT: &str = "73c5da0a";

struct Still;
impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

fn boot() -> Ui {
    Ui::new(
        Box::new(RealCrypto::new(Network::Regtest)),
        Box::new(Still),
        "mainnet",
        240,
        240,
    )
}

fn keys(ui: &mut Ui, keys: &[specte_model::input::Key]) {
    for k in keys {
        assert!(ui.key(*k));
    }
}

use specte_model::input::Key;

fn snap(ui: &Ui) -> Snapshot {
    ui.snapshot()
}

fn texts(ui: &Ui) -> Vec<String> {
    snap(ui).buttons.iter().map(|b| b.text.clone()).collect()
}

/// Moves the cursor of the mnemonic keyboard onto a letter with the joystick, as a person
/// would, and locks the letter in.
fn lock_letter(ui: &mut Ui, c: char) {
    let target = c as usize - 'a' as usize;
    let (tr, tc) = (target / 6, target % 6);
    let (r, _) = ui.cursor().expect("a keyboard is up");
    if tr > r {
        keys(ui, &vec![Key::Down; tr - r]);
    } else if tr < r {
        keys(ui, &vec![Key::Up; r - tr]);
    }
    let (_, c1) = ui.cursor().unwrap();
    let rights = (tc + 6 - c1) % 6;
    keys(ui, &vec![Key::Right; rights]);
    assert_eq!(ui.cursor(), Some((tr, tc)), "the cursor is on {c}");
    keys(ui, &[Key::Press]);
}

/// Types a whole word with the joystick and takes it from the list of words that match.
fn type_word(ui: &mut Ui, word: &str) {
    for c in word.chars() {
        lock_letter(ui, c);
    }
    let s = snap(ui);
    assert_eq!(s.labels.first().map(String::as_str), Some(word), "the word is the first match: {:?}", s.labels);
    assert!(s.note.ends_with("highlight=0"));
    keys(ui, &[Key::Key2]);
}

fn enter_mnemonic(ui: &mut Ui, words: &[&str]) {
    for (i, w) in words.iter().enumerate() {
        assert_eq!(snap(ui).title, format!("Seed Word #{}", i + 1));
        type_word(ui, w);
    }
}

fn twelve() -> Vec<&'static str> {
    vec![
        "abandon", "abandon", "abandon", "abandon", "abandon", "abandon", "abandon", "abandon", "abandon", "abandon",
        "abandon", "about",
    ]
}

#[test]
fn the_device_boots_into_the_home_screen() {
    let ui = boot();
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "MainMenuView");
    assert_eq!(s.title, "Home");
    assert_eq!(texts(&ui), ["Scan", "Seeds", "Tools", "Settings"]);
    assert_eq!(s.note, "focus=0");
    assert_eq!(ui.depth(), 1);
}

#[test]
fn the_joystick_moves_the_focus_of_the_home_grid_and_the_power_button_is_reached() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right]);
    assert_eq!(snap(&ui).note, "focus=1");
    keys(&mut ui, &[Key::Down]);
    assert_eq!(snap(&ui).note, "focus=3");
    keys(&mut ui, &[Key::Down, Key::Right]);
    assert_eq!(snap(&ui).note, "focus=3", "the grid ends at its corner");
    keys(&mut ui, &[Key::Left]);
    assert_eq!(snap(&ui).note, "focus=2");
    keys(&mut ui, &[Key::Up]);
    assert_eq!(snap(&ui).note, "focus=0");
    keys(&mut ui, &[Key::Up]);
    assert_eq!(snap(&ui).note, "focus=top", "up from the top row: the power button");
    keys(&mut ui, &[Key::Press]);
    assert_eq!(snap(&ui).title, "Reset / Power");
    assert_eq!(texts(&ui), ["Restart", "Power off"]);
    keys(&mut ui, &[Key::Left, Key::Press]);
    assert_eq!(snap(&ui).title, "Home", "back is the back arrow");
}

#[test]
fn the_back_stack_unwinds_to_the_home_screen() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press]); // Seeds
    // with no seed loaded the menu of seeds is skipped: the entry of a seed comes at once,
    // with nothing behind it (seed_views.py:36-38)
    assert_eq!(snap(&ui).title, "Load a Seed");
    assert_eq!(texts(&ui), ["Scan a SeedQR", "Enter 12-word seed", "Enter 24-word seed", "Create a seed"]);
    assert_eq!(ui.depth(), 1);
    keys(&mut ui, &[Key::Left, Key::Press]);
    assert_eq!(snap(&ui).title, "Home");
    assert_eq!(ui.depth(), 1);
}

#[test]
fn the_first_letter_offers_every_letter_and_locking_one_narrows_the_keyboard() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]); // 12 words
    let s = snap(&ui);
    assert_eq!(s.title, "Seed Word #1");
    assert_eq!(s.keys.len(), 27, "26 letters and DEL");
    assert!(s.labels.is_empty(), "no word is listed before a letter is locked in");
    keys(&mut ui, &[Key::Press]); // a
    let s = snap(&ui);
    assert_eq!(
        s.note,
        format!("0 of 12 words; 1 letters; {} matches; highlight=0", specte_model::wordlist::candidates("a").len())
    );
    assert_eq!(s.labels.first().map(String::as_str), Some("abandon"));
    assert!(!s.keys.contains(&"z".to_string()), "no word goes on from az");
    assert!(s.keys.contains(&"x".to_string()), "axis");
    keys(&mut ui, &[Key::Key3, Key::Key3]);
    assert!(snap(&ui).note.ends_with("highlight=2"));
    keys(&mut ui, &[Key::Key1]);
    assert!(snap(&ui).note.ends_with("highlight=1"));
}

#[test]
fn a_word_is_typed_and_the_letters_are_never_in_the_snapshot() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    lock_letter(&mut ui, 'm');
    lock_letter(&mut ui, 'u');
    lock_letter(&mut ui, 's');
    let s = snap(&ui);
    assert_eq!(s.note, "0 of 12 words; 3 letters; 5 matches; highlight=0");
    assert_eq!(s.labels.len(), 5);
    assert!(s.labels.iter().all(|w| w.starts_with("mus")));
    assert!(s.message.is_empty() && !s.note.contains("mus") && !s.title.contains("mus"), "the letters typed are not said: {s:?}");
    for b in &s.buttons {
        assert!(!b.text.contains("mus"));
    }
}

#[test]
fn an_invalid_mnemonic_is_refused_and_can_be_reviewed_or_discarded() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    for _ in 0..12 {
        type_word(&mut ui, "abandon");
    }
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedMnemonicInvalidView");
    assert_eq!(s.title, "Invalid Mnemonic!");
    assert_eq!(s.message, "Checksum failure; not a valid seed phrase.");
    assert_eq!(texts(&ui), ["Review & edit", "Discard"]);
    assert_eq!(ui.seed_count(), 0, "nothing was loaded");
    keys(&mut ui, &[Key::Press]); // Review & edit
    let s = snap(&ui);
    assert_eq!(s.title, "Seed Word #1");
    assert_eq!(s.labels, vec!["abandon".to_string()], "the first word is in place to be taken again");
    keys(&mut ui, &[Key::Key2]); // take it
    let s = snap(&ui);
    assert_eq!(s.title, "Seed Word #2");
    // the second word is shown with the letters it already has, as the upstream's new
    // instance reads the stored word (initial_letters=list(cur_word))
    assert_eq!(s.labels, vec!["abandon".to_string()]);
    assert!(s.note.starts_with("1 of 12 words; 7 letters; 1 matches"), "{}", s.note);
    // the cursor is on the last letter locked in (n, on the third row): two Ups reach the
    // top row, a third leaves the keyboard for the back arrow, and a click goes back a word
    keys(&mut ui, &[Key::Up, Key::Up, Key::Press]); // a click on an inactive letter does nothing
    assert_eq!(snap(&ui).title, "Seed Word #2");
    keys(&mut ui, &[Key::Up, Key::Press]); // back to word 1
    assert_eq!(snap(&ui).title, "Seed Word #1");
    assert_eq!(snap(&ui).labels, vec!["abandon".to_string()]);
    keys(&mut ui, &[Key::Up, Key::Up, Key::Up, Key::Press]); // back out of the entry
    assert_eq!(snap(&ui).title, "Load a Seed");
}

#[test]
fn a_valid_mnemonic_is_loaded_finalized_and_listed() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedFinalizeView");
    assert_eq!(s.title, "Finalize Seed");
    assert_eq!(s.message, TWELVE_FINGERPRINT, "the wallet's fingerprint of the test mnemonic");
    assert_eq!(texts(&ui), ["Done", "BIP-39 Passphrase"]);
    assert_eq!(ui.seed_count(), 1);
    keys(&mut ui, &[Key::Press]); // Done
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedOptionsView");
    assert_eq!(s.title, TWELVE_FINGERPRINT);
    assert_eq!(texts(&ui), ["Scan transaction", "Export xpub", "Address explorer", "Backup seed", "Discard seed"]);
    keys(&mut ui, &[Key::Left, Key::Press]); // back: nothing is behind the seed's menu
    assert_eq!(snap(&ui).title, "Home");
    keys(&mut ui, &[Key::Right, Key::Press]);
    let s = snap(&ui);
    assert_eq!(s.title, "In-Memory Seeds");
    assert_eq!(texts(&ui), [TWELVE_FINGERPRINT, "Load a seed"]);
}

#[test]
fn a_twenty_four_word_mnemonic_gives_its_own_fingerprint() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Down, Key::Press]);
    let words: Vec<&str> = TWENTY_FOUR.split_whitespace().collect();
    enter_mnemonic(&mut ui, &words);
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedFinalizeView");
    assert_ne!(s.message, TWELVE_FINGERPRINT);
    assert_eq!(s.message.len(), 8);
    // the wallet says the same of the same words
    let mut wallet = RealCrypto::new(Network::Regtest);
    wallet.load_mnemonic(&Zeroizing::new(TWENTY_FOUR.to_string())).unwrap();
    assert_eq!(wallet.answer("fingerprint", "", "mainnet").unwrap(), s.message);
}

#[test]
fn a_seed_is_discarded_only_when_asked_twice() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Press]); // Done
    keys(&mut ui, &[Key::Down, Key::Down, Key::Down, Key::Down, Key::Press]); // Discard seed
    let s = snap(&ui);
    assert_eq!(s.title, "Discard Seed?");
    assert_eq!(s.message, format!("Wipe seed {TWELVE_FINGERPRINT} from the device?"));
    assert_eq!(texts(&ui), ["Keep seed", "Discard"]);
    keys(&mut ui, &[Key::Press]); // Keep seed
    assert_eq!(snap(&ui).legacy_class, "SeedOptionsView");
    assert_eq!(ui.seed_count(), 1);
    keys(&mut ui, &[Key::Down, Key::Down, Key::Down, Key::Down, Key::Press]);
    keys(&mut ui, &[Key::Down, Key::Press]); // Discard
    let s = snap(&ui);
    assert_eq!(s.title, "Home", "a discarded seed returns to the Home screen");
    assert_eq!(ui.seed_count(), 0, "the words are let go of");
    keys(&mut ui, &[Key::Right, Key::Press]);
    assert_eq!(snap(&ui).title, "Load a Seed", "no seed: the menu is skipped again");
}

#[test]
fn a_passphrase_changes_the_fingerprint_and_is_never_in_a_snapshot() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Down, Key::Press]); // BIP-39 Passphrase
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedAddPassphraseView");
    assert_eq!(s.title, "BIP-39 Passphrase");
    assert_eq!(s.note, "0 characters; page=letters");
    for c in "hunter".chars() {
        lock_letter(&mut ui, c);
    }
    keys(&mut ui, &[Key::Key2]); // the digits
    assert!(snap(&ui).note.ends_with("page=digits"));
    {
        // the digit 2 is on the first row, third key; the cursor keeps its place over the page
        let (r, c) = ui.cursor().unwrap();
        if r > 0 {
            keys(&mut ui, &vec![Key::Up; r]);
        }
        let rights = (2 + 6 - c) % 6;
        keys(&mut ui, &vec![Key::Right; rights]);
        assert_eq!(ui.cursor(), Some((0, 2)));
    }
    keys(&mut ui, &[Key::Press]); // 2
    let s = snap(&ui);
    assert_eq!(s.note, "7 characters; page=digits");
    let said = format!("{s:?}");
    assert!(!said.contains("hunter"), "the passphrase is not said: {said}");
    keys(&mut ui, &[Key::Key3]); // save
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedReviewPassphraseView");
    assert_eq!(s.title, "Verify Passphrase");
    assert!(s.note.starts_with("changes fingerprint; passphrase 7 characters; "));
    assert_ne!(s.message, TWELVE_FINGERPRINT, "the passphrase changes the key");
    let mut wallet = RealCrypto::new(Network::Regtest);
    wallet.load_mnemonic(&Zeroizing::new(TWELVE.to_string())).unwrap();
    wallet.set_passphrase("hunter2").unwrap();
    assert_eq!(wallet.answer("fingerprint", "", "mainnet").unwrap(), s.message, "the wallet's own answer");
    keys(&mut ui, &[Key::Down, Key::Press]); // Done
    assert_eq!(snap(&ui).legacy_class, "SeedOptionsView");
    assert_eq!(ui.depth(), 1, "the way back was cleared");
    keys(&mut ui, &[Key::Left, Key::Press]);
    assert_eq!(snap(&ui).title, "Home");
    keys(&mut ui, &[Key::Right, Key::Press]);
    assert_eq!(texts(&ui), [format!("{}*", s.message), "Load a seed".to_string()]);
}

#[test]
fn leaving_the_passphrase_entry_asks_whether_to_skip_it() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Down, Key::Press]); // BIP-39 Passphrase
    keys(&mut ui, &[Key::Right, Key::Right, Key::Down, Key::Down]); // the cursor is inside the keyboard
    keys(&mut ui, &[Key::Up, Key::Up, Key::Up]); // up over the top: the back arrow
    assert!(snap(&ui).note.ends_with("focus=top"));
    keys(&mut ui, &[Key::Press]); // back
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedAddPassphraseExitDialogView");
    assert_eq!(s.title, "Skip passphrase?");
    assert_eq!(texts(&ui), ["Edit passphrase", "Skip passphrase"]);
    keys(&mut ui, &[Key::Down, Key::Press]); // Skip passphrase: the Finalize screen anew
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedFinalizeView");
    assert_eq!(texts(&ui), ["Done", "BIP-39 Passphrase"]);
    assert!(!ui.seeds()[0].has_passphrase());
    keys(&mut ui, &[Key::Press]); // Done
    assert_eq!(snap(&ui).legacy_class, "SeedOptionsView");
    assert_eq!(snap(&ui).title, TWELVE_FINGERPRINT, "no passphrase: the key is unchanged");
}

#[test]
fn the_seed_words_are_shown_four_to_a_page_after_the_warning() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Press]); // Done
    keys(&mut ui, &[Key::Down, Key::Down, Key::Down, Key::Press]); // Backup seed
    assert_eq!(snap(&ui).title, "Backup Seed");
    assert_eq!(texts(&ui), ["View seed words", "Export as SeedQR"]);
    keys(&mut ui, &[Key::Press]); // View seed words
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedWordsWarningView");
    assert_eq!(s.title, "Caution");
    keys(&mut ui, &[Key::Press]); // I understand
    let s = snap(&ui);
    assert_eq!(s.title, "Seed Words: 1/3");
    assert_eq!(s.labels, ["1. abandon", "2. abandon", "3. abandon", "4. abandon"]);
    keys(&mut ui, &[Key::Press, Key::Press]);
    let s = snap(&ui);
    assert_eq!(s.title, "Seed Words: 3/3");
    assert_eq!(s.labels[3], "12. about");
    assert_eq!(texts(&ui), ["Done"]);
    keys(&mut ui, &[Key::Press]);
    assert_eq!(snap(&ui).title, "Backup Seed");
}

#[test]
fn the_settings_are_walked_and_a_value_is_chosen() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Down, Key::Right, Key::Press]); // Settings
    let s = snap(&ui);
    assert_eq!(s.title, "Settings");
    assert_eq!(
        texts(&ui),
        ["Language", "Persistent settings", "Denomination display", "Advanced", "I/O test", "Donate", "Version"]
    );
    keys(&mut ui, &[Key::Down, Key::Down, Key::Press]); // Denomination display
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SettingsEntryUpdateSelectionView");
    assert_eq!(texts(&ui), ["BTC", "sats", "Threshold at 0.01", "BTC | sats hybrid"]);
    assert!(s.note.starts_with("current=1;"), "sats is the upstream's default: {}", s.note);
    keys(&mut ui, &[Key::Down, Key::Press]); // Threshold at 0.01 (one below the value that is set): another value is set and the screen stays on it
    let s = snap(&ui);
    assert!(s.note.starts_with("current=2;"), "{}", s.note);
    assert!(s.note.ends_with("focus=2"), "{}", s.note);
    keys(&mut ui, &[Key::Press]); // the value that is set, chosen again: back to the menu
    let s = snap(&ui);
    assert_eq!(s.title, "Settings");
    assert_eq!(s.note, "focus=2", "the menu comes back on the entry that was opened: {}", s.note);
    keys(&mut ui, &[Key::Left, Key::Press]); // the arrow of "Settings": the Home screen
    assert_eq!(snap(&ui).title, "Home");
    keys(&mut ui, &[Key::Down, Key::Right, Key::Press, Key::Down, Key::Down, Key::Down, Key::Press]); // Advanced
    let s = snap(&ui);
    assert_eq!(s.title, "Advanced");
    assert_eq!(
        texts(&ui),
        [
            "Bitcoin network",
            "QR code density",
            "Sig types",
            "Script types",
            "Xpub QR format",
            "Show xpub details",
            "BIP-39 passphrase",
            "Camera rotation",
            "Compact SeedQR",
            "BIP-85 child seeds",
            "Electrum seeds",
            "MicroSD notification duration",
            "Message signing",
            "Show privacy warnings",
            "Show dire warnings",
            "Show QR brightness tips",
            "Show partner logos",
            "Hardware"
        ]
    );
    // what has no value in this build says so
    keys(&mut ui, &[Key::Down, Key::Press]); // QR code density
    assert_eq!(snap(&ui).legacy_class, "NotYetImplementedView");
    keys(&mut ui, &[Key::Left, Key::Press]); // its arrow: back to the Advanced menu, which starts over
    assert_eq!(snap(&ui).title, "Advanced");
    assert_eq!(snap(&ui).note, "focus=0", "the upstream's own Work In Progress screen is backed out of the same way");
    keys(&mut ui, &[Key::Left, Key::Press]); // the arrow of "Advanced": a new "Settings" menu
    assert_eq!(snap(&ui).title, "Settings");
    assert_eq!(snap(&ui).note, "focus=0");
    keys(&mut ui, &[Key::Down, Key::Down, Key::Down, Key::Press]); // Advanced
    keys(&mut ui, &[Key::Press]); // Bitcoin network
    assert_eq!(texts(&ui), ["Mainnet", "Testnet", "Regtest"]);
    keys(&mut ui, &[Key::Down, Key::Down, Key::Press]); // Regtest
    assert!(snap(&ui).note.starts_with("current=2;"));
    assert_eq!(ui.network(), "regtest");
}

#[test]
fn what_is_not_built_says_so() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Down, Key::Press]); // Tools
    assert_eq!(snap(&ui).title, "Tools");
    keys(&mut ui, &[Key::Press]); // New seed (camera)
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "NotYetImplementedView");
    assert_eq!(s.title, "Work In Progress");
    assert!(s.note.starts_with("Not Yet Implemented"));
    keys(&mut ui, &[Key::Press]);
    assert_eq!(snap(&ui).title, "Home");
}

#[test]
fn the_scan_screen_goes_back_with_left_or_right_and_takes_a_frame() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Press]); // Scan
    assert_eq!(snap(&ui).title, "Scan a QR code");
    keys(&mut ui, &[Key::Left]);
    assert_eq!(snap(&ui).title, "Home");
    keys(&mut ui, &[Key::Press]);
    keys(&mut ui, &[Key::Right]);
    assert_eq!(snap(&ui).title, "Home");
    keys(&mut ui, &[Key::Press]);
    assert_eq!(ui.scan("ur:crypto-psbt/1-2/lbbox"), specte_seedsigner::ui::Scanned::Taken);
    assert!(!ui.scan_open(), "the scan screen closes once a frame is taken: no scan is open");
    assert_eq!(snap(&ui).title, "Home", "the scan screen closes once a frame is taken");
}

#[test]
fn the_screen_fits_the_panel_and_the_widgets_stay_inside_it() {
    let mut ui = boot();
    for _ in 0..6 {
        let widgets = ui.widgets();
        assert_eq!(widgets.background, "#000000");
        for b in &widgets.buttons {
            assert!(b.x >= 0 && b.y >= 0 && b.x + b.w <= 240 && b.y + b.h <= 240, "{b:?}");
        }
        keys(&mut ui, &[Key::Down]);
    }
    let wide = Ui::new(Box::new(RealCrypto::new(Network::Regtest)), Box::new(Still), "mainnet", 480, 800);
    let widgets = wide.widgets();
    assert!(widgets.buttons.iter().all(|b| b.x + b.w <= 480 && b.y + b.h <= 800));
}

#[test]
fn a_tap_on_the_panel_chooses_what_it_lands_on() {
    let mut ui = boot();
    ui.tap(specte_seedsigner::ui::Tap::Choose(1)); // Seeds
    assert_eq!(snap(&ui).title, "Load a Seed", "no seed loaded: the entry comes at once");
    ui.tap(specte_seedsigner::ui::Tap::Choose(1)); // 12 words
    assert_eq!(snap(&ui).title, "Seed Word #1");
    ui.tap(specte_seedsigner::ui::Tap::Back);
    assert_eq!(snap(&ui).title, "Load a Seed");
    ui.tap(specte_seedsigner::ui::Tap::Back);
    assert_eq!(snap(&ui).title, "Home");
    ui.tap(specte_seedsigner::ui::Tap::Power);
    assert_eq!(snap(&ui).title, "Reset / Power");
}

#[test]
fn the_version_screen_says_what_runs() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Down, Key::Right, Key::Press, Key::Down, Key::Down, Key::Down, Key::Down, Key::Down, Key::Down, Key::Press]);
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "VersionView");
    assert!(s.message.starts_with("specte-rs SeedSigner mode"));
}

#[test]
fn the_xpub_of_a_seed_is_read_from_the_wallet() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Press]); // Done
    keys(&mut ui, &[Key::Down, Key::Press]); // Export xpub: the sig type is asked first
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedExportXpubSigTypeView");
    assert_eq!(texts(&ui), ["Single Sig", "Multisig"]);
    keys(&mut ui, &[Key::Press]); // Single Sig
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedExportXpubScriptTypeView");
    assert_eq!(texts(&ui), ["Native Segwit", "Nested Segwit", "Taproot"]);
    keys(&mut ui, &[Key::Press]); // Native Segwit
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedExportXpubQRFormatView");
    keys(&mut ui, &[Key::Press]); // Animated (default)
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedExportXpubWarningView", "the privacy warning comes first");
    keys(&mut ui, &[Key::Press]); // I understand
    let s = snap(&ui);
    assert_eq!(s.legacy_class, "SeedExportXpubDetailsView");
    assert_eq!(s.labels[0], format!("Fingerprint: {TWELVE_FINGERPRINT}"));
    assert_eq!(s.labels[1], "Derivation: m/84h/0h/0h");
    assert!(s.labels[2].starts_with("Xpub: xpub") || s.labels[2].starts_with("Xpub: tpub"), "{}", s.labels[2]);
    let mut wallet = RealCrypto::new(Network::Regtest);
    wallet.load_mnemonic(&Zeroizing::new(TWELVE.to_string())).unwrap();
    let shown = wallet.xpub_export("m/84h/0h/0h", "mainnet").unwrap().unwrap();
    assert_eq!(s.labels[2], format!("Xpub: {}", shown.canonical));
}

#[test]
fn start_over_lets_the_seeds_go() {
    let mut ui = boot();
    keys(&mut ui, &[Key::Right, Key::Press, Key::Down, Key::Press]);
    enter_mnemonic(&mut ui, &twelve());
    keys(&mut ui, &[Key::Press]);
    assert_eq!(ui.seed_count(), 1);
    ui.start_over();
    assert_eq!(ui.seed_count(), 0);
    assert_eq!(snap(&ui).title, "Home");
    assert!(matches!(ui.view(), View::Home { .. }));
}
