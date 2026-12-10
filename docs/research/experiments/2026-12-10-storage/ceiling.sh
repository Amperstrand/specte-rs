# ceiling.sh: sourced by the scripts of this directory
# (`. "$(dirname "$0")/ceiling.sh"` from a script beside it).
#
# Since 2026-12-10 every build and every test of the lane runs under a memory ceiling
# (growth/README.md: a test binary grew to 19.9 GB and thrashed its host). A script that
# cannot have one refuses to run.
#
#   ceiling_needed          refuses (exit 2) unless a ceiling can be made here
#   under <mem> <cmd...>    the command under a ceiling of its own
#   ceiling_kept            false if a command ran without its ceiling: the run is no evidence
#
# $BOUNDED names the script that makes the ceiling ($HOME/specte-virt/lanes/bounded.sh).
# It is asked for and not trusted by its name: it must be the script that sets MemoryMax,
# and the scope it needs must be makeable here. bounded.sh falls back to running a command
# UNBOUNDED when the scope cannot be made, and says so on stderr. `under` reads that: in
# the shell of the script it ends it (exit 97); in a subshell of a pipe it keeps the fact,
# and `ceiling_kept`, at the end of the script, says that the run is no evidence.

ceiling_needed() {
  BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
  { [ -f "$BOUNDED" ] && grep -q 'MemoryMax=' "$BOUNDED"; } || {
    echo "REFUSED: \$BOUNDED ($BOUNDED) is not the script that puts a ceiling on a command (bounded.sh sets MemoryMax)" >&2
    exit 2
  }
  [ -d "/run/user/$(id -u)" ] || { echo "REFUSED: no user manager of this user: no ceiling can be made" >&2; exit 2; }
  XDG_RUNTIME_DIR="/run/user/$(id -u)" systemd-run --user --quiet --scope -- true 2> /dev/null || {
    echo "REFUSED: a scope cannot be made with the user manager (systemd-run --user --scope -- true fails): no ceiling here" >&2
    exit 2
  }
  CEILING_REFUSED=$(mktemp -t ceiling-refused-XXXXXX)
}

ceiling_kept() {
  if [ -s "$CEILING_REFUSED" ]; then
    echo "REFUSED: a command of this run had no ceiling, and the run is no evidence:" >&2
    sed 's/^/  /' "$CEILING_REFUSED" >&2
    return 1
  fi
  return 0
}

under() {
  local mem=$1 rc err
  shift
  err=$(mktemp -t ceiling-XXXXXX)
  BOUNDED_MEM=$mem "$BOUNDED" "$@" 2> "$err"
  rc=$?
  # what the command said on stderr, after it ended (the ceiling is read from it first)
  cat "$err" >&2
  if grep -q "UNBOUNDED" "$err"; then
    rm -f "$err"
    { echo "the ceiling was not applied to: $*"; } >> "$CEILING_REFUSED"
    echo "REFUSED: the ceiling was not applied to: $* (nothing more runs, and the run is no evidence)" >&2
    # in the shell of the script this ends it; in a subshell of a pipe the fact is kept
    [ "$BASHPID" = "$$" ] && exit 97
    return 97
  fi
  rm -f "$err"
  return $rc
}
