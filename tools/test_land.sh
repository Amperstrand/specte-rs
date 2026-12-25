#!/usr/bin/env bash
# Offline unit tests for tools/land.sh using a fake gh, fake heavy, a git that records what the tool asks
# of it, and a temporary local git repo.
# Never touches real GitHub or the real repository worktree.
set -uo pipefail

REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
LAND="$REPO_ROOT/tools/land.sh"
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
elif [ -x "/root/src/worktrees/specte-rs-owner/.venv/bin/python" ]; then
  PY="/root/src/worktrees/specte-rs-owner/.venv/bin/python"
else
  PY="python3"
fi

TMP=$(mktemp -d "${TMPDIR:-/tmp}/test-land.XXXXXX")
trap 'rm -rf "$TMP"' EXIT

cases=0
bad=0

pass_case() { cases=$((cases + 1)); echo "ok   $1"; }
fail_case() { cases=$((cases + 1)); bad=$((bad + 1)); echo "FAIL $1: $2"; }

assert_eq() {
  local name="$1" got="$2" want="$3"
  if [ "$got" = "$want" ]; then
    pass_case "$name"
  else
    fail_case "$name" "got '$got', want '$want'"
  fi
}

assert_contains() {
  local name="$1" haystack="$2" needle="$3"
  if printf '%s\n' "$haystack" | grep -qF -- "$needle"; then
    pass_case "$name"
  else
    fail_case "$name" "missing '$needle' in output: $(printf '%s' "$haystack" | tr '\n' ' ' | cut -c1-220)"
  fi
}

assert_not_contains() {
  local name="$1" haystack="$2" needle="$3"
  if printf '%s\n' "$haystack" | grep -qF -- "$needle"; then
    fail_case "$name" "unexpected '$needle' in output"
  else
    pass_case "$name"
  fi
}

git_local() {
  git -C "$1" -c user.name=tester -c user.email=t@example.invalid -c commit.gpgsign=false "${@:2}"
}

# Build a bare "origin" remote + local clone + gate worktree clone
BARE="$TMP/origin.git"
WORK="$TMP/work"
GATE_WT="$TMP/gate-wt"
mkdir -p "$BARE" "$TMP/bin" "$TMP/state" "$TMP/out"
git init -q --bare -b main "$BARE"
git clone -q "$BARE" "$WORK"
git_local "$WORK" config user.name tester
git_local "$WORK" config user.email t@example.invalid
git_local "$WORK" config commit.gpgsign false

mkdir -p "$WORK/tools"
cat > "$WORK/.gitignore" <<'EOF'
build/
EOF
cat > "$WORK/hello.txt" <<'EOF'
base line
EOF
cp "$REPO_ROOT/tools/manifest.py" "$WORK/tools/manifest.py"
cat > "$WORK/tools/regen.py" <<'EOF'
#!/usr/bin/env python3
import os, sys
if os.environ.get("STUB_REGEN_FAIL") == "1":
    print("regen: FAILED", file=sys.stderr)
    sys.exit(1)
if os.environ.get("STUB_REGEN_REFUSES_OLD_EVIDENCE") == "1" and any(
        os.path.exists("build/robot-%s/output.xml" % t) for t in ("spec", "rust", "legacy")):
    print("regen: FAILED (it read the evidence of an earlier run under build/)", file=sys.stderr)
    sys.exit(1)
print("regen: OK (stub)")
sys.exit(0)
EOF
cat > "$WORK/tools/gate.sh" <<'EOF'
#!/usr/bin/env bash
set -uo pipefail
mkdir -p build/robot-spec
if [ -n "${STUB_GATE_RECORD:-}" ]; then
  printf 'CARGO_TARGET_DIR=%s\nARGS=%s\n' "${CARGO_TARGET_DIR:-<unset>}" "$*" > "$STUB_GATE_RECORD"
fi
cat > build/robot-spec/output.xml <<'XML'
<robot generator="Robot 7.5.1"><suite name="Generated" id="s1"><status status="PASS" start="2026-12-12T16:00:02.000000" elapsed="1.0"></status><test id="t1" name="s1"><kw name="Start Device"><msg level="INFO">Starting device target=spec network=regtest</msg></kw><status status="PASS" start="2026-12-12T16:00:02.000000" elapsed="0.1"></status></test><test id="t2" name="s2"><kw name="Start Device"><msg level="INFO">Starting device target=spec network=regtest</msg></kw><status status="PASS" start="2026-12-12T16:00:02.000000" elapsed="0.1"></status></test></suite></robot>
XML
cat > build/gate-cargo-test.log <<'LOG'
test result: ok. 12 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.05s
LOG
cat > build/gate-board-host-test.log <<'LOG'
test result: ok. 14 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s
test result: ok. 210 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.20s
LOG
printf '\n' > build/gate-board-check.log

RESULT="${STUB_GATE_RESULT:-PASS}"
cat > build/gate.log <<LOG
gate run mode=$1 at=2026-12-12T16:00:00+00:00

== compiled spec is up to date
stories: 10
transitions: 10/10 fired
states: 5/5 seen

== Rust model replays the stories
test result: ok. 12 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.05s

== rust/board: the host tests of the board workspace (card, device, render)
test result: ok. 224 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.30s

== rust/board: the firmware checks for its target, the default image with the wallet

== Robot: target=spec
2 tests, 2 passed, 0 failed

== gate result: $RESULT
LOG
[ "$RESULT" = "PASS" ]
EOF
chmod +x "$WORK/tools/regen.py" "$WORK/tools/gate.sh"
git_local "$WORK" add -A
git_local "$WORK" commit -q -m "initial main"
git_local "$WORK" push -q -u origin main
MAIN_BASE=$(git_local "$WORK" rev-parse HEAD)

# Create feature branch for PR #42 (clean merge)
git_local "$WORK" checkout -q -b feat/clean "$MAIN_BASE"
echo "feature 42" > "$WORK/feature42.txt"
git_local "$WORK" add feature42.txt
git_local "$WORK" commit -q -m "add feature 42"
git_local "$WORK" push -q -u origin feat/clean
PR42_HEAD=$(git_local "$WORK" rev-parse HEAD)

# Create conflicting branch for PR #43
git_local "$WORK" checkout -q -b feat/conflict "$MAIN_BASE"
echo "conflict branch line" > "$WORK/hello.txt"
git_local "$WORK" add hello.txt
git_local "$WORK" commit -q -m "edit hello on conflict branch"
git_local "$WORK" push -q -u origin feat/conflict
PR43_HEAD=$(git_local "$WORK" rev-parse HEAD)

# Advance main so PR #43 conflicts with origin/main while PR #42 merges cleanly
git_local "$WORK" checkout -q main
echo "main advanced line" > "$WORK/hello.txt"
git_local "$WORK" add hello.txt
git_local "$WORK" commit -q -m "advance main hello.txt"
git_local "$WORK" push -q origin main
MAIN_HEAD=$(git_local "$WORK" rev-parse HEAD)

# Compute expected union tree for PR #42 on current main inside BARE so object exists in origin.git
git clone -q "$BARE" "$GATE_WT"
git_local "$GATE_WT" config user.name tester
git_local "$GATE_WT" config user.email t@example.invalid
git_local "$GATE_WT" config commit.gpgsign false
PR42_UNION_TREE=$(git -C "$BARE" merge-tree --write-tree "$MAIN_HEAD" "$PR42_HEAD")

# Fake heavy wrapper (records call without host flock)
FAKE_HEAVY="$TMP/bin/heavy"
cat > "$FAKE_HEAVY" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "${FAKE_HEAVY_LOG:-/dev/null}"
exec "$@"
EOF
chmod +x "$FAKE_HEAVY"

# Git wrapper (records each call of the tool, then runs the real git)
WRAP_GIT="$TMP/bin/git"
cat > "$WRAP_GIT" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "\${FAKE_GIT_LOG:-/dev/null}"
exec $(command -v git) "\$@"
EOF
chmod +x "$WRAP_GIT"

# Fake gh CLI driven by files in $TMP/state
FAKE_GH="$TMP/bin/gh"
cat > "$FAKE_GH" <<'EOF'
#!/usr/bin/env bash
set -u
STATE="${FAKE_GH_STATE:?}"
printf '%s\n' "$*" >> "$STATE/gh.log"
case "${1:-}" in
  api)
    cat "$STATE/last_word.txt"
    exit 0
    ;;
  issue)
    if [ "${2:-}" = "comment" ]; then
      if [ "${FAKE_GH_COMMENT_FAIL:-0}" = "1" ]; then
        exit 1
      fi
      echo "https://github.com/test/repo/issues/50#issuecomment-99887766"
      exit 0
    fi
    ;;
  pr)
    case "${2:-}" in
      view)
        PR="${3:-}"
        shift 3
        if printf '%s\n' "$*" | grep -q -- '--json state,mergedAt,mergeCommit'; then
          [ "${FAKE_GH_VIEW_STATE_FAIL:-0}" != "1" ] || exit 1
          if [ -f "$STATE/pr-${PR}.merged" ]; then
            cat "$STATE/pr-${PR}.merged"
          else
            echo "OPEN mergedAt=null commit=null"
          fi
        elif printf '%s\n' "$*" | grep -q -- '--jq'; then
          cat "$STATE/pr-${PR}.ref"
        else
          cat "$STATE/pr-${PR}.json"
        fi
        exit 0
        ;;
      merge)
        PR="${3:-}"
        echo "merged-call:$PR" >> "$STATE/merges.log"
        if [ -f "$STATE/on-merge-${PR}.sh" ]; then
          bash "$STATE/on-merge-${PR}.sh"
        fi
        exit "${FAKE_GH_MERGE_EXIT:-0}"
        ;;
      list)
        cat "$STATE/pr-list.json"
        exit 0
        ;;
    esac
    ;;
esac
echo "fake-gh: unexpected args: $*" >&2
exit 99
EOF
chmod +x "$FAKE_GH"

echo "feat/clean" > "$TMP/state/pr-42.ref"
cat > "$TMP/state/pr-42.json" <<JSON
{"number":42,"headRefName":"feat/clean","headRefOid":"$PR42_HEAD","baseRefName":"main","title":"Clean feature 42"}
JSON
echo "feat/conflict" > "$TMP/state/pr-43.ref"
cat > "$TMP/state/pr-43.json" <<JSON
{"number":43,"headRefName":"feat/conflict","headRefOid":"$PR43_HEAD","baseRefName":"main","title":"Conflicting feature 43"}
JSON

export GH_BIN="$FAKE_GH"
export HEAVY_BIN="$FAKE_HEAVY"
export PYTHON_BIN="$PY"
export SPECTE_REPO="test/repo"
export SPECTE_REPO_ROOT="$WORK"
export FAKE_GH_STATE="$TMP/state"

BODY="$TMP/body.txt"
echo "Claim of the integration point (test)" > "$BODY"
MERGE_BODY="$TMP/merge-body.txt"
echo "Squash merge body" > "$MERGE_BODY"

# --- 1. claim tests ---
out=$(bash "$LAND" claim "$TMP/missing.txt" 2>&1); rc=$?
assert_eq "claim: missing body exits 2" "$rc" "2"

printf '2026-12-12T10:00:00Z\t11111\tClaim of the integration point (other)\n' > "$TMP/state/last_word.txt"
out=$(bash "$LAND" claim "$BODY" 2>&1); rc=$?
assert_eq "claim: held point refused exit 3" "$rc" "3"
assert_contains "claim: held message" "$out" "REFUSED: the point is held"

printf '2026-12-12T10:05:00Z\t11112\t**Released** the integration point\n' > "$TMP/state/last_word.txt"
CID_FILE="$TMP/claim.id"
out=$(SPECTE_CLAIM_ID_FILE="$CID_FILE" bash "$LAND" claim "$BODY" 2>&1); rc=$?
assert_eq "claim: free point succeeds" "$rc" "0"
assert_contains "claim: prints comment id" "$out" "comment 99887766"
assert_eq "claim: writes SPECTE_CLAIM_ID_FILE" "$(cat "$CID_FILE")" "99887766"

out=$(FAKE_GH_COMMENT_FAIL=1 bash "$LAND" claim "$BODY" 2>&1); rc=$?
assert_eq "claim: comment post failure exits 4" "$rc" "4"

# --- 2. merge tests ---
# Claim guard: wrong id
printf '2026-12-12T10:10:00Z\t99887766\tClaim of the integration point\n' > "$TMP/state/last_word.txt"
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 12345 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: wrong claim id refused exit 3" "$rc" "3"
assert_eq "merge: wrong claim does not call gh pr merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# Claim guard: released
printf '2026-12-12T10:15:00Z\t99887766\t**Released** (after 99887766)\n' > "$TMP/state/last_word.txt"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: released point refused exit 3" "$rc" "3"

# Restore valid claim
printf '2026-12-12T10:10:00Z\t99887766\tClaim of the integration point\n' > "$TMP/state/last_word.txt"

# Backward-compatible merge (no flags)
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: backward-compatible invocation succeeds" "$rc" "0"
assert_contains "merge: prints merged line" "$out" "merged #42"
assert_eq "merge: called gh pr merge once" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"

# Head mismatch guard
out=$(bash "$LAND" merge 99887766 "42=$MAIN_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: head mismatch refused exit 4" "$rc" "4"

# Gate log guard: PASS accepted
PASS_LOG="$TMP/pass-gate.log"
printf 'gate run mode=all at=2026-12-12T16:00:00+00:00\n== gate result: PASS\n' > "$PASS_LOG"
FAIL_LOG="$TMP/fail-gate.log"
printf 'gate run mode=all at=2026-12-12T16:00:00+00:00\nGATE FAILED: test\n== gate result: FAIL\n' > "$FAIL_LOG"
UNFIN_LOG="$TMP/unfin-gate.log"
printf 'gate run mode=all at=2026-12-12T16:00:00+00:00\n== Robot: target=spec\n' > "$UNFIN_LOG"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$PASS_LOG" 2>&1); rc=$?
assert_eq "merge: PASS gate log accepted" "$rc" "0"
assert_eq "merge: PASS gate log calls gh pr merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$FAIL_LOG" 2>&1); rc=$?
assert_eq "merge: FAIL gate log refused exit 6" "$rc" "6"
assert_contains "merge: FAIL gate log message" "$out" "does not end with '== gate result: PASS'"
assert_eq "merge: FAIL gate log does not merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

: > "$TMP/state/merges.log"
out=$(SPECTE_GATE_LOG="$TMP/nonexistent.log" bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: missing gate log refused exit 6" "$rc" "6"
assert_eq "merge: missing gate log does not merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$UNFIN_LOG" 2>&1); rc=$?
assert_eq "merge: unfinished gate log refused exit 6" "$rc" "6"
assert_eq "merge: unfinished gate log does not merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# --allow-red-reason override
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$FAIL_LOG" --allow-red-reason "owner word 15:09Z (#50 7654066281)" 2>&1); rc=$?
assert_eq "merge: --allow-red-reason allows red gate log" "$rc" "0"
assert_contains "merge: prints prominent notice" "$out" "NOTICE: ALLOWING MERGE PAST NON-PASS GATE LOG"
assert_contains "merge: prints red override reason" "$out" "owner word 15:09Z"
assert_eq "merge: red override calls gh pr merge" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"

# Post-merge tree verification: MISMATCH when origin/main still at old tree
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --expected-tree "$PR42_UNION_TREE" 2>&1); rc=$?
assert_eq "merge: tree check MISMATCH still exits 0 after merge" "$rc" "0"
assert_contains "merge: reports MISMATCH when origin/main differs" "$out" "tree check: MISMATCH"

# Post-merge tree verification: MATCH when fake merge updates bare origin/main to union tree
cat > "$TMP/state/on-merge-42.sh" <<SCRIPT
#!/usr/bin/env bash
set -euo pipefail
SQUASH=\$(git -C "$BARE" -c user.name=tester -c user.email=t@example.invalid -c commit.gpgsign=false commit-tree "$PR42_UNION_TREE" -p "$MAIN_HEAD" -m "squash PR #42")
git -C "$BARE" update-ref refs/heads/main "\$SQUASH"
SCRIPT
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$PASS_LOG" --expected-tree "$PR42_UNION_TREE" 2>&1); rc=$?
assert_eq "merge: tree check MATCH succeeds" "$rc" "0"
assert_contains "merge: reports MATCH when origin/main^{tree} matches" "$out" "tree check: MATCH"

# --- 2b. the tree this merge gives, against the tree the gate ran on (#525) ---
# A record `gate` writes, for a union of an OLDER main with the same head: what a lane holds when main moved
# between its gate and its claim (2026-12-19: #510 behind #511 on #50).
OLD_MAIN_UNION_TREE=$(git -C "$WORK" merge-tree --write-tree "$MAIN_BASE" "$PR42_HEAD")
UNION_DIR="$TMP/gate-out"
mkdir -p "$UNION_DIR"
UNION_OK="$UNION_DIR/gate-42.union"
printf 'pr=42\nhead_ref=feat/clean\nhead_sha=%s\nmain_sha=%s\nunion_sha=%s\nunion_tree=%s\n' \
  "$PR42_HEAD" "$MAIN_HEAD" "$MAIN_HEAD" "$PR42_UNION_TREE" > "$UNION_OK"
UNION_OLD="$UNION_DIR/gate-42-old-main.union"
printf 'pr=42\nhead_ref=feat/clean\nhead_sha=%s\nmain_sha=%s\nunion_sha=%s\nunion_tree=%s\n' \
  "$PR42_HEAD" "$MAIN_BASE" "$MAIN_BASE" "$OLD_MAIN_UNION_TREE" > "$UNION_OLD"
UNION_OTHER_HEAD="$UNION_DIR/gate-42-other-head.union"
printf 'pr=42\nhead_ref=feat/clean\nhead_sha=%s\nmain_sha=%s\nunion_sha=%s\nunion_tree=%s\n' \
  "$MAIN_HEAD" "$MAIN_HEAD" "$MAIN_HEAD" "$PR42_UNION_TREE" > "$UNION_OTHER_HEAD"
UNION_NO_TREE="$UNION_DIR/gate-42-no-tree.union"
printf 'pr=42\nhead_ref=feat/clean\nhead_sha=%s\nmain_sha=%s\n' "$PR42_HEAD" "$MAIN_HEAD" > "$UNION_NO_TREE"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$PASS_LOG" --union "$UNION_OK" 2>&1); rc=$?
assert_eq "merge: --union of this head and this main: merged" "$rc" "0"
assert_contains "merge: --union: the check before the merge says MATCH" "$out" "tree check before the merge: MATCH"
assert_eq "merge: --union: calls gh pr merge once" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"
assert_contains "merge: --union: the tree is recorded after the merge too" "$out" "tree check: "

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$PASS_LOG" --union "$UNION_OLD" 2>&1); rc=$?
assert_eq "merge: --union of a main that moved: refused exit 7" "$rc" "7"
assert_contains "merge: --union of a main that moved: says main moved" "$out" "REFUSED: main moved since the gate"
assert_contains "merge: --union of a main that moved: names both trees" "$out" "the gate ran on $OLD_MAIN_UNION_TREE"
assert_contains "merge: --union of a main that moved: says what to do" "$out" "Run tools/land.sh gate 42 again"
assert_eq "merge: --union of a main that moved: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --union "$UNION_OTHER_HEAD" 2>&1); rc=$?
assert_eq "merge: --union of another head: refused exit 7" "$rc" "7"
assert_contains "merge: --union of another head: says so" "$out" "is of head $MAIN_HEAD, not of $PR42_HEAD"
assert_eq "merge: --union of another head: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --union "$UNION_DIR/no-such.union" 2>&1); rc=$?
assert_eq "merge: --union that is not there: refused exit 2" "$rc" "2"
assert_contains "merge: --union that is not there: says so" "$out" "REFUSED: the union record is not there"
assert_eq "merge: --union that is not there: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --union "$UNION_NO_TREE" 2>&1); rc=$?
assert_eq "merge: --union without union_tree: refused exit 2" "$rc" "2"
assert_contains "merge: --union without union_tree: says so" "$out" "says no union_tree"
assert_eq "merge: --union without union_tree: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# The record beside the gate log is found by itself: the invocation of the runbook, unchanged
GATE_DIR="$TMP/gate-dir"
mkdir -p "$GATE_DIR"
cp "$PASS_LOG" "$GATE_DIR/gate.log"
cp "$UNION_OK" "$GATE_DIR/gate-42.union"
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$GATE_DIR/gate.log" 2>&1); rc=$?
assert_eq "merge: the record beside the gate log: merged" "$rc" "0"
assert_contains "merge: the record beside the gate log: the check ran" "$out" "tree check before the merge: MATCH"
assert_eq "merge: the record beside the gate log: calls gh pr merge once" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"

cp "$UNION_OLD" "$GATE_DIR/gate-42.union"
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$GATE_DIR/gate.log" 2>&1); rc=$?
assert_eq "merge: the record beside the gate log, of a main that moved: refused exit 7" "$rc" "7"
assert_contains "merge: the record beside the gate log, of a main that moved: says main moved" "$out" "REFUSED: main moved since the gate"
assert_eq "merge: the record beside the gate log, of a main that moved: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# --expected-tree names the gated tree directly: a difference refuses before the merge, not after
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --expected-tree "$OLD_MAIN_UNION_TREE" 2>&1); rc=$?
assert_eq "merge: --expected-tree that differs: refused exit 7" "$rc" "7"
assert_contains "merge: --expected-tree that differs: says main moved" "$out" "REFUSED: main moved since the gate"
assert_contains "merge: --expected-tree that differs: says where the tree came from" "$out" "(from --expected-tree)"
assert_eq "merge: --expected-tree that differs: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# A pull request that no longer merges clean onto main: refused as well, whatever tree is named
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "43=$PR43_HEAD=$MERGE_BODY" --expected-tree "$PR42_UNION_TREE" 2>&1); rc=$?
assert_eq "merge: a head that conflicts with origin/main: refused exit 7" "$rc" "7"
assert_contains "merge: a head that conflicts with origin/main: says so" "$out" "REFUSED: #43 no longer merges clean onto origin/main"
assert_eq "merge: a head that conflicts with origin/main: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

# SPECTE_GATE_UNION is the env form of --union
: > "$TMP/state/merges.log"
out=$(SPECTE_GATE_UNION="$UNION_OLD" bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: SPECTE_GATE_UNION of a main that moved: refused exit 7" "$rc" "7"
assert_contains "merge: SPECTE_GATE_UNION of a main that moved: says main moved" "$out" "REFUSED: main moved since the gate"
assert_eq "merge: SPECTE_GATE_UNION of a main that moved: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --union="$UNION_OLD" 2>&1); rc=$?
assert_eq "merge: --union=FILE is read like --union FILE" "$rc" "7"

# --union requires a path
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --union 2>&1); rc=$?
assert_eq "merge: --union without a path: usage, exit 2" "$rc" "2"
assert_contains "merge: --union without a path: says so" "$out" "REFUSED: --union requires a path"

# Nothing names the gated tree: the merge goes as before, and says it was not checked
: > "$TMP/state/merges.log"
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --gate-log "$PASS_LOG" 2>&1); rc=$?
assert_eq "merge: no union and no expected tree: merged (as before)" "$rc" "0"
assert_contains "merge: no union and no expected tree: a notice says the tree was not checked" "$out" "NOTICE: nothing names the tree that was gated"
assert_eq "merge: no union and no expected tree: calls gh pr merge once" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "1"

# Env-var forms: SPECTE_GATE_LOG + SPECTE_ALLOW_RED_REASON + SPECTE_EXPECTED_TREE
out=$(SPECTE_GATE_LOG="$FAIL_LOG" SPECTE_ALLOW_RED_REASON="env red reason" SPECTE_EXPECTED_TREE="$PR42_UNION_TREE" \
  bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: env overrides allow red + verify tree" "$rc" "0"
assert_contains "merge: env red reason printed" "$out" "env red reason"
assert_contains "merge: env expected tree MATCH" "$out" "tree check: MATCH"

# What a non-zero exit of gh pr merge means (#346): the repository deletes the head branch on the merge, and the
# delete of gh answers 404 when it comes late. The hook stands for a gh that merged and then failed on that delete.
cat > "$TMP/state/on-merge-42.sh" <<SCRIPT
#!/usr/bin/env bash
set -euo pipefail
SQUASH=\$(git -C "$BARE" -c user.name=tester -c user.email=t@example.invalid -c commit.gpgsign=false commit-tree "$PR42_UNION_TREE" -p "$MAIN_HEAD" -m "squash PR #42")
git -C "$BARE" update-ref refs/heads/main "\$SQUASH"
echo "MERGED 2026-12-12T16:01:00Z commit=\$SQUASH" > "$FAKE_GH_STATE/pr-42.merged"
echo "failed to delete remote branch feat/clean: HTTP 404: Reference does not exist" >&2
SCRIPT
: > "$TMP/state/merges.log"
out=$(FAKE_GH_MERGE_EXIT=1 bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" --expected-tree "$PR42_UNION_TREE" 2>&1); rc=$?
assert_eq "merge: a 404 on the delete of the head branch after a sound merge exits 0" "$rc" "0"
assert_contains "merge: a sound merge: the line of gh stays" "$out" "HTTP 404: Reference does not exist"
assert_contains "merge: a sound merge: said merged" "$out" "merged #42"
assert_contains "merge: a sound merge: the non-zero exit of gh after it is said" "$out" "gh pr merge exited non-zero after the merge"
assert_contains "merge: a sound merge: what the pull request reads is printed" "$out" "the pull request reads: MERGED"
assert_contains "merge: a sound merge: the tree check runs after it" "$out" "tree check: MATCH"
assert_not_contains "merge: a sound merge: not MERGE FAILED" "$out" "MERGE FAILED"

# A gh that did not merge: the pull request reads OPEN, and the exit is 5 as before
rm -f "$TMP/state/on-merge-42.sh" "$TMP/state/pr-42.merged"
: > "$TMP/state/merges.log"
out=$(FAKE_GH_MERGE_EXIT=1 bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: gh failed and the pull request is open: exit 5" "$rc" "5"
assert_contains "merge: gh failed and the pull request is open: MERGE FAILED" "$out" "MERGE FAILED: #42"
assert_contains "merge: gh failed and the pull request is open: what it reads" "$out" "the pull request reads: OPEN mergedAt=null commit=null"
assert_not_contains "merge: gh failed and the pull request is open: not said merged" "$out" "merged #42"

# A gh that did not merge and a pull request that cannot be read back: exit 5
: > "$TMP/state/merges.log"
out=$(FAKE_GH_MERGE_EXIT=1 FAKE_GH_VIEW_STATE_FAIL=1 bash "$LAND" merge 99887766 "42=$PR42_HEAD=$MERGE_BODY" 2>&1); rc=$?
assert_eq "merge: gh failed and the pull request is not read: exit 5" "$rc" "5"
assert_contains "merge: gh failed and the pull request is not read: said so" "$out" "MERGE FAILED: #42 (the pull request reads: not read)"

# The body file is looked for before the head is asked of GitHub (#346: a path relative to another directory)
: > "$TMP/state/merges.log"
views_before=$(grep -c -- 'pr view' "$TMP/state/gh.log" || true)
out=$(bash "$LAND" merge 99887766 "42=$PR42_HEAD=$TMP/no-such-body.md" 2>&1); rc=$?
views_after=$(grep -c -- 'pr view' "$TMP/state/gh.log" || true)
assert_eq "merge: body file that is not there refused exit 2" "$rc" "2"
assert_contains "merge: body file that is not there: message" "$out" "REFUSED: the body file is not there"
assert_eq "merge: body file that is not there: the head is not asked of GitHub" "$views_after" "$views_before"
assert_eq "merge: body file that is not there: no merge call" "$(wc -l < "$TMP/state/merges.log" | tr -d ' ')" "0"

rm -f "$TMP/state/on-merge-42.sh"
# Reset bare origin/main back to MAIN_HEAD for remaining tests
git -C "$BARE" update-ref refs/heads/main "$MAIN_HEAD"
git_local "$WORK" fetch -q origin

# --- 3. ready tests ---
cat > "$TMP/state/pr-list.json" <<JSON
[
  {"number": 215, "isDraft": true, "headRefName": "feat/conflict", "headRefOid": "$PR43_HEAD", "baseRefName": "main", "mergeable": "UNKNOWN", "files": [{"path": "tools/gate.sh"}, {"path": "rust/crypto/src/lib.rs"}], "title": "Draft touching D1 and crypto"},
  {"number": 42, "isDraft": false, "headRefName": "feat/clean", "headRefOid": "$PR42_HEAD", "baseRefName": "main", "mergeable": "UNKNOWN", "files": [{"path": "rust/wallet/src/key.rs"}, {"path": "rust/wallet/tests/t.rs"}], "title": "Ready wallet PR"},
  {"number": 50, "isDraft": false, "headRefName": "feat/clean", "headRefOid": "$PR42_HEAD", "baseRefName": "main", "mergeable": "UNKNOWN", "files": [{"path": "docs/README.md"}], "title": "Ready docs PR"}
]
JSON
out=$(bash "$LAND" ready 2>&1); rc=$?
assert_eq "ready: exits 0" "$rc" "0"
assert_contains "ready: marks PR #42 MERGEABLE and SECOND-READER" "$out" "| #42 | ready | \`${PR42_HEAD:0:12}\` | \`main\` | MERGEABLE | 2 | SECOND-READER |"
assert_contains "ready: marks PR #50 MERGEABLE and no flags" "$out" "| #50 | ready | \`${PR42_HEAD:0:12}\` | \`main\` | MERGEABLE | 1 | - |"
assert_contains "ready: marks draft PR #215 CONFLICT and D1, SECOND-READER" "$out" "| #215 | draft | \`${PR43_HEAD:0:12}\` | \`main\` | CONFLICT | 2 | D1, SECOND-READER |"

line_42=$(printf '%s\n' "$out" | grep -n "| #42 |" | cut -d: -f1)
line_50=$(printf '%s\n' "$out" | grep -n "| #50 |" | cut -d: -f1)
line_215=$(printf '%s\n' "$out" | grep -n "| #215 |" | cut -d: -f1)
if [ "$line_42" -lt "$line_50" ] && [ "$line_50" -lt "$line_215" ]; then
  pass_case "ready: orders non-draft ascending before draft"
else
  fail_case "ready: orders non-draft ascending before draft" "lines: #42=$line_42 #50=$line_50 #215=$line_215"
fi

echo "[]" > "$TMP/state/pr-list.json"
out=$(bash "$LAND" ready --no-fetch 2>&1); rc=$?
assert_eq "ready: empty PR list exits 0" "$rc" "0"
assert_contains "ready: empty PR list message" "$out" "no open pull requests"

# --- 4. gate tests ---
out=$(SPECTE_GATE_WORKTREE="" bash "$LAND" gate 42 2>&1); rc=$?
assert_eq "gate: unset worktree refused exit 2" "$rc" "2"

# Dirty worktree refused
echo "dirty" > "$GATE_WT/dirty.tmp"
out=$(CARGO_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --worktree "$GATE_WT" 2>&1); rc=$?
assert_eq "gate: dirty worktree refused exit 2" "$rc" "2"
assert_contains "gate: dirty message" "$out" "is dirty"
rm -f "$GATE_WT/dirty.tmp"

# No build directory of its own is refused (#58), before anything is asked of GitHub, fetched, checked
# out, merged or run
BEFORE_HEAD=$(git_local "$GATE_WT" rev-parse HEAD)
GIT_LOG="$TMP/git-refused.log"
REFUSED_HEAVY_LOG="$TMP/heavy-refused.log"
gh_views_before=$(grep -c -- 'pr view' "$TMP/state/gh.log" || true)
out=$(GIT_BIN="$WRAP_GIT" FAKE_GIT_LOG="$GIT_LOG" FAKE_HEAVY_LOG="$REFUSED_HEAVY_LOG" \
  env -u CARGO_TARGET_DIR -u SPECTE_GATE_TARGET_DIR bash "$LAND" gate 42 --worktree "$GATE_WT" --dry-run 2>&1); rc=$?
assert_eq "gate: no build directory refused exit 2" "$rc" "2"
assert_contains "gate: no build directory message" "$out" "REFUSED: no build directory of its own"
assert_contains "gate: no build directory names the ways" "$out" "--target-dir DIR"
assert_contains "gate: no build directory names the variable of the gate" "$out" "SPECTE_GATE_TARGET_DIR=DIR"
assert_contains "gate: no build directory names CARGO_TARGET_DIR" "$out" "CARGO_TARGET_DIR=DIR"
assert_contains "gate: no build directory names the shared one" "$out" "/root/.cargo-target"
assert_not_contains "gate: no build directory: --dry-run prints no plan" "$out" "== land.sh gate --dry-run"
# A real run (no --dry-run) is refused the same way, and leaves the worktree as it was
out=$(GIT_BIN="$WRAP_GIT" FAKE_GIT_LOG="$GIT_LOG" FAKE_HEAVY_LOG="$REFUSED_HEAVY_LOG" \
  env -u CARGO_TARGET_DIR -u SPECTE_GATE_TARGET_DIR bash "$LAND" gate 42 --worktree "$GATE_WT" 2>&1); rc=$?
assert_eq "gate: no build directory, a real run: refused exit 2" "$rc" "2"
assert_contains "gate: no build directory, a real run: the same message" "$out" "REFUSED: no build directory of its own"
assert_eq "gate: no build directory, a real run: worktree HEAD unchanged" "$(git_local "$GATE_WT" rev-parse HEAD)" "$BEFORE_HEAD"
assert_eq "gate: no build directory, a real run: worktree still clean" "$(git_local "$GATE_WT" status --porcelain)" ""
assert_eq "gate: no build directory, a real run: no record written" "$( [ -e "$GATE_WT/build/gate-42.union" ] && echo yes || echo no )" "no"
# In both: nothing was asked of GitHub or of heavy, and git was asked nothing but the worktree checks
assert_eq "gate: no build directory: the head is not asked of GitHub" "$(grep -c -- 'pr view' "$TMP/state/gh.log" || true)" "$gh_views_before"
assert_contains "gate: no build directory: what git was asked is on record" "$(cat "$GIT_LOG" 2>/dev/null)" "status --porcelain"
assert_eq "gate: no build directory: git is asked no fetch, checkout or merge" "$(grep -c -e fetch -e checkout -e merge "$GIT_LOG" 2>/dev/null || true)" "0"
assert_eq "gate: no build directory: heavy is not called" "$( [ -e "$REFUSED_HEAVY_LOG" ] && echo yes || echo no )" "no"
out=$(env -u CARGO_TARGET_DIR SPECTE_GATE_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --worktree "$GATE_WT" --out-dir "$TMP/dry-out-env" --dry-run 2>&1); rc=$?
assert_eq "gate: SPECTE_GATE_TARGET_DIR is a build directory" "$rc" "0"
assert_contains "gate: SPECTE_GATE_TARGET_DIR is in the plan" "$out" "target_dir:   $TMP/cargo-t"
out=$(env -u SPECTE_GATE_TARGET_DIR CARGO_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --worktree "$GATE_WT" --out-dir "$TMP/dry-out-env2" --dry-run 2>&1); rc=$?
assert_eq "gate: CARGO_TARGET_DIR is a build directory" "$rc" "0"
assert_contains "gate: CARGO_TARGET_DIR is in the plan" "$out" "target_dir:   $TMP/cargo-t"
# An empty --target-dir is no directory, whatever the environment holds
out=$(env -u CARGO_TARGET_DIR -u SPECTE_GATE_TARGET_DIR bash "$LAND" gate 42 --worktree "$GATE_WT" --target-dir "" --dry-run 2>&1); rc=$?
assert_eq "gate: an empty --target-dir is refused exit 2" "$rc" "2"
assert_contains "gate: an empty --target-dir: the message of no build directory" "$out" "REFUSED: no build directory of its own"
out=$(CARGO_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --worktree "$GATE_WT" --target-dir= --dry-run 2>&1); rc=$?
assert_eq "gate: an empty --target-dir= over a CARGO_TARGET_DIR is refused exit 2" "$rc" "2"

# --dry-run does not modify HEAD or write output files
out=$(env -u CARGO_TARGET_DIR -u SPECTE_GATE_TARGET_DIR bash "$LAND" gate 42 --worktree "$GATE_WT" --target-dir "$TMP/cargo-t" --out-dir "$TMP/dry-out" --dry-run 2>&1); rc=$?
assert_eq "gate --dry-run: exits 0" "$rc" "0"
assert_contains "gate --dry-run: prints plan" "$out" "== land.sh gate --dry-run (PR #42) =="
assert_contains "gate --dry-run: --target-dir is in the plan" "$out" "target_dir:   $TMP/cargo-t"
assert_contains "gate --dry-run: shows head sha" "$out" "head_sha:     $PR42_HEAD"
assert_eq "gate --dry-run: worktree HEAD unchanged" "$(git_local "$GATE_WT" rev-parse HEAD)" "$BEFORE_HEAD"
assert_eq "gate --dry-run: does not create union file" "$( [ -e "$TMP/dry-out/gate-42.union" ] && echo yes || echo no )" "no"

# Full stubbed PASS run
HEAVY_LOG="$TMP/heavy.log"
GATE_REC="$TMP/gate-env.rec"
out=$(FAKE_HEAVY_LOG="$HEAVY_LOG" STUB_GATE_RECORD="$GATE_REC" STUB_GATE_RESULT=PASS \
  bash "$LAND" gate 42 --worktree "$GATE_WT" --target-dir "$TMP/cargo-t" --out-dir "$TMP/out" 2>&1); rc=$?
assert_eq "gate stubbed PASS: exits 0" "$rc" "0"
assert_contains "gate stubbed PASS: prints PASS result" "$out" "result:      PASS"
assert_contains "gate stubbed PASS: prints union tree" "$out" "union_tree:  $PR42_UNION_TREE"
assert_contains "gate stubbed PASS: prints test counts" "$out" "board-host-test=224/224"
assert_contains "gate stubbed PASS: prints cargo counts" "$out" "cargo-test=12/12"
assert_contains "gate stubbed PASS: prints robot counts" "$out" "spec=2/2"
assert_contains "gate stubbed PASS: prints firmware checks" "$out" "checks:      board-check=PASS"
assert_eq "gate stubbed PASS: wrote union file" "$( [ -s "$TMP/out/gate-42.union" ] && echo yes || echo no )" "yes"
assert_contains "gate stubbed PASS: union file records tree" "$(cat "$TMP/out/gate-42.union")" "union_tree=$PR42_UNION_TREE"
assert_eq "gate stubbed PASS: wrote manifest json" "$( [ -s "$TMP/out/manifest-42.json" ] && echo yes || echo no )" "yes"
assert_contains "gate stubbed PASS: passed CARGO_TARGET_DIR" "$(cat "$GATE_REC")" "CARGO_TARGET_DIR=$TMP/cargo-t"
assert_contains "gate stubbed PASS: ran gate via heavy" "$(cat "$HEAVY_LOG")" "bash tools/gate.sh all"

# Full stubbed FAIL run (still records union + manifest, exits 1)
out=$(FAKE_HEAVY_LOG="$HEAVY_LOG" STUB_GATE_RESULT=FAIL CARGO_TARGET_DIR="$TMP/cargo-t" \
  bash "$LAND" gate 42 --worktree "$GATE_WT" --out-dir "$TMP/out-fail" 2>&1); rc=$?
assert_eq "gate stubbed FAIL: exits 1" "$rc" "1"
assert_contains "gate stubbed FAIL: prints FAIL result" "$out" "result:      FAIL"
assert_eq "gate stubbed FAIL: still writes manifest" "$( [ -s "$TMP/out-fail/manifest-42.json" ] && echo yes || echo no )" "yes"

# Stubbed regen --check failure fails gate overall even if gate.sh passes
out=$(SPECTE_GATE_WORKTREE="$GATE_WT" FAKE_HEAVY_LOG="$HEAVY_LOG" STUB_REGEN_FAIL=1 STUB_GATE_RESULT=PASS \
  SPECTE_GATE_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --out-dir "$TMP/out-regen-fail" 2>&1); rc=$?
assert_eq "gate regen fail: exits 1" "$rc" "1"
assert_contains "gate regen fail: prints regen FAIL" "$out" "regen:       FAIL"
assert_contains "gate regen fail: overall result FAIL" "$out" "result:      FAIL"

# The evidence of an earlier gate run under build/ is removed before regen --check (#322): the stub of
# regen refuses while any of the three output.xml is there, as the real ask does after a failed run
mkdir -p "$GATE_WT/build/robot-spec" "$GATE_WT/build/robot-rust" "$GATE_WT/build/robot-legacy" "$GATE_WT/build/crawl"
printf '<robot generator="Robot 7.5.1"></robot>\n' > "$GATE_WT/build/robot-spec/output.xml"
printf '<robot generator="Robot 7.5.1"></robot>\n' > "$GATE_WT/build/robot-rust/output.xml"
printf '<robot generator="Robot 7.5.1"></robot>\n' > "$GATE_WT/build/robot-legacy/output.xml"
printf 'kept by a lane\n' > "$GATE_WT/build/crawl/kept.txt"
out=$(CARGO_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 42 --worktree "$GATE_WT" --out-dir "$TMP/out-old-evidence-dry" --dry-run 2>&1); rc=$?
assert_contains "gate old evidence: the plan names the removal" "$out" "build/robot-{spec,rust,legacy} (the evidence of an earlier gate run, #322)"
out=$(FAKE_HEAVY_LOG="$HEAVY_LOG" STUB_REGEN_REFUSES_OLD_EVIDENCE=1 CARGO_TARGET_DIR="$TMP/cargo-t" \
  bash "$LAND" gate 42 --worktree "$GATE_WT" --out-dir "$TMP/out-old-evidence" 2>&1); rc=$?
assert_eq "gate old evidence: exits 0" "$rc" "0"
assert_contains "gate old evidence: result PASS" "$out" "result:      PASS"
assert_contains "gate old evidence: says what it removed" "$out" "removed from the checkout: build/robot-spec build/robot-rust build/robot-legacy"
assert_eq "gate old evidence: the output the gate did not write again is gone" "$( [ -e "$GATE_WT/build/robot-rust/output.xml" ] && echo yes || echo no )" "no"
assert_eq "gate old evidence: the output of this run is there" "$( [ -s "$GATE_WT/build/robot-spec/output.xml" ] && echo yes || echo no )" "yes"
assert_eq "gate old evidence: what is not the gate's stays" "$( [ -f "$GATE_WT/build/crawl/kept.txt" ] && echo yes || echo no )" "yes"

# Merge conflict in gate aborts cleanly and exits 4
out=$(CARGO_TARGET_DIR="$TMP/cargo-t" bash "$LAND" gate 43 --worktree "$GATE_WT" --out-dir "$TMP/out-conflict" 2>&1); rc=$?
assert_eq "gate conflict: exits 4" "$rc" "4"
assert_contains "gate conflict: prints conflict message" "$out" "REFUSED: merge conflict"
assert_eq "gate conflict: leaves worktree clean" "$(git_local "$GATE_WT" status --porcelain)" ""

echo "$((cases - bad)) of $cases cases"
[ "$bad" -eq 0 ]
