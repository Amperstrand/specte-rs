//! The screens of a wallet and of a code: what the model sets on each as it is entered
//! — the address of a wallet and its policy, the master public key in its three forms,
//! the policy a confirmation screen shows, and the payload a code holds on the screens of
//! BIP-85, of the mnemonic as a code and of the export of a wallet; and what a request of
//! a host that shows an address puts on the screen.

use super::*;

impl Model {
    /// The screen of a wallet's address, reached from the wallet list of the device: the
    /// address and the policy the wallet gives for the wallet, index and branch the
    /// screen is at. Where the wallet knows none (the recorded answers), the address is
    /// none: nothing is set and the screen keeps the placeholders of its tables, while
    /// the policy is said. Where the wallet refuses the place, the screen shows no
    /// address: the one it showed before is of another place.
    pub fn show_wallet_address(&mut self) {
        let wallet = self.str_var("wallet.name");
        let index = self.int_var("index").max(0) as u32;
        let branch = match self.str_var("branch").as_str() {
            "Change" => 1,
            branch => branch
                .trim_start_matches("Branch ")
                .trim()
                .parse()
                .unwrap_or(0),
        };
        let network = self.str_var("network");
        match self.crypto.wallet_address(&wallet, index, branch, &network) {
            Ok(Some(shown)) => {
                // an empty address is no address: the screen keeps what it showed
                if !shown.address.is_empty() {
                    self.set("address", Var::Str(shown.address.clone()));
                }
                self.set("policy", Var::Str(shown.policy.clone()));
            }
            Ok(None) => {}
            Err(_) => {
                self.set("address", Var::Str(String::new()));
                self.set("policy", Var::Str(String::new()));
            }
        }
    }

    /// The screen of a master public key: the key of the device at the derivation the
    /// user chose, as the wallet gives it in the three forms the screen is made of
    /// (`show_xpub`, src/apps/xpubs/xpubs.py:280-296): the key in its canonical form, the
    /// same key in the SLIP-132 form its account type calls for (nothing where the path has
    /// none), and the origin that goes before it. Both switches are on, as the legacy opens
    /// the screen (src/apps/xpubs/screens.py:30-44). A wallet that refuses the derivation
    /// leaves no key: the one the screen showed before is of another path.
    pub fn show_xpub(&mut self) {
        // the path as the legacy asks for the key: without the slash a path typed on the keypad
        // ends with (`derivation.rstrip("/")`, src/apps/xpubs/xpubs.py:282)
        let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
        let derivation = derivation.trim_end_matches('/');
        let network = self.str_var("network");
        let shown = self.crypto.xpub_export(derivation, &network).ok().flatten();
        let (canonical, slip132, origin) = match shown {
            Some(shown) => (shown.canonical, shown.slip132, shown.origin),
            None => (String::new(), String::new(), String::new()),
        };
        self.set("xpub.canonical", Var::Str(canonical));
        self.set("xpub.slip132", Var::Str(slip132));
        self.set("xpub.origin", Var::Str(origin));
        self.set("xpub.path_on", Var::Bool(true));
        self.set("xpub.slip_on", Var::Bool(true));
        self.show_xpub_text();
    }

    /// What the caption of the screen of a master public key says and its code holds: the
    /// legacy gives the same text to both (`XPubScreen`, src/apps/xpubs/screens.py:19-24,
    /// and `toggle_event`, :66-73). The origin goes before the key while the switch of the
    /// path is on; the key is in its SLIP-132 form while that switch is on and the path has
    /// one, and in its canonical form otherwise.
    pub fn show_xpub_text(&mut self) {
        let (canonical, slip132, origin) = (
            self.str_var("xpub.canonical"),
            self.str_var("xpub.slip132"),
            self.str_var("xpub.origin"),
        );
        let on = |name: &str| self.vars.get(name) == Some(&Var::Bool(true));
        let path_part = if on("xpub.path_on") {
            origin
        } else {
            String::new()
        };
        let key_part = if on("xpub.slip_on") && !slip132.is_empty() {
            slip132
        } else {
            canonical
        };
        self.set("xpub.path_part", Var::Str(path_part));
        self.set("xpub.key_part", Var::Str(key_part));
    }

    pub(crate) fn show_device_wallet_confirm(&mut self) {
        let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
        let derivation = derivation.trim_end_matches('/');
        let wallet_type = self.str_var("wallet.type");
        let network = self.str_var("network");
        match self
            .crypto
            .device_wallet_descriptor(&wallet_type, derivation, &network)
        {
            Ok(Some(descriptor)) => {
                match self.crypto.wallet_policy(&descriptor) {
                    Ok(Some(policy)) => self.set("policy", Var::Str(policy)),
                    Ok(None) => {}
                    Err(_) => self.set("policy", Var::Str(String::new())),
                }
                self.device_wallet_descriptor = Some(descriptor);
            }
            Ok(None) => {
                self.device_wallet_descriptor = None;
            }
            Err(_) => {
                self.device_wallet_descriptor = None;
                self.set("policy", Var::Str(String::new()));
            }
        }
    }

    /// The screens with a `qrcode` row whose payload the legacy passes apart from the
    /// message (`qr_message` of `QRAlert`, `QRWithSD`): the recovery phrase as a code, the
    /// derivations of BIP-85 and the export of a wallet. Each asks the wallet when it is
    /// entered; where the wallet knows none, the flows hold what the legacy shows for the
    /// test mnemonic, and the screen shows that. A screen entered again from under a popup
    /// (`$pop`) asks nothing: it keeps what it held.
    pub fn show_code(&mut self, target: &str) {
        match target {
            "qr.mnemonic" => self.show_mnemonic_qr(),
            "bip85.mnemonic" | "bip85.qr" | "bip85.wif" | "bip85.xprv" | "bip85.entropy" => {
                self.show_bip85(target)
            }
            "wallet.export.qr" => self.show_wallet_export(),
            _ => {}
        }
    }

    /// The screens that hold a payload of a code, and keep it while they are shown, a
    /// popup of the host over them included.
    pub(crate) const CODE_SCREENS: [&'static str; 7] = [
        "qr.mnemonic",
        "bip85.mnemonic",
        "bip85.qr",
        "bip85.wif",
        "bip85.xprv",
        "bip85.entropy",
        "wallet.export.qr",
    ];

    /// Keeps the payload of the code of the screen shown: as the text the screen shows
    /// where the code holds that text, and as lowercase hex where it holds other bytes (the
    /// compact SeedQR is the entropy, `src/keystore/ram.py:391`), which is how the layout of
    /// the row reads it (`layout.qrs`: `text`, then `hex`). Bytes that happen to read as text
    /// are still not the text of the screen: they are held as what they are.
    fn hold_code(&mut self, shown: &str, bytes: Vec<u8>) {
        if bytes == shown.as_bytes() {
            self.set("qr_message", Var::Str(shown.to_string()));
            self.set("qr_message_hex", Var::Str(String::new()));
        } else {
            let hex: String = bytes.iter().map(|byte| format!("{byte:02x}")).collect();
            self.set("qr_message", Var::Str(String::new()));
            self.set("qr_message_hex", Var::Str(hex));
        }
    }

    /// "Your mnemonic as QR code" (`show_mnemonic`, src/keystore/ram.py:386-396): the form
    /// is the one the user chose (`mnemonic qr form`, set by the row of the menu); the
    /// message and the bytes of the code are what the wallet gives for the phrase. Where
    /// the wallet knows none, the flow holds the message the legacy shows for the test
    /// mnemonic, and the code of the compact form is the bytes of the hex under it.
    fn show_mnemonic_qr(&mut self) {
        let form = match self.str_var("mnemonic qr form").as_str() {
            "digits" => SeedQr::Digits,
            "compact" => SeedQr::Compact,
            _ => SeedQr::Plaintext,
        };
        match self.crypto.seed_qr(form) {
            Ok(Some((text, bytes))) => {
                self.set("mnemonic qr message", Var::Str(text.clone()));
                self.hold_code(&text, bytes);
            }
            Ok(None) => {
                let text = self.str_var("mnemonic qr message");
                let bytes = if form == SeedQr::Compact {
                    hex_codec::unhex_lower_only(&text).unwrap_or_default()
                } else {
                    text.clone().into_bytes()
                };
                self.hold_code(&text, bytes);
            }
            Err(_) => {
                self.set("mnemonic qr message", Var::Str(String::new()));
                self.hold_code("", Vec::new());
            }
        }
    }

    /// The screens of BIP-85 (src/apps/bip85.py:106-116, :144-174): what the app derives
    /// for the entry the user chose and the index typed, as the wallet gives it; where the
    /// wallet knows none, the flow holds what the legacy derives from the test mnemonic.
    /// The code is the message (`QRAlert(title, message=mnemonic, note)`,
    /// `QRWithSD(title, message=res, note)` pass no `qr_message`). The screen of the QR
    /// code is entered from the screen of the words and asks nothing again.
    fn show_bip85(&mut self, target: &str) {
        if target != "bip85.qr" {
            let index = self.int_var("index").max(0) as u32;
            let what = match target {
                "bip85.mnemonic" => Bip85::Mnemonic(self.int_var("n").max(0) as usize),
                "bip85.wif" => Bip85::Wif,
                "bip85.xprv" => Bip85::Xprv,
                _ => Bip85::Hex(self.int_var("bytes").max(0) as usize),
            };
            match self.crypto.bip85(what, index) {
                Ok(Some(value)) => self.set("bip85 value", Var::Str(value)),
                Ok(None) => {}
                Err(_) => self.set("bip85 value", Var::Str(String::new())),
            }
        }
        let value = self.str_var("bip85 value");
        self.hold_code(&value, value.clone().into_bytes());
    }

    /// "Export wallet" (`export_menu`, src/apps/wallets/wallet.py:78-87): the object the
    /// legacy encodes, `json.dumps` of the descriptor of the first branch with its
    /// checksum and the label, as the wallet gives it; where the wallet knows none, the
    /// flow holds what the legacy encodes for the Default wallet on regtest.
    fn show_wallet_export(&mut self) {
        let wallet = self.str_var("wallet.name");
        let export = match self.crypto.wallet_export(&wallet) {
            Ok(Some(json)) => json,
            Ok(None) => self.str_var("wallet export"),
            Err(_) => String::new(),
        };
        self.hold_code(&export, export.clone().into_bytes());
    }

    /// What a request that shows an address puts on the screen: the wallet, its place
    /// in it, the address and the policy the wallet gives.
    pub(crate) fn show_address(&mut self, shown: &ShownAddress) {
        let branch = match shown.branch {
            0 => String::from("Receiving"),
            1 => String::from("Change"),
            branch => format!("Branch {branch}"),
        };
        self.set("wallet.name", Var::Str(shown.wallet.clone()));
        self.set("index", Var::Int(i64::from(shown.index)));
        self.set("branch", Var::Str(branch));
        self.set("address", Var::Str(shown.address.clone()));
        self.set("policy", Var::Str(shown.policy.clone()));
    }
}
