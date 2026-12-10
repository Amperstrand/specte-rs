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
#   - the script runs only on files that are clean in git (rust/model/src/saves.rs and
#     lib.rs), and puts them back from git: in the trap, at a signal, and at the end;
#   - every mutated line carries the word MUTATION in a comment, so that a line left behind
#     is found by a search (`git grep -n MUTATION -- rust/model/src`), and the script refuses
#     to start while one is in the tree;
#   - a mutant whose anchor is not found exactly once, or that does not compile, is NO
#     EVIDENCE: said so, counted, and the script exits 1 at the end;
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
FILES=(rust/model/src/saves.rs rust/model/src/lib.rs)
NOEVIDENCE=0
[ -x "$BOUNDED" ] || { echo "REFUSED: no bounded.sh at \$BOUNDED ($BOUNDED): every cargo call of this script runs under a ceiling" >&2; exit 2; }
[ -d /run/user/$(id -u) ] || { echo "REFUSED: no user manager: bounded.sh would run the tests UNBOUNDED" >&2; exit 2; }
cd $CHECKOUT || exit 1
for f in "${FILES[@]}"; do
  if [ -n "$(git status --porcelain -- "$f")" ]; then
    echo "REFUSED: $f is not clean in git: a mutation is made on a committed file alone (commit it first)" >&2
    exit 2
  fi
done
if git grep -n "MUTATION" -- rust/model/src >/dev/null 2>&1; then
  echo "REFUSED: a mutation is already in the tree:" >&2
  git grep -n "MUTATION" -- rust/model/src >&2
  exit 2
fi
UNBUILT=$(mktemp -t specte-model-unbuilt.XXXXXX)
restore() { git checkout -- "${FILES[@]}"; rm -f "$UNBUILT"; }
trap 'restore' EXIT INT TERM HUP
echo "commit $(git rev-parse HEAD)"
for f in "${FILES[@]}"; do echo "$f sha256 $(sha256sum "$f" | cut -c1-64)"; done
# mutate <file in rust/model/src> <name> <old> <new>. A mutation whose anchor is not found
# exactly once is NO EVIDENCE, said so and counted: a script that passes over it in silence
# is how MU6 and MU7 of the first run of this script judged nothing (2026-12-10).
mutate() {  # file name old new
  local NAME=$2
  restore
  if ! python3 - "$CHECKOUT/rust/model/src/$1" "$3" "$4" <<'PY'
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
    echo "  THE ANCHOR IS NOT FOUND IN $1: NO EVIDENCE"
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  echo "=== $NAME (in rust/model/src/$1)"
  if ! (cd rust && "$BOUNDED" env BOUNDED_MEM=6G cargo test -q --no-run -p specte-model > /dev/null 2> "$UNBUILT"); then
    echo "  THE MUTATION DOES NOT COMPILE: NO EVIDENCE"; head -5 "$UNBUILT" | cut -c1-150
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  # the tests that fail, by name, with the first line of what they say; then the count
  (cd rust && BOUNDED_MEM=6G "$BOUNDED" cargo test --no-fail-fast -p specte-model 2>&1 | awk '
    /^test .* \.\.\. FAILED$/ { print; next }
    /^---- .* stdout ----$/ { name = $2; next }
    /^thread .* panicked at/ { if ((getline message) > 0) print "    " name ": " message; next }
    /^test result:/ { print }' | grep -v "test result: ok" | cut -c1-170)
  # a mutant that makes a test grow dies at the ceiling alone: the kernel says so
  echo "  killed by a memory ceiling during this mutant: $(journalctl -k --since "-3min" --no-pager 2>/dev/null | grep -c 'out of memory')"
}
mutate saves.rs "MU1: the write put out (its call commented)" 'self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' '// MUTATION: the write is not called'
mutate saves.rs "MU2: the name of the mnemonic of BIP-85 says words for mnemonic" '"bip85-{}-mnemonic-{}-{}.txt",' '"bip85-{}-words-{}-{}.txt", // MUTATION'
mutate saves.rs "MU3: a newline after the content" 'self.storage.write(&name, content.as_bytes())' 'self.storage.write(&name, format!("{content}\\n").as_bytes()) /* MUTATION */'
mutate saves.rs "MU4: no question before a file that is there" 'if save.prompt().is_some() {' 'if false && save.prompt().is_some() { // MUTATION'
mutate lib.rs "MU6: the alert of an error cannot be left (its OK refused)" 'if self.state == "dyn.error" {' 'if false && self.state == "dyn.error" { // MUTATION'
mutate lib.rs "MU7: the card answers file_exists for a row that saves nothing (the keystore of the flash)" 'if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {' 'if let Some(save) = Some(Save::WalletDescriptor) { // MUTATION'
mutate saves.rs "MU8: the loop of a range has no end of its own (the bound of the files of one save put out)" 'if which >= FILES_OF_ONE_SAVE {' 'if false && which >= FILES_OF_ONE_SAVE { // MUTATION'
mutate saves.rs "MU5: the failure of the card shown as success (the error swallowed)" 'self.storage.write(&name, content.as_bytes()).map_err(|failed| Self::card_failed(save, &failed))?;' 'let _ = self.storage.write(&name, content.as_bytes()); // MUTATION'
restore
trap - EXIT INT TERM HUP
echo "=== restored: $(git status --porcelain -- "${FILES[@]}" | wc -l) changes in ${FILES[*]}, $(git grep -c MUTATION -- rust/model/src | wc -l) files with a mutation"
echo "=== mutants without evidence: $NOEVIDENCE of 8"
[ "$NOEVIDENCE" = 0 ]
