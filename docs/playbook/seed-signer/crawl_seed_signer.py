#!/usr/bin/env python3
"""crawl_seed_signer.py: SeedSigner's behaviour as data (task Part 10a).

Crawls the SeedSigner clone with Python's `ast` module. SeedSigner is never imported and
nothing of it is executed; only source text is parsed. Standard library only.

    PYTHONDONTWRITEBYTECODE=1 python3 -B crawl_seed_signer.py
        writes seed-signer-inventory.json, seed-signer-strings.json,
        seed-signer-navigation.json and seed-signer-screens.json next to this file
    PYTHONDONTWRITEBYTECODE=1 python3 -B crawl_seed_signer.py digest ViewA ViewB ...
        small per-view digest (screens, transitions, strings) for drafting flows
    PYTHONDONTWRITEBYTECODE=1 python3 -B crawl_seed_signer.py grep REGEX [REGEX ...]
        class / function / constant names matching the regexes, as file:line
    PYTHONDONTWRITEBYTECODE=1 python3 -B crawl_seed_signer.py strings REGEX
        user-visible strings whose text matches, as file:line
"""
import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

REPO = Path("/tmp/opencode/specter-capmap/repos/seedsigner")
PKG = "src/seedsigner"
DIRS = ["views", "gui/screens", "models", "helpers", "hardware"]
CONTROLLER = "controller.py"
OUT = Path(__file__).resolve().parent
VIEW_BASE_FILE = PKG + "/views/view.py"
SCREEN_BASE_FILE = PKG + "/gui/screens/screen.py"
SCREEN_BASE_NAME = "BaseScreen"
BACK_SENTINEL = "BackStackView"
NAV_METHODS = ("go_to", "go_back", "go_home", "go_to_menu", "revert_to_default_view")
INPUT_RE = re.compile(r"^(wait_for|wait_until|check_for_.*(button|press))|(^|_)(btn|keypress|joystick|encoder)s?($|_)"
                         r"|(^|_)(has|get|update_last|on)_(any_)?input", re.I)
# keyword names whose string values are text a user reads on screen
PRODUCER_KW = ("title", "text", "body", "message", "label", "tooltip", "footer", "button_data",
               "buttons", "note", "warning", "error", "hint", "caption", "description")
UPPER_CONST_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
INPUT_EVENT_RE = re.compile(r"(PRESS|RELEASE|HOLD|CLICK|_UP|_DOWN|_LEFT|_RIGHT)$")


def git(*args):
    """Read-only git query (GIT_OPTIONAL_LOCKS=0 keeps the clone's index untouched)."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        p = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                           check=True, env=env, timeout=30)
        return p.stdout.strip()
    except Exception:
        return "unknown"


def source():
    return OrderedDict([
        ("repo", git("config", "--get", "remote.origin.url")),
        ("commit", git("rev-parse", "--short", "HEAD")),
        ("branch", git("rev-parse", "--abbrev-ref", "HEAD")),
    ])


def discover():
    """Every .py file under the five directories (recursive; scope says top or nested) plus controller.py."""
    mods = []
    for d in DIRS:
        base = REPO / PKG / d
        for p in sorted(base.rglob("*.py")):
            rel = p.relative_to(REPO).as_posix()
            mods.append((rel, "top" if p.parent == base else "nested"))
    mods.append((PKG + "/" + CONTROLLER, "controller"))
    return mods


def dotted(node):
    try:
        return ast.unparse(node)
    except Exception:
        return "?"


def last_name(func):
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def classify(func):
    """(category, last_component, callee_text): navigation | menu | input | draw, else None."""
    last = last_name(func)
    if last is None:
        return None
    text = dotted(func)
    low = last.lower()
    if last == "Destination" or last in NAV_METHODS:
        return ("navigation", last, text)
    if low == "menu" or re.search(r"(^|_)menu($|_)", low) or re.search(r"(Option|Item|Entry)$", last):
        return ("menu", last, text)
    if INPUT_RE.search(last):
        return ("input", last, text)
    parts = {p.split("(")[0] for p in text.split(".")}
    if ("draw" in parts or "renderer" in parts or "RendererInstance" in parts
            or "toaster" in parts or "ToasterInstance" in parts
            or re.match(r"(draw|render|display|show)_", low)
            or (low == "show" and ("toaster" in parts or "ToasterInstance" in parts))):
        return ("draw", last, text)
    return None


def imports_of(tree):
    """alias -> dotted path it was imported from."""
    m = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                if a.name != "*":
                    m[a.asname or a.name] = n.module + "." + a.name
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.asname:
                    m[a.asname] = a.name
                else:
                    root = a.name.split(".")[0]
                    m[root] = root
    return m


SUPPRESS_PARTS = ("logger", "logging", "log", "print")
PATH_RE = re.compile(r"^(/[\w.-]+)+$|\.(json|qrr|bbqr|txt|bmp|png|pb)$")
VAR_TEXT_RE = re.compile(r"(menu|button|label|title|tooltip|footer|text|body|message)", re.I)
DOC_MAX = 160
PRODUCER_CATS = ("menu", "draw", "screen", "toast", "error", "labelled")


def role_for(cat, last, kw):
    """What kind of user-visible text a string is, from the call it sits in and its keyword."""
    k = (kw or "").lower()
    lk = last.lower()
    if cat == "assign":
        for pat, role in (("button", "button_label"), ("tooltip", "tooltip"), ("title", "title"),
                          ("footer", "button_label"), ("menu", "menu_label"), ("label", "button_label")):
            if pat in lk:
                return role
        return "body_text"
    if k.startswith("button_data") or k.startswith("buttons") or k.startswith("footer") or k == "button_label":
        return "button_label"
    if k.startswith("tooltip"):
        return "tooltip"
    if k.startswith("label"):
        return "menu_label"
    if k.startswith("title"):
        return "menu_title" if cat == "menu" else "title"
    if cat == "menu":
        return "menu_label" if kw in (None, "label", "button_label") else None
    if cat == "toast":
        return "toast"
    if cat == "error":
        return "error_message"
    if lk in ("title", "title_centered", "draw_title") or lk.endswith("_title"):
        return "title"
    return "body_text"


def simple_value(node):
    """Python value of a literal (str/int/bool/None/tuple/list/dict of literals), else None."""
    try:
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, (str, int, bool, type(None))) else None
        if isinstance(node, (ast.Tuple, ast.List)):
            return [simple_value(e) for e in node.elts]
        if isinstance(node, ast.Dict):
            return {simple_value(k): simple_value(v) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -simple_value(node.operand)
    except Exception:
        return None
    return None


def is_prose(s):
    """Heuristic for a fallback string that reads as text for a user (not a path, key or format)."""
    return (len(s) >= 3 and " " in s and re.search(r"[A-Za-z]", s)
            and not re.match(r"^[\w./\-:%{}<>|\[\]]+$", s) and "\n" not in s)


def doc_of(node):
    d = ast.get_docstring(node)
    return d.strip()[:DOC_MAX] if d else None


def is_doc(st):
    return (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant)
            and isinstance(st.value.value, str))


def arg_names(a):
    names = [x.arg for x in getattr(a, "posonlyargs", [])] + [x.arg for x in a.args]
    if a.vararg:
        names.append("*" + a.vararg.arg)
    names += [x.arg for x in a.kwonlyargs]
    if a.kwarg:
        names.append("**" + a.kwarg.arg)
    return names


CONST_LINES = {}


def collect_constants(body, prefix, out):
    """UPPER_CASE = literal assignments (module or class level)."""
    for st in body:
        if isinstance(st, ast.Assign):
            targets = [t for t in st.targets if isinstance(t, ast.Name)]
            value = st.value
        elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and st.value is not None:
            targets, value = [st.target], st.value
        else:
            continue
        v = simple_value(value)
        if v is None or v == [] or v == {}:
            continue
        enc = json.dumps(v, ensure_ascii=False)
        if len(enc) > 120:
            v = enc[:117] + "..."
        for t in targets:
            if UPPER_CONST_RE.match(t.id):
                out[prefix + t.id] = v
                CONST_LINES[prefix + t.id] = st.lineno


class ModScan:
    """Second pass over one module: classes, functions, navigation / draw calls, strings."""

    def __init__(self, path, scope, lines, tree, class_names, screen_names):
        self.path, self.scope, self.lines = path, scope, lines
        self.tree = tree
        self.imports = imports_of(tree)
        self.class_names, self.screen_names = class_names, screen_names
        self.classes = OrderedDict()
        self.functions = []
        self.constants = OrderedDict()
        self.nav = []
        self.consumed = set()
        self.strings = []
        self.input_events = defaultdict(list)
        self.screen_inst = []
        self.module_calls = []
        self.paths = []
        self.counts = Counter()
        self.timeline = defaultdict(list)
        self.dict_key_var = None
        self.screen_call = None
        self.strings_via = defaultdict(list)
        self.seq = 0
        self.const_lines = {}
        self.cls_stack, self.fn_stack, self.fn_recs = [], [], []
        self.guard_stack, self.prod_stack = [], []
        self.in_return = 0

    def run(self):
        body = self.tree.body
        CONST_LINES.clear()
        collect_constants(body, "", self.constants)
        self.const_lines.update(CONST_LINES)
        if body and is_doc(body[0]):
            body = body[1:]
        for st in body:
            self.visit(st)

    def visit(self, node):
        getattr(self, "v_" + type(node).__name__, self.generic)(node)

    def generic(self, node):
        for child in ast.iter_child_nodes(node):
            self.visit(child)

    def enclosing(self, stack):
        return stack[-1] if stack else None

    def mark(self, line, kind, text):
        """One fact at one line of one class, in source order (used by the digest and the screens draft)."""
        self.seq += 1
        self.timeline[self.enclosing(self.cls_stack) or ""].append((self.seq, line, kind, text))

    # ---- definitions ----
    def v_ClassDef(self, node):
        rec = OrderedDict([("name", node.name), ("line", node.lineno),
                           ("bases", [dotted(b) for b in node.bases]), ("doc", doc_of(node))])
        self.classes[node.name] = rec
        CONST_LINES.clear()
        collect_constants(node.body, node.name + ".", self.constants)
        self.const_lines.update(CONST_LINES)
        self.cls_stack.append(node.name)
        for d in node.decorator_list:
            self.mark(d.lineno, "decorator", dotted(d)[:80])
        body = node.body
        if body and is_doc(body[0]):
            body = body[1:]
        for st in body:
            self.visit(st)
        self.cls_stack.pop()

    def v_FunctionDef(self, node):
        self.function(node, False)

    def v_AsyncFunctionDef(self, node):
        self.function(node, True)

    def function(self, node, is_async):
        rec = OrderedDict([("name", node.name), ("line", node.lineno), ("async", is_async),
                           ("args", arg_names(node.args)), ("doc", doc_of(node)), ("gui_calls", [])])
        rec["class"] = self.enclosing(self.cls_stack)
        rec["end"] = node.end_lineno
        rec["defaults"] = [dotted(d)[:60] for d in list(node.args.defaults)
                           + [d for d in node.args.kw_defaults if d is not None]]
        self.functions.append(rec)
        self.fn_stack.append(node.name)
        self.fn_recs.append(rec)
        body = node.body
        if body and is_doc(body[0]):
            body = body[1:]
        for st in body:
            self.visit(st)
        self.fn_recs.pop()
        self.fn_stack.pop()

    # ---- control flow that conditions a call ----
    def v_If(self, node):
        self.mark(node.lineno, "if", dotted(node.test)[:110])
        self.visit(node.test)
        for guard, stmts in (("if", node.body), ("else", node.orelse)):
            if stmts:
                if guard == "else":
                    self.mark(stmts[0].lineno, "else", "")
                self.guard_stack.append(guard)
                for st in stmts:
                    self.visit(st)
                self.guard_stack.pop()

    def v_For(self, node):
        self.loop("for", node)

    def v_AsyncFor(self, node):
        self.loop("for", node)

    def v_While(self, node):
        self.loop("while", node)

    def loop(self, guard, node):
        self.guard_stack.append(guard)
        for st in node.body:
            self.visit(st)
        self.guard_stack.pop()
        for st in node.orelse:
            self.visit(st)

    def v_Try(self, node):
        self.guard_stack.append("try")
        for st in node.body:
            self.visit(st)
        self.guard_stack.pop()
        for h in node.handlers:
            self.guard_stack.append("except")
            self.visit(h)
            self.guard_stack.pop()
        for st in node.orelse + node.finalbody:
            self.visit(st)

    v_TryStar = v_Try

    def v_Match(self, node):
        self.guard_stack.append("match")
        self.generic(node)
        self.guard_stack.pop()

    def v_Return(self, node):
        expr = dotted(node.value)[:110] if node.value is not None else ""
        if self.fn_recs:
            self.fn_recs[-1].setdefault("returns", []).append([node.lineno, expr])
        self.mark(node.lineno, "return", expr)
        self.in_return += 1
        self.generic(node)
        self.in_return -= 1

    # ---- calls ----
    def v_Call(self, node):
        func = node.func
        last = last_name(func)
        text = dotted(func)
        cat = classify(func)
        if cat is None and last in self.screen_names:
            cat = ("screen", last, text)
        if cat is None and last and re.search(r"(Error|Exception)$", last):
            cat = ("error", last, text) if last in self.class_names else ("_none", last, text)
        if (cat is None and last == "__init__" and self.cls_stack
                and re.search(r"(Error|Exception)$", self.cls_stack[-1])):
            cat = ("error", last, text)
        if cat is None:
            for k in node.keywords:
                if k.arg and k.arg.lower().startswith(PRODUCER_KW):
                    cat = ("labelled", last or "", text)
                    break
        category = cat[0] if cat else None
        if category == "draw" and "toast" in text.lower():
            category = "toast"
        suppress = cat is None and any(p in SUPPRESS_PARTS for p in text.split("."))
        entry = None
        ref_screen = cat[1] if category == "screen" else None
        if category == "navigation":
            rec = self.nav_call(node, cat[1], text)
            if rec is not None:
                entry = "%d %s(%s)" % (node.lineno, cat[1], rec["target_expr"] or "")
                if entry.endswith("()"):
                    entry = entry[:-2]
                if not self.in_return:
                    self.mark(node.lineno, rec["kind"], rec["target_expr"] or "")
        elif category == "screen":
            self.screen_inst.append({"class": cat[1], "line": node.lineno,
                                     "in": self.enclosing(self.cls_stack)})
            self.mark(node.lineno, "screen", cat[1])
        elif category in ("menu", "draw", "input"):
            self.mark(node.lineno, category, text)
        elif text.startswith("self."):
            self.mark(node.lineno, "call", "%s(%s)" % (text, ",".join(k.arg or "**" for k in node.keywords)[:60]))
        elif isinstance(func, ast.Name) and func.id in self.class_names:
            self.mark(node.lineno, "new", text)
        elif re.search(r"(import_module|getattr|globals\(|locals\(|__class__|__name__|__module__)", text):
            self.mark(node.lineno, "reflect", text)
        # SeedSigner convention: self.run_screen(SomeScreen, **kwargs) takes the screen class (view.py:112)
        for ref in [a for a in node.args] + [k.value for k in node.keywords]:
            if isinstance(ref, (ast.Name, ast.Attribute)) and last_name(ref) in self.screen_names \
                    and ref not in (node.func,):
                self.screen_inst.append({"class": last_name(ref), "line": node.lineno,
                                         "in": self.enclosing(self.cls_stack)})
                self.mark(node.lineno, "screen", last_name(ref))
                ref_screen = last_name(ref)
        if category in ("navigation", "menu", "draw", "screen"):
            if category != "navigation":
                entry = "%d %s" % (node.lineno, text)
            self.counts[category] += 1
        elif category == "input":
            self.counts["input"] += 1
        if entry is not None:
            (self.fn_recs[-1]["gui_calls"] if self.fn_recs else self.module_calls).append(entry)
        if self.fn_recs and category == "input":
            self.fn_recs[-1].setdefault("input_events", []).append(last)
        pushed = None
        if category in PRODUCER_CATS:
            pushed = (category, cat[1], None)
        elif suppress or category == "_none":
            pushed = ("_none", "", None)
        if pushed:
            self.prod_stack.append(pushed)
        outer_screen = self.screen_call
        self.screen_call = ref_screen or outer_screen
        self.visit(func)
        for a in node.args:
            self.visit(a)
        for k in node.keywords:
            self.visit(k)
        self.screen_call = outer_screen
        if pushed:
            self.prod_stack.pop()

    def v_keyword(self, node):
        pushed = False
        if self.prod_stack:
            c, last, _ = self.prod_stack[-1]
            self.prod_stack.append((c, last, node.arg))
            pushed = True
        self.visit(node.value)
        if pushed:
            self.prod_stack.pop()

    def v_Assign(self, node):
        if not self.fn_stack and len(node.targets) == 1:
            self.mark(node.lineno, "var", "%s = %s" % (dotted(node.targets[0]), dotted(node.value)[:70]))
        elif len(node.targets) == 1 and isinstance(node.targets[0], ast.Attribute) \
                and (node.targets[0].attr in ("screen", "_redirect") or "Screen" in dotted(node.value)):
            self.mark(node.lineno, "set", "%s = %s" % (dotted(node.targets[0]), dotted(node.value)[:70]))
        self.assign([dotted(t) for t in node.targets], node.value)

    def v_AnnAssign(self, node):
        if node.value is not None:
            if not self.fn_stack:
                self.mark(node.lineno, "var", "%s = %s" % (dotted(node.target), dotted(node.value)[:70]))
            self.assign([dotted(node.target)], node.value)

    def assign(self, names, value):
        hit = next((n for n in names if VAR_TEXT_RE.search(n.split(".")[-1])), None)
        if hit and not self.prod_stack:
            self.prod_stack.append(("assign", hit.split(".")[-1], None))
            self.dict_key_var = hit.split(".")[-1] if isinstance(value, ast.Dict) else None
            self.visit(value)
            self.dict_key_var = None
            self.prod_stack.pop()
        else:
            self.visit(value)

    def v_Dict(self, node):
        for k, v in zip(node.keys, node.values):
            pushed = False
            if (isinstance(k, ast.Constant) and isinstance(k.value, str)
                    and k.value.lower().startswith(PRODUCER_KW) and self.prod_stack):
                c, last, _ = self.prod_stack[-1]
                self.prod_stack.append((c, last, k.value))
                pushed = True
            elif isinstance(k, ast.Constant) and isinstance(k.value, str) and self.dict_key_var:
                self.prod_stack.append(("assign", self.dict_key_var, None))
                self.visit(k)
                self.prod_stack.pop()
            elif k is not None and not isinstance(k, ast.Constant):
                self.visit(k)
            self.visit(v)
            if pushed:
                self.prod_stack.pop()

    # ---- navigation ----
    def nav_call(self, node, last, text):
        rec = OrderedDict()
        rec["kind"] = last
        rec["file"] = self.path
        rec["line"] = node.lineno
        rec["class"] = self.enclosing(self.cls_stack)
        rec["function"] = self.enclosing(self.fn_stack)
        rec["callee"] = text
        rec["kwargs"] = [k.arg for k in node.keywords if k.arg]
        rec["star_kwargs"] = any(k.arg is None for k in node.keywords)
        rec["guards"] = list(dict.fromkeys(self.guard_stack))
        rec["returned"] = bool(self.in_return)
        rec["target_expr"] = None
        rec["target_line"] = None
        rec["view_args"] = None
        rec["clear_history"] = None
        rec["skip_current_view"] = None
        if last == "Destination":
            self.set_dest_target(rec, node)
        elif last == "go_to":
            inner = next((a for a in node.args if isinstance(a, ast.Call)
                          and last_name(a.func) == "Destination"), None)
            if inner is not None:
                self.consumed.add(id(inner))
                self.set_dest_target(rec, inner)
            elif node.args:
                rec["target_expr"], rec["target_line"] = dotted(node.args[0]), node.args[0].lineno
            else:
                for k in node.keywords:
                    if k.arg in ("view_class", "destination", "to"):
                        rec["target_expr"], rec["target_line"] = dotted(k.value), k.value.lineno
        elif last == "go_back":
            for k in node.keywords:
                if k.arg in ("to_view", "view_class", "view", "destination"):
                    rec["target_expr"], rec["target_line"] = dotted(k.value), k.value.lineno
                    break
        if last == "Destination" and id(node) in self.consumed:
            return None
        self.nav.append(rec)
        return rec

    def set_dest_target(self, rec, dest):
        for k in dest.keywords:
            if k.arg == "view_args" and isinstance(k.value, ast.Dict):
                rec["view_args"] = [k2.value if isinstance(k2, ast.Constant) else dotted(k2) for k2 in k.value.keys]
            elif k.arg in ("clear_history", "skip_current_view") and isinstance(k.value, ast.Constant):
                rec[k.arg] = k.value.value
        if dest.args:
            rec["target_expr"], rec["target_line"] = dotted(dest.args[0]), dest.args[0].lineno
        else:
            for k in dest.keywords:
                if k.arg == "view_class":
                    rec["target_expr"], rec["target_line"] = dotted(k.value), k.value.lineno

    # ---- input events and strings ----
    def v_Attribute(self, node):
        if INPUT_EVENT_RE.search(node.attr):
            self.input_events[node.attr].append(node.lineno)
        self.generic(node)

    def v_Name(self, node):
        if isinstance(node.ctx, ast.Load) and INPUT_EVENT_RE.search(node.id):
            self.input_events[node.id].append(node.lineno)

    def v_Constant(self, node):
        if not isinstance(node.value, str) or not node.value.strip():
            return
        if PATH_RE.search(node.value) and self.path != PKG + "/helpers/version.py":
            self.paths.append([node.lineno, node.value[:60]])
        if self.prod_stack:
            c, last, kw = self.prod_stack[-1]
            if c != "_none" and role_for(c, last, kw):
                self.add_string(node, node.value, role_for(c, last, kw))
        elif ("/views/" in self.path or "/gui/screens/" in self.path) and is_prose(node.value):
            self.add_string(node, node.value, "other")

    def v_Constant_path(self, node):
        pass

    def v_JoinedStr(self, node):
        if not any(isinstance(v, ast.FormattedValue) for v in node.values) and self.prod_stack:
            self.add_string(node, "".join(v.value for v in node.values
                                          if isinstance(v, ast.Constant)), "body_text")

    def add_string(self, node, text, context):
        self.strings.append(OrderedDict([
            ("text", text), ("source", "%s:%d" % (self.path, node.lineno)), ("context", context),
            ("class", self.enclosing(self.cls_stack)),
            ("function", self.enclosing(self.fn_stack))]))
        tag = ""
        if self.prod_stack:
            c, last, kw = self.prod_stack[-1]
            tag = "  <%s%s>" % (last, "." + kw if kw else "")
        self.mark(node.lineno, context, "%s%s" % (" ".join(text.split())[:80], tag))
        if self.screen_call:
            self.strings_via[self.screen_call].append((node.lineno, self.path, context,
                                                       " ".join(text.split())[:90]))


# --------------------------------------------------------------------- analysis
def resolve_base(name, path, imports):
    """Class name a base-class expression refers to, as far as the crawler can tell."""
    if "." in name:
        return name.split(".")[-1]
    return imports.get(path, {}).get(name, name).split(".")[-1]


def target_name(expr, path, imports):
    """Class name a transition's target expression refers to (a call expression gives None)."""
    if "." in expr:
        return None if expr.endswith(")") else expr.split(".")[-1]
    imp = imports.get(path, {}).get(expr)
    return imp.split(".")[-1] if imp else expr


def crawl():
    """Parse every module twice and resolve what can be resolved statically."""
    src = source()
    parsed = []
    for path, scope in discover():
        try:
            text = (REPO / path).read_text(encoding="utf-8")
            tree = ast.parse(text, filename=path)
            err = None
        except Exception as e:
            text, tree, err = "", None, "%s: %s" % (type(e).__name__, e)
        parsed.append({"path": path, "scope": scope, "lines": len(text.splitlines()),
                       "tree": tree, "error": err})
    imports, defs, parents = {}, defaultdict(list), {}
    for m in parsed:
        if m["tree"] is None:
            continue
        imports[m["path"]] = imports_of(m["tree"])
        for n in m["tree"].body:
            if isinstance(n, ast.ClassDef):
                defs[n.name].append(m["path"])
                parents[n.name] = [resolve_base(dotted(b), m["path"], imports) for b in n.bases]

    def ancestors(name, seen=None):
        seen = [] if seen is None else seen
        for b in parents.get(name, []):
            if b not in seen:
                seen.append(b)
                ancestors(b, seen)
        return seen

    def base_in(base, f):
        return any(p == f for p in defs.get(base, []))

    views = set()
    if base_in("View", VIEW_BASE_FILE):
        views = {n for n in parents if n != "View" and "View" in ancestors(n)}
    screens = set()
    if base_in(SCREEN_BASE_NAME, SCREEN_BASE_FILE):
        screens = {n for n in parents if n != SCREEN_BASE_NAME and SCREEN_BASE_NAME in ancestors(n)}
    scans = []
    for m in parsed:
        if m["tree"] is None:
            continue
        s = ModScan(m["path"], m["scope"], m["lines"], m["tree"], set(parents), screens)
        s.run()
        scans.append(s)

    # navigation records: resolve the target
    nav = []
    special = {"go_back": "$pop", "go_home": "$home", "go_to_menu": "$menu",
               "revert_to_default_view": "$default"}
    for s in scans:
        for rec in s.nav:
            rec["target"] = None
            if rec["kind"] in special:
                rec["target"] = special[rec["kind"]]
                rec["back"] = rec["kind"] != "go_to_menu"
            else:
                rec["back"] = False
            if rec["target_expr"] == "None":
                rec["target"] = "$home"
            elif rec["target_expr"]:
                name = target_name(rec["target_expr"], s.path, imports)
                if name == BACK_SENTINEL and not rec["back"]:
                    rec["target"], rec["back"] = "$pop", True
                elif name in views:
                    rec["target"] = name
            rec["resolved"] = rec["target"] is not None
            nav.append(rec)

    # graph over View classes, strongly connected components, DFS back edges
    adj = defaultdict(set)
    for r in nav:
        if r["class"] in views and r["target"] in views:
            adj[r["class"]].add(r["target"])
    sccs = tarjan(sorted(views), adj)
    comp_of = {v: i for i, c in enumerate(sccs) for v in c}
    cycles = sorted((c for c in sccs if len(c) > 1 or c[0] in adj[c[0]]), key=lambda c: (-len(c), c[0]))
    cid = {v: k for k, c in enumerate(cycles, 1) for v in c}
    back = dfs_back_edges(views, adj)
    for r in nav:
        same = r["class"] in views and r["target"] in views and comp_of.get(r["class"]) == comp_of.get(r["target"])
        r["cycle"] = cid.get(r["class"]) if same else None
        r["dfs_back_edge"] = (r["class"], r["target"]) in back
    anc = {n: ancestors(n) for n in parents}
    return {"source": src, "parsed": parsed, "imports": imports, "defs": defs, "parents": parents,
            "ancestors": anc,
            "views": views, "screens": screens, "scans": scans, "nav": nav, "adj": adj,
            "cycles": cycles, "back": back}


def tarjan(nodes, adj):
    """Strongly connected components, iterative."""
    index, low, onstack, stack, sccs = {}, {}, set(), [], []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        onstack.add(root)
        work = [(root, iter(sorted(adj[root])))]
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    onstack.add(w)
                    work.append((w, iter(sorted(adj[w]))))
                    advanced = True
                    break
                elif w in onstack:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                u = work[-1][0]
                low[u] = min(low[u], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    onstack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                sccs.append(comp)
    return sccs


def dfs_back_edges(nodes, adj):
    """(u, v) pairs where v is an ancestor of u in a DFS from the entry views."""
    visited, back = set(), set()
    indeg = {v: 0 for v in nodes}
    for u in adj:
        for v in adj[u]:
            indeg[v] += 1
    order = sorted(n for n in nodes if indeg[n] == 0) + sorted(n for n in nodes if indeg[n] > 0)
    for root in order:
        if root in visited:
            continue
        visited.add(root)
        onpath = {root}
        stack = [(root, iter(sorted(adj[root])))]
        while stack:
            v, it = stack[-1]
            advanced = False
            for w in it:
                if w not in visited:
                    visited.add(w)
                    onpath.add(w)
                    stack.append((w, iter(sorted(adj[w]))))
                    advanced = True
                    break
                elif w in onpath:
                    back.add((v, w))
            if not advanced:
                stack.pop()
                onpath.discard(v)
    return back


def dump(name, obj):
    """JSON next to this script; indented unless that would pass 290 KB; parsed again after writing."""
    p = OUT / name
    text = json.dumps(obj, ensure_ascii=False, indent=1)
    if len(text.encode("utf-8")) > 290_000:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    p.write_text(text + "\n", encoding="utf-8")
    json.loads(p.read_text(encoding="utf-8"))
    return p.stat().st_size


def strip_fn(rec, in_class):
    """Method / function record in the lane's shape; false and null fields are left out to save space."""
    out = OrderedDict([("name", rec["name"]), ("line", rec["line"])])
    if rec["async"]:
        out["async"] = True
    out["args"] = rec["args"]
    if rec["doc"]:
        out["doc"] = rec["doc"]
    out["gui_calls"] = rec["gui_calls"]
    return out


def write_inventory(res):
    modules = []
    n_cls = n_fn = n_nav = n_draw = n_gui = 0
    for s, m in zip(res["scans"], [p for p in res["parsed"] if p["tree"] is not None]):
        classes = []
        for name, crec in s.classes.items():
            methods = [strip_fn(r, True) for r in s.functions if r["class"] == name]
            classes.append(OrderedDict([("name", name), ("line", crec["line"]), ("bases", crec["bases"]),
                                        ("doc", crec["doc"]), ("methods", methods)]))
        functions = [strip_fn(r, False) for r in s.functions if r["class"] is None]
        nav_n = sum(1 for r in s.nav)
        draw_n = sum(s.counts[c] for c in ("menu", "draw", "screen"))
        n_cls += len(classes)
        n_fn += len(s.functions)
        n_nav += nav_n
        n_draw += draw_n
        modules.append(OrderedDict([
            ("path", s.path), ("scope", s.scope), ("lines", s.lines),
            ("classes", classes), ("functions", functions), ("gui_calls", s.module_calls),
            ("navigation_call_count", nav_n), ("draw_call_count", draw_n),
            ("input_events", {k: len(v) for k, v in sorted(s.input_events.items())}),
            ("paths", s.paths),
            ("constants", s.constants)]))
    n_gui = n_nav + n_draw
    dupes = sorted(n for n, ps in res["defs"].items() if len(ps) > 1)
    errors = [{"path": p["path"], "error": p["error"]} for p in res["parsed"] if p["error"]]
    inv = OrderedDict([
        ("$comment", "SeedSigner inventory, written by crawl_seed_signer.py (Python ast; nothing of SeedSigner is "
                     "imported or executed). Modelled on the lane's legacy/inventory.json. scope: top = directly in "
                     "one of the five directories (the task's globs), nested = a subdirectory of one of them, "
                     "controller = src/seedsigner/controller.py. gui_calls: per function and per module, "
                     "\"<line> <callee>\" for every call that draws, builds a menu or instantiates a Screen, "
                     "\"<line> <go_to|go_back|...>(<target expression>)\" for every navigation call."),
        ("source", res["source"]),
        ("module_count", len(modules)),
        ("module_count_by_scope", dict(Counter(p["scope"] for p in res["parsed"]))),
        ("class_count", n_cls), ("function_count", n_fn),
        ("navigation_call_count", n_nav), ("draw_call_count", n_draw), ("gui_call_count", n_gui),
        ("view_class_count", len(res["views"])), ("screen_class_count", len(res["screens"])),
        ("duplicate_class_names", dupes), ("parse_errors", errors),
        ("modules", modules)])
    return dump("seed-signer-inventory.json", inv)


def write_strings(res):
    rows = []
    for s in res["scans"]:
        for r in s.strings:
            rows.append(r)
    rows.sort(key=lambda r: r["source"])
    by = Counter(r["context"] for r in rows)
    out = OrderedDict([
        ("$comment", "User-visible strings of SeedSigner, written by crawl_seed_signer.py (Python ast). Modelled on "
                     "the lane's legacy/strings.json, plus a context: title, body_text, button_label (footer and "
                     "button labels), menu_title, menu_label, tooltip, toast, error_message; other = prose string in a view or screen file "
                     "outside a drawing call (built in code; heuristic, review before use); error_message = text given to a "
                     "SeedSigner-defined exception class. Docstrings, log lines and paths "
                     "are not included. source is file:line of the literal."),
        ("source", res["source"]), ("count", len(rows)), ("contexts", dict(sorted(by.items()))),
        ("strings", rows)])
    return dump("seed-signer-strings.json", out)


def write_navigation(res):
    views, nav = res["views"], res["nav"]
    per = defaultdict(lambda: defaultdict(list))
    for r in nav:
        per[r["class"]]["all" if r["class"] in views else "out"].append(r)
    scan_of = {s.classes[c]["line"]: s for s in res["scans"] for c in s.classes}
    view_rows = OrderedDict()
    edge_count = 0
    for name in sorted(views):
        rs = sorted(per[name]["all"], key=lambda r: (r["file"], r["line"]))
        file, line = None, None
        for s in res["scans"]:
            if name in s.classes:
                file, line = s.path, s.classes[name]["line"]
        trans = [OrderedDict([(k, r[k]) for k in ("kind", "target", "file", "line", "function", "guards", "returned", "back",
                                                  "view_args", "clear_history", "skip_current_view", "cycle",
                                                  "dfs_back_edge")]) for r in rs]
        edge_count += sum(1 for r in rs if r["target"] in views)
        view_rows[name] = OrderedDict([
            ("file", file), ("line", line), ("bases", res["parents"].get(name, [])),
            ("screens", [{"class": i["class"], "line": i["line"]}
                         for s in res["scans"] for i in s.screen_inst if i["in"] == name]),
            ("transitions", trans),
            ("targets", sorted({r["target"] for r in rs if r["target"] in views})),
            ("special_targets", sorted({r["target"] for r in rs if r["target"] and r["target"] not in views})),
            ("unresolved", [{"kind": r["kind"], "target_expr": r["target_expr"], "file": r["file"], "line": r["line"]}
                            for r in rs if not r["resolved"]])])
    out_rows = [OrderedDict([(k, r[k]) for k in ("kind", "target", "file", "line", "class", "function")])
                for name in sorted(per) if name not in views for r in per[name]["out"]]
    kinds = Counter(r["kind"] for r in nav)
    indeg = {v: 0 for v in views}
    for u in res["adj"]:
        for v in res["adj"][u]:
            indeg[v] += 1
    paired = [v for v, r in view_rows.items() if r["screens"]]
    out = OrderedDict([
        ("$comment", "Navigation graph of SeedSigner's views, written by crawl_seed_signer.py (Python ast). For every "
                     "class deriving from View (views/view.py): the transitions its code makes. kind: go_to = "
                     "Controller.go_to(Destination(X)), destination = a Destination(X) built or returned directly, "
                     "go_back/go_home/go_to_menu/revert_to_default_view = Controller methods that unwind (none occur in this "
                     "tree: views return their Destination from run(), and Controller.start interprets it, "
                     "controller.py:290-358). target is the View class the code names, $pop for the sentinel "
                     "Destination(BackStackView) (back: true) and $home for Destination(None), which the "
                     "controller replaces by MainMenuView (controller.py:290-291). back: true for the "
                     "unwinding kinds and the sentinel. screens: the Screen classes the view passes to View.run_screen "
                     "(views/view.py:112-118, which instantiates Screen_cls(**kwargs) and returns display()), with "
                     "the line of the call. "
                     "skip_current_view and clear_history repeat the Destination keywords. cycle: id of the strongly connected component the edge stays inside. "
                     "dfs_back_edge: true when the target is an ancestor in a depth-first walk from the entry views. "
                     "The graph is static: every branch a method can take is listed, whether or not a user can "
                     "reach it. guards lists the control flow around the call (if/else/for/while/try/except/match)."),
        ("source", res["source"]),
        ("view_count", len(views)),
        ("navigation_call_count", len(nav)),
        ("navigation_call_count_in_views", sum(1 for r in nav if r["class"] in views)),
        ("navigation_call_count_outside_views", sum(1 for r in nav if r["class"] not in views)),
        ("counts_by_kind", dict(sorted(kinds.items()))),
        ("unresolved_target_count", sum(1 for r in nav if not r["resolved"])),
        ("edge_count", edge_count),
        ("distinct_edge_count", sum(len(v) for v in res["adj"].values())),
        ("back_edge_count", sum(1 for r in nav if r["back"] or r["dfs_back_edge"])),
        ("explicit_unwind_count", sum(1 for r in nav if r["back"])),
        ("dfs_back_edge_count", len(res["back"])),
        ("cycle_count", len(res["cycles"])),
        ("cycles", [OrderedDict([("id", k), ("size", len(c)), ("views", sorted(c))])
                    for k, c in enumerate(res["cycles"], 1)]),
        ("entry_views", sorted(v for v in views if indeg[v] == 0)),
        ("views_with_screen", len(paired)),
        ("views_without_screen", sorted(v for v in view_rows if not view_rows[v]["screens"])),
        ("views", view_rows),
        ("outside_views", out_rows)])
    return dump("seed-signer-navigation.json", out)


# --------------------------------------------------------------------- screens draft
TEXT_KINDS = ("title", "body_text", "button_label", "menu_title", "menu_label", "tooltip", "toast",
              "error_message", "other")
TEXT_STYLE = {"title": ("title", "title"), "body_text": ("message", "body"),
              "button_label": ("button", "button"), "tooltip": ("note", "hint"),
              "toast": ("toast", "hint"), "error_message": ("message", "warning"),
              "other": ("text", "hint")}
# draw method name -> (role, type) in the lane's widget vocabulary; anything else keeps its own name
ROLE_OF_DRAW = [
    (r"^title", "title", "label"),
    (r"qr", "qr", "qrcode"),
    (r"(image|icon|png|sprite|emoji|thumbnail|logo|arrow|chevron|animation)", "icon", "image"),
    (r"(progress|loader|spinner)", "progress", "arc"),
]
FALLBACK_TYPE = "pillow_draw"
MAX_WIDGETS = 18
MAX_TEXTS = 16
TEXT_STYLE["menu_label"] = ("item", "button")
NOISE_WORDS = {"lt", "ms", "rb", "rt", "lm", "mm", "rm", "lb", "mb", "strict", "ignore", "red", "green",
               "blue", "yellow", "white", "black", "orange", "rgb", "bgr", "rgba", "l", "m", "r", "s", "t", "b", "ls"}
GENERIC_SCREENS = {"BaseScreen", "BaseTopNavScreen", "ButtonListScreen", "LargeButtonScreen",
                   "LargeIconStatusScreen", "WarningEdgesMixin"}


def is_noise(s):
    """True for strings that are parameter names, colours, units or alphabet samples, not text for a user."""
    t = s.strip()
    return (not t or not re.search(r"[A-Za-z]", t) or "_" in t or t.lower() in NOISE_WORDS
            or (" " not in t and (len(t) > 40 or (t.islower() and len(t) > 3))))


def clean(text):
    """A timeline text without the '<producer>' tag the digest prints after it."""
    return " ".join(text.rsplit("  <", 1)[0].split())


def snake(name):
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s).lower()
    return s[:-7] if s.endswith("_screen") else s


def draw_role(method):
    for rx, role, typ in ROLE_OF_DRAW:
        if re.search(rx, method.lower()):
            return role, typ
    return method, FALLBACK_TYPE


def class_index(res):
    return {c: s for s in res["scans"] for c in s.classes}


def event_index(res):
    return {c: [(seq, line, kind, text, s.path) for seq, line, kind, text in sorted(evs)]
            for s in res["scans"] for c, evs in s.timeline.items()}


def chain_of(res, name):
    """The class and its crawled base classes below Screen."""
    out = [name]
    while True:
        cands = [b for b in res["parents"].get(out[-1], []) if b not in out and b in class_index(res)]
        nxt = next((b for b in cands if SCREEN_BASE_NAME in res["ancestors"].get(b, [])),
                   cands[0] if cands else None)
        if nxt is None or nxt == SCREEN_BASE_NAME:
            return out
        out.append(nxt)


def build_screens(res):
    scan_of = class_index(res)
    events = event_index(res)
    methods = defaultdict(list)
    scan_of_fn = {}
    for s in res["scans"]:
        for f in s.functions:
            if f["class"]:
                methods[f["class"]].append(f)
            scan_of_fn[id(f)] = s
    draw_hist, draw_first, draw_users = Counter(), {}, defaultdict(set)
    for c, evs in events.items():
        for seq, line, kind, text, path in evs:
            if kind == "draw":
                m = text.split(".")[-1]
                draw_hist[m] += 1
                draw_first.setdefault(m, "%s:%d" % (path, line))
                draw_users[m].add(c)
    screens = OrderedDict()
    via = defaultdict(list)
    for s in res["scans"]:
        for k, rows in s.strings_via.items():
            via[k].extend(rows)
        # button options a view defines for the screen it runs (button_data built from its own options)
        for inst in s.screen_inst:
            view = inst.get("in")
            if view in res["views"]:
                for e in sorted(s.timeline.get(view, [])):
                    if e[2] == "menu_label":
                        via[inst["class"]].append((e[1], s.path, "menu_label", clean(e[3])))
    for name in sorted(res["screens"]):
        chain = chain_of(res, name)
        s0 = scan_of[name]
        evs = sorted(e for c in chain for e in events.get(c, []))
        fns = [f for c in chain for f in methods.get(c, [])]
        # literals of the class itself and of its bases (the generic bases only for their own entry),
        # then the literals views pass when they run this screen
        strings, seen = [], set()
        for owner in chain:
            if owner in GENERIC_SCREENS and owner != name:
                continue
            for e in sorted(events.get(owner, [])):
                text = clean(e[3])
                key = (owner, e[1], text)
                if e[2] not in TEXT_KINDS or is_noise(text) or key in seen:
                    continue
                seen.add(key)
                strings.append((e[1], e[2], text, e[4], None if owner == name else "inherited from " + owner))
        for line, path, kind, text in sorted(via.get(name, [])):
            key = ("(view)", line, text)
            if kind in TEXT_KINDS and not is_noise(text) and key not in seen:
                seen.add(key)
                strings.append((line, kind, text, path, "passed by a view"))
        menus = [e for e in evs if e[2] == "menu"]
        is_menu = bool(menus)
        draws = Counter()
        for e in evs:
            if e[2] == "draw":
                draws[e[3].split(".")[-1]] += 1
        widgets = []
        if is_menu:
            titles = [t[2] for t in strings if t[1] == "menu_title"]
            if titles:
                widgets.append(OrderedDict([("role", "title"), ("type", "label"), ("style", "title"),
                                            ("text", " | ".join(titles)[:160])]))
            labels = [t[2] for t in strings if t[1] == "menu_label"]
            widgets.append(OrderedDict([
                ("role", "item"), ("type", "btn"), ("style", "button"),
                ("text", " | ".join(labels)[:160] if labels else "{{label}}"), ("repeat", "button_data"),
                ("note", ("labels in source order: " + " | ".join(labels))[:400] if labels
                 else "no string literal in this class; button_data is built at run time")]))
        shown = 0
        for line, k, t, path, how in strings:
            if is_menu and k in ("menu_label", "menu_title") and how != "passed by a view":
                continue
            shown += 1
            if shown > MAX_TEXTS:
                continue
            role, style = TEXT_STYLE.get(k, ("text", "hint"))
            widgets.append(OrderedDict([
                ("role", role), ("type", "btn" if k in ("button_label", "menu_label") else "label"),
                ("style", style), ("text", t[:240]),
                ("note", ("literal at %s:%d" % (path, line)) + (" " + how if how else ""))]))
        if shown > MAX_TEXTS:
            widgets.append(OrderedDict([("role", "note"), ("type", "label"), ("style", "hint"),
                                        ("note", "%d more literals cut; all are in seed-signer-strings.json"
                                         % (shown - MAX_TEXTS))]))
        for m, n in sorted(draws.items(), key=lambda kv: -kv[1]):
            if "text" in m.lower() and strings:
                continue
            role, typ = draw_role(m)
            widgets.append(OrderedDict([("role", role), ("type", typ),
                                        ("note", "%d call(s), first at %s" % (n, draw_first[m]))]))
        if len(widgets) > MAX_WIDGETS:
            more = len(widgets) - MAX_WIDGETS
            widgets = widgets[:MAX_WIDGETS]
            widgets.append(OrderedDict([("role", "note"), ("type", "label"),
                                        ("note", "%d more entries cut by the crawler" % more)]))
        rets = ["%s L%d `%s`" % (f["name"], l, e or "None") for f in fns for l, e in f.get("returns", [])]
        if rets:
            result = ("Menu screen (Menu call at %s:%d). " % (menus[0][4], menus[0][1]) if is_menu else "") \
                     + "Return statements: " + "; ".join(rets[:4])
        else:
            result = "No return statement in the class or its crawled bases: draws once; input is read by the caller"
        names = set()
        for f in fns:
            names.update(f.get("input_events", []))
            scan = scan_of_fn[id(f)]
            for ev, lines in scan.input_events.items():
                if any(f["line"] <= ln <= f["end"] for ln in lines):
                    names.add(ev)
        inputs = ["choose a menu entry (Menu call at %s:%d)" % (menus[0][4], menus[0][1])] if is_menu else []
        inputs += ["input: " + n for n in sorted(names)]
        if not inputs:
            inputs = ["none in this class or its crawled bases: no menu and no input call"]
        doc = s0.classes[name]["doc"]
        purpose = (" ".join(doc.split())[:220] if doc else "No docstring.") + " " + \
                  ("Builds a menu." if is_menu else "Draws with: " + ", ".join(sorted(draws)) + ".")
        bases = res["parents"].get(name) or [SCREEN_BASE_NAME]
        screens[snake(name)] = OrderedDict([
            ("legacy_class", name), ("module", s0.path), ("base", bases[0]), ("purpose", purpose),
            ("widgets", widgets), ("result", result), ("inputs", inputs),
            ("source", "%s:%d" % (s0.path, s0.classes[name]["line"]))])
    base = scan_of.get(SCREEN_BASE_NAME)
    base_draws = Counter(e[3] for e in events.get(SCREEN_BASE_NAME, []) if e[2] in ("draw", "menu"))
    own = ("its own draw/menu calls: " + ", ".join("%s x%d" % kv for kv in sorted(base_draws.items()))
           if base_draws else "it makes no draw or menu call itself")
    screen_base = OrderedDict([
        ("legacy_class", SCREEN_BASE_NAME), ("module", base.path if base else SCREEN_BASE_FILE),
        ("widgets", [OrderedDict([("role", m), ("type", FALLBACK_TYPE),
                                  ("note", "Renderer draw primitive available to every screen, not chrome: "
                                           "%d call(s) in %d screen class(es), first at %s"
                                           % (n, len(draw_users[m]), draw_first[m]))])
                     for m, n in draw_hist.most_common()]),
        ("result", (" ".join((base.classes[SCREEN_BASE_NAME]["doc"] or "No docstring.").split())[:220] if base else "")
                  + " Base class methods: " + ", ".join(
                      "%s L%d" % (f["name"], f["line"]) for f in sorted(
                          (f for f in base.functions if f["class"] == SCREEN_BASE_NAME), key=lambda f: f["line"]))
                  + "; " + own if base else "")])
    out = OrderedDict([
        ("$comment", "Draft of SeedSigner's screens in the lane's screens.json schema, written by "
                     "crawl_seed_signer.py (Python ast) and not yet reviewed line by line. Every class deriving "
                     "from BaseScreen (gui/screens/screen.py) is one entry; the id is the class name in snake case "
                     "without the trailing 'screen'. purpose = class docstring (or 'No docstring.') plus what it "
                     "draws. widgets: title / message / button / note come from string literals in the class and "
                     "its crawled bases below BaseScreen, and from the literals views pass when they run the "
                     "screen (run_screen(Screen, title=..., button_data=...); note says 'passed by a view'); "
                     "parameter names, colours, units and alphabet samples are left out; text is the literal, "
                     "the note its file:line; a menu class "
                     "has one repeated item widget listing its labels in source order; qr / icon / progress / "
                     "pillow_draw entries are Renderer draw calls (type pillow_draw has no counterpart in the "
                     "lane). box and color are not in the data because SeedSigner computes them in code. "
                     "result quotes the return statements; inputs names the input calls and input constants "
                     "referenced. base is the first base class as resolved by the crawler. screen_base lists the "
                     "draw primitives instead of the lane's per-screen chrome: the base class has no topbar, "
                     "battery icon or loader unless it calls them (see its own draw calls in the note)."),
        ("screen_base", screen_base), ("screens", screens)])
    return dump("seed-signer-screens.json", out)


# --------------------------------------------------------------------- small modes
def show_class(res, scan_of, events, c, limit):
    s = scan_of[c]
    crec = s.classes[c]
    print("== %s  %s:%d  bases=%s%s" % (c, s.path, crec["line"], crec["bases"],
                                        "  [View]" if c in res["views"] else ""))
    if crec["doc"]:
        print("   doc: " + " ".join(crec["doc"].split())[:170])
    evs = events.get(c, [])
    done = set()
    for f in sorted((f for f in s.functions if f["class"] == c), key=lambda f: f["line"]):
        own = [e for e in evs if f["line"] <= e[1] <= f["end"]]
        if not own:
            continue
        print("   %s%s L%d-%d%s%s" % ("async " if f["async"] else "", f["name"], f["line"], f["end"],
                                   " args=" + ",".join(f["args"]), " defaults=" + ",".join(f["defaults"])
                                   if f.get("defaults") else ""))
        n = 0
        for seq, line, kind, text, path in own:
            if kind == "draw":
                continue
            print("    %-5s %-12s %s" % (line, kind, " ".join(text.split())[:125]))
            done.add(seq)
            n += 1
            if n >= limit:
                print("    ... cut")
                break
        draws = Counter(e[3].split(".")[-1] for e in own if e[2] == "draw")
        if draws:
            print("    draw: " + ", ".join("%s x%d" % kv for kv in sorted(draws.items())))
    rest = [e for e in evs if e[0] not in done]
    if rest:
        print("   (class level)")
        for seq, line, kind, text, path in rest[:limit]:
            print("    %-5s %-12s %s" % (line, kind, " ".join(text.split())[:125]))
    if c in res["views"]:
        for seq, line, kind, text, path in evs:
            if kind == "screen" and text in scan_of and text != c:
                show_class(res, scan_of, events, text, 40)


def digest(res, names, limit=70):
    scan_of = class_index(res)
    events = event_index(res)
    for want in names:
        rx = re.compile(want)
        hits = [c for c in sorted(scan_of) if rx.search(c)]
        print("## /%s/ %d hit(s)%s" % (want, len(hits), ": " + ", ".join(hits[:40]) if len(hits) > 6 else ""))
        for c in hits[:6]:
            show_class(res, scan_of, events, c, limit)


def grep(res, pats):
    """grep [@file-regex] NAME-REGEX ...: classes, functions and constants by name, as file:line."""
    files = [p[1:] for p in pats if p.startswith("@")]
    pats = [p for p in pats if not p.startswith("@")] or ["."]
    for pat in pats:
        rx = re.compile(pat)
        n = 0
        print("## /%s/" % pat)
        for s in res["scans"]:
            if files and not any(re.search(f, s.path) for f in files):
                continue
            rows = [("%d class %s bases=%s" % (crec["line"], c, crec["bases"])) for c, crec in s.classes.items()
                    if rx.search(c)]
            rows += ["%d def %s%s" % (f["line"], (f["class"] + "." if f["class"] else ""), f["name"])
                     for f in s.functions if rx.search(f["name"])]
            rows += ["%d const %s = %s" % (s.const_lines.get(k, 0), k, json.dumps(v, ensure_ascii=False)[:70])
                     for k, v in s.constants.items() if rx.search(k)]
            for r in sorted(rows, key=lambda r: int(r.split()[0])):
                print("  %s:%s" % (s.path.replace("src/seedsigner/", ""), r))
                n += 1
                if n >= 60:
                    print("  ... cut")
                    break
            if n >= 60:
                break


def strings_grep(res, pats):
    rx = re.compile("|".join(pats))
    n = 0
    for s in res["scans"]:
        for r in s.strings:
            if rx.search(r["text"]):
                print("  %s %-12s %s" % (r["source"], r["context"], " ".join(r["text"].split())[:110]))
                n += 1
                if n >= 45:
                    print("  ... cut")
                    return


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "digest":
        digest(crawl(), argv[2:])
        return 0
    if mode == "grep":
        grep(crawl(), argv[2:])
        return 0
    if mode == "strings":
        strings_grep(crawl(), argv[2:])
        return 0
    res = crawl()
    sizes = [("inventory", write_inventory(res)), ("strings", write_strings(res)),
             ("navigation", write_navigation(res)), ("screens", build_screens(res))]
    inv = json.loads((OUT / "seed-signer-inventory.json").read_text(encoding="utf-8"))
    nav = json.loads((OUT / "seed-signer-navigation.json").read_text(encoding="utf-8"))
    st = json.loads((OUT / "seed-signer-strings.json").read_text(encoding="utf-8"))
    sc = json.loads((OUT / "seed-signer-screens.json").read_text(encoding="utf-8"))
    print("source: %s" % dict(res["source"]))
    print("modules %d %s | classes %d | functions %d" % (inv["module_count"], inv["module_count_by_scope"],
                                                          inv["class_count"], inv["function_count"]))
    print("views %d | screens %d | parse errors %d | duplicate class names %s" % (
        inv["view_class_count"], inv["screen_class_count"], len(inv["parse_errors"]), inv["duplicate_class_names"]))
    print("navigation calls %d (in views %d, outside %d) %s" % (
        nav["navigation_call_count"], nav["navigation_call_count_in_views"],
        nav["navigation_call_count_outside_views"], nav["counts_by_kind"]))
    print("draw calls %d | unresolved targets %d | edges %d (distinct %d) | explicit unwind %d | dfs back edges %d"
          " | cycles %d" % (inv["draw_call_count"], nav["unresolved_target_count"], nav["edge_count"],
                            nav["distinct_edge_count"], nav["explicit_unwind_count"],
                            nav["dfs_back_edge_count"], nav["cycle_count"]))
    print("entry views: %s" % nav["entry_views"])
    print("strings %d %s" % (st["count"], st["contexts"]))
    print("screens draft: %d entries, covers %d/%d screen classes" % (
        len(sc["screens"]), len(set(sc["screens"]) & {snake(c) for c in res["screens"]}), len(res["screens"])))
    print("files: " + ", ".join("%s %d B" % (n, s) for n, s in sizes))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
