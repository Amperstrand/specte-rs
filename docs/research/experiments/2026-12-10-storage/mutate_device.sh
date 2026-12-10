#!/bin/bash
# Mutations of the card of the host (rust/board/card/src/fat.rs), one at a time: for each,
# what the tests of the crate say, what the tests of the tools say on the loopback built
# with the mutant, and what the journey of the card says. The guards of mutate_model.sh
# (read there why): a committed and clean file alone, put back from git at a signal and at
# the end, the word MUTATION on every mutated line, no evidence said so, every cargo call
# under a memory ceiling. The loopback of the build directory is made again from the
# restored file at the end: the last one built is the right one.
#
#     docs/research/experiments/2026-12-10-storage/mutate_device.sh [<checkout>]
#
# Needs SPECTER_LEGACY_ROOT (legacy_root.sh), mkfs.vfat, the mtools and fsck.fat. KEEP is
# where the binaries of the mutants and the journeys are kept.
set -u
CHECKOUT=$(readlink -f "${1:-.}")
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
KEEP=${KEEP:-$HOME/specte-virt/lanes/storage-scratch/device-mutants}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}
FILE=rust/board/card/src/fat.rs
NOEVIDENCE=0
ceiling_needed
[ -n "${SPECTER_LEGACY_ROOT:-}" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT is not set (legacy_root.sh makes a root)" >&2; exit 2; }
cd $CHECKOUT || exit 1
[ -z "$(git status --porcelain -- "$FILE")" ] || { echo "REFUSED: $FILE is not clean in git (commit it first)" >&2; exit 2; }
if git grep -n "MUTATION" -- rust/board/card/src >/dev/null 2>&1; then
  echo "REFUSED: a mutation is already in the tree:" >&2
  git grep -n "MUTATION" -- rust/board/card/src >&2
  exit 2
fi
PY=$CHECKOUT/.venv/bin/python
LB=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
mkdir -p "$KEEP"
UNBUILT=$(mktemp -t specte-card-unbuilt.XXXXXX)
restore() { git checkout -- "$FILE" || echo "THE SOURCE COULD NOT BE PUT BACK: git checkout failed on $FILE" >&2; rm -f "$UNBUILT"; }
trap 'restore; exit 130' INT TERM HUP
trap restore EXIT
# the tests of the crate: the lines that say how it went
said() { awk '/^test .* \.\.\. FAILED$/ { print; next } /^---- .* stdout ----$/ { name = $2; next } /^thread .* panicked at/ { if ((getline message) > 0) print "    " name ": " message; next } /^test result:/ { print }' | cut -c1-170; }
# judge <slug>: the loopback built from what is in the tree, kept apart, and the three judges
judge() {
  local SLUG=$1 OUT=$KEEP/$1
  rm -rf "$OUT"; mkdir -p "$OUT"
  if ! (cd rust/board && under 6G cargo build -q -p specte-device --example loopback --target x86_64-unknown-linux-gnu > "$OUT/build.log" 2>&1); then
    echo "  THE LOOPBACK DOES NOT BUILD: NO EVIDENCE"; head -5 "$OUT/build.log" | cut -c1-150
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  cp "$LB" "$OUT/loopback"
  echo "  card crate:   $(cd rust/board && under 6G cargo host-test -p specte-card 2>&1 | said | grep "test result" | awk '{ p += $4; f += $6 } END { print p " passed, " f " failed" }')"
  echo "  test_sdcard:  $(cd "$CHECKOUT" && under 6G env SPECTER_LOOPBACK="$OUT/loopback" "$PY" -m unittest discover -s rust/board/tools -p 'test_sdcard.py' 2> "$OUT/test_sdcard.log" | tail -0; grep -E "^(OK|FAILED)" "$OUT/test_sdcard.log" | tail -1 | tr -d '\n') ($(grep -E "^Ran " "$OUT/test_sdcard.log"))"
  grep -E "^(ERROR|FAIL): " "$OUT/test_sdcard.log" | cut -c1-170
  (cd "$CHECKOUT" && under 6G env SPECTER_LOOPBACK="$OUT/loopback" "$PY" rust/board/tools/journey.py --loopback --real --card --no-core --out "$OUT/journey" > "$OUT/journey.log" 2>&1)
  echo "  journey card: $(grep -E "^- card: " "$OUT/journey.log" | cut -c1-120)"
  echo "  journey, checks of the card that fail: $("$PY" -c '
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception as error:
    print("journey.json not read:", error); sys.exit(0)
card = [j for j in d.get("journeys", []) + d.get("probes", []) if j.get("name") == "card"]
if not card:
    print("no journey of the card"); sys.exit(0)
failed = ", ".join(k for k, v in card[0].get("checks", {}).items() if not v)
# a journey that stopped on an exception has no checks: its error says where it stopped
print((failed or (card[0].get("error") or "").splitlines()[0].split(" on /")[0]) if (failed or card[0].get("error")) else "none")' "$OUT/journey/journey.json" 2>&1)"
}
mutate() {  # slug name old new
  local SLUG=$1 NAME=$2
  restore
  if ! python3 - "$CHECKOUT/$FILE" "$3" "$4" <<'PY'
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
  judge "$SLUG"
}
echo "commit $(git rev-parse HEAD), fat.rs sha256 $(sha256sum "$FILE" | cut -c1-64)"
mutate MD1 "MD1: the write put out (its call answered with success and nothing written)" \
  '        self.mounted(|fs| Self::save(fs, name, data))' \
  '        let _ = (name, data); // MUTATION: the write is not called\n        Ok(())'
mutate MD2 "MD2: the file stays under its temporary name (no rename)" \
  '        root.rename(&temp, &root, name)' \
  '        let _ = (temp, &root, name); // MUTATION: no rename\n        Ok(())'
mutate MD3 "MD3: a newline after the bytes" \
  '        let written = file.write_all(data).and_then(|()| file.flush());' \
  '        let written = file.write_all(data).and_then(|()| file.write_all(b"\\n")).and_then(|()| file.flush()); // MUTATION'
mutate MD5 "MD5: the card says a file is not there (exists answers false: no question before a file that is)" \
  '        Ok(_) => Ok(true),' \
  '        Ok(_) => Ok(false), // MUTATION'
mutate MD4 "MD4: no room is not said before anything is written" \
  '        if stats.free_clusters() < needed {' \
  '        if false && stats.free_clusters() < needed { // MUTATION'
restore
trap - EXIT INT TERM HUP
echo "=== restored (the sources as committed, the loopback made again from them)"
judge restored
LEFT=$(git status --porcelain -- "$FILE" | wc -l)
MARKED=$(git grep -c MUTATION -- rust/board/card/src | wc -l)
echo "=== $LEFT changes in $FILE, $MARKED files with a mutation"
echo "=== mutants without evidence: $NOEVIDENCE of 5 (the restored run among them if it gave none)"
[ "$NOEVIDENCE" = 0 ] && [ "$LEFT" = 0 ] && [ "$MARKED" = 0 ] && ceiling_kept
