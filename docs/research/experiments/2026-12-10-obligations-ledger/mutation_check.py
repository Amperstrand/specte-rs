"""Mutation check (lane obligations): each mutation of tools/obligations.py must make tools/test_obligations.py fail.

Run from the root of the tree:  .venv/bin/python docs/research/experiments/2026-12-10-obligations-ledger/mutation_check.py
The file is written back after each mutation and the restore is checked by hash; one at a time, never two."""
import hashlib
import subprocess
import sys
from pathlib import Path

p = Path("tools/obligations.py")
keep = p.read_text(encoding="utf-8")
sha = hashlib.sha256(keep.encode()).hexdigest()
MUTATIONS = {
    "transition_peripheral joined by spaces (the bug)": (
        '''    for field in ("from", "to", "push", "pipeline"):
        need = peripheral(str(t.get(field) or ""))
        if need:
            return need
    return None''',
        '''    return peripheral(" ".join(str(t.get(k) or "") for k in ("from", "to", "push", "pipeline")))'''),
    "the journal keeps the prefix the crate prints": (
        '''    lines = [l[len("stand-in\\t"):] for l in''', '''    lines = [l for l in'''),
    "--check never fails": (
        '''    if args.check:
        stale =''', '''    if False:
        stale ='''),
    "a waiver needs no reason": (
        '''            if not note.get("reason") or not note.get("who"):''', '''            if False:'''),
    "a command is known by its id only": (
        '''    return {c for c in commands if c in words or ((commands[c].get("prefix") or "(")[:1] != "(" and commands[c]["prefix"] in words)}''',
        '''    return {c for c in commands if c in words}'''),
    "outcomes written by hand are believed": (
        '''            if said:
                raise Refused(f"run {run['id']!r}: its outcomes are read from its record; none is written by hand")''',
        '''            pass'''),
    "a run vouches for what its record never judged": (
        '''            elif not run.get("results") and (said.get("passed") == "all" or sid in said.get("passed", [])):''',
        '''            elif True:'''),
    "any step of the story judges the stand-in, not the one the journal names": (
        '''               for i in steps.get(sid, {}).get(s, ("setup",))] for s in rests]''',
        '''               for i in list(steps.get(sid, {}).get(s, ("setup",))) + [k for k, st in enumerate(story["steps"]) if st.get("action") == "host"]]
               for s in rests]'''),
    "a stand-in is judged by its strongest step": (
        '''        level = [HOW[min(LEVEL[lv] for _, lv in a)] for a in at]''',
        '''        level = [HOW[max(LEVEL[lv] for _, lv in a)] for a in at]'''),
    "what a stand-in is does not matter: the panel's text is judged as the answer": (
        '''    if call in SHOWN_BY:
        return shown''',
        '''    if False and call in SHOWN_BY:
        return shown'''),
    "a step that is no request judges the answer the host is given": (
        '''    return answered if step.get("action") == "host" else 0''',
        '''    return answered'''),
    "`error: User cancelled` judges the computation": (
        '''                    and not (name == "response" and expect[name] in FIXED_ANSWERS)), default=0)''',
        '''                    ), default=0)'''),
    "a stand-in that is both is judged by the weaker": (
        '''        return max(answered if step.get("action") == "host" else 0, shown)''',
        '''        return 0'''),
    "a stand-in the tool cannot read is judged anyway": (
        '''    if unread:
        raise Refused("the journal has a stand-in''',
        '''    if False:
        raise Refused("the journal has a stand-in'''),
    "the step that judges a stand-in most is the one that judges it least": (
        '''        seen = [HOW[max(LEVEL[lv] for _, lv in a)] for a in at]''',
        '''        seen = [HOW[min(LEVEL[lv] for _, lv in a)] for a in at]'''),
    "a placeholder no step sees is not blind": (
        '''        blind = [s for s, sv in zip(rests, seen) if sv == "nothing" and s in cannot_see]''',
        '''        blind = []'''),
    "the journal names a step the story has not": (
        '''        if any(isinstance(i, int) and i >= len(story["steps"]) for ss in steps.get(sid, {}).values() for i in ss):''',
        '''        if False:'''),
    "the journal's step is believed": (
        '''        if here != word:
            raise Refused(f"{notes['journal']}: step {at} of {sid}''',
        '''        if False:
            raise Refused(f"{notes['journal']}: step {at} of {sid}'''),
    "a journal of five columns is read": (
        '''        if len(cols) != 6:
            raise Refused(f"{path}:{i}: a line of the journal has six columns''',
        '''        if len(cols) not in (5, 6):
            raise Refused(f"{path}:{i}: a line of the journal has six columns'''),
    "the request of the step is not written in the journal": (
        '''        rows.append("\\t".join([story, step, kind, call, what, asked.get((story, int(step)), "-") if step.isdigit() else "-"]))''',
        '''        rows.append(line)'''),
    "the headline counts every story resting on a stand-in as one of the gate": (
        '''in_the_gate=sum(bool(r["rests_on"]) and r["tiers"]["A"] == "pass" for r in story_rows.values()),''',
        '''in_the_gate=sum(bool(r["rests_on"]) for r in story_rows.values()),'''),
    "a registry follow-up the note does not name is dropped": (
        '''        if f.startswith("EXP-") and not any(d["registry"] and d["registry"] in f for d in notes["divergences"]):''',
        '''        if False and f.startswith("EXP-") and not any(d["registry"] and d["registry"] in f for d in notes["divergences"]):'''),
    "the registry is cited without its line": (
        '''            evidence = [f"{REGISTRY}:{find_line(root / REGISTRY, div['registry'])}"]''',
        '''            evidence = [REGISTRY]'''),
    "a divergence that cites nothing is owed with no evidence": (
        '''        if not evidence:
            raise Refused(f"divergence {div['id']!r}: it cites nothing''',
        '''        if False:
            raise Refused(f"divergence {div['id']!r}: it cites nothing'''),
    "a closed divergence says neither who closed it nor on what": (
        '''        if div["status"] == "closed" and (not div.get("closed_by") or not div.get("evidence")):''',
        '''        if False:'''),
    "an invariant with no proof listed is read": (
        '''        if not proofs or proofs == [""]:
            raise Refused(f"invariant {inv['id']!r}: its proof''',
        '''        if False:
            raise Refused(f"invariant {inv['id']!r}: its proof'''),
    "a proof that covers in part leaves the invariant open": (
        '''        elif inv.get("partial"):''',
        '''        elif False:'''),
    "a transition is cited in the block of another state": (
        '''        if f'"from": {quoted(t.get("from"))}' not in lines[i]:
            continue''',
        '''        if False:
            continue'''),
    "a click on toggle serves nothing": (
        '''(t.get("do"), t.get("arg")) == ("click", "toggle")))''',
        '''False))'''),
    "a pass with the recorded wallet makes a story genuine": (
        '''        elif any(tiers[k] == "pass" and k in real for k in "BCD"):''',
        '''        elif any(tiers[k] == "pass" for k in "BCD"):'''),
    "two runs of one tier on one day are read": (
        '''    if twice:
        raise Refused("two runs of one tier''',
        '''    if False and twice:
        raise Refused("two runs of one tier'''),
    "the latest run is the last written": (
        '''    runs.sort(key=lambda r: (r["date"], r["tier"]))''',
        '''    pass'''),
    "a run without its fields is read": (
        '''        if lacking:
            raise Refused(f"run {run.get('id', '?')!r}: it lacks''',
        '''        if False:
            raise Refused(f"run {run.get('id', '?')!r}: it lacks'''),
    "the commit of a run is said by any image": (
        '''            if not twins:
                raise Refused(f"run {run['id']!r}: no image of''',
        '''            if False:
                raise Refused(f"run {run['id']!r}: no image of'''),
    "a reference that is a string is cited unchecked": (
        '''        if not (root / ref).is_file():
            raise Refused(f"{NOTES} cites {ref!r}''',
        '''        if False:
            raise Refused(f"{NOTES} cites {ref!r}'''),
    "a citation names the checkout": (
        '''        out.setdefault({"bip39": "backup"}.get(cmd, cmd), []).append(f"{rel}:{i} ({cols[5]})")''',
        '''        out.setdefault({"bip39": "backup"}.get(cmd, cmd), []).append(f"{path}:{i} ({cols[5]})")'''),
    "the guard on the checkout's path is off": (
        '''        if str(root) in text:
            raise Refused(f"the generated {path} names the checkout''',
        '''        if False:
            raise Refused(f"the generated {path} names the checkout'''),
    "the guard on the paths of other machines is off": (
        '''        if absolute:
            raise Refused(f"the generated {path} names an absolute path''',
        '''        if False and absolute:
            raise Refused(f"the generated {path} names an absolute path'''),
    "a command the real wallet refuses is said to be answered by it": (
        '''                         refused_by_the_real_wallet="not in this build" if cmd in not_in_build else ""))''',
        '''                         refused_by_the_real_wallet=""))'''),
    "a row no story asks the wallet for is said to rest on nothing of the wallet": (
        '''        return "nothing: no story asks the wallet for it" if name.startswith("commands.") else "nothing of the wallet"''',
        '''        return "nothing of the wallet"'''),
    "one gap under two ids is not said": (
        '''    twice = OrderedDict((k, v) for k, v in twice.items() if v)''',
        '''    twice = OrderedDict((k, v) for k, v in twice.items() if True)'''),
    "the real wallet's measured answer is not carried to the row": (
        '''            if found:
                e["measured_with_the_real_wallet"] = found''',
        '''            if False:
                e["measured_with_the_real_wallet"] = found'''),
    "a record's counts are not asked of its verdicts": (
        '''        if name in said and said[name] != here:''',
        '''        if False and name in said and said[name] != here:'''),
    "the count of a record's tests is not asked": (
        '''        here = len(judged) if name == "tests" else sum(o[0] == outcome for o in judged.values())''',
        '''        here = sum(o[0] == outcome for o in judged.values())'''),
    "a done note is believed": (
        '''        elif note["status"] == "done":
            raise Refused(''',
        '''        elif note["status"] == "done":
            pass
        elif False:
            raise Refused('''),
    "a closure hides an addition": (
        '''        if old and added and not args.accept_additions:''',
        '''        if old and added and len(added) > len(closed) and not args.accept_additions:'''),
    "--list says what is owed before --check has spoken": (
        '''    if args.list is not None:
        if [x for x in args.list if x not in CATEGORIES]:''',
        '''    if False:
        if [x for x in args.list if x not in CATEGORIES]:'''),
    "a journal behind the fallbacks is believed": (
        '''        if len(stands) != fallbacks.get(sid, 0):''',
        '''        if False:'''),
    "a line of the card is judged as the answer the host is given (#196)": (
        '''    if call in CARD_BY:
        return 0''',
        '''    if False and call in CARD_BY:
        return 0'''),
    "the lines of the card are not read at all (#196)": (
        '''CARD_BY = ("storage", "storage.write", "saved")''',
        '''CARD_BY = ()'''),
    "a write that says itself genuine is a line of the journal (#196)": (
        '''    if unknown:
        raise Refused("the journal has a kind''',
        '''    if False:
        raise Refused("the journal has a kind'''),
    "a method of Python that is no test of unittest is a proof (#196)": (
        '''            if re.match(r"    def %s\\(self" % re.escape(test), line):''',
        '''            if re.match(r"def %s\\(" % re.escape(test), line):'''),
    "the page says of the card where no story rests on it (#196)": (
        '''                if any(call in CARD_BY for e in es for _kind, call, _what in e["stands"]):''',
        '''                if True:'''),
}
bad = 0
try:
    for name, (old, new) in MUTATIONS.items():
        if keep.count(old) != 1:
            print(f"?? {name}: the text to mutate is there {keep.count(old)} times")
            bad += 1
            continue
        p.write_text(keep.replace(old, new), encoding="utf-8")
        done = subprocess.run([sys.executable, "-W", "error", "tools/test_obligations.py"], capture_output=True, text=True)
        tail = [l for l in done.stderr.splitlines() if l.startswith(("FAILED", "OK", "Ran ")) or l.startswith(("FAIL:", "ERROR:"))]
        print(("kills " if done.returncode else "SURVIVES ") + name + " :: " + " | ".join(tail)[:230])
        bad += done.returncode == 0
finally:
    p.write_text(keep, encoding="utf-8")
assert hashlib.sha256(p.read_text(encoding="utf-8").encode()).hexdigest() == sha, "the file was not restored"
print("restored:", sha[:16], "| survivors:", bad)
sys.exit(1 if bad else 0)
