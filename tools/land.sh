#!/bin/bash
# tools/land.sh: gate, review-queue, claim and merge at the integration point of specte-rs (#50).
#   tools/land.sh ready [--no-fetch]
#     lists open PRs (non-draft first, then draft) with mergeability vs origin/main and D1 / SECOND-READER flags
#   tools/land.sh gate <pr> [--worktree DIR] [--target-dir DIR] [--out-dir DIR] [--dry-run]
#     merges PR head onto detached origin/main, writes union record, removes the evidence of an earlier
#     gate run under build/ (#322), runs regen --check, gate.sh all, and manifest.py; refuses
#     without a build directory of its own (#58)
#   tools/land.sh claim <body-file>
#     posts the claim only if the point is free; prints the comment id
#   tools/land.sh merge <claim-id> <pr>=<head>=<body-file> [--gate-log PATH] [--allow-red-reason TEXT]
#                       [--expected-tree SHA] [--union FILE]
#     refuses unless the last word on the point is that claim (and optional gate log is PASS) and the body file is
#     there; then, before anything is merged, compares the tree the squash will give (git merge-tree of
#     origin/main and the head) with the tree the gate ran on (union_tree of the record `gate` wrote, found by
#     --union or beside --gate-log; else --expected-tree) and refuses when they differ: main moved since the gate
#     (#525); then squash-merges; a non-zero exit of gh after the merge is read back from the pull request (#346)
# Optional env:
#   SPECTE_REPO             GitHub owner/repo (default: Amperstrand/specte-rs)
#   SPECTE_POINT            integration point issue number (default: 50)
#   SPECTE_REPO_ROOT        git checkout used for fetch / head / tree checks (default: repo root of this script)
#   SPECTE_CLAIM_ID_FILE    if set, writes the posted claim comment id to this path
#   SPECTE_GATE_WORKTREE    default --worktree for `gate`
#   SPECTE_GATE_TARGET_DIR  default --target-dir for `gate` (falls back to CARGO_TARGET_DIR; with
#                          neither set `gate` refuses: the shared build directory is not for a gate)
#   SPECTE_GATE_OUT_DIR     default --out-dir for `gate` (falls back to <worktree>/build)
#   SPECTE_GATE_LOG         default --gate-log for `merge`
#   SPECTE_ALLOW_RED_REASON default --allow-red-reason for `merge`
#   SPECTE_EXPECTED_TREE    default --expected-tree for `merge`
#   SPECTE_GATE_UNION       default --union for `merge` (else <dir of the gate log>/gate-<pr>.union, when there)
#   GH_BIN / GIT_BIN / HEAVY_BIN / PYTHON_BIN  tool overrides (for testing)
set -u

REPO="${SPECTE_REPO:-Amperstrand/specte-rs}"
POINT="${SPECTE_POINT:-50}"
REPO_ROOT="${SPECTE_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
GH_BIN="${GH_BIN:-gh}"
GIT_BIN="${GIT_BIN:-git}"
HEAVY_BIN="${HEAVY_BIN:-heavy}"

usage() {
  sed -n '2,31p' "$0"
}

resolve_python() {
  local wt="${1:-$REPO_ROOT}"
  if [ -n "${PYTHON_BIN:-}" ]; then
    printf '%s\n' "$PYTHON_BIN"
  elif [ -x "$wt/.venv/bin/python" ]; then
    printf '%s\n' "$wt/.venv/bin/python"
  elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
    printf '%s\n' "$REPO_ROOT/.venv/bin/python"
  else
    printf 'python3\n'
  fi
}

last_word() {
  "$GH_BIN" api "repos/$REPO/issues/$POINT/comments" --paginate \
    --jq '.[] | select(.body | test("Claim of the integration point|[*][*]Released")) | "\(.created_at)\t\(.id)\t\(.body[0:160] | gsub("\n";" "))"' \
    | sort | tail -1
}

abs_path() {
  local py="$1" p="$2"
  "$py" -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$p"
}

cmd_claim() {
  local body="${1:-}"
  [ -s "$body" ] || { echo "no body"; exit 2; }
  local l url cid
  l=$(last_word)
  case "$l" in *Claim\ of\ the\ integration\ point*) echo "REFUSED: the point is held: $l"; exit 3;; esac
  url=$("$GH_BIN" issue comment "$POINT" -R "$REPO" --body-file "$body") || { echo "REFUSED: the comment was not posted"; exit 4; }
  cid="${url##*-}"
  echo "claimed at $(date -u +%FT%TZ): comment $cid (the point was free: last word was $(echo "$l" | cut -c1-70))"
  if [ -n "${SPECTE_CLAIM_ID_FILE:-}" ]; then
    echo "$cid" > "$SPECTE_CLAIM_ID_FILE"
  fi
}

cmd_merge() {
  local gate_log="${SPECTE_GATE_LOG:-}"
  local allow_red="${SPECTE_ALLOW_RED_REASON:-}"
  local expected_tree="${SPECTE_EXPECTED_TREE:-}"
  local union="${SPECTE_GATE_UNION:-}"
  local pos=()

  while [ $# -gt 0 ]; do
    case "$1" in
      --gate-log)
        [ $# -ge 2 ] || { echo "REFUSED: --gate-log requires a path"; exit 2; }
        gate_log="$2"; shift 2 ;;
      --gate-log=*)
        gate_log="${1#--gate-log=}"; shift ;;
      --allow-red-reason)
        [ $# -ge 2 ] || { echo "REFUSED: --allow-red-reason requires text"; exit 2; }
        allow_red="$2"; shift 2 ;;
      --allow-red-reason=*)
        allow_red="${1#--allow-red-reason=}"; shift ;;
      --expected-tree)
        [ $# -ge 2 ] || { echo "REFUSED: --expected-tree requires a tree sha"; exit 2; }
        expected_tree="$2"; shift 2 ;;
      --expected-tree=*)
        expected_tree="${1#--expected-tree=}"; shift ;;
      --union)
        [ $# -ge 2 ] || { echo "REFUSED: --union requires a path"; exit 2; }
        union="$2"; shift 2 ;;
      --union=*)
        union="${1#--union=}"; shift ;;
      --)
        shift
        while [ $# -gt 0 ]; do pos+=("$1"); shift; done ;;
      -*)
        echo "REFUSED: unknown option for merge: $1"; exit 2 ;;
      *)
        pos+=("$1"); shift ;;
    esac
  done

  if [ "${#pos[@]}" -lt 2 ]; then
    echo "usage: tools/land.sh merge <claim-id> <pr>=<head>=<body-file> [--gate-log PATH] [--allow-red-reason TEXT] [--expected-tree SHA] [--union FILE]"
    exit 2
  fi

  local myid="${pos[0]}"
  local spec="${pos[1]}"
  local l
  l=$(last_word)
  case "$l" in *"$myid"*) : ;; *) echo "REFUSED: the last word on the point is not claim $myid: $l"; exit 3;; esac
  case "$l" in *Claim*) : ;; *) echo "REFUSED: the point was released: $l"; exit 3;; esac

  if [ -n "$gate_log" ]; then
    local last_gate_line=""
    if [ -f "$gate_log" ]; then
      last_gate_line=$(awk 'NF { line = $0 } END { print line }' "$gate_log")
    fi
    if [ ! -f "$gate_log" ] || [ "$last_gate_line" != "== gate result: PASS" ]; then
      if [ -n "$allow_red" ]; then
        echo "========================================================================"
        echo "NOTICE: ALLOWING MERGE PAST NON-PASS GATE LOG"
        echo "  gate_log:  $gate_log"
        echo "  last_line: ${last_gate_line:-<missing or empty>}"
        echo "  reason:    $allow_red"
        echo "========================================================================"
      else
        echo "REFUSED: gate log '$gate_log' does not end with '== gate result: PASS' (got: ${last_gate_line:-<missing or empty>}); set SPECTE_ALLOW_RED_REASON or --allow-red-reason to override"
        exit 6
      fi
    fi
  fi

  "$GIT_BIN" -C "$REPO_ROOT" fetch -q origin
  local pr head body head_ref h readback
  IFS='=' read -r pr head body <<<"$spec"
  [ -f "$body" ] || { echo "REFUSED: the body file is not there (by its path from where this runs): $body"; exit 2; }
  head_ref=$("$GH_BIN" pr view "$pr" -R "$REPO" --json headRefName --jq .headRefName) || { echo "REFUSED: could not resolve #$pr"; exit 4; }
  h=$("$GIT_BIN" -C "$REPO_ROOT" rev-parse "origin/$head_ref") || { echo "REFUSED: origin/$head_ref not found"; exit 4; }
  [ "$h" = "$head" ] || { echo "REFUSED: #$pr head is $h, not $head"; exit 4; }

  # The tree this merge will give, against the tree the gate ran on (#525). `gate` writes a record
  # (<out-dir>/gate-<pr>.union: head_sha, main_sha, union_sha, union_tree); the tree a squash gives is the
  # tree of the merge of origin/main and the head, which git gives without touching anything. When main moved
  # since the gate the two differ: the tree no gate ran on is not merged. The record is found by --union, or
  # beside the gate log (its default place); --expected-tree names the tree directly.
  if [ -z "$union" ] && [ -n "$gate_log" ] && [ -f "$(dirname -- "$gate_log")/gate-$pr.union" ]; then
    union="$(dirname -- "$gate_log")/gate-$pr.union"
  fi
  local gated_tree="" gated_where="" u_head u_tree given mt_rc main_now
  if [ -n "$union" ]; then
    [ -f "$union" ] || { echo "REFUSED: the union record is not there: $union (tools/land.sh gate $pr writes it)"; exit 2; }
    u_head=$(sed -n 's/^head_sha=//p' "$union" | head -n 1)
    u_tree=$(sed -n 's/^union_tree=//p' "$union" | head -n 1)
    [ -n "$u_tree" ] || { echo "REFUSED: the union record $union says no union_tree"; exit 2; }
    if [ -n "$u_head" ] && [ "$u_head" != "$head" ]; then
      echo "REFUSED: the union record $union is of head $u_head, not of $head: gate this head"; exit 7
    fi
    gated_tree="$u_tree"
    gated_where="$union"
  elif [ -n "$expected_tree" ]; then
    gated_tree="$expected_tree"
    gated_where="--expected-tree"
  else
    echo "NOTICE: nothing names the tree that was gated (--union FILE, the record of tools/land.sh gate $pr, or --expected-tree SHA): the tree this merge gives is not checked against the gate (#525)"
  fi
  if [ -n "$gated_tree" ]; then
    main_now=$("$GIT_BIN" -C "$REPO_ROOT" rev-parse origin/main) || main_now="?"
    given=$("$GIT_BIN" -C "$REPO_ROOT" merge-tree --write-tree origin/main "$head" 2>&1); mt_rc=$?
    given="${given%%$'\n'*}"
    if [ "$mt_rc" -ne 0 ]; then
      echo "REFUSED: #$pr no longer merges clean onto origin/main ($main_now): git merge-tree exited $mt_rc: ${given:-no output}. Gate the union again."; exit 7
    fi
    if [ "$given" != "$gated_tree" ]; then
      echo "REFUSED: main moved since the gate: the tree this merge gives is $given (origin/main $main_now + $head); the gate ran on $gated_tree (from $gated_where). Run tools/land.sh gate $pr again."; exit 7
    fi
    echo "tree check before the merge: MATCH (origin/main $main_now + $head gives $given, the tree that was gated)"
    [ -n "$expected_tree" ] || expected_tree="$gated_tree"
  fi

  if "$GH_BIN" pr merge "$pr" -R "$REPO" --squash --delete-branch --match-head-commit "$head" --body-file "$body"; then
    echo "merged #$pr at $(date -u +%T); compare the tree of main with the gated tree, then post the release with the comment id $myid"
  else
    readback=$("$GH_BIN" pr view "$pr" -R "$REPO" --json state,mergedAt,mergeCommit --jq '"\(.state) mergedAt=\(.mergedAt) commit=\(.mergeCommit.oid)"' 2>/dev/null) || readback=""
    case "$readback" in
      MERGED\ *)
        echo "merged #$pr at $(date -u +%T): gh pr merge exited non-zero after the merge (the pull request reads: $readback); its line above says what failed; compare the tree of main with the gated tree, then post the release with the comment id $myid"
        ;;
      *)
        echo "MERGE FAILED: #$pr (the pull request reads: ${readback:-not read})"; exit 5 ;;
    esac
  fi

  if [ -n "$expected_tree" ]; then
    "$GIT_BIN" -C "$REPO_ROOT" fetch -q origin
    local main_head main_tree
    main_head=$("$GIT_BIN" -C "$REPO_ROOT" rev-parse origin/main) || { echo "tree check: MISMATCH (could not resolve origin/main)"; return 0; }
    main_tree=$("$GIT_BIN" -C "$REPO_ROOT" rev-parse "origin/main^{tree}") || { echo "tree check: MISMATCH (could not resolve origin/main^{tree})"; return 0; }
    if [ "$main_tree" = "$expected_tree" ]; then
      echo "tree check: MATCH (origin/main $main_head tree $main_tree == expected $expected_tree)"
    else
      echo "tree check: MISMATCH (origin/main $main_head tree $main_tree != expected $expected_tree; re-gate main before the next merge)"
    fi
  fi
}

cmd_gate() {
  local worktree="${SPECTE_GATE_WORKTREE:-}"
  local target_dir="${SPECTE_GATE_TARGET_DIR:-${CARGO_TARGET_DIR:-}}"
  local out_dir="${SPECTE_GATE_OUT_DIR:-}"
  local dry_run=0
  local pos=()

  while [ $# -gt 0 ]; do
    case "$1" in
      --worktree)
        [ $# -ge 2 ] || { echo "REFUSED: --worktree requires a directory"; exit 2; }
        worktree="$2"; shift 2 ;;
      --worktree=*)
        worktree="${1#--worktree=}"; shift ;;
      --target-dir)
        [ $# -ge 2 ] || { echo "REFUSED: --target-dir requires a directory"; exit 2; }
        target_dir="$2"; shift 2 ;;
      --target-dir=*)
        target_dir="${1#--target-dir=}"; shift ;;
      --out-dir)
        [ $# -ge 2 ] || { echo "REFUSED: --out-dir requires a directory"; exit 2; }
        out_dir="$2"; shift 2 ;;
      --out-dir=*)
        out_dir="${1#--out-dir=}"; shift ;;
      --dry-run)
        dry_run=1; shift ;;
      --)
        shift
        while [ $# -gt 0 ]; do pos+=("$1"); shift; done ;;
      -*)
        echo "REFUSED: unknown option for gate: $1"; exit 2 ;;
      *)
        pos+=("$1"); shift ;;
    esac
  done

  if [ "${#pos[@]}" -lt 1 ]; then
    echo "usage: tools/land.sh gate <pr> [--worktree DIR] [--target-dir DIR] [--out-dir DIR] [--dry-run]"
    exit 2
  fi

  local pr="${pos[0]}"
  case "$pr" in
    ''|*[!0-9]*) echo "REFUSED: invalid PR number '$pr'"; exit 2 ;;
  esac

  if [ -z "$worktree" ]; then
    echo "REFUSED: --worktree DIR (or SPECTE_GATE_WORKTREE) must be set"
    exit 2
  fi
  if [ ! -d "$worktree" ] || ! "$GIT_BIN" -C "$worktree" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "REFUSED: '$worktree' is not a git worktree"
    exit 2
  fi

  local dirty
  dirty=$("$GIT_BIN" -C "$worktree" status --porcelain)
  if [ -n "$dirty" ]; then
    echo "REFUSED: worktree '$worktree' is dirty:"
    printf '%s\n' "$dirty"
    exit 2
  fi

  if [ -z "$target_dir" ]; then
    echo "REFUSED: no build directory of its own: give --target-dir DIR (or SPECTE_GATE_TARGET_DIR=DIR, or CARGO_TARGET_DIR=DIR)."
    echo "Without one the gate builds where ~/.cargo/config.toml sends every cargo of the host, the shared /root/.cargo-target, and one checkout's stale artifact fails another's gate (#58)."
    exit 2
  fi

  local py
  py=$(resolve_python "$worktree")
  worktree=$(abs_path "$py" "$worktree")
  if [ -z "$out_dir" ]; then
    out_dir="$worktree/build"
  fi
  out_dir=$(abs_path "$py" "$out_dir")
  if [ -n "$target_dir" ]; then
    target_dir=$(abs_path "$py" "$target_dir")
  fi

  local pr_json head_ref head_oid base_ref
  pr_json=$("$GH_BIN" pr view "$pr" -R "$REPO" --json number,headRefName,headRefOid,baseRefName,title) \
    || { echo "REFUSED: could not query PR #$pr via $GH_BIN"; exit 4; }
  IFS=$'\t' read -r head_ref head_oid base_ref < <(
    "$py" -c 'import json, sys; d = json.load(sys.stdin); print("\t".join([d.get("headRefName",""), d.get("headRefOid",""), d.get("baseRefName","")]))' <<<"$pr_json"
  )

  "$GIT_BIN" -C "$worktree" fetch -q origin || { echo "REFUSED: git fetch origin failed in $worktree"; exit 4; }
  if [ -n "$head_oid" ] && ! "$GIT_BIN" -C "$worktree" cat-file -e "${head_oid}^{commit}" 2>/dev/null; then
    if [ -n "$head_ref" ]; then
      "$GIT_BIN" -C "$worktree" fetch -q origin "$head_ref" 2>/dev/null || true
    fi
    if ! "$GIT_BIN" -C "$worktree" cat-file -e "${head_oid}^{commit}" 2>/dev/null; then
      "$GIT_BIN" -C "$worktree" fetch -q origin "pull/$pr/head" 2>/dev/null || true
    fi
  fi

  local main_sha head_sha
  main_sha=$("$GIT_BIN" -C "$worktree" rev-parse origin/main) || { echo "REFUSED: could not resolve origin/main"; exit 4; }
  if [ -n "$head_oid" ] && "$GIT_BIN" -C "$worktree" cat-file -e "${head_oid}^{commit}" 2>/dev/null; then
    head_sha=$("$GIT_BIN" -C "$worktree" rev-parse "${head_oid}^{commit}")
  elif [ -n "$head_ref" ] && "$GIT_BIN" -C "$worktree" rev-parse --verify "origin/$head_ref" >/dev/null 2>&1; then
    head_sha=$("$GIT_BIN" -C "$worktree" rev-parse "origin/$head_ref")
  else
    echo "REFUSED: could not resolve PR #$pr head commit (${head_oid:-$head_ref})"
    exit 4
  fi

  local union_file="$out_dir/gate-$pr.union"
  local manifest_file="$out_dir/manifest-$pr.json"

  if [ "$dry_run" -eq 1 ]; then
    echo "== land.sh gate --dry-run (PR #$pr) =="
    echo "pr:           #$pr ($head_ref -> ${base_ref:-main})"
    echo "worktree:     $worktree"
    echo "target_dir:   ${target_dir:-<unset>}"
    echo "out_dir:      $out_dir"
    echo "head_sha:     $head_sha"
    echo "main_sha:     $main_sha"
    echo "union_file:   $union_file"
    echo "manifest:     $manifest_file"
    echo "steps:"
    echo "  1. $GIT_BIN -C $worktree checkout --detach $main_sha"
    echo "  2. $GIT_BIN -C $worktree merge --no-ff $head_sha"
    echo "  3. write union commit + tree to $union_file"
    echo "  4. rm -rf $worktree/build/robot-{spec,rust,legacy} (the evidence of an earlier gate run, #322)"
    echo "  5. $py tools/regen.py --check"
    echo "  6. ${target_dir:+CARGO_TARGET_DIR=$target_dir }$HEAVY_BIN bash tools/gate.sh all"
    echo "  7. $py tools/manifest.py build --out $manifest_file"
    return 0
  fi

  mkdir -p "$out_dir"
  "$GIT_BIN" -C "$worktree" checkout -q --detach "$main_sha" || { echo "REFUSED: checkout detached $main_sha failed"; exit 4; }
  if ! "$GIT_BIN" -C "$worktree" merge --no-ff --no-edit -m "gate union: PR #$pr ($head_sha) on $main_sha" "$head_sha"; then
    "$GIT_BIN" -C "$worktree" merge --abort 2>/dev/null || true
    echo "REFUSED: merge conflict merging PR #$pr ($head_sha) onto origin/main ($main_sha)"
    exit 4
  fi

  local union_sha union_tree
  union_sha=$("$GIT_BIN" -C "$worktree" rev-parse HEAD)
  union_tree=$("$GIT_BIN" -C "$worktree" rev-parse 'HEAD^{tree}')
  cat > "$union_file" <<EOF
pr=$pr
head_ref=$head_ref
head_sha=$head_sha
main_sha=$main_sha
union_sha=$union_sha
union_tree=$union_tree
EOF

  local old removed=()
  for old in robot-spec robot-rust robot-legacy; do
    if [ -n "$worktree" ] && [[ $worktree == /* ]] && [ -e "$worktree/build/$old" ]; then
      rm -rf -- "$worktree/build/$old" && removed+=("build/$old")
    fi
  done
  if [ "${#removed[@]}" -gt 0 ]; then
    echo "evidence of an earlier gate run removed from the checkout: ${removed[*]} (#322)"
  fi

  local regen_rc=0
  (cd "$worktree" && "$py" tools/regen.py --check) || regen_rc=$?

  local gate_rc=0
  if [ -n "$target_dir" ]; then
    (cd "$worktree" && CARGO_TARGET_DIR="$target_dir" "$HEAVY_BIN" bash tools/gate.sh all) || gate_rc=$?
  else
    (cd "$worktree" && "$HEAVY_BIN" bash tools/gate.sh all) || gate_rc=$?
  fi

  local gate_log="$worktree/build/gate.log"
  local gate_result="MISSING"
  if [ -f "$gate_log" ]; then
    local last_line
    last_line=$(awk 'NF { line = $0 } END { print line }' "$gate_log")
    case "$last_line" in
      "== gate result: "*) gate_result="${last_line#== gate result: }" ;;
      *) gate_result="UNFINISHED" ;;
    esac
  fi

  local manifest_rc=0
  (cd "$worktree" && "$py" tools/manifest.py build --out "$manifest_file") || manifest_rc=$?

  local counts_summary="n/a"
  local checks_summary="none"
  if [ "$manifest_rc" -eq 0 ] && [ -f "$manifest_file" ]; then
    IFS=$'\t' read -r counts_summary checks_summary < <(
      "$py" - "$manifest_file" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
suites = []
for s in data.get("suites", []):
    name = s.get("name", "?")
    passed, tests, failed, skipped = s.get("passed"), s.get("tests"), s.get("failed"), s.get("skipped")
    if tests is None:
        suites.append(f"{name}=?")
    else:
        part = f"{name}={passed}/{tests}"
        if failed:
            part += f"({failed}F)"
        if skipped:
            part += f"({skipped}S)"
        suites.append(part)
checks = [f"{c.get('name', '?')}={c.get('status') or 'UNKNOWN'}" for c in data.get("checks", [])]
print((" ".join(suites) or "none") + "\t" + (" ".join(checks) or "none"))
PY
    )
  fi

  local overall="FAIL"
  if [ "$gate_result" = "PASS" ] && [ "$gate_rc" -eq 0 ] && [ "$regen_rc" -eq 0 ] && [ "$manifest_rc" -eq 0 ]; then
    overall="PASS"
  fi

  echo ""
  echo "== land.sh gate summary (PR #$pr) =="
  echo "pr:          #$pr ($head_ref)"
  echo "head_sha:    $head_sha"
  echo "main_sha:    $main_sha"
  echo "union_sha:   $union_sha"
  echo "union_tree:  $union_tree"
  echo "union_file:  $union_file"
  echo "gate_log:    $gate_log"
  echo "manifest:    $manifest_file"
  echo "regen:       $([ "$regen_rc" -eq 0 ] && echo PASS || echo "FAIL (rc=$regen_rc)")"
  echo "gate_result: $gate_result (rc=$gate_rc)"
  echo "result:      $overall"
  echo "tests:       $counts_summary"
  echo "checks:      $checks_summary"

  [ "$overall" = "PASS" ] || exit 1
}

cmd_ready() {
  local do_fetch=1
  while [ $# -gt 0 ]; do
    case "$1" in
      --no-fetch) do_fetch=0; shift ;;
      *) echo "REFUSED: unknown option for ready: $1"; exit 2 ;;
    esac
  done

  if [ "$do_fetch" -eq 1 ]; then
    "$GIT_BIN" -C "$REPO_ROOT" fetch -q origin || { echo "REFUSED: git fetch origin failed"; exit 4; }
  fi

  local pr_json py
  pr_json=$("$GH_BIN" pr list -R "$REPO" --state open --limit 100 \
    --json number,isDraft,headRefName,headRefOid,baseRefName,mergeable,files,title) \
    || { echo "REFUSED: gh pr list failed"; exit 4; }
  py=$(resolve_python "$REPO_ROOT")

  local py_script
  IFS= read -r -d '' py_script <<'PY' || true
import json, subprocess, sys

git_bin, repo_root = sys.argv[1], sys.argv[2]
prs = json.loads(sys.stdin.read() or "[]")
if not prs:
    print("no open pull requests")
    sys.exit(0)

D1_EXACT = {
    "tools/gate.sh",
    "tools/supervisor.py",
    "tools/status.py",
    "tools/validate_spec.py",
    "tools/compile_spec.py",
    "tools/gen_robot.py",
    "tools/obligations.py",
}
SENSITIVE_PREFIXES = ("rust/wallet/", "rust/crypto/", "rust/board/firmware/")


def is_d1(path: str) -> bool:
    return path in D1_EXACT or path == "python/specter_harness" or path.startswith("python/specter_harness/")


def is_sensitive(path: str) -> bool:
    return any(path.startswith(p) for p in SENSITIVE_PREFIXES)


def run_git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([git_bin, "-C", repo_root, *args], capture_output=True, text=True)


has_main = run_git("rev-parse", "--verify", "origin/main").returncode == 0


def mergeability(pr: dict) -> str:
    head_oid = pr.get("headRefOid") or ""
    head_ref = pr.get("headRefName") or ""
    if has_main:
        commit = None
        for ref in (f"{head_oid}^{{commit}}" if head_oid else "", f"origin/{head_ref}^{{commit}}" if head_ref else ""):
            if ref and run_git("rev-parse", "--verify", ref).returncode == 0:
                commit = ref
                break
        if commit is not None:
            res = run_git("merge-tree", "--write-tree", "origin/main", commit)
            if res.returncode == 0:
                return "MERGEABLE"
            if res.returncode == 1:
                return "CONFLICT"
    gh_state = (pr.get("mergeable") or "UNKNOWN").upper()
    if gh_state == "CONFLICTING":
        return "CONFLICT"
    return gh_state


prs.sort(key=lambda p: (bool(p.get("isDraft")), int(p.get("number", 0))))
print("| PR | state | head | base | vs origin/main | files | flags | title |")
print("|---|---|---|---|---|---:|---|---|")
for pr in prs:
    num = pr.get("number")
    state = "draft" if pr.get("isDraft") else "ready"
    head = (pr.get("headRefOid") or "")[:12] or "-"
    base = pr.get("baseRefName") or "-"
    merge = mergeability(pr)
    files = [f["path"] for f in (pr.get("files") or []) if isinstance(f, dict) and "path" in f]
    flags = []
    if any(is_d1(p) for p in files):
        flags.append("D1")
    if any(is_sensitive(p) for p in files):
        flags.append("SECOND-READER")
    flag_str = ", ".join(flags) if flags else "-"
    title = (pr.get("title") or "").replace("|", "/").strip()
    if len(title) > 72:
        title = title[:69] + "..."
    print(f"| #{num} | {state} | `{head}` | `{base}` | {merge} | {len(files)} | {flag_str} | {title} |")
PY
  "$py" -c "$py_script" "$GIT_BIN" "$REPO_ROOT" <<<"$pr_json"
}

case "${1:-}" in
  claim) shift; cmd_claim "$@" ;;
  merge) shift; cmd_merge "$@" ;;
  gate)  shift; cmd_gate "$@" ;;
  ready) shift; cmd_ready "$@" ;;
  *)     usage; exit 1 ;;
esac
