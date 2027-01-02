#!/usr/bin/env python3
"""Plans the presses that type a word on the upstream's keypad: the keys a person presses
on the Krux Amigo to type `word` at the prompt "Word n", as the upstream's own `Keypad`
(src/krux/pages/keypads.py) and `Page.capture_from_keypad` (src/krux/pages/__init__.py)
take them, over the BIP-39 list its `MnemonicEditor` searches. The plan is made here on the
upstream's rules so that a story is what a person presses, and both executors replay it.

The sequence of the twelve words of the stories is the test mnemonic of the tree
(`abandon ... about`), never a real one.

Usage: python3 tools/krux/plan.py word [word ...]   (prints the presses, one a line)
"""

import sys

from embit.wordlists.bip39 import WORDLIST

LETTERS = "abcdefghijklmnopqrstuvwxyz"
FIXED = 3
DEL, ESC, GO = 27, 28, 29
MAX_INDEX = 30  # 5 by 6 over 29 keys, one dummy (keypads.KeypadLayout)


def possible_letters(prefix):
    """The letters a word of the list takes after `prefix` (`MnemonicEditor.possible_letters`):
    the membership is what the keypad reads, the order does not matter."""
    if not prefix:
        return sorted(set(w[0] for w in WORDLIST))
    return sorted(set(w[len(prefix)] for w in WORDLIST if w.startswith(prefix) and len(w) > len(prefix)))


def autocomplete(prefix):
    if not prefix:
        return None
    matching = [w for w in WORDLIST if w.startswith(prefix)]
    return matching[0] if len(matching) == 1 else None


class Pad:
    """The cursor of the keypad, as `Keypad` moves it."""

    def __init__(self):
        self.cur = 0
        self.forward = True
        self.possible = list(LETTERS)

    def key_possible(self, index):
        if index < len(LETTERS):
            return LETTERS[index] in self.possible
        return True  # the fixed keys, and the dummy key is never landed on

    def next_key(self):
        self.forward = True
        self.cur = (self.cur + 1) % MAX_INDEX
        if self.cur == len(LETTERS):
            self.cur += 1  # the dummy key

    def previous_key(self):
        self.forward = False
        if self.cur == len(LETTERS) + 1:
            self.cur = len(LETTERS) - 1
        else:
            self.cur = (self.cur - 1) % MAX_INDEX

    def get_valid_index(self):
        while self.cur < len(LETTERS) and not self.key_possible(self.cur):
            if self.forward:
                self.cur = (self.cur + 1) % MAX_INDEX
                if len(LETTERS) <= self.cur < len(LETTERS) + 1:
                    self.cur += 1
            elif self.cur:
                self.cur -= 1
            else:
                self.cur = MAX_INDEX - 1
        return self.cur


def plan_word(word):
    """The presses that type `word` on the keypad, from the cursor's start, and whether the
    word completed itself: True where a prefix of the word is alone in the list and the
    autocomplete typed the rest (the capture ends by itself), False where every letter
    was typed and the word is still a prefix of another ("art" of "artist"): Go then ends
    the capture."""
    presses = []
    pad = Pad()
    buffer = ""
    for letter in word:
        target = LETTERS.index(letter)
        # the shortest way from the cursor to the letter, page by page or back
        def distance(sign):
            p = Pad.__new__(Pad)
            p.__dict__.update(pad.__dict__)
            steps = 0
            while p.cur != target:
                p.next_key() if sign > 0 else p.previous_key()
                p.get_valid_index()
                steps += 1
                if steps > 64:
                    return 999
            return steps
        forward, backward = distance(1), distance(-1)
        while pad.cur != target:
            if forward <= backward:
                pad.next_key()
                presses.append("BUTTON_B")
            else:
                pad.previous_key()
                presses.append("BUTTON_C")
            pad.get_valid_index()
            forward, backward = distance(1), distance(-1)
        presses.append("BUTTON_A")
        buffer += letter
        auto = autocomplete(buffer)
        if auto is not None:
            return presses, True
        pad.possible = possible_letters(buffer)
        pad.forward = True
        pad.get_valid_index()
    return presses, False


if __name__ == "__main__":
    for word in sys.argv[1:]:
        presses, done = plan_word(word)
        print(word, "->".join(p[-1] for p in presses), "autocompletes" if done else "then Go")
