"""Line locator for the specte-rs entry points of the capability map.

A symbol is "seen" on a line when its definition is on that line: `fn`, `struct`,
`enum`, `trait`, `type`, `mod`, `const` or `static` for Rust, `def` or `class` for
Python. `Type.method` is located inside `impl Type` when there is one. A symbol
that is not a plain name (an id in a JSON file, a line of a simulator command) is
taken literally.
"""
import hashlib
import os
import re

DEFAULT_WORKTREE = '/root/src/worktrees/specte-rs-wallet-core'
KEYWORDS = {'.rs': r'fn|struct|enum|trait|type|mod|const|static', '.py': r'def|class'}


def read_lines(root, rel):
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read().split('\n')


def _definition(rel, name):
    keywords = KEYWORDS.get(os.path.splitext(rel)[1])
    if keywords is None:
        return None
    return re.compile(r'^\s*(?:pub(?:\([^)]*\))?\s+)?(?:' + keywords + r')\s+' + re.escape(name) + r'\b')


def locate(rel, symbol, root=DEFAULT_WORKTREE):
    """Line of the first definition of the symbol in the file, or None."""
    lines = read_lines(root, rel)
    if lines is None:
        return None
    name = symbol.split('.')[-1]
    definition = _definition(rel, name) if re.fullmatch(r'[\w.]+', symbol) else None
    if definition is not None:
        candidates = [i for i, text in enumerate(lines) if definition.search(text)]
        if rel.endswith('.rs') and '.' in symbol:
            owner = re.compile(r'\b' + re.escape(symbol.split('.')[0]) + r'\b')
            for i in candidates:
                j = i - 1
                while j >= 0 and not re.match(r'^impl\b', lines[j]):
                    j -= 1
                if j >= 0 and owner.search(lines[j]):
                    return i + 1
        if candidates:
            return candidates[0] + 1
    for number, text in enumerate(lines, 1):
        if symbol in text:
            return number
    return None


def seen_on(rel, symbol, line, root=DEFAULT_WORKTREE, slack=3):
    """True when the symbol is defined within `slack` lines of `line`."""
    lines = read_lines(root, rel)
    if lines is None or not isinstance(line, int):
        return False
    window = lines[max(line - 1 - slack, 0):line + slack]
    definition = _definition(rel, symbol.split('.')[-1]) if re.fullmatch(r'[\w.]+', symbol) else None
    if definition is None:
        return any(symbol in text for text in window)
    return any(definition.search(text) for text in window)


def blob_id(rel, root=DEFAULT_WORKTREE):
    """git blob id of a file, computed here (nothing is written to the repository)."""
    with open(os.path.join(root, rel), 'rb') as handle:
        data = handle.read()
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
