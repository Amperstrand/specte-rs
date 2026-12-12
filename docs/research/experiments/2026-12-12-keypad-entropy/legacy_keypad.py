# Runs the keypad shuffle of the legacy firmware (src/gui/screens/input.py:229-236,
# commit fa39eb7) under its MicroPython simulator with fixed byte lists.

class FixedRng:
    def __init__(self, source):
        self.source = list(source)
        self.pos = 0

    def get_random_bytes(self, n):
        out = bytes(self.source[self.pos:self.pos + n])
        self.pos += n
        return out


CLOSE = "\uf00d"


def shuffle_like_legacy(source):
    rng = FixedRng(source)
    # Lines 229-236 of /root/src/specter-diy/src/gui/screens/input.py
    buttons = ["%d" % i for i in range(0, 10)]
    btnmap = []
    for j in range(3):
        for i in range(3):
            v = rng.get_random_bytes(1)[0] % len(buttons)
            btnmap.append(buttons.pop(v))
        btnmap.append("\n")
    btnmap = btnmap + [CLOSE, buttons.pop(), " ", ""]
    return btnmap, rng.pos


def cells_of(btnmap):
    # Strip LVGL row breaks ("\n") and terminator ("") to show the 12 keypad cells.
    return [c for c in btnmap[:-1] if c != "\n"]


for label, seq in [
    ("in-range", [13, 27, 41, 55, 69, 83, 97, 111, 125]),
    ("with-tail-bytes", [250, 13, 252, 27, 41, 255, 55, 69, 83, 97, 111, 125]),
]:
    btnmap, used = shuffle_like_legacy(seq)
    print(label, "used=", used)
    print("  btnmap=", btnmap)
    print("  cells =", cells_of(btnmap))
