#!/bin/bash
# Mutations of the BIP-85 of the wallet, one at a time: for each, which tests of the crate
# fail. The same guards as mutate_model.sh (read there why): a committed and clean file
# alone, put back from git at a signal and at the end, the word MUTATION on every mutated
# line, no evidence said so, and every cargo call under a memory ceiling.
#
#     docs/research/experiments/2026-12-10-storage/mutate_bip85.sh [<checkout>]
#
# What is asked here: that the tests hold the composition to the BIP, to the firmware and
# to bip85_extended (#171). A mutant that the crate sees is a mutant the board would carry
# unseen, since the board links the composition alone.
set -u
CHECKOUT=${1:-.}
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
FILE=rust/wallet/src/bip85.rs
NOEVIDENCE=0
[ -x "$BOUNDED" ] || { echo "REFUSED: no bounded.sh at \$BOUNDED ($BOUNDED): every cargo call of this script runs under a ceiling" >&2; exit 2; }
[ -d /run/user/$(id -u) ] || { echo "REFUSED: no user manager: bounded.sh would run the tests UNBOUNDED" >&2; exit 2; }
cd $CHECKOUT || exit 1
[ -z "$(git status --porcelain -- "$FILE")" ] || { echo "REFUSED: $FILE is not clean in git (commit it first)" >&2; exit 2; }
if git grep -n "MUTATION" -- rust/wallet/src >/dev/null 2>&1; then
  echo "REFUSED: a mutation is already in the tree:" >&2
  git grep -n "MUTATION" -- rust/wallet/src >&2
  exit 2
fi
UNBUILT=$(mktemp -t specte-wallet-unbuilt.XXXXXX)
restore() { git checkout -- "$FILE"; rm -f "$UNBUILT"; }
trap 'restore' EXIT INT TERM HUP
echo "commit $(git rev-parse HEAD), bip85.rs sha256 $(sha256sum "$FILE" | cut -c1-64)"
mutate() {  # name old new
  local NAME=$1
  restore
  if ! python3 - "$CHECKOUT/$FILE" "$2" "$3" <<'PY'
import sys
path, old, new = sys.argv[1], sys.argv[2].encode().decode("unicode_escape"), sys.argv[3].encode().decode("unicode_escape")
s = open(path).read()
if s.count(old) != 1:
    print("ANCHOR NOT FOUND: %d times in %s" % (s.count(old), path))
    sys.exit(3)
open(path, "w").write(s.replace(old, new))
PY
  then
    echo "=== $NAME"
    echo "  THE ANCHOR IS NOT FOUND: NO EVIDENCE"
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  echo "=== $NAME"
  if ! (cd rust && "$BOUNDED" env BOUNDED_MEM=6G cargo test -q --no-run -p specte-wallet > /dev/null 2> "$UNBUILT"); then
    echo "  THE MUTATION DOES NOT COMPILE: NO EVIDENCE"; head -5 "$UNBUILT" | cut -c1-150
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  (cd rust && BOUNDED_MEM=6G "$BOUNDED" cargo test -p specte-wallet --lib bip85 2>&1 | awk '
    /^test .* \.\.\. ok$/ { next }
    /^test .* \.\.\. FAILED$/ { print; next }
    /^---- .* stdout ----$/ { name = $2; next }
    /^thread .* panicked at/ { if ((getline message) > 0) print "    " name ": " message; next }
    /^test result:/ { print }' | cut -c1-170)
}
mutate "BA1: the HMAC keyed with another message (bip-entropy-from-x)" 'const BIP85_MAGIC: &[u8] = b"bip-entropy-from-k";' 'const BIP85_MAGIC: &[u8] = b"bip-entropy-from-x"; // MUTATION'
mutate "BA2: the halves of the xprv swapped (the key first, as BIP-32 would)" '    raw[13..45].copy_from_slice(&entropy[..32]);
    raw[46..78].copy_from_slice(&entropy[32..]);' '    raw[13..45].copy_from_slice(&entropy[32..]); // MUTATION
    raw[46..78].copy_from_slice(&entropy[..32]);'
mutate "BA3: the mnemonic under the application of the xprv" 'const APP_MNEMONIC: u32 = 39;' 'const APP_MNEMONIC: u32 = 32; // MUTATION'
mutate "BA4: the WIF takes the second half of the entropy" 'bitcoin::secp256k1::SecretKey::from_slice(&entropy[..32])' 'bitcoin::secp256k1::SecretKey::from_slice(&entropy[32..]) /* MUTATION */'
mutate "BA5: a byte of hex in uppercase" 'bytes.to_hex_string(Case::Lower)' 'bytes.to_hex_string(Case::Upper) // MUTATION'
restore
trap - EXIT INT TERM HUP
echo "=== restored: $(git status --porcelain -- "$FILE" | wc -l) changes in $FILE, $(git grep -c MUTATION -- rust/wallet/src | wc -l) files with a mutation"
echo "=== mutants without evidence: $NOEVIDENCE of 5"
[ "$NOEVIDENCE" = 0 ]
