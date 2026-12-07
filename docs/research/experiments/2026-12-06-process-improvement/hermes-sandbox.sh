#!/bin/sh
# Runs a command with the whole host read-only. Made for `hermes -z`, whose one-shot mode
# bypasses every approval ("approvals are auto-bypassed", `hermes --help`, v0.22.2), and
# whose default toolset has a shell and file writes.
#
#   hermes-sandbox.sh <checkout> <command...>
#
# Inside: / is read-only (other lanes' worktrees included); /tmp is a scratch folder; the
# command's own state directory (~/.hermes: 5.9 GB) is a copy-on-write overlay whose upper
# layer is a scratch folder, so the real one is not written; the network stays open (the
# model provider is reached through it); the command starts in <checkout>.
# Outside: nothing changes. `git status` works; any write outside /tmp fails with
# "Read-only file system". Process isolation is not part of it (this bubblewrap, 0.9.0, has
# no --init): the command sees and can signal other processes, as before.
#
# Needs root (or user namespaces) and bubblewrap. Tested 2026-12-06 on ai-legion.
# Cleanup: delete $HERMES_SANDBOX_DIR when done (it holds the overlay's upper layer: logs,
# session files and anything the command wrote under ~/.hermes).
set -eu
[ $# -ge 2 ] || { sed -n '2,17p' "$0"; exit 2; }
checkout=$1
shift
S=${HERMES_SANDBOX_DIR:-$(mktemp -d /tmp/hermes-sandbox.XXXXXX)}
mkdir -p "$S/upper" "$S/work" "$S/tmp"
chmod 700 "$S"
state=${HERMES_HOME:-$HOME/.hermes}
[ -d "$state" ] || { echo "hermes-sandbox: no state directory at $state" >&2; exit 2; }
exec unshare -m --propagation private sh -c '
  mount -t overlay overlay -o lowerdir="'"$state"',upperdir="'"$S"'/upper,workdir="'"$S"'/work" "'"$state"'" \
      || { echo "hermes-sandbox: the overlay on '"$state"' failed" >&2; exit 97; }
  exec bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --bind "'"$S"'/tmp" /tmp \
       --bind "'"$state"'" "'"$state"'" --die-with-parent --new-session \
       --chdir "'"$checkout"'" -- env PYTHONDONTWRITEBYTECODE=1 "$@"' sandbox-sh "$@"
