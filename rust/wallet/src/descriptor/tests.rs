use super::*;

/// One context of the caller serves a wallet: its keys, its outputs and the paths it
/// places give what the forms without a context give (which make a context of their
/// own per call, and per key).
#[test]
fn one_context_gives_what_a_context_per_call_gives() {
    let secp = Secp256k1::new();
    let root = HdKey::from_seed(&[0x5a; 64]).expect("root");
    let account = [84 + HARDENED, HARDENED, HARDENED];
    let fingerprint = root.my_fingerprint_with(&secp).expect("fingerprint");
    let zpub = root
        .derive_with(&account, &secp)
        .expect("account")
        .to_public_with(&secp)
        .expect("public")
        .with_version(slip132::version(Network::Main, "zpub").expect("zpub"));
    let keys = format!(
        "([{}/84h/0h/0h]{}/{{0,1}}/*)",
        fingerprint.to_hex_string(Case::Lower),
        zpub.to_base58(None).expect("base58")
    );
    for text in [format!("wpkh{keys}"), format!("sh(wpkh{keys})")] {
        let descriptor = Descriptor::parse_with(&secp, &text).expect("descriptor");
        for network in [Network::Main, Network::Test] {
            assert_eq!(
                descriptor.key_dicts_with(&secp, network),
                descriptor.key_dicts(network),
                "{text}"
            );
        }
        assert_eq!(
            descriptor.root_fingerprints_with(&secp),
            descriptor.root_fingerprints(),
            "{text}"
        );
        for (index, branch) in [(0, 0), (7, 1)] {
            let mine = descriptor
                .derive_with(index, branch, &secp)
                .expect("output");
            let theirs = descriptor.derive(index, branch).expect("output");
            assert_eq!(
                mine.script_pubkey, theirs.script_pubkey,
                "{text} at {index}/{branch}"
            );
            assert_eq!(mine.text, theirs.text, "{text} at {index}/{branch}");
            let derivation: Vec<u32> = account.iter().copied().chain([branch, index]).collect();
            assert_eq!(
                descriptor.check_derivation_with(&secp, fingerprint, &derivation),
                descriptor.check_derivation(fingerprint, &derivation),
                "{text} at {index}/{branch}"
            );
        }
    }
}
