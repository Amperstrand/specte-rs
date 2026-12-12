#!/bin/bash
# Mutations of the card of the host (rust/board/card/src/fat.rs), one at a time: for each,
# what the tests of the crate say, what the tests of the tools say on the loopback built
# with the mutant, what the journey of the card says, and what the five stories that save
# say on that loopback. The guards of mutate_model.sh (read there why): a committed and clean
# file alone, put back from git at a signal and at the end, the word MUTATION on every
# mutated line, no evidence said so, every cargo call under a memory ceiling. The loopback
# of the build directory is removed at a signal and made again from the restored file at
# the end: the last one built is the right one, and after a run cut short there is none.
#
#     docs/research/experiments/2026-12-10-storage/mutate_device.sh [<checkout>]
#
# A copy of that script for the note of 2026-12-12 (card-for-the-board): the card's error is
# no longer one of `std::io`, so the anchor of MD6 is the line as `fat.rs` has it since. The
# header aside, the two lines of MD6 and the line of SPEC are all that differ (`diff` says
# so): the board of `main` is a port of fa39eb7 of the legacy, and with the spec of the
# original nothing runs. ceiling.sh beside it is the same file.
#
# Needs SPECTER_LEGACY_ROOT (legacy_root.sh), mkfs.vfat, the mtools and fsck.fat. KEEP is
# where the binaries of the mutants and what was run against them are kept.
set -u
CHECKOUT=$(readlink -f "${1:-.}")
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
KEEP=${KEEP:-$HOME/specte-virt/lanes/storage-scratch/device-mutants}
PORT=${MUTANTS_PORT:-7106}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}
FILE=rust/board/card/src/fat.rs
NOEVIDENCE=0
ceiling_needed
[ -n "${SPECTER_LEGACY_ROOT:-}" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT is not set (legacy_root.sh makes a root)" >&2; exit 2; }
command -v ss > /dev/null || { echo "REFUSED: ss is needed to end the console of the five stories by its port" >&2; exit 2; }
cd $CHECKOUT || exit 1
[ -z "$(git status --porcelain -- "$FILE")" ] || { echo "REFUSED: $FILE is not clean in git (commit it first)" >&2; exit 2; }
if git grep -n "MUTATION" -- rust/board/card/src >/dev/null 2>&1; then
  echo "REFUSED: a mutation is already in the tree:" >&2
  git grep -n "MUTATION" -- rust/board/card/src >&2
  exit 2
fi
PY=$CHECKOUT/.venv/bin/python
LB=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
SPEC=fa39eb7f9787c59a2a7f47e7970b2f281be606cd
mkdir -p "$KEEP"
LOOPBACK_OF_RUN=$KEEP/
# The console on a port is the process that listens on 127.0.0.1 and that port. It is not
# the job the script started (`under` runs it in a subshell), so it is found by its port,
# and it is ended only if its command line is the console of this run: the port is looked
# at before the run begins, but it is not taken.
listener_of() {
  ss -ltnp 2>/dev/null | awk -v port="$1" '$4 == "127.0.0.1:" port' | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' | head -1
}
stop_port() {
  local pid
  pid=$(listener_of "$1")
  [ -n "$pid" ] || return 0
  case "$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" in
    *loopback_console.py*"$LOOPBACK_OF_RUN"*) ;;
    *) echo "  the process on the port $1 (pid $pid) is not a console of this run: left alone" >&2; return 1;;
  esac
  kill "$pid" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 0.2
  done
  kill -9 "$pid" 2>/dev/null
}
port_taken() { ss -ltn 2>/dev/null | awk '{ print $4 }' | grep -q -E "[:.]$1\$"; }
[ "$(port_taken "$PORT"; echo $?)" = 1 ] || { echo "REFUSED: port $PORT is taken on this host (MUTANTS_PORT= chooses another)"; exit 2; }
UNBUILT=$(mktemp -t specte-card-unbuilt.XXXXXX)
restore() {
  git checkout -- "$FILE" || { echo "THE SOURCE COULD NOT BE PUT BACK: git checkout failed on $FILE" >&2; return 1; }
  rm -f "$UNBUILT"
}
# at a signal: the file is put back, the loopback that may hold a mutant goes, and the run ends
trap 'restore; rm -f "$LB"; exit 130' INT TERM HUP
trap restore EXIT
echo "commit $(git rev-parse HEAD), fat.rs sha256 $(sha256sum "$FILE" | cut -c1-64)"
# the tests of the crate: the lines that say how it went
said() { awk '/^test .* \.\.\. FAILED$/ { print; next } /^---- .* stdout ----$/ { name = $2; next } /^thread .* panicked at/ { if ((getline message) > 0) print "    " name ": " message; next } /^test result:/ { print }' | cut -c1-170; }
# judge <slug>: the loopback built from what is in the tree, kept apart, and the four judges
judge() {
  local SLUG=$1 OUT=$KEEP/$1 RC
  rm -rf "$OUT"; mkdir -p "$OUT"
  if ! (cd rust/board && under 6G cargo build -q -p specte-device --example loopback --target x86_64-unknown-linux-gnu > "$OUT/build.log" 2>&1); then
    echo "  THE LOOPBACK DOES NOT BUILD: NO EVIDENCE"; head -5 "$OUT/build.log" | cut -c1-150
    NOEVIDENCE=$((NOEVIDENCE + 1))
    return
  fi
  # the binary of the build directory may hold a mutant: it is kept apart here, and the
  # one of the build directory is made again from the restored file at the end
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
  # the five stories of the suites that save, on the mutant's loopback: they judge screens
  mkdir -p "$OUT/stories/images"
  "$PY" rust/board/tools/sdcard.py make "$OUT/stories/seed.img" --size 8 > /dev/null || { echo "  THE SEED IMAGE IS NOT MADE: NO EVIDENCE FOR THE FIVE STORIES"; return; }
  under 6G "$PY" rust/board/tools/loopback_console.py --loopback "$OUT/loopback" --real --sd "$OUT/stories/seed.img" --sd-keep "$OUT/stories/images" --port "$PORT" --quiet > "$OUT/stories/console.out" 2>&1 &
  sleep 2
  (cd "$CHECKOUT" && under 6G "$PY" tools/run_stories.py --target serial --console "socket://127.0.0.1:$PORT" --spec $SPEC --wipe --suite recorded crawl.013 crawl.019 crawl.020 --out "$OUT/stories/out" > "$OUT/stories/recorded.log" 2>&1)
  (cd "$CHECKOUT" && under 6G "$PY" tools/run_stories.py --target serial --console "socket://127.0.0.1:$PORT" --spec $SPEC --wipe --suite edges edge.007 edge.036 --out "$OUT/stories/out" > "$OUT/stories/edges.log" 2>&1)
  stop_port "$PORT" || echo "  REFUSED: the console of the five stories could not be ended" >&2
  { for image in "$OUT"/stories/images/*.img; do echo "== $(basename "$image")"; mdir -i "$image" ::/ | sed -n '/Directory for/,$p'; done; } > "$OUT/stories/cards.log" 2>&1
  echo "  five stories: $(grep -c ' PASS ' "$OUT/stories/recorded.log" "$OUT/stories/edges.log" | awk -F: '{ s += $2 } END { print s }') of 5 pass; files in their cards: $(grep -c ' bytes$' "$OUT/stories/cards.log")"
}
mutate() {  # slug name old new
  local SLUG=$1 NAME=$2
  restore || { echo "REFUSED: $FILE could not be put back before the mutant $SLUG: nothing more runs" >&2; exit 1; }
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
mutate MD6 "MD6: a directory without a free entry is not a card without room (the error of fatfs as it is)" \
  '    if matches!(error, fatfs::Error::WriteZero) {' \
  '    if false && matches!(error, fatfs::Error::WriteZero) { // MUTATION'
restore || { echo "REFUSED: $FILE could not be put back: it is NOT as committed" >&2; exit 1; }
trap - EXIT INT TERM HUP
echo "=== restored (the sources as committed, the loopback made again from them)"
judge restored
LEFT=$(git status --porcelain -- "$FILE" | wc -l)
MARKED=$(git grep -c MUTATION -- rust/board/card/src | wc -l)
[ -z "$(listener_of "$PORT")" ] || { echo "REFUSED: a console is still on the port $PORT"; LEFT=$((LEFT + 1000)); }
echo "=== $LEFT changes in $FILE, $MARKED files with a mutation"
echo "=== mutants without evidence: $NOEVIDENCE of 6 (the restored run among them if it gave none)"
[ "$NOEVIDENCE" = 0 ] && [ "$LEFT" = 0 ] && [ "$MARKED" = 0 ] && ceiling_kept
