"""Configuration: rw.toml plus CLI overrides. Plain dataclasses, tomllib only."""

from __future__ import annotations

import shutil
import sys
import tomllib
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


@dataclass
class BackendConfig:
    name: str = "opencode"            # opencode | copilot | openai | mock
    model: str | None = None          # model id, provider specific
    provider: str | None = None       # opencode providerID (e.g. zai-coding-plan)
    base_url: str | None = None       # opencode serve URL, or OpenAI-compatible base URL
    api_key_env: str | None = None    # OpenAI-compatible: env var holding the key
    variant: str | None = None        # opencode reasoning variant (e.g. "low")
    temperature: float | None = None  # OpenAI-compatible only
    timeout: int = 300
    autostart: bool = True            # opencode: start `opencode serve` when not healthy
    opencode_bin: str | None = None
    binary: str | None = None         # copilot binary
    agent: str | None = None          # opencode agent id (e.g. "rw" with lean=true)
    lean: bool = False                # opencode: autostart a serve with MCPs off and a minimal agent prompt
    extra_args: list[str] = field(default_factory=list)


@dataclass
class Config:
    root: Path = field(default_factory=Path.cwd)
    state_dir: Path | None = None
    include: list[str] = field(default_factory=lambda: ["tests/**/*.py"])
    exclude: list[str] = field(default_factory=lambda: ["**/conftest.py"])
    backend: BackendConfig = field(default_factory=BackendConfig)
    escalate_backend: BackendConfig | None = None
    template_dir: Path | None = None
    system_template: str = "system.md"
    migrate_template: str = "migrate.md"
    repair_template: str = "repair.md"
    golden: list[str] = field(default_factory=list)
    context_files: list[str] = field(default_factory=list)
    keywords_file: str | None = None
    name_transform: str = "title"      # title | identity
    extra_tags: list[str] = field(default_factory=list)
    skip_complex: bool = True
    allow_extra_tests: bool = False
    asserting_keywords: str = "^$"     # regex over normalized keyword names that assert
    max_repairs: int = 3
    jobs: int = 2
    robot_cmd: list[str] | None = None
    robot_python_cmd: list[str] | None = None
    robot_pythonpath: list[str] = field(default_factory=list)
    gate_robotidy: bool = False
    robotidy_cmd: list[str] | None = None
    run_cmd: list[str] | None = None
    source_run_cmd: list[str] | None = None
    gate_timeout: int = 120
    run_timeout: int = 900
    # set by the pipeline for the run gate
    current_source_path: str | None = None
    # -- migration -------------------------------------------------------------
    migration: str = "pytest-robot"  # pytest-robot | python-rust
    # python-rust: a module plus the tests that import it become one Rust file
    test_include: list[str] = field(default_factory=list)
    require_tests: bool = True       # a module no test imports has no recorded oracle
    portable_imports: list[str] = field(default_factory=list)  # third-party packages with a crate
    rust_deps: list[str] = field(default_factory=list)         # Cargo.toml dependency lines
    rust_edition: str = "2021"
    rust_offline: bool = True
    rust_timeout: int = 900
    source_python: list[str] | None = None       # interpreter for recording from the legacy module
    source_pythonpath: list[str] = field(default_factory=list)
    source_prelude: str = ""                     # Python run before importing the legacy module
    vector_extra: bool = True
    vector_exclude: list[str] = field(default_factory=list)
    require_differential: bool = False

    # -- derived ------------------------------------------------------------- #
    def resolved_state_dir(self) -> Path:
        return Path(self.state_dir) if self.state_dir else self.root / ".rewrite"

    def resolved_template_dir(self) -> Path:
        from .migration import get_migration
        return get_migration(self.migration).templates_dir(self)

    def template_path(self, name: str) -> Path:
        from .migration import get_migration
        return get_migration(self.migration).template_path(self, name)

    def resolved_source_python_cmd(self) -> list[str]:
        if self.source_python:
            return list(self.source_python)
        local = self.root / ".venv" / "bin" / "python"
        if local.exists():
            return [str(local)]
        return [shutil.which("python3") or sys.executable]

    def resolved_robot_cmd(self) -> list[str]:
        if self.robot_cmd:
            return list(self.robot_cmd)
        local = self.root / ".venv" / "bin" / "robot"
        if local.exists():
            return [str(local)]
        on_path = shutil.which("robot")
        if on_path:
            return [on_path]
        if shutil.which("uvx"):
            return ["uvx", "--from", "robotframework", "robot"]
        raise RuntimeError("no robot executable: install robotframework or set robot_cmd in rw.toml")

    def resolved_robot_python_cmd(self) -> list[str]:
        if self.robot_python_cmd:
            return list(self.robot_python_cmd)
        rc = self.resolved_robot_cmd()
        if rc[0].endswith("/robot"):
            py = Path(rc[0]).parent / "python"
            if py.exists():
                return [str(py)] + rc[1:]
        if rc[0].endswith("uvx"):
            return list(rc[:-1]) + ["python"] if rc[-1] == "robot" else list(rc) + ["python"]
        return [shutil.which("python3") or "python3"]

    def resolved_robotidy_cmd(self) -> list[str]:
        if self.robotidy_cmd:
            return list(self.robotidy_cmd)
        local = self.root / ".venv" / "bin" / "robotidy"
        if local.exists():
            return [str(local)]
        on_path = shutil.which("robotidy")
        return [on_path] if on_path else ["robotidy"]

    def to_dict(self) -> dict:
        return asdict(self)


def _apply_dict(obj, data: dict, base_dir: Path) -> None:
    known = {f.name for f in fields(obj)}
    for k, v in data.items():
        if k not in known:
            raise SystemExit(f"rw.toml: unknown key '{k}' in [{type(obj).__name__}]")
        if k in ("root", "state_dir", "template_dir") and isinstance(v, str):
            p = Path(v)
            setattr(obj, k, p if p.is_absolute() else base_dir / p)
        else:
            setattr(obj, k, v)


def load_config(path: Path | str | None = None) -> Config:
    """Load rw.toml (default: ./rw.toml). Missing file = defaults with root=cwd."""
    cfg = Config(root=Path.cwd())
    if path is None:
        cand = Path.cwd() / "rw.toml"
        path = cand if cand.exists() else None
    if path is not None:
        path = Path(path)
        base = path.resolve().parent
        with open(path, "rb") as f:
            data = tomllib.load(f)
        be = data.pop("backend", None)
        esc = data.pop("escalate_backend", None)
        _apply_dict(cfg, data, base)
        if not cfg.state_dir:
            cfg.state_dir = base / ".rewrite"
        if be:
            cfg.backend = BackendConfig()
            _apply_dict(cfg.backend, be, base)
        if esc:
            cfg.escalate_backend = BackendConfig()
            _apply_dict(cfg.escalate_backend, esc, base)
    if cfg.state_dir is None:
        cfg.state_dir = cfg.root / ".rewrite"
    return cfg


DEFAULT_TOML = """# rw.toml -- rewrite-harness configuration. Paths are relative to this file.

migration = "pytest-robot"         # pytest-robot | python-rust
root = "."
include = ["tests/**/*.py"]
exclude = ["**/conftest.py"]

[backend]
name = "opencode"                 # opencode | copilot | openai | mock
provider = "zai-coding-plan"
model = "glm-5.3-flash"
# variant = "low"                 # reasoning effort, when the provider supports it
base_url = "http://127.0.0.1:4196"
autostart = true
# lean = true                     # dedicated serve with MCPs off and a one-line agent prompt
#                                 # (~13k -> ~8k input tokens of fixed overhead per call, measured)
# agent = "rw"

# Copilot CLI instead (needs `copilot` on PATH and a Copilot login):
# [backend]
# name = "copilot"
# model = "mai-code-1.1-flash"    # ids as listed by /model in an interactive copilot session
# variant = "low"                 # -> --reasoning-effort low
# extra_args = ["--disable-builtin-mcps", "--max-ai-credits", "200"]

# Escalation backend for units the cheap model cannot fix (rw repair).
# [escalate_backend]
# name = "opencode"
# provider = "zai-coding-plan"
# model = "glm-5.3"

name_transform = "title"          # title | identity
extra_tags = []
skip_complex = true
max_repairs = 3
jobs = 2
gate_robotidy = false
# run_cmd = ["robot", "--log", "NONE", "--report", "NONE", "{file}"]
# source_run_cmd = ["pytest", "-q", "{path}"]
"""
