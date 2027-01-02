//! The parts of the model: the constructors of `Model`, and how a model is wired to its
//! clock, its crypto, its storage, its source of random bytes, its smartcard and its
//! keystore. What the model holds, its actions and its widgets are in the root of the crate.
//! `AbsentCard` and `MemoryKeyStore` are in scope for the links of the docs alone.

use alloc::boxed::Box;
use alloc::collections::{BTreeMap, BTreeSet};
use alloc::string::String;
use alloc::vec;
use core::cell::RefCell;

use specte_qr_encode::{PsbtQrDecoder, QrFormat};
use zeroize::Zeroizing;

use crate::clock::Clock;
use crate::compiled_spec::{Spec, Var};
use crate::crypto::{Crypto, VectorCrypto};
use crate::kept;
use crate::keypad::RandomBytes;
#[allow(unused_imports)]
use crate::keystore::{AbsentKeyStore, KeyStore, MemoryKeyStore};
use crate::smartcard::{AbsentSmartcard, Smartcard};
#[allow(unused_imports)]
use crate::storage::{AbsentCard, MemoryCard, Storage};
use crate::Model;

#[cfg(feature = "std")]
use crate::clock::SystemClock;

impl Model {
    /// The model with the clock of the host. `std` only: the simulator and the tests use it.
    #[cfg(feature = "std")]
    pub fn new(spec: Spec, start: &str, variables: BTreeMap<String, Var>) -> Model {
        Model::with_clock(spec, start, variables, Box::new(SystemClock))
    }

    /// The model with the clock of the caller (see [`Clock`]) and the recorded answers of
    /// the spec for a wallet ([`VectorCrypto`]). Without the `std` feature this is the
    /// only constructor besides [`Model::with_crypto`].
    pub fn with_clock(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
    ) -> Model {
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            Box::new(MemoryCard::new()),
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with the clock of the caller and the wallet of the caller (see [`Crypto`]).
    /// The card is the stand-in of the characterization builds ([`MemoryCard`]): there,
    /// and empty.
    pub fn with_crypto(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
    ) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            Box::new(MemoryCard::new()),
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with the card of the caller too (see [`Storage`]): the card of a host
    /// image, the slot of a board, or none ([`AbsentCard`]).
    pub fn with_storage(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
    ) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with a source of random bytes for its shuffled keypads too (see
    /// [`RandomBytes`]). The source is installed before the first screen is entered, so a boot
    /// onto a PIN screen draws its first layout from it rather than from the clock.
    pub fn with_random_bytes(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        random: Box<dyn RandomBytes>,
    ) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            Some(random),
        )
    }

    /// The model with the smartcard of the caller too (see [`Smartcard`]): the card of a
    /// transcript that was recorded ([`RecordedSmartcard`]), or none ([`AbsentSmartcard`]).
    #[cfg(feature = "std")]
    pub fn with_smartcard(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
    ) -> Model {
        Model::with_parts(
            spec, start, variables, clock, crypto, storage, smartcard, None,
        )
    }

    /// The model with every part of it given: the spec, the screen it starts on, the
    /// variables that differ from the spec's, its clock, its wallet, its card, its
    /// smartcard and its optional keypad random source. The keystore at rest is the one
    /// that keeps nothing ([`AbsentKeyStore`]).
    #[allow(clippy::too_many_arguments)]
    fn with_parts(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
        random: Option<Box<dyn RandomBytes>>,
    ) -> Model {
        Model::with_every_part(
            spec, start, variables, clock, crypto, storage, smartcard, random, None,
        )
    }

    /// The model with the keystore at rest of the caller too (see [`KeyStore`]): the one over
    /// an image of the flash, a keystore in memory ([`MemoryKeyStore`]), or none
    /// ([`AbsentKeyStore`]). The keystore is read before the first screen is entered, so a
    /// boot asks for the PIN a locked keystore keeps, warns of spent attempts, or lets a PIN
    /// be chosen ([`Model::keystore_opens`]). The card is the caller's; there is no smartcard.
    pub fn with_keystore(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        keystore: Box<dyn KeyStore>,
    ) -> Model {
        Model::with_every_part(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            None,
            Some(keystore),
        )
    }

    /// The model with the keystore at rest and a source of random bytes for its shuffled
    /// keypads (see [`KeyStore`] and [`RandomBytes`]): what a board has, where the generator
    /// of the chip draws for both. The keystore is read before the first screen is entered,
    /// as in [`Model::with_keystore`], and the source is installed before the first keypad
    /// is shown, as in [`Model::with_random_bytes`]; where the start makes a keystore, its
    /// draws come first, and the pad's after them.
    #[allow(clippy::too_many_arguments)]
    pub fn with_keystore_and_random_bytes(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        keystore: Box<dyn KeyStore>,
        random: Box<dyn RandomBytes>,
    ) -> Model {
        Model::with_every_part(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            Some(random),
            Some(keystore),
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn with_every_part(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
        random: Option<Box<dyn RandomBytes>>,
        keystore: Option<Box<dyn KeyStore>>,
    ) -> Model {
        let mut vars = BTreeMap::new();
        for (k, v) in &spec.default_variables {
            vars.insert(k.clone(), Var::from_json(v));
        }
        vars.extend(variables);
        let mut m = Model {
            spec,
            vars,
            stack: vec![],
            state: String::new(),
            trace: vec![],
            host_result: None,
            busy_answer: None,
            pipeline_stages: vec![],
            pipeline_after: None,
            in_host_request: false,
            as_popup: false,
            host_cmd: None,
            pad: vec![],
            pad_seq: 0,
            clock: RefCell::new(clock),
            random,
            crypto,
            storage,
            smartcard,
            keystore: keystore.unwrap_or_else(|| Box::new(AbsentKeyStore::new())),
            old_pin: None,
            card_ask: None,
            card_files: vec![],
            sd_file: None,
            sd_answer: None,
            qr_decoder: PsbtQrDecoder::new(),
            qr_code: None,
            qr_last_refused: None,
            qr_frames: 0,
            qr_fed: 0,
            card_refused: None,
            card_key: None,
            host_args: Zeroizing::new(String::new()),
            host_flags: BTreeMap::new(),
            review_open: false,
            reviewed: None,
            confirmed: None,
            answer_signed: None,
            wallet_under: None,
            typed_on: BTreeSet::new(),
            keyboard: crate::keyboard::Editor::default(),
            host_closed: Model::waits_for_pin(start),
            kept: kept::Kept::default(),
            signed_psbt: None,
            sd_qr_format: QrFormat::Text,
            psbt_qr: None,
            qr_opened_ns: 0,
            device_wallet_descriptor: None,
        };
        // the keystore at rest is read before the first row is taken: the rows of the boot
        // choose the screen from what it keeps
        m.keystore_opens();
        m.enter(start, 1, "", None);
        m
    }
}
