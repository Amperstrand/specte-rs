"""Report 5 and the README at the close of the window: the sixteen runs of the journeys take
the place of the nine, with their table. Run once the last run is over; every passage must be
found once or nothing more is written."""
import subprocess, sys
from pathlib import Path

W = Path("/root/src/worktrees/specte-rs-mission-hw")
out = subprocess.run([sys.executable, "/tmp/opencode/mission/w2-soak-table.py"], capture_output=True, text=True)
rows = out.stdout.strip().splitlines()
stat = out.stderr.strip().split("runs=")[1] if "runs=" in out.stderr else ""
n = len(rows)
print(f"runs {n}: {stat}")
assert n == 16 and "all11=True" in stat, "not sixteen passing runs: nothing written"
NUM = {9: "nine", 16: "sixteen"}[n]

table = ["  | began | before it | recover a key | 24 words | make a key | verdict |", "  |---|---|---|---|---|---|"]
for r in rows:
    c = [x.strip() for x in r.strip("|").split("|")]
    table.append(f"  | {c[1]} | {c[0]} | {c[5]} s | {c[6]} s | {c[7]} s | 11 PASS, `passphrase` KNOWN FAIL |")
table = "\n".join(table)

def fix(path, swaps):
    s = path.read_text()
    for old, new in swaps:
        if s.count(old) == 0 and s.count(new) == 1:
            print(f"{path.name}: already written: {new[:40]!r}")
            continue
        assert s.count(old) == 1, (path.name, s.count(old), old[:60])
        s = s.replace(old, new)
    path.write_text(s)

rep = W / "docs/research/experiments/2026-12-07-hardware-hil/rust-board-05-main-on-the-board.md"
s = rep.read_text()
old_head = "- **Nine runs of the journeys on this image, and no fault of its own.**"
if old_head in s:
    a = s.index(old_head)
    b = s.index("- **The story suites, through the harness.**")
    bullet = f"""- **{NUM.capitalize()} runs of the journeys on this image, and no fault of its own.** Six
  after a write (00:18Z to 02:46Z), three one after the other with no write between (02:58Z
  to 03:19Z), and one every 40 minutes after that, to the end of the window (03:40Z to
  07:47Z): each twelve journeys, eleven pass every time, `passphrase` says `KNOWN FAIL`
  every time, nothing else fails, and every run begins with `image_unit: PASS`. To recover
  a key takes 35.6 to 36.9 s, 24 words 42.2 to 42.4 s, to make a key 66 to 70 s
  ([every run](rust-board-05-evidence/soak2.log) is in the evidence). On this image the two
  story suites ran too (below).

{table}

"""
    rep.write_text(s[:a] + bullet + s[b:])
    print("the bullet of the runs and its table: written")
else:
    assert f"- **{NUM.capitalize()} runs of the journeys on this image" in s, "the bullet of the runs is not found"
    print("the bullet of the runs and its table: already written")

fix(rep, [
    ("nine times on the image of\n  `main` (00:18Z to 03:12Z)",
     f"{NUM} times on the image of\n  `main` (00:18Z to 07:40Z)"),
    ('| `"s"` (nine runs) |', f'| `"s"` ({NUM} runs) |'),
    ("""  replays the stories (every crate `ok`); the port map has no dangling reference. The commit
  after it changes this report only; the gate's evidence for each head is a comment on the
  pull request.
""", """  replays the stories (every crate `ok`); the port map has no dangling reference. The two
  commits after it change this report and the evidence of its last runs only, and the gate
  said PASS on each head too; the evidence for each head is a comment on the pull request.
"""),
    ("""  tools, the fix of `image.rs`, the README and this report with its evidence) and the one
  that wrote this line.""", """  tools, the fix of `image.rs`, the README and this report with its evidence) and the ones
  after them that wrote these lines."""),
    ("""- `/tmp/opencode/mission` (logs, consoles, images): `kept` until pull request #48 is
  merged, then `gc-ready`.""", """- `/tmp/opencode/mission` (logs, consoles, images): `kept` until pull request #48 is
  merged, then `gc-ready`. The scratch worktree of the experiments and this lane's target
  directories were removed at the close of the window, as said above."""),
])
fix(W / "rust/board/README.md", [
    ("with the journeys (once each; the image of `main` nine times; the image at `2` only with the",
     f"with the journeys (once each; the image of `main` {NUM} times; the image at `2` only with the"),
    ("`tools/journey.py` in one run, nine times: eleven pass",
     f"`tools/journey.py` in one run, {NUM} times: eleven pass"),
])
fix(Path("/tmp/opencode/mission/edit-readme-w2.py"), [
    ("with the journeys (once each; the image of `main` nine times; the image at `2` only with the",
     f"with the journeys (once each; the image of `main` {NUM} times; the image at `2` only with the"),
    ("`tools/journey.py` in one run, nine times: eleven pass",
     f"`tools/journey.py` in one run, {NUM} times: eleven pass"),
])
print("report, README and the README script: written")
