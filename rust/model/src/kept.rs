//! What the card keeps of the device between two starts (#338, step (a)): the wallets the
//! host brought, and the name of the device.
//!
//! Until this module nothing of the device survived a start: every start was a fresh device,
//! where the legacy loads the wallets of its key after the key is loaded
//! (`WalletManager.init`, src/apps/wallets/manager.py:83-99) and the name of the device when
//! its label app is asked (`get_label`, src/apps/label.py:49-55). The journey of the power
//! cycle fails on it (`KNOWN["power-cycle"]`, `rust/board/tools/journey.py`).
//!
//! **Nothing here is a secret.** No key, no word of a key, no seed is written or read, and
//! nothing of the legacy's seal is: the legacy seals the two files of a wallet with `idkey`,
//! a private key of its device (`save_aead`, src/keystore/ram.py:90-99), and this step
//! stores none. So the port keeps in plain text, under a folder of its own at the root of
//! the card, and never where the legacy keeps: the legacy **deletes a folder of a wallet it
//! cannot load** (`load_wallet`, manager.py:743-751).
//!
//! | what | where on the card | what it holds |
//! |---|---|---|
//! | a wallet the host brought | `specte-rs/<fingerprint>/<network>/<n>/descriptor` | the descriptor, as the host sent it |
//! | | `specte-rs/<fingerprint>/<network>/<n>/meta` | `{"name": "<the name the device lists>"}` |
//! | the name of the device | `specte-rs/label` | the name, and no end of line |
//!
//! `<n>` is the number after the highest one there, and `0` where there is none, as the
//! legacy numbers the folders of its wallets (`add_wallet`, manager.py:780-791); at a load
//! the folders whose name is a number are taken in numeric order (`load_wallets`,
//! manager.py:726-739).
//!
//! What is **not** kept, and why:
//!
//! - the default wallet: the wallet behind the seam makes it at each load of a key, and so
//!   did the legacy before it kept it at `<n>` = `0` (`manager.py:98-100`, `create_default_wallet`);
//! - `gaps` and `unused_recv`, which the `meta` of the legacy holds (`wallet.py:122-124`): the
//!   port keeps none;
//! - a rename of the default wallet, which has no folder;
//! - the settings and the PIN: step (b).
//!
//! **A card that fails changes nothing and shows nothing.** No wallet is loaded, the name is
//! the default, the key is loaded all the same, and a wallet the host added is the device's
//! for the session. It is what the legacy does: `load_wallets` answers `[]` on any error
//! (manager.py:740-741) and `set_label` raises nothing (label.py:57-62).
//!
//! **A folder without its two files is dropped alone.** A wallet is two writes, and a power
//! lost between them leaves a folder with one: it is not a wallet, and the others are
//! loaded. The legacy loses every wallet of the session for one such folder
//! (manager.py:740-741, :749-751); the port drops that one and deletes nothing.
//!
//! **Nothing is asked of the wallet before a key is loaded.** The folder of a wallet holds
//! the fingerprint of the key, and the model asks the wallet for it at the load and at the
//! write alone, never at the start of the model (`!status` of the device counts what the
//! wallet was asked, and before the PIN it may be asked nothing of a key).
//!
//! The card is not erased at a wipe: the wipe of the legacy does not touch it
//! (src/specter.py:598-604), and nothing on it is a secret.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use serde_json::Value as J;

use crate::{Model, Var};

/// The folder of the port at the root of the card. Everything the port writes of its own is
/// under it, and the port writes, reads and removes nothing in a folder of the legacy's.
pub(crate) const FOLDER: &str = "specte-rs";

/// The name of the device, as one file of the folder of the port: the text alone, and no
/// end of line (as the legacy writes it, `set_label`, src/apps/label.py:57-62).
const LABEL: &str = "label";

/// The two files of a wallet kept, named as the legacy names them (src/apps/wallets/
/// wallet.py:120-124).
const DESCRIPTOR: &str = "descriptor";
const META: &str = "meta";

/// What the model holds of what the card keeps for the key of the device.
#[derive(Clone, Debug, Default)]
pub(crate) struct Kept {
    /// The wallets the card keeps for the key of the device: the name the device lists
    /// them by, and the folder of each on the card. A wallet that is the device's and is
    /// not in here is not on the card (the default one, or one the card did not take).
    wallets: Vec<(String, String)>,
    /// The fingerprint of the key as the wallet answered it for the card: asked once for a
    /// key, and asked again for the next one.
    fingerprint: Option<String>,
    /// A key came to the device with the row being applied: once the row is set, the
    /// wallets the card keeps for that key are the device's.
    key_came: bool,
}

impl Model {
    /// Whether the row is the one on which the name the host asked for is the name of the
    /// device: it sets `label` from `request_label` (the Confirm of `prompt.setlabel`;
    /// the Cancel of the prompt sets it back from `current_label`).
    pub(crate) fn kept_label_final(ops: &[J]) -> bool {
        ops.iter().any(|op| {
            op["op"] == "set_from" && op["key"] == "label" && op["from"] == "request_label"
        })
    }

    /// The device is open to its host: the name the card keeps is the name of the device
    /// from here. A card that says nothing leaves the name there (`Specter-DIY` at the
    /// first start), as the legacy answers it where its file is not there.
    pub(crate) fn kept_label_loads(&mut self) {
        let Some(text) = self.kept_text(&format!("{FOLDER}/{LABEL}")) else {
            return;
        };
        // the legacy keeps every byte of its file, a newline included (label.py:51-53)
        if !text.is_empty() {
            self.set("label", Var::Str(text));
        }
    }

    /// The name of the device is final: the card keeps it. It is never written empty (the
    /// legacy refuses an empty one, label.py:34-35), and a card that does not take it shows
    /// nothing.
    pub(crate) fn kept_label_stored(&mut self) {
        let label = self.str_var("label");
        if !label.is_empty() {
            let _ = self
                .storage
                .write(&format!("{FOLDER}/{LABEL}"), label.as_bytes());
        }
    }

    /// A key is loaded and its row is set: the wallets the card keeps for that key, on the
    /// network of the device, are the device's, and the device lists them after `Default`.
    /// The card is asked first whether it holds the folder of the port at all, and the
    /// wallet is asked nothing where it does not.
    pub(crate) fn kept_wallets_load(&mut self) {
        self.kept = Kept::default();
        let on_card =
            |entry: &crate::Entry| entry.directory && entry.name.eq_ignore_ascii_case(FOLDER);
        if !self
            .storage
            .list()
            .map(|root| root.iter().any(on_card))
            .unwrap_or(false)
        {
            return;
        }
        let Ok(root) = self.kept_folder() else { return };
        let mut wallets = vec![String::from("Default")];
        for id in self.kept_ids(&root) {
            let folder = format!("{root}/{id}");
            // a folder without its two files is dropped alone
            let (Some(descriptor), Some(name)) = (
                self.kept_text(&format!("{folder}/{DESCRIPTOR}")),
                self.kept_name(&folder),
            ) else {
                continue;
            };
            // a descriptor the wallet refuses is no wallet of the device
            if self.crypto.add_wallet(&name, &descriptor).is_err() {
                continue;
            }
            wallets.push(name.clone());
            self.kept.wallets.push((name, folder));
        }
        self.set("wallets", Var::List(wallets));
    }

    /// A wallet the host brought is the device's: the card keeps it under the next number.
    /// A wallet made on the device carries no descriptor and has no folder.
    pub(crate) fn kept_wallet_stored(&mut self, name: &str, descriptor: &str) {
        if descriptor.is_empty() {
            return;
        }
        let Ok(root) = self.kept_folder() else { return };
        let folder = format!(
            "{root}/{}",
            self.kept_ids(&root).last().map_or(0, |highest| highest + 1)
        );
        if self
            .storage
            .write(&format!("{folder}/{DESCRIPTOR}"), descriptor.as_bytes())
            .is_err()
        {
            return;
        }
        if self
            .storage
            .write(&format!("{folder}/{META}"), meta(name).as_bytes())
            .is_err()
        {
            // a folder with one file is no wallet at the next start: what was written of it
            // goes, where the card lets it
            let _ = self.storage.remove(&format!("{folder}/{DESCRIPTOR}"));
            return;
        }
        self.kept.wallets.push((name.to_string(), folder));
    }

    /// A wallet the card keeps was renamed: its `meta` follows.
    pub(crate) fn kept_wallet_renamed(&mut self, old: &str, new: &str) {
        let Some((name, folder)) = self.kept.wallets.iter_mut().find(|(name, _)| name == old)
        else {
            return;
        };
        *name = new.to_string();
        if !new.is_empty() {
            let _ = self
                .storage
                .write(&format!("{folder}/{META}"), meta(new).as_bytes());
        }
    }

    /// A wallet the card keeps was removed: its two files go, then its folder. Whatever
    /// stays of it is not a wallet at the next start (a folder needs both files).
    pub(crate) fn kept_wallet_removed(&mut self, name: &str) {
        let Some(at) = self.kept.wallets.iter().position(|(kept, _)| kept == name) else {
            return;
        };
        let (_, folder) = self.kept.wallets.remove(at);
        for file in [DESCRIPTOR, META] {
            let _ = self.storage.remove(&format!("{folder}/{file}"));
        }
        let _ = self.storage.remove(&folder);
    }

    /// A key is loaded by the row being applied (see [`Model::kept_wallets_load`]).
    pub(crate) fn kept_key_came(&mut self) {
        self.kept.key_came = true;
    }

    /// Whether a key came with the row and was waiting for it to be set: asked once.
    pub(crate) fn kept_key_is_new(&mut self) -> bool {
        core::mem::take(&mut self.kept.key_came)
    }

    /// The key is unloaded (a wipe): the card keeps wallets for a key that is no longer
    /// the device's. Nothing is removed from the card: nothing on it is a secret, and the
    /// wipe of the legacy does not touch it.
    pub(crate) fn kept_key_left(&mut self) {
        self.kept = Kept::default();
    }

    /// The folder of the wallets of the key on the card. The fingerprint is asked of the
    /// wallet here, and of nothing before a key is loaded.
    fn kept_folder(&mut self) -> Result<String, String> {
        let fingerprint = match &self.kept.fingerprint {
            Some(fingerprint) => fingerprint.clone(),
            None => {
                let fingerprint = self.fingerprint()?;
                self.kept.fingerprint = Some(fingerprint.clone());
                fingerprint
            }
        };
        Ok(format!(
            "{FOLDER}/{fingerprint}/{}",
            self.str_var("network")
        ))
    }

    /// The numbers of the folders of the wallets under `root`, in numeric order: the
    /// folders whose name is a number written as the port writes it (as the legacy takes
    /// them, manager.py:732-739). Nothing where the card does not answer.
    fn kept_ids(&mut self, root: &str) -> Vec<usize> {
        let Ok(entries) = self.storage.list_dir(root) else {
            return Vec::new();
        };
        let mut ids: Vec<usize> = entries
            .iter()
            .filter(|entry| entry.directory)
            .filter_map(|entry| {
                entry
                    .name
                    .parse::<usize>()
                    .ok()
                    .filter(|id| id.to_string() == entry.name)
            })
            .collect();
        ids.sort_unstable();
        ids
    }

    /// A file of the card as text; nothing where the card says no or the bytes are not UTF-8.
    fn kept_text(&mut self, path: &str) -> Option<String> {
        String::from_utf8(self.storage.read(path).ok()?).ok()
    }

    /// The name of the wallet whose folder is `folder`, from its `meta`: nothing where the
    /// file is not there, is not JSON, or names no wallet.
    fn kept_name(&mut self, folder: &str) -> Option<String> {
        let meta: J = serde_json::from_str(&self.kept_text(&format!("{folder}/{META}"))?).ok()?;
        let name = meta.get("name")?.as_str()?;
        (!name.is_empty()).then(|| name.to_string())
    }
}

/// `meta` as the port writes it: the name of the wallet, and nothing else.
fn meta(name: &str) -> String {
    format!("{{\"name\": {}}}", crate::json_string(name))
}
