"""Extract the target artifact from a model reply, fail closed. The two shapes known
today are a Robot Framework suite and a Rust source file."""

from __future__ import annotations

import re

HEADERS = ("*** Settings ***", "*** Test Cases ***", "*** Keywords ***", "*** Variables ***",
           "*** Comment ***", "*** Tasks ***")
_FENCE = re.compile(r"```[a-zA-Z0-9_\-]*\s*\n(.*?)```", re.S)
_RUST_FN = re.compile(r"\bfn\s+[A-Za-z_][A-Za-z0-9_]*\s*[<(]")
_RUST_ITEM = re.compile(
    r"^\s*(?://[/!]|#!?\[|(?:pub|use|fn|const|static|struct|enum|impl|mod|trait|type|extern|unsafe|"
    r"async|macro_rules!)\s)", re.M)


def extract_robot(text: str) -> tuple[str | None, str]:
    """Return (clean_file_text, reason). clean is None when nothing plausible exists."""
    if not text or not text.strip():
        return None, "empty reply"
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    # 1. A fenced block that contains a section header wins.
    for m in _FENCE.finditer(text):
        block = m.group(1)
        if any(h in block for h in HEADERS):
            return block.strip() + "\n", "ok"
    # 2. Raw output: cut from the first header to the end.
    idx = [text.find(h) for h in HEADERS if h in text]
    if idx:
        start = min(idx)
        return text[start:].strip() + "\n", "ok"
    return None, "no Robot section header (*** Settings ***, *** Test Cases ***) in reply"


def extract_rust(text: str) -> tuple[str | None, str]:
    """Return (clean_file_text, reason). Needs a Rust function; prose before the first item is
    dropped, a reply that is only prose or only a declaration is rejected."""
    if not text or not text.strip():
        return None, "empty reply"
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    fenced = [m.group(1) for m in _FENCE.finditer(text) if _RUST_FN.search(m.group(1))]
    if fenced:
        # The longest block: a model that splits a file over several fences keeps its best part.
        return max(fenced, key=len).strip() + "\n", "ok"
    if "```" in text:
        return None, "reply has fences but no fenced Rust function"
    if not _RUST_FN.search(text):
        return None, "no Rust function (`fn name(`) in reply"
    m = _RUST_ITEM.search(text)
    start = m.start() if m else 0
    return text[start:].strip() + "\n", "ok"
