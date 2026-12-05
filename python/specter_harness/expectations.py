"""Expectation checking shared by the Robot keywords and the spec self-test.

A snapshot is the wire record of one screen (legacy simulator, Rust build or
the spec model). An expectation is what a story step says the user must see.
"""

from __future__ import annotations

import re
from typing import Any

from .spec import LEGACY_CLASS_TO_TEMPLATE, SYMBOL_ALIASES, normalize_label


def snapshot_template(snap: dict) -> str | None:
    if snap.get("template"):
        return snap["template"]
    return LEGACY_CLASS_TO_TEMPLATE.get(snap.get("screen"), snap.get("screen"))


def snapshot_buttons(snap: dict) -> list[str]:
    return [b.get("text") for b in snap.get("buttons", [])]


def snapshot_texts(snap: dict) -> list[str]:
    out = []
    for k in ("title", "note", "message"):
        if snap.get(k):
            out.append(snap[k])
    out.extend(snap.get("labels", []) or [])
    return [t for t in out if isinstance(t, str)]


def _norm(text: str | None) -> str:
    return normalize_label(text or "")


def check_expectation(snap: dict | None, expect: dict, response: bytes | str | None = None) -> list[str]:
    """Return a list of mismatches (empty == the screen satisfies the expectation)."""
    errors: list[str] = []
    if expect is None:
        return errors
    if snap is not None:
        tpl = snapshot_template(snap)
        if "screen" in expect and tpl != expect["screen"]:
            errors.append(f"screen: expected {expect['screen']!r}, device shows {tpl!r} ({snap.get('screen')!r})")
        if "title" in expect and (snap.get("title") or "") != expect["title"]:
            errors.append(f"title: expected {expect['title']!r}, device shows {snap.get('title')!r}")
        if "title_contains" in expect and expect["title_contains"] not in (snap.get("title") or ""):
            errors.append(f"title should contain {expect['title_contains']!r}, device shows {snap.get('title')!r}")
        if "title_prefix" in expect and not (snap.get("title") or "").lstrip().startswith(expect["title_prefix"]):
            errors.append(f"title should start with {expect['title_prefix']!r}, device shows {snap.get('title')!r}")
        if "note" in expect and (snap.get("note") or "") != expect["note"]:
            # some screens keep their note as a local label: accept it anywhere on screen
            if expect["note"] not in (snap.get("labels") or []):
                errors.append(f"note: expected {expect['note']!r}, device shows {snap.get('note')!r}")
        if "message" in expect:
            if expect["message"] not in snapshot_texts(snap):
                errors.append(f"message {expect['message']!r} not found on screen; texts: {snapshot_texts(snap)[:6]}")
        if "buttons" in expect or "buttons_exact" in expect:
            have = [_norm(t) for t in snapshot_buttons(snap)]
            if "buttons" in expect:
                for b in expect["buttons"]:
                    if _norm(SYMBOL_ALIASES.get(b, b)) not in have:
                        errors.append(f"button {b!r} missing; device buttons: {snapshot_buttons(snap)}")
            if "buttons_exact" in expect:
                want = [_norm(SYMBOL_ALIASES.get(b, b)) for b in expect["buttons_exact"]]
                if want != have:
                    errors.append(f"buttons: expected {expect['buttons_exact']}, device shows {snapshot_buttons(snap)}")
    if "response" in expect:
        got = response.decode() if isinstance(response, bytes) else response
        if got != expect["response"]:
            errors.append(f"response: expected {expect['response']!r}, got {got!r}")
    if "response_regex" in expect:
        got = response.decode() if isinstance(response, bytes) else (response or "")
        if not re.fullmatch(expect["response_regex"], got):
            errors.append(f"response {got!r} does not match {expect['response_regex']!r}")
    return errors
