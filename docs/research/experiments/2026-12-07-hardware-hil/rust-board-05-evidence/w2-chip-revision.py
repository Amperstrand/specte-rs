"""The revision of the chip, read through the debugger by the worker's own way (st-util and
gdb-multiarch on the bench host): nothing is written and the board is not halted or reset."""
import subprocess, sys
sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import hw_worker as w

NAME = "specte-rs#mission-20261209~est=5m~chip-revision"
print(w.labgrid("acquire", identity=NAME).strip()[-120:])
url = w.console_url()
print("console", url)
try:
    w.on_bench(f"nohup st-util --serial {w.STLINK} -n -p {w.GDB_PORT} >/dev/null 2>&1 </dev/null & sleep 2")
    out = w.on_bench(
        "gdb-multiarch -batch -ex 'target extended-remote localhost:%d' -ex 'p/x *(unsigned int*)0xE0042000'"
        " -ex 'p/x *(unsigned int*)0xE0042004' -ex 'p/x *(unsigned int*)0xE000ED00' -ex 'detach' 2>&1; pkill -f 'st-util --serial %s' || true" % (w.GDB_PORT, w.STLINK)
    )
    print(out.stdout[-500:])
finally:
    w.on_bench(f"pkill -f 'st-util --serial {w.STLINK}' || true")
r = subprocess.run([sys.executable, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools/console.py", "--port", url, "!identity"], capture_output=True, text=True)
print("console.py rc", r.returncode); print((r.stdout + r.stderr)[-900:])
print(w.labgrid("release", identity=NAME).strip()[-120:])
