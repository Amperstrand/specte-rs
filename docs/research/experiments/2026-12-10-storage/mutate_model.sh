#!/bin/bash
# Mutations of the model, one at a time: for each, which tests of the model fail. The file is
# put back after each, and at the end whatever happened before.
#
#     docs/research/experiments/2026-12-10-storage/mutate_model.sh [<checkout>]
#
# Two guards, since the night of 2026-12-10: a run was cut by a restart of the host in its
# last mutation, the file stayed mutated, the mutation went into a commit unseen (e6d81e7:
# the write of a save no longer answered its error), and a test of the storage grew to
# 19.9 GB (growth/README.md). So:
#   - the script runs only on a file that is clean in git, and puts it back from git: in the
#     trap, at a signal, and at the end;
#   - every mutated line carries the word MUTATION in a comment, so that a line left behind
#     is found by a search (`git grep -n MUTATION -- rust/model/src`), and the script refuses
#     to start while one is in the tree;
#   - every cargo call runs under a memory ceiling (~/specte-virt/lanes/bounded.sh, or
#     $BOUNDED): a mutation that turns a test into a loop without end dies alone. Without a
#     ceiling the script refuses: the evidence is not worth a host.
#     BOUNDED_MEM=6G ~/specte-virt/lanes/bounded.sh docs/research/.../mutate_model.sh
#     runs the whole script under one ceiling as well.
set -u
CHECKOUT=${1:-.}
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
FILE=$CHECKOUT/rust/model/src/saves.rs
[ -x "$BOUNDED" ] || { echo "REFUSED: no bounded.sh at \$BOUNDED ($BOUNDED): every cargo call of this script runs under a ceiling" >&2; exit 2; }
[ -d /run/user/$(id -u) ] || { echo "REFUSED: no user manager: bounded.sh would run the tests UNBOUNDED" >&2; exit 2; }
cd $CHECKOUT || exit 1
if [ -n "$(git status --porcelain -- rust/model/src/saves.rs)" ]; then
  echo "REFUSED: rust/model/src/saves.rs is not clean in git: a mutation is made on a committed file alone (commit it first)" >&2
  exit 2
fi
if git grep -n "MUTATION" -- rust/model/src >/dev/null 2>&1; then
  echo "REFUSED: a mutation is already in the tree:" >&2
  git grep -n "MUTATION" -- rust/model/src >&2
  exit 2
fi
UNBUILT=$(mktemp -t specte-model-unbuilt.XXXXXX)
restore() { git checkout -- rust/model/src/saves.rs; rm -f "$UNBUILT"; }
trap 'restore' EXIT INT TERM HUP
echo "commit $(git rev-parse HEAD), saves.rs sha256 $(sha256sum rust/model/src/saves.rs | cut -c1-64)"
mutate() {  # name old new
  local NAME=$1
  restore
  python3 - "$FILE" "$2" "$3" <<'PY'
import sys
path, old, new = sys.argv[1], sys.argv[2].encode().decode("unicode_escape"), sys.argv[3].encode().decode("unicode_escape")
s = open(path).read()
assert s.count(old) == 1, s.count(old)
open(path, "w").write(s.replace(old, new))
PY
  echo "=== $NAME"
  if ! (cd rust && "$BOUNDED" env BOUNDED_MEM=6G cargo test -q --no-run -p specte-model > /dev/null 2> "$UNBUILT"); then
    echo "  THE MUTATION DOES NOT COMPILE: no evidence"; head -5 "$UNBUILT" | cut -c1-150
    return
  fi
  # the tests that fail, by name, with the first line of what they say; then the count
  (cd rust && BOUNDED_MEM=6G "$BOUNDED" cargo test --no-fail-fast -p specte-model 2>&1 | awk '
    /^test .* \.\.\. FAILED$/ { print; next }
    /^---- .* stdout ----$/ { name = $2; next }
    /^thread .* panicked at/ { if ((getline message) > 0) print "    " name ": " message; next }
    /^test result:/ { print }' | grep -v "test result: ok" | cut -c1-170)
  echo "  memory at the ceiling: $(journalctl -k --since "-2min" --no-pager 2>/dev/null | grep -c 'out of memory')"
}
mutate "MU1: the write put out (its call commented)" 'self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' '// MUTATION: the write is not called'
mutate "MU2: the name of the mnemonic of BIP-85 says words for mnemonic" '"bip85-{}-mnemonic-{}-{}.txt",' '"bip85-{}-words-{}-{}.txt", // MUTATION'
mutate "MU3: a newline after the content" 'self.storage.write(&name, content.as_bytes())' 'self.storage.write(&name, format!("{content}\\n").as_bytes()) /* MUTATION */'
mutate "MU4: no question before a file that is there" 'if save.prompt().is_some() {' 'if false && save.prompt().is_some() { // MUTATION'
mutate "MU6: the alert of an error cannot be left (its OK refused)" 'if self.state == "dyn.error" {' 'if false && self.state == "dyn.error" { // MUTATION'
mutate "MU7: the card answers file_exists for a row that saves nothing (the keystore of the flash)" 'if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {' 'if let Some(save) = Some(Save::WalletDescriptor) { // MUTATION'
mutate "MU8: the loop of a range has no end of its own (the bound of the files of one save put out)" 'if which >= FILES_OF_ONE_SAVE {' 'if false && which >= FILES_OF_ONE_SAVE { // MUTATION'
mutate "MU5: the failure of the card shown as success (the error swallowed)" 'self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' 'let _ = self.storage.write(&name, content.as_bytes()); // MUTATION'
restore
trap - EXIT INT TERM HUP
echo "=== restored: $(git status --porcelain -- rust/model/src/saves.rs | wc -l) changes in rust/model/src/saves.rs, $(git grep -c MUTATION -- rust/model/src | wc -l) files with a mutation"
