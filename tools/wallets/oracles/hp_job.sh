#!/usr/bin/env bash
# The exploration of an upstream as one batch job, written to run anywhere a job VM runs:
# no network, no cargo, no root. Everything it needs is in one bundle (built once on a
# workstation by tools/wallets/oracles/bundle.sh) and everything it makes is written to one
# directory; how the bundle goes in and the results come out is the job's business, not this
# script's.
#
#   WB08_BUNDLE=<dir> WB08_OUT=<dir> tools/wallets/oracles/hp_job.sh [wallet ...]
#
# The bundle: python-3.12.tgz (a standalone CPython), wheelhouse/ (every wheel of the two
# upstreams' simulators, built for linux x86_64 and CPython 3.12), krux-tree.tgz and
# seedsigner-tree.tgz (the checkouts at their pins, with what their simulators import), and
# deb-libs/ (the shared objects of Debian 13's libzbar chain, which a stock image lacks: every
# oracle imports pyzbar; deb-libs/SOURCES.txt says what they are and whence).
# The Krux oracle runs embit as Krux pins it — vendor/embit of krux-tree.tgz, 0.8.1 — through
# PYTHONPATH (oracle_env below), not the wheelhouse's PyPI embit 0.8.0, which its venv is given
# only because the wheel of the pin is not one.
# The results: <out>/<wallet>-<setup>/{graph.json,journeys.jsonl,summary.json,report.md},
# <out>/stderr.log (what the oracles said on their stderr), <out>/SUMMARY.md.
#
#   WB08_JOBS      the oracles run at once (default 8: one process is one core while it boots)
#   WB08_DEPTH     the deepest state expanded (default 12)
#   WB08_MAX_STATES  no state is expanded once the exploration holds this many (default 5000,
#                  explore.py's own): the second pass of --verify replays every state once and
#                  is under no budget, so this bounds it
#   WB08_BUDGET    seconds before no state of a setup is expanded again (default 1500; the second
#                  pass of --verify is not under it)
#   WB08_TIMEOUT   seconds an oracle has to answer one input (default 60)
#   WB08_VERIFY    1 (the default): every shortest journey is replayed a second time
#   WB08_KEYS      the buttons of the device, by name
#   WB08_SETUPS    the setups explored, by name (default: every setup of the wallet)
#   WB08_WORK      where the bundle is unpacked (default: a new directory under $TMPDIR)
#   WB08_SDL       SDL_VIDEODRIVER for the oracles (default: unset: SDL takes the display it finds;
#                  `dummy` where there is no X at all — the screens are the same, 2027-01-02)
#   WB08_OPENCV    headless (= opencv-python-headless; job.sh sets it when WB08_XFREE=1), a package name, or unset
#                  (opencv-python): both wheels are in the wheelhouse — the full one's bundled Qt needs libGL and
#                  libxcb, which a stock Debian image has not (2027-01-02)
#   WB08_HYPOTHESES 1: at every open scan the explorer also offers prepared frames (--hypotheses: a PSBT for the
#                  loaded key, for another key, garbage, a high fee…; tools/wallets/oracles/hypotheses.py) — for the
#                  setups that hold a key, open a transaction scan with one, or start at Home (krux:sign, krux:home,
#                  seedsigner:home, seedsigner:key, seedsigner:sign) and nothing for login/disclaimer. The frames are
#                  built ONCE a wallet by its oracle's own interpreter from the bundle's tree (frames.py: the pin's embit;
#                  for krux vendor/embit, which the tree carries) into <out>/<wallet>-frames.json and named by id + sha256
#                  in every summary
#   WB08_FRAMES_PER_STATE how many frames one open scan is offered (default 6)
#
# A scope for ONE wallet is WB08_KEYS_KRUX, WB08_SETUPS_SEEDSIGNER, WB08_BUDGET_SEEDSIGNER,
# WB08_DEPTH_KRUX, WB08_MAX_STATES_SEEDSIGNER, ...: the variable that carries the wallet's name
# in upper case beats the one for every wallet, which beats the wallet's default. The depth,
# the budget and the state cap can also be ONE setup's: WB08_BUDGET_SEEDSIGNER_SIGN,
# WB08_DEPTH_SEEDSIGNER_SIGN, WB08_MAX_STATES_SEEDSIGNER_SIGN beat the wallet's.
# A run's whole time is at most the sum of the budgets plus the second passes: `--verify`
# replays every state's journey once and is under no budget (WB08_MAX_STATES bounds how many),
# so leave the VM's lifetime a margin.
#
# The setups — the inputs run before every journey; the root of the exploration is where they leave the device:
#   krux:login        PRESS, PRESS: the menu of the loader ("Load Mnemonic" opened)
#   krux:home         PRESS, PRESS, mnemonic: the review of the test mnemonic's words
#   krux:sign         PRESS, PRESS, mnemonic, Go, Load Wallet, Sign, PSBT, Load from camera: the open
#                     PSBT scan with the test key loaded — the sign flow is a frame away. It has to be a
#                     setup of its own: Krux's scans are one page (QRCodeCapture.qr_capture_loop) and so
#                     ONE state for the explorer whatever opened it, and the frames a scan is offered are
#                     chosen by the journey that reached it — the shortest, which from krux:home is the
#                     loader's "QR Code" (seed frames), never "Sign > PSBT" (run-3, 2027-01-02)
#   krux:disclaimer   nothing, on a device that has NOT acknowledged this version: the disclaimer
#                     page itself (its "I understand / Shutdown" menu is one PRESS away). The
#                     oracle runs `--acknowledged false`: until 2027-01-02 this setup ran
#                     acknowledged and its root was the login menu
#   seedsigner:home   nothing: Home
#   seedsigner:key    mnemonic: the test mnemonic entered by the upstream's own entry, at
#                     "Finalize Seed" (Done / BIP-39 Passphrase); Done is the key's menu
#   seedsigner:sign   mnemonic, Done, Scan transaction: the open scan for a transaction with
#                     the test key loaded — the sign flow is a frame away (a PSBT for the key,
#                     "Review details", the signed PSBT's QR)
#   With WB08_HYPOTHESES=1 the scans those setups reach are fed frames from the first depth on: krux:home
#   > Load Wallet > Sign > PSBT > Load from camera; krux:sign is that scan; seedsigner:key > Done > Scan
#   transaction; seedsigner:home > Scan; seedsigner:sign is that scan.
set -euo pipefail

: "${WB08_BUNDLE:?the directory of the bundle}"
: "${WB08_OUT:?the directory the results are written to}"
JOBS=${WB08_JOBS:-8}
DEPTH=${WB08_DEPTH:-12}
BUDGET=${WB08_BUDGET:-1500}
TIMEOUT=${WB08_TIMEOUT:-60}
VERIFY=${WB08_VERIFY:-1}
MAX_STATES_ALL=${WB08_MAX_STATES:-5000}
WORK=${WB08_WORK:-$(mktemp -d "${TMPDIR:-/tmp}/wb08.XXXXXXXX")}
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
[ -n "${WB08_SDL:-}" ] && export SDL_VIDEODRIVER=$WB08_SDL
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
BUNDLE=$(cd "$WB08_BUNDLE" && pwd)
mkdir -p "$WORK" "$WB08_OUT"
OUT=$(cd "$WB08_OUT" && pwd)
# the libzbar chain a stock image lacks (deb-libs/SOURCES.txt): pyzbar finds it through ctypes.util.find_library, which needs
# the unversioned libzbar.so beside libzbar.so.0 and binutils' ld — and the loader LD_LIBRARY_PATH
DEBLIBS="$BUNDLE/deb-libs/usr/lib/x86_64-linux-gnu"
case "${LD_LIBRARY_PATH:-}" in "$DEBLIBS"|"$DEBLIBS":*|*":$DEBLIBS"|*":$DEBLIBS":*) ;; *) [ -d "$DEBLIBS" ] && export LD_LIBRARY_PATH="$DEBLIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ;; esac

log() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$OUT/SUMMARY.md"; }

# ----------------------------------------------------------------------------- the unpack
if [ ! -x "$WORK/python/bin/python3.12" ]; then
  tar xzf "$BUNDLE/python-3.12.tgz" -C "$WORK"
  mv "$WORK"/cpython-3.12* "$WORK/python"
fi
PY="$WORK/python/bin/python3.12"
if [ ! -x "$WORK/krux-venv/bin/python" ]; then
  "$PY" -m venv "$WORK/krux-venv" "$WORK/ss-venv"
  case "${WB08_OPENCV:-}" in headless) OPENCV=opencv-python-headless ;; *) OPENCV="${WB08_OPENCV:-opencv-python}" ;; esac
  "$WORK/krux-venv/bin/pip" install -q --no-index --find-links "$BUNDLE/wheelhouse" embit uur numpy "$OPENCV" \
    "Pillow>=12.2.0,<13" pygame pyzbar pycryptodome PyQRCode "qrcode>=8.2,<9"
  "$WORK/ss-venv/bin/pip" install -q --no-index --find-links "$BUNDLE/wheelhouse" "embit==0.8.0" "Pillow==10.3.0" \
    "qrcode==8.0" pyzbar urtypes "pytest==7.4.2" pytest-mock
fi
for tree in krux seedsigner; do
  if [ -f "$BUNDLE/$tree-tree.tgz" ] && [ ! -d "$WORK/upstreams/$tree" ]; then
    mkdir -p "$WORK/upstreams" && tar xzf "$BUNDLE/$tree-tree.tgz" -C "$WORK/upstreams"
  fi
done
log "unpacked: $("$PY" --version), bundle $(du -sh "$BUNDLE" | cut -f1), work $WORK, jobs $JOBS, depth $DEPTH, budget ${BUDGET}s"

# ----------------------------------------------------------------------------- the setups
# The test mnemonic of the stories (a public vector, not a key).
PHRASE="abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
scoped() {  # $1 = the stem of a variable (WB08_BUDGET), $2 = a wallet, $3 = a setup or nothing: the setup's own value, else the wallet's, else the one for every wallet, else empty
  local v
  if [ -n "${3:-}" ]; then
    v=$(printenv "${1}_${2^^}_${3^^}") || true
    [ -z "$v" ] || { echo "$v"; return; }
  fi
  v=$(printenv "${1}_${2^^}") || true
  [ -n "$v" ] || v=$(printenv "$1") || true
  echo "$v"
}
setup_cmds() {  # $1 = wallet, $2 = setup -> a JSON list of the inputs run before every journey
  case "$1:$2" in
    krux:disclaimer) echo "[]" ;;
    krux:login) echo '[{"cmd":"button","value":"PRESS"},{"cmd":"button","value":"PRESS"}]' ;;
    krux:home) echo "[{\"cmd\":\"button\",\"value\":\"PRESS\"},{\"cmd\":\"button\",\"value\":\"PRESS\"},{\"cmd\":\"mnemonic\",\"value\":\"$PHRASE\"}]" ;;
    krux:sign) echo "[{\"cmd\":\"button\",\"value\":\"PRESS\"},{\"cmd\":\"button\",\"value\":\"PRESS\"},{\"cmd\":\"mnemonic\",\"value\":\"$PHRASE\"},{\"cmd\":\"click\",\"text\":\"Go\"},{\"cmd\":\"click\",\"text\":\"Load Wallet\"},{\"cmd\":\"click\",\"text\":\"Sign\"},{\"cmd\":\"click\",\"text\":\"PSBT\"},{\"cmd\":\"click\",\"text\":\"Load from camera\"}]" ;;
    seedsigner:home) echo "[]" ;;
    seedsigner:key) echo "[{\"cmd\":\"mnemonic\",\"value\":\"$PHRASE\"}]" ;;
    seedsigner:sign) echo "[{\"cmd\":\"mnemonic\",\"value\":\"$PHRASE\"},{\"cmd\":\"click\",\"text\":\"Done\"},{\"cmd\":\"click\",\"text\":\"Scan transaction\"}]" ;;
    *) echo "" ;;
  esac
}
setups_of() {  # the setups of a wallet, in the order they are explored
  case "$1" in
    krux) echo "sign login home disclaimer" ;;
    seedsigner) echo "home key sign" ;;
    *) echo "" ;;
  esac
}
keys_of() {  # the buttons of the device, by name
  case "$1" in
    krux) echo "PRESS,KEY1,KEY2,PRESS_LONG,KEY1_LONG,KEY2_LONG" ;;
    seedsigner) echo "UP,DOWN,LEFT,RIGHT,PRESS,KEY1,KEY2,KEY3" ;;
    *) echo "PRESS,KEY1,KEY2" ;;
  esac
}
oracle_opts() {  # $1 = wallet, $2 = setup -> the options of the oracle that depend on the setup
  case "$1:$2" in
    krux:disclaimer) echo "--acknowledged false" ;;   # the disclaimer is the root of this exploration
    *) echo "" ;;
  esac
}
oracle_cmd() {  # $1 = wallet, $2 = setup -> the command line of its oracle, to the end
  local opts
  opts=$(oracle_opts "$1" "$2")
  case "$1" in
    krux) echo "$WORK/krux-venv/bin/python $HERE/krux_oracle.py regtest --frontend=krux --krux $WORK/upstreams/krux $opts" ;;
    seedsigner) echo "$WORK/ss-venv/bin/python $HERE/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner $WORK/upstreams/seedsigner $opts" ;;
    *) echo "" ;;
  esac
}
oracle_env() {  # $1 = wallet -> explore.py's --env options: the variables of the oracle's process (the command line itself is run as given)
  case "$1" in
    # Krux runs embit as it pins it, editable from vendor/embit (pyproject.toml [tool.uv.sources]; uv.lock: 0.8.1; the
    # firmware ships that tree, Dockerfile) and so does its simulator, whose venv `uv sync` makes. The wheelhouse can
    # only offer PyPI's 0.8.0, under which "Sign to QR code" dies (AttributeError: 'InputScope' object has no attribute
    # 'required_time_locktime', 2027-01-02): the pin's tree, which krux-tree.tgz carries, goes first on the oracle's path.
    # The frames need nothing (frames.py takes vendor/embit by itself); SeedSigner's venv embit 0.8.0 IS its pin.
    krux) printf -- '--env\nPYTHONPATH=%s/upstreams/krux/vendor/embit/src\n' "$WORK" ;;
    *) printf '\n' ;;
  esac
}

# ----------------------------------------------------------------------------- the runs
WALLETS=${*:-krux}
CODE=0
for wallet in $WALLETS; do
  [ -n "$(oracle_cmd "$wallet" "")" ] || { log "no oracle for $wallet: skipped"; continue; }
  SETUPS=$(scoped WB08_SETUPS "$wallet")
  KEYS=$(scoped WB08_KEYS "$wallet")
  HYP=$(scoped WB08_HYPOTHESES "$wallet")
  ENVS=$(oracle_env "$wallet")
  for setup in ${SETUPS:-$(setups_of "$wallet")}; do
    CMDS=$(setup_cmds "$wallet" "$setup")
    [ -n "$CMDS" ] || continue
    CMD=$(oracle_cmd "$wallet" "$setup")
    NAME="$wallet-$setup"
    WALLET_DEPTH=$(scoped WB08_DEPTH "$wallet" "$setup")
    WALLET_BUDGET=$(scoped WB08_BUDGET "$wallet" "$setup")
    MAX_STATES=$(scoped WB08_MAX_STATES "$wallet" "$setup")
    log "explore $NAME: start$(case "$wallet:$setup" in krux:sign|krux:home|seedsigner:home|seedsigner:key|seedsigner:sign) [ "${HYP:-${WB08_HYPOTHESES:-0}}" = 1 ] && printf ', hypotheses on (%s frames a scan)' "${WB08_FRAMES_PER_STATE:-6}" ;; esac)"
    ARGS=(--out "$OUT/$NAME" --jobs "$JOBS" --depth "${WALLET_DEPTH:-$DEPTH}" --budget "${WALLET_BUDGET:-$BUDGET}" --timeout "$TIMEOUT"
          --max-states "${MAX_STATES:-$MAX_STATES_ALL}" --keys "${KEYS:-$(keys_of "$wallet")}" --stderr "$OUT/stderr.log" --setup "$setup=$CMDS")
    [ "$VERIFY" = 1 ] && ARGS+=(--verify)
    # the hypotheses where a key is at hand or Home is the root; the frames are built once a wallet (the first
    # setup builds <out>/<wallet>-frames.json, the next ones load it)
    case "$wallet:$setup" in krux:sign|krux:home|seedsigner:home|seedsigner:key|seedsigner:sign)
      [ "${HYP:-${WB08_HYPOTHESES:-0}}" = 1 ] && ARGS+=(--hypotheses --frames "$OUT/$wallet-frames.json" --frames-per-state "${WB08_FRAMES_PER_STATE:-6}") ;;
    esac
    set +e
    # shellcheck disable=SC2086  # CMD is a command line, ENVS is explore.py's --env options
    "$PY" "$HERE/explore.py" "${ARGS[@]}" $ENVS --cmd $CMD 2>&1 | grep -v "pygame community" | tail -2 | tee -a "$OUT/SUMMARY.md"
    RC=${PIPESTATUS[0]}
    set -e
    [ "$RC" = 0 ] || { CODE=1; log "explore $NAME: exit $RC"; }
    log "explore $NAME: done ($OUT/$NAME)"
  done
done
log "end: exit $CODE"
exit "$CODE"
