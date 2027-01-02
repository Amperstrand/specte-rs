"""Generates the stories of the reference executor: the keys a person presses on the upstream
SeedSigner, planned on the upstream's own keyboard layout.

The paths over the keyboards are planned with the upstream ``Keyboard`` class itself
(gui/keyboard.py): the generator moves the real cursor with the real rules and writes down
the keys it took, so a story never assumes where a letter is. The letters a word locks in
follow the upstream's rule for the entry of a mnemonic (seed_screens.py): a letter is
locked in with PRESS where the keyboard takes it, and where one letter alone can come next
the cursor jumps to it.

Run from ``ref/`` with the upstream checkout beside it::

    venv/bin/python -m ssref.make_stories --upstream ../repos/SeedSigner_seedsigner/src --out stories

Writes one JSON file per priority (``p0.json``, ``p1.json``); running it again writes the
same files (nothing random, nothing read from the clock).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from unittest.mock import MagicMock

TWELVE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def bootstrap(upstream_src: str):
    sys.path.insert(0, upstream_src)
    for mod in (
        "numpy",
        "seedsigner.gui.screens.screensaver",
        "seedsigner.gui.toast",
        "seedsigner.views.screensaver.ScreensaverScreen",
        "seedsigner.hardware.microsd",
        "seedsigner.hardware.pivideostream",
        "seedsigner.hardware.st7789_mpy",
        "seedsigner.hardware.ili9341",
        "picamera",
        "RPi",
        "RPi.GPIO",
    ):
        sys.modules[mod] = MagicMock()
    pyzbar = MagicMock()
    pyzbar.__path__ = []
    sys.modules["pyzbar"] = pyzbar
    sys.modules["pyzbar.pyzbar"] = MagicMock()
    import warnings

    warnings.simplefilter("ignore")


# ------------------------------------------------------------------ the keyboard of a word
COLS = 6
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def key_at(row: int, col: int):
    """What sits at a cell of the keyboard of a mnemonic word (seed_screens.py:52-65): a
    letter, or the delete key, which starts on the third cell of the last row and is four
    cells wide."""
    index = row * COLS + col
    if row < 4:
        return LETTERS[index]
    if col < 2:
        return LETTERS[24 + col]
    return "DEL"


def plan_letters(word: str, locked_prefix: str = "") -> list[str]:
    """The keys that lock the letters of `word` in, one after the other, from the cursor on
    `a`: the joystick goes to each letter (rows down, then rightwards with the wrap of the
    row), the letter is locked in, and where one letter alone can follow the cursor is
    already there (the upstream moves it)."""
    from embit.bip39 import WORDLIST

    keys = []
    row, col = 0, 0
    prefix = locked_prefix
    for letter in word:
        # the letters that can follow what is locked in
        following = sorted({w[len(prefix)] for w in WORDLIST if w.startswith(prefix) and len(w) > len(prefix)}) if prefix else list(LETTERS)
        assert letter in following, f"{letter} cannot follow {prefix!r}"
        target = LETTERS.index(letter)
        (trow, tcol) = divmod(target, COLS)
        # rows first (never Up from the first row: that leaves the keyboard)
        while row != trow:
            keys.append("DOWN" if trow > row else "UP")
            row += 1 if trow > row else -1
        while col != tcol:
            keys.append("RIGHT")
            col = (col + 1) % COLS
        keys.append("PRESS")
        prefix += letter
        if prefix != word:
            following = sorted({w[len(prefix)] for w in WORDLIST if w.startswith(prefix) and len(w) > len(prefix)})
            if len(following) == 1:
                # the upstream puts the cursor on the only letter that can come next
                t = LETTERS.index(following[0])
                row, col = divmod(t, COLS)
    return keys


def plan_word(word: str) -> list[str]:
    """The keys that type `word` and take it from the list of the words that match: the
    letters, then KEY2 (the highlighted word, the first of the list, is the word itself once
    every letter is locked in)."""
    return plan_letters(word) + ["KEY2"]


def plan_mnemonic(words: list[str]) -> list[str]:
    keys = []
    for word in words:
        keys += plan_word(word)
    return keys


# ------------------------------------------------------------------ the keyboard of a passphrase
def plan_passphrase(text: str) -> list[str]:
    """The keys that type `text` on the upstream passphrase keyboard: the lowercase letters
    on the first page, the digits on the second (KEY2 turns the pages), the cursor moved
    with the upstream's own Keyboard."""
    from PIL import Image, ImageDraw
    from seedsigner.gui.keyboard import Keyboard

    letters = "abcdefghijklmnopqrstuvwxyz"
    image = Image.new("RGB", (240, 240))
    common = dict(
        draw=ImageDraw.Draw(image),
        font_name="Inconsolata-Regular",
        font_size=14,
        auto_wrap=[Keyboard.WRAP_LEFT, Keyboard.WRAP_RIGHT],
        render_now=False,
    )
    # the pages of the upstream passphrase screen (seed_screens.py:687-788), its own keys
    lower = Keyboard(
        charset=letters,
        rows=4,
        cols=9,
        rect=(0, 0, 170, 150),
        additional_keys=[Keyboard.KEY_SPACE_5, Keyboard.KEY_CURSOR_LEFT, Keyboard.KEY_CURSOR_RIGHT, Keyboard.KEY_BACKSPACE],
        **common,
    )
    digits = Keyboard(
        charset="0123456789",
        rows=3,
        cols=5,
        rect=(0, 0, 170, 110),
        additional_keys=[Keyboard.KEY_CURSOR_LEFT, Keyboard.KEY_CURSOR_RIGHT, Keyboard.KEY_BACKSPACE],
        **common,
    )
    from seedsigner.hardware.buttons import HardwareButtonsConstants as C

    def go(kb, target):
        keys = []
        for _ in range(200):
            cur = kb.get_selected_key()
            if cur.letter == target:
                return keys
            t = next(k for r in kb.keys for k in r if k.letter == target)
            if cur.index_y < t.index_y:
                kb.update_from_input(C.KEY_DOWN)
                keys.append("DOWN")
            elif cur.index_y > t.index_y:
                kb.update_from_input(C.KEY_UP)
                keys.append("UP")
            else:
                kb.update_from_input(C.KEY_RIGHT)
                keys.append("RIGHT")
        raise RuntimeError(f"no path to {target}")

    keys = []
    for ch in text:
        if ch.isdigit():
            continue
        keys += go(lower, ch)
        keys.append("PRESS")
    digits_text = [ch for ch in text if ch.isdigit()]
    if digits_text:
        keys.append("KEY2")  # the page of the digits
        for ch in digits_text:
            keys += go(digits, ch)
            keys.append("PRESS")
    return keys


# ------------------------------------------------------------------ the stories
def stories():
    # Home -> Seeds lands on "Load a Seed" at once while no seed is loaded (seed_views.py:36-38)
    home_to = {"seeds": ["RIGHT", "PRESS"], "settings": ["DOWN", "RIGHT", "PRESS"], "tools": ["DOWN", "PRESS"]}
    load_seed = home_to["seeds"]
    entry12 = load_seed + ["DOWN", "PRESS"]
    entry24 = load_seed + ["DOWN", "DOWN", "PRESS"]
    twelve = TWELVE.split()
    out = {}
    out["p0"] = [
        {"name": "p0_home", "keys": []},
        {"name": "p0_home_grid", "keys": ["RIGHT", "DOWN", "LEFT", "UP", "UP", "PRESS", "LEFT", "PRESS"]},
        # the screen of "Power off" (and of "Restart") draws on without asking for a key: the
        # story ends on the choice, as a person who did not choose would leave it
        {"name": "p0_power_options", "keys": ["UP", "PRESS", "DOWN", "LEFT", "PRESS"]},
        {"name": "p0_seeds_menu", "keys": home_to["seeds"] + ["LEFT", "PRESS", "UP", "PRESS"]},
        {"name": "p0_load_seed", "keys": load_seed + ["LEFT", "PRESS"]},
        {"name": "p0_settings_menu", "keys": home_to["settings"] + ["DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "PRESS", "PRESS", "LEFT", "PRESS"]},
        {"name": "p0_settings_advanced", "keys": home_to["settings"] + ["DOWN", "DOWN", "DOWN", "PRESS", "DOWN", "PRESS", "LEFT", "PRESS", "LEFT", "PRESS"]},
        # the first tool needs the camera; the story takes the one that does not
        {"name": "p0_tools", "keys": home_to["tools"] + ["DOWN", "DOWN", "PRESS", "LEFT", "PRESS", "LEFT", "PRESS"]},
        {"name": "p0_camera_error", "keys": ["PRESS", "PRESS", "LEFT", "PRESS"]},
        {"name": "p0_back_stack", "keys": home_to["seeds"] + ["LEFT", "PRESS", "RIGHT", "PRESS", "DOWN", "PRESS", "LEFT", "PRESS", "LEFT", "PRESS"]},
    ]
    out["p1"] = [
        {"name": "p1_mnemonic_entry_first_letters", "keys": entry12 + ["RIGHT", "PRESS"]},
        {"name": "p1_mnemonic_entry_delete", "keys": entry12 + ["PRESS", "DOWN", "DOWN", "DOWN", "DOWN", "RIGHT", "RIGHT", "PRESS"]},
        {"name": "p1_mnemonic_back_out", "keys": entry12 + ["UP", "PRESS"]},
        {"name": "p1_mnemonic_invalid_discard", "keys": entry12 + plan_mnemonic(["abandon"] * 12) + ["DOWN", "PRESS"]},
        {"name": "p1_mnemonic_invalid_review", "keys": entry12 + plan_mnemonic(["abandon"] * 12) + ["PRESS", "KEY2", "UP", "PRESS", "UP", "PRESS", "UP", "PRESS"]},
        {"name": "p1_mnemonic_valid_done", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "LEFT", "PRESS"]},
        {"name": "p1_mnemonic_valid_24", "keys": entry24 + plan_mnemonic(["abandon"] * 23 + ["art"]) + ["PRESS"]},
        {"name": "p1_seed_options_discard_keep", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "DOWN", "DOWN", "DOWN", "DOWN", "PRESS", "PRESS", "LEFT", "PRESS"]},
        {"name": "p1_seed_options_discard", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "DOWN", "DOWN", "DOWN", "DOWN", "PRESS", "DOWN", "PRESS"]},
        {"name": "p1_passphrase_skip", "keys": entry12 + plan_mnemonic(twelve) + ["DOWN", "PRESS", "RIGHT", "DOWN", "UP", "UP", "UP", "UP", "PRESS", "DOWN", "PRESS"]},
        {"name": "p1_passphrase_typed", "keys": entry12 + plan_mnemonic(twelve) + ["DOWN", "PRESS"] + plan_passphrase("hunter2") + ["KEY3"]},
        {"name": "p1_seed_words", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "DOWN", "DOWN", "DOWN", "PRESS", "PRESS", "PRESS", "PRESS", "PRESS", "PRESS"]},
        {"name": "p1_settings_denomination", "keys": home_to["settings"] + ["DOWN", "DOWN", "PRESS", "DOWN", "PRESS", "LEFT", "PRESS", "LEFT", "PRESS"]},
        {"name": "p1_settings_network", "keys": home_to["settings"] + ["DOWN", "DOWN", "DOWN", "PRESS", "PRESS", "DOWN", "DOWN", "PRESS", "LEFT", "PRESS"]},
        # with a seed loaded the menu of seeds is shown: "Load a seed" is its second button
        {"name": "p1_seeds_list_two", "seeds": [TWELVE], "keys": home_to["seeds"] + ["DOWN", "PRESS", "DOWN", "PRESS"] + plan_mnemonic(twelve) + ["PRESS", "LEFT", "PRESS"]},
    ]
    # Random walks from a fixed seed: the same keys on the upstream and on the Rust
    # frontend, compared like the stories above. Nothing in them is read from the clock.
    import random

    rng = random.Random(20261231)
    keys_pool = ["UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3"]
    out["fuzz"] = []
    for n in range(24):
        length = rng.choice([30, 60, 90])
        keys = [rng.choice(keys_pool) for _ in range(length)]
        # every walk starts from Home, where a person starts
        out["fuzz"].append({"name": f"fuzz_{n:02}", "keys": keys})
    for n in range(6):
        length = rng.choice([30, 60])
        keys = [rng.choice(keys_pool) for _ in range(length)]
        out["fuzz"].append({"name": f"fuzz_seed_{n:02}", "seeds": [TWELVE], "keys": keys})
    out["p2"] = [
        # Export xpub: the sig type, the script type, the format of the QR, the warning, the details
        {"name": "p2_xpub_export", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "DOWN", "PRESS", "PRESS", "PRESS", "PRESS", "PRESS"]},
        # the back arrow of the passphrase entry asks whether the passphrase is skipped
        {"name": "p2_passphrase_exit_dialog", "keys": entry12 + plan_mnemonic(twelve) + ["DOWN", "PRESS", "UP", "PRESS", "DOWN", "PRESS"]},
        # a passphrase typed, then the review of it
        {"name": "p2_passphrase_review", "keys": entry12 + plan_mnemonic(twelve) + ["DOWN", "PRESS", "RIGHT", "PRESS", "KEY3"]},
        # the seed's menu: the backup of the seed, the warning before its words
        {"name": "p2_seed_backup_menu", "keys": entry12 + plan_mnemonic(twelve) + ["PRESS", "DOWN", "DOWN", "DOWN", "PRESS", "LEFT", "PRESS"]},
    ]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    bootstrap(args.upstream)
    os.makedirs(args.out, exist_ok=True)
    for name, stories_ in stories().items():
        path = os.path.join(args.out, f"{name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"description": f"SeedSigner reference stories, priority {name[1:]}", "stories": stories_}, f, indent=1)
            f.write("\n")
        print(f"{path}: {len(stories_)} stories, {sum(len(s['keys']) for s in stories_)} keys")
    return 0


if __name__ == "__main__":
    sys.exit(main())
