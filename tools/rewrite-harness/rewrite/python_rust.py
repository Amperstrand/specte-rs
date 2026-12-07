"""Migration `python-rust`: one Python module plus the unit tests that import it become one
Rust source file. Gates: `cargo check`, contract parity, `cargo test`, and a differential
replay of calls recorded from the legacy module."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

from . import vectors
from .config import Config
from .contracts import describe_test, extract_source, sha8
from .contracts_py import PortContract, TestFile, describe_module, extract_module
from .extract import extract_rust
from .migration import Migration, Unit, golden_block, iter_sources, read_python
from .rustgates import DifferentialGate, PortContractGate, RustCompileGate, RustTestGate

DEFAULT_TOML_RUST = """# rw.toml -- rewrite-harness configuration for a software port (Python module + its tests -> Rust).
# Paths are relative to this file.

migration = "python-rust"
root = "."
include = ["src/*.py"]                  # the modules to port
test_include = ["test/**/test_*.py"]    # a test file that imports a module becomes part of its unit
exclude = []

# What the port may use (Cargo.toml dependency lines). Third-party Python packages listed
# here are treated as portable; any other third-party import makes a module "complex".
rust_deps = []
portable_imports = []
rust_edition = "2021"
rust_offline = true                     # never touch the network while gating
require_tests = true                    # a module no test imports has no recorded oracle
require_differential = false            # fail a unit when no recorded call could be compared

# Recording the oracle from the legacy module:
# source_python = ["/path/to/python"]
# source_pythonpath = ["src"]           # where the legacy module is importable
# source_prelude = ""                   # Python run before importing it (stubs, sys.path fixes)
vector_extra = true                     # also record generated inputs for functions the tests call
# vector_exclude = ["get_random_bytes"] # functions never called by the recorder

max_repairs = 3
jobs = 1                                # cargo builds are heavy; keep the default low

[backend]
name = "opencode"                       # opencode | copilot | openai | mock
provider = "zai-coding-plan"
model = "glm-5.3-flash"
timeout = 900                           # a whole module is a long completion; 300s cut one off
# variant = "low"                       # reasoning effort, when the provider supports it
base_url = "http://127.0.0.1:4196"
autostart = true
# lean = true                           # serve with MCPs off and a one-line agent prompt
# agent = "rw"
"""


def _dotted_name(path: Path) -> str:
    """Import name of a module: the path relative to the first ancestor without __init__.py."""
    parts = [path.stem]
    parent = path.parent
    while (parent / "__init__.py").exists():
        parts.append(parent.name)
        parent = parent.parent
    return ".".join(reversed(parts))


def _imported_modules(tree) -> set[str]:
    """Dotted module names a test file may be importing (package modules included)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            for a in node.names:
                names.add(a.name)
    return names


class PythonRustMigration(Migration):
    name = "python-rust"
    default_toml = DEFAULT_TOML_RUST

    def discover(self, root: Path, cfg: Config):
        mods, skipped = iter_sources(root, cfg, cfg.include)
        tests, _ = iter_sources(root, cfg, cfg.test_include)
        by_module: dict[str, list[Path]] = {}
        for t in tests:
            _, err, tree = read_python(t)
            if err:
                skipped.append((t.relative_to(root).as_posix(), err))
                continue
            for name in _imported_modules(tree):
                by_module.setdefault(name, []).append(t)

        units: list[Unit] = []
        for m in mods:
            rel = m.relative_to(root).as_posix()
            text, err, _ = read_python(m)
            if err:
                skipped.append((rel, err))
                continue
            module = extract_module(m, text, portable=tuple(cfg.portable_imports))
            module.name = _dotted_name(m)  # `apps.wallets.wallet`, not `wallet`
            if not module.functions and not module.classes:
                skipped.append((rel, "no functions or classes"))
                continue
            tfiles: list[TestFile] = []
            for t in dict.fromkeys(by_module.get(module.name, [])):
                ttext, terr, _ = read_python(t)
                if terr:
                    continue
                tfiles.append(TestFile(t.relative_to(root).as_posix(), extract_source(t, ttext), ttext))
            if not tfiles and cfg.require_tests:
                skipped.append((rel, "no test file imports it"))
                continue
            port = PortContract(module=module, tests=tfiles, module_name=module.name, module_rel=rel)
            digest = text + "".join(tf.text for tf in tfiles)
            units.append(Unit(
                id=f"{rel}#{sha8(digest)}", path=m, rel=rel, text=text, contract=port,
                out_rel=str(Path(rel).with_suffix(".rs")),
                extra=[(f"Tests to port: {tf.rel}", tf.text) for tf in tfiles]))
        return units, skipped

    def unit_for(self, cfg: Config, path: Path) -> Unit | None:
        target = Path(path).resolve()
        units, _ = self.discover(Path(cfg.root).resolve(), cfg)
        for u in units:
            if u.path.resolve() == target or u.rel == str(path):
                return u
        return None

    def describe(self, unit: Unit) -> str:
        port: PortContract = unit.contract
        lines = [describe_module(port.module)]
        for tf in port.tests:
            lines.append(f"\nTests to port: {tf.rel} ({len(tf.contract.tests)} tests)")
            lines.extend(describe_test(t) for t in tf.contract.tests)
        return "\n".join(lines)

    def prompt_vars(self, cfg: Config, unit: Unit) -> dict:
        return {
            "target_path": unit.out_rel,
            "rust_deps": "; ".join(cfg.rust_deps) if cfg.rust_deps else "none, std only",
            "rust_edition": cfg.rust_edition,
            "tests_block": self.extra_block(unit),
            "differential_note": self._differential_note(cfg, unit),
        }

    def _differential_note(self, cfg: Config, unit: Unit) -> str:
        default = ("Calls of the legacy module on the tests' own arguments are recorded and will be "
                   "replayed against your functions; every result must match.")
        try:
            path = vectors.vectors_path(cfg, unit.contract)
            if not path.exists():
                return default
            doc = json.loads(path.read_text(encoding="utf-8"))
            n = sum(1 for v in doc.get("vectors", []) if v.get("status") in ("comparable", "raises"))
            if n:
                return (f"{n} calls of the legacy module are recorded and will be replayed against your "
                        f"functions with the same arguments; every result must match.")
            return "No call of the legacy module could be recorded for comparison."
        except Exception:
            return default

    def fingerprint(self, cfg: Config) -> str:
        blob = "|".join([json.dumps(cfg.rust_deps), cfg.rust_edition, golden_block(cfg)])
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]

    def extract(self, reply: str):
        return extract_rust(reply)

    def gates(self, cfg: Config) -> list:
        return [RustCompileGate(), PortContractGate(), RustTestGate(), DifferentialGate()]

    def prepare(self, cfg: Config, unit: Unit, ledger, label: str) -> None:
        doc = vectors.record_vectors(cfg, unit.contract)
        stats = doc.get("stats", {})
        ledger.append({"kind": "oracle", "unit": unit.id, "label": label, "stats": stats})
