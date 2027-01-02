#!/usr/bin/env python3
"""The Krux oracle: the actual upstream application (selfcustody/krux, the pinned checkout)
run live, headlessly and deterministically, on the console protocol of `specte-device`
(`console.py` holds the wallet-independent half; `ORACLE-PROTOCOL.md` is the contract).

    <krux>/.venv/bin/python tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux <checkout>

WHAT RUNS. The scaffold of `tools/krux/ref.py` (`krux_scaffold.py`): the real `src/boot.py`
under the mocks of the upstream's own simulator, a virtual clock, storage empty and new
(no setting, no mnemonic, no acknowledgment of another run), the display's calls recorded.
`DISPLAY` names a virtual display (Xvfb) when there is one; with none, `SDL_VIDEODRIVER=dummy`
in the environment gives the same screens without X (measured 2027-01-02: the protocol streams
of 19 journeys byte-identical). With neither, `pg.display.set_mode` fails.

THE INPUT. `Input.wait_for_button`, `wait_for_fastnav_button` and `wait_for_release` are
replaced, as the story mode replaces them; and the upstream's wait for the camera
(`Camera.snapshot`, which `QRCodeCapture.qr_capture_loop` calls in a loop of its own that
polls the raw events) is a wait too. Where the upstream waits, the oracle STOPS its
thread, shows the screen, and takes the next command of the console:

- `button`/`key` take both namings (the upstream's `BUTTON_A|B|C`, `LONG_A|B|C`; the
  device's `PRESS`, `KEY1`, `KEY2`, `PRESS_LONG`, `KEY1_LONG`, `KEY2_LONG`) and return what
  the upstream's own `_detect_press_type` would (`input.py:259`): the first press of a
  button after a touch only wakes the buttons (`ACTIVATING_BUTTONS`), a long press is
  ENTER→SWIPE_LEFT, PAGE→FAST_FORWARD, PAGE_PREV→FAST_BACKWARD;
- `click`/`tap` are a touch: the point goes through the upstream's own `Touch.valid_position`
  and `Touch._store_points` (`touch.py:94,188`), which compute the index from the regions
  the page set; `BUTTON_TOUCH` is returned and the buttons are put to sleep, as
  `_handle_touch_input` does (`input.py:309-321`). The point is in the frame of the
  upstream's regions: x in [0, 320), y in [0, 480) on the Amigo, the frame of the draw
  calls, not the mirrored frame its panel draws in;
- a non-blocking wait (`block=False`: a menu waits `screensaver_time` minutes, an animated
  QR code 300 ms a frame) is a wait too: the upstream's `_wait_for_press` checks the events
  at every step of it (`input.py:229-246`), so a press that comes inside the window is
  taken there. Time does not pass while the oracle is stopped: the virtual clock moves only
  between an input and the next wait (a screensaver never starts by itself);
- `type`/`text` and `digits` touch the keys of the keypad that is up
  (`Page.capture_from_keypad`), one a letter, as a finger would (`touch_to_physical`,
  `keypads.py:256`), then `Go`; the upstream's own auto-Go may end the capture before;
- `mnemonic` loads a key by the upstream's own ways: at a menu, it touches "Load Mnemonic"
  then "QR Code" and hands the camera ONE frame holding the code of the words (the words
  separated by spaces, which `load_key_from_qr_code` splits: `mnemonic_loader.py:313`); at
  the entry by words (`_load_key_from_keypad`) it types every word on the keypad and
  answers the upstream's prompts (Proceed?, the confirmation of each word, Done?) with a
  touch on Yes, or on No when words remain; in an open scan it hands the frame over;
- `qr`/`scan` hand ONE frame to the camera while a scan is open: `frame` is the TEXT of the
  code (as the Rust console takes it), encoded as the upstream's own mock encodes for the
  panel (pyqrcode, error L) into a 320×240 image, which the simulator's `sensor` mock
  decodes with pyzbar exactly as it decodes the images of its sequences;
- `pin` is refused: the device has no PIN. (The upstream has a gate at boot, the TC code
  (`boot.py:63`, `tc_code_verification.py`), that exists only once a code is stored in the
  flash and `security.boot_flash_hash` is on: not on a device with empty storage.)

THE SCREEN object is read from the live objects at the moment the upstream waits: the
frames of the app thread say the page (a `Page` of `krux.pages`) and the widget
(`Menu.run_loop`, `Page.prompt`, `Page.capture_from_keypad`, `MnemonicEditor.edit`,
`QRCodeCapture.qr_capture_loop`, `Page.display_qr_codes`); `labels` are the texts of the
display's record since the input before; `buttons` the rows a touch chooses; `note` where
the cursor is; `oracle` the rest. The letters typed on a keypad are never in it: the
scaffold masks the buffer of every keypad header, exactly.

THE LIMITS. One input a command; no swipe (the upstream's `SWIPE_*` come from a touch's
travel; `LONG_A|B|C` are the buttons' long presses); a long press inside an open scan is
the press of the same button (the capture loop reads the raw events: every button leaves
it); the card slot has no card (`SDHandler` fails), the hardware-wallet slot, the printer
and the light are not on this device (the Amigo); a frame is one whole code (an animated QR
is fed a frame a part, each its own `scan`).
"""

import argparse
import hashlib
import json
import os
import queue
import re
import sys
import threading

sys.dont_write_bytecode = True

import console  # noqa: E402
import krux_scaffold as scaffold  # noqa: E402

FRONTEND = "krux"
UPSTREAM = ("BUTTON_A", "BUTTON_B", "BUTTON_C", "LONG_A", "LONG_B", "LONG_C")
# the names of the device's keys (rust/board/device/tests/krux_stories.rs) and the buttons
# of the upstream they are
DEVICE_NAMES = {
    "PRESS": "BUTTON_A",
    "KEY1": "BUTTON_B",
    "KEY2": "BUTTON_C",
    "PRESS_LONG": "LONG_A",
    "KEY1_LONG": "LONG_B",
    "KEY2_LONG": "LONG_C",
}
DEFAULT_SETTINGS = {"i18n": {"locale": "en-US"}}
# the upstream's networks are "main" and "test" (`krux/krux_settings.py:144`): a regtest
# wallet is derived on the test network
NETWORKS = {"main": "main", "testnet": "test", "regtest": "test"}
NO_PIN = "the Krux device takes no PIN"
NO_SCAN = "no scan is open"
WIDGETS = ("menu", "capture", "prompt", "editor", "scan", "qrs")


def add_arguments(parser):
    """The options of the Krux oracle (the console adds `<network>`, `--frontend`,
    `--out` and `--name`)."""
    parser.add_argument("--krux", required=True, help="the checkout of selfcustody/krux at its pin (v26.11.0), its submodules initialised")
    parser.add_argument("--settings", default=None, type=settings_of, help='the settings object of the upstream (settings.json) as JSON, or @<file>; default {"i18n": {"locale": "en-US"}}')
    parser.add_argument("--acknowledged", default="true", choices=["true", "false"], help="whether the disclaimer of this version is acknowledged already (default: true)")


def build(args):
    """The adapter the console serves (console.main calls it)."""
    return KruxOracle(args)


def settings_of(text):
    """The `--settings` option: JSON, or @<file>; the default when absent."""
    if text is None:
        return json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        if text.startswith("@"):
            with open(os.path.abspath(text[1:]), encoding="utf-8") as f:
                value = json.load(f)
        else:
            value = json.loads(text)
    except (ValueError, OSError) as e:
        raise argparse.ArgumentTypeError("%s" % e)
    if not isinstance(value, dict):
        raise argparse.ArgumentTypeError("not an object")
    return value


def norm(label):
    """A label as it is matched: without the arrow a menu puts before Back, one case."""
    s = (label or "").strip()
    while s[:1] in ("<", "«", "‹"):
        s = s[1:].strip()
    return s.casefold()


def sha256_of(draws):
    """The hash of the canonical JSON of a draw record."""
    return hashlib.sha256(json.dumps(draws, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def qr_frame(text, width=320, height=240):
    """A camera frame (width×height, BGR, as `cv2.imread` gives the simulator's sequences)
    holding the QR code of `text`, encoded as the upstream's own mock encodes for the
    panel (`simulator/kruxsim/mocks/qrcode.py`: pyqrcode, error L)."""
    import numpy as np
    import pyqrcode

    code = pyqrcode.create(text, error="L", mode="binary")
    rows = [row for row in code.text(quiet_zone=4).split("\n") if row]
    scale = max(min(width, height) // len(rows), 1)
    size = len(rows) * scale
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    left, top = (width - size) // 2, (height - size) // 2
    for y, row in enumerate(rows):
        for x, cell in enumerate(row):
            if cell == "1":
                image[top + y * scale:top + (y + 1) * scale, left + x * scale:left + (x + 1) * scale] = 0
    return image


class Refused(Exception):
    """A command the upstream cannot take where it waits: the text is the ack's error."""


# --------------------------------------------------------------------------- the frames
class At:
    """One frame of the app thread: where it is (module, qualified name), its `self`, and
    what it is to the screen: a page, or one of the widgets that wait for the input."""

    __slots__ = ("frame", "module", "qual", "name", "self", "kind")

    def __init__(self, frame, page_cls):
        self.frame = frame
        code = frame.f_code
        self.module = frame.f_globals.get("__name__", "")
        qual = getattr(code, "co_qualname", None) or code.co_name
        # a function the upstream nests in a method (`SettingsPage.namespace`): its class
        # and its name, without the scope marker
        self.qual = qual.replace(".<locals>.", ".")
        self.name = code.co_name
        self.self = frame.f_locals.get("self")
        cls = type(self.self) if self.self is not None else None
        in_pages = self.module == "krux.pages" or self.module.startswith("krux.pages.") or self.module.startswith("krux.views")
        is_page = self.self is not None and isinstance(self.self, page_cls)
        self.kind = None
        if not in_pages:
            return
        if self.name == "run_loop" and cls is not None and cls.__name__ == "Menu":
            self.kind = "menu"
        elif self.name == "capture_from_keypad" and is_page:
            self.kind = "capture"
        elif self.name in ("prompt", "esc_prompt") and is_page:
            self.kind = "prompt"
        elif self.name == "edit" and cls is not None and cls.__name__ == "MnemonicEditor":
            self.kind = "editor"
        elif self.name == "qr_capture_loop":
            self.kind = "scan"
        elif self.name == "display_qr_codes" and is_page:
            self.kind = "qrs"
        elif is_page:
            self.kind = "page"
        else:
            self.kind = "fn"

    def local(self, name, default=None):
        return self.frame.f_locals.get(name, default)


def chain(start, page_cls):
    """The frames of the app thread from `start` (a frame of the upstream) out to the
    thread's root, without the oracle's own (`krux_scaffold`, this module)."""
    out = []
    frame = start
    while frame is not None:
        module = frame.f_globals.get("__name__", "")
        if module in (__name__, "krux_scaffold", "console"):
            if out:
                break
            frame = frame.f_back
            continue
        out.append(At(frame, page_cls))
        frame = frame.f_back
    return out


class Observation:
    """What the app thread shows and holds where it waits (the app thread alone builds it)."""

    def __init__(self, live, site):
        self.site = site
        self.chain = chain(site.frame, live.page_cls)
        self.scan = site.kind == "scan"
        self.draws = live.record.screen()
        self.texts = [d["text"] for d in self.draws if d["op"] == "text"]
        self.index = next((i for i, at in enumerate(self.chain) if at.kind is not None), None)
        self.site_at = self.chain[self.index] if self.index is not None else None
        self.page_at = next((at for at in self.chain[self.index:] if at.kind in ("page", "fn")), None) if self.index is not None else None

    def has(self, name):
        """Whether a function of the upstream named so is on the stack."""
        return any(at.name == name for at in self.chain)

    def at(self, kind):
        """The nearest frame of a kind, or None."""
        return next((at for at in self.chain if at.kind == kind), None)

    @property
    def kind(self):
        return self.site_at.kind if self.site_at is not None else None


# --------------------------------------------------------------------------- the adapter
class KruxOracle:
    frontend = FRONTEND

    def __init__(self, args):
        self.krux = os.path.abspath(args.krux)
        if not os.path.isfile(os.path.join(self.krux, "src", "boot.py")):
            sys.stderr.write("error: --krux: %s is no checkout of selfcustody/krux (no src/boot.py)\n" % self.krux)
            raise SystemExit(2)
        # (argparse applies a `type` only to a value given: the default is had here)
        self.settings = args.settings if args.settings is not None else settings_of(None)
        self.acknowledged = args.acknowledged == "true"
        network = NETWORKS.get(args.network)
        if network is not None:
            self.settings.setdefault("wallet", {})["network"] = network
        self.out = os.path.abspath(args.out) if args.out else None
        self.name = args.name or "krux-live"
        self.live = None
        self.sf = None
        self._stop = None

    # the adapter of console.py
    def start(self):
        sf = scaffold.Scaffold(self.krux)
        self.sf = sf
        sf.enter()
        sf.new_storage(self.acknowledged, self.settings)
        sf.install_record()
        sf.no_card()
        self.live = LiveInput(self, sf)
        sf.install_input(self.live.wait)
        sf.install_masking(strict=True)
        self.live.install()
        _, self._stop = sf.start(self.live.boot)

    def apply(self, cmd):
        self.live.commands.put(cmd)

    def poll_event(self):
        try:
            return self.live.events.get_nowait()
        except queue.Empty:
            return None

    def close(self, code):
        live, sf = self.live, self.sf
        if live is not None:
            live.how = live.how or "closed"
            live.settle()
            if self.out:
                sf.write_recording(
                    os.path.join(self.out, self.name + ".json"),
                    self.name,
                    live.steps,
                    extra={"frontend": FRONTEND, "ended": live.how, "commands": live.answered},
                )
        if self._stop is not None:
            self._stop.set()
        if sf is not None and sf.pg is not None:
            try:
                sf.pg.quit()
            except Exception:  # noqa: BLE001
                pass


class WaitSite:
    """The upstream at `Input.wait_for_button` (either of the two replaced waits)."""

    kind = "wait"

    def __init__(self, live, inp, block, wait_duration, frame):
        self.live = live
        self.inp = inp
        self.block = block
        self.wait_duration = wait_duration
        self.frame = frame

    def deliver(self, delivery):
        return self.live.deliver_wait(self, delivery)


class ScanSite:
    """The upstream at `Camera.snapshot`: a scan is open."""

    kind = "scan"

    def __init__(self, live, camera, frame):
        self.live = live
        self.camera = camera
        self.frame = frame

    def deliver(self, delivery):
        return self.live.deliver_scan(self, delivery)


class LiveInput:
    """The app thread's side: where the upstream waits, it stops and takes a command."""

    def __init__(self, oracle, sf):
        self.oracle = oracle
        self.sf = sf
        self.record = sf.record
        self.commands = queue.Queue()   # the console → the app: a command, or None to close
        self.events = queue.Queue()     # the app → the console (the events of console.py)
        self.script = None              # the generator of a command that takes many inputs
        self.script_fresh = False       # its first delivery is had by next(), not send()
        self.observation = None
        self.steps = []                 # the recording: one entry an input
        self.last = None
        self.answered = 0
        self.mark = None                # the command the next input takes belongs to
        self.how = None
        self.power = None
        self.page_cls = None
        self.t = None
        self.idle = 0
        self.buttons_control = None
        self.touch_control = None
        self.executor = None
        self.snapshot = None
        self.blank = None
        self._wordlist = None
        self._previous = None           # the last screen shown
        self.last_page = None           # the qualname of the page the last input was taken on

    # ---- the installation (the main thread, after the mocks, before the app thread)
    def install(self):
        from krux.camera import Camera
        from krux.krux_settings import t
        from krux.pages import Page
        from krux.power import PowerManager
        from krux.touch import IDLE
        import kruxsim.mocks.buttons as buttons_mock
        import kruxsim.mocks.ft6x36 as touch_mock
        import kruxsim.mocks.sensor as sensor_mock

        self.page_cls, self.t, self.idle = Page, t, IDLE
        self.buttons_control = buttons_mock.buttons_control
        self.touch_control = touch_mock.touch_control
        # the camera mock builds its frames from `sequence_executor.camera_image`
        # (`kruxsim/mocks/sensor.py:103-127`), as for the simulator's own sequences
        self.executor = type("Executor", (), {"camera_image": None})()
        sensor_mock.sequence_executor = self.executor
        self.snapshot = Camera.snapshot

        def snapshot(camera):
            return self.camera_snapshot(camera)

        Camera.snapshot = snapshot   # a plain function: it binds to the camera instance
        # the upstream ends its run by `power_manager.shutdown()` or `.reboot()`
        # (`krux/power.py:90-101`): the frames of that moment name the last screen
        for name in ("shutdown", "reboot"):
            original = getattr(PowerManager, name)

            def wrap(pm, _name=name, _original=original):
                self.power = (_name, chain(sys._getframe(1), self.page_cls))
                return _original(pm)

            setattr(PowerManager, name, wrap)

    # ---- the app thread
    def boot(self):
        self.sf.boot(self.ended, catch_exit=True)

    def ended(self, how, error):
        self.how = how
        self.settle()
        self.events.put({"event": "end", "how": how, "error": error, "screen": self.final_screen()})

    def settle(self):
        """The draws of the last input are what stands when the run stops."""
        if self.last is not None and not self.last["draws"]:
            self.last["draws"] = self.record.screen()

    def wait(self, inp, block=True, wait_duration=None):
        # frame 0 is this function, 1 the replaced `wait_for_button` of the scaffold
        return self.park(WaitSite(self, inp, block, wait_duration, sys._getframe(2)))

    def camera_snapshot(self, camera):
        return self.park(ScanSite(self, camera, sys._getframe(1)))

    def park(self, site):
        """Stop the app thread where the upstream waits; take the next command; deliver it
        (at once, or through the generator of a command that takes many inputs: the
        generator receives the observation of each new place the upstream stops at, and
        yields one delivery for each)."""
        announce = True
        obs = Observation(self, site)
        self.observation = obs
        while True:
            obs = self.observation
            if self.script is not None:
                try:
                    if self.script_fresh:
                        delivery, self.script_fresh = next(self.script), False
                    else:
                        delivery = self.script.send(obs)
                except StopIteration:
                    self.script = None
                    continue
                except Refused as e:
                    self.script = None
                    self.events.put({"event": "refused", "error": str(e)})
                    announce = False
                    continue
                if not (isinstance(delivery, tuple) and len(delivery) == 3):
                    self.script = None
                    raise RuntimeError("a script yields (kind, payload, index): %r" % (delivery,))
                try:
                    return site.deliver(delivery)
                except Refused as e:
                    self.script = None
                    self.events.put({"event": "refused", "error": str(e)})
                    announce = False
                except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                    self.script = None
                    self.oracle_failed(e)
                    announce = False
                continue
            screen = self.screen_of(obs)
            if self.last is not None and not self.last["draws"]:
                self.last["draws"] = obs.draws
            if obs.page_at is not None:
                self.last_page = obs.page_at.qual
            self._previous = screen
            if announce:
                self.events.put({"event": "state", "screen": screen})
            else:
                # a command was refused half-way and the screen changed since the one
                # shown: the console keeps it, without showing it (a `screen` command
                # answers with it)
                self.events.put({"event": "state", "screen": screen, "quiet": True})
            cmd = self.commands.get()
            if cmd is None:
                raise SystemExit  # the console closed: nothing more is announced
            self.answered += 1
            self.mark = cmd
            try:
                planned = self.plan(cmd, obs)
            except Refused as e:
                self.mark = None
                self.events.put({"event": "refused", "error": str(e)})
                announce = False
                continue
            except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                self.mark = None
                self.oracle_failed(e)
                announce = False
                continue
            if hasattr(planned, "send"):
                self.script, self.script_fresh = planned, True
                announce = True
                continue
            try:
                return site.deliver(planned)
            except Refused as e:
                self.mark = None
                self.events.put({"event": "refused", "error": str(e)})
                announce = False
            except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                self.mark = None
                self.oracle_failed(e)
                announce = False

    def oracle_failed(self, error):
        """An exception of the oracle's own while taking a command: said on stderr with
        its trace, answered as a refusal (the upstream still waits where it did)."""
        import traceback

        traceback.print_exc()
        self.events.put({"event": "refused", "error": "the oracle failed: %s: %s" % (type(error).__name__, error)})

    # ---- the commands (the app thread, where the upstream waits)
    def plan(self, cmd, obs):
        """A delivery `("button"|"touch"|"frame", payload, index)`, or the generator of a
        command that takes many inputs; `Refused` when the upstream cannot take it here."""
        kind = cmd["cmd"]
        if kind in ("button", "key"):
            self.upstream_of(cmd["value"])  # the name is checked before anything is touched
            return ("button", cmd["value"], None)
        if kind == "tap":
            return ("touch", (cmd["x"], cmd["y"]), None)
        if kind == "click":
            point, index = self.click_point(obs, cmd["text"])
            return ("touch", point, index)
        if kind in ("type", "text", "digits"):
            return self.type_script(cmd, digits=(kind == "digits"))
        if kind == "mnemonic":
            return self.mnemonic_script(cmd)
        if kind in ("qr", "scan"):
            if not obs.scan:
                raise Refused(NO_SCAN)
            try:
                qr_frame(cmd["frame"])
            except Exception as e:  # noqa: BLE001 - the encoder's own words
                raise Refused("the frame makes no QR code: %s" % e)
            return ("frame", cmd["frame"], None)
        if kind == "pin":
            raise Refused(NO_PIN)
        raise Refused("unknown command")

    # ---- the deliveries
    def deliver_wait(self, site, delivery):
        kind, payload, index = delivery
        if kind == "button":
            code = self.press(site.inp, payload)
            self.step({"k": self.upstream_of(payload)})
            return code
        if kind == "touch":
            self.touch(site.inp, payload, index)
            self.step({"tap": [int(payload[0]), int(payload[1])]})
            return scaffold.BUTTON_TOUCH
        raise Refused(NO_SCAN)

    def deliver_scan(self, site, delivery):
        import numpy as np

        kind, payload, index = delivery
        if kind == "frame":
            self.executor.camera_image = qr_frame(payload)
            self.step({"qr": payload})
        elif kind == "button":
            # as the simulator's pump does on a key: the event flag the capture loop reads
            upstream = self.upstream_of(payload)
            flag = {"BUTTON_A": "enter_event_flag", "LONG_A": "enter_event_flag",
                    "BUTTON_B": "page_event_flag", "LONG_B": "page_event_flag",
                    "BUTTON_C": "page_prev_event_flag", "LONG_C": "page_prev_event_flag"}[upstream]
            setattr(self.buttons_control, flag, True)
            self.step({"k": upstream})
        elif kind == "touch":
            # the touch mock: the interrupt carries the point (`touchscreen_common.py:trigger_event`)
            point = (int(payload[0]), int(payload[1]))
            self.touch_control.event_flag = True
            self.touch_control.irq_point = point
            self.step({"tap": list(point)})
        else:
            raise Refused(NO_SCAN)
        if self.executor.camera_image is None:
            # what the camera sees with nothing in front of it (the mock would hand a
            # MagicMock no code was read from: `sensor.py:108-127`)
            if self.blank is None:
                self.blank = np.zeros((240, 320, 3), dtype=np.uint8)
            self.executor.camera_image = self.blank
        return self.snapshot(site.camera)

    # ---- the primitives of the input
    def upstream_of(self, name):
        """The upstream's name of a button by either naming."""
        if name in UPSTREAM:
            return name
        upstream = DEVICE_NAMES.get(name)
        if upstream is None:
            raise Refused("`%s` is no button of the device" % name)
        return upstream

    def press(self, inp, name):
        """The code the upstream's wait returns for a button (`input.py:259-328`, as the
        story mode's `take`): the first press after a touch wakes the buttons; a long
        press is ENTER→SWIPE_LEFT (5), PAGE→FAST_FORWARD (8), PAGE_PREV→FAST_BACKWARD (9)."""
        upstream = self.upstream_of(name)
        mapped = scaffold.SHORT.get(upstream)
        if not inp.buttons_active:
            inp.buttons_active = True
            if mapped is not None:
                return scaffold.ACTIVATING_BUTTONS
        return scaffold.LONG[upstream] if mapped is None else mapped

    def touch(self, inp, point, expected=None):
        """A touch at `point`: through the upstream's own `Touch.valid_position` and
        `Touch._store_points` (`touch.py`), as `Touch.event` is before them (`:249-263`)."""
        touch = inp.touch
        if touch is None:
            raise Refused("the device has no touch panel")
        point = (int(point[0]), int(point[1]))
        # the raw axes: x along `touch.height` (320), y along `touch.width` (480)
        if not (0 <= point[0] < touch.height and 0 <= point[1] < touch.width):
            raise Refused("the touch at (%d, %d) is off the panel" % point)
        touch.state = self.idle
        if not touch.valid_position(point):
            raise Refused("the touch at (%d, %d) hits no row" % point)
        touch._store_points(point)
        if expected is not None and touch.index != expected:
            raise Refused("the touch at (%d, %d) lands on row %d, not %d" % (point[0], point[1], touch.index, expected))
        inp.buttons_active = False
        return scaffold.BUTTON_TOUCH

    def step(self, story_input):
        """An input was taken: the next entry of the recording; the display's record
        starts again, as the story mode's `take` does."""
        if self.last is not None and not self.last["draws"]:
            self.last["draws"] = self.record.screen()
        entry = {"input": story_input, "draws": []}
        if self.mark is not None:
            entry["cmd"] = self.mark
            self.mark = None
        self.steps.append(entry)
        self.last = entry
        self.record.clear()

    # ---- the points of the widgets
    def point_in(self, touch, x0, x1, y0, y1, index):
        """A point inside a cell of the upstream's regions that lands on `index`."""
        for fy in (2, 1, 3):
            for fx in (2, 1, 3):
                point = ((x0 * (4 - fx) + x1 * fx) // 4, (y0 * (4 - fy) + y1 * fy) // 4)
                if touch._extract_index(point) == index:
                    return point
        raise Refused("no touch lands on row %d" % index)

    def touch_of(self, at):
        inp = at.self.ctx.input
        if inp.touch is None:
            raise Refused("the device has no touch panel")
        return inp.touch

    def label_of(self, item):
        """The label of a row: a tuple of (label, callback) takes its label."""
        return item[0] if isinstance(item, (tuple, list)) else item

    def row_of(self, items, text):
        """The index of the row labelled `text` among `items`: exact, then as labels are
        matched; `Refused` when there is none."""
        for i, item in enumerate(items):
            if self.label_of(item) == text:
                return i
        for i, item in enumerate(items):
            if norm(self.label_of(item)) == norm(text):
                return i
        raise Refused("no row %s" % text)

    def menu_point(self, at, text):
        """`(point, index)` of the row labelled `text` in the menu `at` (a `Menu.run_loop`
        frame; the regions are those `_draw_touch_menu` set)."""
        menu = at.self
        touch = self.touch_of(at)
        view = menu.menu_view
        found = self.row_of(list(view), text)
        y = touch.y_regions
        if len(y) < found + 2:
            raise Refused("no row %s" % text)
        x = touch.x_regions
        x0, x1 = (x[0], x[1]) if len(x) >= 2 else (0, menu.ctx.display.width())
        return self.point_in(touch, x0, x1, y[found], y[found + 1], found), found

    def keypad_keys(self, pad):
        """`[(index, label, possible)]`: the keys of the keypad as `Keypad.draw_keys` draws
        them (`keypads.py:146-215`), the fixed keys `<`, `Esc`, `Go` and `More` included."""
        layout = pad.layout
        keys, out, index = pad.keys, [], 0
        for _ in layout.y_keypad_map[:-1]:
            for _ in layout.x_keypad_map[:-1]:
                label = None
                if index < len(keys):
                    label = keys[index]
                elif index == pad.del_index:
                    label = "<"
                elif index == pad.esc_index:
                    label = self.t("Esc")
                elif index == pad.go_index:
                    label = self.t("Go")
                elif pad.has_more_key() and index == pad.more_index:
                    label = pad.keysets[pad._move_keyset_index()][:3]
                if label is not None:
                    out.append((index, label, index >= len(keys) or keys[index] in pad.possible_keys))
                index += 1
        return out

    def cell(self, pad, index):
        """The centre of the cell of key `index` (`KeypadLayout`: a grid of the regions)."""
        layout = pad.layout
        width = len(layout.x_keypad_map) - 1
        col, row = index % width, index // width
        x0, x1 = layout.x_keypad_map[col], layout.x_keypad_map[col + 1]
        y0, y1 = layout.y_keypad_map[row], layout.y_keypad_map[row + 1]
        return ((x0 + x1) // 2, (y0 + y1) // 2)

    def prompt_point(self, at, yes):
        """`(point, index)` of Yes (1) or No (0) in a `Page.prompt` (`pages/__init__.py:448-533`)."""
        touch = self.touch_of(at)
        x, y = touch.x_regions, touch.y_regions
        if len(x) < 3 or len(y) < 2:
            raise Refused("the prompt is not up")
        index = 1 if yes else 0
        return self.point_in(touch, x[index], x[index + 1], y[0], y[1], index), index

    def editor_point(self, at, index):
        """`(point, index)` of the thing of touch index `index` of `MnemonicEditor.edit`
        (`mnemonic_editor.py:291-335`): `_map_words` sets two columns and 13 rows, so the
        touch index is row*2+column: the words 1-12 are even, 13-24 odd; Esc is 24 and
        Go 25 (the pad under the words), which `edit` halves into 24 and 25."""
        touch = self.touch_of(at)
        x, y = touch.x_regions, touch.y_regions
        if len(x) < 3 or len(y) < 14:
            raise Refused("the editor is not up")
        row, col = divmod(index, 2)
        return self.point_in(touch, x[col], x[col + 1], y[row], y[row + 1], index), index

    def click_point(self, obs, text):
        """`(point, index)` of the row labelled `text` where the upstream waits."""
        kind = obs.kind
        if kind == "menu":
            return self.menu_point(obs.site_at, text)
        if kind == "capture":
            pad = obs.site_at.local("pad")
            for index, label, possible in self.keypad_keys(pad):
                if label == text or norm(label) == norm(text):
                    if not possible:
                        raise Refused("no row %s: the key is faded here" % text)
                    return self.cell(pad, index), index
            raise Refused("no row %s" % text)
        if kind == "prompt":
            wanted = norm(text)
            if wanted == norm(self.t("Yes")):
                return self.prompt_point(obs.site_at, True)
            if wanted == norm(self.t("No")):
                return self.prompt_point(obs.site_at, False)
            raise Refused("no row %s" % text)
        if kind == "editor":
            editor = obs.site_at.self
            words = list(editor.current_mnemonic)
            for i, word in enumerate(words):
                row = "{:>2}. {}".format(i + 1, word)
                if text in (row, word, str(i + 1)) or norm(text) in (norm(row), norm(word)):
                    # 24 words: the words 13-24 are the odd column
                    return self.editor_point(obs.site_at, 2 * i if i < 12 else 2 * (i - 12) + 1)
            if norm(text) == norm(self.t("Esc")):
                return self.editor_point(obs.site_at, 24)
            if norm(text) == norm(self.t("Go")):
                return self.editor_point(obs.site_at, 25)
            raise Refused("no row %s" % text)
        raise Refused("no row %s" % text)

    # ---- the commands that take many inputs (generators: one yield, one delivery; the
    # next observation comes back as the value of the yield)
    def type_script(self, cmd, digits=False):
        """Touch the keys of the value on the keypad that is up, then `Go`. The upstream's
        own auto-Go may end the capture before: then the command is done."""
        cap = self.observation.at("capture")
        if cap is None:
            raise Refused("`%s` needs a keypad: none is up" % cmd["cmd"])
        first = cap.frame
        obs = self.observation
        for ch in cmd["value"]:
            if digits and ch not in "0123456789":
                raise Refused("`digits` takes digits, not %r" % ch)
            error = self.upstream_error(obs)
            if error is not None:
                raise Refused("`type` stopped: the upstream showed its error page: %s" % error)
            cap = obs.at("capture")
            if cap is None or cap.frame is not first:
                return  # the upstream ended the capture itself (its auto-Go)
            pad = cap.local("pad")
            tries = 0
            while ch not in pad.keys and pad.has_more_key() and tries <= len(pad.keysets):
                # the key is on another keyset: the "More" key turns the page
                obs = yield ("touch", self.cell(pad, pad.more_index), pad.more_index)
                tries += 1
                cap = obs.at("capture")
                if cap is None or cap.frame is not first:
                    return
                pad = cap.local("pad")
            if ch not in pad.keys:
                raise Refused("`%s` is on no keyset of this keypad" % ch)
            if ch not in pad.possible_keys:
                raise Refused("`%s` is no possible key here" % ch)
            index = pad.keys.index(ch)
            obs = yield ("touch", self.cell(pad, index), index)
        cap = obs.at("capture")
        if cap is not None and cap.frame is first:
            pad = cap.local("pad")
            yield ("touch", self.cell(pad, pad.go_index), pad.go_index)

    def upstream_error(self, obs):
        """The text of the upstream's own error page when it is the screen (`Menu._clicked_item`
        catches an exception and draws it): a script stops there and says it."""
        texts = obs.texts
        if texts and texts[0].startswith(self.t("Error:")):
            return "\n".join(texts[1:]) or texts[0]
        return None

    def wordlist(self):
        if self._wordlist is None:
            from embit.wordlists.bip39 import WORDLIST

            self._wordlist = WORDLIST
        return self._wordlist

    def type_word(self, cap, words):
        """Type the word the capture `cap` asks for (`Word N`): a letter a letter until
        the upstream's auto-Go ends the capture, or `Go` when the whole word is typed and
        the capture is still up (110 words of BIP39 are prefixes of another: measured on
        `embit`'s wordlist). Returns the last observation."""
        title = str(cap.local("title", ""))
        found = re.search(r"(\d+)\s*$", title)
        if not found:
            raise Refused("mnemonic: `%s` is no entry of a word" % title)
        number = int(found.group(1))
        if number > len(words):
            raise Refused("mnemonic: the upstream asks for word %d of %d" % (number, len(words)))
        word = words[number - 1]
        pad = cap.local("pad")
        buffer = cap.local("buffer", "")
        if not word.startswith(buffer):
            # the letters on the keypad are not said: they are the secret's
            raise Refused("mnemonic: word %d: the keypad holds %d letters that are no prefix of it" % (number, len(buffer)))
        obs = self.observation
        for ch in word[len(buffer):]:
            if ch not in pad.keys:
                raise Refused("mnemonic: `%s` is on no keyset of this keypad" % ch)
            if ch not in pad.possible_keys:
                raise Refused("mnemonic: `%s` is no possible key here" % ch)
            index = pad.keys.index(ch)
            obs = yield ("touch", self.cell(pad, index), index)
            cap = obs.at("capture")
            if cap is None or not obs.has("_load_key_from_keypad"):
                return obs  # the upstream's auto-Go ended the word
            pad = cap.local("pad")
        obs = yield ("touch", self.cell(pad, pad.go_index), pad.go_index)
        return obs

    def mnemonic_script(self, cmd):
        """Load the mnemonic by the upstream's own ways, from wherever it waits: the menu
        that leads to the camera, the open scan, or the entry by words. The script ends
        where the upstream holds the words: the review of them (`MnemonicEditor.edit`) or
        the menu of the key, unless the upstream came back to its menu without a key."""
        words = cmd["value"].split()
        if len(words) not in (12, 24):
            raise Refused("a mnemonic has 12 or 24 words, not %d" % len(words))
        wordlist = self.wordlist()
        for word in words:
            if word not in wordlist:
                raise Refused("`%s` is no BIP39 word" % word)
        phrase = " ".join(words)
        done_asked = 0
        fed = False   # the frame was handed over, or the typing began
        obs = self.observation
        for _ in range(4096):
            error = self.upstream_error(obs)
            if error is not None:
                raise Refused("mnemonic: the upstream showed its error page: %s" % error)
            if obs.scan:
                obs = yield ("frame", phrase, None)
                fed = True
            elif obs.has("_load_key_from_keypad") and not obs.has("_load_key_from_words"):
                # the entry of the words, before it hands them to `_load_key_from_words`
                # (which it calls from its own frame: the frame stays under the review)
                fed = True
                cap = obs.at("capture")
                prompt = obs.at("prompt")
                if cap is not None:
                    obs = yield from self.type_word(cap, words)
                elif prompt is not None:
                    text = str(prompt.local("text", "")).strip()
                    yes = True
                    if text == self.t("Done?").strip():
                        # Done? after the 12th word: No while words remain, Yes at the end
                        done_asked += 1
                        yes = len(words) == 12 or done_asked > 1
                    point, index = self.prompt_point(prompt, yes)
                    obs = yield ("touch", point, index)
                elif obs.site_at is not None and obs.site_at.name == "_load_key_from_keypad":
                    # a notice the entry of the words shows in its own frame (the last
                    # word of a new mnemonic): any button ends it
                    obs = yield ("button", "BUTTON_A", None)
                else:
                    raise Refused("mnemonic: the entry of the words waits in %s, where the oracle has no way" % (obs.site_at.qual if obs.site_at else "the boot"))
            elif obs.kind == "menu" and obs.has("load_key") and not obs.has("_load_key_from_words") and not obs.has("_load_key_from_keypad"):
                # the menu of the loader: "Load Mnemonic" opens the one below it, "QR Code"
                # the camera
                if fed:
                    raise Refused("mnemonic: the upstream came back to its menu without a key")
                view = obs.site_at.self.menu_view
                items = [self.label_of(item) for item in view]
                label = next((label for label in (self.t("Load Mnemonic"), self.t("QR Code")) if any(norm(item) == norm(label) for item in items)), None)
                if label is None:
                    raise Refused("mnemonic: no entry of a mnemonic is in this menu")
                point, index = self.menu_point(obs.site_at, label)
                obs = yield ("touch", point, index)
            elif not fed:
                raise Refused("mnemonic: the upstream is not where a mnemonic is entered")
            else:
                return  # the words are in: the review of them, or the menu of the key
        raise Refused("mnemonic: not entered after 4096 inputs")

    # ---- the screen object
    def texts_above(self, obs, offset):
        """The texts the record holds above `offset` (since the input before)."""
        return "\n".join(d["text"] for d in obs.draws if d["op"] == "text" and d["y"] < offset)

    def standing_above(self, offset):
        """What stands above `offset` on the panel: for every line the latest text drawn
        there since the panel was last erased, top to bottom. A menu redraws its own area
        only (`Menu.run_loop`), so its header survives an input: the record of the input
        does not."""
        lines = {}
        for y, text in self.record.standing:
            if y < offset:
                lines[y] = text
        return "\n".join(lines[y] for y in sorted(lines))

    def screen_of(self, obs):
        """The `screen` object of the protocol, from the live objects
        (`ORACLE-PROTOCOL.md`, "The screen object")."""
        t = self.t
        texts = obs.texts
        at, page, kind = obs.site_at, obs.page_at, obs.kind
        screen = {
            "event": "screen",
            "frontend": FRONTEND,
            "screen": "",
            "legacy_class": "",
            "template": "",
            "state": "",
            "title": "",
            "note": "",
            "message": "",
            "labels": texts,
            "buttons": [],
            "keys": [],
            "popup": False,
            "error": None,
        }
        oracle = {"symbol": None, "widget": None, "focus": None, "items": [], "draws": len(obs.draws), "draws_sha256": sha256_of(obs.draws)}
        buttons, keys, items = [], [], []
        poll = "camera" if obs.scan else ("block" if obs.site.block else "non-block")
        oracle["poll"] = poll
        if isinstance(obs.site, WaitSite) and obs.site.wait_duration is not None:
            oracle["wait_ms"] = obs.site.wait_duration

        if at is None:
            # not a page: the boot, or a module of the upstream without pages
            frame = obs.chain[0] if obs.chain else None
            name = "boot." + (frame.name if frame else "<module>")
            state = name
            screen.update(note="scan open" if obs.scan else "any button", message="\n".join(texts))
            oracle["symbol"] = "%s.%s" % (frame.module, frame.qual) if frame else None
        else:
            name = at.qual
            state = page.qual if page is not None else at.qual
            if page is not None and page is not at:
                state = page.qual + "/" + at.qual
            oracle["symbol"] = "%s.%s" % (page.module, page.qual) if page is not None else "%s.%s" % (at.module, at.qual)
            oracle["widget"] = type(at.self).__name__ if kind in WIDGETS and at.self is not None else None
            if kind == "menu":
                menu = at.self
                view = menu.menu_view
                selected = at.local("selected_item_index", 0)
                for item in view:
                    label = self.label_of(item)
                    entry = {"text": label}
                    if isinstance(item, (tuple, list)) and len(item) > 1 and item[1] is None:
                        entry["ina"] = True  # the upstream draws the row disabled: a touch does nothing
                    buttons.append(entry)
                items = [b["text"] for b in buttons]
                oracle["focus"] = selected
                oracle["window"] = [view.offset + 1, view.offset + len(view)]
                screen.update(note="focus=%d window=%d..%d" % (selected, view.offset + 1, view.offset + len(view)),
                              title=self.standing_above(getattr(menu, "menu_offset", 0)))
            elif kind == "capture":
                pad = at.local("pad")
                buffer = at.local("buffer", "")
                for index, label, possible in self.keypad_keys(pad):
                    entry = {"text": label, "key": True}
                    if not possible:
                        entry["ina"] = True  # the upstream draws the key faded: a touch does nothing
                    buttons.append(entry)
                keys = [b["text"] for b in buttons]
                items = list(keys)
                oracle["focus"] = pad.cur_key_index
                oracle["widget"] = type(pad).__name__
                screen.update(title=str(at.local("title", "")),
                              note="focus=%d keyset=%d typed=%d" % (pad.cur_key_index, pad.keyset_index, len(buffer)))
            elif kind == "prompt":
                answer = bool(at.local("answer", True))
                text = str(at.local("text", ""))
                buttons = [{"text": t("No")}, {"text": t("Yes")}]
                items = [b["text"] for b in buttons]
                oracle["focus"] = 1 if answer else 0
                screen.update(message=text, note="answer=%s" % ("Yes" if answer else "No"))
                first = text.lstrip().split("\n")[0].strip() if text else None
                if first and first in texts:
                    # what was drawn before the prompt on the same screen is its header
                    screen["title"] = "\n".join(texts[: texts.index(first)])
                # a prompt raised from a keypad or the editor is over it (`Page.esc_prompt`)
                screen["popup"] = any(a.kind in ("capture", "editor") for a in obs.chain[obs.index + 1:])
            elif kind == "editor":
                editor = at.self
                selected = at.local("button_index", 0)
                for i, word in enumerate(editor.current_mnemonic):
                    buttons.append({"text": "{:>2}. {}".format(i + 1, word)})
                buttons.append({"text": t("Esc")})
                buttons.append({"text": t("Go")})
                items = [b["text"] for b in buttons]
                oracle["focus"] = selected
                screen.update(title=self.texts_above(obs, getattr(editor, "header_offset", 0)),
                              note="focus=%d checksum=%s" % (selected, editor.valid_checksum))
            elif kind == "scan":
                screen.update(note="scan open", message="\n".join(texts))
            elif kind == "qrs":
                parts = at.local("num_parts", 1)
                screen.update(title=str(at.local("title", "") or ""),
                              note="any button: back; PAGE: brightness",
                              message="" if parts == 1 else "Part %d / %d" % (at.local("i", 0) + 1, parts))
                oracle["parts"] = parts
                oracle["qr"] = scaffold.QR["d"]
            else:
                screen.update(note="any button", message="\n".join(texts))
                if at.name == "show" and type(at.self).__name__ == "Disclaimer" and "index" in at.frame.f_locals:
                    screen["note"] = "page=%d" % (at.local("index") + 1)
        screen["screen"] = name
        screen["legacy_class"] = name
        screen["state"] = state
        screen["template"] = "krux." + re.sub(r"[^a-z0-9]+", ".", state.lower()).strip(".")
        buttons.extend({"text": key, "key": True} for key in keys)
        screen["buttons"] = buttons
        screen["keys"] = keys
        if texts and texts[0].startswith(t("Error:")):
            # the upstream's own error page (`Menu._clicked_item`: "Error:" and the exception)
            screen["error"] = "\n".join(texts[1:]) or texts[0]
        oracle["items"] = items
        screen["oracle"] = oracle
        return screen

    def final_screen(self):
        """The screen after the last input, when the run ended: the frames of the power
        off name it; what was drawn since the last input is its message."""
        draws = self.record.screen()
        texts = [d["text"] for d in draws if d["op"] == "text"]
        t = self.t
        name, state = "boot.end", "boot.end"
        if self.power is not None:
            how, frames = self.power
            page = next((a for a in frames if a.kind in ("page", "fn")), None)
            # the page whose way ended the run: in the frames of the call when it is a
            # page that powers off, else the page the last input was taken on (the boot
            # powers off after the page returned)
            name = page.qual if page is not None else (self.last_page or "boot.power_off")
            state = "boot.power_off" if how == "shutdown" else "boot.reboot"
        error = None
        if texts and texts[0].startswith(t("Error:")):
            error = "\n".join(texts[1:]) or texts[0]
        return {
            "event": "screen",
            "frontend": FRONTEND,
            "screen": name,
            "legacy_class": name,
            "template": "krux." + state,
            "state": state,
            "title": "",
            "note": "",
            "message": "\n".join(texts),
            "labels": texts,
            "buttons": [],
            "keys": [],
            "popup": False,
            "error": error,
            "oracle": {"symbol": None, "widget": None, "focus": None, "items": [], "draws": len(draws),
                       "draws_sha256": sha256_of(draws), "ended": self.how},
        }


def main(argv=None):
    return console.main(argv)


if __name__ == "__main__":
    sys.exit(main())
