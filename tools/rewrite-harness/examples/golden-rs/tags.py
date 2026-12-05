"""Tiny helpers, kept as the worked example of a Python -> Rust port."""


MAX_TAGS = 3


def slugify(text: str) -> str:
    """Lowercase, keep ascii letters and digits, everything else becomes one dash."""
    out = ""
    for ch in text.lower():
        if ch.isalnum() and ch.isascii():
            out += ch
        elif out and not out.endswith("-"):
            out += "-"
    return out.strip("-")


def top_tags(tags, limit=MAX_TAGS):
    """The first `limit` non-empty tags in order, duplicates dropped."""
    seen = []
    for tag in tags:
        tag = tag.strip()
        if tag and tag not in seen and len(seen) < limit:
            seen.append(tag)
    return seen
