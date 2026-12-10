#!/bin/bash
# Mutations of the model, one at a time: the write put out, the name changed, a newline added.
# For each: which test of the model fails. The file is put back after each.
set -u
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-8}
CHECKOUT=${1:-.}; FILE=$CHECKOUT/rust/model/src/saves.rs
# where the script keeps the original of the file and what a build that failed said
KEEP=/tmp/opencode/specte-mutations; [ -d /tmp/opencode ] || KEEP=$(mktemp -d)
UNBUILT=$KEEP/unbuilt.txt
mkdir -p "$KEEP"
cd $CHECKOUT || exit 1
cp $FILE "$KEEP/saves.rs.orig"
mutate() {  # name python-replacement
  local NAME=$1
  cp "$KEEP/saves.rs.orig" $FILE
  python3 - "$FILE" "$2" "$3" <<'PY'
import sys
path, old, new = sys.argv[1], sys.argv[2].encode().decode("unicode_escape"), sys.argv[3].encode().decode("unicode_escape")
s = open(path).read()
assert s.count(old) == 1, s.count(old)
open(path, "w").write(s.replace(old, new))
PY
  echo "=== $NAME"
  if ! (cd rust && cargo test -q --no-run -p specte-model > /dev/null 2> "$UNBUILT"); then
    echo "  THE MUTATION DOES NOT COMPILE: no evidence"; head -5 "$UNBUILT" | cut -c1-150
    cp "$KEEP/saves.rs.orig" $FILE
    return
  fi
  (cd rust && cargo test -q --no-fail-fast -p specte-model 2>&1 | grep -E "^test .* --- FAILED|^test [a-z_:]+ --- FAILED|test result|^  - [a-z]" | grep -v "test result: ok" | sed -E 's/^thread .*//; s/^ +//' | cut -c1-150)
}
mutate "MU1: the write put out (its call commented)" 'self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' '// MUTATION: self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;'
mutate "MU2: the name of the mnemonic of BIP-85 says words for mnemonic" '"bip85-{}-mnemonic-{}-{}.txt"' '"bip85-{}-words-{}-{}.txt"' 
mutate "MU3: a newline after the content" 'self.storage.write(&name, content.as_bytes())' 'self.storage.write(name, format!("{content}\\n").as_bytes())'
mutate "MU4: no question before a file that is there" 'if save.prompt().is_some() {' 'if false && save.prompt().is_some() {'
mutate "MU6: the alert of an error cannot be left (its OK refused)" 'if self.state == "dyn.error" {' 'if false && self.state == "dyn.error" {'
mutate "MU7: the card answers file_exists for a row that saves nothing (the keystore of the flash)" 'if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {' 'if let Some(save) = Some(Save::WalletDescriptor) {'
mutate "MU5: the failure of the card shown as success (the error swallowed)" '            let content = self.content_of(save, which, screen)?;\n            self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' '            let content = self.content_of(save, which, screen)?;\n            let _ = self.storage.write(&name, content.as_bytes());'
cp "$KEEP/saves.rs.orig" $FILE
cd $CHECKOUT && git diff --stat -- rust/model/src/saves.rs | tail -1; echo "restored: $(git status --short rust/model/src/saves.rs | wc -l) changes left"
