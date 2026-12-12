"""Shared helpers of the specgen experiment tools (identity, explore, oracle).

Nothing here changes the spec, the models or the gate: the tools only read the
spec and replay stories through the unmodified interpreter.

A transition DEFINITION is one row of spec/flows/*.json. Its identity is
`<file>:<index in the file>` plus a fingerprint of its content, so a row keeps
its name while rows after it change, and a renamed row is noticed.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT / "python"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import z3  # noqa: E402
except ModuleNotFoundError:  # the packages of the host (nothing is installed); venv packages win
    import warnings
    sys.path += ["/usr/lib/python3/dist-packages", "/usr/local/lib/python3.12/dist-packages"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import z3  # noqa: E402

import compile_spec  # noqa: E402  (tools/compile_spec.py: the guard parser of the Rust backend)
from specter_harness.spec import DEFAULT_VARS, SYMBOL_ALIASES, alias, normalize_label  # noqa: E402

IDENT_KEYS = ("from", "do", "arg", "when", "to", "push", "set", "depth", "host_result", "pipeline", "error")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fingerprint(obj) -> str:
    return hashlib.sha1(canonical(obj).encode()).hexdigest()[:8]


class Tr:
    """One transition definition with its identity."""

    def __init__(self, spec: dict, index: int):
        t = spec["transitions"][index]
        self.t = t
        self.index = index
        self.file = t["file"]
        self.stem = Path(t["file"]).stem
        self.n = sum(1 for o in spec["transitions"][:index] if o["file"] == t["file"])
        self.fp = fingerprint({k: t.get(k) for k in IDENT_KEYS})
        self.group = (t["from"], arg_class(t.get("do"), t.get("arg")))

    @property
    def id(self) -> str:
        return f"{self.stem}:{self.n}"

    @property
    def key(self) -> tuple:
        """The key tools/coverage.py uses: (from, do, arg)."""
        return (self.t["from"], self.t.get("do"), self.t.get("arg"))

    def __repr__(self) -> str:
        return f"<Tr {self.id} {self.t['from']} {self.t.get('do')} {self.t.get('arg')} -> {self.t.get('to')}>"


def arg_class(do, arg) -> str:
    """Rows of one class compete for the same user action (first match wins)."""
    if do == "click":
        if arg is None:
            return "click:?"
        if "{{" in str(arg) or arg == "title":
            return "click:" + str(arg)
        return "click:" + normalize_label(alias(str(arg)))
    if do in ("text", "mnemonic"):
        return str(do)  # the interpreter does not look at the argument of these
    return f"{do}:{arg}"


def load_transitions(spec: dict | None = None) -> list[Tr]:
    from specter_harness.spec import load_spec
    spec = spec or load_spec()
    return [Tr(spec, i) for i in range(len(spec["transitions"]))]


# ------------------------------------------------------------------- values
# The model variables are loosely typed (None, bool, int, str). A guard is
# evaluated with Python semantics (specter_harness.spec.eval_expr), so the
# symbolic value of a variable is a tagged union.
Val = z3.Datatype("Val")
Val.declare("none")
Val.declare("boolv", ("b", z3.BoolSort()))
Val.declare("intv", ("i", z3.IntSort()))
Val.declare("strv", ("s", z3.StringSort()))
Val = Val.create()
TAGS = ("boolv", "intv", "strv")


def _as_int(v):
    return z3.If(Val.is_boolv(v), z3.If(Val.b(v), z3.IntVal(1), z3.IntVal(0)), Val.i(v))


def _is_num(v):
    return z3.Or(Val.is_boolv(v), Val.is_intv(v))


def v_eq(a, b):
    return z3.Or(
        z3.And(Val.is_none(a), Val.is_none(b)),
        z3.And(Val.is_boolv(a), Val.is_boolv(b), Val.b(a) == Val.b(b)),
        z3.And(Val.is_intv(a), Val.is_intv(b), Val.i(a) == Val.i(b)),
        z3.And(Val.is_strv(a), Val.is_strv(b), Val.s(a) == Val.s(b)),
        z3.And(Val.is_boolv(a), Val.is_intv(b), _as_int(a) == Val.i(b)),
        z3.And(Val.is_intv(a), Val.is_boolv(b), Val.i(a) == _as_int(b)),
    )


def v_cmp(a, b, op: str):
    if op == "==":
        return v_eq(a, b)
    if op == "!=":
        return z3.Not(v_eq(a, b))
    ai, bi = _as_int(a), _as_int(b)
    both = z3.And(_is_num(a), _is_num(b))
    return z3.And(both, {"==": ai == bi, "!=": ai != bi, ">": ai > bi, "<": ai < bi, ">=": ai >= bi, "<=": ai <= bi}[op])


def v_truthy(v):
    return z3.And(z3.Not(Val.is_none(v)),
                  z3.Not(z3.And(Val.is_boolv(v), z3.Not(Val.b(v)))),
                  z3.Not(z3.And(Val.is_intv(v), Val.i(v) == z3.IntVal(0))),
                  z3.Not(z3.And(Val.is_strv(v), Val.s(v) == z3.StringVal(""))))


def v_const(value):
    if value is None:
        return Val.none
    if isinstance(value, bool):
        return Val.boolv(z3.BoolVal(value))
    if isinstance(value, int):
        return Val.intv(z3.IntVal(value))
    return Val.strv(z3.StringVal(str(value)))


def v_of_json(j):
    """A literal of a compiled guard (["lit", v])."""
    if isinstance(j, bool):
        return Val.boolv(z3.BoolVal(j))
    if isinstance(j, (int, float)):
        return Val.intv(z3.IntVal(int(j)))
    return Val.strv(z3.StringVal(str(j)))


def val_str(m: z3.ModelRef, v) -> str:
    """A model value of a Val as text."""
    s = str(m.eval(v, model_completion=True))
    m2 = re.fullmatch(r"(none|boolv|strv|intv)\((.*)\)", s)
    if not m2:
        return s
    kind, inner = m2.group(1), m2.group(2)
    if kind == "none":
        return "None"
    if kind == "intv":
        return inner
    return inner


INT_FORMS = {"-1", "$index+1", "$index-1", "$attempts_max", "$account_input or 0", "$account_input or account",
             "12 + 6*item for mnemonics"}
STR_FORMS = {"$pin", "$text", "$label", "$rename_text", "$request_label", "$current_label", "$derived", "$payload",
             "$mnemonic", "m/$text"}


def types_of_set_value(v, menu_values: dict) -> set:
    if isinstance(v, bool):
        return {"boolv"}
    if isinstance(v, int):
        return {"intv"}
    if isinstance(v, list):
        return set()  # wallets: no guard reads a list
    if v is None:
        return {"none"}
    if v == "$changed":
        return {"boolv"}
    if v == "$value":
        return set(menu_values.get("types") or {"intv", "strv"})
    if v in INT_FORMS:
        return {"intv"}
    return {"strv"}


class VarTypes:
    """What each model variable can hold, from the evidence of the spec itself."""

    def __init__(self, spec: dict):
        self.menus = spec["menus"]["menus"]
        self.state_menu = {sid: st.get("menu") for sid, st in spec["states"].items()}
        self.tags: dict[str, set] = {}
        self.assigned: set = set()
        for k, v in DEFAULT_VARS.items():
            self.tags[k] = self._tags(v)
        for t in spec["transitions"]:
            mv = self._menu_value_types(t)
            for k, v in (t.get("set") or {}).items():
                if k == "stack":
                    continue
                self.assigned.add(k)
                self.tags.setdefault(k, set()).update(types_of_set_value(v, mv))
        # values the interpreter sets outside the flow tables
        for k in ("pin", "account_input", "label", "new_wallet_name", "wallet.name"):
            self.assigned.add(k)
            self.tags.setdefault(k, set()).add("strv")
        self.assigned |= {"attempts_left", "wallets"}
        self.tags.setdefault("attempts_left", set()).add("intv")
        self.tags.setdefault("pin", set()).add("none")
        for s in spec["stories"]:
            for k, v in ((s.get("setup") or {}).get("vars") or {}).items():
                self.tags.setdefault(k, set()).update(self._tags(v))

    @staticmethod
    def _tags(v) -> set:
        if v is None:
            return {"none"}
        if isinstance(v, bool):
            return {"boolv"}
        if isinstance(v, int):
            return {"intv"}
        if isinstance(v, str):
            return {"strv"}
        return set()  # lists: no guard reads one

    def _menu_value_types(self, t: dict) -> dict:
        """Types of `$value` for a click on a templated menu entry (the menu of the source state)."""
        arg = t.get("arg")
        if t.get("do") != "click" or not arg or "{{" not in str(arg) or str(arg).startswith("Switch network"):
            return {}
        menu = self.menus.get(self.state_menu.get(t["from"]))
        if not menu:
            return {}
        kinds = set()
        for it in list(menu.get("items", [])) + list(menu.get("then", [])):
            if "value" in it and "{{" not in str(it["value"]):
                kinds.update(self._tags(it["value"]))
        return {"types": kinds or {"strv"}}


def variable_domain(spec: dict) -> dict:
    """name -> {"tags": set, "constant": value, "assignable": bool}

    A variable no transition and no story ever assigns keeps its default: the
    model has no input that could change it (sd_absent, file_exists, card_data...).
    """
    vt = VarTypes(spec)
    out = {}
    for name, tags in vt.tags.items():
        assignable = name in vt.assigned
        out[name] = {"tags": set(tags) or {"none"}, "constant": None if assignable else DEFAULT_VARS.get(name),
                     "assignable": assignable}
    return out


class GuardEnv:
    """Symbolic variables and flags for the guards of one analysis."""

    def __init__(self, spec: dict, settable_flags=("host request",), symbolic_all: bool = False):
        self.spec = spec
        self.domain = variable_domain(spec)
        self.symbolic_all = symbolic_all  # also give the constants of the model a free symbol
        self.vars: dict[str, object] = {}
        self.settable_flags = set(settable_flags)
        self.solver = z3.Solver()
        self.flag_syms: dict[str, object] = {}

    def var(self, name: str):
        if name in self.vars:
            return self.vars[name]
        info = self.domain.get(name)
        if info is None:  # not a variable of the model: the interpreter answers None
            self.vars[name] = v_const(None)
            return self.vars[name]
        if not info["assignable"] and not self.symbolic_all:
            self.vars[name] = v_const(info["constant"])
            return self.vars[name]
        v = z3.Const(f"var_{name.replace('.', '_').replace(' ', '_')}", Val)
        allowed = [t for t in TAGS if t in info["tags"]]
        may_be_none = "none" in info["tags"]
        self.solver.add(z3.Or(*[getattr(Val, "is_" + t)(v) for t in allowed] + ([Val.is_none(v)] if may_be_none else [])))
        self.vars[name] = v
        return v

    def flag(self, name: str):
        if name in self.settable_flags:
            if name not in self.flag_syms:
                self.flag_syms[name] = z3.Bool(f"flag_{name.replace(' ', '_')}")
            return self.flag_syms[name]
        return z3.BoolVal(False)  # nothing in the harness sets this flag

    def guard(self, when, do=None) -> object:
        if not when:
            return z3.BoolVal(True)
        sexpr = compile_spec.compile_guard(when)
        return self.sexpr(sexpr, do)

    def sexpr(self, node, do=None):
        """A compiled guard in boolean position, with the evaluator's own semantics:
        `and` / `or` short-circuit, a TypeError in an ordering (str with int) makes
        the WHOLE guard false, a None on either side of an ordering is just false."""
        v, err = self.eval3(node, do)
        return z3.And(z3.Not(err), v)

    def eval3(self, node, do=None):
        """-> (value, raised-TypeError) as two Bool formulas."""
        if node is True:
            return z3.BoolVal(True), z3.BoolVal(False)
        if not isinstance(node, list):
            return z3.BoolVal(bool(node)), z3.BoolVal(False)
        head = node[0]
        if head in ("and", "or"):
            v, err = self.eval3(node[1], do)
            for n in node[2:]:
                v2, err2 = self.eval3(n, do)
                err = z3.And(v if head == "and" else z3.Not(v), err2)  # the right side only runs if needed
                v = z3.And(v, v2) if head == "and" else z3.Or(v, v2)
            return v, err
        if head == "not":
            v, err = self.eval3(node[1], do)
            return z3.Not(v), err
        if head == "flag":
            f = self.flag(node[1])
            return (f if z3.is_bool(f) else v_truthy(f)), z3.BoolVal(False)
        if head in ("==", "!="):
            same = v_eq(self.val(node[1], do), self.val(node[2], do))
            return (same if head == "==" else z3.Not(same)), z3.BoolVal(False)
        if head in (">", "<", ">=", "<="):
            a, b = self.val(node[1], do), self.val(node[2], do)
            ai, bi = _as_int(a), _as_int(b)
            both = z3.And(_is_num(a), _is_num(b))
            cmp_ = {">": ai > bi, "<": ai < bi, ">=": ai >= bi, "<=": ai <= bi}[head]
            return z3.And(both, cmp_), z3.And(z3.Not(both), z3.Not(z3.Or(Val.is_none(a), Val.is_none(b))))
        return v_truthy(self.val(node, do)), z3.BoolVal(False)

    def val(self, node, do=None):
        """A compiled node in value position (a variable, a literal, a flag)."""
        if node is True:
            return v_const(True)
        if not isinstance(node, list):
            return v_const(node)
        head = node[0]
        if head == "flag":
            name = node[1]
            if name in self.settable_flags:
                return Val.boolv(self.flag(name))  # the interpreter stores True for a set flag
            return v_const(None)
        if head == "lit":
            return v_of_json(node[1])
        if head == "var":
            if do == "pin" and node[1] == "pin":
                # the PIN being typed shadows the stored one (_guard_vars)
                if "pin_typed" not in self.vars:
                    p = z3.Const("pin_typed", Val)
                    self.solver.add(Val.is_strv(p))
                    self.vars["pin_typed"] = p
                return self.vars["pin_typed"]
            return self.var(node[1])
        raise ValueError(f"unknown value node {node!r}")

    def truthy(self, node, do=None):
        return self.sexpr(node, do)

    def witness(self, names=(), model=None) -> dict:
        """Values of `names` in the model of a satisfiable check (taken while its frame is still open)."""
        return witness(self.solver.model() if model is None else model, self.vars, names)


def witness(m: "z3.ModelRef", variables: dict, names) -> dict:
    return {n: val_str(m, variables[n]) for n in names if n in variables}


def evaluate(formula, env: "GuardEnv", values: dict, flags: dict) -> bool:
    """The truth value of a guard formula under a concrete valuation of the variables and flags."""
    sub = [(env.vars[n], v_const(v)) for n, v in values.items() if n in env.vars]
    sub += [(env.flag_syms[n], z3.BoolVal(bool(v))) for n, v in flags.items() if n in env.flag_syms]
    return z3.is_true(z3.simplify(z3.substitute(formula, sub)))


# ----------------------------------------------------- the Rust model's evaluator
# A transcription of specte_model::eval / Val::cmp / Val::truthy (rust/model/src/lib.rs),
# so the two parsers of one guard can be compared without building anything.
def rust_eval(node, variables: dict, flags: dict) -> bool:
    if node is True:
        return True
    if not isinstance(node, list):
        return bool(node)
    head = node[0]
    if head == "and":
        return all(rust_eval(n, variables, flags) for n in node[1:])
    if head == "or":
        return any(rust_eval(n, variables, flags) for n in node[1:])
    if head == "not":
        return not rust_eval(node[1], variables, flags)
    if head in ("flag", "lit", "var"):
        return r_truthy(rust_value(node, variables, flags))
    return r_cmp(rust_value(node[1], variables, flags), rust_value(node[2], variables, flags), head)


def rust_value(node, variables: dict, flags: dict):
    if node is True:
        return True
    if not isinstance(node, list):
        return node
    head = node[0]
    if head == "var":
        name = node[1]
        if name in flags:
            v = flags[name]
        elif name == "pin":
            v = flags["$pin"] if "$pin" in flags else variables.get(name)
        else:
            v = variables.get(name)
        return None if isinstance(v, (list, dict)) else v  # Var::from_var: a list is Null
    if head == "lit":
        return node[1]
    if head == "flag":
        return flags.get(node[1], False)
    return None


def r_truthy(v) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v != 0
    return v != ""


def r_cmp(a, b, op: str) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        if isinstance(a, bool) and isinstance(b, bool):
            return (a == b) if op == "==" else (a != b) if op == "!=" else False
        return op == "!="
    if isinstance(a, int) and isinstance(b, int):
        return {"==": a == b, "!=": a != b, ">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]
    if isinstance(a, str) and isinstance(b, str):
        return (a == b) if op == "==" else (a != b) if op == "!=" else False
    if a is None and b is None:
        return op == "=="
    return op == "!="


SAMPLES = {"none": [None], "boolv": [False, True], "intv": [0, 1, 2, 10], "strv": ["", "x", "1234", "Flash storage"]}


def guard_guards(spec: dict) -> dict:
    """Every guard expression of the spec -> where it is used."""
    where: dict[str, set] = collections.defaultdict(set)
    for t in spec["transitions"]:
        if t.get("when"):
            where[t["when"]].add(f"row {Path(t['file']).stem}")
    for mid, menu in spec["menus"]["menus"].items():
        for it in list(menu.get("items", [])) + list(menu.get("then", [])):
            for k in ("when", "enabled_when"):
                if it.get(k):
                    where[it[k]].add(f"menu {mid}")
    for cid, c in spec["commands"].items():
        if c.get("when"):
            where[c["when"]].add(f"command {cid}")
    for sid, st in spec["states"].items():
        if st.get("when"):
            where[st["when"]].add(f"state {sid}")
    return dict(where)


def is_prose(g: str) -> bool:
    """The interpreter's own rule for 'this guard is the name of an action flag'."""
    import re
    return not re.search(r">=|<=|==|!=|>|<|\(|\)|\band\b|\bor\b|\bnot\b|!", g) and " " in g.strip()


def sexpr_tokens(node) -> list:
    """The tokens of a compiled guard in the order the parser read them (parentheses excluded)."""
    if node is True:
        return []
    if not isinstance(node, list):
        return [node]
    if node[0] in ("and", "or", "not", "==", "!=", ">", "<", ">=", "<="):
        return [node[0]] + [t for n in node[1:] for t in sexpr_tokens(n)]
    if node[0] == "var":
        return [node[1]]
    if node[0] == "flag":
        return [("flag", node[1])]
    if node[0] == "lit":
        return [node[1]]
    raise ValueError(node)


def walk_nodes(node):
    if isinstance(node, list):
        yield node
        for n in node:
            yield from walk_nodes(n)


def infix_tokens(node) -> list:
    """The tokens of a compiled guard in the order they stand in the text."""
    if node is True:
        return []
    if not isinstance(node, list):
        return [node]
    head = node[0]
    if head in ("and", "or", "==", "!=", ">", "<", ">=", "<="):
        return infix_tokens(node[1]) + [head] + infix_tokens(node[2])
    if head == "not":
        return ["not"] + infix_tokens(node[1])
    if head in ("var", "lit"):
        return [node[1]]
    if head == "flag":
        return [("<flag>", node[1])]
    raise ValueError(node)


def ignored_tokens(g: str, node) -> list:
    """Tokens of the guard text that the compiled expression does not contain (silently dropped)."""
    import compile_spec
    toks = [t for k, t in compile_spec.tokenize(g) if t not in ("(", ")")]
    pos = 0
    for u in infix_tokens(node):
        if isinstance(u, tuple):
            continue  # a flag stands for the remaining prose
        if pos >= len(toks):
            break
        text = toks[pos]
        same = (text == u) or (u == "not" and text == "!") \
            or (isinstance(u, str) and len(text) >= 2 and text[0] in "\"'" and text[1:-1] == u) \
            or (u is True and text in ("True", "true")) or (u is False and text in ("False", "false")) \
            or (isinstance(u, int) and text == str(u))
        if not same:
            break
        pos += 1
    return toks[pos:]


def FORM_VARS(form: str) -> set:
    """Variables named by a `set` form ("$index+1", "$account_input or account", "$text")."""
    return set(re.findall(r"[A-Za-z_][\w.]*", str(form)))


def committed(spec: dict) -> dict:
    """The spec with only the committed stories: the ones tools/specgen/explore.py generates are
    excluded, so the analyses of the committed suites do not change once generated stories exist."""
    return dict(spec, stories=[s for s in spec["stories"] if "generated" not in (s.get("tags") or [])])
