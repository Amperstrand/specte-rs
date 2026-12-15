//! The instructions, the status words and the AIDs of the Satochip applet.
//!
//! Named as the applet names them (`CardEdge.java` of v0.14-0.2, `Satochip.java` of
//! v0.16-0.2). The instructions that v0.16 removed (`INS_SIGN_TRANSACTION` and the rest,
//! `0x9C26` there) are not here: the digest of a transaction is made by the wallet.

/// The class byte of every command of the applet.
pub const CLA: u8 = 0xB0;

/// The applet itself, selected by its whole AID.
pub const APPLET_AID: [u8; 9] = [0x53, 0x61, 0x74, 0x6F, 0x43, 0x68, 0x69, 0x70, 0x00];
/// The package, which `pysatochip` selects: a prefix the JCRE matches too.
pub const PACKAGE_AID: [u8; 8] = [0x53, 0x61, 0x74, 0x6F, 0x43, 0x68, 0x69, 0x70];

pub mod ins {
    pub const VERIFY_PIN: u8 = 0x42;
    pub const CHANGE_PIN: u8 = 0x44;
    pub const UNBLOCK_PIN: u8 = 0x46;
    pub const LOGOUT_ALL: u8 = 0x60;
    pub const BIP32_IMPORT_SEED: u8 = 0x6C;
    pub const BIP32_GET_EXTENDED_KEY: u8 = 0x6D;
    pub const SIGN_TRANSACTION_HASH: u8 = 0x7A;
    pub const BIP32_RESET_SEED: u8 = 0x77;
    pub const BIP32_GET_AUTHENTIKEY: u8 = 0x73;
    pub const EXPORT_AUTHENTIKEY: u8 = 0xAD;
    pub const SETUP: u8 = 0x2A;
    pub const GET_STATUS: u8 = 0x3C;
    pub const CARD_LABEL: u8 = 0x3D;
    pub const INIT_SECURE_CHANNEL: u8 = 0x81;
    pub const PROCESS_SECURE_CHANNEL: u8 = 0x82;
    /// v0.16: the factory reset, in the channel. `P1 = 0xAA`, `P2 = 0x55`.
    pub const RESET_TO_FACTORY: u8 = 0xFD;
    /// Up to v0.15: the factory reset, in the clear, the first command after each of five
    /// power cycles.
    pub const RESET_TO_FACTORY_OLD: u8 = 0xFF;
}

pub mod sw {
    pub const OK: u16 = 0x9000;
    pub const PIN_FAILED: u16 = 0x63C0;
    pub const IDENTITY_BLOCKED: u16 = 0x9C0C;
    pub const UNAUTHORIZED: u16 = 0x9C06;
    pub const SETUP_NOT_DONE: u16 = 0x9C04;
    pub const SETUP_ALREADY_DONE: u16 = 0x9C07;
    pub const BIP32_UNINITIALIZED_SEED: u16 = 0x9C14;
    pub const BIP32_INITIALIZED_SEED: u16 = 0x9C17;
    pub const NO_MEMORY_LEFT: u16 = 0x9C01;
    pub const INCORRECT_INITIALIZATION: u16 = 0x9C13;
    pub const SECURE_CHANNEL_REQUIRED: u16 = 0x9C20;
    pub const SECURE_CHANNEL_WRONG_IV: u16 = 0x9C22;
    pub const SECURE_CHANNEL_WRONG_MAC: u16 = 0x9C23;
    pub const INS_DEPRECATED: u16 = 0x9C26;
    pub const FILE_NOT_FOUND: u16 = 0x6A82;
    /// The factory reset of v0.14, done: the fifth of the five power cycles.
    pub const RESET_DONE: u16 = 0xFF00;
}

/// The magic of the factory reset of v0.16.
pub const FACTORY_RESET_P1: u8 = 0xAA;
pub const FACTORY_RESET_P2: u8 = 0x55;

/// The PIN policy of the applet (`CheckPINPolicy`), the same for a PUK.
pub const PIN_MIN: usize = 4;
pub const PIN_MAX: usize = 16;

/// A command inside the channel, as the applet reads it: `CLA INS P1 P2 Lc data`, with the
/// `Lc` there even where there is no data (a command of four bytes is padded, and v0.14
/// does not strip the padding: it reads twelve bytes of `0x0C` as the data).
pub fn command(ins: u8, p1: u8, p2: u8, data: &[u8]) -> alloc::vec::Vec<u8> {
    let mut apdu = alloc::vec![CLA, ins, p1, p2, data.len() as u8];
    apdu.extend_from_slice(data);
    apdu
}
