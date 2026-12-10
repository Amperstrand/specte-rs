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
# A tree that is not committed is refused: a run says of which commit it is. Every build and
# every run is under a memory ceiling (ceiling.sh): without one the script refuses.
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
ROOT=$(cd "$HERE/../../../.." && pwd)
PY=$ROOT/.venv/bin/python
SUITES=${SUITES:-recorded edges wallet_types ways_back}
ceiling_needed
[ -n "${SPECTER_LEGACY_ROOT:-}" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT is not set (legacy_root.sh makes a root)" >&2; exit 2; }
cd "$ROOT" || exit 1
[ -z "$(git status --porcelain)" ] || { echo "REFUSED: the tree has paths not committed:" >&2; git status --porcelain >&2; exit 2; }
echo "== evidence of $(git rev-parse --short HEAD), label $LABEL, $(date -u +%FT%TZ): started" | tee "$HERE/run-$LABEL.log"
step() { echo "== $* ($(date -u +%FT%TZ))" | tee -a "$HERE/run-$LABEL.log"; }

step "1. the story suites with the real wallet and a card"
under 6G "$HERE/run_suites.sh" "$ROOT" "$WORK/suite" "$LABEL" $SUITES 2>&1 | tee -a "$HERE/run-$LABEL.log"
# what was kept before goes: a run keeps all that it says
rm -rf "$HERE/suite"
mkdir -p "$HERE/suite"
: > "$HERE/suite/verify.txt"
for SUITE in $SUITES; do
  cp "$WORK/suite/$SUITE/run.log" "$HERE/suite/$SUITE.log"
  under 6G "$PY" "$HERE/verify_run.py" --keep "$WORK/suite/$SUITE" --suite "$SUITE" --out "$HERE/suite/$SUITE-cards.json" --listing "$HERE/suite/$SUITE-cards.txt" 2>&1 | tee -a "$HERE/suite/verify.txt"
  echo "verify $SUITE exit ${PIPESTATUS[0]}" | tee -a "$HERE/suite/verify.txt"
done
cp "$WORK/suite/loopback-$LABEL.sha256" "$HERE/suite/loopback.sha256"

step "2. the journeys, the one of the card included"
under 6G env SPECTER_LOOPBACK="$WORK/suite/loopback-$LABEL" "$PY" rust/board/tools/journey.py --loopback --real --card --no-core --out "$WORK/journey" > "$WORK/journey.log" 2>&1
rc=$?
grep -v "^<= " "$WORK/journey.log" > "$HERE/journey-run.log"
rm -rf "$HERE/journey"; mkdir -p "$HERE/journey"
cp "$WORK/journey/journey.json" "$HERE/journey/" 2>/dev/null
cp "$WORK/journey/card"/* "$HERE/journey/" 2>/dev/null
echo "journeys exit $rc: $(grep -c "^- .*: PASS" "$HERE/journey-run.log") pass, $(grep -c "^- .*: FAIL" "$HERE/journey-run.log") fail; $(grep -E "^(PASS|FAIL): " "$HERE/journey-run.log" | tail -1 | cut -c1-60)" | tee -a "$HERE/run-$LABEL.log"

step "3. A/B/A on the five stories that save (A: the base $BASE with its loopback made to say a card is there)"
under 6G "$HERE/run_aba.sh" "$ROOT" "$WORK/aba" "$BASE" "$LABEL" > "$HERE/aba-run.log" 2>&1
rm -rf "$HERE/aba"; mkdir -p "$HERE/aba"
for SIDE in A1-main B-head A2-main; do mkdir -p "$HERE/aba/$SIDE"; cp "$WORK/aba/$SIDE-$LABEL"/*.log "$HERE/aba/$SIDE/" 2>/dev/null; done
cat "$HERE/aba-run.log" | tee -a "$HERE/run-$LABEL.log"

step "4. every check"
under 6G "$HERE/checks.sh" > "$HERE/host-checks.txt" 2>&1
echo "checks exit $? : $(tail -1 "$HERE/host-checks.txt")" | tee -a "$HERE/run-$LABEL.log"

step "5. the mutants"
for WHICH in model bip85 device; do
  under 6G "$HERE/mutate_$WHICH.sh" > "$HERE/mutation-$WHICH.txt" 2>&1
  echo "mutate_$WHICH exit $? : $(tail -1 "$HERE/mutation-$WHICH.txt")" | tee -a "$HERE/run-$LABEL.log"
done

step "ended: nothing left running of the lane"
if ! ceiling_kept; then
  echo "== NO EVIDENCE: a command of this run had no ceiling" | tee -a "$HERE/run-$LABEL.log"
  exit 97
fi
# the processes of this lane alone (the pattern names the venv of this checkout and the
# scratch of the lane: the queues of the host run consoles of their own)
PORTS=""
for port in 7101 7102 7103 7104 7105; do
  ss -ltn 2>/dev/null | awk '{ print $4 }' | grep -q -E "[:.]$port\$" && PORTS="$PORTS $port"
done
echo "loopback(s) of the lane: $(pgrep -f "[s]torage-scratch/evidence/.*loopback|[t]arget/storage/.*loopback" | wc -l), consoles of the lane: $(pgrep -f "[s]pecte-rs-storage/.venv/bin/python rust/board/tools/loopback_console.py" | wc -l), a console left on a port:${PORTS:- none}" | tee -a "$HERE/run-$LABEL.log"
[ -z "$PORTS" ]
