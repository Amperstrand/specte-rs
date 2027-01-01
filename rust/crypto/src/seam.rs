//! The model's `Crypto` seam, answered by `RealCrypto`: every call of the trait as the
//! wallet of the device makes it on `specte-wallet`.

use super::*;

impl Crypto for RealCrypto {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        // the device says first whether it is locked, as the legacy's host is silent
        // meanwhile: nothing is answered, not the wallets, not the requests no app knows
        self.unlocked()?;
        self.answered(command, args, network)
    }

    fn sign_message(&self, request: &str, _network: &str) -> Result<String, String> {
        self.unlocked()?;
        if let Some(key) = self.key.as_deref() {
            message::sign_message(&self.secp, key, request)
        } else if let (Some(fp), Some(card)) = (self.card_fingerprint, self.card.as_ref()) {
            message::sign_message_by(&self.secp, fp, &mut **card.borrow_mut(), request)
        } else {
            Err(refused("Device is locked"))
        }
    }

    fn show_message(&self, request: &str, _network: &str) -> Result<ShownMessage, String> {
        self.unlocked()?;
        let fp = self
            .key
            .as_deref()
            .map(Loaded::fingerprint)
            .or(self.card_fingerprint);
        message::show(fp, request)
    }

    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.unlocked()?;
        let wallet = self
            .wallets
            .iter()
            .find(|known| known.name == wallet)
            .ok_or_else(|| refused("Wallet not found"))?;
        self.address_screen(wallet, index, branch, self.network_of(network))
            .map(Some)
    }

    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.unlocked()?;
        let network = self.network_of(network);
        match command {
            "showaddr" => self.derived_address(args, network),
            "verify_address" => self.verified_address(args, network),
            _ => Err(refused("not in this build")),
        }
        .map(Some)
    }

    fn slip77(&self) -> Result<String, String> {
        if self.card_fingerprint.is_some() && self.key.is_none() {
            return Err(refused("Not available with a smartcard key"));
        }
        message::blinding_wif(self.key()?, self.network)
    }

    fn check_wallet(&self, _name: &str, descriptor: &str) -> Result<bool, String> {
        self.unlocked()?;
        let parsed = self.checked(descriptor)?;
        self.owns(&parsed)
    }

    fn wallet_policy(&self, descriptor: &str) -> Result<Option<String>, String> {
        // the wallet the host was asked about says its own line, as the screen of one of
        // its addresses does (`address_screen`)
        self.unlocked()?;
        Ok(Some(self.checked(descriptor)?.policy()))
    }

    fn device_wallet_descriptor(
        &self,
        wallet_type: &str,
        derivation: &str,
        network: &str,
    ) -> Result<Option<String>, String> {
        self.unlocked()?;
        let key = self.key()?;
        let network = self.network_of(network);
        let shown = specte_wallet::xpub::export_with(
            &self.secp,
            &key.root,
            derivation,
            network,
            key.fingerprint,
        )
        .map_err(|_| refused("Unknown error"))?;
        let key_expr = format!("{}{}/{{0,1}}/*", shown.prefix, shown.canonical);
        let descriptor = match wallet_type {
            "Native Segwit" => format!("wpkh({key_expr})"),
            "Nested Segwit" => format!("sh(wpkh({key_expr}))"),
            "Legacy" => format!("pkh({key_expr})"),
            "Taproot" => format!("tr({key_expr})"),
            _ => return Ok(None),
        };
        Ok(Some(descriptor))
    }

    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.unlocked()?;
        if descriptor.is_empty() {
            return Err(refused(
                "A wallet made on the device is not in this build: add it from the host",
            ));
        }
        let parsed = self.checked(descriptor)?;
        let signable = self.owns(&parsed)?;
        let name = name.trim();
        let name = if name.is_empty() { "Untitled" } else { name };
        let gaps = gaps_of(&parsed);
        self.wallets.push(Wallet {
            name: String::from(name),
            descriptor: parsed,
            signable,
            gaps,
        });
        // what was read for the signature was read against the wallets as they were
        self.pending = None;
        Ok(())
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        if self.is_locked() {
            return;
        }
        let to = to.trim();
        if to.is_empty() {
            return;
        }
        if let Some(wallet) = self.wallets.iter_mut().find(|wallet| wallet.name == from) {
            wallet.name = String::from(to);
            self.pending = None;
        }
    }

    fn remove_wallet(&mut self, name: &str) {
        if self.is_locked() {
            return;
        }
        let before = self.wallets.len();
        self.wallets.retain(|wallet| wallet.name != name);
        if self.wallets.len() != before {
            self.pending = None;
        }
    }

    fn generate(&mut self, words: usize) -> Result<String, String> {
        // 32 bits of entropy for every three words, and only the counts of BIP-39
        if !words.is_multiple_of(3) || !(12..=24).contains(&words) {
            return Err(refused("Invalid mnemonic length"));
        }
        if self.card.is_some() {
            // the card is the key: words are made for a card without a seed, to be written
            // to it. On a locked card, or one with a seed, the words shown would not be the
            // key of the device, so none are shown
            self.unlocked()?;
            if self.card_fingerprint.is_some() {
                return Err(refused("The smartcard has a seed already"));
            }
        }
        let mut entropy = Zeroizing::new(vec![0u8; words * 4 / 3]);
        if !self
            .entropy
            .as_ref()
            .is_some_and(|source| source.fill(&mut entropy))
        {
            return Err(refused("Device has no source of entropy"));
        }
        let mnemonic = Mnemonic::from_entropy_in(Language::English, &entropy)
            .map_err(|e| refused(e.to_string()))?;
        Ok(mnemonic.to_string())
    }

    fn phrase(&self) -> Result<String, String> {
        if self.card_fingerprint.is_some() && self.key.is_none() {
            return Err(refused("Not available with a smartcard key"));
        }
        Ok(self.key()?.words.to_string())
    }

    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.load_words(words)
    }

    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.with_passphrase(passphrase)
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        specte_wallet::mnemonic::is_valid(words)
    }

    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Err(refused(
            "No storage on this device: load the key from words",
        ))
    }

    fn unload(&mut self) {
        self.key = None;
        self.card_fingerprint = None;
        self.wallets.clear();
        self.pending = None;
        if let Some(card) = self.card.as_ref() {
            // Log out the card without ever wiping its seed or PIN.
            card.borrow_mut().logout();
            self.locked = true;
        } else {
            self.locked = false;
        }
    }

    fn lock(&mut self) {
        self.locked = true;
        // a transaction read for the signature and not signed is not signed after the PIN
        self.pending = None;
        if let Some(card) = self.card.as_ref() {
            card.borrow_mut().logout();
        }
    }

    fn unlock(&mut self) {
        if self.card.is_none() {
            self.locked = false;
        }
    }

    fn is_locked(&self) -> bool {
        RealCrypto::is_locked(self)
    }

    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.unlocked()?;
        // a transaction read before is not the one read now
        self.pending = None;
        let fingerprint = self.active_fingerprint()?;
        let mut derive_pubkey = |derivation: &[u32]| self.public_key_at(derivation);
        let (mut review, pending) = sign::review(
            &self.secp,
            &self.wallets,
            fingerprint,
            &mut derive_pubkey,
            self.network_of(network),
            psbt,
        )?;
        // the confirmation of the user names the transaction by this
        review.digest = pending.digest();
        self.pending = Some(pending);
        Ok(review)
    }

    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.unlocked()?;
        let Some(pending) = self.pending.as_ref() else {
            return Err(refused("Nothing to sign"));
        };
        // the signature is for the transaction the user confirmed and for no other: what
        // is read is signed where the confirmation names it, and the reading stays for it
        if pending.digest() != confirmed {
            return Err(refused(ANOTHER_TRANSACTION));
        }
        let pending = self.pending.take().expect("read above");
        // the user confirmed: the gaps of the wallets that spend here move over what they
        // placed, before anything is signed, as in the legacy (`sign_psbtview`): they move
        // when no signature is added all the same
        pending.moves_gaps(&mut self.wallets);
        if let Some(key) = self.key.as_deref() {
            sign::sign(&self.secp, sign::SignWith::Local(key), pending, sighash)
        } else if let (Some(fingerprint), Some(card)) = (self.card_fingerprint, self.card.as_ref())
        {
            sign::sign(
                &self.secp,
                sign::SignWith::Card { fingerprint, card },
                pending,
                sighash,
            )
        } else {
            Err(refused("Device is locked"))
        }
    }

    fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        self.unlocked()?;
        if self.card_fingerprint.is_some() && self.key.is_none() {
            return Err(refused("Not available with a smartcard key"));
        }
        let words = self.key()?.words();
        let shown = specte_wallet::mnemonic::seed_qr(&words, seed_form(form))
            .map_err(|_| refused("Invalid mnemonic"))?;
        Ok(Some(shown))
    }

    fn bip85(&self, what: Bip85, index: u32) -> Result<Option<String>, String> {
        self.unlocked()?;
        if self.card_fingerprint.is_some() && self.key.is_none() {
            return Err(refused("Not available with a smartcard key"));
        }
        let root = &self.key()?.root;
        // what the app refuses it refuses before a screen (a count of words or of bytes the
        // BIP has no form for, an index from 2^31 on): the screens of the model keep those
        // out, so anything left is an exception the legacy does not name
        let shown = match what {
            Bip85::Mnemonic(words) => bip85::derive_mnemonic_with(&self.secp, root, words, index),
            Bip85::Wif => bip85::derive_wif_with(&self.secp, root, index),
            Bip85::Xprv => bip85::derive_xprv_with(&self.secp, root, index),
            Bip85::Hex(bytes) => bip85::derive_hex_with(&self.secp, root, bytes, index)
                .map(|bytes| bip85::hex_text(&bytes)),
        };
        shown.map(Some).map_err(|_| refused("Unknown error"))
    }

    fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
        self.unlocked()?;
        let wallet = self
            .wallets
            .iter()
            .find(|known| known.name == wallet)
            .ok_or_else(|| refused("Wallet not found"))?;
        Ok(Some(exported(&wallet.descriptor, &wallet.name)?))
    }

    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        self.unlocked()?;
        let fingerprint = self.active_fingerprint()?;
        let network = self.network_of(network);
        let trimmed = derivation.trim_end_matches('/');
        let indexes = path::parse(trimmed).map_err(|_| refused("Unknown error"))?;
        let xpub = self.public_at(&indexes)?;
        let shown = specte_wallet::xpub::export_from_key(&xpub, trimmed, network, fingerprint)
            .map_err(|_| refused("Unknown error"))?;
        Ok(Some(ShownXpub {
            canonical: shown.canonical,
            slip132: shown.slip132.unwrap_or_default(),
            origin: shown.prefix,
        }))
    }

    /// The fingerprint of the key at a derivation (`ChildKey.fingerprint` of embit,
    /// src/krux/key.py:181): the hash160 of its public key, eight hex digits. The Krux
    /// frontend names a key by the one at `m/0`.
    fn child_fingerprint(&self, derivation: &str, _network: &str) -> Result<Option<String>, String> {
        self.unlocked()?;
        let indexes = path::parse(derivation.trim_end_matches('/')).map_err(|_| refused("Unknown error"))?;
        let key = self.public_at(&indexes)?;
        key.my_fingerprint_with(&self.secp)
            .map(|fingerprint| Some(fingerprint.to_hex_string(Case::Lower)))
            .map_err(|_| refused("Unknown error"))
    }

    fn saved(&self, what: Saved<'_>, _network: &str) -> Result<String, String> {
        self.unlocked()?;
        // every string of the files goes as `json.dump` writes it
        let quote = specte_model::json_string;
        match what {
            Saved::WalletDescriptor { wallet } => {
                // src/apps/wallets/wallet.py:75-84
                let wallet = self
                    .wallets
                    .iter()
                    .find(|held| held.name == wallet)
                    .ok_or_else(|| refused("Unknown error"))?;
                let checked = |branch: u32| {
                    wallet
                        .descriptor
                        .branch(branch)
                        .and_then(|branch| descriptor::add_checksum(&branch))
                        .map_err(|_| refused("Unknown error"))
                };
                let first = checked(0)?;
                if wallet.descriptor.num_branches() <= 2 {
                    return Ok(format!(
                        "{{\"descriptor\": {}, \"label\": {}}}",
                        quote(&first),
                        quote(&wallet.name)
                    ));
                }
                let branches: Vec<String> = (0..wallet.descriptor.num_branches() as u32)
                    .map(checked)
                    .collect::<Result<Vec<String>, String>>()?
                    .iter()
                    .map(|branch| quote(branch))
                    .collect();
                Ok(format!(
                    "{{\"descriptor\": {}, \"label\": {}, \"branches\": [{}]}}",
                    quote(&first),
                    quote(&wallet.name),
                    branches.join(", ")
                ))
            }
            Saved::AccountKeys { format, account } => {
                let fingerprint = self.active_fingerprint()?;
                let derive = |indexes: &[u32]| {
                    self.public_at(indexes)
                        .map_err(|_| specte_wallet::Error::WalletError)
                };
                let made = if format == "specter-diy" {
                    xpub::account_file_text_by(derive, self.network, account, fingerprint)
                } else {
                    xpub::coldcard_file_by(derive, self.network, account, fingerprint)
                };
                made.map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Mnemonic { words, index } => {
                if self.card_fingerprint.is_some() && self.key.is_none() {
                    return Err(refused("Not available with a smartcard key"));
                }
                bip85::derive_mnemonic_with(&self.secp, &self.key()?.root, words, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Wif { index } => {
                if self.card_fingerprint.is_some() && self.key.is_none() {
                    return Err(refused("Not available with a smartcard key"));
                }
                bip85::derive_wif_with(&self.secp, &self.key()?.root, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Xprv { index } => {
                if self.card_fingerprint.is_some() && self.key.is_none() {
                    return Err(refused("Not available with a smartcard key"));
                }
                bip85::derive_xprv_with(&self.secp, &self.key()?.root, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Entropy { bytes, index } => {
                if self.card_fingerprint.is_some() && self.key.is_none() {
                    return Err(refused("Not available with a smartcard key"));
                }
                bip85::derive_hex_with(&self.secp, &self.key()?.root, bytes, index)
                    .map(|raw| bip85::hex_text(&raw))
                    .map_err(|_| refused("Unknown error"))
            }
            // the text of the screen of the legacy: the origin, then the key in the version
            // of its account type where SLIP-132 has one (`XPubScreen.__init__`)
            Saved::SingleKey { derivation } => {
                let fingerprint = self.active_fingerprint()?;
                let trimmed = derivation.trim_end_matches('/');
                let indexes = path::parse(trimmed).map_err(|_| refused("Unknown error"))?;
                let xpub = self.public_at(&indexes)?;
                let shown = xpub::export_from_key(&xpub, trimmed, self.network, fingerprint)
                    .map_err(|_| refused("Unknown error"))?;
                Ok(format!(
                    "{}{}",
                    shown.prefix,
                    shown.slip132.as_deref().unwrap_or(&shown.canonical)
                ))
            }
        }
    }

    fn cancel(&mut self) {
        self.pending = None;
    }

    fn card_pin_tries(&mut self) -> Option<(u8, u8)> {
        let card = self.card.as_ref()?;
        card.borrow_mut().pin_tries().ok().flatten()
    }

    fn verify_pin(&mut self, pin: &str) -> Option<PinOutcome> {
        let result = {
            let card = self.card.as_ref()?;
            let mut card = card.borrow_mut();
            if let Some(expected) = self.card_authentikey {
                card.pin_authentikey(expected);
            }
            card.verify_pin(pin.as_bytes())
        };
        match result {
            Ok(PinCheck::Verified { seeded }) => {
                if let Err(line) = self.bind_card_authentikey() {
                    self.lock();
                    return Some(PinOutcome::Error(line));
                }
                if seeded {
                    if let Err(line) = self.load_card_key() {
                        self.lock();
                        return Some(PinOutcome::Error(line));
                    }
                } else {
                    self.card_fingerprint = None;
                    self.wallets.clear();
                    self.pending = None;
                    self.locked = false;
                }
                Some(PinOutcome::Verified {
                    loaded: self.card_fingerprint.is_some(),
                })
            }
            Ok(PinCheck::Wrong { tries_left }) => Some(PinOutcome::Wrong { tries_left }),
            Err(line) => Some(PinOutcome::Error(line)),
        }
    }

    fn change_pin(&mut self, new_pin: &str) -> Option<Result<(), String>> {
        let card = self.card.as_ref()?;
        Some(card.borrow_mut().change_pin(new_pin.as_bytes()))
    }

    fn on_card(&self) -> bool {
        self.card.is_some()
    }

    fn card_session_lost(&self) -> bool {
        self.card
            .as_ref()
            .is_some_and(|card| card.borrow().session_lost())
    }

    fn card_setup(&mut self, _pin: &str) -> Option<Result<(), String>> {
        let card = self.card.as_ref()?;
        let setup = card.borrow_mut().pin_tries();
        Some(match setup {
            Ok(Some(_)) => Err(refused("The smartcard has a PIN already")),
            // the PUK of the card is made by the host that sets it up, and shown there
            _ => Err(refused(
                "The smartcard is not set up.\n\nSet it up from a host first (satochip-tool setup), then enter its PIN here.",
            )),
        })
    }
}

/// The form of the code of the recovery phrase, as the wallet crate names it.
fn seed_form(form: SeedQr) -> specte_wallet::mnemonic::SeedQr {
    match form {
        SeedQr::Digits => specte_wallet::mnemonic::SeedQr::Digits,
        SeedQr::Compact => specte_wallet::mnemonic::SeedQr::Compact,
        SeedQr::Plaintext => specte_wallet::mnemonic::SeedQr::Plaintext,
    }
}

/// What the legacy encodes for the export of a wallet (`export_menu`,
/// src/apps/wallets/wallet.py:78-87): `json.dumps(obj)`, an object of the descriptor of the
/// first branch with its checksum (`add_checksum(str(self.descriptor.branch(0)))`) and the
/// label, with the descriptors of every branch besides where the wallet has more than two.
fn exported(descriptor: &Descriptor, name: &str) -> Result<String, String> {
    let first = descriptor.branch(0).map_err(|_| refused("Unknown error"))?;
    let first =
        specte_wallet::descriptor::add_checksum(&first).map_err(|_| refused("Unknown error"))?;
    let mut text = format!(
        "{{\"descriptor\": {}, \"label\": {}}}",
        specte_model::json_string(&first),
        specte_model::json_string(name)
    );
    if descriptor.num_branches() > 2 {
        let mut branches = Vec::new();
        for branch in 0..descriptor.num_branches() {
            let text = descriptor
                .branch(branch as u32)
                .map_err(|_| refused("Unknown error"))?;
            branches.push(
                specte_wallet::descriptor::add_checksum(&text)
                    .map_err(|_| refused("Unknown error"))?,
            );
        }
        text.pop();
        text.push_str(", \"branches\": [");
        text.push_str(
            &branches
                .iter()
                .map(|branch| specte_model::json_string(branch))
                .collect::<Vec<_>>()
                .join(", "),
        );
        text.push_str("]}");
    }
    Ok(text)
}
