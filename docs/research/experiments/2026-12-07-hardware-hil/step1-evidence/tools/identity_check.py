import json, sys, time
sys.path.insert(0, "/tmp/opencode/hil-spike")
import direct


def ask(ser, line, secs=20):
    t0 = time.monotonic()
    ser.write(line.encode() + b"\n")
    got = {}
    while time.monotonic() - t0 < secs:
        for ev in direct.collect(ser, 0.3):
            if ev.get("event") in ("identity", "error") or ev.get("raw"):
                got = ev
                return ev, time.monotonic() - t0
    return got or {"event": "none"}, time.monotonic() - t0


def main():
    expected = json.load(open(sys.argv[1]))
    ser = direct.open_console()
    try:
        first, t1 = ask(ser, "!identity")
        second, t2 = ask(ser, "!identity")
        trees, t3 = ask(ser, "!identity /qspi /flash")
        gone, t4 = ask(ser, "!identity /qspi /flash /qspi/no-such-tree")
    finally:
        ser.close()
    fw_ok = first.get("firmware") == expected["firmware"]
    end_ok = (first.get("head_end"), first.get("tail_end")) == (expected["head_end"], expected["tail_end"])
    print(f"firmware matches the image file: {fw_ok} | ends match: {end_ok}")
    print(f"first call {t1:.2f} s, second call {t2:.2f} s, same answer both times: {first == second}")
    print("device:", first.get("device"), "| git:", first.get("git"))
    print("identity:", first.get("identity", "")[:16], "| firmware:", first.get("firmware", "")[:16])
    print(f"trees /qspi /flash ({t3:.2f} s): {len(trees.get('files', {}))} files, missing {trees.get('missing')}")
    for p, d in sorted(trees.get("files", {}).items()):
        print("   ", p, d[:12])
    print("trees identity differs from firmware identity:", trees.get("identity") != first.get("identity"))
    print(f"with a missing tree ({t4:.2f} s): missing {gone.get('missing')}")
    print("missing tree changes the value:", gone.get("identity") != trees.get("identity"))
    print("first event:", json.dumps(first)[:400])
    return 0 if fw_ok and end_ok and first == second else 1


if __name__ == "__main__":
    sys.exit(main())
