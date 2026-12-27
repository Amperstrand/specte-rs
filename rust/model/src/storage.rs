//! The card behind the device: what the model asks for when a file is saved to it.
//!
//! The legacy has one place for everything it saves: the SD card (`SDCard`,
//! src/platform.py:55-104), mounted raw at `/sd`. The model writes no file of the legacy's:
//! the files it writes of its own are under the folder of the port at the root of the card
//! (`specte-rs/…`, see `kept`), and none of them is a secret.
//! Everything that reaches the card or asks whether it is there goes through [`Storage`],
//! beside [`crate::Crypto`]: the same model runs with a card that is a file image on a host
//! (`rust/board/card`), with the card slot of a board, with no card at all ([`AbsentCard`]),
//! and with the stand-in of the characterization builds ([`MemoryCard`]).
//!
//! Nothing here answers a default: a call that does not reach a filesystem answers the
//! error that says why ([`StorageError`]), and the model shows the error the legacy shows.

use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

#[cfg(feature = "std")]
use crate::{Fallback, FallbackKind};

/// Why a call on the card did not do what was asked.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum StorageError {
    /// There is no card: the device has none, or it was pulled.
    Absent,
    /// The card is there, and its bytes were read: they make no filesystem the device can
    /// use, or the one they make is damaged, or what it holds cannot be read as it is.
    /// **It is the one answer that erases**: a keystore on a medium with an erase wipes a
    /// storage that answers it (`FlashKeyStore::open`), as the legacy makes a volume anew
    /// for `FR_NO_FILESYSTEM`. So it is never given for a device that did not answer: that
    /// is [`StorageError::Failed`], for nothing is known of what the card holds.
    Corrupt,
    /// The card has no room for what was asked: nothing was written.
    NoRoom,
    /// No file of that name on the card.
    NotFound,
    /// The card is in use: the call was refused and nothing changed. Asked again later.
    Busy,
    /// The card failed in another way; the text says how.
    Failed(String),
    /// The card has no erase to give ([`Storage::erase_media`]): a file image of a card on a
    /// host, or a stand-in. Nothing was changed by the call that is answered so. It is a
    /// refusal and not a failure: an erase that was attempted and failed is
    /// [`StorageError::Failed`], with how.
    ///
    /// A variant, not a text. Until the second prerequisite of S6-b (#338) the refusal was
    /// `Failed` with one text, and the wipe of a keystore knew it at the seam by its words
    /// (`FlashKeyStore::wipe_media`): an erase that failed and said the same words was
    /// taken for the refusal, and the wipe answered `Ok` with the bytes of the keystore
    /// still in a medium that has an erase.
    CannotErase,
}

impl StorageError {
    /// The name of the kind, as the journal and the tests print it.
    pub fn name(&self) -> &'static str {
        match self {
            StorageError::Absent => "absent",
            StorageError::Corrupt => "corrupt",
            StorageError::NoRoom => "no room",
            StorageError::NotFound => "not found",
            StorageError::Busy => "busy",
            StorageError::Failed(_) => "failed",
            StorageError::CannotErase => "cannot erase",
        }
    }
}

impl core::fmt::Display for StorageError {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        match self {
            StorageError::Failed(text) => write!(f, "the card failed: {text}"),
            StorageError::CannotErase => f.write_str("the card cannot be erased"),
            other => write!(
                f,
                "the card is {}",
                match other {
                    StorageError::Absent => "not present",
                    StorageError::Corrupt => "present and cannot be used",
                    StorageError::NoRoom => "full",
                    StorageError::NotFound => "missing the file",
                    StorageError::Busy => "in use",
                    StorageError::Failed(_) | StorageError::CannotErase => unreachable!(),
                }
            ),
        }
    }
}

/// One entry of the root of the card, as `os.ilistdir` gives the legacy the names of its
/// files (`SDHost.select_file`, src/hosts/sd.py:71-78: a name, whether it is a file, and
/// how long it is).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Entry {
    /// The name as the card holds it.
    pub name: String,
    /// A directory; false for a file.
    pub directory: bool,
    /// The file in bytes; 0 for a directory.
    pub size: u32,
}

/// What the erase of a card leaves ([`Storage::erase_media`]): the same erased byte in
/// every place a file was, so that nothing stays in the medium behind a file taken off it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Erased {
    /// Every byte is the erased byte and there is no filesystem: a chip as it comes from
    /// the factory, or one after the factory reset. The next start makes the volume on it.
    /// What `!wipe` leaves.
    Blank,
    /// The same, with an empty volume made in the same call, so that what runs after the
    /// erase finds a volume that holds nothing. What a wipe in the course of a run leaves:
    /// the device goes on against that volume in the same run.
    Volume,
}

/// The card of the device: there or not, listed, read, written, removed.
///
/// Every call answers `Ok`, or the error that says what happened. A card that is not
/// there answers [`StorageError::Absent`] to everything but [`present`](Self::present),
/// which answers `false`. A card whose filesystem is not FAT, or is damaged, answers
/// [`StorageError::Corrupt`] where the legacy's `mount()` raises (`SDCard.mount`,
/// src/platform.py:76-85). A card whose device did not answer when it was read answers
/// [`StorageError::Failed`] and not `Corrupt`: nothing is known of what it holds, and
/// `Corrupt` is what a keystore on a medium with an erase wipes (`FlashKeyStore::open`).
///
/// [`write`](Self::write) is the save of the legacy (`sd.open(fname, "w")` over a file
/// that may be there already), and what it promises is this: **a reader of the card finds
/// the file whole as it was, or whole as it was written, and never a part of either.**
/// A backend that can write a file in place and cut it short writes elsewhere first and
/// puts the new file under the name only once it is complete (write to another name,
/// then rename). What a loss of power can leave is the backend's to say: see the backend
/// you build, for the window between the two steps is not the same behind every
/// filesystem. What a write that answers `Err` leaves is the backend's to say as well
/// ([`crate::storage::MemoryCard`]: nothing; a backend on a card: its doc comment, where
/// a file cut short may stay beside the name under a temporary one).
///
/// Names are the legacy's: a bare file name of the root of the card, as `SDCard.open`
/// builds it (`/sd/` and the name, src/platform.py:87-91). A card that is FAT matches
/// them without regard to the case of ASCII letters, as FAT does.
///
/// What the port keeps of its own is under the folder of the port (`specte-rs/…`, see
/// `kept`), and is named by a **path of the card**: `folder/file`, the folders separated
/// by one `/`, none of them empty, and none at either end. A bare name behaves exactly as
/// it did before the seam took a path, and no file in a folder of the legacy's is named by
/// one.
///
/// A `Send` card: the simulator shares one model between its threads.
pub trait Storage: Send {
    /// Whether a card is in the device (`SDCard.is_present`, src/platform.py:62-70). Says
    /// nothing of whether it can be used: that is for the other calls to answer.
    fn present(&mut self) -> bool;
    /// The root of the card: files and directories, without `.` and `..`. An empty list
    /// for a card that holds nothing. A file kept under a folder of the port is not an
    /// entry of its own: the folder is.
    fn list(&mut self) -> Result<Vec<Entry>, StorageError>;
    /// A folder of the card, by a path: what it holds directly, files and folders, without
    /// `.` and `..` and whatever lies deeper. [`StorageError::NotFound`] where no folder of
    /// that path is on the card; a file of that path is no folder, and answers
    /// [`StorageError::Failed`].
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError>;
    /// Whether a file of that name is on the card (`SDCard.file_exists`,
    /// src/platform.py:93-94). `Err` where the card cannot be read.
    fn exists(&mut self, name: &str) -> Result<bool, StorageError>;
    /// The whole of a file: of the root, or of its folder where `name` is a path.
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError>;
    /// A file with these bytes and no others (see the promise of the trait), of the root
    /// or, where `name` is a path, of its folder: the folders of the path that are not on
    /// the card are made for it. A file that is there is replaced; a directory of that
    /// name is not, and answers [`StorageError::Failed`], as does a name that is not a
    /// path of a file.
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError>;
    /// A file, gone: of the root or of its folder. A folder that is empty goes too, and
    /// one that is not answers [`StorageError::Failed`]. [`StorageError::NotFound`] where
    /// there is none.
    fn remove(&mut self, name: &str) -> Result<(), StorageError>;
    /// The card erased everywhere at once: nothing of any file stays in it, and what
    /// [`Erased`] says is in its place. A file taken off is only unlisted, and its bytes stay
    /// in the medium; a wipe that leaves nothing to read back needs this. It answers `Ok`
    /// once the medium is as asked, so that the next call finds a volume ([`Erased::Volume`])
    /// or no filesystem at all ([`Erased::Blank`], which the next start formats). Only a
    /// device with an erase behind the card answers `Ok`: every other card answers
    /// [`StorageError::CannotErase`] and is not changed; a card that is not there answers
    /// [`StorageError::Absent`]; and an erase that failed answers [`StorageError::Failed`]
    /// with how, the medium then being between its two states.
    fn erase_media(&mut self, erased: Erased) -> Result<(), StorageError> {
        let _ = erased;
        Err(StorageError::CannotErase)
    }
    /// The answers so far that no filesystem took, one line each (see [`Fallback`]);
    /// empty behind a card that is a filesystem. `std` only: a device does not carry the
    /// journal.
    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        Vec::new()
    }
}

/// One line of the journal of the stand-ins for a card that is one.
#[cfg(feature = "std")]
#[inline]
fn noted(kind: FallbackKind, asked: &'static str, what: &str) -> Fallback {
    Fallback {
        kind,
        asked,
        what: what.to_string(),
    }
}

/// The card of the characterization builds: present, and it starts empty. It holds every
/// file it is given for as long as the model lives and nothing checks what it holds.
///
/// **A stand-in, and it says so.** No filesystem is behind it: it is what the recorded
/// stories ran against before the port had a card (a card always there and always empty,
/// #136), and it is where a success screen stood for nothing written. The journal of the
/// stand-ins has what it answers: one line that says it is the memory card, the first time
/// the model asks whether a card is there, and one line per write (`asked` is
/// `storage.write`), so a story that saves through it passes through one stand-in more,
/// never a silent success.
///
/// A path is kept as it is given, whole. A folder is nothing of its own here: it is what
/// the paths of the files say, it shows in a listing where a folder of FAT would, and it
/// is gone with the last file under it.
#[derive(Clone, Debug, Default)]
pub struct MemoryCard {
    /// The files, by their name as FAT would match it: the name as it was written (a path
    /// of the card as it was written, `/` included), and its bytes.
    files: BTreeMap<String, (String, Vec<u8>)>,
    /// Whether the journal already has the line of this card. `std` only.
    #[cfg(feature = "std")]
    said: core::cell::Cell<bool>,
    /// One line per call that no filesystem took. `std` only.
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl MemoryCard {
    /// A card that is there and holds nothing.
    pub fn new() -> MemoryCard {
        MemoryCard::default()
    }

    /// How FAT matches a name of the card: without regard to the case of ASCII letters.
    fn key(name: &str) -> String {
        name.to_ascii_lowercase()
    }

    /// What lies directly under a folder of the card: the files whose key is the key of
    /// the folder and a name, and a folder for each name that follows it in the key of a
    /// longer path. The root is the empty path. `None` where no file of the card is under
    /// the folder: a folder is nothing of its own here. The files come first, by their
    /// key, and the folders after, by theirs.
    fn under(&self, folder: &str) -> Option<Vec<Entry>> {
        let head = Self::key(folder);
        let head = if head.is_empty() {
            head
        } else {
            format!("{head}/")
        };
        let mut entries: Vec<Entry> = Vec::new();
        let mut folders: BTreeMap<String, ()> = BTreeMap::new();
        for (name, data) in self.files.values() {
            // the key is the name as FAT matches it: as long as the name, letter for letter
            let key = Self::key(name);
            let Some(under) = key.strip_prefix(head.as_str()) else {
                continue;
            };
            match under.find('/') {
                None => entries.push(Entry {
                    name: name[head.len()..].to_string(),
                    directory: false,
                    size: data.len() as u32,
                }),
                Some(end) => {
                    folders
                        .entry(name[head.len()..head.len() + end].to_string())
                        .or_insert(());
                }
            }
        }
        if !head.is_empty() && entries.is_empty() && folders.is_empty() {
            return None;
        }
        entries.extend(folders.into_keys().map(|name| Entry {
            name,
            directory: true,
            size: 0,
        }));
        Some(entries)
    }
}

impl Storage for MemoryCard {
    fn present(&mut self) -> bool {
        #[cfg(feature = "std")]
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(
                FallbackKind::Placeholder,
                "storage",
                "memory card",
            ));
        }
        true
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        Ok(self.under("").unwrap_or_default())
    }

    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        if self.files.contains_key(&Self::key(path)) {
            // as a card that is FAT answers for a file where a folder should be
            return Err(StorageError::Failed(String::from(
                "a file of the card has that path",
            )));
        }
        self.under(path).ok_or(StorageError::NotFound)
    }

    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        Ok(self.files.contains_key(&Self::key(name)))
    }

    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.files
            .get(&Self::key(name))
            .map(|(_, data)| data.clone())
            .ok_or(StorageError::NotFound)
    }

    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        // what no filesystem takes either: no name at all, or a path with nothing in one
        // of its places
        if name.split('/').any(|part| part.is_empty()) {
            return Err(StorageError::Failed(String::from(
                "not a path of a file of the card",
            )));
        }
        // the one step a reader can see: the file is the new one or the old one
        self.files
            .insert(Self::key(name), (name.to_string(), data.to_vec()));
        #[cfg(feature = "std")]
        self.journal
            .borrow_mut()
            .push(noted(FallbackKind::Placeholder, "storage.write", name));
        Ok(())
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        // a file, gone; a folder goes with its last file, and is nothing to remove here
        self.files
            .remove(&Self::key(name))
            .map(|_| ())
            .ok_or(StorageError::NotFound)
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}

/// No card in the device: what a board answers with its slot empty, and the negative
/// build of the tests. `present` is `false`; everything else is [`StorageError::Absent`].
///
/// **A stand-in for a device without a card, and it says so in the journal**: one line,
/// the first time the model asks whether a card is there. Nothing else is ever answered
/// `Ok`, so there is nothing else to journal: the model shows the error the legacy shows
/// for a missing card, and no success.
#[derive(Clone, Debug, Default)]
pub struct AbsentCard {
    /// Whether the journal already has the line of this card. `std` only.
    #[cfg(feature = "std")]
    said: core::cell::Cell<bool>,
    /// The journal: the one line. `std` only.
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl AbsentCard {
    /// A device with no card in it.
    pub fn new() -> AbsentCard {
        AbsentCard::default()
    }
}

impl Storage for AbsentCard {
    fn present(&mut self) -> bool {
        #[cfg(feature = "std")]
        if !self.said.replace(true) {
            self.journal
                .borrow_mut()
                .push(noted(FallbackKind::Placeholder, "storage", "no card"));
        }
        false
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        Err(StorageError::Absent)
    }

    fn list_dir(&mut self, _path: &str) -> Result<Vec<Entry>, StorageError> {
        Err(StorageError::Absent)
    }

    fn exists(&mut self, _name: &str) -> Result<bool, StorageError> {
        Err(StorageError::Absent)
    }

    fn read(&mut self, _name: &str) -> Result<Vec<u8>, StorageError> {
        Err(StorageError::Absent)
    }

    fn write(&mut self, _name: &str, _data: &[u8]) -> Result<(), StorageError> {
        Err(StorageError::Absent)
    }

    fn remove(&mut self, _name: &str) -> Result<(), StorageError> {
        Err(StorageError::Absent)
    }

    fn erase_media(&mut self, _erased: Erased) -> Result<(), StorageError> {
        // not the default: no card is not a card without an erase
        Err(StorageError::Absent)
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A card that starts empty keeps what it is given, whole, and matches its names as
    /// FAT does.
    #[test]
    fn the_memory_card_keeps_whole_files() {
        let mut card = MemoryCard::new();
        assert!(card.present());
        assert_eq!(card.list(), Ok(vec![]));
        assert_eq!(card.exists("Default.json"), Ok(false));
        assert_eq!(card.read("Default.json"), Err(StorageError::NotFound));
        card.write("Default.json", b"{\"descriptor\": \"x\"}")
            .expect("written");
        assert_eq!(
            card.exists("default.JSON"),
            Ok(true),
            "FAT ignores the case"
        );
        assert_eq!(
            card.read("DEFAULT.json"),
            Ok(b"{\"descriptor\": \"x\"}".to_vec())
        );
        assert_eq!(
            card.list(),
            Ok(vec![Entry {
                name: String::from("Default.json"),
                directory: false,
                size: 19
            }])
        );
        // the save of the legacy writes no newline after a file; a second save replaces
        // the first whole
        card.write("Default.json", b"{}").expect("written again");
        assert_eq!(card.read("Default.json"), Ok(b"{}".to_vec()));
        assert_eq!(card.remove("Default.json"), Ok(()));
        assert_eq!(card.remove("Default.json"), Err(StorageError::NotFound));
        // a path of the card is kept as it is, under folders that are made for it; the
        // root shows the folder, as a card that is FAT would, and not the files in it
        card.write("specte-rs/label", b"Power cycle")
            .expect("a path is kept");
        card.write("specte-rs/73c5da0a/regtest/0/descriptor", b"wpkh(x)")
            .expect("a path is kept");
        assert_eq!(
            card.read("SPECTE-RS/73C5DA0A/REGTEST/0/DESCRIPTOR"),
            Ok(b"wpkh(x)".to_vec()),
            "FAT ignores the case, in a path too"
        );
        assert_eq!(card.exists("specte-rs/label"), Ok(true));
        assert_eq!(
            card.exists("specte-rs/73c5da0a/regtest/1/descriptor"),
            Ok(false)
        );
        assert_eq!(
            card.list(),
            Ok(vec![Entry {
                name: String::from("specte-rs"),
                directory: true,
                size: 0
            }])
        );
        assert_eq!(
            card.list_dir("specte-rs"),
            Ok(vec![
                Entry {
                    name: String::from("label"),
                    directory: false,
                    size: 11
                },
                Entry {
                    name: String::from("73c5da0a"),
                    directory: true,
                    size: 0
                },
            ])
        );
        assert_eq!(
            card.list_dir("specte-rs/73c5da0a/regtest"),
            Ok(vec![Entry {
                name: String::from("0"),
                directory: true,
                size: 0
            }])
        );
        assert_eq!(
            card.list_dir("specte-rs/73c5da0a/regtest/0"),
            Ok(vec![Entry {
                name: String::from("descriptor"),
                directory: false,
                size: 7
            }])
        );
        assert_eq!(
            card.list_dir("specte-rs/nowhere"),
            Err(StorageError::NotFound),
            "a folder no file is under is not there"
        );
        assert_eq!(
            card.list_dir("specte-rs/label"),
            Err(StorageError::Failed(String::from(
                "a file of the card has that path"
            ))),
            "and a file is no folder"
        );
        // a folder goes with its last file, and is nothing to remove here
        assert_eq!(card.remove("specte-rs"), Err(StorageError::NotFound));
        assert_eq!(card.remove("specte-rs/label"), Ok(()));
        assert_eq!(
            card.list_dir("specte-rs")
                .expect("the folder is still there")
                .iter()
                .map(|entry| entry.name.clone())
                .collect::<Vec<_>>(),
            ["73c5da0a"]
        );
        card.remove("specte-rs/73c5da0a/regtest/0/descriptor")
            .expect("removed");
        assert_eq!(card.list(), Ok(vec![]), "and gone with the last of them");
        // what is not a path of a file of the card: no name, a path with nothing before
        // or after a `/`
        for not_a_name in ["", "/file.txt", "dir/", "dir//file.txt"] {
            assert!(
                matches!(card.write(not_a_name, b"x"), Err(StorageError::Failed(_))),
                "{not_a_name:?}"
            );
        }
    }

    /// No card: nothing is answered but that it is not there.
    #[test]
    fn the_absent_card_answers_nothing() {
        let mut card = AbsentCard::new();
        assert!(!card.present());
        assert_eq!(card.list(), Err(StorageError::Absent));
        assert_eq!(card.list_dir("specte-rs"), Err(StorageError::Absent));
        assert_eq!(card.exists("a.txt"), Err(StorageError::Absent));
        assert_eq!(card.read("a.txt"), Err(StorageError::Absent));
        assert_eq!(card.write("a.txt", b"a"), Err(StorageError::Absent));
        assert_eq!(card.remove("a.txt"), Err(StorageError::Absent));
        assert_eq!(
            card.erase_media(Erased::Volume),
            Err(StorageError::Absent),
            "no card is not a card without an erase"
        );
    }

    /// The stand-in cards are lines of the journal: a write no filesystem took, each time;
    /// what the card is, once.
    #[cfg(feature = "std")]
    #[test]
    fn the_stand_in_cards_say_what_they_are() {
        let write = |name: &str| Fallback {
            kind: FallbackKind::Placeholder,
            asked: "storage.write",
            what: name.to_string(),
        };
        let said = |what: &str| Fallback {
            kind: FallbackKind::Placeholder,
            asked: "storage",
            what: what.to_string(),
        };
        let mut card = MemoryCard::new();
        assert!(card.fallbacks().is_empty());
        assert!(card.present());
        assert!(card.present());
        assert_eq!(card.fallbacks(), vec![said("memory card")], "said once");
        card.write("a.txt", b"a").expect("written");
        card.write("a.txt", b"aa").expect("written");
        card.write("b.txt", b"b").expect("written");
        assert_eq!(
            card.fallbacks(),
            vec![
                said("memory card"),
                write("a.txt"),
                write("a.txt"),
                write("b.txt")
            ]
        );
        assert_eq!(
            card.read("a.txt"),
            Ok(b"aa".to_vec()),
            "and nothing is a silent success: the bytes are there"
        );

        let mut card = AbsentCard::new();
        assert!(card.fallbacks().is_empty());
        assert!(!card.present());
        assert!(!card.present());
        assert_eq!(card.fallbacks(), vec![said("no card")], "said once");
        assert_eq!(card.write("a.txt", b"a"), Err(StorageError::Absent));
        assert_eq!(
            card.fallbacks(),
            vec![said("no card")],
            "an error is no stand-in answer"
        );
    }

    /// The kinds have the names the journal prints.
    #[test]
    fn the_errors_say_what_they_are() {
        let errors = [
            (StorageError::Absent, "absent", "the card is not present"),
            (
                StorageError::Corrupt,
                "corrupt",
                "the card is present and cannot be used",
            ),
            (StorageError::NoRoom, "no room", "the card is full"),
            (
                StorageError::NotFound,
                "not found",
                "the card is missing the file",
            ),
            (StorageError::Busy, "busy", "the card is in use"),
            (
                StorageError::Failed(String::from("EIO")),
                "failed",
                "the card failed: EIO",
            ),
            (
                StorageError::CannotErase,
                "cannot erase",
                "the card cannot be erased",
            ),
        ];
        for (error, name, said) in errors {
            assert_eq!(error.name(), name);
            assert_eq!(error.to_string(), said);
        }
    }
}
