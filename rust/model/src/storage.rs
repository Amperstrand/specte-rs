//! The card behind the device: what the model asks for when a file is saved to it.
//!
//! The legacy has one place for everything it saves: the SD card (`SDCard`,
//! src/platform.py:55-104), mounted raw at `/sd`. The model writes no file of its own.
//! Everything that reaches the card or asks whether it is there goes through [`Storage`],
//! beside [`crate::Crypto`]: the same model runs with a card that is a file image on a host
//! (`rust/board/card`), with the card slot of a board, with no card at all ([`AbsentCard`]),
//! and with the stand-in of the characterization builds ([`MemoryCard`]).
//!
//! Nothing here answers a default: a call that does not reach a filesystem answers the
//! error that says why ([`StorageError`]), and the model shows the error the legacy shows.

use alloc::collections::BTreeMap;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

#[cfg(feature = "std")]
use crate::{Fallback, FallbackKind};

/// Why a call on the card did not do what was asked.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum StorageError {
    /// There is no card: the device has none, or it was pulled.
    Absent,
    /// The card is there and cannot be used: it cannot be mounted, or its filesystem is
    /// damaged, or what it holds cannot be read.
    Corrupt,
    /// The card has no room for what was asked: nothing was written.
    NoRoom,
    /// No file of that name on the card.
    NotFound,
    /// The card is in use: the call was refused and nothing changed. Asked again later.
    Busy,
    /// The card failed in another way; the text says how.
    Failed(String),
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
        }
    }
}

impl core::fmt::Display for StorageError {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        match self {
            StorageError::Failed(text) => write!(f, "the card failed: {text}"),
            other => write!(f, "the card is {}", match other {
                StorageError::Absent => "not present",
                StorageError::Corrupt => "present and cannot be used",
                StorageError::NoRoom => "full",
                StorageError::NotFound => "missing the file",
                StorageError::Busy => "in use",
                StorageError::Failed(_) => unreachable!(),
            }),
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

/// The card of the device: there or not, listed, read, written, removed.
///
/// Every call answers `Ok`, or the error that says what happened. A card that is not
/// there answers [`StorageError::Absent`] to everything but [`present`](Self::present),
/// which answers `false`. A card whose filesystem is not FAT, or is damaged, answers
/// [`StorageError::Corrupt`] where the legacy's `mount()` raises (`SDCard.mount`,
/// src/platform.py:76-85).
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
/// A `Send` card: the simulator shares one model between its threads.
pub trait Storage: Send {
    /// Whether a card is in the device (`SDCard.is_present`, src/platform.py:62-70). Says
    /// nothing of whether it can be used: that is for the other calls to answer.
    fn present(&mut self) -> bool;
    /// The root of the card: files and directories, without `.` and `..`. An empty list
    /// for a card that holds nothing.
    fn list(&mut self) -> Result<Vec<Entry>, StorageError>;
    /// Whether a file of that name is on the card (`SDCard.file_exists`,
    /// src/platform.py:93-94). `Err` where the card cannot be read.
    fn exists(&mut self, name: &str) -> Result<bool, StorageError>;
    /// The whole of a file of the root.
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError>;
    /// A file of the root with these bytes and no others (see the promise of the trait).
    /// A file that is there is replaced; a directory of that name is not, and answers
    /// [`StorageError::Failed`].
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError>;
    /// A file of the root, gone. [`StorageError::NotFound`] where there is none.
    fn remove(&mut self, name: &str) -> Result<(), StorageError>;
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
    Fallback { kind, asked, what: what.to_string() }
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
#[derive(Clone, Debug, Default)]
pub struct MemoryCard {
    /// The files, by their name as FAT would match it: the name as it was written, and
    /// its bytes.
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

}

impl Storage for MemoryCard {
    fn present(&mut self) -> bool {
        #[cfg(feature = "std")]
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(FallbackKind::Placeholder, "storage", "memory card"));
        }
        true
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        Ok(self
            .files
            .values()
            .map(|(name, data)| Entry { name: name.clone(), directory: false, size: data.len() as u32 })
            .collect())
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
        if name.is_empty() || name.contains('/') {
            // what no filesystem of the legacy's card takes either
            return Err(StorageError::Failed(String::from("not a name of a file of the root")));
        }
        // the one step a reader can see: the file is the new one or the old one
        self.files.insert(Self::key(name), (name.to_string(), data.to_vec()));
        #[cfg(feature = "std")]
        self.journal.borrow_mut().push(noted(FallbackKind::Placeholder, "storage.write", name));
        Ok(())
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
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
            self.journal.borrow_mut().push(noted(FallbackKind::Placeholder, "storage", "no card"));
        }
        false
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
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
        card.write("Default.json", b"{\"descriptor\": \"x\"}").expect("written");
        assert_eq!(card.exists("default.JSON"), Ok(true), "FAT ignores the case");
        assert_eq!(card.read("DEFAULT.json"), Ok(b"{\"descriptor\": \"x\"}".to_vec()));
        assert_eq!(
            card.list(),
            Ok(vec![Entry { name: String::from("Default.json"), directory: false, size: 19 }])
        );
        // the save of the legacy writes no newline after a file; a second save replaces
        // the first whole
        card.write("Default.json", b"{}").expect("written again");
        assert_eq!(card.read("Default.json"), Ok(b"{}".to_vec()));
        assert_eq!(card.remove("Default.json"), Ok(()));
        assert_eq!(card.remove("Default.json"), Err(StorageError::NotFound));
        for not_a_name in ["", "dir/file.txt", "/file.txt"] {
            assert!(matches!(card.write(not_a_name, b"x"), Err(StorageError::Failed(_))), "{not_a_name:?}");
        }
    }

    /// No card: nothing is answered but that it is not there.
    #[test]
    fn the_absent_card_answers_nothing() {
        let mut card = AbsentCard::new();
        assert!(!card.present());
        assert_eq!(card.list(), Err(StorageError::Absent));
        assert_eq!(card.exists("a.txt"), Err(StorageError::Absent));
        assert_eq!(card.read("a.txt"), Err(StorageError::Absent));
        assert_eq!(card.write("a.txt", b"a"), Err(StorageError::Absent));
        assert_eq!(card.remove("a.txt"), Err(StorageError::Absent));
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
            vec![said("memory card"), write("a.txt"), write("a.txt"), write("b.txt")]
        );
        assert_eq!(card.read("a.txt"), Ok(b"aa".to_vec()), "and nothing is a silent success: the bytes are there");

        let mut card = AbsentCard::new();
        assert!(card.fallbacks().is_empty());
        assert!(!card.present());
        assert!(!card.present());
        assert_eq!(card.fallbacks(), vec![said("no card")], "said once");
        assert_eq!(card.write("a.txt", b"a"), Err(StorageError::Absent));
        assert_eq!(card.fallbacks(), vec![said("no card")], "an error is no stand-in answer");
    }

    /// The kinds have the names the journal prints.
    #[test]
    fn the_errors_say_what_they_are() {
        let errors = [
            (StorageError::Absent, "absent", "the card is not present"),
            (StorageError::Corrupt, "corrupt", "the card is present and cannot be used"),
            (StorageError::NoRoom, "no room", "the card is full"),
            (StorageError::NotFound, "not found", "the card is missing the file"),
            (StorageError::Busy, "busy", "the card is in use"),
            (StorageError::Failed(String::from("EIO")), "failed", "the card failed: EIO"),
        ];
        for (error, name, said) in errors {
            assert_eq!(error.name(), name);
            assert_eq!(error.to_string(), said);
        }
    }
}
