#!/usr/bin/env bash
# Determinism soak for specte-rs: the gate once on the audit worktree, then the two
# suites on every executor in rounds until a deadline. Scratch only; writes nothing
# inside the worktree except what tools/gate.sh itself writes under build/.
#   soak.sh "<date until which a new run may start>"
set -u
W=/root/src/worktrees/specte-rs-audit-soak
S=/tmp/opencode/audit-soak
export CARGO_TARGET_DIR=/root/.cargo-target-specte-audit
cd "$W" || exit 2
DEADLINE=$(date -d "$1" +%s)
HEAVY=$(command -v heavy || true)

run() { # suite executor
  local suite=$1 ex=$2 d=$S/runs/$1/$2/$round t0 rc
  mkdir -p "$d"; t0=$(date +%s)
  case "$ex" in
    spec)
      timeout 1500 nice -n 15 .venv/bin/robot --pythonpath python --log NONE --report NONE \
        --outputdir "$d" "tests/robot/$suite" ;;
    rust_sim)
      timeout 1500 nice -n 15 tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE \
        --outputdir "$d" --variable SPECTER_TARGET:rust_sim "tests/robot/$suite" ;;
    legacy_sim)
      timeout 2800 nice -n 15 env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
        .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir "$d" \
        --variable SPECTER_TARGET:legacy_sim "tests/robot/$suite" ;;
    legacy_sim_frozen)
      MICROPYPATH=: timeout 2800 nice -n 15 env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
        .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir "$d" \
        --variable SPECTER_TARGET:legacy_sim "tests/robot/$suite" ;;
  esac > "$d/robot.out" 2>&1
  rc=$?
  echo "$suite $ex round=$round rc=$rc secs=$(( $(date +%s) - t0 )) $(grep -E 'tests?, [0-9]+ passed' "$d/robot.out" | tail -n 1 | cut -c1-90)"
}

{
  echo "soak start $(date -u +%FT%TZ) worktree $(git rev-parse --short HEAD) deadline $(date -u -d @"$DEADLINE" +%FT%TZ)"
  if [ -n "$HEAVY" ]; then (cd rust && nice -n 5 "$HEAVY" cargo build -q -p specte-sim); echo "warm build rc=$?"; fi
  tools/gate.sh > "$S/gate.out" 2>&1; echo "gate rc=$? at $(date -u +%FT%TZ)"
  .venv/bin/python tools/status.py > "$S/status-after-gate.txt" 2>&1; echo "status rc=$?"
  round=0
  while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    round=$((round + 1))
    for v in generated:spec generated:rust_sim generated:legacy_sim generated:legacy_sim_frozen \
             nightly:spec nightly:rust_sim nightly:legacy_sim nightly:legacy_sim_frozen; do
      [ "$(date +%s)" -ge "$DEADLINE" ] && break
      run "${v%%:*}" "${v##*:}"
    done
    echo "round $round done at $(date -u +%FT%TZ)"
  done
  echo "soak end $(date -u +%FT%TZ) rounds=$round"
} >> "$S/soak.log" 2>&1
