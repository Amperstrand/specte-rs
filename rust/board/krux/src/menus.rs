//! The menus of the upstream, as data: every menu the frontend reaches, its items in their
//! order, whether each is enabled, and what choosing it does. Read once here, so that the
//! snapshot of a menu, its layout, the tests of the frontend and the inventory of
//! `docs/krux.md` all say the same thing; a menu's items are built where the upstream builds
//! them (`Menu(ctx, [...])` at the line named on each), with the "< Back" item the upstream's
//! `Menu.__init__` appends (src/krux/pages/__init__.py:678-690).
//!
//! This is the feature inventory of the frontend, read by `tools/krux/inventory.py`: a row
//! says whether its way is built, says it is not built, or is disabled where the device has
//! no hardware for it.

use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

/// What choosing an item of a menu does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Act {
    /// The item's way is built, and the engine knows it by this name ([`crate::Ui::flow`]).
    Flow(&'static str),
    /// The way is not built in this frontend: the screen says so and waits.
    NotBuilt,
    /// The item is disabled (its callback is `None` in the upstream): a tap does nothing.
    Disabled,
}

/// One item of a menu.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Item {
    pub label: String,
    pub act: Act,
}

/// The menus of the upstream, by the name the inventory and the console give them.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Menu {
    /// `Login.__init__` (src/krux/pages/login.py:41-58): on the Amigo, with no battery,
    /// without "Shutdown".
    Login,
    /// `MnemonicLoader.load_key` (src/krux/pages/mnemonic_loader.py:27-41).
    LoadMnemonic,
    /// `MnemonicLoader.load_other_formats` (mnemonic_loader.py:46-75).
    OtherFormats,
    /// `Login.new_key` (login.py:61-73).
    NewMnemonic,
    /// `MnemonicLoader.pre_load_key_from_digits` (mnemonic_loader.py:111-127).
    WordNumbers,
    /// `MnemonicLoader.load_key_from_1248` (mnemonic_loader.py:215-227).
    Stackbit,
    /// `LoadEncryptedMnemonic.load_from_storage` (src/krux/pages/encryption_ui.py:686-723):
    /// with no mnemonic stored, the list is empty and the menu is "< Back" alone.
    Storage,
    /// `Tools.__init__` (src/krux/pages/tools.py:20-33).
    Tools,
    /// `SettingsPage.namespace(Settings())`: the namespaces by the name of their class,
    /// then "Factory Settings" (src/krux/pages/settings_page.py:229-254).
    Settings,
    /// `SettingsPage.namespace(DefaultWallet())`: its settings by their attribute.
    DefaultWallet,
    /// `Home.__init__` (src/krux/pages/home_pages/home.py:21-44): "Reboot" without a battery.
    Home,
    /// `MnemonicsView.mnemonic` (src/krux/pages/home_pages/mnemonic_backup.py:36-47).
    Backup,
    /// `MnemonicsView.qr_code_backup` (mnemonic_backup.py:49-61).
    BackupQr,
    /// `PubkeyView.public_key` (src/krux/pages/home_pages/pub_key_view.py:112-128) for a
    /// p2wpkh single-sig key: its `xpub` and its `zpub`.
    PublicKey,
    /// `Home.wallet` (home.py:142-158).
    Wallet,
    /// `Addresses.addresses_menu` (src/krux/pages/home_pages/addresses.py:26-61).
    Address,
    /// `Addresses._receive_change_menu` (addresses.py:182-198).
    ReceiveChange,
    /// `Home.sign` (home.py:313-325).
    Sign,
    /// `PassphraseEditor.load_passphrase_menu` (src/krux/pages/wallet_settings.py:68-80).
    Passphrase,
    /// `Disclaimer._acknowledge` (src/krux/pages/disclaimer.py:106-118).
    DisclaimerAck,
    /// The menu `SeedQRView.display_qr` opens over a code (src/krux/pages/qr_view.py:563-578):
    /// with no card and no printer, its two exports are disabled.
    QrExport,
}

pub const ALL: [Menu; 21] = [
    Menu::Login,
    Menu::LoadMnemonic,
    Menu::OtherFormats,
    Menu::NewMnemonic,
    Menu::WordNumbers,
    Menu::Stackbit,
    Menu::Storage,
    Menu::Tools,
    Menu::Settings,
    Menu::DefaultWallet,
    Menu::Home,
    Menu::Backup,
    Menu::BackupQr,
    Menu::PublicKey,
    Menu::Wallet,
    Menu::Address,
    Menu::ReceiveChange,
    Menu::Sign,
    Menu::Passphrase,
    Menu::DisclaimerAck,
    Menu::QrExport,
];

/// The menu of a name the console gives ([`Menu::state`]).
pub fn by_state(state: &str) -> Option<Menu> {
    ALL.iter().copied().find(|m| m.state() == state)
}

/// How many rows the menu of this name has, Back included, where the number does not depend
/// on the wallet; 0 where it does.
pub fn row_count_of(state: &str) -> usize {
    by_state(state).map_or(0, |m| m.items(false).len())
}

impl Menu {
    /// The name the inventory and the console give the menu (`View::state` of a `Menu`).
    pub fn state(&self) -> &'static str {
        match self {
            Menu::Login => "menu.login",
            Menu::LoadMnemonic => "menu.load_mnemonic",
            Menu::OtherFormats => "menu.other_formats",
            Menu::NewMnemonic => "menu.new_mnemonic",
            Menu::WordNumbers => "menu.word_numbers",
            Menu::Stackbit => "menu.stackbit",
            Menu::Storage => "menu.storage",
            Menu::Tools => "menu.tools",
            Menu::Settings => "menu.settings",
            Menu::DefaultWallet => "menu.settings.default_wallet",
            Menu::Home => "menu.home",
            Menu::Backup => "menu.backup",
            Menu::BackupQr => "menu.backup_qr",
            Menu::PublicKey => "menu.public_key",
            Menu::Wallet => "menu.wallet",
            Menu::Address => "menu.address",
            Menu::ReceiveChange => "menu.receive_change",
            Menu::Sign => "menu.sign",
            Menu::Passphrase => "menu.passphrase",
            Menu::DisclaimerAck => "menu.disclaimer_ack",
            Menu::QrExport => "menu.qr_export",
        }
    }

    /// The class or method of the upstream that builds the menu, for the inventory.
    pub fn source(&self) -> &'static str {
        match self {
            Menu::Login => "src/krux/pages/login.py:41-58",
            Menu::LoadMnemonic => "src/krux/pages/mnemonic_loader.py:27-41",
            Menu::OtherFormats => "src/krux/pages/mnemonic_loader.py:46-75",
            Menu::NewMnemonic => "src/krux/pages/login.py:61-73",
            Menu::WordNumbers => "src/krux/pages/mnemonic_loader.py:111-127",
            Menu::Stackbit => "src/krux/pages/mnemonic_loader.py:215-227",
            Menu::Storage => "src/krux/pages/encryption_ui.py:686-723",
            Menu::Tools => "src/krux/pages/tools.py:20-33",
            Menu::Settings => "src/krux/pages/settings_page.py:229-254",
            Menu::DefaultWallet => "src/krux/pages/settings_page.py:229-254",
            Menu::Home => "src/krux/pages/home_pages/home.py:21-44",
            Menu::Backup => "src/krux/pages/home_pages/mnemonic_backup.py:36-47",
            Menu::BackupQr => "src/krux/pages/home_pages/mnemonic_backup.py:49-61",
            Menu::PublicKey => "src/krux/pages/home_pages/pub_key_view.py:112-128",
            Menu::Wallet => "src/krux/pages/home_pages/home.py:142-158",
            Menu::Address => "src/krux/pages/home_pages/addresses.py:26-61",
            Menu::ReceiveChange => "src/krux/pages/home_pages/addresses.py:182-198",
            Menu::Sign => "src/krux/pages/home_pages/home.py:313-325",
            Menu::Passphrase => "src/krux/pages/wallet_settings.py:68-80",
            Menu::DisclaimerAck => "src/krux/pages/disclaimer.py:106-118",
            Menu::QrExport => "src/krux/pages/qr_view.py:563-578",
        }
    }

    /// The items of the menu, as the upstream lists them, with the "< Back" item at its end
    /// where the menu has one. `wallet_loaded` says whether a key is in the memory of the
    /// device (the status bar is drawn then).
    pub fn items(&self, _wallet_loaded: bool) -> Vec<Item> {
        let item = |label: &str, act| Item { label: label.to_string(), act };
        let built = Act::Flow;
        let not = Act::NotBuilt;
        let off = Act::Disabled;
        match self {
            Menu::Login => vec![
                item("Load Mnemonic", built("load_mnemonic")),
                item("New Mnemonic", built("new_mnemonic")),
                item("Settings", built("settings")),
                item("Tools", built("tools")),
                item("About", built("about")),
            ],
            Menu::LoadMnemonic => vec![
                item("QR Code", built("qr_code")),
                item("Words", built("words")),
                item("From Storage", built("from_storage")),
                item("Other Formats", built("other_formats")),
                item("< Back", built("back")),
            ],
            Menu::OtherFormats => vec![
                item("Tinyseed (scan)", not),
                item("Binary Grid (manual)", not),
                item("OneKey KeyTag (scan)", not),
                item("Binary Grid (scan)", not),
                item("Word Numbers", built("word_numbers")),
                item("Stackbit 1248", built("stackbit")),
                item("< Back", built("back")),
            ],
            Menu::NewMnemonic => vec![
                item("Via Camera", not),
                item("Via Words", not),
                item("Via D6", not),
                item("Via D20", not),
                item("< Back", built("back")),
            ],
            Menu::WordNumbers => vec![
                item("Decimal", not),
                item("Hexadecimal", not),
                item("Octal", not),
                item("< Back", built("back")),
            ],
            Menu::Stackbit => vec![item("Standard", not), item("Vertical", not), item("< Back", built("back"))],
            Menu::Storage => vec![item("< Back", built("back"))],
            Menu::Tools => vec![
                item("Datum Tool", not),
                item("Device Tests", not),
                item("Descriptor Addresses", not),
                item("Flash Tools", not),
                item("Remove Mnemonic", not),
                item("< Back", built("back")),
            ],
            // the namespaces by the name of their class (`SettingsNamespace.namespace_list`:
            // DefaultWallet, EncryptionSettings, HardwareSettings, I18nSettings,
            // PersistSettings, SecuritySettings, ThemeSettings), then Factory Settings
            Menu::Settings => vec![
                item("Default Wallet", built("ns_default_wallet")),
                item("Encryption", built("ns")),
                item("Hardware", built("ns")),
                item("Language", built("ns")),
                item("Persist", built("ns")),
                item("Security", built("ns")),
                item("Appearance", built("ns")),
                item("Factory Settings", built("factory_settings")),
                item("< Back", built("settings_back")),
            ],
            Menu::DefaultWallet => vec![
                item("Network", built("setting_network")),
                item("Policy Type", built("setting_policy_type")),
                item("Script Type", built("setting_script_type")),
                item("< Back", built("back")),
            ],
            Menu::Home => vec![
                item("Backup Mnemonic", built("backup")),
                item("Extended Public Key", built("public_key")),
                item("Wallet", built("wallet")),
                item("Address", built("address")),
                item("Sign", built("sign")),
                item("Reboot", built("reboot")),
            ],
            Menu::Backup => vec![
                item("QR Code", built("backup_qr")),
                item("Encrypted", not),
                item("Other Formats", not),
                item("< Back", built("back")),
            ],
            Menu::BackupQr => vec![
                item("Plaintext QR", built("backup_plaintext_qr")),
                // the words as their numbers in the list (`SeedQRView._seed_qr`); the
                // transcription modes of its view are not built
                item("Compact SeedQR", not),
                item("SeedQR", built("backup_seed_qr")),
                item("Encrypted QR Code", not),
                item("< Back", built("back")),
            ],
            Menu::PublicKey => vec![
                item("XPUB - Text", built("pubkey_text_xpub")),
                item("XPUB - QR Code", built("pubkey_qr_xpub")),
                item("ZPUB - Text", built("pubkey_text_zpub")),
                item("ZPUB - QR Code", built("pubkey_qr_zpub")),
                item("< Back", built("back")),
            ],
            Menu::Wallet => vec![
                item("Wallet Descriptor", not),
                item("Passphrase", built("wallet_passphrase")),
                item("Customize", not),
                item("BIP85", not),
                item("Mnemonic XOR", not),
                item("< Back", built("back")),
            ],
            // the Amigo of this build has no card: the export is disabled
            Menu::Address => vec![
                item("Scan Address", not),
                item("List Addresses", built("list_addresses")),
                item("Export Addresses", off),
                item("< Back", built("back")),
            ],
            Menu::ReceiveChange => vec![
                item("Receive", built("addresses_receive")),
                item("Change", built("addresses_change")),
                item("< Back", built("back")),
            ],
            Menu::Sign => vec![item("PSBT", not), item("Message", not), item("< Back", built("back"))],
            Menu::Passphrase => vec![
                item("Type BIP39 Passphrase", built("type_passphrase")),
                item("Scan BIP39 Passphrase", not),
                item("< Back", built("back")),
            ],
            Menu::DisclaimerAck => vec![item("I understand", built("acknowledge")), item("Shutdown", built("shutdown"))],
            // the Amigo of this build has no card and no printer: both exports are disabled
            Menu::QrExport => vec![
                item("Return to QR Viewer", built("qr_shown")),
                item("Toggle Brightness", built("qr_toggle")),
                item("Save QR Image to SD Card", off),
                item("Print as QR", off),
                item("< Back to Menu", built("back")),
            ],
        }
    }
}
