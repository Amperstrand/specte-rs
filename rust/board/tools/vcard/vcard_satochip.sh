#!/bin/bash
# vcard_satochip.sh — a Satochip with no hardware, at the level a host sees a card: the applet
# in jCardSim, behind a vpcd slot that a pcscd of this run (a container) serves as a reader.
# A client of that pcscd gets what it gets with a card in a reader: a reader by name
# ("SatochipSim"), a card that comes and goes, the protocol of the slot. So the code of specte-rs
# that talks to the card of the bench (`PcscCard`, T=1 of its own on top of pcscd, the relay
# `satochip-tool serve --reader`) runs as it does there, with nothing on the bench touched.
#
#   vcard_satochip.sh up <applet version>      a factory-fresh card (0.14-0.2, 0.16-0.1, 0.16-0.2),
#                                              PIN and PUK of test material
#                                              set, the relay served on $VCARD_WORK/satochip.sock
#   vcard_satochip.sh fresh [<version>]        the card factory-fresh again, set up again, on the
#                                              same reader (another version: the chain comes up again)
#   vcard_satochip.sh readers | status | env   the readers of that pcscd; the card; the exports for a client
#   vcard_satochip.sh control <command>       a command to the bridge of the card (ping, unplug,
#                                              replug, cycle): the hands of the user
#   `fresh`, `control` and `down` are for the chain of this checkout, and `up` does not take
#   the chain of another: at a VCARD_WORK where one is recorded they refuse. And an `up` that
#   fails or is refused leaves nothing up: a start that failed is undone.
#   With VCARD_BENCH=1 the card is the one of the bench, under the lease of the labgrid place
#   vcard-satochip: the same commands, another card, of one applet (the card says which: `up`
#   with another version than that is refused and the place given back;
#   tools/labgrid/vcard-satochip/README.md). Before the card of the bench is stopped, started
#   again or touched, the coordinator is asked whether the place is still in the hands of
#   this chain.
#   vcard_satochip.sh down                     the relay, the bridge, its JVM, the container
#
# Environment: VCARD_SIM, the inputs (`simulator.jar`, `out/`, `src/PowerSimCli.java`, `vicc.py`,
# `Farm-sato-<version>/`: see `vcard_inputs.sh`); SATOCHIP_TOOL, the tool built; VCARD_WORK
# (default /tmp/specte-vcard: the socket of the relay needs a short path); VCARD_IMAGE
# (default specte-vcard-pcscd:1, built once from ubuntu:24.04 and its pcscd); VCARD_DRIVER (the
# vpcd driver of pcscd); VCARD_NETWORK (default none: the pcscd and the bridge of the chain
# in a network namespace of their own, so that nothing of it listens on the host; `host`:
# both on the network of the host, for where nsenter is not permitted); the four ports of the
# chain are in $VCARD_WORK/ports, 35963 and 35967..35969 in the namespace of it; VCARD_VICC_ARGS (more
# arguments of the bridge, as "--apdu-delay-ms 300": a card that is slow to answer).
#
# What is never done here: anything of the system pcscd (it serves the readers of the bench, and
# the container is started with `-i`: it does not scan for readers), and anything of another
# simulator of the host (processes are stopped by the pid this script wrote, nothing by name).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SIM="${VCARD_SIM:-$(cd "$HERE/../../../.." && pwd)/build/trusted-reader/sim}"
TOOL="${SATOCHIP_TOOL:-satochip-tool}"
WORK="${VCARD_WORK:-/tmp/specte-vcard}"
IMAGE="${VCARD_IMAGE:-specte-vcard-pcscd:1}"
DRIVER="${VCARD_DRIVER:-/usr/local/lib/pcsc/drivers/serial/libifdvpcd-amperstrand.so}"
NET="${VCARD_NETWORK:-none}"
ROOT="$(cd "$HERE/../../../.." && pwd)"
CONTAINER="specte-vcard-pcscd-$(printf '%s' "$WORK" | cksum | cut -d' ' -f1)"  # of its VCARD_WORK
# VCARD_BENCH=1: the card of the bench instead of a chain of this lane — the virtual Satochip of
# the labgrid place vcard-satochip (tools/labgrid/vcard-satochip): `up` takes the lease of the
# place and starts the card, `down` stops it and gives the place back; `fresh`, `control`,
# `readers`, `status` and `env` are the same. The same commands, the same relay, another card.
BENCH="${VCARD_BENCH:-0}"
PLACE=vcard-satochip                        # the place of the card of the bench
LANE_SOCKET="${VCARD_BENCH_PCSCD_SOCKET:-/run/pcscd-lane-vsatochip.comm}"  # the lane pcscd instance of that place
BENCH_UNIT=vcard-satochip.service           # the card: started under the lease, stopped with it
BENCH_CONTROL_PORT="${VCARD_BENCH_CONTROL_PORT:-36185}"  # the control port of that card, on 127.0.0.1
# (the two names of the place are said again by the test of the runner, with a socket of its own)
COORD="${LG_COORDINATOR:-127.0.0.1:20408}"  # the labgrid coordinator
PCSCD_SOCKET="$WORK/run/pcscd.comm"         # the pcscd the relay and the readers are on
[ "$BENCH" = 1 ] && PCSCD_SOCKET="$LANE_SOCKET"
[ -n "$SIM" ] && [ -n "$WORK" ] || { echo "VCARD_SIM and VCARD_WORK are not to be empty" >&2; exit 2; }
READER=SatochipSim
AID=5361746F43686970               # "SatoChip"
PIN=1234                           # test material: the card is a JVM of this run
PUK=1234567890123456

ensure_image() {  # the pcscd of the run, installed once (the first time needs the network, for
  # apt); after it, `up` starts in seconds and needs none. The image is built on the network of
  # the host: on some daemons the bridge of a build has no way out
  docker image inspect "$IMAGE" > /dev/null 2>&1 && return 0
  echo "build $IMAGE once: ubuntu:24.04 and its pcscd" >&2
  local dockerfile="FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq pcscd >/dev/null \
    && rm -rf /var/lib/apt/lists/*"
  if ! printf '%s\n' "$dockerfile" | docker build --network host -q -t "$IMAGE" - > /dev/null 2>&1; then
    if ! printf '%s\n' "$dockerfile" | docker build -q -t "$IMAGE" - > /dev/null 2>&1; then
      echo "the image $IMAGE could not be built (is the network of the host up to apt's mirrors?)" >&2
      exit 1
    fi
  fi
}

free_port() {  # a port free for a listener of the chain on the network of the host
  # (VCARD_NETWORK=host), in 21000..29999: below the range of
  # the ephemeral ports (32768-60999 here), where an outgoing connection of any process of
  # the host can take a port between this probe and the bind; once the slot of the pcscd lost
  # its port that way ("Address already in use"), and the reader never showed
  python3 - <<'PY'
import random, socket
for _ in range(500):
    port = random.randint(21000, 29999)
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.1", port))
    except OSError:
        continue
    finally:
        probe.close()
    print(port)
    break
PY
}
pid_of() { [ -f "$1" ] && cat "$1" 2>/dev/null || true; }
alive() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }
stop_pid() {  # a process of this script by its pid file, its children after it; and waited for,
  # so that what it held (a port, the slot) is free when the next one starts
  local pid; pid="$(pid_of "$1")"
  [ -n "$pid" ] || return 0
  local child gone
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do kill "$child" 2>/dev/null || true; done
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 40); do
    gone=yes
    alive "$pid" && gone=""
    for child in $(pgrep -P "$pid" 2>/dev/null || true); do alive "$child" && gone=""; done
    [ -n "$gone" ] && break
    sleep 0.25
  done
  alive "$pid" && kill -9 "$pid" 2>/dev/null || true
  rm -f "$1"
}

log_tail() { echo "--- $1:" >&2; tail -n "${2:-6}" "$1" >&2 || true; }

mine() {  # the chain at $WORK is this checkout's, or nothing's; said and 2 when it is another's
  # (as `up` refuses to take it and `down` to stop it): `fresh` resets that card, `control` is
  # the hands of the user on it
  local other; other="$(cat "$WORK/checkout" 2> /dev/null || true)"
  if [ -z "$other" ] || [ "$other" = "$ROOT" ]; then return 0; fi
  echo "a chain of another checkout ($other) is up at $WORK:" \
    "not this one's to touch; VCARD_WORK is the directory of this one" >&2
  return 2
}

lease_ours() {  # under VCARD_BENCH=1: the place is still in the hands of this chain. The
  # coordinator names who holds it (`acquired: <name>`); another name than the one this chain
  # took it under ($WORK/lease.identity), or none, says the lease is gone from this chain (the
  # coordinator started again, another lane since): the card of the bench is not this one's to
  # stop, to start again, or to touch, whatever the files at $WORK say; and no lease file, no
  # lease. The coordinator not answering: as before, nothing is asked of it.
  [ "$BENCH" = 1 ] || return 0
  [ -f "$WORK/lease" ] || { echo "no lease of $PLACE at $WORK: the card of the bench is not in the hands of this chain" >&2; return 2; }
  local who name shown
  name="$(cat "$WORK/lease.identity" 2> /dev/null)"
  [ -n "$name" ] || return 0
  shown="$(labgrid-client -x "$COORD" -p "$PLACE" show 2> /dev/null)" || return 0
  who="$(printf '%s\n' "$shown" | sed -n 's/^ *acquired: *//p' | head -n 1)"
  if [ -n "$who" ] && [ "$who" != "$name" ] && [[ "$who" != */"$name" ]]; then
    echo "the place $PLACE is not in the hands of this chain any more (acquired: $who; this chain took it as $name):" \
      "the card of the bench is not this one's to touch" >&2
    return 2
  fi
  return 0
}

bench_applet() {  # the applet the card of the bench says it is (the status of the tool:
  # `protocol 0.14, applet 0.2, …`): 0.14-0.2. The card is of one applet, that of its unit;
  # what `up` was asked for does not make it so
  "$TOOL" --socket "$WORK/satochip.sock" status 2> /dev/null \
    | sed -n 's/^status: protocol \([0-9]*\.[0-9]*\), applet \([0-9]*\.[0-9]*\),.*/\1-\2/p' | head -n 1
}

classes_of() {  # version -> the directory of the applet's classes and its class
  # Farm-sato-v<version>/: what vcard_inputs.sh built for that version
  local classes="$SIM/Farm-sato-v$1"
    [ -d "$classes/org/satochip/applet" ] || { echo "no applet of version $1 in $SIM (vcard_inputs.sh builds 0.14-0.2, 0.16-0.1, 0.16-0.2)" >&2; exit 2; }
  local applet=org.satochip.applet.CardEdge
  [ -f "$classes/org/satochip/applet/Satochip.class" ] && applet=org.satochip.applet.Satochip
  echo "$classes $applet"
}

ports() {  # the four ports of the chain, in $WORK/ports
  if [ "$NET" = none ]; then  # the namespace is the chain's: its ports are nobody else's
    # the driver of the slot takes VPCD and VPCD+1: the rest of the chain starts at VPCD+4
    printf 'VPCD=%s\nSIMP=%s\nSIMCTL=%s\nCTRL=%s\n' 35963 35967 35968 35969 > "$WORK/ports"
  else  # on the network of the host: below the range of the ephemeral ports, no two the same
    until [ -f "$WORK/ports" ] && [ "$(cut -d= -f2 "$WORK/ports" | sort -u | wc -l)" = 4 ]; do
      printf 'VPCD=%s\nSIMP=%s\nSIMCTL=%s\nCTRL=%s\n' "$(free_port)" "$(free_port)" "$(free_port)" "$(free_port)" > "$WORK/ports"
    done
  fi
  . "$WORK/ports"
}

in_chain() {  # a command in the network namespace of the chain (nothing of it on the host)
  [ -f "$WORK/netns" ] || { echo "no network namespace of the chain: is it up?" >&2; return 1; }
  nsenter --no-fork --net="$(cat "$WORK/netns")" -- "$@"
}

control() {  # a command to the control port of the bridge (ping, unplug, replug, fresh, cycle):
  # the first line of what it answered; nothing when the bridge does not answer. The port is
  # in the namespace of the chain (entered from the host), or on the host for the card of the
  # bench
  local port="${CTRL:-0}"
  local enter=()
  if [ "$BENCH" = 1 ]; then port="$BENCH_CONTROL_PORT"
  elif [ "$NET" = none ]; then enter=(nsenter --no-fork --net="$(cat "$WORK/netns")")
  fi
  "${enter[@]}" bash -c 'exec 3<>"/dev/tcp/127.0.0.1/$1" 2> /dev/null || exit 1
    printf "%s\n" "$2" >&3
    timeout 5 head -n1 <&3 || true' _ "$port" "$1"
}

start_card() {  # the bridge: the vpcd slot on VPCD, the JVM of the applet behind it
  local classes applet pid extra
  read -r classes applet <<<"$(classes_of "$1")"
  read -r -a extra <<<"${VCARD_VICC_ARGS:-}"
  [ -d "$classes" ] || { echo "no classes of the applet at $classes (vcard_inputs.sh)" >&2; exit 2; }
  if [ ! -f "$SIM/out/satochip/sim/PowerSimCli.class" ]; then
    javac -cp "$SIM/simulator.jar" -d "$SIM/out" "$SIM/src/PowerSimCli.java"
  fi
  local enter=()
  [ "$NET" = none ] && enter=(nsenter --no-fork --net="$(cat "$WORK/netns")")
  "${enter[@]}" setsid nohup python3 "$SIM/vicc.py" --vpcd-host 127.0.0.1 --vpcd-port "$VPCD" --sim-port "$SIMP" \
    --aid "$AID" --applet "$applet" --classdir "$classes/" \
    --java-cmd "java -cp $SIM/out:$SIM/simulator.jar satochip.sim.PowerSimCli" \
    --sim-control-port "$SIMCTL" --control-port "$CTRL" ${extra[@]+"${extra[@]}"} \
    > "$WORK/vicc.log" 2>&1 < /dev/null &
  pid=$!; echo "$pid" > "$WORK/vicc.pid"
  for _ in $(seq 1 80); do
    grep -q 'power control on' "$WORK/vicc.log" 2>/dev/null && return 0
    alive "$pid" || break
    sleep 0.5
  done
  log_tail "$WORK/vicc.log" 12
  echo "the bridge did not come up" >&2; exit 1
}

wait_reader() {  # the reader of the slot, as that pcscd lists it; 1 when there is no way to it
  local _
  for _ in $(seq 1 60); do
    if [ -S "$PCSCD_SOCKET" ] && PCSCLITE_CSOCK_NAME="$PCSCD_SOCKET" "$TOOL" readers 2>/dev/null | grep -q "^$READER"; then
      return 0
    fi
    if [ "$BENCH" != 1 ]; then
      docker ps --format '{{.Names}}' | grep -qx "$CONTAINER" || { echo "the pcscd container is gone:" >&2; docker logs --tail 12 "$CONTAINER" >&2 2>/dev/null; exit 1; }
      if docker logs "$CONTAINER" 2>&1 | grep -q 'Address already in use'; then
        echo "the pcscd did not get its port $VPCD: Address already in use" >&2
        return 1
      fi
    else
      systemctl is-active --quiet "$BENCH_UNIT" || { journalctl -u "$BENCH_UNIT" -n 8 --no-pager >&2 2>/dev/null; echo "the card of the bench is not running ($BENCH_UNIT)" >&2; return 1; }
    fi
    sleep 1
  done
  if [ "$BENCH" != 1 ]; then docker logs "$CONTAINER" 2>&1 | grep -E "$READER|vpcd|Address already" | tail -6 >&2; fi
  echo "the reader $READER did not show" >&2; return 1
}

start_relay() {
  local pid
  rm -f "$WORK/satochip.sock" "$WORK/relay.log"
  PCSCLITE_CSOCK_NAME="$PCSCD_SOCKET" setsid nohup "$TOOL" serve --reader "$READER" --socket "$WORK/satochip.sock" \
    > "$WORK/relay.log" 2>&1 < /dev/null &
  pid=$!; echo "$pid" > "$WORK/relay.pid"
  for _ in $(seq 1 40); do
    grep -q serving "$WORK/relay.log" 2>/dev/null && return 0
    alive "$pid" || break
    sleep 0.25
  done
  log_tail "$WORK/relay.log"; echo "the relay did not serve" >&2; exit 1
}

setup_card() { "$TOOL" --socket "$WORK/satochip.sock" setup --pin "$PIN" --puk "$PUK"; }

card_ready() {  # the relay on the card and the card answering: a few tries, as a bridge that just
  # started is attached to the slot of the pcscd a moment later
  local _
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    start_relay
    if "$TOOL" --socket "$WORK/satochip.sock" status > /dev/null 2>&1; then return 0; fi
    stop_pid "$WORK/relay.pid"
    sleep 1
  done
  log_tail "$WORK/relay.log"
  echo "the card behind the relay does not answer" >&2; exit 1
}

lease() {  # the lease of the place of the card of the bench (labgrid): the one way to that card.
  # Under the name it was taken with ($WORK/lease.identity): `down` gives back what `up` took,
  # whoever calls it.
  local name="${LG_USERNAME:-}"
  [ -f "$WORK/lease.identity" ] && name="$(cat "$WORK/lease.identity")"
  LG_USERNAME="${name:-vcard-satochip-$$}" labgrid-client -x "$COORD" -p "$PLACE" "$@"
}

bench_ready() {  # the control port of the card of the bench answering
  local _ answer
  for _ in $(seq 1 60); do
    answer="$(control ping)"
    [ "$answer" = "OK pong" ] && return 0
    sleep 0.5
  done
  journalctl -u "$BENCH_UNIT" -n 8 --no-pager >&2 2>/dev/null || true
  echo "the card of the bench did not answer on its control port" >&2; return 1
}

bench_up() {  # the card of the bench: the lease of its place, its unit started (a JVM is new:
  # the applet factory-fresh), the reader waited for, the card set up. `down` gives the place
  # back. One applet version, that of the card of the bench (VCARD_VERSION of its unit).
  local version="$1" other name
  mkdir -p "$WORK"
  command -v labgrid-client > /dev/null || { echo "no labgrid-client: the card of the bench is had through its lease" >&2; exit 2; }
  if [ -f "$WORK/lease" ]; then
    other="$(cat "$WORK/checkout" 2> /dev/null)"
    [ "$other" = "$ROOT" ] || { echo "a card of the bench held by another checkout ($other) at $WORK:" \
      "VCARD_WORK is the directory of this one" >&2; exit 2; }
    if lease_ours; then echo "already up: $WORK (the card of the bench)"; exit 0; fi
    rm -f "$WORK/lease" "$WORK/lease.identity" "$WORK/lease.log"   # a lease gone from this chain
  fi
  name="${LG_USERNAME:-vcard-satochip-$$}"
  if ! LG_USERNAME="$name" labgrid-client -x "$COORD" -p "$PLACE" acquire > "$WORK/lease.log" 2>&1; then
    log_tail "$WORK/lease.log" 3; echo "the place $PLACE is not to be had: another lane holds its lease" >&2; exit 1
  fi
  echo 1 > "$WORK/lease"; echo "$name" > "$WORK/lease.identity"
  started=1
  mkdir -p "$WORK/run"; echo "$version" > "$WORK/version"; echo "$ROOT" > "$WORK/checkout"
  bench_fresh "$version"
  have="$(bench_applet || true)"
  if [ "$have" != "$version" ]; then
    "$0" down > /dev/null 2>&1 || true   # the card stopped, the place given back
    started=""
    echo "the card of the bench is of applet ${have:-none it says}, not $version: another version is the chain of this lane (vcard_satochip.sh up $version)" >&2
    exit 2
  fi
}

bench_fresh() {  # the card of the bench factory-fresh again (a new JVM), set up again
  [ "$1" = "$(cat "$WORK/version" 2> /dev/null)" ] || { echo "the card of the bench is of one applet ($(cat "$WORK/version")): another version is the chain of this lane (vcard_satochip.sh up $1)" >&2; return 2; }
  stop_pid "$WORK/relay.pid"
  systemctl restart "$BENCH_UNIT"
  bench_ready || return 1
  wait_reader || return 1
  card_ready
  setup_card
}

card_up() {  # a factory-fresh card (its JVM is new) on the slot of the pcscd that is up
  stop_pid "$WORK/relay.pid"; stop_pid "$WORK/vicc.pid"
  rm -f "$WORK/vicc.log"
  start_card "$1"
  if ! wait_reader; then  # once more, with other ports: the pcscd may have lost its own
    echo "once more, with other ports" >&2
    stop_pid "$WORK/relay.pid"; stop_pid "$WORK/vicc.pid"
    rm -f "$WORK/vicc.log" "$WORK/ports"
    ports; pcscd_up
    start_card "$1"
    wait_reader
  fi
  card_ready
  setup_card
}

pcscd_up() {  # the pcscd of the run, its slot on VPCD
  local hex
  hex="$(printf '0x%04X' "$VPCD")"
  cat > "$WORK/vpcd.conf" <<EOF
FRIENDLYNAME     $READER
DEVICENAME       /dev/null:$hex
LIBPATH          $DRIVER
CHANNELID        $hex
EOF
  docker rm -f "$CONTAINER" > /dev/null 2>&1 || true
  rm -f "$WORK/run/pcscd.comm" "$WORK/run/pcscd.pub"
  ensure_image
  # `-i`: the pcscd of the container takes the one reader of vpcd.conf and scans for none
  docker run -d --name "$CONTAINER" --label ai-legion.lane=specte-trusted-reader --network "$NET" \
    -v "$WORK/run:/run/pcscd" -v "$WORK/vpcd.conf:/etc/vpcd.conf:ro" -v "$DRIVER:$DRIVER:ro" "$IMAGE" \
    pcscd -f -i --disable-polkit -c /etc/vpcd.conf > /dev/null
  if [ "$NET" = none ]; then
    echo "/proc/$(docker inspect -f '{{.State.Pid}}' "$CONTAINER")/ns/net" > "$WORK/netns"
  fi
}

# A start that fails after its first step is undone: an `up` that does not end with 0 leaves
# nothing running and gives back what it took. So a run that was refused (2) and one whose
# start failed read alike: nothing of it is up. `started` is set by `up` once it wrote a file
# of the chain or took the lease; nothing else of this script starts anything.
started=""
undo_start() {
  local rc=$?
  if [ "$rc" -ne 0 ] && [ -n "$started" ]; then "$0" down > /dev/null 2>&1 || true; fi
  exit "$rc"
}
trap undo_start EXIT

case "${1:-}" in
  up)
    version="${2:?an applet version: 0.14-0.2, 0.16-0.1, 0.16-0.2}"
    mine || exit 2   # as `down` refuses it: a chain at $WORK is its checkout's, its container running or not, on either card
    if [ "$BENCH" = 1 ]; then
      bench_up "$version"
      echo "up: $WORK (the card of the bench, under the lease of $PLACE)"
      "$TOOL" --socket "$WORK/satochip.sock" status; exit 0
    fi
    if [ -f "$WORK/vpcd.conf" ] && docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
      echo "already up: $WORK (vcard_satochip.sh fresh for a factory-fresh card)"; exit 0
    fi
    mkdir -p "$WORK/run"; ports; echo "$version" > "$WORK/version"; echo "$ROOT" > "$WORK/checkout"
    started=1
    pcscd_up
    card_up "$version"
    echo "up: $WORK"
    "$TOOL" --socket "$WORK/satochip.sock" status
    ;;
  fresh)
    # Another card, factory-fresh, on the same bridge and the same slot (`fresh` of the control
    # port: the applet is installed again, the slot ejected and attached again). The relay is
    # started again: the one before held the card that is gone. Another applet than the one
    # running is a new bridge, so the chain comes up again.
    [ -f "$WORK/vpcd.conf" ] || [ -f "$WORK/lease" ] || { echo "nothing is up" >&2; exit 3; }
    mine || exit 2   # the card that is reset is this checkout's
    if [ "$BENCH" = 1 ]; then
      lease_ours || exit 2
      bench_fresh "${2:-$(cat "$WORK/version")}" && "$TOOL" --socket "$WORK/satochip.sock" status
      exit $?
    fi
    docker ps --format '{{.Names}}' | grep -qx "$CONTAINER" || { echo "the pcscd container is not running" >&2; exit 3; }
    ports
    version="${2:-$(cat "$WORK/version" 2>/dev/null || echo 0.14-0.2)}"
    if [ "$version" != "$(cat "$WORK/version" 2>/dev/null)" ]; then
      "$0" down > /dev/null; exec "$0" up "$version"
    fi
    stop_pid "$WORK/relay.pid"
    answer="$(control fresh)" || answer=""   # a bridge that does not answer: the chain comes up again
    if [ "$answer" != "OK fresh" ]; then
      echo "the bridge did not answer \`fresh\` (${answer:-nothing}): the chain comes up again" >&2
      "$0" down > /dev/null; exec "$0" up "$version"
    fi
    sleep 2
    card_ready
    setup_card
    "$TOOL" --socket "$WORK/satochip.sock" status
    ;;
  readers)
    [ -f "$WORK/vpcd.conf" ] || [ -f "$WORK/lease" ] || { echo "nothing is up" >&2; exit 3; }
    PCSCLITE_CSOCK_NAME="$PCSCD_SOCKET" "$TOOL" readers
    ;;
  control)
    mine || exit 2   # the hands of the user on the card of this checkout's chain
    lease_ours || exit 2
    [ "$BENCH" = 1 ] || ports
    control "${2:?a command to the bridge: ping, unplug, replug, fresh, cycle}"
    ;;
  status)
    [ -f "$WORK/vpcd.conf" ] || [ -f "$WORK/lease" ] || { echo "nothing is up" >&2; exit 3; }
    "$TOOL" --socket "$WORK/satochip.sock" status
    ;;
  env)
    [ -f "$WORK/vpcd.conf" ] || [ -f "$WORK/lease" ] || { echo "nothing is up" >&2; exit 3; }
    echo "export PCSCLITE_CSOCK_NAME='$PCSCD_SOCKET'"
    echo "export SPECTE_VCARD_SOCKET='$WORK/satochip.sock'"
    echo "# the reader: $READER"
    ;;
  down)
    # a chain of another checkout at $WORK is not this one's to stop (as `up` refuses to take
    # it), be its container running or gone: a container that died takes no ownership with it
    mine || exit 2
    stop_pid "$WORK/relay.pid"; stop_pid "$WORK/vicc.pid"
    docker rm -f "$CONTAINER" > /dev/null 2>&1 || true
    if [ -f "$WORK/lease" ]; then  # the card of the bench: stopped, and the place given back
      if lease_ours; then
        systemctl stop "$BENCH_UNIT" 2> /dev/null || true
        lease release > /dev/null 2>&1 || echo "the place $PLACE was not given back:" \
          "LG_USERNAME=$(cat "$WORK/lease.identity" 2> /dev/null) labgrid-client -p $PLACE release" >&2
      else
        echo "the card was not stopped: only the files of that lease are dropped here" >&2
      fi
    fi
    rm -f "$WORK/vpcd.conf" "$WORK/ports" "$WORK/version" "$WORK/satochip.sock" "$WORK/netns" \
      "$WORK/checkout" "$WORK/lease" "$WORK/lease.log" "$WORK/lease.identity"
    echo "down: $WORK"
    ;;
  *)
    sed -n '2,36p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
