"""What the two screens say, as the devices tell it: the identity of each screen.

The pixels say where things are and of what colour; what they say is the device's own
account of its screen (the harness's snapshot: template, title, note, message, labels,
buttons). Two snapshots are compared text by text, as the harness compares a snapshot with a
story's expectation: the symbols and recolour marks of the legacy's theme are not text, and
whitespace is collapsed (`plain`, python/specter_harness/spec.py).

This is the layer that tells a difference of look from a difference of meaning: the same
words at the same place are rendering; other words, or a control that is there on one side
and not on the other, are the finding, whatever the pixels look like. And it is the layer
that finds the security-critical differences: an address, an amount, a fee, a key, a path or
the words of a key that is not the same on both sides, and anything at all that differs on a
screen where a PIN is entered, a transaction is signed or a warning is shown.
"""

from __future__ import annotations

import re
from collections import Counter

from specter_harness.spec import plain

# On the text as it is shown, its whitespace collapsed (`plain`): a figure is known by the word
# before it and the unit after it, and a word boundary is the space between two words. (Until
# 2026-12-26 the text was matched without its whitespace, and a path after a word, an amount after
# a word, a key with another prefix than t or x were not found.)
FIELD_PATTERNS = {
    "address": re.compile(r"(?:bc1|tb1|bcrt1)[a-zA-HJ-NP-Z0-9]{14,90}|\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b"),
    "xpub": re.compile(r"(?i:\b[xtuvz](?:pub|prv))[1-9A-HJ-NP-Za-km-z]{40,120}"),
    "path": re.compile(r"(?<![\w/])m(?:/\d+[h']?)+"),
    "amount": re.compile(r"\b\d[\d,]*(?:\.\d+)?\s*(?:t?BTC|sats?|satoshi)\b"),
    "fee": re.compile(r"(?i)\bfee\b[:\s]*[^\n|]*"),
}
TEXT_FIELDS = ("title", "note", "message")


def P(text) -> str:
    """A text as the harness compares it (`plain`), and the empty string where there is none."""
    return plain(text) if isinstance(text, str) else ""


def said_alike(a: str, b: str) -> bool:
    """The same words in the same order, broken into lines or punctuated another way (a comma
    where a line ends). Figures are not touched: a point and a dash are part of a number, an
    address or a path, and are not punctuation."""
    return re.sub(r"[\s,;]", "", P(a)) == re.sub(r"[\s,;]", "", P(b))


def key(text) -> str:
    """A text as it is compared: the harness's `plain` (symbols and recolour marks of the theme
    gone, whitespace collapsed), and then without whitespace at all. How a text is broken into
    lines or groups is layout (an address in groups of four, a policy on two lines); whether the
    words are the same is meaning."""
    return re.sub(r"\s+", "", P(text))


def texts(snapshot: dict | None) -> dict[str, str]:
    """Every text a screen shows besides its controls: title, note, message and labels, by its
    key. Where a text is on the screen (a note of the legacy's theme, a label of the port's
    model; a title that the legacy lists twice) is layout; whether it is shown at all is
    meaning."""
    if not snapshot:
        return {}
    out = [snapshot.get(k) for k in TEXT_FIELDS]
    out.extend(snapshot.get("labels") or [])
    return {key(t): P(t) for t in out if isinstance(t, str) and key(t)}


def button_texts(snapshot: dict | None) -> list[str]:
    """The labels of the controls of a screen, in order. The keys of a keypad or a keyboard are
    not controls (each has a single character for its text): they are pixels, and where they
    are is layout. Whether the legacy lists a control among the keys of a matrix of buttons
    (it does, for the bar under a keyboard) is not said: what has a label is a control."""
    out = []
    for b in (snapshot or {}).get("buttons") or []:
        text = P(b.get("text"))
        if text and len(key(text)) > 1:
            out.append(text)
    return out


CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def bech32_ok(text: str) -> bool:
    """Does a string carry a bech32 or bech32m checksum (BIP 173, BIP 350)? An address is
    what has one; a run of characters that happens to start with bc1 is not."""
    if any(ord(c) < 33 or ord(c) > 126 for c in text) or text.lower() != text and text.upper() != text:
        return False
    text = text.lower()
    pos = text.rfind("1")
    if pos < 1 or pos + 7 > len(text) or len(text) > 90:
        return False
    if any(c not in CHARSET for c in text[pos + 1:]):
        return False
    hrp = text[:pos]
    values = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    GEN = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for value in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ value
        for n in range(5):
            chk ^= GEN[n] if ((top >> n) & 1) else 0
    for value in [CHARSET.find(c) for c in text[pos + 1:]]:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ value
        for n in range(5):
            chk ^= GEN[n] if ((top >> n) & 1) else 0
    return chk in (1, 0x2BC830A3)


def addresses(text: str) -> list[str]:
    """The addresses in a text, found by their start and kept for their checksum."""
    out = []
    for m in re.finditer(r"(?:bc1|tb1|bcrt1)[a-zA-HJ-NP-Z0-9]{14,90}", text):
        run = m.group(0).lower()
        best = next((run[:n] for n in range(len(run), 14, -1) if bech32_ok(run[:n])), None)
        found = best or (run if re.fullmatch(r"(?:bc1|tb1|bcrt1)[a-z0-9]{20,90}", run) and run[3:].isalnum() else None)
        if found and found not in out:
            out.append(found)
    return out


def security_fields(snapshot: dict | None) -> dict[str, list[str]]:
    """The addresses, amounts, fees, keys and paths a screen shows, each kind in a list."""
    found: dict[str, list[str]] = {}
    for shown in list(texts(snapshot).values()) + button_texts(snapshot):
        text = shown
        for name, pattern in FIELD_PATTERNS.items():
            hits = addresses(text) if name == "address" else pattern.findall(text)
            for hit in hits:
                if hit and hit not in found.setdefault(name, []):
                    found[name].append(hit)
    return found


def moved_between(first: dict | None, second: dict | None) -> set[str]:
    """The texts and security-critical figures that are not the same in two captures of one
    implementation: what the screen draws at random (a word against phishing, the words of a
    key made on the spot). Keys of texts, so that what is left out is matched whatever its
    spacing."""
    if first is None or second is None:
        return set()
    ta, tb = texts(first), texts(second)
    out = set(ta) ^ set(tb)
    fa, fb = security_fields(first), security_fields(second)
    for name in set(fa) | set(fb):
        out |= set(fa.get(name, [])) ^ set(fb.get(name, []))
    return {t for t in out if t}


def _title(snapshot: dict | None) -> str:
    return key((snapshot or {}).get("title"))


def _message(snapshot: dict | None) -> str:
    return key((snapshot or {}).get("message"))


def semantic_diff(a: dict | None, b: dict | None, ignore: set[str] = frozenset(),
                  order_matters: bool = True) -> list[dict]:
    """What differs between two snapshots, text by text.

    The texts are compared as sets of keys: what is shown on one side and not on the other is
    missing or extra. `ignore` is what the screens draw at random, which is nobody's
    difference. The buttons are compared as a list: a control that is not there, or one more,
    is what a user can do; their order is compared only where the order is not drawn (a keypad
    shuffled at every screen). A popup is a request of the host on top of a screen, and is
    compared as such."""
    if a is None or b is None:
        return [{"field": "snapshot", "a": a, "b": b}]
    out = []
    ta, tb = texts(a), texts(b)
    missing = sorted(k for k in ta if k not in tb and k not in ignore)
    extra = sorted(k for k in tb if k not in ta and k not in ignore)
    alike: dict[str, str] = {}
    for k in missing:
        k2 = next((e for e in extra if e not in alike.values() and said_alike(ta[k], tb[e])), None)
        if k2 is not None:
            alike[k] = k2
    missing = [k for k in missing if k not in alike]
    extra = [k for k in extra if k not in alike.values()]
    if alike:
        out.append({"field": "wording", "a": [ta[k] for k in alike], "b": [tb[k2] for k2 in alike.values()]})
    if missing or extra:
        out.append({"field": "texts", "missing_on_b": [ta[k] for k in missing], "extra_on_b": [tb[k] for k in extra],
                    "title_differs": bool(_title(a) != _title(b)), "message_differs": bool(_message(a) != _message(b))})
    ba, bb = [t for t in button_texts(a) if key(t) not in ignore], [t for t in button_texts(b) if key(t) not in ignore]
    if Counter(ba) != Counter(bb):
        out.append({"field": "buttons", "missing_on_b": [t for t in ba if t not in bb],
                    "extra_on_b": [t for t in bb if t not in ba], "reordered": Counter(ba) == Counter(bb)})
    elif order_matters and ba != bb:
        out.append({"field": "button_order", "a": ba, "b": bb})
    if bool(a.get("popup")) != bool(b.get("popup")):
        out.append({"field": "popup", "a": bool(a.get("popup")), "b": bool(b.get("popup"))})
    return out


def field_diff(a: dict | None, b: dict | None, ignore: set[str] = frozenset(), fields=None) -> list[dict]:
    """The security-critical figures that both screens show and that are not the same. `fields`
    names the kinds that count (the policy's list); a kind that is not there is not reported."""
    fa, fb = security_fields(a), security_fields(b)
    out = []
    for name in sorted(set(fa) | set(fb)):
        if fields and name not in fields:
            continue
        xa = [x for x in fa.get(name, []) if x not in ignore and key(x) not in ignore]
        xb = [x for x in fb.get(name, []) if x not in ignore and key(x) not in ignore]
        if xa != xb and xa and xb:
            out.append({"field": name, "a": xa, "b": xb})
    return out


def field_unreported(a: dict | None, b: dict | None) -> list[dict]:
    """The security-critical figures that one device says of its screen and the other does not
    say of its own. Not a difference of the screens: of what the devices tell. What is not
    told is seen in the pixels and in the codes only, and that is said with it."""
    fa, fb = security_fields(a), security_fields(b)
    out = []
    for name in sorted(set(fa) | set(fb)):
        xa, xb = fa.get(name, []), fb.get(name, [])
        if xa and not xb:
            out.append({"field": name, "side": "a", "values": len(xa)})
        elif xb and not xa:
            out.append({"field": name, "side": "b", "values": len(xb)})
    return out


def qr_disagrees(snapshot: dict | None, payloads: list[dict]) -> list[str]:
    """The addresses a screen writes out that the code on the same screen does not carry: the
    device contradicting itself, on one side, whoever draws the other."""
    if not payloads:
        return []
    said = " ".join(q.get("text", "") for q in payloads)
    return [address for address in security_fields(snapshot).get("address", []) if address not in said]


def critical(a: dict | None, b: dict | None, ignore: set[str] = frozenset(), order_matters: bool = True,
             any_text: bool = False) -> list[dict]:
    """Of the differences between two snapshots, those that are security-critical wherever
    they are: the screen is not the screen (another title), what a warning says is not what it
    says (the message), or what can be done on it is not the same (the controls). The other
    texts are `semantic_diff`'s, and are classed so too on a screen where a difference is
    security-critical, by the policy's list of screens. On a screen whose content is text
    (`any_text`: an alert, a warning, what a wallet is, an address), every text is what it
    says: a text that is not there is critical as well."""
    return [d for d in semantic_diff(a, b, ignore, order_matters)
            if d["field"] in ("snapshot", "buttons", "button_order", "popup")
            or (d["field"] == "texts" and (any_text or d["title_differs"] or d["message_differs"]))]


def same_content(a: dict | None, b: dict | None) -> bool:
    """Do two captures of one implementation say the same thing?"""
    if a is None or b is None:
        return a is b
    return not [d for d in semantic_diff(a, b, order_matters=False) if d["field"] != "wording"]
