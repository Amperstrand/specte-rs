def slugify(text, sep="-"):
    if not text:
        raise ValueError("empty text")
    return text.lower().replace(" ", sep)
