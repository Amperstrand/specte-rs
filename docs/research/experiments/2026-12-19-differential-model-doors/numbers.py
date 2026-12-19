"""The numbers of the record, read from the rows of the run: every family by what each
side answered, and the shortest case of each. `numbers.py <rows.jsonl>`, from the root of
the tree (it reads `tags()` of the orchestrator, as the run does)."""
import collections
import json
import sys

sys.path.insert(0, "tools/differential")
import orchestrator as o

rows = [json.loads(line) for line in open(sys.argv[1])]
new = [row for row in rows if row["kind"] in ("host_import_mnemonic", "host_backup")]
SHORT = {"error: Can't find matching app for this request:\n\n b'": "refused(b'", "error: Can't verify address with unknown index": "no-index",
         "error: User cancelled": "cancelled"}


def short(line):
    for a, b in SHORT.items():
        if line.startswith(a):
            return b
    return line


def same_key(row):
    return row["port"].get("after") == row["legacy"].get("after")


def show(title, counter):
    print("\n**", title)
    for key, count in sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        print("   %4d  %s" % (count, key))


for kind in ("host_import_mnemonic", "host_backup"):
    mine = [row for row in new if row["kind"] == kind]
    c = collections.Counter()
    for row in mine:
        c[(row.get("known", "parity"), row["verdict"], same_key(row))] += 1
    show(kind + ": family, verdict, same key after", c)

imp = [row for row in new if row["kind"] == "host_import_mnemonic"]
bac = [row for row in new if row["kind"] == "host_backup"]

c = collections.Counter()
for row in imp:
    tags = o.tags(dict(row["case"], cmd=row["kind"]))
    form = "digital" if "door:digital" in tags else "binary" if "door:binary" in tags else "text"
    valid = "words-valid" if "door:words-valid" in tags else "words-invalid" if "door:words-invalid" in tags else "-"
    c[(form, valid, "key before" if "words" in row["case"] else "no key")] += 1
show("host_import_mnemonic: the form of the request x the words x the key before", c)

c = collections.Counter()
for row in imp:
    if "door:words-valid" in o.tags(dict(row["case"], cmd=row["kind"])):
        c[(row["case"]["request"].count(" ") + 1, "key before" if "words" in row["case"] else "no key", row["port"].get("line"), short(row["legacy"].get("line")), row["port"].get("screen") == row["legacy"].get("screen"), row["port"].get("words") == row["legacy"].get("words"), same_key(row))] += 1
show("host_import_mnemonic: the valid words: count of words x key before x port line x device line x same screen x same words x same key after", c)

for name in ("import-other-forms", "door-routing-by-shape", "door-routing-by-word", "import-refused-text"):
    c = collections.Counter()
    for row in new:
        if row.get("known") != name:
            continue
        tags = o.tags(dict(row["case"], cmd=row["kind"]))
        form = "digital" if "door:digital" in tags else "binary" if "door:binary" in tags else "text"
        n = len(row["case"]["request"].encode())
        c[(row["kind"], form, "len %d" % n if form == "binary" else "", short(row["port"].get("line")), short(row["legacy"].get("line")), row["legacy"].get("screen") or "-", same_key(row))] += 1
    show(name + ": kind x form x (length) x port line x device line x device screen x same key after", c)

c = collections.Counter()
for row in bac:
    tags = o.tags(dict(row["case"], cmd=row["kind"]))
    c[("reaches the backup app" if "door:app" in tags else "no first word bip39:", "words-valid" if "door:words-valid" in tags else "words-invalid" if "door:words-invalid" in tags else "-",
       row["verdict"], row.get("known", "-"), short(row["legacy"].get("line")), row["legacy"].get("screen") or "-", same_key(row))] += 1
show("host_backup: reaches the app x words x verdict x family x device line x device screen x same key after", c)

print("\n** the shortest case of every family")
for name in ("import-answer", "import-refused-text", "import-other-forms", "door-routing-by-shape", "door-routing-by-word"):
    family = [row for row in new if row.get("known") == name]
    for form in ("text", "digital", "binary"):
        pick = [row for row in family if (("door:" + form) in o.tags(dict(row["case"], cmd=row["kind"])))]
        if not pick:
            continue
        row = min(pick, key=lambda r: len(r["case"]["request"]))
        p, d = row["port"], row["legacy"]
        print("\n%s [%s] %s id %d key before: %s\n   request %r\n   port   screen %r words %r line %r after %r\n   device screen %r words %r line %r after %r" % (
            name, form, row["kind"], row["id"], "yes" if "words" in row["case"] else "no", row["case"]["request"][:90],
            p.get("screen"), (p.get("words") or "")[:40], p.get("line")[:70], p.get("after"),
            d.get("screen"), (d.get("words") or "")[:40], d.get("line")[:70], d.get("after")))
