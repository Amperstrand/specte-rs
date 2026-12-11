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
#   left_running            what this run of this script left running: every process that
#                          carries the mark of the run in its environment. Call it alone,
#                          its answer kept in a variable (`LEFT=$(left_running)`): in a
#                          pipeline, the other commands of the pipeline carry the mark too.
#
# $BOUNDED names the script that makes the ceiling ($HOME/specte-virt/lanes/bounded.sh).
# It is asked for and not trusted by its name: it must be the script that sets MemoryMax,
# and the scope it needs must be makeable here. bounded.sh falls back to running a command
# UNBOUNDED when the scope cannot be made, and says so on stderr. `under` reads that: in
# the shell of the script it ends it (exit 97); in a subshell of a pipe it keeps the fact,
# and `ceiling_kept`, at the end of the script, says that the run is no evidence.

CEILING_REFUSED=
SPECTE_LANE_RUN=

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
  # the mark of this run: every process it starts carries it in its environment, a scope of
  # bounded.sh included, and `left_running` finds a process by it and by nothing else
  SPECTE_LANE_RUN="lane-$$-$(date +%s)-$RANDOM"
  export SPECTE_LANE_RUN
  # where a command without its ceiling is kept in mind: under the temporary directory
  # approved for the tools where there is one
  if [ -d /tmp/opencode ]; then TMPDIR=/tmp/opencode; fi
  CEILING_REFUSED=$(mktemp -t ceiling-refused-XXXXXX)
}

ceiling_kept() {
  if [ -n "$CEILING_REFUSED" ] && [ -s "$CEILING_REFUSED" ]; then
    echo "REFUSED: a command of this run had no ceiling, and the run is no evidence:" >&2
    sed 's/^/  /' "$CEILING_REFUSED" >&2
    rm -f "$CEILING_REFUSED"
    return 1
  fi
  rm -f "$CEILING_REFUSED"
  return 0
}

under() {
  local mem=$1 rc err unbounded=0
  shift
  err=$(mktemp -t ceiling-XXXXXX)
  BOUNDED_MEM=$mem "$BOUNDED" "$@" 2> "$err"
  rc=$?
  # bounded.sh says on stderr when it could not make the ceiling: read before the rest
  grep -q "runs UNBOUNDED" "$err" && unbounded=1
  # what the command said on stderr, after it ended
  cat "$err" >&2
  rm -f "$err"
  if [ "$unbounded" = 1 ]; then
    { echo "the ceiling was not applied to: $*"; } >> "$CEILING_REFUSED"
    echo "REFUSED: the ceiling was not applied to: $* (nothing more runs, and the run is no evidence)" >&2
    # in the shell of the script this ends it; in a subshell of a pipe the fact is kept
    [ "$BASHPID" = "$$" ] && exit 97
    return 97
  fi
  return $rc
}

# What this run left running. A process that carries the mark of the run in its environment
# was started by it, directly or not (a console, the loopback it serves, a simulator of the
# legacy), whatever its cgroup: the scopes of bounded.sh are siblings of the shell's, and
# other lanes run consoles and simulators with the same names. The shell that calls and its
# caller carry the mark too: they are left out. A process that ends while it is read is
# not there to be left running.
left_running() {
  local pid pids=""
  for pid in $(pgrep -u "$(id -u)" 2>/dev/null); do
    [ "$pid" = "$$" ] && continue
    [ "$pid" = "$PPID" ] && continue
    if tr '\0' '\n' 2>/dev/null < "/proc/$pid/environ" | grep -q -x "SPECTE_LANE_RUN=$SPECTE_LANE_RUN"; then
      pids="$pids $pid"
    fi
  done
  pids=${pids# }
  if [ -z "$pids" ]; then
    echo "nothing"
  else
    for pid in $pids; do ps -o pid=,etimes=,args= -p "$pid" 2>/dev/null | cut -c1-150; done
  fi
}
