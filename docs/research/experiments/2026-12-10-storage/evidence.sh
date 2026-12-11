#!/bin/bash
# evidence.sh: the runs of the lane on the tree it is run on, each under a memory ceiling,
# and what they say, kept under the directory of this note.
#
#     docs/research/experiments/2026-12-10-storage/evidence.sh [<label>] [<base commit for A>]
#
#   1. the four story suites on the loopback with the real wallet and a card (run_suites.sh),
#      then what every card holds, read by the DOS tools (verify_run.py)      -> suite/
#   2. the journeys on the loopback, the one of the card included            -> journey/
#   3. A/B/A on the five stories that save (run_aba.sh)                      -> aba/
#   4. every check (checks.sh)                                              -> host-checks.txt
#   5. the mutants: of the model, of the BIP-85 and of the card              -> mutation-*.txt
#
# The suites come first and the mutants last: a script of mutants builds loopbacks with a
# mutant in them and makes the right one again at its end. What the runs leave beside the
# logs (the cards, the screens, the binaries) stays under $WORK and is never committed.
# Needs SPECTER_LEGACY_ROOT (legacy_root.sh), mkfs.vfat, the mtools and fsck.fat.
# A tree that is not committed is refused: a run says of which commit it is.
# Every build and every run is under a memory ceiling (ceiling.sh). A step that could not
# run, or that ran without its ceiling, ends the script with its exit code before what is
# kept here is touched; the exit code of the script is not 0 if a step failed, if a console
# is left on a port, or if rust/, spec/ or tools/ are not as committed at the end.
# On a host that has `heavy` (AGENTS.md), run this script through it.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
WORK=${WORK:-$HOME/specte-virt/lanes/storage-scratch/evidence}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}
LABEL=${1:-run}
BASE=${2:-2a6c24c}
SUITES=${SUITES:-recorded edges wallet_types ways_back}
ROOT=$(cd "$HERE/../../../.." && pwd)
PY=$ROOT/.venv/bin/python
LOG=$HERE/run-$LABEL.log
ceiling_needed
[ -n "${SPECTER_LEGACY_ROOT:-}" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT is not set (legacy_root.sh makes a root)" >&2; exit 2; }
cd "$ROOT" || exit 1
[ -z "$(git status --porcelain)" ] || { echo "REFUSED: the tree has paths not committed:" >&2; git status --porcelain >&2; exit 2; }
# the log of this run alone: what a run before kept in it goes. After the check of the tree:
# an emptied log would be a path not committed.
: > "$LOG"
FAILED=""
say() { echo "== $*" | tee -a "$LOG"; }
# could_not <exit> <step>: a step that did not run, or not under a ceiling, ends the script
could_not() {
  say "step $2 ended with $1 before it could say anything (2: refused, 97: without a ceiling): what is kept here is as it was"
  exit "$1"
}

say "evidence of $(git rev-parse --short HEAD), label $LABEL: started $(date -u +%FT%TZ)"

say "1. the story suites with the real wallet and a card"
under 6G "$HERE/run_suites.sh" "$ROOT" "$WORK/suite" "$LABEL" $SUITES 2>&1 | tee -a "$LOG"
RC=${PIPESTATUS[0]}
ceiling_kept || RC=97
[ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" "1"
[ "$RC" = 0 ] || FAILED="$FAILED suites($RC)"
# only now is what was kept before replaced
rm -rf "$HERE/suite"
mkdir -p "$HERE/suite"
: > "$HERE/suite/verify.txt"
for SUITE in $SUITES; do
  cp "$WORK/suite/$SUITE/run.log" "$HERE/suite/$SUITE.log"
  under 6G "$PY" "$HERE/verify_run.py" --keep "$WORK/suite/$SUITE" --suite "$SUITE" --out "$WORK/$SUITE-cards.json" --listing "$WORK/$SUITE-cards.txt" 2>&1 | tee -a "$HERE/suite/verify.txt"
  RC=${PIPESTATUS[0]}
  [ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" "1 (verify_run.py, $SUITE)"
  echo "verify $SUITE exit $RC" | tee -a "$HERE/suite/verify.txt"
  cp "$WORK/$SUITE-cards.json" "$HERE/suite/$SUITE-cards.json"
  cp "$WORK/$SUITE-cards.txt" "$HERE/suite/$SUITE-cards.txt"
  [ "$RC" = 0 ] || FAILED="$FAILED cards-of-$SUITE($RC)"
done
cp "$WORK/suite/loopback-$LABEL.sha256" "$HERE/suite/loopback.sha256"

say "2. the journeys, the one of the card included"
rm -rf "$WORK/journey"
under 6G env SPECTER_LOOPBACK="$WORK/suite/loopback-$LABEL" "$PY" rust/board/tools/journey.py --loopback --real --card --no-core --out "$WORK/journey" > "$WORK/journey.log" 2>&1
RC=$?
[ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" 2
grep -v "^<= " "$WORK/journey.log" | grep -v "DeprecationWarning\|^  lit = " > "$WORK/journey-run.log"
rm -rf "$HERE/journey"
mkdir -p "$HERE/journey"
cp "$WORK/journey/journey.json" "$HERE/journey/" 2>/dev/null
cp "$WORK/journey/card"/* "$HERE/journey/" 2>/dev/null
cp "$WORK/journey-run.log" "$HERE/journey-run.log"
say "journeys exit $RC: $(grep -c "^- .*: PASS" "$HERE/journey-run.log") pass, $(grep -c "^- .*: FAIL" "$HERE/journey-run.log") fail"
[ "$RC" = 0 ] || FAILED="$FAILED journeys($RC)"

say "3. A/B/A on the five stories that save (A: the base $BASE, its loopback made to say a card is there)"
under 6G "$HERE/run_aba.sh" "$ROOT" "$WORK/aba" "$BASE" "$LABEL" > "$WORK/aba-run.log" 2>&1
RC=$?
[ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" 3
cp "$WORK/aba-run.log" "$HERE/aba-run.log"
grep -E "^(A1|B|A2)-|^[0-9a-f]{64} " "$HERE/aba-run.log" | tee -a "$LOG"
rm -rf "$HERE/aba"
mkdir -p "$HERE/aba"
for SIDE in A1-main B-head A2-main; do
  mkdir -p "$HERE/aba/$SIDE"
  cp "$WORK/aba/$SIDE-$LABEL"/*.log "$HERE/aba/$SIDE/" 2>/dev/null
done
[ "$RC" = 0 ] || FAILED="$FAILED aba($RC)"

say "4. every check"
under 6G "$HERE/checks.sh" > "$WORK/host-checks.txt" 2>&1
RC=$?
[ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" 4
cp "$WORK/host-checks.txt" "$HERE/host-checks.txt"
say "checks exit $RC: $(tail -1 "$HERE/host-checks.txt")"
[ "$RC" = 0 ] || FAILED="$FAILED checks($RC)"

say "5. the mutants"
for WHICH in model bip85 device; do
  under 6G "$HERE/mutate_$WHICH.sh" > "$WORK/mutation-$WHICH.txt" 2>&1
  RC=$?
  [ "$RC" != 97 ] && [ "$RC" != 2 ] || could_not "$RC" "5 (mutate_$WHICH.sh)"
  cp "$WORK/mutation-$WHICH.txt" "$HERE/mutation-$WHICH.txt"
  say "mutate_$WHICH exit $RC: $(tail -1 "$HERE/mutation-$WHICH.txt")"
  [ "$RC" = 0 ] || FAILED="$FAILED mutants-of-$WHICH($RC)"
done

say "ended $(date -u +%FT%TZ)"
PORTS=""
for port in 7101 7102 7103 7104 7105 7106; do
  ss -ltn 2>/dev/null | awk '{ print $4 }' | grep -q -E "[:.]$port\$" && PORTS="$PORTS $port"
done
LEFT_SOURCES=$(git status --porcelain -- rust spec tools | wc -l)
# alone, kept first: in a pipeline the other commands of it would carry the mark of the run
LEFT=$(left_running)
say "left running by this run: ${LEFT//$'\n'/ ;}; a console left on a port:${PORTS:- none}; paths not as committed under rust, spec, tools: $LEFT_SOURCES"
ceiling_kept || FAILED="$FAILED ceiling"
[ -z "$PORTS" ] || FAILED="$FAILED ports($PORTS)"
[ "$LEFT_SOURCES" = 0 ] || FAILED="$FAILED sources-left-modified"
if [ -n "$FAILED" ]; then
  say "FAILED:${FAILED}"
  exit 1
fi
say "every step ended well"
