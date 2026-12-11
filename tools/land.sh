#!/bin/bash
# tools/land.sh: claim and merge at the integration point of specte-rs (#50), read in the call that acts.
#   tools/land.sh claim <body-file>
#     posts the claim only if the point is free; prints the comment id
#   tools/land.sh merge <claim-id> <pr>=<head>=<body-file>
#     refuses unless the last word on the point is that claim, then squash-merges
# Optional env:
#   SPECTE_REPO_ROOT   git checkout used to verify PR head (default: repo root of this script)
#   SPECTE_CLAIM_ID_FILE  if set, writes the posted claim comment id to this path
set -u
REPO=Amperstrand/specte-rs
POINT=50
REPO_ROOT="${SPECTE_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"

last_word() {
  gh api "repos/$REPO/issues/$POINT/comments" --paginate \
    --jq '.[] | select(.body | test("Claim of the integration point|[*][*]Released")) | "\(.created_at)\t\(.id)\t\(.body[0:160] | gsub("\n";" "))"' \
    | sort | tail -1
}

case "${1:-}" in
claim)
  BODY="${2:-}"; [ -s "$BODY" ] || { echo "no body"; exit 2; }
  L=$(last_word)
  case "$L" in *Claim\ of\ the\ integration\ point*) echo "REFUSED: the point is held: $L"; exit 3;; esac
  URL=$(gh issue comment "$POINT" -R "$REPO" --body-file "$BODY") || { echo "REFUSED: the comment was not posted"; exit 4; }
  CID="${URL##*-}"
  echo "claimed at $(date -u +%FT%TZ): comment $CID (the point was free: last word was $(echo "$L" | cut -c1-70))"
  if [ -n "${SPECTE_CLAIM_ID_FILE:-}" ]; then
    echo "$CID" > "$SPECTE_CLAIM_ID_FILE"
  fi
  ;;
merge)
  MYID="${2:-}"; shift 2
  L=$(last_word)
  case "$L" in *"$MYID"*) : ;; *) echo "REFUSED: the last word on the point is not claim $MYID: $L"; exit 3;; esac
  case "$L" in *Claim*) : ;; *) echo "REFUSED: the point was released: $L"; exit 3;; esac
  git -C "$REPO_ROOT" fetch -q origin
  IFS='=' read -r PR HEAD BODY <<<"${1:-}"
  H=$(git -C "$REPO_ROOT" rev-parse "origin/$(gh pr view "$PR" -R "$REPO" --json headRefName --jq .headRefName)")
  [ "$H" = "$HEAD" ] || { echo "REFUSED: #$PR head is $H, not $HEAD"; exit 4; }
  gh pr merge "$PR" -R "$REPO" --squash --delete-branch --match-head-commit "$HEAD" --body-file "$BODY" \
    && echo "merged #$PR at $(date -u +%T); compare the tree of main with the gated tree, then post the release with the comment id $MYID" \
    || { echo "MERGE FAILED: #$PR"; exit 5; }
  ;;
*) sed -n '2,9p' "$0"; exit 1;;
esac
