#!/usr/bin/env python3
"""The stories of the Krux frontend, composed deterministically (`spec/krux/stories/*.json`).

A story is a list of inputs on the upstream Krux: the buttons a person presses on the Amigo
(BUTTON_A/B/C, LONG_A/B/C), a tap, or a frame of the camera. Both executors replay it: the
reference executor (`tools/krux/ref.py`) on the actual firmware, the frontend's story
runner (`rust/board/device/tests/krux_stories.rs`) on the session. The stories are made
here, on the upstream's rules (`tools/krux/plan.py`: the keypad, its cursor and its
autocomplete), so that a story is what a person would press, never a key sequence of this
frontend. Every story starts from a device whose state is explicit: `acknowledged` says
whether the disclaimer was acknowledged before, `settings` the settings of the upstream
(a story with none starts with the defaults, nothing of an earlier story reaching it).

The mnemonics are public test vectors: the twelve words of `abandon ... about` (the
entropy of all zeros), and the list of its first twelve words in alphabetical order, whose
checksum does not verify. The passphrase is a dummy (`hunter2`), whitelisted for the secret
scanners of the repository.

Run with the Python of the pinned checkout's environment (it has `embit`, the word list
the upstream searches):

    <krux>/.venv/bin/python tools/krux/gen_stories.py

Random walks (`p2_walks.json`) come from a seeded generator: thirty sequences of buttons
from the acknowledged device, reproducible from the seed written in the file.

The steps are written in the notation of `tools/krux/steps.py` (`A`, `B`, `C` the buttons,
`LA` a press held, `A4` four presses, `T<n>` a touch on a cell, `Q(payload)` a frame), which
both executors expand.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import autocomplete, plan_word  # noqa: E402
from steps import compose  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "spec", "krux", "stories")

UPSTREAM = "selfcustody/krux v26.11.0 (659df8d38f2a1f92ca1f96180a818659a2e90240)"
DEVICE = "maixpy_amigo"
# The inputs a story may hold, said in its file. The walks are buttons alone; a journey adds a
# touch on a cell of the panel and a frame of the camera.
STEPS = (
    "BUTTON_A/B/C are the three buttons (ENTER, PAGE, PAGE_PREV); LONG_A/B/C a press held for a "
    "second (SWIPE_LEFT, FAST_FORWARD, FAST_BACKWARD); the first press on the Amigo only wakes the "
    "buttons, as the upstream's sequence executor knows"
)
STEPS_JOURNEYS = (
    "BUTTON_A/B/C are the three buttons (ENTER, PAGE, PAGE_PREV); LONG_A/B/C a press held for a "
    "second (SWIPE_LEFT, FAST_FORWARD, FAST_BACKWARD); the first press on the Amigo only wakes the "
    "buttons, as the upstream's sequence executor knows; the steps are written as A, B, C and LA, a "
    "run counted (A4, {A4 C}11); T<n> a touch on a cell of the panel, as the upstream's touch takes "
    "an index (a row of a menu, No then Yes on a prompt, two words a row then Esc and Go on the "
    "editor); Q(payload) a frame of the camera, shown while a scan is open (tools/krux/steps.py)"
)

# public test vectors
TEST_12 = ["abandon"] * 11 + ["about"]
TEST_24 = ["abandon"] * 23 + ["art"]
# the same with "about" twelfth: the checksum fails (verified with embit)
INVALID_24 = TEST_12 + ["abandon"] * 11 + ["art"]
ALPHABET_12 = [
    "abandon", "ability", "able", "about", "above", "absent",
    "absorb", "abstract", "absurd", "abuse", "access", "accident",
]
DUMMY_PASSPHRASE = "hunter2"

# the keysets of the passphrase keypad (pages/__init__.py:67-70) and the layout of 30 keys
KEYSETS = [
    "abcdefghijklmnopqrstuvwxyz",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "1234567890 !#$%()&*'",
    '<>.,"[]:;/{}^~|-+=_\\?@`',
]
MAX_INDEX = 30
MORE, DEL, ESC, GO = 26, 27, 28, 29


def K(name, n=1):
    return [{"k": name} for _ in range(n)]


def A(n=1):
    return K("BUTTON_A", n)


def B(n=1):
    return K("BUTTON_B", n)


def C(n=1):
    return K("BUTTON_C", n)


def QR(payload):
    """A frame of the camera: the QR of `payload`, shown while a scan is open."""
    return [{"qr": payload}]


def TAP(row):
    """A touch on the `row`-th cell of the panel, as the upstream's touch takes it (`touch.py`:
    a row of its regions times a column): the row of a menu, No (0) then Yes (1) on a prompt,
    and on the editor two words a row, then Esc (24) and Go (25)."""
    return [{"tap": row}]


class FreePad:
    """The cursor of a keypad with every key possible (`Keypad._next_key`, `_previous_key`),
    over `nkeys` letters with the fixed keys at the bottom right."""

    def __init__(self, nkeys):
        self.n = nkeys
        self.empty = MAX_INDEX - (nkeys + 4)
        self.cur = 0

    def next(self):
        self.cur = (self.cur + 1) % MAX_INDEX
        if self.cur == self.n:
            self.cur += self.empty

    def prev(self):
        if self.cur == self.n + self.empty:
            self.cur = self.n - 1
        else:
            self.cur = (self.cur - 1) % MAX_INDEX

    def _distance(self, target, forward):
        p = FreePad.__new__(FreePad)
        p.__dict__.update(self.__dict__)
        steps = 0
        while p.cur != target and steps <= 64:
            p.next() if forward else p.prev()
            steps += 1
        return steps

    def go(self, target):
        """The shortest way to `target`, as presses."""
        steps = []
        while self.cur != target:
            if self._distance(target, True) <= self._distance(target, False):
                self.next()
                steps.append({"k": "BUTTON_B"})
            else:
                self.prev()
                steps.append({"k": "BUTTON_C"})
        return steps


def type_word(word):
    """The presses that type a word of the list on the word keypad (`plan_word`): up to the
    autocomplete where a prefix of the word is alone in the list, the whole word and Go
    otherwise (`plan_word` says which); then the Yes of the confirmation."""
    presses, done = plan_word(word)
    return [{"k": p} for p in presses] + ([] if done else B(GO - "abcdefghijklmnopqrstuvwxyz".index(word[-1])) + A()) + A()


def type_passphrase(text):
    """The presses that type `text` on the passphrase keypad: the keysets changed by the
    More key, then Go."""
    steps = []
    pad = FreePad(26)
    keyset = 0
    for ch in text:
        ks = next(i for i, k in enumerate(KEYSETS) if ch in k)
        while keyset != ks:
            steps += pad.go(MORE) + A()
            keyset = (keyset + 1) % len(KEYSETS)
            pad = FreePad(len(KEYSETS[keyset]))
        steps += pad.go(KEYSETS[ks].index(ch)) + A()
    steps += pad.go(GO) + A()
    return steps


def to_words():
    """From the start to the first word: wake, Load Mnemonic, Words, Proceed."""
    return A() + A() + B() + A() + A()


def type_mnemonic(words):
    steps = []
    for word in words:
        steps += type_word(word)
    return steps


def valid_words_to_wallet():
    """The test mnemonic typed, Done, the editor with its Go, the wallet's information."""
    return to_words() + type_mnemonic(TEST_12) + A() + A()


def home():
    """The test mnemonic typed and "Load Wallet": "Loading…" is over and the Home menu is up."""
    return valid_words_to_wallet() + A()


def settings(acknowledged=True):
    """From the start to the Settings menu."""
    return A() + B(2) + A() if acknowledged else A() + A() + B(2) + A()


def login(acknowledged=True):
    return A() if acknowledged else A() + A()


# --------------------------------------------------------------------------- the journeys


def journeys():
    out = []

    out.append(("p0", "p0_login_menu_round", True, login() + B(5)))
    out.append(("p0", "p0_disclaimer_shutdown", False, A() + A() + B(2) + A()))
    out.append(("p0", "p0_load_mnemonic_menu", True, login() + A() + B(3) + C(4)))
    out.append(("p0", "p0_other_formats", True, login() + A() + B(3) + A()))
    out.append(("p0", "p0_from_storage", True, login() + A() + B(2) + A()))
    out.append(("p0", "p0_new_mnemonic_menu", True, login() + B() + A()))
    out.append(("p0", "p0_tools", True, login() + B(3) + A()))
    out.append(("p0", "p0_about", True, login() + B(4) + A()))
    # Settings: Default Wallet, its categories, Back, and the messages about the SD card
    out.append(("p0", "p0_settings_round", True, settings() + B(8)))
    out.append(("p0", "p0_settings_default_wallet", True, settings() + A() + B(2) + A() + B() + A() + C(2) + A()))
    out.append(("p0", "p0_settings_back", True, settings() + C() + A() + A() + A() + A()))
    out.append(("p0", "p0_settings_factory", True, settings() + B(7) + A() + B() + A() + A()))
    # Words: Proceed answered No, and the Esc of the keypad asked and answered
    out.append(("p1", "p1_words_proceed_no", True, to_words()[:-1] + B() + A() + C(4) + A()))
    out.append(("p1", "p1_words_esc", True, to_words() + C(2) + A() + B() + A() + C() + A() + B(2) + A() + A() + C(4) + A()))
    # the twelve alphabetical words do not verify: Go does nothing, a word is typed again
    out.append(("p1", "p1_words_invalid_edit", True, to_words() + type_mnemonic(ALPHABET_12) + A() + A() + B() + A() + type_word("behind")[:-1] + B(2) + A() + A() + A() + A()))
    # the test mnemonic verifies: the editor shows the fingerprint, Go, the wallet's information
    out.append(("p1", "p1_words_valid_wallet_info", True, valid_words_to_wallet() + B(3)))
    out.append(("p1", "p1_words_valid_load_wallet", True, valid_words_to_wallet() + A() + B(3) + C(3)))
    # Esc of the editor, "Are you sure?" answered No then Yes, and the back of the menu
    out.append(("p1", "p1_editor_esc", True, valid_words_to_wallet()[:-1] + C() + A() + B() + A() + A() + A() + C(4) + A()))
    # the back of the wallet's information, "Are you sure?" answered No, then the wallet loaded
    out.append(("p1", "p1_wallet_info_back", True, valid_words_to_wallet() + C() + A() + B() + A() + A() + B(2)))
    # the passphrase typed on the keypad, reviewed, and the wallet loaded with it
    out.append(("p1", "p1_passphrase_typed", True, valid_words_to_wallet() + B() + A() + A() + type_passphrase(DUMMY_PASSPHRASE) + A() + A()))
    out.append(("p1", "p1_passphrase_menu_back", True, valid_words_to_wallet() + B() + A() + B() + C() + A() + C(2) + A() + A() + C() + A()))
    # twenty-four words (abandon ... art, the entropy of all zeros in 32 bytes): Done? answered
    # No at twelve, the editor with two columns and the fingerprint, Go, the wallet's information
    out.append(("p1", "p1_words_24", True, to_words() + type_mnemonic(TEST_24[:12]) + B() + A() + type_mnemonic(TEST_24[12:]) + A() + B(3)))
    # the same words with "about" twelfth: the checksum fails, the editor shows no fingerprint
    # and Go does nothing, as the upstream's does
    out.append(("p1", "p1_words_24_invalid", True, to_words() + type_mnemonic(INVALID_24[:12]) + B() + A() + type_mnemonic(INVALID_24[12:]) + A() + B(3)))
    # the touch: the rows of the menus, tapped one after the other, and the ways back
    # (after a touch the first press of a button only wakes the buttons, as on the device; a
    # prompt lists No then Yes on the Amigo)
    out.append(("p0_tap", "p0_tap_menus", True, TAP(0) + TAP(4) + TAP(1) + TAP(4) + TAP(3) + TAP(5) + TAP(4) + A() + A() + TAP(2) + TAP(0) + TAP(3) + TAP(7) + TAP(0) + TAP(8) + A() + A() + A() + A()))
    # the touch on the editor's Go (cell 25 of the panel: the cells are two words a row, then
    # Esc 24 and Go 25, whatever the length of the mnemonic), then on the wallet's rows; and
    # on its Esc, answered No then Yes (the words typed end at the editor)
    out.append(("p1_tap", "p1_tap_wallet", True, valid_words_to_wallet()[:-1] + TAP(25) + TAP(0) + TAP(1) + TAP(0) + TAP(1) + TAP(4) + TAP(2) + TAP(5) + C(4) + A()))
    out.append(("p1_tap", "p1_tap_editor_esc", True, valid_words_to_wallet()[:-1] + TAP(24) + TAP(0) + TAP(24) + TAP(1) + A() + A() + A() + C(4) + A()))
    # the camera: the test mnemonic as a plain QR, twelve words and twenty-four, read by the
    # upstream's own camera (the way its `--sequence` shows one), the editor, Go, the wallet
    out.append(("p1_camera", "p1_qr_plain_12", True, login() + A() + A() + QR(" ".join(TEST_12)) + A() + A() + B() + A() + C(2)))
    out.append(("p1_camera", "p1_qr_plain_24", True, login() + A() + A() + QR(" ".join(TEST_24)) + A() + A() + C()))
    # the wallet loaded: the Home menu round, and the menus under it
    out.append(("p1", "p1_home_round", True, home() + B(5) + C(5) + B(2) + A() + B(5) + C(5) + C() + A() + B(3) + A() + C() + A()))
    # the account key as text and as QR, in both versions, and the way back (`PubkeyView.public_key`)
    out.append(("p1", "p1_xpub_text_qr", True, home() + B() + A() + A() + B() + A() + B() + A() + A() + A() + B(2) + A() + B() + A() + B(3) + A() + A() + A()))
    # the addresses of both branches, a page of each, one address as QR (`Addresses.list_address_type`)
    out.append(("p1", "p1_addresses", True, home() + B(3) + A() + B() + A() + A() + B(2) + A() + A() + A() + B(9) + A() + B() + A() + B() + A() + A() + A() + C(9) + A() + C() + A() + C() + A()))
    # the mnemonic as a plain QR (`MnemonicsView.mnemonic`, `qr_code_backup`)
    out.append(("p1", "p1_backup_qr", True, home() + A() + A() + A() + A() + A() + B(2) + A() + C() + A()))
    # a passphrase typed for the loaded wallet (`Home.passphrase` asks, then
    # `PassphraseEditor`): the wallet is made anew with it, and the status bar says its
    # fingerprint
    out.append(("p1", "p1_wallet_passphrase", True, home() + B(2) + A() + B() + A() + A() + A() + type_passphrase(DUMMY_PASSPHRASE) + A() + A() + C() + A()))
    return out


def walks(seed=0x4B525558, count=30, length=60, prefix="p2_walk_"):
    """Deterministic random walks of the buttons from the acknowledged device: a linear
    congruential generator over the six buttons, thirty sequences of sixty presses. Long
    presses are rarer (one in eight): the upstream takes them as swipes. The seed is in
    every walk's record; a corpus is one seed, so that both sides walk the same."""
    state = seed
    stories = []
    for i in range(count):
        state = (state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        steps = []
        for _ in range(length):
            state = (state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
            button = ("BUTTON_A", "BUTTON_B", "BUTTON_C")[state % 3]
            if (state >> 40) % 8 == 0:
                button = "LONG_" + button[7:]
            steps.append({"k": button})
        stories.append({"name": f"{prefix}{i:02d}", "acknowledged": True, "seed": f"{seed:#x}", "steps": steps})
    return stories


def written(stories):
    """The stories as their file keeps them: the steps in the notation of `tools/krux/steps.py`."""
    return [dict(story, steps=compose(story["steps"])) for story in stories]


def main():
    files = {}
    for tier, name, acknowledged, steps in journeys():
        files.setdefault(tier, []).append({"name": name, "acknowledged": acknowledged, "steps": steps})
    for tier, stories in files.items():
        path = os.path.join(ROOT, f"{tier}.json")
        out = {"upstream": UPSTREAM, "device": DEVICE, "steps": STEPS_JOURNEYS, "stories": written(stories)}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)
            f.write("\n")
        print(tier, len(stories), "stories", sum(len(s["steps"]) for s in stories), "steps")
    # three corpora of walks, a seed each: the first since the SeedSigner campaign's, the
    # others (0x52414E44, 0x44495633) widen the paths the walks meet
    for tier, seed in (("p2_walks", 0x4B525558), ("p2_walks_b", 0x52414E44), ("p2_walks_c", 0x44495633)):
        path = os.path.join(ROOT, tier + ".json")
        prefix = "p2_walk_" if tier == "p2_walks" else tier + "_"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"upstream": UPSTREAM, "device": DEVICE, "steps": STEPS, "stories": written(walks(seed, prefix=prefix))}, f, indent=1)
            f.write("\n")
        print(tier, 30, "stories", 30 * 60, "steps")


if __name__ == "__main__":
    main()
