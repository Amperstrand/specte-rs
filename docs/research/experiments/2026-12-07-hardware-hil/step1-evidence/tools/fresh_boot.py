import ast
import json
import sys
import time
import board

LOG = "other-lane/f469-console.log"
raw = b""
events = []
banner = None
for line in open(LOG, "rb").read().split(b"\n"):
    if line[:19] < b"2026-12-07T13:07:00" or line[4:5] != b"-" or b" b'" not in line:
        continue
    chunk = ast.literal_eval(line.split(b" ", 1)[1].decode("ascii", "backslashreplace"))
    raw += chunk
    while b"\r\n" in raw:
        msg, raw = raw.split(b"\r\n", 1)
        if msg.startswith(b"[trace] console up"):
            banner = line[:19].decode()
        elif msg.startswith(b"{"):
            events.append(json.loads(msg))
acks = [e for e in events if e.get("event") == "ack" and e.get("cmd") in ("pin", "click")]
screens = [e for e in events if e.get("event") == "screen"]
seqs = [e.get("seq") for e in screens]
print(json.dumps({"banner": banner, "screen_seqs": seqs, "acks": [(a.get("cmd"), a.get("ok"), a.get("seq")) for a in acks]}))
steps = []
for action, args, expect in board.STORY:
    ack = next((a for a in acks if a.get("cmd") == action and (args.get("text") is None or True) and a not in [s[0] for s in steps]), None)
    scr = next((e for e in screens if e.get("seq") == ack.get("seq") + 1), None)
    steps.append((ack, scr))
ok = True
for (ack, scr), (action, args, expect) in zip(steps, board.STORY):
    r = board.check(scr, expect)
    ok = ok and r["pass"]
    print(json.dumps(dict(r, step={"cmd": action, **args}, ack_ok=ack.get("ok"), got=board.brief(scr)), ensure_ascii=False))
json.dump({"events": events}, open("runs/fresh-boot.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({"fresh_boot_all_steps_pass": ok}))
