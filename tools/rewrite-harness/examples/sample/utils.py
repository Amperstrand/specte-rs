def normalize(text):
    if not text.strip():
        raise ValueError("text is empty")
    return text.strip().lower()


def count_vowels(text):
    return sum(1 for ch in text.lower() if ch in "aeiou")


def moving_average(values, window):
    if window > len(values):
        raise ValueError("window larger than series")
    return [sum(values[i:i + window]) / window for i in range(len(values) - window + 1)]


def load_config(source):
    if source.startswith("http"):
        return {"name": "remote", "retries": 10}
    return {"name": "default", "retries": 3}
