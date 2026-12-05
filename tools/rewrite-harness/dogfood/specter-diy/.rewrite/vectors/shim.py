
import sys, os, json, importlib, inspect

def enc(v):
    if v is None: return {"t": "null"}
    if isinstance(v, bool): return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": v} if -(2**63) <= v <= 2**64 - 1 else {"t": "bigint", "v": str(v)}
    if isinstance(v, float):
        if v != v: return {"t": "float", "v": "nan"}
        if v == float("inf"): return {"t": "float", "v": "inf"}
        if v == float("-inf"): return {"t": "float", "v": "-inf"}
        return {"t": "float", "v": v}
    if isinstance(v, (bytes, bytearray)): return {"t": "bytes", "hex": bytes(v).hex()}
    if isinstance(v, str): return {"t": "str", "v": v}
    if isinstance(v, (list, tuple)): return {"t": "seq", "items": [enc(x) for x in v]}
    if isinstance(v, dict):
        items = sorted(([enc(k), enc(x)] for k, x in v.items()), key=lambda kv: json.dumps(kv[0]))
        return {"t": "map", "items": items}
    return {"t": "unsupported", "kind": type(v).__name__}

def dec(a):
    t = a["t"]
    if t == "null": return None
    if t == "bool": return bool(a["v"])
    if t == "int": return int(a["v"])
    if t == "float":
        v = a["v"]
        if isinstance(v, str):
            return {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}[v]
        return float(v)
    if t == "bytes": return bytes.fromhex(a["hex"])
    if t == "str": return a["v"]
    if t == "seq": return [dec(x) for x in a["items"]]
    raise ValueError("unsupported argument of type %s" % t)

def main():
    module_name, pythonpath, prelude_file = sys.argv[1], sys.argv[2], sys.argv[3]
    for p in reversed(pythonpath.split(os.pathsep)):
        if p and p not in sys.path:
            sys.path.insert(0, p)
    if prelude_file and os.path.getsize(prelude_file):
        exec(compile(open(prelude_file, encoding="utf-8").read(), "<rw-prelude>", "exec"), {})
    try:
        mod = importlib.import_module(module_name)
    except Exception as e:
        sys.stdout.write(json.dumps({"import_error": "%s: %s" % (type(e).__name__, e)}) + "\n")
        return
    calls = json.load(sys.stdin)
    for c in calls:
        try:
            fn = getattr(mod, c["fn"])
            args = [dec(a) for a in c.get("args", [])]
            kw = {k: dec(v) for k, v in c.get("kw", {}).items()}
            sig = inspect.signature(fn)
            bound = sig.bind(*args, **kw)
            bound.apply_defaults()
            eff = []
            for p in sig.parameters.values():
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
                    eff.append(bound.arguments[p.name])
                elif p.name in bound.arguments:
                    raise ValueError("variadic parameter")
            out = {"id": c["id"], "args": [enc(x) for x in eff]}
            try:
                out["result"] = enc(fn(*args, **kw))
            except Exception as e:
                out["error"] = type(e).__name__
                out["message"] = str(e)[:200]
        except Exception as e:
            out = {"id": c.get("id"), "status": "unsupported: %s" % e}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()

main()
