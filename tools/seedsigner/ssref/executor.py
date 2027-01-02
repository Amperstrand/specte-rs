"""Pinned reference executor for the upstream SeedSigner application.

Runs the ACTUAL upstream Python (Controller, Views, Screens, Renderer) from a pinned
checkout, with only the Raspberry Pi hardware replaced:

  * ``HardwareButtons`` answers from a scripted button sequence (the constants the
    joystick and the three buttons beside it emit); ``check_for_low`` / ``has_any_input``
    say no; ``time.sleep`` does nothing and ``time.time`` is a virtual clock, so a journey
    is deterministic and takes milliseconds.
  * ``Renderer.show_image`` keeps every frame the real renderer drew (PNG bytes) and reads
    what the live Screen object says (its class, its title, its buttons, its selection).
  * The camera, the SD card, the screensaver, the toasts and the display drivers are the
    mocks the upstream test suite itself uses (tests/base.py, tests/screenshot_generator).

Nothing here re-implements SeedSigner: every screen identity, label, selection and pixel
comes from the upstream code at the pinned commit.

Story format (JSON)::

    {"name": "...", "description": "...",
     "settings": {"locale": "en", "display": "st7789_240x240",
                  "set": {"Bitcoin network": "Regtest"}},     # optional
     "seeds": ["abandon ... about"],                           # optional: seeds loaded before the keys
     "keys": ["DOWN", "PRESS", ...]}                           # the buttons pressed, in order

Usage::

    python3 -I -m ssref.executor --upstream <path/to/seedsigner/src> \\
        --stories <dir> --out <dir> [--pin <commit>]

Writes, per story, ``<out>/<name>.json`` (the steps with their semantics and the file of
their frame) and ``<out>/<name>-<step>.png``.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable
from unittest.mock import MagicMock

PINNED_COMMIT = "cffdf248151ed1b7fc1984c5ee3aa198db756e3c"

_state: dict = {}


def _stop_class():
    """The exception the upstream Controller lets out of its loop (`StopFlowBasedTest`,
    controller.py:39-53): the end of a script and a step that cannot be played both leave
    through it, so the loop does not take them for a fault of the application."""
    from seedsigner.controller import StopFlowBasedTest

    return StopFlowBasedTest


class JourneyComplete(Exception):
    """Raised through the Controller loop when the script has no button left."""

    def __new__(cls):
        return _stop_class()("journey complete")


class JourneyError(Exception):
    """A step could not be played as scripted (a key the screen does not take)."""

    def __new__(cls, message):
        return _stop_class()(message)


# --------------------------------------------------------------------------------------
# Bootstrap: the hardware mocks of upstream's own tests, keeping the real renderer.
# --------------------------------------------------------------------------------------
def bootstrap(upstream_src: str):
    if _state.get("booted"):
        return
    sys.path.insert(0, upstream_src)
    # a package of two modules: the camera decoder, which no journey here reaches
    pyzbar = MagicMock()
    pyzbar.__path__ = []
    sys.modules["pyzbar"] = pyzbar
    sys.modules["pyzbar.pyzbar"] = MagicMock()
    for mod in (
        "numpy",
        "seedsigner.gui.screens.screensaver",
        "seedsigner.gui.toast",
        "seedsigner.views.screensaver.ScreensaverScreen",
        "seedsigner.hardware.microsd",
        "seedsigner.hardware.pivideostream",
        "picamera",
        "seedsigner.hardware.st7789_mpy",
        "seedsigner.hardware.ili9341",
        "RPi",
        "RPi.GPIO",
    ):
        sys.modules[mod] = MagicMock()
    os.environ.setdefault("SEEDSIGNER_LANGUAGE", "en")
    import warnings

    warnings.simplefilter("ignore")
    # the camera answers as a camera that is not connected: the upstream shows its own
    # screen for that (CameraConnectionErrorView), instead of reading frames that are not
    import seedsigner.hardware.camera as camera_module

    camera_module.Camera = MagicMock()
    camera_module.Camera.get_instance.return_value.read_video_stream.side_effect = camera_module.CameraConnectionError(
        "the reference executor has no camera"
    )
    _state["booted"] = True


def _install_buttons():
    """The joystick: API-compatible with upstream ``HardwareButtons`` (which needs
    RPi.GPIO at import time), the same constants, the keys taken from a script."""
    import types

    from seedsigner.models.singleton import Singleton

    class Constants:
        KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_PRESS = 31, 35, 29, 37, 33
        KEY1, KEY2, KEY3 = 40, 38, 36
        OVERRIDE = 1000
        ALL_KEYS = [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_PRESS, KEY1, KEY2, KEY3]
        KEYS__LEFT_RIGHT_UP_DOWN = [KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN]
        KEYS__ANYCLICK = [KEY_PRESS, KEY1, KEY2, KEY3]

    class ScriptedButtons(Singleton):
        def __init__(self):
            self.script = []
            self.pos = 0
            self.log = []
            self.override_ind = False
            self.last_input_time = 0

        @classmethod
        def get_instance(cls):
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

        def wait_for(self, keys=[]) -> int:
            while True:
                if self.override_ind:
                    self.override_ind = False
                    return Constants.OVERRIDE
                if self.pos >= len(self.script):
                    raise JourneyComplete()
                key = self.script[self.pos]
                if key not in keys:
                    names = _state.get("key_names") or {}
                    raise JourneyError(
                        f"step {self.pos}: scripted key {names.get(key, key)} is not one the screen takes "
                        f"({[names.get(k, k) for k in keys]})"
                    )
                self.pos += 1
                _state["frames_since_key"] = 0
                self.log.append((_state.get("key_names") or {}).get(key, str(key)))
                return key

        def update_last_input_time(self):
            self.last_input_time = virtual_time_ms()

        def trigger_override(self) -> bool:
            self.override_ind = True
            return True

        def check_for_low(self, key=None, keys=None) -> bool:
            return False

        def has_any_input(self) -> bool:
            return False

    module = types.ModuleType("seedsigner.hardware.buttons")
    module.HardwareButtons = ScriptedButtons
    module.HardwareButtonsConstants = Constants
    sys.modules["seedsigner.hardware.buttons"] = module
    # modules that imported the names before the patch took effect keep them: repoint
    for name, mod in list(sys.modules.items()):
        if name.startswith("seedsigner.") and mod is not module and hasattr(mod, "__dict__"):
            if mod.__dict__.get("HardwareButtons") is not None and mod.__dict__["HardwareButtons"] is not ScriptedButtons:
                mod.__dict__["HardwareButtons"] = ScriptedButtons
            if mod.__dict__.get("HardwareButtonsConstants") is not None and mod.__dict__["HardwareButtonsConstants"] is not Constants:
                mod.__dict__["HardwareButtonsConstants"] = Constants
    _state["buttons"] = ScriptedButtons
    _state["constants"] = Constants
    return ScriptedButtons, Constants


class _VirtualClock:
    def __init__(self):
        self.now = 1_700_000_000.0

    def time(self):
        self.now += 0.05
        return self.now

    def monotonic(self):
        return self.time()

    def sleep(self, _s):
        return None


def virtual_time_ms() -> int:
    return int(_state["clock"].now * 1000)


def _install_clock():
    clock = _VirtualClock()
    _state["clock"] = clock
    time.sleep = lambda *_a, **_k: None
    time.time = clock.time
    time.monotonic = clock.monotonic


def _install_renderer(display: str):
    from seedsigner.gui.renderer import Renderer
    from PIL import Image, ImageDraw

    width, height = (int(x) for x in display.split("_")[1].split("x"))

    class CapturingRenderer(Renderer):
        frames: list = []

        @classmethod
        def configure_instance(cls):
            renderer = cls.__new__(cls)
            cls._instance = renderer
            renderer.canvas_width = width
            renderer.canvas_height = height
            renderer.display_type = display.split("_")[0]
            renderer.disp = MagicMock()
            renderer.canvas = Image.new("RGB", (width, height))
            renderer.draw = ImageDraw.Draw(renderer.canvas)
            renderer.render_count = 0
            renderer.frames = []

        @property
        def is_screenshot_generator(self) -> bool:
            # the upstream then skips what only a device does (a restart, a splash pause)
            return True

        def show_image(self, image=None, alpha_overlay=None, show_direct=False, is_background_thread=False, **_kw):
            if is_background_thread:
                return
            # a thread of the screen (the pulsing edge of a warning) draws frames no key
            # led to: they are not the journey's
            if threading.current_thread() is not threading.main_thread():
                if image is not None:
                    self.canvas.paste(image.convert("RGB"), (0, 0))
                return
            if image is not None:
                if alpha_overlay is not None:
                    image = Image.alpha_composite(image.convert("RGBA"), alpha_overlay)
                self.canvas.paste(image.convert("RGB"), (0, 0))
            buf = io.BytesIO()
            self.canvas.save(buf, format="PNG")
            buttons = _state.get("buttons")
            played = buttons.get_instance().log if buttons else []
            pos = _state["buttons"].get_instance().pos if _state.get("buttons") else 0
            if _state.get("frames_since_key", 0) >= int(_state.get("max_frames", 200)):
                raise _stop_class()("the screen drew more frames than a key explains: a screen that does not ask for a key")
            _state["frames_since_key"] = _state.get("frames_since_key", 0) + 1
            screen = _state.get("current_screen")
            # the frames a key led to: the last one is what the key came to
            if self.frames and self.frames[-1]["keys_played"] == pos and self.frames[-1]["key"] == (played[-1] if played else None):
                self.frames.pop()
            # The screens that wait for the device to go off or to restart never return
            # (the device does it): once one of them has drawn, the journey is at its end.
            if (
                threading.current_thread() is threading.main_thread()
                and screen is not None
                and type(screen).__name__ in ("PowerOffScreen", "RestartScreen", "PowerOffNotRequiredScreen", "RestartNotRequiredScreen")
            ):
                raise _stop_class()("the device waits for the power: the journey ends here")
            self.frames.append(
                {
                    "png": buf.getvalue(),
                    # read now: the screen goes on changing after it drew this frame
                    "semantics": screen_semantics(screen) if screen is not None else {"screen": None},
                    # the View the controller is running, read now (it changes with the next key)
                    "view": _state.get("current_view"),
                    "screen_id": id(screen),
                    "key": played[-1] if played else None,
                    "keys_played": buttons.get_instance().pos if buttons else 0,
                }
            )
            self.render_count += 1

        def show_image_pan(self, image, start_x, start_y, end_x, end_y, rate, alpha_overlay=None):
            crop = image.crop((end_x, end_y, end_x + self.canvas_width, end_y + self.canvas_height))
            self.show_image(crop)

        def display_blank_screen(self):
            # The controller clears the screen on its way out (controller.py: `finally`):
            # that is not a frame of the journey, and must not replace the last one a key
            # drew.
            ImageDraw.Draw(self.canvas).rectangle((0, 0, self.canvas_width, self.canvas_height), outline=0, fill=0)

    Renderer.configure_instance = classmethod(lambda cls: CapturingRenderer.configure_instance())
    Renderer.get_instance = classmethod(lambda cls: CapturingRenderer._instance)
    CapturingRenderer.configure_instance()
    _state["renderer"] = CapturingRenderer
    return CapturingRenderer


def _install_screen_capture():
    """Every screen that displays itself is one step of the journey: it is recorded as it
    starts to display (the screen object, the key that led to it, the frame it is about to
    draw), and its semantics are read from the object once the journey is over."""
    from seedsigner.gui.screens.screen import BaseScreen

    if getattr(BaseScreen.display, "_ssref", False):
        return
    original = BaseScreen.display

    def display(self):
        _state["current_screen"] = self
        return original(self)

    display._ssref = True
    BaseScreen.display = display

    # The View that is up is the Destination the controller is running (controller.py: the
    # controller runs a Destination and puts it on the back stack only once it has run, so
    # the top of the stack is the View to go back to, never the one that is up).
    from seedsigner.views.view import Destination

    if not getattr(Destination.run, "_ssref", False):
        original_run = Destination.run

        def run(self):
            _state["current_view"] = self.View_cls.__name__ if self.View_cls is not None else "MainMenuView"
            return original_run(self)

        run._ssref = True
        Destination.run = run


# --------------------------------------------------------------------------------------
# Semantics: what the live Screen object says, never what the pixels show.
# --------------------------------------------------------------------------------------
def _label_of(button):
    from seedsigner.gui.screens.screen import ButtonOption

    if isinstance(button, ButtonOption):
        return button.button_label
    return getattr(button, "text", None) or getattr(button, "button_label", None) or str(button)


def screen_semantics(screen) -> dict:
    out = {"screen": type(screen).__name__}
    for attr in ("title", "status_headline", "info_text", "instructions_text", "bottom_hint"):
        v = getattr(screen, attr, None)
        if isinstance(v, (str, int, float)) and v:
            out[attr] = v
    text = getattr(screen, "text", None)
    if isinstance(text, str) and text:
        out["text"] = text
    elif text is not None:
        try:
            out["text"] = "".join(str(t) for t in text)
        except Exception:
            pass
    buttons = getattr(screen, "button_data", None)
    if isinstance(buttons, (list, tuple)):
        out["buttons"] = [_label_of(b) for b in buttons]
    top_nav = getattr(screen, "top_nav", None)
    if top_nav is not None:
        out["top_nav"] = {
            # the screens of a keyboard say it with `is_input_in_top_nav`, the others with
            # `TopNav.is_selected` (the back button they highlight)
            "selected": bool(getattr(top_nav, "is_selected", False)) or bool(getattr(screen, "is_input_in_top_nav", False)),
            "back": bool(getattr(top_nav, "show_back_button", False)),
            "power": bool(getattr(top_nav, "show_power_button", False)),
        }
    for attr in ("selected_button", "selected_possible_words_index", "selected_button_num"):
        v = getattr(screen, attr, None)
        if isinstance(v, int):
            out[attr] = v
    if hasattr(screen, "possible_words"):
        out["possible_words"] = list(screen.possible_words)[:32]
        out["possible_alphabet"] = "".join(getattr(screen, "possible_alphabet", []) or "")
        out["letters"] = "".join(str(c) for c in getattr(screen, "letters", [])).strip()
        out["letters_len"] = len(out["letters"])
        del out["letters"]  # the letters typed are the secret being typed
    user_input = getattr(screen, "user_input", None)
    if isinstance(user_input, str):
        out["user_input_len"] = len(user_input)
    cur_text = getattr(getattr(screen, "text_entry_display", None), "cur_text", None)
    if isinstance(cur_text, str):
        out["entry_len"] = len(cur_text.strip())
    return out


# --------------------------------------------------------------------------------------
# Running a story
# --------------------------------------------------------------------------------------
@dataclass
class Result:
    name: str
    steps: list = field(default_factory=list)
    error: str | None = None
    keys_played: int = 0
    frames: int = 0


def run_story(story: dict, out_dir: str) -> Result:
    from seedsigner.controller import Controller
    from seedsigner.gui.screens.screen import BaseScreen
    from seedsigner.models.settings import Settings, SettingsConstants
    from seedsigner.models.settings_definition import SettingsDefinition

    name = story["name"]
    settings_cfg = story.get("settings", {})
    display = settings_cfg.get("display", "st7789_240x240")
    Renderer = _install_renderer(display)
    Buttons, Constants = _install_buttons()
    result = Result(name=name)

    # a clean device: the settings and the controller start over, as in tests/base.py
    Settings._instance = None
    Controller._instance = None
    Controller.configure_instance()
    settings = Settings.get_instance()
    # the settings a story sets, by the names the Settings screen shows
    for label, value in (settings_cfg.get("set") or {}).items():
        if label == "Bitcoin network":
            settings.set_value(
                SettingsConstants.SETTING__NETWORK,
                {"Mainnet": SettingsConstants.MAINNET, "Testnet": SettingsConstants.TESTNET, "Regtest": SettingsConstants.REGTEST}[value],
            )
        elif label == "BIP-39 passphrase":
            settings.set_value(
                SettingsConstants.SETTING__PASSPHRASE,
                {"Enabled": SettingsConstants.OPTION__ENABLED, "Disabled": SettingsConstants.OPTION__DISABLED, "Required": SettingsConstants.OPTION__REQUIRED}[value],
            )
        else:
            raise JourneyError(f"{name}: the executor cannot set the setting {label!r}")
    # Every story starts where a boot starts: the storage and the settings are made anew
    # (controller.py:72-74 makes the storage at boot), so that a story never sees what a
    # story before it left (a pending mnemonic, a setting changed).
    from seedsigner.models.settings import Settings
    from seedsigner.models.seed_storage import SeedStorage

    # The upstream keeps its settings in a file next to where it runs and reads it back at
    # the next start (settings.py:30-37): the executor names a file of its own per story,
    # so that a story never starts from what a story before it changed.
    import tempfile

    Settings.SETTINGS_FILENAME = os.path.join(tempfile.gettempdir(), f"ssref-settings-{name}.json")
    if os.path.exists(Settings.SETTINGS_FILENAME):
        os.remove(Settings.SETTINGS_FILENAME)
    Settings._instance = None
    Controller.get_instance()._storage = SeedStorage()
    # seeds the story starts with, loaded as the entry of a mnemonic loads them
    storage = Controller.get_instance().storage
    for words in story.get("seeds", []):
        split = words.split()
        storage.init_pending_mnemonic(len(split))
        for index, word in enumerate(split):
            storage.update_pending_mnemonic(word, index)
        storage.convert_pending_mnemonic_to_pending_seed()
        storage.finalize_pending_seed()
    Controller.get_instance().resume_main_flow = None

    buttons = Buttons.get_instance()
    # the names a story uses: UP, DOWN, LEFT, RIGHT, PRESS (the joystick), KEY1, KEY2, KEY3
    names = [k for k in vars(Constants) if k.startswith("KEY") and not k.startswith("KEYS")]
    key_values = {(k[4:] if k.startswith("KEY_") else k): getattr(Constants, k) for k in names}
    script = []
    for k in story["keys"]:
        if k not in key_values:
            raise JourneyError(f"{name}: {k} is no button")
        script.append(key_values[k])
    buttons.script = script
    buttons.pos = 0
    buttons.log = []

    _state["key_names"] = {v: k for k, v in key_values.items()}
    _state["frames_since_key"] = 0
    renderer = Renderer.get_instance()
    renderer.frames = []
    controller = Controller.get_instance()
    _state["controller"] = controller
    _install_screen_capture()
    # A journey has a wall-clock limit: a screen that waits for hardware the executor does
    # not have (the camera's live preview, the power) never asks for a key, and no rule of
    # the executor can tell it from a screen that is only slow. The frames drawn so far
    # are kept and the journey is recorded as ended by the limit.
    import signal

    def _timed_out(_signum, _frame):
        raise JourneyError("ended by the time limit: a screen that waits for hardware the executor does not have")

    signal.signal(signal.SIGALRM, _timed_out)
    signal.setitimer(signal.ITIMER_REAL, 15)
    try:
        controller.start()
    except JourneyComplete:
        pass
    except JourneyError as e:
        result.error = str(e)
    except Exception as e:  # noqa: BLE001
        import traceback

        result.error = f"{type(e).__name__}: {e}"
        result.traceback = traceback.format_exc()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    result.keys_played = buttons.pos
    result.frames = len(renderer.frames)
    # one step per frame the upstream drew that a key led to (the frames before the first
    # key are the screens of the boot), with what the screen that was displaying said at
    # that moment and the frame itself
    for at, frame in enumerate(renderer.frames):
        step = {"key": frame["key"], "keys_played": frame["keys_played"], "view": frame.get("view"), **frame["semantics"]}
        path = os.path.join(out_dir, f"{name}-{at:02d}.png")
        with open(path, "wb") as f:
            f.write(frame["png"])
        step["frame"] = os.path.basename(path)
        result.steps.append(step)
    return result


def _quiet_threads():
    # The threads of a screen that waits for hardware the executor does not have raise
    # where they are (the camera's live preview): their tracebacks are not the journey's.
    import threading

    threading.excepthook = lambda _args: None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", required=True, help="the src/ of the pinned SeedSigner checkout")
    ap.add_argument("--stories", required=True, help="a story JSON file or a directory of them")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pin", default=PINNED_COMMIT, help="the commit the checkout is expected to be at")
    ap.add_argument("--check-pin", action="store_true", help="fail if the checkout is not at --pin")
    args = ap.parse_args(argv)
    root = os.path.abspath(os.path.join(args.upstream, ".."))
    if args.check_pin:
        import subprocess

        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head != args.pin:
            print(f"the checkout is at {head}, not the pinned {args.pin}", file=sys.stderr)
            return 2
    bootstrap(args.upstream)
    _install_clock()
    _quiet_threads()
    os.makedirs(args.out, exist_ok=True)
    files = (
        [args.stories]
        if os.path.isfile(args.stories)
        else sorted(os.path.join(args.stories, f) for f in os.listdir(args.stories) if f.endswith(".json"))
    )
    summary = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            story = json.load(f)
        if "stories" in story:
            stories = story["stories"]
        else:
            stories = [story]
        for one in stories:
            try:
                result = run_story(one, args.out)
                data = {
                    "name": result.name,
                    "upstream_commit": args.pin,
                    "keys_played": result.keys_played,
                    "frames": result.frames,
                    "error": result.error,
                    "traceback": getattr(result, "traceback", None),
                    "steps": result.steps,
                }
            except Exception as e:  # noqa: BLE001
                import traceback

                data = {"name": one.get("name", os.path.basename(path)), "upstream_commit": args.pin, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc(), "steps": []}
            with open(os.path.join(args.out, f"{data['name']}.json"), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, ensure_ascii=False)
            summary.append((data["name"], len(data["steps"]), data["error"]))
            print(f"{data['name']}: {len(data['steps'])} steps, {data.get('keys_played', 0)} keys{'' if not data['error'] else ' ERROR ' + data['error']}")
    return 0 if all(e is None for _, _, e in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
