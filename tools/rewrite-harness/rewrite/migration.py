"""Migrations: what a rewrite is. The loop (inventory -> generate -> gates -> repair ->
verdict -> ledger) is generic; a Migration supplies the unit, the contract shown to the
model and checked afterwards, the prompt variables, the artifact extractor and the gates.
"""

from __future__ import annotations

import ast
import fnmatch
from dataclasses import dataclass, field
from pathlib import Path

from .config import PACKAGE_DIR, Config

_INSTANCES: dict[str, "Migration"] = {}


@dataclass
class Unit:
    """One thing to rewrite. `contract` is migration specific and must expose
    `.difficulty` and `.reasons`; `extra` holds further sources shown in the prompt."""
    id: str
    path: Path
    rel: str
    text: str
    contract: any
    out_rel: str = ""  # target path, relative to <state>/out
    extra: list[tuple[str, str]] = field(default_factory=list)

    @property
    def difficulty(self) -> str:
        return self.contract.difficulty

    @property
    def reasons(self) -> list[str]:
        return self.contract.reasons

    @property
    def test_count(self) -> int:
        return count_tests(self.contract)

    @property
    def assert_count(self) -> int:
        return count_asserts(self.contract)

    @property
    def target_suffix(self) -> str:
        return Path(self.out_rel).suffix or ".robot"

    @property
    def file_stem(self) -> str:
        """Filesystem-safe stem for attempt artifacts (no slashes, no '#')."""
        return self.rel.replace("/", "__") + "-" + self.id.rsplit("#", 1)[-1]


def count_tests(contract) -> int:
    tests = getattr(contract, "tests", None) or []
    return sum(count_tests(t.contract) if hasattr(t, "contract") else 1 for t in tests)


def count_asserts(contract) -> int:
    tests = getattr(contract, "tests", None) or []
    return sum(count_asserts(t.contract) if hasattr(t, "contract") else getattr(t, "asserts", 0)
               for t in tests)


class Migration:
    name: str = ""
    default_toml: str = ""

    # -- what is a unit -----------------------------------------------------
    def discover(self, root: Path, cfg: Config) -> tuple[list[Unit], list[tuple[str, str]]]:
        raise NotImplementedError

    def unit_for(self, cfg: Config, path: Path) -> Unit | None:
        raise NotImplementedError

    # -- what the model is told, and what is checked ------------------------
    def describe(self, unit: Unit) -> str:
        raise NotImplementedError

    def system_vars(self, cfg: Config, unit: Unit) -> dict:
        return {}

    def prompt_vars(self, cfg: Config, unit: Unit) -> dict:
        return {}

    def repair_vars(self, cfg: Config, unit: Unit) -> dict:
        return {k: v for k, v in self.prompt_vars(cfg, unit).items() if k != "golden_block"}

    def fingerprint(self, cfg: Config) -> str:
        """Everything outside the templates that changes the prompt (for the ledger hash)."""
        return ""

    def extract(self, reply: str) -> tuple[str | None, str]:
        raise NotImplementedError

    def gates(self, cfg: Config) -> list:
        raise NotImplementedError

    def prepare(self, cfg: Config, unit: Unit, ledger, label: str) -> None:
        """Hook run once per unit before the first generation (e.g. record the oracle)."""
        return None

    # -- templates ----------------------------------------------------------
    def templates_dir(self, cfg: Config) -> Path:
        if cfg.template_dir:
            return Path(cfg.template_dir)
        project = Path(cfg.root) / "prompts" / self.name
        if project.is_dir():
            return project
        return PACKAGE_DIR / "prompts" / self.name

    def template_path(self, cfg: Config, name: str) -> Path:
        p = self.templates_dir(cfg) / name
        return p if p.exists() else PACKAGE_DIR / "prompts" / self.name / name

    def extra_block(self, unit: Unit) -> str:
        parts = [f"## {label}\n```python\n{text.rstrip()}\n```" for label, text in unit.extra]
        return "\n\n".join(parts) if parts else "(none)"


def get_migration(name: str) -> Migration:
    if name not in _INSTANCES:
        if name == "pytest-robot":
            from .pytest_robot import PytestRobotMigration
            _INSTANCES[name] = PytestRobotMigration()
        elif name == "python-rust":
            from .python_rust import PythonRustMigration
            _INSTANCES[name] = PythonRustMigration()
        else:
            raise SystemExit(f"rw.toml: unknown migration '{name}' (known: pytest-robot, python-rust)")
    return _INSTANCES[name]


# --------------------------------------------------------------------------- #
# Shared discovery helpers
# --------------------------------------------------------------------------- #

def _resolve(cfg: Config, p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else Path(cfg.root) / q


def golden_block(cfg: Config) -> str:
    parts = []
    for i, g in enumerate(cfg.golden, 1):
        p = _resolve(cfg, g)
        if p.exists():
            lang = {".py": "python", ".robot": "robotframework", ".rs": "rust"}.get(p.suffix, "")
            text = p.read_text(encoding="utf-8")
            parts.append(f"## Example {i} ({p.name})\n```{lang}\n{text.rstrip()}\n```")
    return "\n\n".join(parts) if parts else "(no examples)"


def context_block(cfg: Config) -> str:
    parts = []
    for g in cfg.context_files:
        p = _resolve(cfg, g)
        if p.exists():
            parts.append(f"## {p.name}\n{p.read_text(encoding='utf-8').strip()}")
    return ("\n# Project context\n" + "\n\n".join(parts) + "\n") if parts else ""


def iter_sources(root: Path, cfg: Config, globs: list[str]) -> tuple[list[Path], list[tuple[str, str]]]:
    """Python files matching `globs` under `root`, minus the excluded ones."""
    files: list[Path] = []
    for pat in globs:
        files += [p for p in root.glob(pat) if p.is_file()]
    out, skipped = [], []
    for f in sorted(set(files)):
        rel = f.relative_to(root).as_posix()
        if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(Path(rel).name, pat) for pat in cfg.exclude):
            skipped.append((rel, "excluded"))
        elif f.suffix != ".py":
            skipped.append((rel, "not python"))
        else:
            out.append(f)
    return out, skipped


def read_python(path: Path) -> tuple[str | None, str | None, ast.Module | None]:
    """(text, error, tree)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return text, None, ast.parse(text)
    except SyntaxError as e:
        return None, f"syntax error: {e.msg} line {e.lineno}", None
    except OSError as e:
        return None, f"unreadable: {e}", None
