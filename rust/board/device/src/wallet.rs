//! Which wallet stands behind the loopback's `Crypto` seam: the real wallet by default,
//! or the recorded answers when asked for explicitly.

use alloc::format;
use alloc::string::String;

/// The flag that asks for the recorded answers (`VectorCrypto`) instead of the real wallet.
pub const RECORDED_FLAG: &str = "--wallet=recorded";

/// The flag that asks for the real wallet explicitly (the default; kept so tools that
/// already pass it keep working).
pub const REAL_FLAG: &str = "--wallet=real";

/// Which wallet stands behind the model's `Crypto` seam on the loopback.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WalletMode {
    /// The real wallet (`specte-crypto` / `specte-wallet`): the normal path.
    Real,
    /// The recorded answers (`specte_model::VectorCrypto`): an explicit stand-in.
    Recorded,
}

impl WalletMode {
    /// Parse the wallet choice from command-line arguments.
    ///
    /// With no `--wallet=...` argument the real wallet is chosen. `--wallet=real` selects
    /// the real wallet; `--wallet=recorded` selects the recorded answers; any other value
    /// after `--wallet=` is refused.
    pub fn from_args<I, S>(args: I) -> Result<Self, String>
    where
        I: IntoIterator<Item = S>,
        S: AsRef<str>,
    {
        let mut mode = WalletMode::Real;
        for arg in args {
            let arg = arg.as_ref();
            if let Some(value) = arg.strip_prefix("--wallet=") {
                mode = match value {
                    "real" => WalletMode::Real,
                    "recorded" => WalletMode::Recorded,
                    other => {
                        return Err(format!(
                            "--wallet={other}: expected `real` or `recorded` (the default is real)"
                        ));
                    }
                };
            }
        }
        Ok(mode)
    }

    /// Whether the real wallet stands behind the session.
    pub fn is_real(self) -> bool {
        matches!(self, WalletMode::Real)
    }

    /// What `!identity` reports in `"crypto"`.
    pub fn crypto_name(self) -> &'static str {
        match self {
            WalletMode::Real => "specte-wallet",
            WalletMode::Recorded => "recorded",
        }
    }
}
