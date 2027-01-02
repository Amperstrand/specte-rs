#!/usr/bin/env python3
"""The reference executor of the Krux frontend: the actual upstream application
(selfcustody/krux, the pinned checkout) run headlessly, deterministically, one input event
at a time, and recorded as the Rust half records it (`rust/board/device/tests/krux_stories.rs`).

What the upstream's own simulator does (`simulator/simulator.py`) is kept: the real
`src/boot.py` under the mocks of `kruxsim` — the board of the Amigo, the LCD, the buttons,
the touch — on a virtual display. What is replaced is everything that makes the simulator's
run not repeatable:

- the input: `Input.wait_for_button` and `wait_for_fastnav_button` take the events of the
  story one at a time, in order, instead of the keyboard and the mouse, with the rule of the
  upstream for the first press on a device with a touch (`ACTIVATING_BUTTONS`); a tap
  sets the touch's index as the touch driver would; the steps are written in the notation
  of `tools/krux/steps.py` (`A`, `B`, `C`, `A4`, `{A4 C}11`, `T<n>`, `Q(payload)`), which
  this executor and the Rust one expand alike;
- the clock: `time.ticks_ms` is a counter the `sleep_ms` of the app moves, so that a
  debounce or a wait of `wait_duration` ends where the upstream's would, without sleeping;
- the storage: the SD card and the flash are made empty and new before the story, with the
  disclaimer acknowledged or not as the story says, so that no setting, no stored mnemonic
  and no acknowledgment of an earlier story reaches the next one (the contamination the
  SeedSigner campaign found in the upstream's settings). One story a process: the settings
  of the upstream live in singletons.

The record: at every input the upstream asks for, the calls its display made since the
input before (`draw_string`, `fill_rectangle`, `outline`, `draw_qr_code`...) are the
screen, as the Rust frontend's layout writes its own (`specte_krux::layout::draws`). The
letters of a passphrase typed on the keypad are not kept: the record counts them.

Usage (the paths are the pinned checkout and its virtual environment):

    <krux>/.venv/bin/python tools/krux/ref.py --krux <checkout> --story <file> \\
        --name <story> --out <dir>

`--krux` is the checkout of selfcustody/krux at `v26.11.0` (`659df8d`), its submodules
initialised; `DISPLAY` must be a virtual display (Xvfb): the simulator measures its fonts
through pygame.
"""

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from steps import expand  # noqa: E402

# The buttons of the upstream as its sequences name them (simulator/kruxsim/sequence.py).
SHORT = {"BUTTON_A": 0, "BUTTON_B": 1, "BUTTON_C": 2}
# a press held for a second (`Input._map_long_press`, input.py:302-307): ENTER is a swipe
# to the left, PAGE a fast forward, PAGE_PREV a fast backward
LONG = {"LONG_A": 5, "LONG_B": 8, "LONG_C": 9}
BUTTON_TOUCH = 3
ACTIVATING_BUTTONS = 999


# the hash of the data of the QR code being drawn
QR = {"d": None}


def fnv(code_bin):
    """FNV-1a over the bytes a QR code encodes."""
    h = 0xCBF29CE484222325
    for b in code_bin:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


class Record:
    """The calls the display made since the last input, as a screen."""

    def __init__(self):
        self.calls = []
        self.masked = 0

    def text(self, x, y, s, color):
        if self.masked and isinstance(s, str) and len(s) == self.masked:
            s = "*" * len(s)
        self.calls.append({"op": "text", "x": x, "y": y, "text": s, "color": color})

    def fill(self, x, y, w, h, color):
        self.calls.append({"op": "fill", "x": x, "y": y, "w": w, "h": h, "color": color})

    def outline(self, x, y, w, h, color):
        self.calls.append({"op": "outline", "x": x, "y": y, "w": w, "h": h, "color": color})

    def line(self, op, x0, y0, x1, y1, color):
        self.calls.append({"op": op, "x": x0, "y": y0, "w": x1, "h": y1, "color": color})

    def qr(self, x, y, n, data=None):
        # the data as an FNV-1a hash, what both sides encode; the module count is the
        # encoder's
        self.calls.append({"op": "qr", "x": x, "y": y, "n": n, "d": data})

    def clear(self):
        self.calls = []

    def screen(self):
        return list(self.calls)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--krux", required=True)
    parser.add_argument("--story", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--screenshots", default=None, help="a directory for the frames of a virtual display")
    args = parser.parse_args()
    # the paths are read before the chdir the simulator does
    args.story = os.path.abspath(args.story)
    args.out = os.path.abspath(args.out)

    krux = os.path.abspath(args.krux)
    os.chdir(os.path.join(krux, "simulator"))
    sys.path.insert(0, os.getcwd())
    sys.path.insert(0, os.path.join(krux, "src"))

    import pygame as pg

    pg.init()
    pg.freetype.init()
    from kruxsim import devices
    from kruxsim.mocks import board

    device = "maixpy_amigo"
    board.register_device(device)
    # the QR encoder of the frames the stories pass is the real package `qrcode`, imported
    # whole here and kept under another name: the simulator's mock installs itself in
    # `sys.modules` under the name `qrcode` only where nothing is there (its line 61), so the
    # real package steps out of `sys.modules` once it is loaded, and stays in hand
    for name in ("qrcode.main", "qrcode.base", "qrcode.util", "qrcode.constants", "qrcode.image", "qrcode.image.pil"):
        importlib.import_module(name)
    real_qrcode = sys.modules.pop("qrcode")

    # the mocks, in the order the upstream's simulator imports them (simulator.py)
    # the paths of the card and the flash are mapped to the folders of the simulator, as
    # the simulator does with --sd; the card itself is not emulated: the device of this
    # frontend has none (`SDHandler` fails, as without the mock of the card)
    from kruxsim.mocks import uopen, uos  # noqa: F401

    from kruxsim.mocks import (  # noqa: F401  (the app imports these by their MaixPy names)
        uos_functions,
        ujson,
        urandom,
        usys,
        utime,
        fpioa_manager,
        Maix,
        flash,
        lcd,
        machine,
        image,
        pmu,
        deflate,
        secp256k1,
        qrcode,
        sensor,
        shannon,
        ft6x36,
        gt911,
        cst816,
        buttons,
        rotary,
        uhashlib_hw,
        baseconv,
    )
    screen = pg.display.set_mode(devices.WINDOW_SIZES[device], pg.SCALED, 32)

    stories = json.load(open(args.story, encoding="utf-8"))["stories"]
    story = next(s for s in stories if s["name"] == args.name)
    # the steps as the device takes them, from the notation of the file (`tools/krux/steps.py`),
    # which the Rust story runner expands the same way
    story = dict(story, steps=expand(story["steps"]))

    # the clock: a counter the sleeps move
    clock = [0]
    time.ticks_ms = lambda: clock[0]
    time.sleep_ms = lambda ms: clock.__setitem__(0, clock[0] + ms)

    # the storage: empty and new, the disclaimer acknowledged as the story says
    for path in ("sd", "flash"):
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path, exist_ok=True)
    version = re.search(
        r'^VERSION = "(.*)"$',
        open(os.path.join(krux, "src/krux/metadata.py"), encoding="utf-8").read(),
        re.M,
    ).group(1)
    with open("flash/disclaimer", "w", encoding="utf-8") as f:
        f.write(version if story.get("acknowledged", True) else "")
    with open("sd/settings.json", "w", encoding="utf-8") as f:
        json.dump({"settings": story.get("settings", {"i18n": {"locale": "en-US"}})}, f)

    # The power manager of the simulator claims a battery the Amigo does not have
    # (`pmu` mock: a voltage above zero): with one, the Login menu lists "Shutdown" and
    # the status bar is drawn with no wallet loaded. The executor says the device has
    # none, as the Amigo has none.
    from krux import power

    power.power_manager.has_battery = lambda: False

    # the record: the display's calls. The app draws through the `lcd` the mock installs in
    # `sys.modules` (a MagicMock bound to the mock's functions): the wrappers go there.
    record = Record()
    the_lcd = sys.modules["lcd"]
    original = {name: getattr(the_lcd, name) for name in ("draw_string", "fill_rectangle", "draw_outline", "draw_qr_code_binary", "clear", "draw_line")}

    def draw_string(x, y, s, color, bgcolor=0):
        record.text(x, y, s, color)
        return original["draw_string"](x, y, s, color, bgcolor)

    def fill_rectangle(x, y, w, h, color, radius=0):
        if 0 < w <= 4000 and 0 < h <= 1000:
            record.fill(x, y, w, h, color)
        return original["fill_rectangle"](x, y, w, h, color, radius)

    def draw_outline(x, y, w, h, color=0xFFFF):
        if 0 < w <= 4000 and 0 < h <= 1000:
            record.outline(x, y, w, h, color)
        return original["draw_outline"](x, y, w, h, color)

    def draw_qr_code_binary(offset_x, offset_y, code_bin, max_width, dark_color, light_color, background=0):
        # the signature of the mock (simulator/kruxsim/mocks/lcd.py), as the display calls it
        n = int((len(code_bin) * 8) ** 0.5)
        record.qr(offset_x, offset_y, n, QR["d"])
        return original["draw_qr_code_binary"](offset_x, offset_y, code_bin, max_width, dark_color, light_color, background)

    def clear(color):
        # a clear erases the panel: what stands is what was drawn since
        record.clear()
        return original["clear"](color)

    def line(name):
        def run(x0, y0, x1, y1, color):
            record.line(name, x0, y0, x1, y1, color)
            return original[name](x0, y0, x1, y1, color)

        return run

    the_lcd.draw_string = draw_string
    the_lcd.fill_rectangle = fill_rectangle
    the_lcd.draw_outline = draw_outline
    the_lcd.draw_qr_code_binary = draw_qr_code_binary
    the_lcd.clear = clear
    the_lcd.draw_line = line("draw_line")

    # the data a QR code encodes: every code comes through `qrcode.encode` (`to_qr_codes`
    # for `Page.display_qr_codes`, `SeedQRView.__init__` for the code of a key, of an
    # address or of a SeedQR); the record keeps its hash, as the frontend keeps the hash
    # of what it encodes. The module count is each encoder's. The hash stays until the
    # next encoding: a code drawn again without a new encoding is the same code.
    qrcode_lib = sys.modules["qrcode"]
    encode = qrcode_lib.encode

    def encode_of(data, *args, **kwargs):
        QR["d"] = fnv(data if isinstance(data, (bytes, bytearray)) else str(data).encode())
        return encode(data, *args, **kwargs)

    qrcode_lib.encode = encode_of

    # the card: the device of this frontend has none in its slot, as the Amigo this build
    # is for. The simulator mounts its `sd` folder as a card, and the upstream would enable
    # what it saves to one; the handler fails as it does without a card, after the settings
    # were read at their import.
    # (by `importlib`, so that the name of the checkout stays the path it is)
    importlib.import_module("krux.krux_settings")
    from krux.sd_card import SDHandler

    def no_card(self):
        raise OSError("no card in the slot")

    SDHandler.__enter__ = no_card

    # the camera: the simulator's own way of feeding a frame (`SequenceExecutor`, by which its
    # `--sequence` runs show a QR: `kruxsim/sequence.py`), with no frame until a story passes
    # one; the mock of the sensor then never opens a webcam and never fails on an empty image
    from kruxsim.mocks import sensor

    class Camera:
        camera_image = None

    # only a story that passes a frame gets a camera: any other keeps the simulator's own
    # behaviour without one (its mock fails on an empty image, and the upstream's "Error:"
    # screen is what the story records), as the walks that open a scan do
    if any("qr" in step for step in story["steps"]):
        sensor.sequence_executor = Camera()
    scanning = [False]
    # the application takes a frame through the mock the simulator installs in `sys.modules`
    # (the module's own functions are bound there at its import): a snapshot is a scan open
    the_sensor = sys.modules["sensor"]
    snapshot = the_sensor.snapshot

    snaps = [0]

    def snapshotting(*args, **kwargs):
        scanning[0] = True
        img = snapshot(*args, **kwargs)
        if os.environ.get("KRUX_REF_DEBUG") and snaps[0] < 5:
            snaps[0] += 1
            print("snapshot", snaps[0], "codes", img.find_qrcodes(), file=sys.stderr, flush=True)
        return img

    the_sensor.snapshot = snapshotting

    # a button pressed while a scan is open goes through the same way (`SequenceExecutor.key`
    # by the mock of the buttons): the capture loop reads its buttons from the hardware
    from kruxsim.mocks import buttons as buttons_mock

    class Presser:
        key = None

    presser = Presser()
    buttons_mock.register_sequence_executor(presser)

    steps = list(story["steps"])
    steps_lock = threading.Lock()
    # whether the application is polling its buttons with no frame given since it last asked
    # for one: only then is a press a step the capture loop can take (after a frame the loop
    # ends and the application asks for the next button itself)
    polling = [False]

    def frame():
        """A step that passes a frame: the QR of its payload is what the camera sees, and the
        application goes on by itself until it asks for the next button (nothing drawn by
        the panel's camera preview is a call of the application's: `render_image` ends in
        the mock's `display`, which the record does not keep). The capture loop reads its
        buttons from the hardware, not through `wait_for_button`: no step can be handed to
        it, so the frame is given from the executor's own thread."""
        with steps_lock:
            if not steps or "qr" not in steps[0]:
                return False
            step = steps.pop(0)
        # what the application drew from the input that opened the scan up to the frame
        # ("Loading Camera…", the title of the capture) belongs to that input's entry
        if live["entry"] is not None:
            live["entry"]["draws"] = record.screen()
        record.clear()
        entry = {"input": step, "draws": []}
        out.append(entry)
        live["entry"] = entry
        import numpy

        code = real_qrcode.make(step["qr"]).convert("RGB")
        code = numpy.array(code)[:, :, ::-1].copy()  # BGR, as the webcam gives it
        Camera.camera_image = code
        polling[0] = False
        if os.environ.get("KRUX_REF_DEBUG"):
            print("frame given", code.shape, file=sys.stderr, flush=True)
        return True

    # the input: the events of the story, one at a time
    from krux import input as krux_input

    out = []
    live = {"entry": None, "touch": None}

    class End(BaseException):
        """The story is over: the app thread unwinds. Not an `Exception`: the upstream's
        menus catch those and draw them as their own error screen."""

    def take(self, block=True, wait_duration=krux_input.QR_ANIM_PERIOD):
        # (the capture loop never asks here: it reads its buttons from the hardware; a frame
        # and, in its loop, nothing else, is the executor's feed thread's)
        # the application asks for a button: the scan, if any, is over, a press that was
        # not heard is not left to be heard later, and a frame may be given at the next scan
        scanning[0] = False
        polling[0] = True
        presser.key = None
        if live["entry"] is not None:
            live["entry"]["draws"] = record.screen()
        record.clear()
        if not steps:
            raise End()
        step = steps.pop(0)
        if "qr" in step:
            # no scan is open: the camera sees nothing (the story is wrong, and the
            # comparison says so)
            entry = {"input": step, "draws": [], "unseen": True}
            out.append(entry)
            live["entry"] = entry
            return ACTIVATING_BUTTONS
        entry = {"input": step, "draws": []}
        out.append(entry)
        live["entry"] = entry
        if "tap" in step:
            self.buttons_active = False
            index = step["tap"]
            if self.touch is not None:
                self.touch.current_index = lambda index=index: index
            return BUTTON_TOUCH
        key = step["k"]
        mapped = SHORT.get(key)
        if not self.buttons_active:
            self.buttons_active = True
            if mapped is not None:
                # the first press of a button after the touch only wakes the buttons
                return ACTIVATING_BUTTONS
        return LONG[key] if mapped is None else mapped

    def wait_for_button(self, block=True, wait_duration=krux_input.QR_ANIM_PERIOD):
        return take(self, block, wait_duration)

    def wait_for_release(self):
        return None

    krux_input.Input.wait_for_button = wait_for_button
    krux_input.Input.wait_for_fastnav_button = wait_for_button
    krux_input.Input.wait_for_release = wait_for_release
    # the passphrase is drawn on the keypad as it is typed: the record counts its letters
    # in its place (`Page._print_keypad_header` draws the buffer under the title)
    from krux.pages import Page
    print_header = Page._print_keypad_header

    def _print_keypad_header(self, title, show_swipe_hint, buffer, buffer_title="", buffer_suffix="", buffer_short_suffix=""):
        # the masking is for the buffer the header draws alone: the letters of the keys are
        # drawn after it, and a letter as long as the buffer is no secret
        before = record.masked
        if title == "Passphrase":
            record.masked = len(buffer)
        try:
            return print_header(self, title, show_swipe_hint, buffer, buffer_title, buffer_suffix, buffer_short_suffix)
        finally:
            record.masked = before

    # the passphrase typed on the keypad is drawn again on its review (`load_passphrase_menu`):
    # from the moment the keypad ends to the end of the review, a string as long as the
    # passphrase is masked in the record
    from krux.pages.wallet_settings import PassphraseEditor

    typed = PassphraseEditor._load_passphrase
    load_menu = PassphraseEditor.load_passphrase_menu

    def _load_passphrase(self):
        data = typed(self)
        if isinstance(data, str):
            record.masked = len(data)
        return data

    def load_passphrase_menu(self, mnemonic):
        try:
            return load_menu(self, mnemonic)
        finally:
            record.masked = 0

    PassphraseEditor._load_passphrase = _load_passphrase
    PassphraseEditor.load_passphrase_menu = load_passphrase_menu

    Page._print_keypad_header = _print_keypad_header

    def run_app():
        try:
            with open(os.path.join(krux, "src/boot.py"), encoding="utf-8") as boot:
                exec(compile(boot.read(), "boot.py", "exec"), {"__name__": "__main__"})
        except End:
            pass
        except BaseException:  # noqa: BLE001
            traceback.print_exc()
        finally:
            live["over"] = True

    live["over"] = False
    stop = threading.Event()

    def pump():
        # the LCD mock posts its drawing to the main thread: the pump runs it
        shots = []
        while not stop.is_set():
            for event in pg.event.get():
                if event.type >= pg.USEREVENT:
                    event.dict["f"]()
            time.sleep(0.002)

    def press():
        """A step that presses a button while a scan is open: the capture loop reads it from
        the hardware, as the upstream's sequence executor gives it."""
        with steps_lock:
            if not steps or "k" not in steps[0]:
                return False
            step = steps.pop(0)
            if live["entry"] is not None:
                live["entry"]["draws"] = record.screen()
            record.clear()
            entry = {"input": step, "draws": []}
            out.append(entry)
            live["entry"] = entry
            polling[0] = False
            presser.key = {"BUTTON_A": pg.K_RETURN, "BUTTON_B": pg.K_DOWN, "BUTTON_C": pg.K_UP}[step["k"]]
            return True

    pressed = [False]

    def feed():
        # while a scan is open, the frame a story passes is what the camera sees, and a
        # button a story presses is what the hardware says
        while not stop.is_set():
            if scanning[0] and polling[0] and steps and not live["over"]:
                if "qr" in steps[0]:
                    frame()
                elif steps[0].get("k") in ("BUTTON_A", "BUTTON_B", "BUTTON_C"):
                    press()
                    pressed[0] = True
            if pressed[0] and presser.key is None:
                # the mock clears the key when the application took the press: the loop goes
                # on polling, and the next press may come
                pressed[0] = False
                polling[0] = True
            time.sleep(0.002)

    thread = threading.Thread(target=run_app, daemon=True)
    pump_thread = threading.Thread(target=pump, daemon=True)
    feed_thread = threading.Thread(target=feed, daemon=True)
    pump_thread.start()
    feed_thread.start()
    thread.start()
    # a scan no story passes a frame to never ends: the recording is what was drawn until
    # then, and says it did not end
    thread.join(timeout=60)
    stop.set()
    pg.quit()
    # the screen the story ended on: what was drawn after the last input
    if out and not out[-1]["draws"]:
        out[-1]["draws"] = record.screen()

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, story["name"] + ".json"), "w", encoding="utf-8") as f:
        # the revision the checkout is at, read from its git: the pin, with every recording
        def git(*flags):
            return subprocess.run(["git", "-C", krux, *flags], capture_output=True, text=True).stdout.strip()

        revision = git("describe", "--tags", "--exact-match") + " " + git("rev-parse", "HEAD")
        json.dump({"story": story["name"], "device": device, "upstream": revision, "steps": out}, f, indent=1)
    print("recorded", story["name"], len(out), "steps, ended:", live["over"])


if __name__ == "__main__":
    main()
