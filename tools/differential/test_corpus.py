"""The tests of the corpus (tools/differential/corpus.py): what names an entry, what is refused,
what an export and a restore promise, and that nothing here is a matter of the run.

    .venv/bin/python tools/differential/test_corpus.py -v

No oracle and no driver is needed: the rows are made here, as a run would write them.
"""

import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import corpus  # noqa: E402

TEST_WORDS = corpus.TEST_WORDS
# twelve lowercase words that are no mnemonic: the guard without its package must let them pass
SENTENCE = "the quick brown fox jumps over the lazy dog and then some"
OTHER_WORDS = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong"


def row(identity, kind, case, port, legacy, verdict="value-mismatch", known=None):
    made = {"id": identity, "kind": kind, "case": case, "port": port, "legacy": legacy, "verdict": verdict}
    if known:
        made["known"] = known
    return made


def a_run(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


class Divergence(unittest.TestCase):
    def test_the_first_place_the_sides_differ_named_by_its_path(self):
        found = corpus.divergence_of({"a": 1, "trace": [{"screen": {"title": "x"}}, {"screen": {"title": "y"}}]},
                                     {"a": 1, "trace": [{"screen": {"title": "x"}}, {"screen": {"title": "z"}}]})
        self.assertEqual(found["path"], "$.trace.1.screen.title")
        self.assertEqual((found["port"], found["legacy"]), ("y", "z"))

    def test_equal_answers_are_no_divergence(self):
        self.assertIsNone(corpus.divergence_of({"a": [1, 2, {"b": None}]}, {"a": [1, 2, {"b": None}]}))

    def test_a_key_one_side_lacks_is_absent_not_null(self):
        found = corpus.divergence_of({"a": None}, {})
        self.assertEqual(found["path"], "$.a")
        self.assertEqual(found["legacy"], {"absent": True})
        found = corpus.divergence_of({}, {"a": None})
        self.assertEqual(found["port"], {"absent": True})

    def test_a_long_value_is_said_by_its_digest_so_one_divergence_keeps_one_name(self):
        long_a = "x" * 400 + "one"
        long_b = "x" * 400 + "one"
        found = corpus.divergence_of({"t": long_a}, {"t": long_b + "!"})
        self.assertEqual(found["port"]["sha256"], hashlib.sha256(json.dumps(long_a, separators=(",", ":")).encode()).hexdigest()[:16])
        self.assertEqual(found["port"]["length"], 403)

    def test_a_number_and_its_float_are_one_number_a_bool_is_not_one(self):
        self.assertIsNone(corpus.divergence_of(1, 1.0))
        self.assertEqual(corpus.divergence_of(True, 1)["path"], "$")


class Signature(unittest.TestCase):
    def test_two_cases_that_diverge_the_same_way_are_one_entry(self):
        one = row("r1", "touch_seq", {"events": ["down", "up", "down", "up"]}, {"trace": [{"t": "a"}, {"t": "b"}]}, {"trace": [{"t": "a"}, {"t": "c"}]})
        two = row("r2", "touch_seq", {"events": ["down", "up", "down", "up", "poll"]}, {"trace": [{"t": "a"}, {"t": "b"}]}, {"trace": [{"t": "a"}, {"t": "c"}]})
        first, entry_one = corpus.entry_of(one, {"seed": "s"}, "run", 1.0)
        second, entry_two = corpus.entry_of(two, {"seed": "s"}, "run", 1.0)
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("c-") and len(first) == 18)
        self.assertEqual(entry_one["signature"], entry_two["signature"])
        self.assertEqual(entry_one["signature"]["divergence"]["path"], "$.trace.1.t")

    def test_another_divergence_is_another_entry_and_the_kind_is_part_of_the_name(self):
        base = {"port": {"v": 1}, "legacy": {"v": 2}}
        one, _ = corpus.entry_of(row("r", "path_parse", {}, **base), {}, "run", 1.0)
        two, _ = corpus.entry_of(row("r", "seed", {}, **base), {}, "run", 1.0)
        three, _ = corpus.entry_of(row("r", "path_parse", {}, {"v": 1}, {"v": 3}), {}, "run", 1.0)
        self.assertEqual(len({one, two, three}), 3)

    def test_parity_and_the_rest_that_is_no_finding_are_dropped_with_the_reason(self):
        for verdict in corpus.NOT_A_FINDING:
            identity, why = corpus.entry_of(row("r", "path_parse", {}, {"v": 1}, {"v": 1}, verdict), {}, "run", 1.0)
            self.assertIsNone(identity, verdict)
            self.assertIn(verdict, why)

    def test_a_run_without_an_oracle_is_not_run_and_never_a_finding(self):
        for verdict in ("oracle-gap", "driver-gap", "not-run"):
            identity, why = corpus.entry_of(row("r", "touch_seq", {}, {"trace": []}, {"unreachable": "no oracle"}, verdict), {}, "run", 1.0)
            self.assertIsNone(identity, verdict)
            self.assertIn(verdict, why)

    def test_a_panic_is_a_finding_and_a_crash_a_harness_error(self):
        _, entry = corpus.entry_of(row("r", "path_parse", {}, {"panic": "..."}, {"v": 2}, "port-panic"), {}, "run", 1.0)
        self.assertEqual(entry["status"], "new")
        _, entry = corpus.entry_of(row("r", "touch_seq", {}, {"trace": [{"t": "a"}]}, {"unreachable": "no oracle"}, "invariant:pin-unmasked"), {}, "run", 1.0)
        self.assertEqual(entry["status"], "new")
        self.assertEqual(entry["verdict"], "invariant:pin-unmasked")
        _, entry = corpus.entry_of(row("r", "path_parse", {}, {"crashed": True}, {"v": 2}, "legacy-crashed"), {}, "run", 1.0)
        self.assertEqual(entry["status"], "harness-error")


class SyntheticOnly(unittest.TestCase):
    def test_the_test_mnemonic_is_public_material(self):
        self.assertEqual(corpus.synthetic_only({"words": TEST_WORDS, "passphrase": "hunter2"}, check=lambda w: True), [])

    def test_another_valid_mnemonic_is_a_seed_and_is_refused(self):
        problems = corpus.synthetic_only({"words": OTHER_WORDS, "nested": {"deeper": [TEST_WORDS.replace("about", "abandon")]}}, check=lambda w: w != TEST_WORDS)
        self.assertEqual(problems, ["a valid mnemonic that is not the test mnemonic", "a valid mnemonic that is not the test mnemonic"])

    def test_a_key_shape_is_refused_whatever_it_decodes_to(self):
        problems = corpus.synthetic_only({"line": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRkBAstjQCqLKPqBhWBTZUU" * 1}, check=lambda w: False)
        self.assertEqual(problems, ["a string shaped like a private key"])

    def test_an_uncompressed_wif_shape_51_characters_long_is_refused_whatever_it_decodes_to(self):
        # review #651 F6: the arm was 32 characters wide and could not match a 51-character WIF
        wif = "5H" + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[:49]
        self.assertEqual(len(wif), 51)
        self.assertIsNotNone(corpus.KeyLike.search(wif))
        self.assertEqual(corpus.synthetic_only({"line": "the key " + wif + " is typed"}, check=lambda w: False), ["a string shaped like a private key"])

    def test_without_the_package_a_sentence_is_not_a_mnemonic_and_the_guard_says_so(self):
        held = corpus._mnemonic_checker
        corpus._mnemonic_checker = lambda: None
        try:
            self.assertEqual(corpus.synthetic_only({"message": SENTENCE}), [])
            self.assertEqual(corpus.guard_mode(), "test-words-only")
        finally:
            corpus._mnemonic_checker = held

    def test_a_row_with_a_generated_mnemonic_is_kept_redacted_never_with_its_words(self):
        held = corpus._mnemonic_checker
        corpus._mnemonic_checker = lambda: (lambda words: words == OTHER_WORDS)
        try:
            identity, entry = corpus.entry_of(row("r", "host_import_mnemonic", {"words": OTHER_WORDS, "n": 3}, {"v": 1}, {"v": 2}), {"seed": "s"}, "run", 1.0)
        finally:
            corpus._mnemonic_checker = held
        self.assertIsNotNone(identity)
        self.assertTrue(entry["redacted"])
        self.assertEqual(entry["case"]["words"], corpus.REDACTED)
        self.assertEqual(entry["case"]["n"], 3)
        self.assertNotIn("zoo", json.dumps(entry))

    def test_a_mnemonic_with_lowercase_words_before_or_after_it_in_one_string_is_seen(self):
        # review #651 N3: the run of words was asked whole, and "…here now" + 12 words is no mnemonic
        check = lambda words: words == OTHER_WORDS
        for around in ("please type your seed words here now " + OTHER_WORDS,
                       "please " * 20 + OTHER_WORDS, OTHER_WORDS + " write them down and keep them safe now"):
            self.assertEqual(corpus.synthetic_only({"line": around}, check=check), ["a valid mnemonic that is not the test mnemonic"])
            kept, changed = corpus.redact({"line": around}, check)
            self.assertTrue(changed)
            self.assertNotIn("zoo", kept["line"])
            self.assertIn(corpus.REDACTED, kept["line"])
        self.assertEqual(corpus.synthetic_only({"line": "please type your seed words here now " + TEST_WORDS}, check=check), [])

    def test_the_two_answers_are_guarded_as_the_case_is(self):
        # review #651 F1: an answer carries the case's words as the case does, and the signature
        # is taken from the answers — both were kept raw
        held = corpus._mnemonic_checker
        corpus._mnemonic_checker = lambda: (lambda words: words == OTHER_WORDS)
        try:
            found = row("r", "host_import_mnemonic", {"words": "keep me"}, {"words": OTHER_WORDS}, {"words": "other"})
            identity, entry = corpus.entry_of(found, {"seed": "s"}, "run", 1.0)
            key = row("r2", "path_parse", {"path": "m"}, {"line": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRkBAstjQCqLKPqBhWBTZUU"}, {"v": 2})
            refused, why = corpus.entry_of(key, {"seed": "s"}, "run", 1.0)
        finally:
            corpus._mnemonic_checker = held
        self.assertIsNotNone(identity)
        self.assertTrue(entry["redacted"])
        self.assertEqual(entry["port"], {"words": corpus.REDACTED})
        self.assertEqual(entry["signature"]["divergence"]["port"], corpus.REDACTED)
        self.assertEqual(entry["signature"]["divergence"]["legacy"], "other")
        self.assertNotIn("zoo", json.dumps(entry))
        self.assertIsNone(refused)
        self.assertEqual(why, "refused: a string shaped like a private key")

    def test_a_redacted_entry_replays_only_when_the_generator_makes_it_again(self):
        # the run's generator, deterministic from its seed, is the only way the words come back
        try:
            import orchestrator
        except Exception:
            self.skipTest("orchestrator.py does not import here")
        pool = orchestrator.generate("2026-12-31", 6, ["mnemonic_is_valid"])
        picked = None
        for case in pool:
            kept, changed = corpus.redact({k: v for k, v in case.items() if k != "id"})
            if changed:
                picked = (case, kept)
                break
        if picked is None:
            self.skipTest("no generated case of this seed carries a valid mnemonic")
        case, kept = picked
        entry = {"id": "c-x", "kind": "mnemonic_is_valid", "case": {"id": case["id"], "cmd": "mnemonic_is_valid", **kept}, "redacted": True,
                 "origin": {"seed": "2026-12-31", "per_kind": 6, "kinds": ["mnemonic_is_valid"]}}
        pool, errors = corpus.regenerate(entry["origin"])
        self.assertEqual(errors, [])
        rows, left_out = corpus.cases_of([entry], pool, errors)
        self.assertEqual(left_out, [])
        self.assertEqual(rows[0]["case"]["words"], case["words"])
        self.assertNotEqual(rows[0]["case"]["words"], corpus.REDACTED)
        rows, left_out = corpus.cases_of([entry], [{"id": 1, "cmd": "mnemonic_is_valid", "words": TEST_WORDS}])
        self.assertEqual(rows, [])
        self.assertTrue(left_out[0]["why"].startswith("unreproducible"))


    def test_a_generator_that_raises_is_said_in_the_reason_never_made_an_empty_pool(self):
        # review #651 F8: the error became an empty pool, and the entry read "not made again"
        try:
            import orchestrator
        except Exception:
            self.skipTest("orchestrator.py does not import here")
        held = orchestrator.generate

        def raises(*args, **kwargs):
            raise ValueError("seed of the wrong kind")

        orchestrator.generate = raises
        try:
            pool, errors = corpus.regenerate({"seed": "s", "per_kind": 6, "kinds": ["path_parse"]})
        finally:
            orchestrator.generate = held
        self.assertEqual((pool, errors), ([], ["ValueError: seed of the wrong kind"]))
        entry = {"id": "c-x", "kind": "path_parse", "case": {"id": "x", "cmd": "path_parse", "words": corpus.REDACTED}, "redacted": True}
        rows, left_out = corpus.cases_of([entry], pool, errors)
        self.assertEqual(rows, [])
        self.assertEqual(left_out, [{"id": "c-x", "why": "unreproducible: the generator of this run does not make this case again — "
                                                          "the generator raised: ValueError: seed of the wrong kind"}])
        self.assertEqual(corpus.cases_of([entry], [], [])[1][0]["why"], "unreproducible: the generator of this run does not make this case again")


class Store(unittest.TestCase):
    def setUp(self):
        # one mnemonic guard for every test of the store, whatever the venv holds: OTHER_WORDS
        # is the one "valid" mnemonic besides the test words, so a refused row is a refused row
        self.held = corpus._mnemonic_checker
        corpus._mnemonic_checker = lambda: (lambda words: words == OTHER_WORDS)
        self.tmp = tempfile.TemporaryDirectory(prefix="corpus-test-")
        self.dir = Path(self.tmp.name)
        self.store = self.dir / "store"
        self.rows = self.dir / "rows.jsonl"
        self.summary = self.dir / "summary.json"
        self.summary.write_text(json.dumps({"seed": "2026-12-17", "mode": "strict", "port_binary_sha256": "p" * 64, "legacy_binary_sha256": "l" * 64}))

    def tearDown(self):
        corpus._mnemonic_checker = self.held
        self.tmp.cleanup()

    def findings(self):
        return [
            row("p1", "path_parse", {"path": "m/0"}, {"v": 1}, {"v": 1}, "parity"),
            row("f1", "touch_seq", {"events": ["down", "up"]}, {"trace": [{"t": "a"}, {"t": "b"}]}, {"trace": [{"t": "a"}, {"t": "c"}]}),
            row("f2", "touch_seq", {"events": ["down", "up", "poll"]}, {"trace": [{"t": "a"}, {"t": "b"}]}, {"trace": [{"t": "a"}, {"t": "c"}]}),
            row("g1", "numeric_entry", {"keys": ["1", "2"]}, {"v": 1}, {"v": 3}),
            row("k1", "path_parse", {"path": "m"}, {"v": 1}, {"v": 2}, "known", "path-vertical-tab"),
            row("s1", "host_import_mnemonic", {"words": OTHER_WORDS}, {"v": 1}, {"v": 2}),
        ]

    def test_add_keeps_one_entry_per_divergence_and_says_what_it_dropped(self):
        a_run(self.rows, self.findings())
        said = corpus.add(self.store, self.rows, self.summary, run="run-a")
        # f1 and f2 are one divergence; g1 another; s1 is kept with its words redacted
        self.assertEqual((said["rows_with_a_finding"], said["distinct"], said["added"], said["store"]), (4, 3, 3, 3))
        self.assertEqual(said["not_a_finding"], 2)
        self.assertEqual(said["refused"], {})
        self.assertEqual(said["guard"], "bip39")
        entries = corpus.load_store(self.store)
        kept = [e for e in entries if e["kind"] == "host_import_mnemonic"][0]
        self.assertTrue(kept["redacted"])
        self.assertEqual(kept["case"]["words"], corpus.REDACTED)
        self.assertNotIn("zoo", json.dumps(kept))
        touch = [e for e in entries if e["kind"] == "touch_seq"][0]
        self.assertEqual(touch["seen"]["count"], 2)
        self.assertEqual(touch["origin"]["run"], "run-a")
        self.assertEqual(touch["provenance"]["legacy_binary_sha256"], "l" * 64)
        self.assertEqual(touch["provenance"]["seed"], "2026-12-17")
        self.assertEqual(touch["case"]["cmd"], "touch_seq")
        self.assertIn("corpus.py replay", touch["replay"])
        self.assertEqual([e["id"] for e in entries], sorted(e["id"] for e in entries))
        self.assertTrue((self.store / "SHA256SUMS").is_file())

    def test_the_same_divergence_from_another_host_counts_and_is_seen_there(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a", extra={"host": "hp-a"})
        a_run(self.rows, self.findings()[1:3])
        corpus.add(self.store, self.rows, self.summary, run="run-b", extra={"host": "hp-b"})
        entries = corpus.load_store(self.store)
        self.assertEqual(len(entries), 3)
        touch = [e for e in entries if e["kind"] == "touch_seq"][0]
        self.assertEqual(touch["seen"]["count"], 4)
        self.assertEqual(touch["seen"]["hosts"], ["hp-a", "hp-b"])
        self.assertEqual(touch["seen"]["runs"], ["run-a", "run-b"])

    def test_a_minimized_seeing_replaces_the_case_and_keeps_what_it_shrank_from(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        touch_id = [e for e in corpus.load_store(self.store) if e["kind"] == "touch_seq"][0]["id"]
        smaller = row("f1-min", "touch_seq", {"events": ["down"]}, {"trace": [{"t": "a"}, {"t": "b"}]}, {"trace": [{"t": "a"}, {"t": "c"}]})
        a_run(self.rows, [smaller])
        corpus.add(self.store, self.rows, self.summary, run="run-a-shrink", minimized=True, shrank_from=touch_id)
        touch = [e for e in corpus.load_store(self.store) if e["kind"] == "touch_seq"][0]
        self.assertEqual(touch["case"]["events"], ["down"])
        self.assertEqual(touch["case"]["id"], "f1-min")
        self.assertTrue(touch["origin"]["minimized"])
        self.assertEqual(touch["seen"]["count"], 3)

    def test_verify_holds_and_a_tampered_entry_does_not(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        self.assertTrue(corpus.verify(self.store)["ok"])
        path = self.store / corpus.FILE
        lines = path.read_text().splitlines()
        first = json.loads(lines[0])
        first["verdict"] = "line-mismatch"
        path.write_text("\n".join([json.dumps(first, sort_keys=True)] + lines[1:]) + "\n")
        said = corpus.verify(self.store)
        self.assertFalse(said["ok"])
        self.assertEqual(said["signature_mismatch"], [first["id"]])

    def test_replay_rows_are_what_the_orchestrator_reads(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        entries = corpus.load_store(self.store)
        entry = [e for e in entries if e["kind"] == "touch_seq"][0]
        rows, left_out = corpus.cases_of([entry])
        self.assertEqual(left_out, [])
        out = self.dir / "cases.jsonl"
        a_run(out, rows)
        self.assertEqual(corpus.main(["replay", "--store", str(self.store), "--ids", entry["id"], "--out", str(out), "--quiet"]), 0)
        try:
            import orchestrator
        except Exception:  # the tool's own imports are not what this test is about
            self.skipTest("orchestrator.py does not import here")
        cases = orchestrator.read_cases([str(out)])
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["id"], entry["case"]["id"])
        self.assertEqual(cases[0]["cmd"], entry["kind"])

    def test_export_is_the_same_bytes_twice_and_restores_verified(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        one, two = self.dir / "one.tar", self.dir / "two.tar"
        first = corpus.export(self.store, one, host="hp-a")
        second = corpus.export(self.store, two, host="hp-a")
        self.assertEqual(first["tar_sha256"], second["tar_sha256"])
        self.assertEqual(one.read_bytes(), two.read_bytes())
        elsewhere = self.dir / "elsewhere"
        said = corpus.restore(elsewhere, one)
        self.assertTrue(said["verified"])
        self.assertEqual(said["added"], 3)
        self.assertEqual(corpus.store_digest(elsewhere), corpus.store_digest(self.store))
        with tarfile.open(one) as tar:
            self.assertEqual(sorted(tar.getnames()), ["MANIFEST.json", "SHA256SUMS", corpus.FILE])

    def test_a_tampered_export_is_refused_before_it_is_read(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        tar_path = self.dir / "c.tar"
        corpus.export(self.store, tar_path)
        with tarfile.open(tar_path) as tar:
            members = {m.name: m for m in tar.getmembers()}
            bodies = {name: tar.extractfile(m).read() for name, m in members.items()}
        bodies[corpus.FILE] = bodies[corpus.FILE].replace(b"value-mismatch", b"parity-matc")
        rebuilt = io.BytesIO()
        with tarfile.open(fileobj=rebuilt, mode="w") as tar:
            for name, body in bodies.items():
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(body), 0
                tar.addfile(info, io.BytesIO(body))
        bad = self.dir / "bad.tar"
        bad.write_bytes(rebuilt.getvalue())
        with self.assertRaises(SystemExit):
            corpus.restore(self.dir / "fresh", bad)

    def test_an_entry_that_still_carries_a_seed_is_refused_on_import_and_never_exported(self):
        # a tar of a store written before the guard read the answers (review #651 F1)
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        kept = [e for e in corpus.load_store(self.store) if e["kind"] == "host_import_mnemonic"][0]
        raw = json.loads(json.dumps(kept))
        raw["port"] = {"words": OTHER_WORDS}
        body = corpus.canonical(raw) + "\n"
        sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
        tar_path = self.dir / "raw.tar"
        with tarfile.open(tar_path, "w") as tar:
            for name, text in ((corpus.FILE, body), ("SHA256SUMS", f"{sha}  {corpus.FILE}\n"), ("MANIFEST.json", json.dumps({"sha256": sha}))):
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(text.encode("utf-8")), 0
                tar.addfile(info, io.BytesIO(text.encode("utf-8")))
        said = corpus.restore(self.dir / "elsewhere", tar_path)
        self.assertTrue(said["verified"])
        self.assertEqual((said["brought"], said["added"], said["store"]), (1, 0, 0))
        self.assertEqual(list(said["refused"]), [raw["id"]])
        self.assertEqual(said["refused"][raw["id"]], ["a valid mnemonic that is not the test mnemonic"])
        self.assertEqual(corpus.seed_shaped([raw, kept]), {raw["id"]: ["a valid mnemonic that is not the test mnemonic"]})
        corpus.save_store(self.dir / "rawstore", [raw])
        with self.assertRaises(SystemExit):
            corpus.export(self.dir / "rawstore", self.dir / "raw-out.tar")

    def test_prune_keeps_the_confirmed_and_the_most_seen(self):
        rows = []
        for index in range(6):
            rows.append(row("r%d" % index, "path_parse", {"path": "m/%d" % index}, {"v": index}, {"v": index + 1}))
        a_run(self.rows, rows)
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        for _ in range(3):
            a_run(self.rows, rows[:1])
            corpus.add(self.store, self.rows, self.summary, run="run-a")
        entries = corpus.load_store(self.store)
        entries[1]["status"] = "confirmed"
        confirmed = entries[1]["id"]
        corpus.save_store(self.store, entries)
        r0_id, _ = corpus.entry_of(rows[0], {}, "x", 1.0)
        said = corpus.prune(self.store, keep=3)
        self.assertEqual((said["before"], said["after"]), (6, 3))
        kept = {e["id"]: e for e in corpus.load_store(self.store)}
        self.assertIn(confirmed, kept)
        self.assertEqual(kept[r0_id]["seen"]["count"], 4)
        self.assertEqual(sorted(said["dropped"]), sorted(set(e["id"] for e in entries) - set(kept)))

    def test_summary_counts_by_status_kind_and_verdict(self):
        a_run(self.rows, self.findings())
        corpus.add(self.store, self.rows, self.summary, run="run-a")
        said = corpus.summary_of(corpus.load_store(self.store))
        self.assertEqual(said["entries"], 3)
        self.assertEqual(said["by_status"], {"new": 3})
        self.assertEqual(said["seen_total"], 4)
        self.assertEqual(said["top"][0]["count"], 2)


if __name__ == "__main__":
    unittest.main()
