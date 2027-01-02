"""The scaffold under the SeedSigner oracle (``tools/wallets/oracles/seedsigner_oracle.py``):
the actual upstream application (``src/main.py`` of the pinned checkout of
SeedSigner/SeedSigner) run live, headlessly and deterministically.

What it replaces in the upstream's run — the hardware alone, and the clock:

- the hardware modules are mocked as the upstream's own test suite mocks them
  (``tests/base.py``, ``tests/screenshot_generator/generator.py``): ``RPi.GPIO`` is a fake
  whose pins read what the oracle pressed, ``numpy``/``picamera``/``pivideostream`` are
  never imported (the camera's hardware-facing methods are the mock), ``MicroSD`` reports
  no card, the display driver is a null panel whose only act is to record the frame;
- the ``LoadingScreenThread`` (``gui/screens/screen.py:138``) is patched out, as the tests
  patch it: it loops with no sleep and only paces the real panel;
- the renderer's ``ImageDraw`` calls, the pastes onto its canvas and the frames are
  recorded (``Record``) — every text the upstream draws anywhere, temp images included;
- the clock: a virtual one (``Clock``). The upstream's modules get it in place of ``time``
  as they are imported (``Finder``). It moves only when the application thread sleeps:
  the threads the upstream starts beside a screen (the toast, the breathing border of a
  warning, the QR display, the scrolling of a long label) run only when the application
  thread's own sleeps bring their turn, one iteration at a time, in deadline order, and
  never while the oracle waits for a command. So no wall-clock value, and no race between
  a thread and the application, reaches a draw;
- the renderer lock is the clock's (``VirtualLock``): when the application thread has to
  wait for a lock a driven thread holds (a toast over the screen), virtual time steps to
  that thread's next turn instead of the real clock running;
- ``random`` is seeded once per process (the splash picks a partner logo, the backup test
  picks words): the same seed every run;
- the settings file is a new, empty one under the run directory (``Settings.SETTINGS_FILENAME``
  is a relative path off the Pi): storage is new at every start, nothing of another run
  survives;
- the endings: ``RestartView`` lets a thread replace the process (``os.execv``); here the
  thread is not started and the run ends on the ``ResetScreen`` (``End``). The power-off
  screen waits, as the upstream's does; the oracle ends the run there (``seedsigner_oracle.py``).
"""

import functools
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import random
import subprocess
import sys
import threading
import time as real_time
import traceback
from collections import deque

sys.dont_write_bytecode = True

DEVICE = "seedsigner-pi"
SEED = 20270102           # the seed of `random`: the same splash, the same backup test, every run
KEY_HOLD_S = 0.25         # how long a delivered key reads pressed (the upstream's `next_repeat_threshold`)
FRAMERATE = 6             # the scan screen's camera (`gui/screens/scan_screens.py`: 6 fps)
DRAW_OPS = ("arc", "bitmap", "chord", "ellipse", "hexagon", "line", "pieslice", "point", "polygon", "rectangle", "rounded_rectangle")


class End(BaseException):
    """The run is over (a reboot): the app thread unwinds. Not an `Exception`: the
    upstream's Controller catches those and shows its own error screen."""


class Crash(BaseException):
    """A forced death of the application (the test hook `--crash-on`): it passes the
    Controller's `except Exception` like a real death outside a View's reach."""


# --------------------------------------------------------------------------- the clock
class Clock:
    """The virtual clock and the driver of the upstream's threads.

    One time for every thread (`time()`, `time_ns()`); it moves only by the application
    thread's sleeps and by its waits on the renderer lock. The other threads of the
    upstream (`BaseThread`s, wrapped as their module is imported) do not run by
    themselves: each starts by handing control back (`block`) and runs one iteration when
    the application thread drives it (`drive`: the threads whose turn is up, earliest
    first, one at a time, until each hands control back again or ends). A thread hands
    control back with `sleep(d)` (its next turn is `d` away) or with `block(me, None)` (it
    waits for something else: `wake` names its turn for the next drive).
    """

    def __init__(self):
        self.cond = threading.Condition()
        self.now_ns = 0
        self.app = None                    # the application thread
        self.threads = {}                  # thread -> {"state", "deadline", "seq", "polls"}
        self.order = 0
        self.lost = []                     # threads the driver gave up waiting for

    # ---- the time
    def time(self):
        return self.now_ns / 1e9

    def time_ns(self):
        return self.now_ns

    def monotonic(self):
        return self.now_ns / 1e9

    def advance(self, seconds):
        """The application thread's sleep: the clock moves, then the threads whose turn
        is up run."""
        self.now_ns += max(0, round(seconds * 1e9))
        self.drive()
        real_time.sleep(min(max(seconds, 0), 0.002))   # let the rest of the process run

    # ---- the threads
    def register(self, thread):
        """A thread is started (`BaseThread.start`, in the thread that starts it): the
        clock knows it before it runs."""
        with self.cond:
            self.threads[thread] = {"state": "starting", "deadline": self.now_ns, "seq": self.order, "polls": False}
            self.order += 1
            self.cond.notify_all()

    def ready(self, thread):
        """The thread's `run` began: its first turn is due at the next drive."""
        with self.cond:
            state = self.threads.setdefault(thread, {"deadline": self.now_ns, "seq": self.order, "polls": False})
            self.order += 1
            state["state"] = "waiting"
            state["deadline"] = self.now_ns
            self.cond.notify_all()

    def block(self, thread, seconds=None):
        """A driven thread hands control back and waits for its next turn (`seconds`
        away, or until `wake`). Returns when it is driven."""
        with self.cond:
            state = self.threads[thread]
            state["state"] = "waiting" if seconds is not None else "idle"
            state["deadline"] = self.now_ns + max(0, round(seconds * 1e9)) if seconds is not None else None
            self.cond.notify_all()
            while state["state"] in ("waiting", "idle"):
                self.cond.wait()
            # "running": it is our turn

    def finish(self, thread):
        with self.cond:
            if thread in self.threads:
                self.threads[thread]["state"] = "done"
            self.cond.notify_all()

    def wake(self, thread):
        """A thread that waited for something else (`block(me, None)`) has its turn at
        the next drive."""
        with self.cond:
            state = self.threads.get(thread)
            if state is not None and state["state"] == "idle":
                state["state"] = "waiting"
                state["deadline"] = self.now_ns
            self.cond.notify_all()

    def note_poll(self, thread):
        """The thread reads the keys by itself (the toast's `has_any_input`): a key that
        arrives is shown to it at once (`poll`)."""
        with self.cond:
            state = self.threads.get(thread)
            if state is not None:
                state["polls"] = True

    def is_driven(self, thread):
        return thread in self.threads

    def due(self, states=("waiting",)):
        with self.cond:
            return [(state["deadline"], state["seq"], thread) for thread, state in self.threads.items() if state["state"] in states and state["deadline"] <= self.now_ns]

    def settled(self):
        """Whether every started thread reached its `run` (a thread still starting may
        have a first iteration to take)."""
        with self.cond:
            return not any(state["state"] == "starting" for state in self.threads.values())

    def drive(self):
        """The application thread: run the threads whose turn is up, earliest first, one
        iteration each, until every one of them has handed control back or ended. A
        thread that was started but has not reached its `run` yet is waited for."""
        while True:
            with self.cond:
                limit = real_time.monotonic() + 20
                while not self.settled() and real_time.monotonic() < limit:
                    self.cond.wait(0.05)
                if not self.settled():
                    late = [thread.name for thread, state in self.threads.items() if state["state"] == "starting"]
                    sys.stderr.write("oracle: a thread of the upstream never started its run: %s\n" % late)
                    for state in self.threads.values():
                        if state["state"] == "starting":
                            state["state"] = "lost"
                            self.lost.append(None)
            due = self.due()
            if not due:
                return
            _, _, thread = min(due)
            with self.cond:
                state = self.threads[thread]
                state["state"] = "running"
                self.cond.notify_all()
                limit = real_time.monotonic() + 20
                while state["state"] == "running":
                    left = limit - real_time.monotonic()
                    if left <= 0 or not self.cond.wait(left):
                        break
                if state["state"] == "running":
                    # it did not come back: a thread blocked on something the clock does
                    # not know. It is left alone (said on stderr); the oracle goes on.
                    state["state"] = "lost"
                    self.lost.append(thread)
                    sys.stderr.write("oracle: a thread of the upstream did not come back: %s\n" % thread.name)
                    return
            if state["state"] == "done":
                thread.join(timeout=5)   # `is_alive()` must read False when the app thread looks

    def step(self):
        """The application thread waits for something a driven thread does (the lock it
        holds): the clock moves to the next turn and that turn runs."""
        with self.cond:
            waiting = [state["deadline"] for state in self.threads.values() if state["state"] == "waiting"]
            if waiting and not self.due():
                self.now_ns = max(self.now_ns, min(waiting))
        self.drive()
        real_time.sleep(0.001)

    def tick(self):
        """The application thread took an input: the clock moves to the next turn of the
        threads beside the screen (the earliest pending deadline) and that turn runs, so
        that what they draw of the input (the QR display's new brightness, a step of the
        breathing border) is on the screen the oracle shows; never further."""
        with self.cond:
            waiting = [state["deadline"] for state in self.threads.values() if state["state"] == "waiting"]
            if waiting:
                self.now_ns = max(self.now_ns, min(waiting))
        self.drive()

    def poll(self):
        """The application thread delivered a key: the threads that read the keys by
        themselves take their turn now, once."""
        with self.cond:
            for state in self.threads.values():
                if state["state"] == "waiting" and state["polls"]:
                    state["deadline"] = self.now_ns
        self.drive()

    # ---- `time` for the upstream's modules
    def sleep(self, seconds):
        me = threading.current_thread()
        if me is self.app:
            self.advance(seconds)
        elif me in self.threads:
            self.block(me, seconds)
        else:
            real_time.sleep(seconds)


class VirtualTime:
    """What the upstream's modules see as `time`: the clock's time and sleeps; every
    other name is the real module's (`strftime`, `localtime`, ...)."""

    def __init__(self, clock):
        self._clock = clock

    def time(self):
        return self._clock.time()

    def time_ns(self):
        return self._clock.time_ns()

    def monotonic(self):
        return self._clock.monotonic()

    def sleep(self, seconds):
        return self._clock.sleep(seconds)

    def __getattr__(self, name):
        return getattr(real_time, name)


class VirtualLock:
    """The renderer's lock on the clock. Mutual exclusion is real; the waits are not:
    the application thread that finds the lock held by a driven thread steps the clock
    until that thread lets go (the toast shows for its five seconds, or sees the key and
    leaves), and a driven thread that finds it held hands control back until the release
    names its turn."""

    def __init__(self, clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.owner = None
        self.waiters = deque()

    def acquire(self, blocking=True, timeout=-1):
        me = threading.current_thread()
        if self.lock.acquire(False):
            self.owner = me
            return True
        if not blocking:
            return False
        if me is self.clock.app:
            for _ in range(100000):
                self.clock.step()
                if self.lock.acquire(False):
                    self.owner = me
                    return True
            raise RuntimeError("the renderer lock is never released")
        # a driven thread: control goes back to the application thread; the release wakes us
        while True:
            if me not in self.waiters:
                self.waiters.append(me)
            self.clock.block(me, None)
            if self.lock.acquire(False):
                self.owner = me
                if me in self.waiters:
                    self.waiters.remove(me)
                return True

    def release(self):
        me = threading.current_thread()
        if self.owner is not me:
            raise RuntimeError("the renderer lock is released by a thread that does not hold it")
        self.owner = None
        self.lock.release()
        if self.waiters:
            self.clock.wake(self.waiters[0])

    def locked(self):
        return self.lock.locked()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


# --------------------------------------------------------------------------- the record
def jsonable(value, depth=0):
    """A value of a draw call as the record keeps it: JSON, and the same every run."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (tuple, list)):
        return [jsonable(v, depth + 1) for v in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in value.items()}
    if hasattr(value, "tobytes") and hasattr(value, "size"):
        return {"image": [value.width, value.height], "sha256": image_sha256(value)}
    if hasattr(value, "path") and hasattr(value, "size"):
        return "%s@%s" % (os.path.basename(str(value.path)), value.size)
    return type(value).__name__


def image_sha256(image):
    """The hash of an image's pixels (RGB)."""
    return hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()[:32]


class Record:
    """What the upstream drew since the input before, or since the page behind it began
    to draw (``cut``, at ``View.run_screen``) when that is later: every ``ImageDraw``
    call (``tmp``: one made on an image that is pasted or shown afterwards), every image
    pasted onto the renderer's canvas, every frame shown. The text of a buffer being
    typed is masked here, where it is drawn: a ``*`` a letter, never the letter."""

    def __init__(self):
        self.canvas = None
        self.calls = []
        self.secrets = {}        # text -> the number of its first letters that are the secret
        self.screen_secret = ""  # a text of the page that is a part of this is secret (the review)

    def attach(self, canvas):
        self.canvas = canvas

    def clear(self):
        self.calls = []

    def screen(self):
        return list(self.calls)

    def secret(self, text):
        """The strings the entry display may draw for the buffer `text` (as
        ``TextEntryDisplay.render`` splits it: the whole, all but the last letter, the
        last letter), each with the count of its secret letters."""
        if not text or not text.strip():
            self.secrets = {}
            return
        self.secrets = {text: len(text)}
        if len(text) > 1:
            self.secrets[text[:-1]] = len(text) - 1
            self.secrets[text[-1:]] = 1

    def mask(self, text):
        if isinstance(text, str) and text.strip():
            if text in self.secrets:
                return "".join(" " if ch == " " else "*" for ch in text)
            if self.screen_secret and text in self.screen_secret:
                return "".join(" " if ch == " " else "*" for ch in text)
        return text

    def cut(self):
        """What was drawn before is not what the user sees now: the record starts again."""
        self.clear()

    def page(self):
        """A page begins (``View.run_screen``): the record starts again and the secret of
        the page before is forgotten."""
        self.cut()
        self.screen_secret = ""

    def op(self, op, args, kwargs, on_canvas):
        if op == "text":
            xy = args[0] if args else kwargs.get("xy")
            text = args[1] if len(args) > 1 else kwargs.get("text")
            entry = {"op": "text", "x": jsonable(xy[0]), "y": jsonable(xy[1]), "text": self.mask(text)}
            for name in ("fill", "anchor"):
                if kwargs.get(name) is not None:
                    entry[name] = jsonable(kwargs[name])
            if kwargs.get("font") is not None:
                entry["font"] = jsonable(kwargs["font"])
        else:
            entry = {"op": op, "args": jsonable(args)}
            for name in ("fill", "outline", "width", "radius", "start", "end"):
                if kwargs.get(name) is not None:
                    entry[name] = jsonable(kwargs[name])
        if not on_canvas:
            entry["tmp"] = True
        self.calls.append(entry)

    def paste(self, image, box):
        x, y = (box if isinstance(box, (tuple, list)) and len(box) == 2 else (box or 0, box or 0))
        self.calls.append({"op": "paste", "x": int(x), "y": int(y), "w": image.width, "h": image.height, "sha256": image_sha256(image)})

    def frame(self, image, x, y):
        self.calls.append({"op": "frame", "x": int(x), "y": int(y), "w": image.width, "h": image.height, "sha256": image_sha256(image)})

    def texts(self):
        return [c["text"] for c in self.calls if c["op"] == "text"]


def install_record(record):
    """The hooks of the record: the ``ImageDraw`` methods (every surface), the pastes
    onto the renderer's canvas."""
    from PIL import Image, ImageDraw

    for name in DRAW_OPS:
        if not hasattr(ImageDraw.ImageDraw, name):
            continue
        original = getattr(ImageDraw.ImageDraw, name)

        def run(self, *args, _op=name, _original=original, **kwargs):
            record.op(_op, args, kwargs, getattr(self, "_image", None) is record.canvas)
            return _original(self, *args, **kwargs)

        setattr(ImageDraw.ImageDraw, name, run)
    original_text = ImageDraw.ImageDraw.text

    def text(self, *args, **kwargs):
        record.op("text", args, kwargs, getattr(self, "_image", None) is record.canvas)
        return original_text(self, *args, **kwargs)

    ImageDraw.ImageDraw.text = text
    original_paste = Image.Image.paste

    def paste(self, im, box=None, mask=None):
        if record.canvas is not None and self is record.canvas:
            record.paste(im, box)
        return original_paste(self, im, box, mask)

    Image.Image.paste = paste


# --------------------------------------------------------------------------- the mocks
class FakeGPIO:
    """``RPi.GPIO``: the eight pins of the joystick and the side keys read LOW while the
    oracle holds a key down (``press``), HIGH otherwise. Nothing else exists."""

    BOARD = 10
    IN = 1
    PUD_UP = 22
    LOW = 0
    HIGH = 1
    RPI_INFO = {"P1_REVISION": 3}       # a 40-pin Pi: the pins the SeedSigner device has
    pressed_until = {}                  # pin -> the virtual time it reads released
    pins = []                           # the pins the upstream set up

    @classmethod
    def setmode(cls, mode):
        cls.mode = mode

    @classmethod
    def setup(cls, pin, mode, pull_up_down=None):
        cls.pins.append(pin)

    @classmethod
    def input(cls, pin):
        return cls.LOW if cls.clock.time() < cls.pressed_until.get(pin, -1.0) else cls.HIGH

    @classmethod
    def press(cls, clock, pin, seconds=KEY_HOLD_S):
        cls.clock = clock
        cls.pressed_until[pin] = clock.time() + seconds

    @classmethod
    def release_all(cls):
        cls.pressed_until = {}


class NullDisplay:
    """The panel: no driver, no bus. Its one act is to hand the frame to the record."""

    def __init__(self, record, width, height):
        self.record = record
        self.width = int(width)
        self.height = int(height)

    def show_image(self, image, x_start=0, y_start=0):
        self.record.frame(image, x_start, y_start)

    def invert(self, enabled=True):
        pass

    def cleanup(self):
        pass


class NoCard:
    """The slot of the card: empty, no detection thread."""

    is_inserted = False

    def start_detection(self):
        pass


class Finder(importlib.abc.MetaPathFinder):
    """Every ``seedsigner`` module, as it is imported: its ``time`` becomes the virtual
    one, and the ``run`` of every ``BaseThread`` it defines hands control to the clock."""

    def __init__(self, clock, after=()):
        self.clock = clock
        self.after = after

    def find_spec(self, name, path=None, target=None):
        # the regular package on sys.path, found as the import system would (the path of
        # the parent package for a submodule): never through the other finders, so that
        # no seedsigner module is loaded unwrapped
        if name != "seedsigner" and not name.startswith("seedsigner."):
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None or spec.loader is None:
            return None
        spec.loader = Loader(spec.loader, self)
        return spec

    def patch(self, module):
        threads = importlib.import_module("seedsigner.models.threads")
        BaseThread = threads.BaseThread

        if module.__dict__.get("time") is real_time:
            module.time = VirtualTime(self.clock)
        self.wrap_threads(module, list(module.__dict__.values()), 0)
        for hook in self.after:
            hook(module)

    def wrap_threads(self, module, values, depth):
        """Every ``BaseThread`` the module defines, the ones nested in a Screen included
        (``ScanScreen.LivePreviewThread``, ``QRDisplayScreen.QRDisplayThread``)."""
        from seedsigner.models.threads import BaseThread

        for value in values:
            if not isinstance(value, type) or value.__module__ != module.__name__:
                continue
            if issubclass(value, BaseThread):
                if "run" in value.__dict__:
                    self.wrap_run(value)
                continue
            if depth < 3:
                self.wrap_threads(module, list(value.__dict__.values()), depth + 1)

    def wrap_run(self, cls):
        original = cls.run
        clock = self.clock

        @functools.wraps(original)
        def run(self):
            if getattr(self, "_oracle_driven", False):
                return original(self)       # the base's wrapper is already in charge
            self._oracle_driven = True
            me = threading.current_thread()
            clock.ready(me)
            clock.block(me, 0)              # the first turn: the next drive
            try:
                return original(self)
            finally:
                clock.finish(me)

        cls.run = run
        if "start" in cls.__dict__:
            self.wrap_start(cls)

    def wrap_start(self, cls):
        original = cls.start
        clock = self.clock

        @functools.wraps(original)
        def start(self):
            clock.register(self)            # known to the driver before it runs
            return original(self)

        cls.start = start


class Loader:
    def __init__(self, inner, finder):
        self.inner = inner
        self.finder = finder

    def create_module(self, spec):
        return self.inner.create_module(spec)

    def exec_module(self, module):
        self.inner.exec_module(module)
        self.finder.patch(module)

    def __getattr__(self, name):
        return getattr(self.inner, name)


# --------------------------------------------------------------------------- the scaffold
class Scaffold:
    """The upstream under the mocks, ready for the console."""

    def __init__(self, checkout, run_dir):
        self.checkout = os.path.abspath(checkout)
        self.run_dir = os.path.abspath(run_dir)
        self.clock = Clock()
        self.record = Record()
        self.finder = None
        self.hooks = []            # called for every seedsigner module as it is imported
        self.endings = []          # what ended the run, in order
        self.final = None          # (screen, view) the reboot ended on
        self.crash_on = None       # the test hook: the View class whose run dies

    # ----------------------------------------------------------------- the mocks
    def enter(self):
        """The environment: the fakes in ``sys.modules`` before any SeedSigner import, the
        path of the checkout, the run directory as the working directory."""
        os.makedirs(self.run_dir, exist_ok=True)
        os.chdir(self.run_dir)
        sys.path.insert(0, os.path.join(self.checkout, "src"))
        from unittest.mock import MagicMock

        FakeGPIO.clock = self.clock
        gpio = type(sys)("RPi.GPIO")
        for name in ("BOARD", "IN", "PUD_UP", "LOW", "HIGH", "RPI_INFO", "setmode", "setup", "input"):
            setattr(gpio, name, getattr(FakeGPIO, name))
        rpi = type(sys)("RPi")
        rpi.GPIO = gpio
        sys.modules["RPi"] = rpi
        sys.modules["RPi.GPIO"] = gpio
        for name in ("numpy", "picamera", "seedsigner.hardware.pivideostream", "seedsigner.hardware.displays.ST7789",
                     "seedsigner.hardware.displays.st7789_mpy", "seedsigner.hardware.displays.ili9341"):
            sys.modules.setdefault(name, MagicMock())
        self.finder = Finder(self.clock, self.hooks)
        sys.meta_path.insert(0, self.finder)

    def new_storage(self, settings=None):
        """Storage new and empty: the settings file of this run alone, holding what the
        options name (the upstream reads it itself, in ``Settings.get_instance``)."""
        from seedsigner.models.settings import Settings

        os.makedirs(self.run_dir, exist_ok=True)
        Settings.SETTINGS_FILENAME = os.path.join(self.run_dir, "settings.json")
        if os.path.exists(Settings.SETTINGS_FILENAME):
            os.remove(Settings.SETTINGS_FILENAME)
        if settings:
            with open(Settings.SETTINGS_FILENAME, "w", encoding="utf-8") as f:
                json.dump(settings, f)

    def install_renderer(self):
        """The renderer keeps its own logic (the panel the settings name) but drives a
        null panel whose frames are recorded; its lock is the clock's."""
        from seedsigner.gui.renderer import Renderer
        from seedsigner.hardware.displays.display_driver import DisplayDriverFactory
        record = self.record

        class OracleRenderer(Renderer):
            pass

        def instantiate(display_type, width=None, height=None):
            return NullDisplay(record, width, height)

        DisplayDriverFactory.instantiate_display_driver = instantiate
        Renderer.lock = VirtualLock(self.clock)

        def configure(cls):
            renderer = OracleRenderer.__new__(OracleRenderer)
            Renderer._instance = renderer
            renderer.initialize_display()
            record.attach(renderer.canvas)
            return renderer

        Renderer.configure_instance = classmethod(configure)

    def install_microsd(self):
        from seedsigner.hardware.microsd import MicroSD

        MicroSD.get_instance = classmethod(lambda cls: NoCard())

    def install_loading(self):
        """The loading screen cannot spawn (as in ``tests/base.py``)."""
        from unittest.mock import MagicMock

        import seedsigner.gui.screens.screen as screen_module

        screen_module.LoadingScreenThread = MagicMock()

    def install_masking(self):
        """The buffer of the text entry is masked where it is drawn: in
        ``TextEntryDisplay.render`` and nowhere else (the keys of the keyboard are drawn
        outside it). The passphrase is masked again on its review, where the screen
        draws it cut into lines (``SeedReviewPassphraseScreen.__post_init__``): each line
        is masked while that screen renders, and only then."""
        from seedsigner.gui.keyboard import TextEntryDisplay
        from seedsigner.gui.screens import seed_screens

        record = self.record
        original = TextEntryDisplay.render

        @functools.wraps(original)
        def render(self, cur_text=None, cursor_position=None):
            record.secret(cur_text if cur_text is not None else self.cur_text)
            try:
                return original(self, cur_text, cursor_position)
            finally:
                record.secrets = {}

        TextEntryDisplay.render = render
        original_init = seed_screens.SeedReviewPassphraseScreen.__post_init__

        @functools.wraps(original_init)
        def review_init(self):
            # the review cuts the passphrase into lines and draws them (``TextArea``
            # renders at its construction): every text of this page that is a part of
            # the passphrase is masked, from its construction to the next page
            before = record.screen_secret
            record.screen_secret = self.passphrase or ""
            try:
                return original_init(self)
            except BaseException:
                record.screen_secret = before
                raise

        seed_screens.SeedReviewPassphraseScreen.__post_init__ = review_init

    def install_views(self):
        """The hooks at the View layer: the record starts with each page
        (``View.run_screen``); the reboot — ``RestartView.DoResetThread`` is not started
        (it would replace the process) and the run ends on the ``ResetScreen``, drawn;
        and the test hook ``--crash-on`` (a forced death of a View's run)."""
        from seedsigner.gui.screens.screen import BaseScreen, ResetScreen
        from seedsigner.views.view import Destination, RestartView, View

        scaffold = self
        RestartView.DoResetThread.start = lambda self: None
        original = BaseScreen.display

        @functools.wraps(original)
        def display(self):
            if isinstance(self, ResetScreen):
                with self.renderer.lock:
                    self._render()
                    self.renderer.show_image()
                scaffold.endings.append("reboot")
                # frame 1 is `View.run_screen`: its `self` is the View that shows it
                scaffold.final = (self, sys._getframe(1).f_locals.get("self"))
                raise End("reboot")
            return original(self)

        BaseScreen.display = display
        original_run_screen = View.run_screen

        @functools.wraps(original_run_screen)
        def run_screen(view, Screen_cls, **kwargs):
            # a page begins: the record starts here
            scaffold.record.page()
            return original_run_screen(view, Screen_cls, **kwargs)

        View.run_screen = run_screen
        original_run_view = Destination._run_view

        @functools.wraps(original_run_view)
        def _run_view(self):
            if scaffold.crash_on is not None and type(self.view).__name__ == scaffold.crash_on:
                raise Crash("forced: the run of %s died" % scaffold.crash_on)
            return original_run_view(self)

        Destination._run_view = _run_view

    # ----------------------------------------------------------------- the threads
    def boot(self, ended):
        """The body of the app thread: what ``src/main.py`` does. `ended(how, error)`
        is called once: `how` is `finished` (a reboot came, or `End`) or `died`."""
        self.clock.app = threading.current_thread()
        random.seed(SEED)
        try:
            from seedsigner.controller import Controller

            Controller.get_instance().start()
        except End:
            ended("finished", None)
            return
        except Crash as e:
            traceback.print_exc()
            ended("died", str(e))
            return
        except BaseException:  # noqa: BLE001
            traceback.print_exc()
            tb = traceback.format_exc()
            lines = [line for line in tb.splitlines() if line.strip()]
            ended("died", lines[-1].strip() if lines else "the application died")
            return
        # the Controller's loop only returns for its own test suite: over, all the same
        ended("finished", None)

    def start(self, target):
        thread = threading.Thread(target=target, name="seedsigner-app", daemon=True)
        thread.start()
        return thread

    # ----------------------------------------------------------------- the recording
    def install_record(self):
        install_record(self.record)

    def write_recording(self, path, name, steps, extra=None):
        """A story-shaped recording: `{"story","device","upstream","steps":[{"input","draws"}]}`,
        as `tools/krux/ref.py` writes and `tools/krux/compare.py` reads."""
        out = {"story": name, "device": DEVICE, "upstream": self.revision(), "steps": steps}
        for key, value in (extra or {}).items():
            out[key] = value
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)

    def revision(self):
        """The revision the checkout is at: the pin."""
        def git(*flags):
            return subprocess.run(["git", "-C", self.checkout, *flags], capture_output=True, text=True).stdout.strip()

        exact = git("describe", "--tags", "--exact-match")
        return (exact + " " if exact else "") + git("rev-parse", "HEAD")
