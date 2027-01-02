#!/usr/bin/env python3
"""The SeedSigner oracle: the actual upstream application (SeedSigner/SeedSigner, the pinned
checkout) run live, headlessly and deterministically, on the console protocol of
`specte-device` (`console.py` holds the wallet-independent half; `ORACLE-PROTOCOL.md` is
the contract; `seedsigner_scaffold.py` is what runs the upstream: the mocks, the virtual
clock, the record).

    <venv>/bin/python tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner <checkout>

No display, no X, no Qt, no camera, no GPIO at any point: the renderer draws on a null
panel whose frames are recorded, `RPi.GPIO` is a fake, the camera's hardware-facing
methods are a mock that hands the frames the console brings.

THE INPUT. Every screen of the upstream waits in one place, `HardwareButtons.wait_for`
(`hardware/buttons.py:67`), replaced here; the scan screen waits in the camera
(`Camera.read_video_stream`, polled in `gui/screens/scan_screens.py:234-265`), replaced
here too. Where the upstream waits, the oracle STOPS its thread, shows the screen and
takes the next command of the console:

- `button`/`key` take the names of the device: the joystick `UP`, `DOWN`, `LEFT`, `RIGHT`,
  `PRESS` and the three keys beside it `KEY1`, `KEY2`, `KEY3` (the codes of
  `HardwareButtonsConstants`, buttons.py:169-205). In every menu the three keys are a
  click of the selected button (`KEYS__ANYCLICK`, buttons.py:205); the screens that give
  them a meaning of their own keep it (the entry of a word: KEY1/KEY3 scroll the
  candidates, KEY2 picks the highlighted one, seed_screens.py:310-329; the passphrase:
  KEY1 abc/ABC, KEY2 the other pages, KEY3 save, seed_screens.py:881-930);
- `click{text}` chooses the row a user would: the selection moves to it with the joystick
  (DOWN/UP in a list, the rows and columns of the Home grid), then PRESS; `<top>` (or
  `Back`, `arrow`, the glyph) is the arrow of the top bar: LEFT or UP from the first row
  selects it; `Save` is KEY3 on a keyboard; a candidate word of the entry is scrolled to
  and picked with KEY2. Absent: `ok:false`, `no row <text>`;
- `tap{x,y}` is refused: the device has no touch panel;
- `type`/`text` types on the keyboard that is up (`KeyboardScreen`, the passphrase): a
  letter a letter, by the joystick on the upstream's own `Keyboard` (the cursor reads
  where it is after every move), the pages of the passphrase turned with KEY1/KEY2 when
  the letter is on another; nothing is saved: `Save` is a click;
- `digits` is the same, and refuses a letter;
- `mnemonic` loads 12 or 24 BIP39 words by the upstream's own way from wherever it waits:
  at a menu it goes Seeds -> Load a seed -> "Enter N-word seed" and types every word on
  the entry (`SeedMnemonicEntryScreen`: a letter is locked with PRESS, the cursor follows
  the upstream's own auto-jump, KEY2 picks the word); in an open scan it hands the camera
  ONE frame holding the words separated by spaces (the upstream reads a mnemonic as text:
  `QRType.SEED__MNEMONIC`, decode_qr.py:275-284). It ends where the upstream holds the
  key: `SeedFinalizeView`, the fingerprint and Done;
- `qr`/`scan{frame}` hands ONE frame to the camera while a scan is open: `frame` is the
  text of the code (as the Rust console takes it), encoded as a QR code into the image the
  mock camera returns (`hex:` before it: the bytes of a binary code, a SeedQR). No scan
  open: `ok:false`, `no scan is open`;
- `pin` is refused: the device has no PIN.

THE SCREEN object is read from the live objects at the moment the upstream waits: the
View the controller runs (`View.run` is on the stack) and the screen it shows
(`view.screen`): `screen`/`legacy_class` is the View class (the name the Rust device
gives: `MainMenuView`; docs/seedsigner.md, "the screen event's `screen` is the upstream's
View class"), `state` is `<View>.<Screen>`, `title` the top bar as drawn, `note` where
the cursor is (`focus=N`, `focus=top`, and for the entry of a word what the Rust device
writes: the word, the letters, the matches, the highlight), `message` the text of the
page, `labels` every text drawn since the input before (icons excepted), `buttons` the
rows a click chooses, `keys` the keys of the keyboard that are up. The letters typed on
a keyboard are never in it: the scaffold masks the buffer where it is drawn; `note`
carries a count (`typed=N`, `N letters`). On the transaction overview, whose amounts are
drawn to temp images and not components, `message` is the page's own lines as it drew
them (masked in the record), less its title and its button — so that two transactions
are two states.

THE ENDINGS. `Power off` shows the upstream's "Just Unplug It" screen, which waits for
the user to unplug: that wait is the end of the run (exit 0, the screen is the last).
`Restart` would replace the process (`os.execv` in `RestartView.DoResetThread`): the
thread is not started, the "Restarting" screen is drawn and the run ends.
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
import seedsigner_scaffold as scaffold  # noqa: E402

FRONTEND = "seedsigner"
DEVICE = "seedsigner-pi"
BUTTONS = ("UP", "DOWN", "LEFT", "RIGHT", "PRESS", "KEY1", "KEY2", "KEY3")
TOP = "<top>"
TOP_WORDS = (TOP, "top", "back", "arrow", "left arrow")
# the mnemonic of the lab (the `TWELVE` of rust/board/device/tests/seedsigner_session.rs)
TEST_MNEMONIC = "abandon " * 11 + "about"
NO_PIN = "the SeedSigner device takes no PIN"
NO_TAP = "the SeedSigner device has no touch panel: it is driven by the joystick and its three keys"
NO_SCAN = "no scan is open"
# `VIEW_IN_SCREEN`: True names the View class in `screen`/`legacy_class` (the Rust device's
# `legacy_class`, the landed recordings); False names the Screen class
VIEW_IN_SCREEN = True


def add_arguments(parser):
    """The options of the SeedSigner oracle (the console adds `<network>`, `--frontend`,
    `--out` and `--name`)."""
    parser.add_argument("--seedsigner", default=default_root(), help="the checkout of SeedSigner/SeedSigner at its pin; default $SPECTE_SEEDSIGNER_ROOT, else $WB08_RUN/upstreams/seedsigner")
    parser.add_argument("--settings", default=None, type=settings_of, help='the settings of the upstream as JSON (its attr names: {"locale": "en", "network": "M"}), or @<file>; default the upstream\'s own')
    parser.add_argument("--seed-shown", action="store_true", help="the journey starts with the test mnemonic loaded by the upstream\'s own entry and the key\'s menu shown: the first screen is that menu, every input it took is in the recording")
    parser.add_argument("--crash-on", default=None, metavar="VIEW", help="(the tests) the run dies when the View class named enters its run")
    parser.add_argument("--run-dir", default=None, help="where this run keeps its settings file (new and empty at start); default a fresh directory under $TMPDIR")


def default_root():
    root = os.environ.get("SPECTE_SEEDSIGNER_ROOT")
    if root:
        return root
    lane = os.environ.get("WB08_RUN")
    return os.path.join(lane, "upstreams", "seedsigner") if lane else None


def build(args):
    """The adapter the console serves (console.main calls it)."""
    return SeedSignerOracle(args)


def settings_of(text):
    """The `--settings` option: JSON, or @<file>; the upstream's defaults when absent."""
    if text is None:
        return {}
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


def norm(text):
    """A label as it is matched: one line, one case."""
    return " ".join(str(text or "").split()).casefold()


def sha256_of(draws):
    """The hash of the canonical JSON of a draw record."""
    return hashlib.sha256(json.dumps(draws, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def is_icon(text):
    """A "text" that is a glyph of an icon font (the private use area)."""
    return all(0xE000 <= ord(ch) <= 0xF8FF for ch in text)


def labels_of(draws):
    """The texts of a draw record, in draw order: not the glyphs of icons, not a text
    drawn again right after itself (the shadow of a caption, the scan's: a second draw,
    not a second label)."""
    out = []
    for d in draws:
        if d["op"] != "text" or not d["text"].strip() or is_icon(d["text"]):
            continue
        if not out or out[-1] != d["text"]:
            out.append(d["text"])
    return out


def qr_image(text, size=480):
    """A camera frame (size×size, RGB) holding the QR code of `text` (str, or bytes after
    `hex:`), as the upstream encodes for its own panel (``models/encode_qr.py`` →
    ``helpers/qr.py:qrimage_io``: ``qrcode``, error L, a quiet zone, the code sized to its
    frame) in the middle of a white frame: the largest whole module that fits.

    Until 2027-01-02 the code was drawn at the image library's default module of 10 px and
    pasted centred whatever its width: a mnemonic's code (37 modules, 450 px) fitted the
    frame, but a PSBT's (57–73 modules, 650–810 px) lost its edges outside the frame and
    zbar read nothing from it — the scan simply stayed open, so no transaction could reach the
    upstream through the camera."""
    import qrcode
    from PIL import Image

    data = bytes.fromhex(text[4:]) if text.startswith("hex:") else text
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=4, box_size=1)
    code.add_data(data)
    code.make(fit=True)
    code.box_size = max(size // (code.modules_count + 2 * code.border), 1)
    image = code.make_image(fill_color="black", back_color="white").convert("RGB")
    frame = Image.new("RGB", (size, size), "white")
    frame.paste(image, ((size - image.width) // 2, (size - image.height) // 2))
    return frame


class Refused(Exception):
    """A command the upstream cannot take where it waits: the text is the ack's error."""


# --------------------------------------------------------------------------- the sites
class WaitSite:
    """The upstream at `HardwareButtons.wait_for`: a screen waits for a key."""

    kind = "wait"

    def __init__(self, frame):
        self.frame = frame


class ScanSite:
    """The upstream at `Camera.read_video_stream`, in the application thread: a scan is
    open and the decoder waits for the next frame."""

    kind = "scan"

    def __init__(self, frame):
        self.frame = frame


class Observation:
    """What the app thread shows and holds where it waits (the app thread alone builds it)."""

    def __init__(self, live, site):
        self.site = site
        self.scan = site.kind == "scan"
        self.draws = live.record.screen()
        self.texts = labels_of(self.draws)
        self.screen, self.view = live.objects_at(site.frame)


# --------------------------------------------------------------------------- the adapter
class SeedSignerOracle:
    frontend = FRONTEND

    def __init__(self, args):
        self.root = os.path.abspath(args.seedsigner) if args.seedsigner else None
        if not self.root or not os.path.isfile(os.path.join(self.root, "src", "main.py")):
            sys.stderr.write("error: --seedsigner: %s is no checkout of SeedSigner/SeedSigner (no src/main.py)\n" % self.root)
            raise SystemExit(2)
        self.settings = dict(args.settings or {})
        self.settings.setdefault("locale", "en")
        network = {"main": "M", "testnet": "T", "regtest": "R"}.get(args.network)
        if network is not None:
            self.settings.setdefault("network", network)
        self.seed_shown = bool(args.seed_shown)
        self.crash_on = args.crash_on
        self.run_dir = os.path.abspath(args.run_dir) if args.run_dir else None
        self.own_run_dir = self.run_dir is None
        self.out = os.path.abspath(args.out) if args.out else None
        self.name = args.name or "seedsigner-live"
        self.live = None
        self.sf = None

    # the adapter of console.py
    def start(self):
        if self.run_dir is None:
            import tempfile

            self.run_dir = tempfile.mkdtemp(prefix="seedsigner-oracle-")
        sf = scaffold.Scaffold(self.root, self.run_dir)
        self.sf = sf
        sf.crash_on = self.crash_on
        sf.enter()
        sf.new_storage(self.settings)
        sf.install_record()
        sf.install_renderer()
        sf.install_microsd()
        sf.install_loading()
        sf.install_masking()
        sf.install_views()
        self.live = LiveInput(self, sf)
        self.live.install()
        sf.start(self.live.boot)

    def apply(self, cmd):
        self.live.commands.put(cmd)

    def poll_event(self):
        try:
            return self.live.events.get_nowait()
        except queue.Empty:
            return None

    def close(self, code):
        live = self.live
        if live is not None:
            live.how = live.how or "closed"
            live.settle()
            if self.out:
                self.sf.write_recording(os.path.join(self.out, self.name + ".json"), self.name, live.steps,
                                        extra={"frontend": FRONTEND, "ended": live.how, "commands": live.answered})
        # the run directory holds the settings file of this run alone
        if self.own_run_dir and os.path.isdir(self.run_dir):
            for name in os.listdir(self.run_dir):
                if name == "settings.json":
                    os.remove(os.path.join(self.run_dir, name))
            try:
                os.rmdir(self.run_dir)
            except OSError:
                pass


class LiveInput:
    """The app thread's side: where the upstream waits, it stops and takes a command."""

    def __init__(self, oracle, sf):
        self.oracle = oracle
        self.sf = sf
        self.record = sf.record
        self.clock = sf.clock
        self.commands = queue.Queue()   # the console -> the app: a command, or None to close
        self.events = queue.Queue()     # the app -> the console (the events of console.py)
        self.script = None              # the generator of a command that takes many inputs
        self.script_fresh = False       # its first delivery is had by next(), not send()
        self.auto = False               # the script is the oracle's own (`--seed-shown`)
        self.observation = None
        self.steps = []                 # the recording: one entry an input
        self.last = None
        self.answered = 0
        self.mark = None                # the command the next input takes belongs to
        self.how = None
        self.final = None               # the screen object of the end
        self.pins = {}                  # the upstream's code of a key by its name
        self.names = {}                 # the name of a key by the upstream's code
        # the camera
        self.stream = None              # (resolution, framerate) while the stream runs
        self.frames = []                # the frames queued before the app thread reads them
        self.latest = None              # the last frame handed over
        self.generation = 0
        self.seen = {}                  # thread -> the generation it last read
        self.frame_waiters = set()
        self.single = False

    # ---- the installation (the main thread, after the mocks, before the app thread)
    def install(self):
        from seedsigner.hardware.buttons import HardwareButtons, HardwareButtonsConstants as C
        from seedsigner.hardware.camera import Camera

        for name in BUTTONS:
            code = getattr(C, name if name.startswith("KEY") else "KEY_" + name)
            self.pins[name] = code
            self.names[code] = name
        live = self

        def wait_for(hw, keys=[]):
            # frame 1 is this function's caller: the screen that waits
            return live.park(WaitSite(sys._getframe(1)))

        HardwareButtons.wait_for = wait_for
        # the polls of the keys by the screens that do not wait (`check_for_low`, the toast's
        # `has_any_input`): the upstream's own reads of the fake pins; the clock only notes
        # that the thread reads the keys, so that a key that arrives is shown to it
        original_low, original_any = HardwareButtons.check_for_low, HardwareButtons.has_any_input

        def check_for_low(hw, key=None, keys=None):
            live.clock.note_poll(threading.current_thread())
            return original_low(hw, key, keys)

        def has_any_input(hw):
            live.clock.note_poll(threading.current_thread())
            return original_any(hw)

        HardwareButtons.check_for_low = check_for_low
        HardwareButtons.has_any_input = has_any_input

        # the camera: no PiVideoStream, no numpy. The frames are PIL images; a blank one
        # starts the stream (what the lens sees with nothing before it)
        def start_video_stream_mode(camera, resolution=(512, 384), framerate=12, format="bgr"):
            from PIL import Image

            live.stream = (resolution, framerate)
            live.frames = [Image.new("RGB", (resolution[0], resolution[1]), "black")]
            live.seen = {}

        def read_video_stream(camera, as_image=False):
            if live.stream is None:
                raise Exception("Must call start_video_stream first.")
            me = threading.current_thread()
            if me is live.clock.app:
                frame = live.next_frame_app()
            else:
                frame = live.next_frame_other(me)
            if frame is None:
                return None
            if as_image:
                return frame.convert("RGBA").rotate(90 + camera._camera_rotation)
            return frame

        def stop_video_stream_mode(camera):
            live.stream = None
            for thread in list(live.frame_waiters):
                live.clock.wake(thread)

        def capture_frame(camera):
            # a single frame for the entropy of a new seed: the same one every run (a
            # seeded noise); the tool that makes a seed of it is not driven by the oracle
            import random as rnd

            from PIL import Image

            rng = rnd.Random(SEEDNOISE)
            return Image.frombytes("RGB", (240, 240), bytes(rng.getrandbits(8) for _ in range(240 * 240 * 3)))

        Camera.start_video_stream_mode = start_video_stream_mode
        Camera.read_video_stream = read_video_stream
        Camera.stop_video_stream_mode = stop_video_stream_mode
        Camera.capture_frame = capture_frame
        Camera.start_single_frame_mode = lambda camera, resolution=(720, 480): None
        Camera.stop_single_frame_mode = lambda camera: None

    # ---- the app thread
    def boot(self):
        self.sf.boot(self.ended)

    def ended(self, how, error):
        self.how = self.how or how
        self.settle()
        self.events.put({"event": "end", "how": how, "error": error, "screen": self.final_screen()})

    def settle(self):
        """The draws of the last input are what stands when the run stops."""
        if self.last is not None and not self.last["draws"]:
            self.last["draws"] = self.record.screen()

    def objects_at(self, frame):
        """`(screen, view)` of the wait at `frame`: the screen whose method waits (its
        `self`), and the nearest View in its `run` above it."""
        from seedsigner.gui.screens.screen import BaseScreen
        from seedsigner.views.view import View

        screen = view = None
        while frame is not None:
            obj = frame.f_locals.get("self")
            if screen is None and isinstance(obj, BaseScreen):
                screen = obj
            if isinstance(obj, View) and frame.f_code.co_name == "run" and not isinstance(obj, type):
                view = obj
                break
            frame = frame.f_back
        return screen, view

    def park(self, site):
        """Stop the app thread where the upstream waits; take the next command; deliver it
        (at once, or through the generator of a command that takes many inputs: the
        generator receives the observation of each new place the upstream stops at, and
        yields one delivery for each)."""
        announce = True
        if self.oracle.seed_shown and not self.steps and self.script is None:
            # `--seed-shown`: the test key is loaded by the upstream's own entry before the
            # first state is shown; every input it takes is in the recording
            self.mark = {"cmd": "mnemonic", "value": TEST_MNEMONIC}
            self.script, self.script_fresh, self.auto = self.auto_script(), True, True
        while True:
            self.clock.drive()      # the threads beside the screen take their first turn
            obs = Observation(self, site)
            self.observation = obs
            if self.script is not None:
                try:
                    if self.script_fresh:
                        delivery, self.script_fresh = next(self.script), False
                    else:
                        delivery = self.script.send(obs)
                except StopIteration:
                    self.script = None
                    self.auto = False
                    announce = True
                    continue
                except Refused as e:
                    self.script_refused(e)
                    announce = False
                    continue
                except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                    self.script = None
                    self.oracle_failed(e)
                    announce = False
                    continue
                try:
                    return self.deliver(site, delivery)
                except Refused as e:
                    self.script_refused(e)
                    announce = False
                except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                    self.script = None
                    self.oracle_failed(e)
                    announce = False
                continue
            try:
                screen = self.screen_of(obs)
            except Exception as e:  # noqa: BLE001 - a defect of the oracle: said, never shown as the upstream's
                import traceback

                traceback.print_exc()
                screen = self.bare_screen(obs, "the oracle could not read this screen: %s: %s" % (type(e).__name__, e))
            if self.last is not None and not self.last["draws"]:
                self.last["draws"] = obs.draws
            if isinstance(site, WaitSite) and screen.pop("_end", None):
                # the power-off screen: the upstream waits for the user to unplug; that
                # wait is the end of the run, and this is the last screen
                self.final = screen
                self.how = "finished"
                raise scaffold.End("power off")
            self.events.put({"event": "state", "screen": screen, **({} if announce else {"quiet": True})})
            cmd = self.commands.get()
            if cmd is None:
                raise scaffold.End("closed")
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
                self.oracle_failed(e)
                announce = False
                continue
            if hasattr(planned, "send"):
                self.script, self.script_fresh = planned, True
                announce = True
                continue
            try:
                return self.deliver(site, planned)
            except Refused as e:
                self.mark = None
                self.events.put({"event": "refused", "error": str(e)})
                announce = False
            except Exception as e:  # noqa: BLE001 - a defect of the oracle, not of the upstream
                self.oracle_failed(e)
                announce = False

    def script_refused(self, error):
        """A script could not go on: the command it was is refused; the upstream still
        waits where the script left it."""
        self.script = None
        if self.auto:
            sys.stderr.write("oracle: --seed-shown could not load the key: %s\n" % error)
        else:
            self.mark = None
            self.events.put({"event": "refused", "error": str(error)})

    def oracle_failed(self, error):
        """An exception of the oracle's own while taking a command: said on stderr with
        its trace, answered as a refusal (the upstream still waits where it did)."""
        import traceback

        traceback.print_exc()
        self.mark = None
        self.events.put({"event": "refused", "error": "the oracle failed: %s: %s" % (type(error).__name__, error)})

    # ---- the commands (the app thread, where the upstream waits)
    def plan(self, cmd, obs):
        """A delivery `("key", name)` or `("frame", text)`, or the generator of a command
        that takes many inputs; `Refused` when the upstream cannot take it here."""
        kind = cmd["cmd"]
        if kind in ("button", "key"):
            self.name_of(cmd["value"])   # the name is checked before anything is touched
            return ("key", self.name_of(cmd["value"]))
        if kind == "tap":
            raise Refused(NO_TAP)
        if kind == "click":
            self.click_target(cmd["text"], obs)   # absent: refused before anything moves
            return self.click_script(cmd["text"])
        if kind in ("type", "text", "digits"):
            return self.type_script(cmd["value"], digits=(kind == "digits"))
        if kind == "mnemonic":
            return self.mnemonic_script(self.check_words(self.words_of(cmd["value"])))
        if kind in ("qr", "scan"):
            if not obs.scan:
                raise Refused(NO_SCAN)
            try:
                qr_image(cmd["frame"])
            except Exception as e:  # noqa: BLE001 - the encoder's own words
                raise Refused("the frame makes no QR code: %s" % e)
            return ("frame", cmd["frame"])
        if kind == "pin":
            raise Refused(NO_PIN)
        raise Refused("unknown command")

    def name_of(self, value):
        """The device's name of a key, by either case."""
        name = str(value).upper()
        if name not in self.pins:
            raise Refused("`%s` is no button of the device" % value)
        return name

    def words_of(self, value):
        """The words of `mnemonic`: 12 or 24, checked against the upstream's own wordlist
        before anything moves."""
        words = str(value).split()
        if len(words) not in (12, 24):
            raise Refused("a mnemonic has 12 or 24 words, not %d" % len(words))
        return words

    def check_words(self, words):
        from seedsigner.models.seed import Seed

        wordlist = Seed.get_wordlist()
        for word in words:
            if word not in wordlist:
                raise Refused("`%s` is no BIP39 word" % word)
        return words

    # ---- the deliveries
    def deliver(self, site, delivery):
        kind, payload = delivery
        if kind == "key":
            self.take(payload)
            if isinstance(site, WaitSite):
                return self.pins[payload]
            # in a scan the keys are read when a frame comes (scan_screens.py:234-263,
            # inside `if frame is not None`): the camera keeps streaming while the user
            # presses, so the press comes back as the next frame of the same scene
            return self.stream_frame()
        if kind == "frame" and isinstance(site, ScanSite):
            image = qr_image(payload)
            self.step({"qr": payload})
            self.serve(image)
            self.clock.advance(1.0 / self.stream[1])   # a frame takes its frame time
            return image
        raise Refused(NO_SCAN)

    def take(self, name):
        """A key was pressed: it reads pressed for a while (the polls of the upstream see
        it), the next entry of the recording, the record starts again, and the threads
        that read the keys take their turn."""
        self.step({"k": name})
        scaffold.FakeGPIO.press(self.clock, self.pins[name])
        self.clock.poll()
        self.clock.tick()

    def step(self, story_input):
        """An input was taken: the next entry of the recording; the record starts again."""
        self.settle()
        entry = {"input": story_input, "draws": []}
        if self.mark is not None:
            entry["cmd"] = self.mark
            self.mark = None
        self.steps.append(entry)
        self.last = entry
        self.record.cut()
        scaffold.FakeGPIO.release_all()

    # ---- the camera (the app thread reads; the preview threads are shown each frame once)
    def stream_frame(self):
        """The next frame of the stream: what the camera sees now, a frame time later."""
        from PIL import Image

        if self.latest is None:
            self.latest = Image.new("RGB", tuple(self.stream[0]), "black")
        frame = self.latest
        self.serve(frame)
        self.clock.advance(1.0 / self.stream[1])
        return frame

    def next_frame_app(self):
        if self.frames:
            frame = self.frames.pop(0)
            self.serve(frame)
            self.clock.advance(1.0 / self.stream[1])
            return frame
        return self.park(ScanSite(sys._getframe(2)))

    def next_frame_other(self, thread):
        while self.stream is not None:
            if self.seen.get(thread) != self.generation:
                self.seen[thread] = self.generation
                return self.latest
            self.frame_waiters.add(thread)
            self.clock.block(thread, None)   # idle until a frame or the end of the stream
        return None

    def serve(self, image):
        self.latest = image
        self.generation += 1
        for thread in list(self.frame_waiters):
            self.clock.wake(thread)

    # ---- the commands that take many inputs (generators: one yield, one delivery; the
    # next observation comes back as the value of the yield)
    def auto_script(self):
        """`--seed-shown`: the test mnemonic by the entry, then Done: the key's menu."""
        yield from self.mnemonic_script(self.words_of(TEST_MNEMONIC))
        yield from self.click_script("Done")

    def rows_of(self, screen):
        """`[(label, choice)]`: what a click chooses on this screen, by the screen's own
        objects: the rows of a list or of the Home grid (`("row", i)`), the side keys of
        the passphrase by the labels they show (`("side", KEY)`), Save on a keyboard."""
        from seedsigner.gui.screens.screen import KeyboardScreen

        if getattr(screen, "hw_button3", None) is not None and hasattr(screen, "keyboard_abc"):
            return [(screen.hw_button1.text, ("side", "KEY1")), (screen.hw_button2.text, ("side", "KEY2")), ("Save", ("side", "KEY3"))]
        rows = [(button.text, ("row", i)) for i, button in enumerate(getattr(screen, "buttons", None) or [])]
        if isinstance(screen, KeyboardScreen) and getattr(screen, "show_save_button", False):
            rows.append(("Save", ("side", "KEY3")))
        return rows

    def top_selected(self, screen):
        """Whether the arrow of the top bar is the selection: the entry of a word keeps
        it in its own flag (seed_screens.py:285), every other screen in the TopNav."""
        from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen

        if isinstance(screen, SeedMnemonicEntryScreen):
            return bool(screen.is_input_in_top_nav)
        return bool(getattr(getattr(screen, "top_nav", None), "is_selected", False))

    def click_target(self, text, obs):
        """What `click{text}` chooses on the screen of `obs`: `("top",)`, a row, a side
        key, a candidate word of the entry (`("word", i)`); `Refused` when there is none."""
        screen = obs.screen
        if screen is None:
            raise Refused("no row %s" % text)
        wanted = norm(text)
        if wanted in TOP_WORDS or text in ("←", "⏻"):
            if not self.has_top_nav(screen):
                raise Refused("no row %s: the screen has no arrow in its top bar" % text)
            return ("top",)
        for label, choice in self.rows_of(screen):
            if norm(self.record.mask(label)) == wanted:
                return choice
        words = getattr(screen, "possible_words", None) or []
        for i, word in enumerate(words):
            if norm(word) == wanted:
                return ("word", i)
        raise Refused("no row %s" % text)

    def has_top_nav(self, screen):
        from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen, SeedAddPassphraseScreen

        if isinstance(screen, (SeedMnemonicEntryScreen, SeedAddPassphraseScreen)):
            return True
        nav = getattr(screen, "top_nav", None)
        return bool(nav is not None and (nav.show_back_button or nav.show_power_button))

    def click_key(self, obs, target):
        """`(key, done)`: the next key toward what a click chooses on the screen of `obs`;
        `done` when that key makes the choice (PRESS on the row in place, the side key,
        KEY2 on the highlighted word) and nothing is left to move."""
        from seedsigner.gui.screens.screen import LargeButtonScreen, ButtonListScreen

        screen = obs.screen
        top = self.top_selected(screen)
        if target[0] == "side":
            return target[1], True
        if target[0] == "word":
            if target[1] == screen.selected_possible_words_index:
                return "KEY2", True           # picks the highlighted word (seed_screens.py:321-323)
            return ("KEY3" if target[1] > screen.selected_possible_words_index else "KEY1"), False
        if target[0] == "top":
            if top:
                return "PRESS", True
            if isinstance(screen, ButtonListScreen) and screen.selected_button > 0:
                return "LEFT", False          # the shortcut out of a long list (screen.py:491-505)
            return "UP", False                # the first row, the Home grid, a keyboard: out of it is the arrow
        index = target[1]
        if top:
            return "DOWN", False              # off the arrow: the selection comes back to its row
        selected = screen.selected_button
        if selected == index:
            return "PRESS", True
        if isinstance(screen, LargeButtonScreen):
            row, col, trow, tcol = selected // 2, selected % 2, index // 2, index % 2
            if row != trow:
                return ("DOWN" if trow > row else "UP"), False
            return ("RIGHT" if tcol > col else "LEFT"), False
        return ("DOWN" if index > selected else "UP"), False

    def click_script(self, want):
        """Move the selection to the row with the joystick, as a user would, then PRESS
        (or the side key the row is bound to). The target is found again on every screen
        the upstream shows: a list that scrolls, a page that redraws."""
        for _ in range(512):
            obs = self.observation
            key, done = self.click_key(obs, self.click_target(want, obs))
            if done:
                yield ("key", key)
                return
            obs = yield ("key", key)
        raise Refused("click: %s was not reached" % want)

    def keyboard_of(self, obs):
        """The keyboard that is up on the screen of `obs`, and the keyboards it can turn
        to: `(current, [all], swap keys)`; `Refused` when none is up."""
        from seedsigner.gui.screens.screen import KeyboardScreen
        from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen, SeedAddPassphraseScreen

        screen = obs.screen
        if isinstance(screen, SeedAddPassphraseScreen):
            current = obs.site.frame.f_locals.get("cur_keyboard") if obs.site.frame else None
            return current, [screen.keyboard_abc, screen.keyboard_ABC, screen.keyboard_digits, screen.keyboard_symbols_1, screen.keyboard_symbols_2], ("KEY1", "KEY2")
        if isinstance(screen, KeyboardScreen):
            return screen.keyboard, [screen.keyboard], ()
        if isinstance(screen, SeedMnemonicEntryScreen):
            raise Refused("`type` does not take the entry of a mnemonic word: `mnemonic` does")
        raise Refused("`%s` needs a keyboard: none is up" % (self.mark or {}).get("cmd", "type"))

    def key_of(self, keyboard, code):
        """The key of the upstream's `Keyboard` whose code is `code`, or None."""
        for row in keyboard.keys:
            for key in row:
                if key.code == code:
                    return key
        return None

    def move_key(self, keyboard, key):
        """The one joystick move that brings the cursor of `keyboard` one step closer to
        `key`: its row first, then its column. The cursor is ON a key when the upstream's
        own `get_selected_key()` returns it (a key can be wide: the space, DEL); its
        columns are compared by the index the upstream gives each."""
        current = keyboard.get_selected_key()
        if current is key:
            return "PRESS"
        if current.index_y != key.index_y:
            return "DOWN" if key.index_y > current.index_y else "UP"
        return "RIGHT" if key.index_x > current.index_x else "LEFT"

    def type_script(self, value, digits=False):
        """Type the value on the keyboard that is up, a key a key, by the joystick on the
        upstream's own `Keyboard`: the cursor is read after every move; the pages of the
        passphrase are turned (KEY1: abc/ABC, KEY2: the next of 123, !@#, *[]) when the
        letter is on another. Nothing is saved: `Save` is a click."""
        for ch in value:
            if digits and ch not in "0123456789":
                raise Refused("`digits` takes digits, not %r" % ch)
        obs = self.observation
        for ch in value:
            code = "SPACE" if ch == " " else ch
            current, keyboards, swap = self.keyboard_of(obs)
            for _ in range(8):
                key = self.key_of(current, code)
                if key is not None:
                    break
                if not swap:
                    raise Refused("`%s` is on no key of this keyboard" % ch)
                # the page that has it: KEY1 changes case or comes back to the letters,
                # KEY2 goes on to the next of the other pages (seed_screens.py:898-930)
                other = next((kb for kb in keyboards if self.key_of(kb, code) is not None), None)
                if other is None:
                    raise Refused("`%s` is on no page of this keyboard" % ch)
                letters = (keyboards[0], keyboards[1])
                move = swap[0] if (current in letters and other in letters) or other in letters else swap[1]
                obs = yield ("key", move)
                current = self.keyboard_of(obs)[0]
            else:
                raise Refused("`%s`: its page was not reached" % ch)
            for _ in range(64):
                key = self.key_of(current, code)
                move = self.move_key(current, key)
                obs = yield ("key", move)
                if move == "PRESS":
                    break
                current = self.keyboard_of(obs)[0]
            else:
                raise Refused("`%s`: the cursor did not reach its key" % ch)

    def mnemonic_script(self, words):
        """Load the mnemonic by the upstream's own ways, from wherever it waits: the menu
        that leads to the entry, the open scan, or the entry itself. The script ends
        where the upstream holds the key: `SeedFinalizeView`."""
        from seedsigner.views.seed_views import SeedsMenuView, LoadSeedView, SeedMnemonicEntryView, SeedMnemonicInvalidView, SeedFinalizeView
        from seedsigner.views.view import MainMenuView

        phrase = " ".join(words)
        fed = False
        obs = self.observation
        for _ in range(8192):
            view, screen = obs.view, obs.screen
            if obs.scan:
                obs = yield ("frame", phrase)
                fed = True
            elif isinstance(view, SeedFinalizeView):
                return
            elif isinstance(view, SeedMnemonicInvalidView):
                raise Refused("mnemonic: the upstream rejected the words: checksum failure (Invalid Mnemonic!)")
            elif isinstance(view, SeedMnemonicEntryView):
                fed = True
                obs = yield from self.type_word(words[view.cur_word_index], obs)
            elif isinstance(view, MainMenuView):
                if fed:
                    raise Refused("mnemonic: the upstream came back to its menu without a key")
                yield from self.click_script("Seeds")
                obs = self.observation
            elif isinstance(view, SeedsMenuView):
                yield from self.click_script("Load a seed")
                obs = self.observation
            elif isinstance(view, LoadSeedView):
                yield from self.click_script("Enter %d-word seed" % len(words))
                obs = self.observation
            else:
                raise Refused("mnemonic: the upstream is not where a mnemonic is entered (%s)" % (type(view).__name__ if view is not None else "the boot"))
        raise Refused("mnemonic: not entered after 8192 inputs")

    def type_word(self, word, obs):
        """Type the word on the entry the upstream shows for it: a letter is locked with
        PRESS when the cursor is on it, the cursor moves to the next letter otherwise (the
        upstream's own auto-jump is read, never assumed), and KEY2 picks the word when
        every letter is in. Returns the last observation."""
        for _ in range(512):
            screen = obs.screen
            letters = "".join(screen.letters)
            locked = "".join(screen.letters[:-1])
            if locked == word:
                if screen.possible_words and screen.possible_words[screen.selected_possible_words_index] == word:
                    obs = yield ("key", "KEY2")
                    return obs
                raise Refused("mnemonic: `%s` is not among the words the upstream offers" % word)
            if not word.startswith(locked):
                raise Refused("mnemonic: the entry holds `%s`, which is not the word" % locked)
            target = word[len(locked)]
            keyboard = screen.keyboard
            key = self.key_of(keyboard, target)
            if key is None or not key.is_active:
                raise Refused("mnemonic: `%s` is no possible letter here" % target)
            move = self.move_key(keyboard, key)
            obs = yield ("key", move)
        raise Refused("mnemonic: `%s` was not entered" % word)

    # ---- the screen object
    def kind_of(self, screen):
        from seedsigner.gui.screens.screen import KeyboardScreen, LargeButtonScreen, ButtonListScreen, QRDisplayScreen, ErrorScreen
        from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen, SeedAddPassphraseScreen

        if isinstance(screen, SeedMnemonicEntryScreen):
            return "mnemonic"
        if isinstance(screen, SeedAddPassphraseScreen):
            return "passphrase"
        if isinstance(screen, KeyboardScreen):
            return "keyboard"
        if isinstance(screen, QRDisplayScreen):
            return "qr"
        if isinstance(screen, LargeButtonScreen):
            return "grid"
        if isinstance(screen, ErrorScreen):
            return "error"
        if isinstance(screen, ButtonListScreen):
            return "list"
        if hasattr(screen, "top_nav"):
            return "plain"
        return "screen"

    def page_of(self, keyboard, screen):
        return next((name for name, kb in (("abc", screen.keyboard_abc), ("ABC", screen.keyboard_ABC), ("123", screen.keyboard_digits), ("!@#", screen.keyboard_symbols_1), ("*[]", screen.keyboard_symbols_2)) if kb is keyboard), "?")

    def screen_of(self, obs):
        """The `screen` object of the protocol, from the live objects
        (`ORACLE-PROTOCOL.md`, "The screen object")."""
        from seedsigner.gui.components import IconTextLine, TextArea
        from seedsigner.gui.screens.screen import LargeIconStatusScreen
        from seedsigner.gui.screens.seed_screens import SeedFinalizeScreen, SeedAddPassphraseScreen

        screen, view = obs.screen, obs.view
        view_name = type(view).__name__ if view is not None else None
        screen_name = type(screen).__name__ if screen is not None else None
        kind = self.kind_of(screen) if screen is not None else "boot"
        named = (view_name if VIEW_IN_SCREEN else screen_name) or screen_name or view_name or "boot"
        state = "%s.%s" % (view_name or "Boot", screen_name or "Screen") if screen is not None else "boot"
        template = "seedsigner." + re.sub(r"(?<!^)(?=[A-Z])", "_", view_name or "boot").lower().replace("_view", "")
        nav = getattr(screen, "top_nav", None)
        top = bool(self.top_selected(screen)) if screen is not None else False
        selected = getattr(screen, "selected_button", None)
        focus = "focus=top" if top else ("focus=%s" % selected if isinstance(selected, int) else "")
        lines = []
        for component in getattr(screen, "components", None) or []:
            # every text read from the live objects goes through the record's mask: the
            # lines of the passphrase's review are the secret itself
            if isinstance(component, IconTextLine):
                # the finalize screen shows the fingerprint alone; the other lines name it
                lines.append(self.record.mask(component.value_text if isinstance(screen, SeedFinalizeScreen) else "%s: %s" % (component.label_text, component.value_text)))
            elif isinstance(component, TextArea):
                lines.append(self.record.mask(component.text))
        text = {
            "event": "screen",
            "frontend": FRONTEND,
            "screen": named,
            "legacy_class": named,
            "template": template,
            "state": state,
            "title": getattr(nav, "text", "") or "",
            "note": focus,
            "message": "\n".join(line for line in lines if line),
            "labels": obs.texts,
            "buttons": [],
            "keys": [],
            "popup": self.toast_up(),
            "error": None,
        }
        oracle = {"symbol": "%s.%s" % (state, kind), "widget": screen_name, "focus": selected if isinstance(selected, int) else None, "items": [],
                  "draws": len(obs.draws), "draws_sha256": sha256_of(obs.draws), "kind": kind, "view": view_name, "screen_class": screen_name,
                  "t": round(self.clock.time(), 6), "poll": "camera" if obs.scan else "block"}
        buttons, keys = [], []
        if screen is None:
            text.update(note="any button", message="\n".join(obs.texts))
        elif obs.scan:
            text["note"] = ""             # the device's note on its scan is empty; `oracle.poll` says "camera"
            caption = str(getattr(screen, "instructions_text", "") or "")
            text["title"] = caption.split("|", 1)[1].strip() if "|" in caption else caption.strip()
            text["message"] = caption or "\n".join(obs.texts)
            oracle["focus"] = None
        elif kind == "mnemonic":
            from seedsigner.controller import Controller

            letters = "".join(screen.letters)
            words = screen.possible_words or []
            length = getattr(Controller.get_instance().storage, "pending_mnemonic_length", 0) or 0
            highlight = getattr(screen, "selected_possible_words_index", 0)
            text["note"] = "%d of %d words; %d letters; %d matches; highlight=%d" % (getattr(view, "cur_word_index", 0) or 0, length, len(letters.strip()), len(words), highlight)
            if top:
                text["note"] += ";focus=top"
            buttons.append({"text": TOP})
            keys = [key.code for row in screen.keyboard.keys for key in row if key.is_active]
            oracle.update(focus=highlight, items=list(words))
        elif kind in ("keyboard", "passphrase"):
            keyboard = self.keyboard_of(obs)[0]
            if kind == "passphrase":
                page = self.page_of(keyboard, screen)
                text["note"] = "%d characters; page=%s" % (len(screen.passphrase), page)
                buttons += [{"text": label} for label, _ in self.rows_of(screen)]
            else:
                code = keyboard.get_selected_key().code
                text["note"] = "cursor=%s typed=%d" % (code, len(screen.user_input))
                if getattr(screen, "show_back_button", False):
                    buttons.append({"text": TOP})
                if getattr(screen, "show_save_button", False):
                    buttons.append({"text": "Save"})
            if top:
                text["note"] += ";focus=top"
            keys = [key.code for row in keyboard.keys for key in row]
            oracle.update(focus=keyboard.get_selected_key().code, items=list(keys))
        elif kind == "list":
            buttons += [{"text": label} for label, _ in self.rows_of(screen)]
            window = self.window_of(screen)
            if window:
                oracle["window"] = list(window)   # the rows on the panel; the note stays the device's
            if isinstance(screen, LargeIconStatusScreen):
                headline = getattr(screen, "status_headline", None)
                if headline:
                    text["note"] = "%s; %s" % (headline, focus)
                oracle["headline"] = headline
        elif kind == "error":
            buttons += [{"text": label} for label, _ in self.rows_of(screen)]
            headline = getattr(screen, "status_headline", None)
            text["note"] = ("%s; %s" % (headline, focus)) if headline else focus
            text["error"] = "\n".join(line for line in [headline] + lines if line) or text["title"]
        elif kind == "grid":
            buttons += [{"text": label} for label, _ in self.rows_of(screen)]
        elif kind == "qr":
            text["note"] = "any button: back; UP/DOWN: brightness"
            encoder = getattr(screen, "qr_encoder", None)
            parts = getattr(encoder, "total_parts", None)
            oracle["parts"] = parts
        from seedsigner.gui.screens.psbt_screens import PSBTOverviewScreen

        if isinstance(screen, PSBTOverviewScreen):
            # The transaction's amounts are not components on this page: the callout (BtcAmount)
            # and the flow chart (inputs, destinations, `fee` — ` (!)` when the fee is high) are
            # drawn to temp images, so `message` was empty and two different transactions met in
            # one state (F1-wpkh and F4-highfee, 2027-01-02). The page's own lines, as it drew
            # them and as the record masked them (`labels`), less its title and its buttons
            # (reported as those): what the user reads here is what tells the two apart. The
            # fee's amount and percent are not on this page at all (they come with "Review
            # details"); nothing is computed again from the page's numbers.
            chrome = {norm(text["title"])} | {norm(b["text"]) for b in buttons}
            text["message"] = "\n".join(t for t in obs.texts if norm(t) not in chrome)
        if not keys and kind in ("grid", "list", "error", "plain"):
            oracle["items"] = [b["text"] for b in buttons]
        buttons.extend({"text": key, "key": True} for key in keys)
        text["title"] = self.record.mask(text["title"])
        text["buttons"] = [{"text": self.record.mask(b["text"]), **({"key": True} if "key" in b else {})} for b in buttons]
        text["keys"] = keys
        text["oracle"] = oracle
        oracle["items"] = [self.record.mask(i) for i in oracle["items"]]
        if screen is not None and self.is_power_off(screen):
            text["_end"] = "power off"     # said to `park`, which ends the run there
        return text

    def bare_screen(self, obs, problem):
        """The screen object when the oracle could not build the full one: what the live
        objects name without interpretation, and the problem in `oracle.error`."""
        view_name = type(obs.view).__name__ if obs.view is not None else None
        screen_name = type(obs.screen).__name__ if obs.screen is not None else None
        return {
            "event": "screen", "frontend": FRONTEND, "screen": view_name or screen_name or "boot",
            "legacy_class": view_name or screen_name or "boot", "template": "seedsigner." + (view_name or "boot").lower(),
            "state": "%s.%s" % (view_name or "Boot", screen_name or "Screen"), "title": "", "note": "", "message": "\n".join(obs.texts),
            "labels": obs.texts, "buttons": [], "keys": [], "popup": False, "error": None,
            "oracle": {"symbol": None, "widget": screen_name, "focus": None, "items": [], "draws": len(obs.draws),
                       "draws_sha256": sha256_of(obs.draws), "kind": "unreadable", "view": view_name, "screen_class": screen_name,
                       "t": round(self.clock.time(), 6), "poll": "camera" if obs.scan else "block", "error": problem},
        }

    def is_power_off(self, screen):
        from seedsigner.gui.screens.screen import PowerOffNotRequiredScreen

        return isinstance(screen, PowerOffNotRequiredScreen)

    def window_of(self, screen):
        """`(first, last)`, 1-based, of the rows of a list that are on the panel; None
        when the list is not scrolled."""
        if not getattr(screen, "has_scroll_arrows", False):
            return None
        shown = [i + 1 for i, button in enumerate(screen.buttons)
                 if button.screen_y - button.scroll_y >= screen.top_nav.height and button.screen_y - button.scroll_y < screen.down_arrow_img_y]
        return (shown[0], shown[-1]) if shown else None

    def toast_up(self):
        """Whether a toast is over the screen: its thread holds the renderer's lock (from
        its render to the screen it restores, toast.py:153-197)."""
        from seedsigner.gui.renderer import Renderer
        from seedsigner.gui.toast import BaseToastOverlayManagerThread

        try:
            owner = Renderer.get_instance().lock.owner
        except Exception:  # noqa: BLE001 - not configured yet
            return False
        return isinstance(owner, BaseToastOverlayManagerThread)

    def observation_of(self, screen, view):
        """The observation of a screen the upstream is on, outside a wait (the end of the
        run): what stands in the record."""
        obs = Observation.__new__(Observation)
        obs.site, obs.scan = None, False
        obs.draws = self.record.screen()
        obs.texts = labels_of(obs.draws)
        obs.screen, obs.view = screen, view
        return obs

    def final_screen(self):
        """The screen after the last input, when the run ended: the power-off screen the
        upstream stopped on, the restarting screen, else the last one drawn."""
        if isinstance(self.final, dict):
            screen = dict(self.final)
            screen.pop("_end", None)
            screen["oracle"] = dict(screen["oracle"], ended=self.how)
            return screen
        if self.sf.final is not None:
            screen = self.screen_of(self.observation_of(*self.sf.final))
            screen.pop("_end", None)
            screen["oracle"] = dict(screen["oracle"], ended="reboot")
            return screen
        return {
            "event": "screen", "frontend": FRONTEND, "screen": "boot.end", "legacy_class": "boot.end", "template": "seedsigner.end",
            "state": "boot.end", "title": "", "note": "", "message": "", "labels": [], "buttons": [], "keys": [],
            "popup": False, "error": None,
            "oracle": {"symbol": None, "widget": None, "focus": None, "items": [], "draws": 0, "draws_sha256": sha256_of([]), "ended": self.how},
        }


SEEDNOISE = 20270102


def main(argv=None):
    return console.main(argv)


if __name__ == "__main__":
    sys.exit(main())
