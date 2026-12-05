"""Migration `pytest-robot`: one pytest/unittest file becomes one Robot Framework suite."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from .config import DEFAULT_TOML, PACKAGE_DIR, Config
from .contracts import describe_source, extract_source, sha8
from .extract import extract_robot
from .gates import ContractGate, DryRunGate, RobotidyGate, RunGate
from .migration import Migration, Unit, context_block, golden_block, iter_sources, read_python


def keywords_text(cfg: Config) -> str:
    if cfg.keywords_file:
        p = Path(cfg.keywords_file)
        p = p if p.is_absolute() else Path(cfg.root) / p
        if p.exists():
            return p.read_text(encoding="utf-8")
    return (PACKAGE_DIR / "keywords" / "robot_builtin.txt").read_text(encoding="utf-8")


def name_rule(cfg: Config) -> str:
    if cfg.name_transform == "identity":
        return "use the source test function name exactly as the test case name (e.g. `test_login_works`)."
    return ("drop the `test_` prefix, replace underscores with spaces, write in Title Case "
            "(e.g. `test_login_works` -> `Login Works`). Keep the rest of the name recognizable.")


def extra_tags_rule(cfg: Config) -> str:
    if cfg.extra_tags:
        return f" Also add these tags to every test case: {', '.join(cfg.extra_tags)}."
    return ""


def library_hint(unit: Unit) -> str:
    h = unit.contract.helpers
    if not h:
        return ""
    return (f" The source module defines these non-test helpers: {', '.join(h)}. Call them through "
            f"`Library    <module>` (a keyword library) instead of re-implementing them.")


class PytestRobotMigration(Migration):
    name = "pytest-robot"
    default_toml = DEFAULT_TOML

    def discover(self, root: Path, cfg: Config):
        files, skipped = iter_sources(root, cfg, cfg.include)
        units: list[Unit] = []
        for f in files:
            rel = f.relative_to(root).as_posix()
            text, err, _ = read_python(f)
            if err:
                skipped.append((rel, err))
                continue
            contract = extract_source(f, text)
            if not contract.tests:
                skipped.append((rel, "no tests"))
                continue
            units.append(Unit(f"{rel}#{sha8(text)}", f, rel, text, contract,
                              out_rel=str(Path(rel).with_suffix(".robot"))))
        return units, skipped

    def unit_for(self, cfg: Config, path: Path) -> Unit | None:
        p = Path(path)
        text, err, _ = read_python(p)
        if err:
            raise SystemExit(f"{p}: {err}")
        try:
            rel = p.resolve().relative_to(Path(cfg.root).resolve()).as_posix()
        except ValueError:
            rel = str(p)
        return Unit(f"{rel}#{sha8(text)}", p, rel, text, extract_source(p, text),
                    out_rel=str(Path(rel).with_suffix(".robot")))

    def describe(self, unit: Unit) -> str:
        return describe_source(unit.contract)

    def system_vars(self, cfg: Config, unit: Unit) -> dict:
        return {"name_rule": name_rule(cfg)}

    def prompt_vars(self, cfg: Config, unit: Unit) -> dict:
        return {
            "name_rule": name_rule(cfg),
            "extra_tags_rule": extra_tags_rule(cfg),
            "library_hint": library_hint(unit),
            "keywords": keywords_text(cfg),
        }

    def fingerprint(self, cfg: Config) -> str:
        blob = "|".join([keywords_text(cfg), golden_block(cfg), context_block(cfg),
                         cfg.name_transform, ",".join(cfg.extra_tags)])
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]

    def extract(self, reply: str):
        return extract_robot(reply)

    def gates(self, cfg: Config) -> list:
        gates = [DryRunGate(), ContractGate()]
        if cfg.gate_robotidy:
            gates.append(RobotidyGate())
        if cfg.run_cmd:
            gates.append(RunGate())
        return gates


# --------------------------------------------------------------------------- #
# Keyword catalogue (libdoc -> prompt text)
# --------------------------------------------------------------------------- #

def keyword_catalogue(cfg: Config, libraries: list[str]) -> str:
    """Keyword catalogue via the in-process libdoc API, run in the Robot environment
    (the libdoc CLI insists on an optional markdown dependency)."""
    import json

    py = cfg.resolved_robot_python_cmd()
    script = (
        "import json, sys\n"
        "from robot.libdoc import LibraryDocumentation\n"
        "out = []\n"
        "for lib in sys.argv[1:]:\n"
        "    try:\n"
        "        d = LibraryDocumentation(lib)\n"
        "        def arg(a):\n"
        "            return {'name': a.name, 'kind': getattr(a, 'kind', ''), "
        "'defaultValue': getattr(a, 'defaultValue', None), 'required': getattr(a, 'required', True)}\n"
        "        out.append({'name': d.name, 'keywords': [{'name': k.name, 'args': [arg(a) for a in k.args], "
        "'shortdoc': (k.doc or '').strip().splitlines()[0][:80] if (k.doc or '').strip() else ''} "
        "for k in d.keywords]})\n"
        "    except Exception as e:\n"
        "        out.append({'name': lib, 'error': repr(e)[:200]})\n"
        "print(json.dumps(out))\n"
    )
    try:
        proc = subprocess.run(py + ["-c", script, *libraries], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"# keyword catalogue unavailable: {e}"
    if proc.returncode != 0:
        return f"# keyword catalogue unavailable: {proc.stderr.strip()[-300:]}"
    lines: list[str] = []
    for spec in json.loads(proc.stdout):
        if "error" in spec:
            lines.append(f"# {spec['name']}: libdoc failed: {spec['error']}")
            continue
        kws = spec["keywords"]
        lines.append(f"# {spec['name']} ({len(kws)} keywords): name    args    # doc")
        for kw in kws:
            args = ", ".join(_arg_text(a) for a in kw["args"])
            doc = (kw.get("shortdoc") or "").replace("\n", " ")
            lines.append(f"{kw['name']}    {args}    # {doc}" if args else f"{kw['name']}    # {doc}")
        lines.append("")
    return "\n".join(lines)


def _arg_text(a) -> str:
    if isinstance(a, str):
        return a
    if isinstance(a, dict):
        name = a.get("name", "?")
        kind = a.get("kind", "")
        default = a.get("defaultValue")
        if kind == "VAR_POSITIONAL":
            return f"*{name}"
        if kind == "VAR_NAMED":
            return f"**{name}"
        if default is not None:
            return f"{name}={default}"
        if a.get("required", True) is False:
            return f"{name}=None"
        return name
    return str(a)
