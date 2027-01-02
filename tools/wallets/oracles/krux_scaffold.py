"""The scaffold under the two executors of the Krux frontend: the story mode of
`tools/krux/ref.py` (the landed reference executor) and the live mode of
`krux_oracle.py` (the oracle on the console protocol). Both run the SAME mocking code, in
the same order: the actual upstream application (`src/boot.py` of the pinned checkout)
under the mocks of its own simulator (`kruxsim`), on a virtual display.

What the scaffold replaces in the simulator's run:

- the display's calls are recorded (`Record`): `draw_string`, `fill_rectangle`, `outline`,
  `draw_qr_code_binary`, `clear`, `draw_line`, as the Rust frontend's layout writes its own;
- the data of every QR code is hashed (`QR`, through `qrcode.encode`);
- the clock: `time.ticks_ms` is a counter the `sleep_ms` of the app moves;
- the storage: the card and the flash are made empty and new before the run, the
  disclaimer acknowledged or not, the settings written as the options say — in a directory
  of the run's own (`Scaffold.private_storage`), never in the checkout;
- the power manager says the device has no battery (the Amigo has none);
- the card: `SDHandler.__enter__` fails, as without a card in the slot;
- the letters of a passphrase typed on a keypad are counted, never kept;
- the input: `Input.wait_for_button`, `wait_for_fastnav_button` and `wait_for_release`
  take what the caller's `take(self, block, wait_duration)` returns (the story mode: the
  next event of the story; the live mode: the next command of the console).

The story mode lives here too (`story_main`): it was `main()` of `tools/krux/ref.py`, moved
as it was, so that its recordings stay byte-identical.
"""

import atexit
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback

# The buttons of the upstream as its sequences name them (simulator/kruxsim/sequence.py).
SHORT = {"BUTTON_A": 0, "BUTTON_B": 1, "BUTTON_C": 2}
# a press held for a second (`Input._map_long_press`, input.py:301-307): ENTER is a swipe
# to the left, PAGE a fast forward, PAGE_PREV a fast backward
LONG = {"LONG_A": 5, "LONG_B": 8, "LONG_C": 9}
BUTTON_TOUCH = 3
ACTIVATING_BUTTONS = 999
# names the directory of the storage of a run, kept after it (default: a new directory a
# process removes at its end)
STORAGE_ENV = "SPECTE_KRUX_STORAGE"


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
        # the live oracle alone: the strings a keypad header draws for the buffer it was
        # given (the buffer alone, or with the suffix the header adds), each with the
        # number of its first letters that are the buffer
        self.secrets = None
        # the live oracle alone: (y, text) of every text drawn since the panel was last
        # erased: what stands above a menu that redraws its own area only
        self.standing = []

    def text(self, x, y, s, color):
        if isinstance(s, str) and self.secrets:
            # the first letters are the buffer: masked; a suffix is no secret
            masked = self.secrets.get(s)
            if masked:
                s = "*" * masked + s[masked:]
        if self.masked and isinstance(s, str) and len(s) == self.masked:
            s = "*" * len(s)
        self.calls.append({"op": "text", "x": x, "y": y, "text": s, "color": color})
        self.standing.append((y, s))

    def erase(self):
        """The panel was erased (`lcd.clear`): nothing stands any more."""
        self.standing = []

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


class End(BaseException):
    """The run is over: the app thread unwinds. Not an `Exception`: the upstream's menus
    catch those and draw them as their own error screen."""


class Scaffold:
    """The upstream under the mocks, ready for a story or a console."""

    def __init__(self, krux):
        # the path is read before the chdir the simulator does
        self.krux = os.path.abspath(krux)
        self.device = "maixpy_amigo"
        self.record = None
        self.version = None
        self.pg = None
        self.base = None    # the directory the storage of this run is in (`private_storage`)

    # ----------------------------------------------------------------- the mocks
    def private_storage(self):
        """The storage of THIS run alone, and the working directory the mocks resolve it
        from. The simulator's mocks map `/sd/...` and `/flash/...` to the folders `sd` and
        `flash` OF THE WORKING DIRECTORY, and `kruxsim` reads two more things by a path
        relative to it (`devices.py`: `assets/`, `../firmware/font/`). So the working
        directory is `<base>/simulator/` of a directory this process owns, with `assets` and
        `<base>/firmware` as links to the checkout's: the card and the flash are this run's
        own, the checkout is written nowhere.

        Until 2027-01-02 the working directory was the checkout's own `simulator/`, and
        every run emptied and rewrote its `sd` and `flash` at its start: with several
        oracles at once (the explorer's workers) each boot overwrote the others' — a device
        that read another's just-emptied `flash/disclaimer` came up on its disclaimer page,
        one that read no `sd/settings.json` came up with the upstream's defaults, and a
        boot that met another's emptying died before its first screen (19 of 3,089 boots in
        the first batch on the HP).

        `<base>` is the directory `SPECTE_KRUX_STORAGE` names (kept after the run, to be
        looked at), else a new one under the system's temporary directory, removed when the
        process ends (`leave`; a process that is killed leaves an empty one behind).
        """
        named = os.environ.get(STORAGE_ENV)
        if named:
            base = os.path.abspath(named)
            os.makedirs(base, exist_ok=True)
        else:
            base = tempfile.mkdtemp(prefix="specte-krux-")
            atexit.register(self.leave)
        self.base = base
        cwd = os.path.join(base, "simulator")
        os.makedirs(cwd, exist_ok=True)
        for link, target in ((os.path.join(cwd, "assets"), os.path.join(self.krux, "simulator", "assets")),
                             (os.path.join(base, "firmware"), os.path.join(self.krux, "firmware"))):
            if not os.path.lexists(link):
                os.symlink(target, link)
        return cwd

    def leave(self):
        """The storage of this run is removed, unless `SPECTE_KRUX_STORAGE` named it."""
        base, self.base = self.base, None
        if base is not None and not os.environ.get(STORAGE_ENV):
            shutil.rmtree(base, ignore_errors=True)   # the links go as links: the checkout is not followed

    def enter(self):
        """The simulator's environment: the mocks, in the order `simulator.py` imports
        them, and the virtual display. The working directory is the run's own storage
        (`private_storage`); the checkout is on `sys.path` by name."""
        krux = self.krux
        os.chdir(self.private_storage())
        sys.path.insert(0, os.path.join(krux, "simulator"))
        sys.path.insert(0, os.path.join(krux, "src"))

        import pygame as pg

        self.pg = pg
        pg.init()
        pg.freetype.init()
        from kruxsim import devices
        from kruxsim.mocks import board

        board.register_device(self.device)
        # pyzbar BEFORE the mocks: `kruxsim.mocks.uopen` replaces `open` with one that takes a str path, and pyzbar finds
        # libzbar through `ctypes.util.find_library('zbar')` — which only reaches its gcc/ld steps where ldconfig has no
        # zbar (a stock image, the bundle's deb-libs on LD_LIBRARY_PATH) and opens files by a BYTES name there: through
        # the mock that is a TypeError at boot (measured 2027-01-02). Loaded here it is the same pyzbar the sensor mock
        # imports (`sensor.py:24`); where it is not importable the mock's import fails exactly as before.
        try:
            import pyzbar.pyzbar  # noqa: F401
        except ImportError:
            pass
        # the mocks, in the order the upstream's simulator imports them (simulator.py).
        # `uopen`/`uos` map the paths of the card and the flash (`/sd/...`, `/flash/...`) to
        # the folders `sd` and `flash` of the working directory: the run's own storage
        # (`private_storage`). The card itself is not emulated: the device of this frontend
        # has none (`SDHandler` fails, as without the mock of the card)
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
        pg.display.set_mode(devices.WINDOW_SIZES[self.device], pg.SCALED, 32)

    def new_storage(self, acknowledged=True, settings=None):
        """The clock and the storage: empty and new, the disclaimer acknowledged or not,
        the settings written (`settings` is the `settings` object of the upstream's
        `settings.json`)."""
        # the clock: a counter the sleeps move
        clock = [0]
        time.ticks_ms = lambda: clock[0]
        time.sleep_ms = lambda ms: clock.__setitem__(0, clock[0] + ms)
        self.clock = clock

        for path in ("sd", "flash"):
            shutil.rmtree(path, ignore_errors=True)
            os.makedirs(path, exist_ok=True)
        self.version = re.search(
            r'^VERSION = "(.*)"$',
            open(os.path.join(self.krux, "src/krux/metadata.py"), encoding="utf-8").read(),
            re.M,
        ).group(1)
        with open("flash/disclaimer", "w", encoding="utf-8") as f:
            f.write(self.version if acknowledged else "")
        with open("sd/settings.json", "w", encoding="utf-8") as f:
            json.dump({"settings": settings if settings is not None else {"i18n": {"locale": "en-US"}}}, f)
        self.load_settings()

        # The power manager of the simulator claims a battery the Amigo does not have
        # (`pmu` mock: a voltage above zero): with one, the Login menu lists "Shutdown" and
        # the status bar is drawn with no wallet loaded. The executor says the device has
        # none, as the Amigo has none.
        from krux import power

        power.power_manager.has_battery = lambda: False

    def load_settings(self):
        """The upstream reads its settings ONCE: `krux.settings` builds its store where that
        module is imported (`store = Store()`, settings.py:311), and the simulator's mocks
        import it (`mocks/lcd.py:30`, `mocks/machine.py:25`) while `enter` runs — before
        `new_storage` writes the file. So the store held whatever the folder had from an
        earlier run, never the settings of this run: on an empty folder the upstream's
        defaults (the `main` network), and where another run had left its file, that run's
        settings. A device reads its file at boot: the store is loaded again from the file
        just written, and the locale with it (`krux_settings.py:539` loads it at import)."""
        module = sys.modules.get("krux.settings")
        if module is None or not hasattr(module, "store"):
            return   # not imported yet: it will read the file where it is imported
        module.store.__init__()
        krux_settings = importlib.import_module("krux.krux_settings")
        krux_settings.locale_control.load_locale(krux_settings.Settings().i18n.locale)

    def install_record(self):
        """The record of the display's calls and the hash of the QR codes encoded."""
        # the record: the display's calls. The app draws through the `lcd` the mock installs
        # in `sys.modules` (a MagicMock bound to the mock's functions): the wrappers go there.
        record = Record()
        self.record = record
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
            record.erase()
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

    def no_card(self):
        """The card: the device of this frontend has none in its slot, as the Amigo this
        build is for. The simulator mounts its `sd` folder as a card, and the upstream
        would enable what it saves to one; the handler fails as it does without a card,
        after the settings were read at their import."""
        # (by `importlib`, so that the name of the checkout stays the path it is)
        importlib.import_module("krux.krux_settings")
        from krux.sd_card import SDHandler

        def no_card(self):
            raise OSError("no card in the slot")

        SDHandler.__enter__ = no_card

    def install_input(self, take):
        """The input: every wait goes through `take(self, block, wait_duration)`, which
        returns the button the upstream's wait returns (the first press of a button after a
        touch only wakes the buttons: `ACTIVATING_BUTTONS`; a tap sets the touch's index as
        the touch driver would)."""
        from krux import input as krux_input

        def wait_for_button(self, block=True, wait_duration=krux_input.QR_ANIM_PERIOD):
            return take(self, block, wait_duration)

        def wait_for_release(self):
            return None

        krux_input.Input.wait_for_button = wait_for_button
        krux_input.Input.wait_for_fastnav_button = wait_for_button
        krux_input.Input.wait_for_release = wait_for_release

    def install_masking(self, strict=False):
        """The letters typed on a keypad are counted in the record, never kept: the buffer
        the header of the passphrase draws, and the passphrase on its review. With
        `strict` (the live oracle) the buffer of EVERY keypad header is masked, exactly."""
        record = self.record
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
            secrets = record.secrets
            if strict and buffer:
                # the strings the upstream's header may draw for this buffer, as
                # `Page._print_keypad_header` builds its candidates
                separator = " " if buffer else ""
                candidates = {buffer: len(buffer)}
                for suffix in (buffer_suffix, buffer_short_suffix):
                    if suffix:
                        candidates[buffer + separator + suffix] = len(buffer)
                record.secrets = candidates
            try:
                return print_header(self, title, show_swipe_hint, buffer, buffer_title, buffer_suffix, buffer_short_suffix)
            finally:
                record.masked = before
                record.secrets = secrets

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

    # ----------------------------------------------------------------- the threads
    def boot(self, ended, catch_exit=False):
        """The body of the app thread: the real `boot.py`. `ended(how, error)` is called
        once, with `how` in `finished` (the run ended: a shutdown, a reboot, the last
        line, or `End`) or `died` (the application raised). With `catch_exit` a
        `SystemExit` is the upstream ending its run, as `power_manager.shutdown` raises;
        without it (the story mode, as before) it is reported like any other exception."""
        try:
            try:
                with open(os.path.join(self.krux, "src/boot.py"), encoding="utf-8") as boot:
                    exec(compile(boot.read(), "boot.py", "exec"), {"__name__": "__main__"})
            except End:
                pass
            except SystemExit:
                if not catch_exit:
                    raise
        except BaseException:  # noqa: BLE001
            tb = traceback.format_exc()
            traceback.print_exc()
            lines = [line for line in tb.splitlines() if line.strip()]
            ended("died", lines[-1].strip() if lines else "the application died")
            return
        ended("finished", None)

    def start(self, target):
        """The app thread and the pump of the virtual display (the LCD mock posts its
        drawing to the main thread: the pump runs it). Returns (thread, stop)."""
        stop = threading.Event()
        pg = self.pg

        def pump():
            shots = []
            while not stop.is_set():
                for event in pg.event.get():
                    if event.type >= pg.USEREVENT:
                        event.dict["f"]()
                time.sleep(0.002)

        thread = threading.Thread(target=target, daemon=True)
        pump_thread = threading.Thread(target=pump, daemon=True)
        pump_thread.start()
        thread.start()
        return thread, stop

    # ----------------------------------------------------------------- the recording
    def revision(self):
        """The revision the checkout is at, read from its git: the pin."""
        def git(*flags):
            return subprocess.run(["git", "-C", self.krux, *flags], capture_output=True, text=True).stdout.strip()

        return git("describe", "--tags", "--exact-match") + " " + git("rev-parse", "HEAD")

    def write_recording(self, path, name, steps, extra=None):
        """A story-shaped recording: `{"story","device","upstream","steps":[{"input","draws"}]}`,
        as `tools/krux/compare.py` and `rust/board/device/tests/krux_stories.rs` read it."""
        out = {"story": name, "device": self.device, "upstream": self.revision(), "steps": steps}
        for key, value in (extra or {}).items():
            out[key] = value
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)


def story_main(args):
    """The story mode of `tools/krux/ref.py`: one story, one process, a recording."""
    # the paths are read before the chdir the simulator does
    args.story = os.path.abspath(args.story)
    args.out = os.path.abspath(args.out)

    sf = Scaffold(args.krux)
    sf.enter()
    pg = sf.pg

    stories = json.load(open(args.story, encoding="utf-8"))["stories"]
    story = next(s for s in stories if s["name"] == args.name)

    # the storage: empty and new, the disclaimer acknowledged as the story says
    sf.new_storage(story.get("acknowledged", True), story.get("settings", {"i18n": {"locale": "en-US"}}))
    sf.install_record()
    record = sf.record
    sf.no_card()

    # the input: the events of the story, one at a time
    from krux import input as krux_input

    steps = list(story["steps"])
    out = []
    live = {"entry": None, "touch": None}

    def take(self, block=True, wait_duration=krux_input.QR_ANIM_PERIOD):
        if live["entry"] is not None:
            live["entry"]["draws"] = record.screen()
        record.clear()
        if not steps:
            raise End()
        step = steps.pop(0)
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

    sf.install_input(take)
    sf.install_masking()

    def ended(how, error):
        # the story mode reports as before: the app thread is over (a traceback, if any,
        # was printed by `Scaffold.boot`)
        live["over"] = True

    live["over"] = False
    thread, stop = sf.start(lambda: sf.boot(ended))
    thread.join(timeout=900)
    stop.set()
    pg.quit()
    # the screen the story ended on: what was drawn after the last input
    if out and not out[-1]["draws"]:
        out[-1]["draws"] = record.screen()

    sf.write_recording(os.path.join(args.out, story["name"] + ".json"), story["name"], out)
    print("recorded", story["name"], len(out), "steps, ended:", live["over"])
