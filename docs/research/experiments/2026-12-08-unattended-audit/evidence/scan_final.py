#!/usr/bin/env python3
"""Hint words that really are hints: a lone BIP-39 word sitting in the same list as the hint phrase."""
import json, re, sys
from collections import Counter
from pathlib import Path
W = set(w.strip() for w in Path(sys.argv[1]).read_text().split() if w.strip()); ONE = re.compile(r"^[a-z]{3,}$")
def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
def hints(d):
    n, words = 0, set()
    for v in d.values():
        if not isinstance(v, list): continue
        strs = [x for x in v if isinstance(x, str)]
        if not any("these words" in x for x in strs): continue
        for x in strs:
            if ONE.fullmatch(x) and x in W: n += 1; words.add(x)
    return n, words
def scan(root):
    by, words, files = Counter(), set(), Counter()
    for f in Path(root).rglob("*"):
        if not f.is_file() or f.suffix not in (".json", ".txt", ".log", ".md"): continue
        try: text = f.read_text(errors="replace")
        except OSError: continue
        docs = []
        if f.suffix == ".json":
            try: docs = [json.loads(text)]
            except ValueError: pass
        if not docs:
            for l in text.splitlines():
                if "these words" in l and "{" in l:
                    try: docs.append(json.loads(l[l.index("{"):]))
                    except ValueError: pass
        n = 0
        for d0 in docs:
            for d in walk(d0):
                if isinstance(d, dict):
                    k, ws = hints(d); n += k; words.update(ws)
        if n:
            kind = f.suffix.lstrip(".") ; by[kind] += n; files[f.name] += n
    return by, words, files
for name, root in [("story tool output build/stories", "/root/src/worktrees/specte-rs-hil-spike/build/stories"),
                   ("evidence step1", sys.argv[2] + "step1-evidence"), ("evidence step2", sys.argv[2] + "step2-evidence"),
                   ("evidence framebuffer, untracked", sys.argv[2] + "step2-framebuffer-evidence"),
                   ("raw captures /tmp/opencode/hil-spike", "/tmp/opencode/hil-spike"),
                   ("rust-board lane worktree", "/root/src/worktrees/specte-rs-rust-board/docs"),
                   ("shared checkout docs/research", "/root/rewrite/specte-rs/docs/research")]:
    if not Path(root).exists(): print(f"{name}: (absent)"); continue
    by, words, files = scan(root)
    print(f"{name}: {sum(by.values())} hint words, {len(words)} distinct, in {len(files)} files; by type {dict(by)}; top: {dict(files.most_common(4))}")
