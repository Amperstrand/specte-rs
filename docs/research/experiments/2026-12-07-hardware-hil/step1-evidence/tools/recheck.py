import json
import sys
import board

seqs = []
steps = []
for name, count in (("runs/story-1.json", 1), ("runs/story-2.json", 1), ("runs/story-3.json", 2)):
    d = json.load(open(name))
    ev = [e for _, e in d["events"]]
    acks = [e for e in ev if e.get("event") == "ack" and e.get("cmd") in ("pin", "click", "screen")]
    screens = [e for e in ev if e.get("event") == "screen"]
    for i in range(count):
        steps.append((acks[i], screens[i], name))
for (ack, snap, name), (action, args, expect) in zip(steps, board.STORY):
    r = board.check(snap, expect)
    r.update(step={"cmd": action, **args}, ack_ok=ack.get("ok"), seq=snap.get("seq"), run=name, got=board.brief(snap))
    print(json.dumps(r, ensure_ascii=False))
    seqs.append(snap.get("seq"))
print(json.dumps({"seq_order": seqs, "monotonic_one_boot": seqs == sorted(seqs) and len(set(seqs)) == len(seqs)}))
