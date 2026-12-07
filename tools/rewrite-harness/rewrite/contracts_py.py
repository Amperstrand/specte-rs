"""Source contract for a software port: what a Python module must carry into the target
language. Derived from the AST; nothing here calls a model."""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

from .contracts import IO_HINTS, _dotted, _imports

STDLIB = set(getattr(sys, "stdlib_module_names", ()))
# MicroPython spellings of stdlib modules, and modules that only exist on the board.
HARDWARE_HINTS = {"machine", "lvgl", "pyb", "framebuf", "display", "utime", "ucryptolib", "uhashlib",
                  "ubinascii", "ustruct", "uasyncio", "usocket", "uselect", "ujson", "urandom", "uio",
                  "ustdio", "uos", "usys", "ucollections", "uheapq", "utimeq", "uzlib", "uessl", "gfx"}
MAX_VALUE_LEN = 80


@dataclass
class PyFunction:
    name: str
    params: list[str]
    lines: tuple[int, int]
    returns: str = ""
    decorators: list[str] = field(default_factory=list)
    is_async: bool = False
    is_generator: bool = False
    io: bool = False
    writes_state: list[str] = field(default_factory=list)  # names declared `global`
    reads_state: list[str] = field(default_factory=list)   # module-level names it reads

    @property
    def positional(self) -> int:
        return sum(1 for p in self.params if not p.startswith(("*", "**")))


@dataclass
class PyClass:
    name: str
    bases: list[str]
    methods: list[str]
    attrs: dict[str, str]
    lines: tuple[int, int]


@dataclass
class PyConstant:
    name: str
    value: str
    literal: bool  # a literal or an expression of literals (as opposed to a call or a name)
    lineno: int


@dataclass
class ModuleContract:
    path: str
    name: str
    functions: list[PyFunction]
    classes: list[PyClass]
    constants: list[PyConstant]
    imports: list[dict]  # {module, names, sibling}
    branching: list[str]  # functions and classes defined under a top-level if/try/with
    difficulty: str
    reasons: list[str]


def _target_name(node: ast.Assign) -> str | None:
    if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


def is_literalish(node: ast.AST) -> bool:
    """Constants, and expressions built only from constants (tuples, `1 << 32`, `b"x" * 64`)."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(is_literalish(e) for e in node.elts)
    if isinstance(node, ast.Dict):
        return all(v is None or is_literalish(v) for v in node.values)
    if isinstance(node, ast.BinOp):
        return is_literalish(node.left) and is_literalish(node.right)
    if isinstance(node, ast.UnaryOp):
        return is_literalish(node.operand)
    return False


def _top_walk(node: ast.AST):
    """Statements at or below `node`, without descending into functions or classes."""
    for child in ast.iter_child_nodes(node):
        yield child
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield from _top_walk(child)


def _params(fn: ast.arguments) -> list[str]:
    names = [a.arg for a in fn.posonlyargs + fn.args]
    names += ["*" + fn.vararg.arg] if fn.vararg else ["*"] if fn.kwonlyargs else []
    names += [a.arg for a in fn.kwonlyargs]
    if fn.kwarg:
        names.append("**" + fn.kwarg.arg)
    return names


def _function(node, module_names: set[str], io_calls) -> PyFunction:
    params = _params(node.args)
    local: set[str] = set(params)
    writes: list[str] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Global):
            writes.extend(sub.names)
        elif isinstance(sub, ast.Name) and isinstance(sub.ctx, (ast.Store, ast.Del)):
            local.add(sub.id)
        elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            local.add(sub.name)
        if isinstance(sub, ast.ExceptHandler) and sub.name:
            local.add(sub.name)
    reads = sorted(
        {sub.id for sub in ast.walk(node)
         if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load)
         and sub.id in module_names and sub.id not in local and sub.id != node.name})
    io = False
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id.lower() in IO_HINTS:
            io = True
        elif isinstance(sub, ast.Call):
            d = _dotted(sub.func).lower()
            if d == "open" or any(d.startswith(p + ".") for p in io_calls):
                io = True
    return PyFunction(
        name=node.name, params=params, lines=(node.lineno, getattr(node, "end_lineno", node.lineno) or node.lineno),
        returns=ast.unparse(node.returns) if node.returns else "",
        decorators=[_dotted(d.func if isinstance(d, ast.Call) else d) for d in node.decorator_list],
        is_async=isinstance(node, ast.AsyncFunctionDef), is_generator=any(
            isinstance(s, (ast.Yield, ast.YieldFrom)) for s in ast.walk(node)),
        io=io, writes_state=sorted(set(writes)), reads_state=reads,
    )


def extract_module(path: Path | str, text: str | None = None, portable: tuple[str, ...] = ()) -> ModuleContract:
    """Contract of a module about to be ported. `portable` names third-party packages the
    target has a crate for (everything else third-party makes the module complex)."""
    path = Path(path)
    text = text if text is not None else path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(text)
    fn_nodes: list[tuple[ast.AST, bool]] = []
    class_nodes: list[tuple[ast.AST, bool]] = []
    const_nodes: list[tuple[ast.AST, bool]] = []
    branching: list[str] = []

    def collect(node: ast.AST, branched: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_nodes.append((node, branched))
            if branched:
                branching.append(node.name)
        elif isinstance(node, ast.ClassDef):
            class_nodes.append((node, branched))
            if branched:
                branching.append(node.name)
        elif isinstance(node, ast.Assign) and _target_name(node):
            const_nodes.append((node, branched))

    for node in tree.body:
        collect(node, False)
        if isinstance(node, (ast.If, ast.Try, ast.With)):
            for sub in _top_walk(node):
                collect(sub, True)

    module_names: set[str] = set()
    for n, _ in fn_nodes:
        module_names.add(n.name)
    for n, _ in class_nodes:
        module_names.add(n.name)
    for n, _ in const_nodes:
        module_names.add(_target_name(n))
    for n in _top_walk(tree):
        if isinstance(n, ast.ImportFrom):
            module_names.update(a.asname or a.name for a in n.names)
        elif isinstance(n, ast.Import):
            module_names.update(a.asname or a.name.split(".")[0] for a in n.names)

    io_calls = ("socket", "subprocess", "requests", "urllib", "httpx", "os.system", "serial", "machine")
    functions = [_function(n, module_names, io_calls) for n, _ in fn_nodes]
    classes = []
    for n, _ in class_nodes:
        attrs = {_target_name(s): ast.unparse(s.value)[:MAX_VALUE_LEN]
                 for s in n.body if isinstance(s, ast.Assign) and _target_name(s) and is_literalish(s.value)}
        classes.append(PyClass(
            name=n.name, bases=[_dotted(b) or "object" for b in n.bases] or ["object"],
            methods=[s.name for s in n.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))],
            attrs=attrs, lines=(n.lineno, getattr(n, "end_lineno", n.lineno) or n.lineno)))
    constants = [PyConstant(name=_target_name(n), value=ast.unparse(n.value)[:MAX_VALUE_LEN],
                            literal=is_literalish(n.value), lineno=n.lineno)
                 for n, _ in const_nodes if not _target_name(n).startswith("__")]

    imports = _imports(tree, path)
    reasons: list[str] = []
    for imp in imports:
        mod = imp["module"]
        if imp["sibling"]:
            continue
        root = mod.split(".")[0]  # classify by package: `embit.liquid.networks` is `embit`
        base = root[1:] if (root.startswith("u") and root[1:] in STDLIB) else root
        if root in STDLIB:
            continue
        if root in HARDWARE_HINTS or base != root:
            reasons.append(f"imports MicroPython/hardware module '{root}'")
        elif root in portable:
            continue
        else:
            reasons.append(f"imports third-party package '{root}' (no crate configured)")
    for f in functions:
        if f.is_async:
            reasons.append(f"{f.name}: async")
        if f.is_generator:
            reasons.append(f"{f.name}: generator")
        if f.writes_state:
            reasons.append(f"{f.name}: assigns module state ({', '.join(f.writes_state)})")
        if f.io:
            reasons.append(f"{f.name}: I/O")
    return ModuleContract(
        path=str(path), name=path.stem, functions=functions, classes=classes, constants=constants,
        imports=imports, branching=branching, difficulty="complex" if reasons else "simple", reasons=reasons,
    )


@dataclass
class TestFile:
    """A test file that imports the module (shown in the prompt, checked for parity)."""
    __test__: ClassVar[bool] = False  # not a pytest test class despite the name
    rel: str
    contract: any  # contracts.SourceContract
    text: str


@dataclass
class PortContract:
    """A unit of a software port: one module plus the test files that import it."""
    module: ModuleContract
    tests: list[TestFile]
    module_name: str
    module_rel: str

    @property
    def difficulty(self) -> str:
        return self.module.difficulty

    @property
    def reasons(self) -> list[str]:
        return self.module.reasons


def describe_module(c: ModuleContract) -> str:
    """Plain-text contract of the module, shown to the model and checked afterwards."""
    lines = [f"Source module: {Path(c.path).name} (python; {len(c.functions)} function(s), "
             f"{len(c.classes)} class(es), {len(c.constants)} constant(s))"]
    for f in c.functions:
        bits = [f"params: {', '.join(f.params) or 'none'}"]
        if f.returns:
            bits.append(f"annotated return: {f.returns}")
        if f.reads_state:
            bits.append(f"reads module state: {', '.join(f.reads_state)}")
        if f.writes_state:
            bits.append(f"assigns module state: {', '.join(f.writes_state)}")
        if f.decorators:
            bits.append(f"decorators: {', '.join(f.decorators)}")
        if f.is_async:
            bits.append("async")
        if f.is_generator:
            bits.append("generator")
        if f.io:
            bits.append("I/O")
        lines.append(f"- {f.name}({', '.join(f.params)}) [lines {f.lines[0]}-{f.lines[1]}]: " + "; ".join(bits))
    for cls in c.classes:
        line = (f"- class {cls.name}({', '.join(cls.bases)}) [lines {cls.lines[0]}-{cls.lines[1]}]: "
                f"methods: {', '.join(cls.methods) or 'none'}")
        if cls.attrs:
            line += "; class attributes: " + ", ".join(f"{k} = {v}" for k, v in cls.attrs.items())
        lines.append(line)
    if c.constants:
        lines.append("Module constants: " + ", ".join(f"{k.name} = {k.value}" for k in c.constants))
    third = sorted({i["module"] for i in c.imports if not i["sibling"]})
    sibling = [i for i in c.imports if i["sibling"]]
    if third:
        lines.append("Other imports: " + ", ".join(third))
    if sibling:
        lines.append("Imports from sibling modules (out of scope for this port; define only what this file needs, "
                     "do not re-implement them): " + ", ".join(
                         f"{i['module']} ({', '.join(i['names'])})" for i in sibling))
    if c.branching:
        lines.append("Defined under import-time branches (port every branch): " + ", ".join(c.branching))
    return "\n".join(lines)
