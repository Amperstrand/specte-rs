#!/usr/bin/env bash
# diag_oracle.sh — the diagnostic job of the legacy touch oracle, inside the guest (cwd: the
# checkout ci-jobvm.sh unpacked). Egress denied for the whole run (allow.run.list). No cargo
# unless `show` answered: the first part asks the simulator by hand.
#
# Why (2026-12-31, HP job touch-oracle-1): every `show` came back "the legacy simulator sent no
# payload" and the simulator's own stderr lived only in the VM. This job keeps it in the console:
#   1. touch_boot.py alone under the oracle's MicroPython, through a spawn like legacy_sim.py's
#      (cwd, environment): its stdout+stderr verbatim, whether it listened on 8787, its exit.
#   2. what that MicroPython calls a coroutine object, and its version.
#   3. the spawn path of touch_oracle.py (LegacySim) with the raw ack and raw events of every
#      command printed, then one `run` through the oracle itself and the tail of its log.
#   4. only when `show` answered: test_touch_oracle.py -v, then `touch.py check --legacy-touch`
#      over three hand-written cases with the first rows' verdicts.
# One receipt between DIAG-RECEIPT-BEGIN/END.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
t0=$(date +%s)
mkdir -p build
say() { echo "DIAG: $*"; }
ORACLE=$(cat /opt/legacy/CURRENT 2>/dev/null || echo /no/oracle)
ID=/opt/legacy/ORACLE-IDENTITY.json
if [ -f "$ID" ] && [ -x "$ORACLE/bin/micropython_unix" ]; then
  export SPECTER_LEGACY_ROOT="$ORACLE"
  say "oracle identity: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["commit"], d["micropython_unix_sha256"][:16])' "$ID") binary now: $(sha256sum "$ORACLE/bin/micropython_unix" | cut -c1-16)"
else
  say "oracle MISSING at $ORACLE: everything below is NOT_RUN"; ORACLE=missing
fi
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) user=$(id -un) head=$(git rev-parse HEAD 2>/dev/null || echo no-git) dirty=$(git status --porcelain 2>/dev/null | wc -l)"
python3 -m venv --system-site-packages .venv || say "venv failed"
PY=.venv/bin/python
say "python $($PY --version)"
# the vendored crates: tarballs beside the checkout, each unpacked beside its own lockfile
for t in vendor.tar rust/board/vendor.tar; do
  d=$(dirname "$t")/$(basename "$t" .tar)
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
PHRASE="abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
rc_boot=NOT_RUN
if [ "$ORACLE" != missing ]; then
  # 1. the entry script alone: the cwd is a fresh directory as legacy_sim.py makes it (the firmware
  #    stores below fs/ of its cwd), the environment is the one LegacySim.start() builds
  WD=$(mktemp -d /tmp/diag-boot.XXXXXX); mkdir -p "$WD/fs"
  ( cd "$WD" && SPECTER_LEGACY_ROOT="$ORACLE" SPECTER_NETWORK=regtest SPECTER_LEGACY_CODE=frozen \
      SPECTER_TOUCH_PHRASE="$PHRASE" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
      timeout -s KILL 30 "$ORACLE/bin/micropython_unix" "$OLDPWD/tools/differential/touch_boot.py" \
      > "$OLDPWD/build/diag-boot.log" 2>&1 ) &
  BOOTPID=$!
  sleep 18
  listening=$($PY -c 'import socket; s=socket.socket(); s.settimeout(2); print("yes" if s.connect_ex(("127.0.0.1", 8787)) == 0 else "no")')
  wait $BOOTPID; rc_boot=$?
  say "touch_boot.py alone: rc=$rc_boot (124 = killed at 30 s while serving; 1 = it died by itself) listening-on-8787-at-18s=$listening"
  echo "DIAG-BOOT-STDERR-BEGIN (stdout+stderr of touch_boot.py alone, first 120 lines)"
  head -120 build/diag-boot.log
  echo "DIAG-BOOT-STDERR-END"
  # 2. what this MicroPython calls a coroutine object
  say "micropython: $($ORACLE/bin/micropython_unix -c 'import sys
async def f():
    pass
print(sys.version, "| type(f()).__name__ =", type(f()).__name__)' 2>&1 | tr '\n' ' ')"
  # the layout facts, from the pinned tree when it carries LVGL's source (lv_btnm.c:165-250)
  f=$(find -L "$ORACLE" -name lv_btnm.c 2>/dev/null | head -1)
  if [ -n "$f" ]; then
    echo "DIAG-LVGL-BEGIN $f lv_btnm.c:165-250 and the btn_h/act_x/act_unit_w lines"
    sed -n '165,250p' "$f" | grep -nE "max_w|max_h|btn_h|act_x|act_unit_w|act_y|all_unit_w|unit_cnt|padding" | head -40
    echo "DIAG-LVGL-END"
    th=$(find -L "$ORACLE" -name lv_theme_night.c 2>/dev/null | head -1)
    [ -n "$th" ] && { echo "DIAG-LVGL-BEGIN $th (btnm bg style)"; grep -nE "style_btnm_bg|btnm.bg|body.padding.inner|body.padding.hor|body.padding.ver" "$th" | head -16; echo "DIAG-LVGL-END"; }
  else
    say "no lv_btnm.c under the oracle tree: the layout facts stay the design note's citations"
  fi
fi
# 3. the spawn path of the oracle, raw
rc_show=NOT_RUN
if [ "$ORACLE" != missing ]; then
  $PY - <<'PY' 2>&1 | cut -c1-1800
import json, sys, time
sys.path.insert(0, "tools/differential"); sys.path.insert(0, "python")
import touch_oracle as to
side = to.LegacyTouch(log_path="build/diag-sim.log")
side.start()
print("DIAG: oracle start gap=%s" % side.gap)
sim = side.sim

def raw(cmd, wait=2.0):
    try:
        ack = sim.gui.command(cmd, timeout=15)
    except Exception as e:
        ack = {"no-ack": repr(e)}
    out = []
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        ev = sim.gui.next_event(timeout=max(0.05, deadline - time.monotonic()))
        if ev is None:
            break
        out.append(ev)
    print("DIAG: CMD %s" % json.dumps(cmd)[:160])
    print("DIAG:   ACK %s" % json.dumps(ack)[:300])
    for ev in out:
        print("DIAG:   EV %s" % json.dumps(ev)[:1500])
    return out

shown = []
if sim is not None:
    raw({"cmd": "hello"})
    shown = raw({"cmd": "show", "mode": "input.passphrase", "template": "input", "state": "input.passphrase", "wallet": "vector"})
    raw({"cmd": "observe", "event": {"t": "poll"}, "step": 1})
    raw({"cmd": "touch", "phase": "down", "x": 240, "y": 760, "event": {"t": "down", "x": 240, "y": 760}, "step": 2})
    raw({"cmd": "touch", "phase": "up", "event": {"t": "up"}, "step": 3})
    print("DIAG: proc after the commands: %s" % sim.proc.poll())
    for mode, events in (("numeric.account", [{"t": "poll"}, {"t": "down", "key": "5", "at": "center"}, {"t": "up"}]),
                         ("derivation.input", [{"t": "down", "key": "\uf00c", "at": "center"}, {"t": "up"}, {"t": "poll"}]),
                         ("pin.enter", [{"t": "poll"}]), ("mnemonic.recover", [{"t": "poll"}])):
        began = time.monotonic()
        answer = side.run(mode, events, {"state": mode, "wallet": "vector"})
        brief = {k: answer.get(k) for k in ("unreachable", "at_step", "released_at", "clock") if k in answer}
        brief["steps"] = [s.get("step") for s in answer.get("trace") or []]
        brief["classes"] = [((s.get("screen") or {}).get("screen")) for s in answer.get("trace") or []]
        if answer.get("geometry"):
            brief["geometry_counts"] = {k: len(v) for k, v in answer["geometry"].items() if isinstance(v, list)}
            brief["pin_pad"] = answer["geometry"].get("pin_pad")
        print("DIAG: run %s %s -> %s (%.1f s)" % (mode, json.dumps(events)[:80], json.dumps(brief)[:700], time.monotonic() - began))
        if answer.get("trace") and answer["trace"][-1].get("widgets"):
            last = answer["trace"][-1]
            print("DIAG:   last step areas=%s pointer=%s on=%s" % (json.dumps(last["widgets"].get("areas"))[:200], json.dumps(last.get("pointer"))[:120], json.dumps(last.get("on"))[:120]))
side.stop()
print("DIAG: simulator log tail after stop: %s" % side.sim_tail(12))
open("build/diag-show", "w").write("ok" if any(isinstance(e, dict) and "step" in e for e in shown) else "no")
PY
  rc_show=$(cat build/diag-show 2>/dev/null || echo no)
  say "show answered a step: $rc_show"
fi
# 4. only when show answered
rc_tests=NOT_RUN; rc_check=NOT_RUN
if [ "$rc_show" = ok ]; then
  $PY tools/differential/test_touch_oracle.py -v > build/test_touch_oracle.log 2>&1; rc_tests=$?
  say "test_touch_oracle rc=$rc_tests $(grep -E '^Ran [0-9]+ tests' build/test_touch_oracle.log); $(tail -1 build/test_touch_oracle.log)"
  grep -E "^(FAIL|ERROR): " -A14 build/test_touch_oracle.log | grep -E "^(FAIL|ERROR): |Error|assert|File \"tools|skip" | cut -c1-400 | head -48 | sed 's/^/DIAG-DETAIL: /'
  cat > build/diag-cases.jsonl <<EOF
{"id": "diag-numeric", "cmd": "touch_seq", "v": 1, "mode": "numeric.account", "boot": {"state": "numeric.account", "wallet": "vector", "clock_ns": 0}, "events": [{"t": "poll"}, {"t": "down", "key": "5", "at": "center"}, {"t": "up"}, {"t": "poll"}]}
{"id": "diag-input", "cmd": "touch_seq", "v": 1, "mode": "input.passphrase", "boot": {"state": "input.passphrase", "wallet": "vector", "clock_ns": 0}, "events": [{"t": "poll"}, {"t": "down", "key": "q", "at": "center"}, {"t": "up"}, {"t": "poll"}]}
{"id": "diag-recover", "cmd": "touch_seq", "v": 1, "mode": "mnemonic.recover", "boot": {"state": "mnemonic.recover", "wallet": "vector", "clock_ns": 0}, "events": [{"t": "poll"}, {"t": "down", "key": "Q", "at": "center"}, {"t": "up"}, {"t": "poll"}]}
EOF
  tb0=$(date +%s)
  if (cd rust/board && cargo build --locked --offline -q --target x86_64-unknown-linux-gnu -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-touch.log"); then
    TOUCH=build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq
    say "touch_seq built in $(( $(date +%s) - tb0 )) s"
    tc0=$(date +%s)
    $PY tools/differential/touch.py check --driver "$TOUCH" --cases-file build/diag-cases.jsonl --legacy-touch \
        --sim-log build/diag-check-sim.log --out build/diag-rows.jsonl > build/diag-check.log 2> build/diag-check.err; rc_check=$?
    say "check --legacy-touch (3 cases) rc=$rc_check in $(( $(date +%s) - tc0 )) s: $(tr -d '\n' < build/diag-check.log | cut -c1-500)"
    echo "DIAG-CHECK-STDERR-BEGIN (first 60 lines)"; head -60 build/diag-check.err; echo "DIAG-CHECK-STDERR-END"
    $PY - <<'PY' 2>&1 | cut -c1-1600
import json
for line in open("build/diag-rows.jsonl"):
    row = json.loads(line)
    print("DIAG-ROW: %s %s verdict=%s compared=%s invariants=%s" % (row["id"], row["mode"], row["verdict"], row.get("compared_steps"), row.get("invariants")))
    if row.get("divergence"):
        print("DIAG-ROW:   divergence %s" % json.dumps(row["divergence"]))
    legacy = row.get("legacy") or {}
    if legacy.get("unreachable"):
        print("DIAG-ROW:   legacy unreachable %s" % json.dumps(legacy["unreachable"])[:700])
    for step in (legacy.get("trace") or [])[:6]:
        if step.get("unreachable"):
            print("DIAG-ROW:   step %s unreachable %s" % (step.get("step"), json.dumps(step["unreachable"])[:300]))
    print("DIAG-ROW:   world %s" % json.dumps(row.get("world"))[:900])
    port, leg = row.get("port") or {}, legacy
    if port.get("trace") and leg.get("trace"):
        p0, l0 = port["trace"][0], leg["trace"][0]
        print("DIAG-ROW:   step0 port event=%s screen.buttons=%s widgets.buttons=%s keys=%s" % (json.dumps(p0.get("event"))[:160], json.dumps((p0.get("screen") or {}).get("buttons"))[:300], json.dumps((p0.get("widgets") or {}).get("buttons"))[:300], json.dumps((p0.get("widgets") or {}).get("keys"))[:200]))
        print("DIAG-ROW:   step0 legacy event=%s screen.buttons=%s widgets.buttons=%s keys=%s" % (json.dumps(l0.get("event"))[:160], json.dumps((l0.get("screen") or {}).get("buttons"))[:300], json.dumps((l0.get("widgets") or {}).get("buttons"))[:300], json.dumps((l0.get("widgets") or {}).get("keys"))[:200]))
        print("DIAG-ROW:   step0 port said=%s | legacy said=%s" % (json.dumps(p0.get("said"))[:300], json.dumps(l0.get("said"))[:300]))
        print("DIAG-ROW:   geometry port keys=%s buttons=%s areas=%s" % (json.dumps((port.get("geometry") or {}).get("keys"))[:300], json.dumps((port.get("geometry") or {}).get("buttons"))[:200], json.dumps((port.get("geometry") or {}).get("areas"))[:200]))
        print("DIAG-ROW:   geometry legacy keys=%s buttons=%s areas=%s" % (json.dumps((leg.get("geometry") or {}).get("keys"))[:300], json.dumps((leg.get("geometry") or {}).get("buttons"))[:200], json.dumps((leg.get("geometry") or {}).get("areas"))[:200]))
PY
    echo "DIAG-CHECK-SIM-TAIL-BEGIN"; tail -30 build/diag-check-sim.log | cut -c1-300; echo "DIAG-CHECK-SIM-TAIL-END"
  else
    say "touch_seq build FAILED (offline)"; grep -E "^error|^Caused by|No such|failed to" build/cargo-touch.log | head -8 | sed 's/^/DIAG-DETAIL: /'
  fi
else
  say "tests and check NOT_RUN: show did not answer"
fi
say "elapsed $(( $(date +%s) - t0 )) s"
echo "DIAG-RECEIPT-BEGIN"
python3 - "$rc_boot" "$rc_show" "$rc_tests" "$rc_check" "$t0" <<'PY'
import hashlib, json, os, subprocess, sys, time
rc_boot, rc_show, rc_tests, rc_check, t0 = sys.argv[1:6]
def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None
def tail(p, n):
    try:
        return [l.rstrip("\n")[:300] for l in open(p, errors="replace") if l.strip()][-n:]
    except Exception:
        return None
rows = []
try:
    rows = [json.loads(l) for l in open("build/diag-rows.jsonl") if l.strip()]
except Exception:
    rows = []
print(json.dumps({
    "format": "specte-diff-fuzz-receipt/v1", "job": os.getenv("DIAG_JOB", "toracle-diag"), "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761, "specte_rs_issue": 442,
    "guest": {"host": subprocess.getoutput("hostname"), "user": subprocess.getoutput("id -un"), "nproc": os.cpu_count()},
    "oracle": {"identity": json.load(open("/opt/legacy/ORACLE-IDENTITY.json")) if os.path.exists("/opt/legacy/ORACLE-IDENTITY.json") else None},
    "port": {"head": subprocess.getoutput("git rev-parse HEAD 2>/dev/null"),
             "driver_sha256": sha("build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq")},
    "tool": {name: sha("tools/differential/" + name) for name in ("touch_boot.py", "touch_oracle.py", "test_touch_oracle.py", "touch.py")},
    "diagnosis": {"touch_boot_alone_rc": rc_boot, "boot_stderr_tail": tail("build/diag-boot.log", 40), "show_answered": rc_show,
                  "simulator_log_tail": tail("build/diag-sim.log", 30)},
    "tests": {"test_touch_oracle": rc_tests, "ran": next((l.strip() for l in open("build/test_touch_oracle.log") if l.startswith("Ran ")), None) if os.path.exists("build/test_touch_oracle.log") else None},
    "touch": {"check_rc": rc_check, "by_verdict": {v: sum(1 for r in rows if r.get("verdict") == v) for v in sorted({r.get("verdict") for r in rows})},
              "rows": [{"id": r["id"], "verdict": r.get("verdict"), "compared_steps": r.get("compared_steps"), "divergence": r.get("divergence"),
                        "legacy_unreachable": (r.get("legacy") or {}).get("unreachable")} for r in rows]},
    "not_run": [step for step, ok in (("test_touch_oracle", rc_tests != "NOT_RUN"), ("check --legacy-touch", rc_check != "NOT_RUN")) if not ok],
    "elapsed_s": int(time.time()) - int(t0),
    "egress": "denied for the whole run (allow.run.list)",
}, indent=1, sort_keys=True, default=str))
PY
echo "DIAG-RECEIPT-END"
