"""python-rust migration: the module contract, the Rust scanner, the recorded oracle and the
gates, exercised on the worked example (examples/golden-rs)."""

import re
import shutil
from pathlib import Path

import pytest

from rewrite import vectors
from rewrite.backends import MockBackend
from rewrite.config import BackendConfig, Config
from rewrite.contracts import Violation, extract_source
from rewrite.contracts_py import PortContract, TestFile, describe_module, extract_module
from rewrite.contracts_rs import check_port_parity, parse_rust
from rewrite.extract import extract_rust
from rewrite.ledger import Ledger
from rewrite.migration import get_migration
from rewrite.pipeline import discover, run_gates, run_unit

from conftest import ROOT

GOLDEN = ROOT / "examples" / "golden-rs"
GOLDEN_RS = (GOLDEN / "tags.rs").read_text(encoding="utf-8")
HAS_CARGO = shutil.which("cargo") is not None
needs_cargo = pytest.mark.skipif(not HAS_CARGO, reason="cargo not installed")


@pytest.fixture(scope="session")
def rust_state(tmp_path_factory):
    """One state dir for every cargo test: the shared target dir compiles serde_json once."""
    return tmp_path_factory.mktemp("rw-rust")


@pytest.fixture
def port_cfg(rust_state):
    return Config(root=ROOT / "examples", state_dir=rust_state,
                  include=["golden-rs/tags.py"], test_include=["golden-rs/test_tags.py"],
                  migration="python-rust", backend=BackendConfig(name="mock"))


def _unit(cfg):
    units, skipped = discover(cfg)
    assert skipped == []
    assert len(units) == 1
    return units[0]


def _codes(vs):
    return [v.code for v in vs if v.severity == "error"]


# --------------------------------------------------------------------------- #
# Contracts
# --------------------------------------------------------------------------- #

def test_module_contract_names_what_must_survive_the_port():
    c = extract_module(GOLDEN / "tags.py")
    assert [f.name for f in c.functions] == ["slugify", "top_tags"]
    assert c.functions[1].params == ["tags", "limit"] and c.functions[1].positional == 2
    assert c.functions[1].reads_state == ["MAX_TAGS"] and c.functions[0].reads_state == []
    assert [(k.name, k.value, k.literal) for k in c.constants] == [("MAX_TAGS", "3", True)]
    assert c.difficulty == "simple" and c.reasons == []
    text = describe_module(c)
    assert "MAX_TAGS = 3" in text and "reads module state: MAX_TAGS" in text
    assert "- slugify(text) [lines 7-15]" in text


def test_module_difficulty_flags_what_a_cheap_port_cannot_mirror(tmp_path):
    src = tmp_path / "mod.py"
    src.write_text("import ucryptolib\nimport embit\n\nasync def go():\n    pass\n\n"
                   "def gen():\n    yield 1\n\n\ndef setter():\n    global pool\n    pool = 1\n")
    c = extract_module(src, portable=("embit",))
    assert c.difficulty == "complex"
    assert "imports MicroPython/hardware module 'ucryptolib'" in c.reasons
    assert not any("embit" in r for r in c.reasons)
    assert "go: async" in c.reasons and "gen: generator" in c.reasons
    assert "setter: assigns module state (pool)" in c.reasons
    c2 = extract_module(src)
    assert "imports third-party package 'embit' (no crate configured)" in c2.reasons


def test_module_contract_sees_code_defined_under_import_time_branches(tmp_path):
    src = tmp_path / "branchy.py"
    src.write_text("import platform\nif platform.simulator:\n    def conv(t):\n        return t\n"
                   "else:\n    def conv(t):\n        return t - 1\n")
    c = extract_module(src)
    assert [f.name for f in c.functions] == ["conv", "conv"]
    assert c.branching == ["conv", "conv"]
    assert "Defined under import-time branches (port every branch): conv, conv" in describe_module(c)


def test_rust_scanner_finds_items_tests_and_constants():
    r = parse_rust(GOLDEN_RS)
    assert r.error is None
    assert [(f.name, f.path, f.is_test) for f in r.fns][:2] == [("slugify", [], False), ("top_tags", [], False)]
    assert len(r.tests) == 6 and all(f.path == ["tests"] for f in r.fns if f.is_test)
    assert [f.asserts for f in r.fns if f.is_test] == [3, 1, 2, 1, 1, 2]
    assert [n for n, _ in r.consts] == ["MAX_TAGS"]
    assert ("mod", "tests") in r.types and r.uses == ["use super::*;"] and r.deps == []


def test_rust_scanner_handles_generics_impls_raw_strings_and_ignore():
    src = (
        "use std::collections::BTreeMap;\nuse sha2::{Digest, Sha256};\n"
        "pub(crate) const N: u8 = b'x'.len() as u8;\n"
        "pub fn generic<T: Clone>(x: T) -> T { x }\n"
        "impl Foo { pub fn method(&self) -> bool { true } }\n"
        "pub enum Error { #[error('x')] Bad, Missing(u8) }\n"
        "const RAW: &str = r#\"brace { inside \"#;\n"
        "#[cfg(test)]\nmod tests {\n    #[test]\n    #[ignore]\n    fn skipped() { assert!(1 == 1); }\n"
        "    fn helper() {}\n}\n")
    r = parse_rust(src)
    by = {f.name: f for f in r.fns}
    assert by["generic"].generic and by["generic"].is_pub
    assert by["method"].is_method and by["helper"].path == ["tests"]
    assert by["skipped"].is_test and by["skipped"].is_ignore and r.ignored_tests == ["skipped"]
    assert r.tests == [] and ("impl", "Foo") in r.types
    assert sorted(r.variants) == ["Bad", "Missing"] and ("enum", "Error") in r.types
    assert [n for n, _ in r.consts] == ["N", "RAW"] and r.deps == ["sha2", "std"]


def test_port_parity_is_clean_on_the_golden_and_names_what_is_missing():
    port = PortContract(module=extract_module(GOLDEN / "tags.py"),
                        tests=[TestFile("test_tags.py", extract_source(GOLDEN / "test_tags.py"),
                                        (GOLDEN / "test_tags.py").read_text(encoding="utf-8"))],
                        module_name="tags", module_rel="tags.py")
    assert check_port_parity(port, parse_rust(GOLDEN_RS), GOLDEN_RS) == []

    dropped = GOLDEN_RS.replace("pub const MAX_TAGS: usize = 3;", "const OTHER: usize = 3;")
    codes = _codes(check_port_parity(port, parse_rust(dropped), dropped))
    assert codes == ["missing_constant"]

    no_test = GOLDEN_RS.split("fn test_top_tags_default_limit")[0] + "}\n"
    vs = check_port_parity(port, parse_rust(no_test), no_test)
    assert "missing_test" in _codes(vs)
    assert any("rw-omit: test_top_tags_default_limit_is_max_tags" in v.message for v in vs)

    declared = "// rw-omit: test_top_tags_default_limit_is_max_tags: relies on the default argument\n" + no_test
    vs = check_port_parity(port, parse_rust(declared), declared)
    assert _codes(vs) == [] and any(v.code == "omitted_test" for v in vs)

    weakened = GOLDEN_RS.replace('assert_eq!(slugify("!!!"), "");\n', "")
    vs = check_port_parity(port, parse_rust(weakened), weakened)
    assert _codes(vs) == [] and any(v.code == "fewer_asserts" for v in vs)

    as_method = GOLDEN_RS.replace("pub fn slugify(text: &str)", "impl Tags {\npub fn slugify(text: &str)", 1)
    as_method = as_method.replace("out.trim_matches('-').to_string()\n}", "out.trim_matches('-').to_string()\n}\n}", 1)
    assert "fn_is_method" in _codes(check_port_parity(port, parse_rust(as_method), as_method))


def test_extract_rust_fails_closed():
    clean, why = extract_rust("Sure:\n\n```rust\n" + GOLDEN_RS + "```\nDone.")
    assert why == "ok" and clean.startswith("//!") and "Done." not in clean
    clean, why = extract_rust("Here it is.\n" + GOLDEN_RS)
    assert why == "ok" and clean.startswith("//!")
    assert extract_rust("I cannot port this.")[0] is None
    assert extract_rust("```rust\nstruct X;\n```")[0] is None
    assert extract_rust("   \n")[0] is None


# --------------------------------------------------------------------------- #
# Discovery and the recorded oracle
# --------------------------------------------------------------------------- #

def test_discovery_pairs_a_module_with_the_tests_that_import_it(port_cfg):
    u = _unit(port_cfg)
    assert u.rel == "golden-rs/tags.py" and u.out_rel == "golden-rs/tags.rs"
    assert u.difficulty == "simple" and u.test_count == 6 and u.assert_count == 10
    assert [label for label, _ in u.extra] == ["Tests to port: golden-rs/test_tags.py"]
    assert u.id.startswith("golden-rs/tags.py#") and u.file_stem.startswith("golden-rs__tags.py-")
    assert get_migration("python-rust").describe(u).startswith("Source module: tags.py")
    assert get_migration("python-rust").extra_block(u).startswith("## Tests to port: golden-rs/test_tags.py\n```python")


def test_a_module_no_test_imports_is_skipped_not_guessed(port_cfg, tmp_path):
    (ROOT / "examples" / "golden-rs" / "tags.py").exists()  # sanity
    cfg = Config(**{**port_cfg.__dict__, "include": ["golden-rs/*.py"]})
    units, skipped = discover(cfg)
    assert [u.rel for u in units] == ["golden-rs/tags.py"]
    assert ("golden-rs/test_tags.py", "no test file imports it") in skipped


def test_record_vectors_harvests_the_tests_own_calls(port_cfg):
    u = _unit(port_cfg)
    cfg = Config(**{**port_cfg.__dict__, "state_dir": port_cfg.resolved_state_dir() / "v1"})
    doc = vectors.record_vectors(cfg, u.contract)
    # 7 direct calls plus the loop-parametrised one (4 texts), none skipped
    assert doc["stats"]["harvested"] == 11 and doc["stats"]["comparable"] >= 10
    assert doc["stats"].get("argument is not a literal expression", 0) == 0
    loop = [v for v in doc["vectors"] if v["origin"].endswith("never_starts_or_ends_with_a_dash:17")]
    assert sorted(v["args"][0]["v"] for v in loop) == ["", " - ", "-a-", "a b"]
    # The stamp is the enclosing git commit when the source tree has one (the harness
    # lives inside a repository), and None when it has none.
    commit = doc["recorded_from"]["commit"]
    assert commit is None or (isinstance(commit, str) and len(commit) == 40)
    assert "python" in doc["recorded_from"]
    by_origin = {v["origin"].split(":")[0]: v for v in doc["vectors"]}
    assert by_origin["golden-rs/test_tags.py"]["status"] == "comparable"
    first = doc["vectors"][0]
    assert first["fn"] == "slugify" and first["args"] == [{"t": "str", "v": "Hello World"}]
    assert first["legacy"] == {"result": {"t": "str", "v": "hello-world"}}
    # keyword and default arguments are resolved to the effective positional call
    limited = [v for v in doc["vectors"] if v["origin"].endswith("test_top_tags_respects_limit:27")]
    assert limited[0]["args"][1] == {"t": "int", "v": 2}
    again = vectors.record_vectors(cfg, u.contract)
    assert again == doc  # recorded once from the legacy side, then reused


def test_generated_vectors_vary_one_argument_and_can_be_switched_off(port_cfg):
    u = _unit(port_cfg)
    with_extra = vectors.record_vectors(Config(**{**port_cfg.__dict__, "state_dir": port_cfg.resolved_state_dir() / "v2"}), u.contract)
    assert with_extra["stats"]["generated"] > 0
    assert any(v["origin"].startswith("extra:top_tags:arg0") for v in with_extra["vectors"])
    without = vectors.record_vectors(Config(**{**port_cfg.__dict__, "state_dir": port_cfg.resolved_state_dir() / "v3", "vector_extra": False}), u.contract)
    assert without["stats"]["generated"] == 0 and not any(v["origin"].startswith("extra:") for v in without["vectors"])


def test_nondeterministic_calls_are_excluded_from_the_oracle(tmp_path):
    (tmp_path / "rnd.py").write_text("import os\n\n\ndef noisy(n):\n    return os.urandom(n)\n\n\ndef quiet(n):\n    return n * 2\n")
    (tmp_path / "test_rnd.py").write_text("import rnd\n\n\ndef test_all():\n    assert len(rnd.noisy(4)) == 4\n    assert rnd.quiet(2) == 4\n")
    cfg = Config(root=tmp_path, state_dir=tmp_path / ".rewrite", include=["rnd.py"], test_include=["test_*.py"],
                 migration="python-rust", backend=BackendConfig(name="mock"))
    u, = discover(cfg)[0]
    doc = vectors.record_vectors(cfg, u.contract)
    status = {(v["fn"], v["status"]) for v in doc["vectors"]}
    assert ("quiet", "comparable") in status and ("noisy", "nondeterministic") in status
    # `noisy(0)` really is deterministic (os.urandom(0) is b""); everything else of noisy is excluded
    assert all(v["args"] == [{"t": "int", "v": 0}] for v in doc["vectors"]
               if v["fn"] == "noisy" and v["status"] == "comparable")


def test_dispatcher_follows_the_ports_own_signatures(port_cfg):
    u = _unit(port_cfg)
    code, notes = vectors.dispatcher_source(u.contract, GOLDEN_RS)
    assert notes == []
    assert '"slugify" => {' in code and "super::slugify(&a0)" in code and "let a0: String = dec_str(&args[0]);" in code
    assert "super::top_tags(&a0, a1)" in code and "let a1: usize = dec_uint(&args[1]) as usize;" in code
    private = GOLDEN_RS.replace("pub fn top_tags", "fn top_tags")
    code, notes = vectors.dispatcher_source(u.contract, private)
    assert notes == [] and "super::top_tags(&a0, a1)" in code  # private items are callable from a child module
    odd = GOLDEN_RS.replace("tags: &[String], limit: usize", "tags: &BTreeMap<String, Vec<u8>>, limit: usize")
    code, notes = vectors.dispatcher_source(u.contract, odd)
    assert any(n.startswith("top_tags: parameter") for n in notes)


def test_dispatcher_drives_borrowed_str_slices_and_lifetime_only_generics(port_cfg):
    """The first real port chose `fn top_tags<'a>(tags: &[&'a str], limit: usize) -> Vec<&'a str>`:
    a lifetime is not a type generic, and a slice of string references is driven through
    owned storage plus a borrowed view."""
    u = _unit(port_cfg)
    borrowed = GOLDEN_RS.replace(
        "pub fn top_tags(tags: &[String], limit: usize) -> Vec<String> {",
        "pub fn top_tags<'a>(tags: &[&'a str], limit: usize) -> Vec<&'a str> {")
    r = parse_rust(borrowed)
    assert [f for f in r.fns if f.name == "top_tags"][0].generic is False
    code, notes = vectors.dispatcher_source(u.contract, borrowed)
    assert notes == []
    assert "let a0: Vec<String> = dec_seq_str(&args[0]);" in code
    assert "let a0_v: Vec<&str> = a0.iter().map(|s| s.as_str()).collect();" in code
    assert "super::top_tags(&a0_v, a1)" in code
    truly_generic = GOLDEN_RS.replace("pub fn top_tags(tags", "pub fn top_tags<T: Clone>(tags")
    _, notes = vectors.dispatcher_source(u.contract, truly_generic)
    assert notes == ["top_tags: generic function, not driven"]


# --------------------------------------------------------------------------- #
# Gates and the loop (cargo)
# --------------------------------------------------------------------------- #

@needs_cargo
def test_compare_agrees_with_the_golden_and_catches_a_wrong_port(port_cfg):
    u = _unit(port_cfg)
    port_cfg.current_source_path = str(u.path)
    ok, violations, warnings, summary = vectors.compare(port_cfg, u.contract, GOLDEN_RS)
    assert ok, (violations, warnings)
    assert "recorded call(s) agree with the legacy module" in summary
    wrong = GOLDEN_RS.replace("seen.len() < limit", "seen.len() <= limit")
    ok, violations, warnings, summary = vectors.compare(port_cfg, u.contract, wrong)
    assert not ok and "differ" in summary
    assert any("top_tags" in v for v in violations), violations
    panicking = GOLDEN_RS.replace("let mut seen: Vec<String> = Vec::new();", "panic!(\"boom\");\n    let mut seen: Vec<String> = Vec::new();")
    ok, violations, _, _ = vectors.compare(port_cfg, u.contract, panicking)
    assert not ok and any("panics" in v for v in violations), violations


@needs_cargo
def test_gates_pass_the_golden_and_name_what_is_broken(port_cfg):
    u = _unit(port_cfg)
    port_cfg.current_source_path = str(u.path)
    gates = get_migration("python-rust").gates(port_cfg)
    assert [g.name for g in gates] == ["rust_compile", "contract", "rust_test", "differential"]
    results = run_gates(u, gates, GOLDEN_RS, port_cfg)
    assert [r.ok for r in results] == [True] * 4, [(r.name, r.summary, r.violations) for r in results]

    broken = GOLDEN_RS.replace('pub const MAX_TAGS: usize = 3;', 'pub const MAX_TAGS: usize = "3";')
    results = run_gates(u, gates, broken, port_cfg)
    by = {r.name: r for r in results}
    # the compiler's own words, with line and column, become the repair prompt
    assert not by["rust_compile"].ok
    assert any("src/lib.rs:4:29" in v and "error[E0308]" in v and "expected `usize`, found `&str`" in v
               for v in by["rust_compile"].violations), by["rust_compile"].violations
    assert by["rust_test"].summary == "skipped: gate 'rust_compile' did not pass"
    assert by["differential"].summary == "skipped: gate 'rust_compile' did not pass"

    failing = GOLDEN_RS.replace('assert_eq!(slugify("!!!"), "");', 'assert_eq!(slugify("!!!"), "!");')
    by = {r.name: r for r in run_gates(u, gates, failing, port_cfg)}
    assert by["rust_compile"].ok and not by["rust_test"].ok
    assert any("test_slugify_basic' FAILED" in v and 'left: ""' in v and 'right: "!"' in v
               for v in by["rust_test"].violations), by["rust_test"].violations
    assert by["differential"].ok  # the port itself is right; only its test is wrong


@needs_cargo
def test_run_unit_repairs_a_broken_port_with_the_compiler_output(port_cfg):
    u = _unit(port_cfg)
    broken = GOLDEN_RS.replace("seen.len() < limit", "seen.len() < limitr")
    ledger = Ledger(port_cfg.resolved_state_dir() / "ledger.jsonl")
    backend = MockBackend([broken, GOLDEN_RS])
    r = run_unit(u, port_cfg, backend, ledger, "main")
    assert r["verdict"] == "done" and r["attempt"] == 1
    repair = backend.calls[1][1]
    assert "GATE rust_compile" in repair and "limitr" in repair and "```rust" in repair
    assert re.search(r"\d+ calls of the legacy module are recorded", backend.calls[0][1])  # the oracle, never its results
    first_prompt = backend.calls[0][1]
    assert '{"t":' not in first_prompt  # no encoded recording leaks into the prompt
    assert "'a-b-c-d'" not in first_prompt  # a result the model could only know from the recording
    out = port_cfg.resolved_state_dir() / "out" / "golden-rs" / "tags.rs"
    assert out.read_text(encoding="utf-8") == GOLDEN_RS.rstrip("\n") + "\n"
    kinds = [e["kind"] for e in ledger.events()]
    assert kinds.count("oracle") == 1 and kinds.count("generate") == 2
