#!/usr/bin/env python3
"""What the ledger says of each story, before and after the change of commit 1: `main` (its committed
ledger) against a tree where main has board/storage-seam merged and the change on top (the ledger
the tool writes there).  stories_before_after.py <the other tree>"""
import json, sys
from collections import OrderedDict
main = json.load(open("port/obligations.json"))
merged = json.load(open(sys.argv[1] + "/port/obligations.json"))
a, b = main["stories"], merged["stories"]
K = ("total", "on_a_stand_in", "in_the_gate", "in_the_nightly", "blind", "judged_by_the_story", "judged_elsewhere", "judged_nowhere")
print("stories: main %d | after %d" % (len(a), len(b)))
print("counts, before:", {k: main["counts"]["stories"][k] for k in K})
print("counts, after: ", {k: merged["counts"]["stories"][k] for k in K})
print("owed, before: %d (%d open, %d in course) | after: %d (%d open, %d in course)" % (
    main["counts"]["not_waived"], main["counts"]["open"], main["counts"]["in_course"],
    merged["counts"]["not_waived"], merged["counts"]["open"], merged["counts"]["in_course"]))
oa = OrderedDict((e["id"], e) for e in main["obligations"])
ob = OrderedDict((e["id"], e) for e in merged["obligations"])
added, closed = [i for i in ob if i not in oa], [i for i in oa if i not in ob]
print("obligations added: %d | closed: %d" % (len(added), len(closed)))
CARD = ("saved", "storage", "storage.write")


def short(r):
    card = ["%s `%s`" % (c, w) for k, c, w in r["rests_on"] if c in CARD]
    return "judged %-20s blind %d, card lines: %s" % (r["judged"], len(r["blind"]), "; ".join(card) or "none")


KEYS = ("judged", "blind", "rests_on", "cannot_see", "judged_elsewhere", "nowhere")
print("\n%-34s | %-78s | %s" % ("story", "before: main", "after: with #172 and the change"))
for sid in b:
    x, y = a.get(sid), b[sid]
    if x is None or any(x[k] != y[k] for k in KEYS):
        print("%-34s | %s | %s" % (sid, short(x) if x else "(no row)", short(y)))
print("\nthe obligations added, with what the tool says of them:")
for oid in added:
    e = ob[oid]
    print("  %-46s %s" % (oid, e.get("title", "")[:100]))
    for k in ("why", "evidence", "today"):
        if e.get(k):
            print("      %s: %s" % (k, (e[k] if isinstance(e[k], str) else "; ".join(map(str, e[k])))[:230]))
print("\nwho judges the lines of the card, after (a line of the ledger, and the stories it is named for):")
judges = OrderedDict()
for sid, r in b.items():
    for what, by in (r.get("judged_elsewhere") or {}).items():
        for line in by:
            if any(f in line for f in ("board/card/tests/card.rs", "test_sdcard.py", "tests/storage.rs", "crypto/src/lib.rs")):
                judges.setdefault(line, []).append("%s (`%s`)" % (sid, what))
for line, sids in judges.items():
    print("  %s" % line)
    print("      %d: %s" % (len(sids), ", ".join(sids)))
