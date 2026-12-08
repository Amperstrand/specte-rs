#!/usr/bin/env python3
"""Disassemble a MicroPython .mpy (format version 5, as the specter-diy fork's mpy-cross emits it).

usage: mpydis.py <file.mpy> [<part of a scope's header>] [--qstr <qstrdefs.generated.h>]

Prints every scope (the module and its nested functions) with its instructions, indented by nesting
depth; with a name, only the scopes whose header line contains it.  Static string references are
printed as numbers unless a build's genhdr/qstrdefs.generated.h is given with --qstr (or found next
to the file's frozen_mpy directory), which resolves them to their names.

The number at the start of an instruction line is its offset in the in-memory bytecode of the
scope (prelude, opcodes and operands, two bytes per string reference); jump targets are printed in
the same units.  Native, viper and asm records are not decoded, only their header is printed; a
scope whose bytecode does not decode to exactly its recorded length raises ValueError.
"""
import os
import re
import sys

FORMAT = ["byte", "qstr", "vuint", "vuint", "offset", "byte", "byte", "byte"]
CACHED = {0x11, 0x12, 0x13, 0x18}
KIND = {0: "bytecode", 1: "native", 2: "viper", 3: "asm"}
BINARY = ["<", ">", "==", "<=", ">=", "!=", "in", "is", "exception-match", "|=", "^=", "&=", "<<=", ">>=", "+=", "-=", "*=",
          "@=", "//=", "/=", "%=", "**=", "|", "^", "&", "<<", ">>", "+", "-", "*", "@", "//", "/", "%", "**"]
OPS = {
    0x50: "LOAD_CONST_FALSE", 0x51: "LOAD_CONST_NONE", 0x52: "LOAD_CONST_TRUE", 0x22: "LOAD_CONST_SMALL_INT",
    0x10: "LOAD_CONST_STRING", 0x23: "LOAD_CONST_OBJ", 0x53: "LOAD_NULL", 0x24: "LOAD_FAST_N", 0x25: "LOAD_DEREF",
    0x11: "LOAD_NAME", 0x12: "LOAD_GLOBAL", 0x13: "LOAD_ATTR", 0x14: "LOAD_METHOD", 0x15: "LOAD_SUPER_METHOD",
    0x54: "LOAD_BUILD_CLASS", 0x55: "LOAD_SUBSCR", 0x26: "STORE_FAST_N", 0x27: "STORE_DEREF", 0x16: "STORE_NAME",
    0x17: "STORE_GLOBAL", 0x18: "STORE_ATTR", 0x56: "STORE_SUBSCR", 0x28: "DELETE_FAST", 0x29: "DELETE_DEREF",
    0x19: "DELETE_NAME", 0x1A: "DELETE_GLOBAL", 0x57: "DUP_TOP", 0x58: "DUP_TOP_TWO", 0x59: "POP_TOP",
    0x5A: "ROT_TWO", 0x5B: "ROT_THREE", 0x42: "JUMP", 0x43: "POP_JUMP_IF_TRUE", 0x44: "POP_JUMP_IF_FALSE",
    0x45: "JUMP_IF_TRUE_OR_POP", 0x46: "JUMP_IF_FALSE_OR_POP", 0x40: "UNWIND_JUMP", 0x47: "SETUP_WITH",
    0x48: "SETUP_EXCEPT", 0x49: "SETUP_FINALLY", 0x4A: "POP_EXCEPT_JUMP", 0x4B: "FOR_ITER", 0x5C: "WITH_CLEANUP",
    0x5D: "END_FINALLY", 0x5E: "GET_ITER", 0x5F: "GET_ITER_STACK", 0x2A: "BUILD_TUPLE", 0x2B: "BUILD_LIST",
    0x2C: "BUILD_MAP", 0x62: "STORE_MAP", 0x2D: "BUILD_SET", 0x2E: "BUILD_SLICE", 0x2F: "STORE_COMP",
    0x30: "UNPACK_SEQUENCE", 0x31: "UNPACK_EX", 0x63: "RETURN_VALUE", 0x64: "RAISE_LAST", 0x65: "RAISE_OBJ",
    0x66: "RAISE_FROM", 0x67: "YIELD_VALUE", 0x68: "YIELD_FROM", 0x32: "MAKE_FUNCTION", 0x33: "MAKE_FUNCTION_DEFARGS",
    0x20: "MAKE_CLOSURE", 0x21: "MAKE_CLOSURE_DEFARGS", 0x34: "CALL_FUNCTION", 0x35: "CALL_FUNCTION_VAR_KW",
    0x36: "CALL_METHOD", 0x37: "CALL_METHOD_VAR_KW", 0x1B: "IMPORT_NAME", 0x1C: "IMPORT_FROM", 0x69: "IMPORT_STAR",
}
UNARY = ["bool", "hash", "len", "invert", "positive", "negative", "not"]
ESC = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", '"': '"', "'": "'", "?": "?"}


def c_unescape(s):
    def one(m):
        e = m.group(1)
        if e[0] in "xX":
            return chr(int(e[1:], 16))
        if e[0] in "01234567":
            return chr(int(e, 8))
        return ESC.get(e, e)
    return re.sub(r"\\(x[0-9a-fA-F]+|[0-7]{1,3}|.)", one, s)


def load_static(path):
    names = {}
    with open(path, encoding="latin-1") as f:
        for line in f:
            m = re.match(r'QDEF\(MP_QSTR_[^,]*, \(const byte\*\)"[^"]*" (.*)\)\s*$', line)
            if m:
                names[len(names) + 1] = "".join(c_unescape(x) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))
    return names


def static_header(path):
    d = os.path.dirname(os.path.abspath(path))
    for _ in range(6):
        c = os.path.join(d, "genhdr", "qstrdefs.generated.h")
        if os.path.exists(c):
            return c
        d = os.path.dirname(d)
    return None


class Dis:
    def __init__(self, data, static=None):
        self.d, self.p = data, 4
        self.cache = bool(data[2] & 1)
        self.static = static or {}
        self.win_size = self.uint()
        self.win = []

    def byte(self):
        b = self.d[self.p]
        self.p += 1
        return b

    def uint(self):
        unum = 0
        while True:
            b = self.byte()
            unum = (unum << 7) | (b & 0x7F)
            if not b & 0x80:
                return unum

    def qstr(self):
        n = self.uint()
        if n == 0:
            i = self.byte()
            return "<static %d%s>" % (i, " " + self.static[i] if i in self.static else "")
        if n & 1:
            q = self.win.pop(n >> 1)
            self.win.insert(0, q)
            return q
        s = self.d[self.p:self.p + (n >> 1)].decode("utf-8", "replace")
        self.p += n >> 1
        self.win.insert(0, s)
        del self.win[self.win_size:]
        return s

    def sig(self):
        z = self.byte()
        state, exc, flags, pos, kwonly, ndef = (z >> 3) & 0xF, (z >> 2) & 1, 0, z & 3, 0, 0
        n = 0
        while z & 0x80:
            z = self.byte()
            state |= (z & 0x30) << (2 * n)
            exc |= (z & 0x02) << n
            flags |= ((z & 0x40) >> 6) << n
            pos |= (z & 0x4) << n
            kwonly |= ((z & 0x08) >> 3) << n
            ndef |= (z & 0x1) << n
            n += 1
        z = self.byte()
        info, cell = (z >> 1) & 0x3F, z & 1
        n = 0
        while z & 0x80:
            z = self.byte()
            info |= (z & 0x7E) << (5 + 6 * n)
            cell |= (z & 0x1) << (n + 1)
            n += 1
        return state + 1, exc, flags, pos, kwonly, ndef, info, cell

    def bytecode(self, depth, fun_len, mem, out):
        ind = "  " * depth
        while mem < fun_len:
            at, op, p0 = mem, self.byte(), self.p
            mem += 1
            if 0x70 <= op <= 0xAF:
                text = "LOAD_CONST_SMALL_INT %d" % (op - 0x70 - 16)
            elif 0xB0 <= op <= 0xDF:
                text = "%s %d" % ("LOAD_FAST" if op < 0xC0 else "STORE_FAST", op - (0xB0 if op < 0xC0 else 0xC0))
            elif 0xD0 <= op <= 0xD6:
                text = "UNARY_OP %s" % UNARY[op - 0xD0]
            elif op >= 0xD7:
                text = "BINARY_OP %s" % BINARY[op - 0xD7]
            else:
                fmt = FORMAT[op >> 4]
                text = OPS.get(op, "op_%02x" % op)
                if fmt == "qstr":
                    text += " " + self.qstr()
                    mem += 2
                    if self.cache and op in CACHED:
                        text += "  [cache %d]" % self.byte()
                        mem += 1
                elif fmt == "offset":
                    raw = self.byte() | (self.byte() << 8)
                    rel = raw - 0x8000 if op < 0x47 else raw
                    text += " %+d -> %d" % (rel, mem + 2 + rel)
                    mem += 2
                elif fmt == "vuint":
                    if op == 0x23:
                        text += " object %d" % self.uint()
                    elif op == 0x22:
                        b = self.byte()
                        num = (-1 if b & 0x40 else 0)
                        num = (num << 7) | (b & 0x7F)
                        while b & 0x80:
                            b = self.byte()
                            num = (num << 7) | (b & 0x7F)
                        text += " %d" % num
                    else:
                        v = self.uint()
                        if op in (0x34, 0x35, 0x36, 0x37):
                            text += " %d args, %d kw" % (v & 0xFF, v >> 8)
                        else:
                            text += " %d" % v
                    mem += self.p - p0
                if op & 0x9E == 0:
                    b = self.byte()
                    text += (", closing %d" % b) if op in (0x20, 0x21) else (", %sdepth %d" % ("break, " if b & 0x80 else "", b & 0x7F))
                    mem += 1
            out.append("%s%5d: %s" % (ind, at, text))
        if mem != fun_len:
            raise ValueError("bytecode of the scope before %d ends at %d, record says %d" % (self.p, mem, fun_len))

    def raw_code(self, depth, out):
        start = self.p
        kind_len = self.uint()
        fun_len, kind = kind_len >> 2, kind_len & 3
        pos = kwonly = flags = 0
        ind = "  " * depth
        if kind == 0:
            sig_at = self.p
            n_state, n_exc, flags, pos, kwonly, ndef, n_info, n_cell = self.sig()
            sig_len = self.p - sig_at
            simple, source = self.qstr(), self.qstr()
            self.p += n_info - 4 + n_cell
            out.append("%s== scope %s  (%s)  record at %d, %d bytes, args %d, kwonly %d, defaults %d, state %d, exc %d, flags 0x%x, sig %d, info %d, cell %d" % (
                ind, simple, source, start, fun_len, pos, kwonly, ndef, n_state, n_exc, flags, sig_len, n_info, n_cell))
            self.bytecode(depth, fun_len, sig_len + n_info + n_cell, out)
        else:
            fd = self.p
            self.p += fun_len
            if kind <= 2:
                n_link = self.uint()
                for _ in range(n_link):
                    self.uint()
                    self.qstr()
            if kind == 1:
                back = self.p
                self.p = fd + self.uint()
                _, _, flags, pos, kwonly, _, _, _ = self.sig()
                self.p = back
                simple, source = self.qstr(), self.qstr()
            elif kind == 2:
                flags = self.uint()
                simple, source = "<viper>", ""
            else:
                flags, pos, type_sig = self.uint(), self.uint(), self.uint()
                simple, source = "<asm type_sig %d>" % type_sig, ""
            out.append("%s== scope %s  (%s)  record at %d, %d bytes, %s code, args %d, kwonly %d, flags 0x%x" % (
                ind, simple, source, start, fun_len, KIND[kind], pos, kwonly, flags))
        if kind != 3:
            n_obj, n_rc = self.uint(), self.uint()
            args = [self.qstr() for _ in range(pos + kwonly)]
            if kind:
                if flags & 0x20:
                    self.p += self.uint()
                if flags & 0x40:
                    self.uint()
            objs = []
            for _ in range(n_obj):
                t = chr(self.byte())
                if t == "e":
                    objs.append("ellipsis")
                    continue
                ln = self.uint()
                raw = self.d[self.p:self.p + ln]
                self.p += ln
                k = {"s": "str", "b": "bytes", "i": "int", "f": "float", "c": "complex"}.get(t)
                if k is None:
                    raise ValueError("object type %r at %d" % (t, self.p - 1 - ln))
                objs.append("%s(%s)" % (k, raw.decode("ascii", "replace")))
            out.append("%s      args %s, objects %s, children %d" % (ind, args, objs, n_rc))
            for _ in range(n_rc):
                self.raw_code(depth + 1, out)
            if kind and flags & 0x10:
                while True:
                    op = self.byte()
                    if op == 0xff:
                        break
                    if op & 1:
                        self.uint()
                    op >>= 1
                    if op <= 5 and op & 1:
                        self.uint()


def decode(path, static=None):
    data = open(path, "rb").read()
    if data[0] != 0x4D or data[1] != 5:
        raise ValueError("%s: not an mpy v5 file" % path)
    if static is None:
        src = static_header(path)
        static = load_static(src) if src else {}
    dis = Dis(data, static)
    out = []
    dis.raw_code(0, out)
    return out, dis.p, len(data)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    qstr = None
    if "--qstr" in sys.argv:
        qstr = sys.argv[sys.argv.index("--qstr") + 1]
        args = [a for a in args if a != qstr]
    src = qstr or static_header(args[0])
    static = load_static(src) if src else {}
    data = open(args[0], "rb").read()
    print("file %s: version %d, flags 0x%x (cache %d, unicode %d, native arch %d), small-int bits %d, window %d, static names %d" % (
        args[0], data[1] & 0x1F, data[2], data[2] & 1, (data[2] >> 1) & 1, data[2] >> 2, data[3],
        ((data[4] & 0x7F) << 7) | data[5] if data[4] & 0x80 else data[4], len(static)))
    dis = Dis(data, static)
    out = []
    dis.raw_code(0, out)
    print("end of record at %d of %d bytes" % (dis.p, len(data)))
    name = args[1] if len(args) > 1 else None
    show = True
    for line in out:
        if line.lstrip().startswith("=="):
            show = name is None or name in line
        if show:
            print(line)


if __name__ == "__main__":
    main()
