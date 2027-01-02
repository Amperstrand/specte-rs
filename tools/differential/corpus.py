#!/usr/bin/env python3
"""The corpus of the differential run: what a finding keeps, how it is named, and how it is replayed.

A run of `orchestrator.py` writes one row per case; most rows are parity, and a finding
is the rest. Read again next week, a row says too little: not which oracle and which driver
answered, not whether it is the same divergence as a row of another run, not whether it was
shrunk, nor what it was shrunk from. The corpus is the durable form (SPECTER-DIFF-FUZZ,
specte-rs#442 c8249448863; amperstrand-ops#761):

- an entry is named by its **semantic signature**: the kind, the verdict, and the first place
  the two sides differ ([`divergence_of`]), hashed — never by the case, the seed or a
  screenshot. Two cases that differ in their raw events but diverge the same way are one
  entry, and its `seen` counts them: the corpus grows by root cause, not by run.
- it keeps the **exact input** (the case: its events and its fixture), the two answers, the
  **provenance** (the oracle's commit and the sha256 of its binary, the port's head and the
  sha256 of its driver, the digests of the tool and the fixture), the **replay** command and
  a **status** that keeps apart a confirmed defect, a flaky case, an oracle error, a harness
  error, an accepted deliberate deviation, an unexplained mismatch and NOT_RUN.
- it is **deterministic**: the store is one JSONL file sorted by its ids, the same entries
  are always the same bytes, and an export is that file, its sha256 and a manifest — so a
  fresh VM on another HP restores it and verifies it before it trusts a line of it.
- it holds **synthetic material only**: a case or an answer carrying a valid mnemonic that is
  not the test mnemonic of the stories is kept redacted ([`synthetic_only`], [`redact`]), and
  anything shaped like a private key is refused. Nothing here ever holds a real seed, PIN or
  passphrase. The guard reads the case and the two answers alike ([`entry_of`]): an answer
  carries the case's words as the case does, and the signature that names the entry is taken
  from what is kept of the answers.

Nothing in this module asks a model anything, and nothing here needs the oracle or the
driver: shrinking is the orchestrator's work (it replays), and the corpus records what it
was told.

    corpus.py add    --store DIR --rows run.jsonl [--summary run-summary.json] [--run ID]
    corpus.py replay --store DIR [--status a,b] [--out cases.jsonl]   # the rows, for orchestrator.py replay
    corpus.py export --store DIR --out corpus.tar
    corpus.py import --store DIR --in corpus.tar                       # verified, then merged
    corpus.py verify --store DIR | summary --store DIR | prune --store DIR [--keep N]

A status (`confirmed`, `accepted-deviation`, …) is hand-set today: `corpus.jsonl` is edited by
hand, no command sets one, and `verify` then reports the store against its `SHA256SUMS` until
the store is re-saved (`add`, `import`, a `prune` that drops).

Test: .venv/bin/python tools/differential/test_corpus.py -v
"""

import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import time
from pathlib import Path

TEST_WORDS = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
STATUSES = ("new", "confirmed", "flaky", "oracle-error", "harness-error", "accepted-deviation", "unexplained", "not-run")
# a verdict that is not a finding: the two sides agree, neither can take the case, the ledger claims
# it, or the run could not be made (no oracle, no driver: NOT_RUN is kept out of the corpus — a
# finding is what a side did, never what a missing side failed to do)
NOT_A_FINDING = ("parity", "unreachable-input", "out-of-domain", "known", "oracle-gap", "driver-gap", "not-run")
# a verdict that says a side failed in the run: kept, as a harness error, until it is run again
RUN_FAILED = ("port-crashed", "legacy-crashed")
FILE = "corpus.jsonl"
DEFAULT_KEEP = 500
MAX_RUNS_KEPT = 20

# a run of twelve lowercase words or more, unbounded: a mnemonic is looked for in every window
# of a BIP 39 length of a run, so words before or after it in the same string do not hide it
Words = re.compile(r"[a-z]+(?: [a-z]+){11,}")
# an extended key (xprv…) of 40 characters or more, a compressed WIF (K, L: 52 characters), and an
# uncompressed WIF (5H, 5J, 5K: 51 characters — `5H` and 49 more, never 30: that width matched nothing)
KeyLike = re.compile(r"\b(?:xprv|tprv|dprv)[1-9A-HJ-NP-Za-km-z]{40,}|\b[LK][1-9A-HJ-NP-Za-km-z]{51}\b|\b5[HJK][1-9A-HJ-NP-Za-km-z]{49}\b")


def canonical(value) -> str:
    """JSON with sorted keys and the characters as they are: the same value is always the same bytes."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _ABSENT():
    return {"absent": True}


def divergence_of(port, legacy, path="$", depth=0):
    """The first place two answers differ, as `{"path", "port", "legacy"}`; None when they are equal.

    The answers are compared as the JSON they are: a dict key by key in sorted order, a list
    item by item, a scalar by equality. The path names the place (`trace.7.screen.title`), and
    the two values are the ones found there — bounded to what fits a line, so that a long list
    does not make the signature of one divergence differ from itself.
    """
    numbers = isinstance(port, (int, float)) and isinstance(legacy, (int, float)) and not isinstance(port, bool) and not isinstance(legacy, bool)
    if type(port) is not type(legacy) and not numbers:
        return {"path": path, "port": _brief(port), "legacy": _brief(legacy)}
    if isinstance(port, dict):
        for key in sorted(set(port) | set(legacy)):
            if key not in port or key not in legacy:
                return {"path": f"{path}.{key}", "port": _brief(port[key]) if key in port else _ABSENT(),
                        "legacy": _brief(legacy[key]) if key in legacy else _ABSENT()}
            found = divergence_of(port[key], legacy[key], f"{path}.{key}", depth + 1)
            if found:
                return found
        return None
    if isinstance(port, list):
        for index in range(max(len(port), len(legacy))):
            if index >= len(port) or index >= len(legacy):
                return {"path": f"{path}.{index}", "port": _brief(port[index]) if index < len(port) else _ABSENT(),
                        "legacy": _brief(legacy[index]) if index < len(legacy) else _ABSENT()}
            found = divergence_of(port[index], legacy[index], f"{path}.{index}", depth + 1)
            if found:
                return found
        return None
    if port != legacy:
        return {"path": path, "port": _brief(port), "legacy": _brief(legacy)}
    return None


def _brief(value, limit=160):
    """A value as it goes into a signature: whole when short, its type, length and digest when long."""
    text = canonical(value)
    if len(text) <= limit:
        return value
    return {"long": type(value).__name__, "length": len(value) if hasattr(value, "__len__") else None, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]}


def signature_of(kind: str, verdict: str, divergence) -> dict:
    """What names an entry: the kind, the verdict and the place the sides differ — nothing of the run."""
    return {"kind": kind, "verdict": verdict, "divergence": divergence}


def signature_id(signature: dict) -> str:
    return "c-" + digest(signature)[:16]


def _mnemonic_checker():
    """The BIP 39 check of the repository's `mnemonic` package, or None where it is not installed."""
    try:
        from mnemonic import Mnemonic  # requirements.txt of the repository
        english = Mnemonic("english")
        return english.check
    except Exception:
        return None


def _mnemonics_in(text: str, check) -> list:
    """Every valid mnemonic of `text` that is not the test words, looked for inside a run of
    lowercase words as well: twelve words after "type your words here now" are a mnemonic still
    (review #651 N3 — a run was asked whole, and never matched). Each window of a BIP 39 length
    of a run is asked."""
    found = []
    for run in Words.findall(text.lower()):
        words = run.split(" ")
        for size in (12, 15, 18, 21, 24):
            for start in range(len(words) - size + 1):
                piece = " ".join(words[start:start + size])
                if piece != TEST_WORDS and check(piece):
                    found.append(piece)
    return found


def synthetic_only(case, check=None) -> list:
    """Why a case is not synthetic material, an empty list when it is.

    The test mnemonic of the stories is public, and so are the dummy values of the lab's PINs
    and passphrases (the owner's word, 2026-12-16). Any other valid mnemonic is a seed: a row
    carrying one is kept redacted, never with its words ([`redact`] — the policy since
    83c2e77). A string shaped like an extended or a WIF private key is refused whatever it
    decodes to: the row is not kept at all. Without the `mnemonic` package a mnemonic is not
    recognised: the guard is the exact test words and the shapes of keys, `add` says which
    guard ran, and an ordinary sentence is never mistaken for a mnemonic for being twelve
    words long.
    """
    problems = []
    check = check or _mnemonic_checker()
    for text in _walk_strings(case):
        if KeyLike.search(text):
            problems.append("a string shaped like a private key")
        if check is not None:
            for _ in _mnemonics_in(text, check):
                problems.append("a valid mnemonic that is not the test mnemonic")
    return problems


REDACTED = "<mnemonic:redacted>"


def redact(case, check=None):
    """The case with every valid mnemonic that is not the test mnemonic replaced by a marker.

    A finding of a kind that generates mnemonics (seed, bip85, a host import) is a finding
    worth keeping; the words it was found with are a seed by form, and the corpus holds no
    seed. What is kept is everything else, and `regenerate` brings the words back from the
    run's own generator — the same seed makes the same case — and is checked against this
    redacted copy before it is replayed. Without the `mnemonic` package nothing is
    recognised and nothing is redacted: `add` says which guard ran.
    """
    check = check or _mnemonic_checker()
    if check is None:
        return case, False
    changed = False

    def walk(value):
        nonlocal changed
        if isinstance(value, str):
            out = value
            for piece in _mnemonics_in(value, check):
                out = re.sub(re.escape(piece), REDACTED, out, flags=re.IGNORECASE)
                changed = True
            return out
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return type(value)(walk(item) for item in value)
        return value

    return walk(case), changed


def regenerate(origin: dict):
    """(cases, errors): the cases of the run an entry came from, made again by the orchestrator's
    generator — or None where it cannot (no orchestrator, no seed). `errors` names, for each
    order of the kinds whose generator raised, the class and the message of what it raised: a
    generator that fails is said, never made into an empty pool (review #651 F8). The order of the
    kinds is the run's; when the summary's order was lost to sorted keys, the kinds' own order is
    tried as well."""
    try:
        import orchestrator
    except Exception:
        return None
    seed = origin.get("seed")
    per_kind = origin.get("per_kind")
    kinds = origin.get("kinds") or []
    if not seed or not per_kind or not kinds:
        return None
    made, errors, tried = {}, [], set()
    for order in (list(kinds), [kind for kind in orchestrator.KINDS if kind in kinds]):
        if not order or tuple(order) in tried:
            continue
        tried.add(tuple(order))
        try:
            made[tuple(order)] = orchestrator.generate(seed, per_kind, order)
        except Exception as error:
            errors.append("%s: %s" % (type(error).__name__, error))
    return [case for cases in made.values() for case in cases], errors


def guard_mode() -> str:
    """Which mnemonic guard ran: `bip39` with the repository's `mnemonic` package, else the test words alone."""
    return "bip39" if _mnemonic_checker() is not None else "test-words-only"


def _walk_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk_strings(item)


def provenance_of(summary: dict, extra: dict = None) -> dict:
    """What a run says of itself: the digests of the two binaries, the seed, the mode — and what else it is told."""
    summary = summary or {}
    by_kind = summary.get("by_kind") or {}
    said = {
        "port_binary_sha256": summary.get("port_binary_sha256"),
        "legacy_binary_sha256": summary.get("legacy_binary_sha256"),
        "seed": summary.get("seed"),
        "mode": summary.get("mode"),
        "per_kind": max((sum(v.values()) if isinstance(v, dict) else v) for v in by_kind.values()) if by_kind else None,
        "kinds": sorted(by_kind) if by_kind else None,
    }
    for key, value in (extra or {}).items():
        if value is not None:
            said[key] = value
    return {key: value for key, value in said.items() if value is not None}


def entry_of(row: dict, provenance: dict, run: str, now: float, minimized: bool = False, shrank_from: str = None) -> tuple:
    """The entry a row becomes: `(signature_id, entry)`, or `(None, reason)` for a row that is no finding."""
    verdict = row.get("verdict")
    if verdict in NOT_A_FINDING:
        return None, "not a finding: %s" % verdict
    kind = row.get("kind")
    if not kind or not isinstance(row.get("case"), dict):
        return None, "not a finding: no kind or no case"
    # the guard reads the whole row, never the case alone: the two answers are what a side said
    # of the case and carry its words as the case does, and the signature — what names the entry
    # — is taken from the answers, so it is taken from what is kept of them (review #651 F1)
    problems = synthetic_only(row)
    if any("private key" in problem for problem in problems):
        return None, "refused: " + "; ".join(sorted(set(problems)))
    kept, redacted = redact(row) if problems else (row, False)
    divergence = divergence_of(kept.get("port"), kept.get("legacy"))
    signature = signature_of(kind, verdict, divergence)
    status = "harness-error" if verdict in RUN_FAILED else "new"
    entry = {
        "id": signature_id(signature),
        "signature": signature,
        "verdict": verdict,
        "kind": kind,
        "status": status,
        "case": {"id": row.get("id"), "cmd": kind, **kept["case"]},
        "redacted": redacted,
        "port": kept.get("port"),
        "legacy": kept.get("legacy"),
        "known": kept.get("known"),
        "origin": {"run": run, "run_id": row.get("id"), "seed": provenance.get("seed"), "per_kind": provenance.get("per_kind"), "kinds": provenance.get("kinds"),
                   "shrank_from": shrank_from, "minimized": bool(minimized), "tried": None},
        "provenance": provenance,
        "replay": "orchestrator.py replay <cases.jsonl>   # corpus.py replay --store DIR --id " + signature_id(signature),
        "issue": None,
        "robot": None,
        "seen": {"count": 1, "first": round(now, 3), "last": round(now, 3), "runs": [run][:MAX_RUNS_KEPT], "hosts": sorted({h for h in [provenance.get("host")] if h})},
    }
    return entry["id"], entry


def load_store(store: Path) -> list:
    """The entries of a store, by their ids; an empty list for a store that does not exist yet."""
    path = Path(store) / FILE
    if not path.is_file():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entries.append(json.loads(line))
    return sorted(entries, key=lambda e: e["id"])


def store_digest(store: Path) -> str:
    path = Path(store) / FILE
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def seed_shaped(entries: list) -> dict:
    """{id: the problems} of the entries that still carry a seed-shaped string. `entry_of` guards
    what a row brings; this guards what else reaches a store or leaves one — an entry written
    before the guard read the answers, a hand edit, a tar of another host (review #651 F1)."""
    found = {}
    for entry in entries:
        problems = synthetic_only(entry)
        if problems:
            found[entry["id"]] = sorted(set(problems))
    return found


def save_store(store: Path, entries: list) -> str:
    """The entries written as one sorted JSONL file, atomically; the sha256 of what was written."""
    store = Path(store)
    store.mkdir(parents=True, exist_ok=True)
    path = store / FILE
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        raise SystemExit("corpus: two entries of one id")
    body = "".join(canonical(entry) + "\n" for entry in sorted(entries, key=lambda e: e["id"]))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)
    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    (store / "SHA256SUMS").write_text(f"{sha}  {FILE}\n", encoding="utf-8")
    return sha


def merge(before: list, additions: list, now: float) -> tuple:
    """Entries united by id: a known id counts its seeing and keeps its first; a new one is added.

    The provenance is the one of the entry that first saw the signature; a later seeing with
    another provenance is counted, and named in `seen.provenances` (bounded), so a finding that
    shows under two oracles is visible without making the entry a log.
    """
    by_id = {entry["id"]: entry for entry in before}
    added, counted = 0, 0
    for fresh in additions:
        held = by_id.get(fresh["id"])
        if held is None:
            by_id[fresh["id"]] = fresh
            added += 1
            continue
        seen = held.setdefault("seen", {"count": 0, "first": fresh["seen"]["first"], "last": fresh["seen"]["last"], "runs": [], "hosts": []})
        seen["count"] = seen.get("count", 0) + fresh["seen"]["count"]
        seen["first"] = min(seen.get("first", fresh["seen"]["first"]), fresh["seen"]["first"])
        seen["last"] = max(seen.get("last", fresh["seen"]["last"]), fresh["seen"]["last"])
        seen["runs"] = sorted(set(seen.get("runs", [])) | set(fresh["seen"]["runs"]))[:MAX_RUNS_KEPT]
        seen["hosts"] = sorted(set(seen.get("hosts", [])) | set(fresh["seen"]["hosts"]))
        if fresh["provenance"] != held.get("provenance"):
            others = seen.setdefault("provenances", [])
            if fresh["provenance"] not in others:
                others.append(fresh["provenance"])
                seen["provenances"] = others[:5]
        if fresh.get("origin", {}).get("minimized") and not held.get("origin", {}).get("minimized"):
            held["origin"] = fresh["origin"]
            held["case"] = fresh["case"]
            held["port"], held["legacy"] = fresh["port"], fresh["legacy"]
        counted += 1
    return sorted(by_id.values(), key=lambda e: e["id"]), added, counted


def add(store: Path, rows_path: Path, summary_path: Path = None, run: str = None, extra: dict = None,
        minimized: bool = False, shrank_from: str = None) -> dict:
    """The findings of a run's rows into the store. Rows that are not findings are counted and dropped.

    `minimized` marks a run that shrunk its rows: the case of the entry it names becomes the
    entry's case, and `shrank_from` (its id) stays in its origin — the larger case is not lost,
    it is the id it came from.
    """
    rows_path = Path(rows_path)
    summary = json.loads(Path(summary_path).read_text()) if summary_path else {}
    provenance = provenance_of(summary, extra)
    run = run or "run-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    now = time.time()
    entries, refused, skipped = [], {}, 0
    for line in rows_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        identity, made = entry_of(row, provenance, run, now, minimized, shrank_from)
        if identity is None:
            if made.startswith("refused:"):
                refused[made] = refused.get(made, 0) + 1
            else:
                skipped += 1
            continue
        entries.append(made)
    before = load_store(store)
    after, added, counted = merge(before, entries, now)
    save_store(store, after)
    return {"rows_with_a_finding": len(entries), "distinct": len({e["id"] for e in entries}), "added": added, "seen_again": counted,
            "not_a_finding": skipped, "refused": refused, "store": len(after), "sha256": store_digest(store), "guard": guard_mode()}


def whole_case(entry: dict, pool: list, errors: list = None) -> tuple:
    """(case, why): the entry's case with its words back, found in the regenerated pool and
    checked against the redacted copy; never a case that is merely similar. `errors` is what
    `regenerate` said of a generator that raised: it is in the reason, not hidden as a pool
    without the case."""
    if not entry.get("redacted"):
        return entry["case"], None
    if pool is None:
        return None, "unreproducible: the run's generator cannot be run here (no orchestrator, no seed)"
    check = _mnemonic_checker()
    for case in pool:
        if case.get("cmd") != entry["kind"]:
            continue
        stripped = {k: v for k, v in case.items() if k != "id"}
        again, _ = redact(stripped, check)
        if again == {k: v for k, v in entry["case"].items() if k != "id"}:
            return {"id": entry["case"]["id"], **stripped}, None
    why = "unreproducible: the generator of this run does not make this case again"
    if errors:
        why += " — the generator raised: " + "; ".join(errors)
    return None, why


def cases_of(entries: list, pool: list = None, errors: list = None) -> tuple:
    """(rows, left_out): the cases of entries as rows the orchestrator replays (`read_cases`
    reads `kind` and `case`). A redacted entry needs `pool` — the regenerated cases of its
    run (`regenerate`) — and is left out, named, when its words cannot be brought back."""
    rows, left_out = [], []
    for entry in entries:
        case, why = whole_case(entry, pool, errors)
        if case is None:
            left_out.append({"id": entry["id"], "why": why})
            continue
        rows.append({"id": case["id"], "kind": entry["kind"], "case": {k: v for k, v in case.items() if k not in ("id", "cmd")},
                     "corpus": entry["id"]})
    return rows, left_out


def export(store: Path, out: Path, host: str = None) -> dict:
    """The store as a tar: the entries, their sha256, and a manifest of what it holds.

    Refused while an entry of the store carries a seed-shaped string: nothing of the kind leaves
    a host in an export ([`seed_shaped`])."""
    store = Path(store)
    entries = load_store(store)
    raw = seed_shaped(entries)
    if raw:
        raise SystemExit("corpus export: %d entry carries a seed-shaped string and does not leave the host in a tar: %s" % (
            len(raw), json.dumps(raw)[:400]))
    sha = store_digest(store) or hashlib.sha256(b"").hexdigest()
    manifest = {"format": "specte-diff-corpus/v1", "entries": len(entries), "sha256": sha, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "host": host, "by_status": summary_of(entries)["by_status"]}
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, body in ((FILE, (store / FILE).read_bytes() if (store / FILE).is_file() else b""),
                           ("SHA256SUMS", f"{sha}  {FILE}\n".encode()), ("MANIFEST.json", (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode())):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            info.mtime = 0
            tar.addfile(info, io.BytesIO(body))
    Path(out).write_bytes(data.getvalue())
    manifest["tar_sha256"] = hashlib.sha256(data.getvalue()).hexdigest()
    return manifest


def restore(store: Path, tar_path: Path) -> dict:
    """A tar made by `export` into the store: verified before it is read, merged after.

    An entry of the tar that carries a seed-shaped string is refused by name, never merged
    ([`seed_shaped`]): its words cannot be checked against a case here, so it is not kept."""
    store, tar_path = Path(store), Path(tar_path)
    with tarfile.open(tar_path) as tar:
        names = {member.name: member for member in tar.getmembers()}
        for wanted in (FILE, "SHA256SUMS", "MANIFEST.json"):
            if wanted not in names:
                raise SystemExit("corpus import: no %s in %s" % (wanted, tar_path))
        body = tar.extractfile(names[FILE]).read()
        said = tar.extractfile(names["SHA256SUMS"]).read().decode().split()[0]
        manifest = json.loads(tar.extractfile(names["MANIFEST.json"]).read())
    found = hashlib.sha256(body).hexdigest()
    if found != said or found != manifest.get("sha256"):
        raise SystemExit("corpus import: the entries are not what the manifest says (sha256 %s, said %s)" % (found, said[:16]))
    brought = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
    refused = seed_shaped(brought)
    brought = [entry for entry in brought if entry["id"] not in refused]
    now = time.time()
    after, added, counted = merge(load_store(store), brought, now)
    save_store(store, after)
    return {"verified": True, "sha256": found, "brought": len(brought) + len(refused), "refused": refused,
            "added": added, "already_there": counted, "store": len(after)}


def verify(store: Path) -> dict:
    """The store against its own SHA256SUMS, and every entry against its own signature."""
    store = Path(store)
    path = store / FILE
    if not path.is_file():
        return {"ok": False, "why": "no store"}
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    said_path = store / "SHA256SUMS"
    said = said_path.read_text().split()[0] if said_path.is_file() else None
    mismatched = []
    for entry in load_store(store):
        # the signature is taken again from the two answers the entry keeps, not from the signature it says
        signature = signature_of(entry["kind"], entry["verdict"], divergence_of(entry.get("port"), entry.get("legacy")))
        if signature_id(signature) != entry["id"] or signature != entry["signature"]:
            mismatched.append(entry["id"])
    return {"ok": said == found and not mismatched, "sha256": found, "said": said, "entries": len(load_store(store)), "signature_mismatch": mismatched}


def summary_of(entries: list) -> dict:
    by_status, by_kind, by_verdict = {}, {}, {}
    minimized = 0
    for entry in entries:
        by_status[entry["status"]] = by_status.get(entry["status"], 0) + 1
        by_kind[entry["kind"]] = by_kind.get(entry["kind"], 0) + 1
        by_verdict[entry["verdict"]] = by_verdict.get(entry["verdict"], 0) + 1
        minimized += 1 if entry.get("origin", {}).get("minimized") else 0
    top = sorted(entries, key=lambda e: (-e["seen"]["count"], e["id"]))[:10]
    return {"entries": len(entries), "by_status": by_status, "by_kind": by_kind, "by_verdict": by_verdict, "minimized": minimized,
            "seen_total": sum(e["seen"]["count"] for e in entries),
            "top": [{"id": e["id"], "kind": e["kind"], "verdict": e["verdict"], "status": e["status"], "count": e["seen"]["count"]} for e in top]}


def prune(store: Path, keep: int = DEFAULT_KEEP) -> dict:
    """The store under its cap: the least-seen entries that are neither confirmed nor accepted go first."""
    entries = load_store(store)
    keepable = [e for e in entries if e["status"] in ("confirmed", "accepted-deviation")]
    droppable = sorted((e for e in entries if e["status"] not in ("confirmed", "accepted-deviation")),
                       key=lambda e: (-e["seen"]["count"], e["id"]))
    dropped = droppable[max(0, keep - len(keepable)):]
    kept = keepable + droppable[:max(0, keep - len(keepable))]
    if dropped:
        save_store(store, kept)
    return {"before": len(entries), "after": len(kept), "dropped": [e["id"] for e in dropped], "keep": keep}


def print_summary(said: dict) -> None:
    print(json.dumps(said, indent=1, sort_keys=True))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--rows", type=Path, help="add: the rows of a run")
    parser.add_argument("--summary", type=Path, help="add: the summary of the same run")
    parser.add_argument("--run", help="add: a name for the run (default: the time)")
    parser.add_argument("--minimized", action="store_true", help="add: the rows were shrunk; they replace the cases they name")
    parser.add_argument("--shrank-from", help="add: the entry the shrunk rows came from")
    parser.add_argument("--host", help="export: the host the store leaves")
    parser.add_argument("--oracle", help="add: the ORACLE-IDENTITY.json of the run")
    parser.add_argument("--head", help="add: the commit of the port that was built")
    parser.add_argument("--out", type=Path, help="export, replay: the file written")
    parser.add_argument("--in", dest="incoming", type=Path, help="import: the tar")
    parser.add_argument("--ids", help="replay: comma-separated ids")
    parser.add_argument("--status", help="replay: comma-separated statuses")
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="prune: the cap")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("command", choices=["add", "replay", "export", "import", "verify", "summary", "prune"])
    args = parser.parse_args(argv)
    if args.command == "add":
        if not args.rows:
            raise SystemExit("corpus add: --rows")
        extra = {"host": args.host, "port_head": args.head}
        if args.oracle:
            extra["oracle"] = json.loads(Path(args.oracle).read_text())
        said = add(args.store, args.rows, args.summary, args.run, extra, args.minimized, args.shrank_from)
    elif args.command == "replay":
        entries = load_store(args.store)
        if args.ids:
            wanted = set(args.ids.split(","))
            entries = [e for e in entries if e["id"] in wanted]
        if args.status:
            wanted = set(args.status.split(","))
            entries = [e for e in entries if e["status"] in wanted]
        pool, errors = None, None
        if any(e.get("redacted") for e in entries):
            made = regenerate({"seed": None, **next((e["origin"] for e in entries if e.get("redacted")), {})})
            if made is not None:
                pool, errors = made
        rows, left_out = cases_of(entries, pool, errors)
        body = "".join(json.dumps(row) + "\n" for row in rows)
        if args.out:
            args.out.write_text(body, encoding="utf-8")
        else:
            sys.stdout.write(body)
        said = {"cases": len(rows), "left_out": left_out, "out": str(args.out) if args.out else "-"}
    elif args.command == "export":
        if not args.out:
            raise SystemExit("corpus export: --out")
        said = export(args.store, args.out, args.host)
    elif args.command == "import":
        if not args.incoming:
            raise SystemExit("corpus import: --in")
        said = restore(args.store, args.incoming)
    elif args.command == "verify":
        said = verify(args.store)
    elif args.command == "prune":
        said = prune(args.store, args.keep)
    else:
        said = summary_of(load_store(args.store))
    if not args.quiet:
        print_summary(said)
    if args.command == "verify" and not said["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
