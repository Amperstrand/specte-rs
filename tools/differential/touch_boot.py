"""touch_boot.py - the side of the legacy for the `touch_seq` kind, INSIDE the oracle's MicroPython.

(SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863; amperstrand-ops#761.) python/specter_harness/
legacy_sim.py launches bin/micropython_unix of the legacy tree with this file in place of
tools/legacy_sim/trace_sim.py. trace_sim is imported UNMODIFIED: its instrumentation runs, its
TraceGUI is subclassed (never edited), and its last two lines (`import main; main.main(...)`,
trace_sim.py:902-903) reach a stand-in `main` placed in sys.modules before the import, so the
firmware does not boot and this script boots a stand-in device instead: the display, the paths
and the GUI that main.main makes (src/main.py:21-54), a keystore in memory with the public test
secret and the spec's test mnemonic, the xpubs app on it, and a USB host - the way
tools/differential/mp_oracle.py's stand-ins do (:148-162, :261-278).

The protocol is newline-delimited JSON on the GUI channel (8787), trace_sim's carrier: every
command is answered with its payload as one line {"obs_of":<name>,...} and then the ack
trace_sim's _handle writes (the envelope is one key: a step record carries the case's own
"event"). Commands:
    {"cmd":"hello"}                      {"touch_seq": true, "seam": ...}
    {"cmd":"show", "mode", "template"}   the boot: the real screen class with the real arguments
                                         of its call site; the step 0 record and the geometry
    {"cmd":"touch","phase","x","y","event","step"}   one pointer reading (a move with no finger
                                         is a press, as the port's Pointer reads it; `up` is
                                         the panel read with no finger, which on the port is
                                         what a poll is too: touch(None), touch_seq.rs:300)
    {"cmd":"observe","event","step"}     the step's record: never a text area's text, only its
                                         masking, its length and a fingerprint of what it shows
                                         (a clock event: the simulator has no clock to move)
    {"cmd":"peek"}                       whether a popup is up (a host request's), nothing consumed
    {"cmd":"confirm"}                    the confirming button of such a popup
    {"cmd":"geometry"}                   [x, y, w, h, name] by kind, in the device's own pixels
    {"cmd":"reset","event","step"}       the mode's screen afresh
    {"cmd":"identity"}                   trace_sim's own (what legacy_sim.py asks at start)

A finger reaches a key through a stand-in object that answers get_active_btn_text with the key
under the point: LVGL's RELEASED is sent by the indev at lift to whatever is under the finger
(lv_indev.c:854-886) and btn_id_act is set only from an indev point (lv_btnm.c:725-761) - nothing
in the binding sets it. PRESSING is never sent: lv_indev_get_point has no NULL guard
(lv_indev.c:234-243) and feed_touch reads it (decorators.py:6-18). The layout of the keys is
lv_btnm_set_map's (lv_btnm.c:165-250) over the map the legacy gave, read from the object's own
style; the PIN pad is a local of PinScreen.__init__ (input.py:226) that nothing reaches, so its
shuffled order is replayed from the nine bytes its shuffle drew from rng (input.py:229-236),
recorded around the construction - and verified at boot by that count alone, else pin.* is
`unreachable`. Nothing is stored into the lvgl module: its globals are a const fixed dict over a
const table (lv_mpy_example.c:30882, 31281-31287) and `btnm` is already a key (:30900), so a
store would write a slot of .rodata.

Environment: SPECTER_LEGACY_ROOT (required), SPECTER_NETWORK, SPECTER_LEGACY_CODE,
SPECTER_TOUCH_PHRASE (the spec's test mnemonic, what the port's `vector` wallet is).
"""

import sys
import os
import gc
import json
import time


def _env(name, default):
    try:
        v = os.getenv(name)
        return default if v is None else v
    except Exception:
        return default


LEGACY_ROOT = _env("SPECTER_LEGACY_ROOT", "/root/src/specter-diy")
NETWORK = _env("SPECTER_NETWORK", "regtest")
PHRASE = _env("SPECTER_TOUCH_PHRASE", "")
CODE = _env("SPECTER_LEGACY_CODE", "frozen")
SEAM = "trace_sim TraceGUI + LVGL PRESSED/RELEASED at a finger's point"

# the path trace_sim sets (trace_sim.py:51-66)
for p in (LEGACY_ROOT + "/src",
          LEGACY_ROOT + "/f469-disco/libs/common/embit/src",
          LEGACY_ROOT + "/f469-disco/libs/common",
          LEGACY_ROOT + "/f469-disco/libs/unix",
          LEGACY_ROOT + "/f469-disco/usermods/udisplay_f469/display_unixport"):
    if p not in sys.path:
        sys.path.append(p)
if CODE == "frozen":
    sys.path.insert(0, "")
# trace_sim.py lives in tools/legacy_sim, beside this file's directory
_here = sys.argv[0][:sys.argv[0].rfind("/")] if "/" in sys.argv[0] else ""
sys.path.append(_here + "/../legacy_sim")


# --------------------------------------------------------------------------- the fingerprint
def fingerprint(text):
    """FNV-1a 64 over the UTF-8 bytes of `text`, 16 hex digits: what the port computes
    (rust/board/device/examples/touch_seq.rs:169-176), so an area's text is compared and never
    copied. A masked area's is over the mask it SHOWS (LVGL draws '*': lv_ta.c:673), as the
    port's is over its own glyph: the entry itself is never hashed, here or there."""
    h = 0xcbf29ce484222325
    for byte in text.encode("utf-8"):
        h = ((h ^ byte) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return "{:016x}".format(h)


def area_entry(text, masked):
    """What is said of a text area: its masking, its length in characters, a fingerprint of what
    it shows. The text itself stays in the simulator."""
    return {"masked": bool(masked), "len": len(text),
            "print": fingerprint("*" * len(text) if masked else text)}


# --------------------------------------------------------------------------- the stand-in `main`
# trace_sim ends with `import main; main.main(network=NETWORK)`: this is what it reaches
def _boot(network):
    global ts
    ts = sys.modules["trace_sim"]
    import asyncio
    import display
    import platform
    from hosts import USBHost
    from hosts.core import Host
    from keystore.core import KeyStore
    from specter import Specter
    from app import BaseApp
    from gui.screens import Screen

    class TouchGUI(ts.TraceGUI):
        """trace_sim's TraceGUI with the touch commands served and the screen events kept.
        A snapshot carries the real text of a password area (trace_sim.py:303-309 over
        lv_ta.c:921-930): it never leaves the simulator - `observe` says its fingerprint."""

        def __init__(self, *args, **kwargs):
            self.said = []
            self.device = None
            self.waits = 0  # how many times the GUI channel was full and was waited for
            super().__init__(*args, **kwargs)

        def _write(self, obj):
            """trace_sim's _write hands 256-byte chunks to a NON-BLOCKING socket and drops what the
            kernel would not take: the unix port's TCPHost.write answers 0 on an error and its
            socket.write answers None on EAGAIN (f469-disco libs/unix/tcphost.py:78-82,
            micropython ports/unix/modusocket.c, py/stream.c mp_stream_write). A snapshot fits the
            send buffer; a step record (the snapshot in `said`, the screen, the widgets and the
            geometry) does not - in touch-oracle-1 every `show` left the simulator truncated and
            the host read "no payload for show" while the ack after it arrived. Here every byte is
            written or waited for: nothing in this simulator moves the socket (the reader is on the
            host), so a sleeping wait is enough, and a channel that takes nothing for 2 s is said
            on the host's log, not left to time out."""
            if isinstance(obj, dict) and obj.get("event") == "screen":
                # kept without its widgets: they carry the real text of a password area and the
                # generated words of a mnemonic table - those never leave the simulator (the
                # host's scrub drops them again; here they are not even sent)
                self.said.append({k: v for k, v in obj.items() if k != "widgets"})
                return
            try:
                data = json.dumps(obj) + "\r\n"
            except Exception as e:
                data = json.dumps({"event": "write_error", "error": "%s: %s" % (type(e).__name__, str(e))}) + "\r\n"
            raw = data.encode()
            sent, stalls = 0, 0
            while sent < len(raw):
                try:
                    n = self.tcp.write(raw[sent:sent + 256])
                except Exception:
                    n = None
                if n:
                    sent += n
                    stalls = 0
                    continue
                stalls += 1
                self.waits += 1
                if stalls > 1000:
                    print("[touch] the GUI channel took %d of %d bytes and no more" % (sent, len(raw)))
                    return
                time.sleep_ms(2)

        async def _dispatch(self, name, cmd):
            if name == "identity":
                return await super()._dispatch(name, cmd)
            fn = COMMANDS.get(name)
            if fn is None:
                # nothing of trace_sim's own commands (set, click, type, pin...) is served here:
                # they act as a console, not as a finger; `console` on the host is the one door
                if name == "set":
                    return await super()._dispatch(name, cmd)
                return "unknown command"
            # Everything that can fail is inside the try, the envelope included: a command's
            # failure is a payload carrying `unreachable`, never a bare ack the host reads as a
            # silence. `show` and `reset` are awaited by NAME (ASYNC): this MicroPython calls a
            # coroutine object a "generator" (measured 2026-12-31, HP job toracle-2:
            # type(f()).__name__ = generator), so touch-oracle-1's test of the type name was
            # never true, the envelope write raised, and every `show` ended as a bare ack.
            try:
                payload = fn(self, cmd)
                if name in ASYNC or (hasattr(payload, "send") and hasattr(payload, "throw")):
                    payload = await payload
                if not isinstance(payload, dict):
                    payload = {"unreachable": "oracle-gap: %s answered a %s, not a record" % (name, type(payload).__name__)}
                # the envelope is one key, `obs_of`: a step record carries its own "event" (the
                # case's), and touch-oracle-1's {"event": "obs"} wrote over it on every step
                payload["obs_of"] = name
                json.dumps(payload)  # said here, while it can still be named a gap
            except Exception as e:
                payload = {"unreachable": "oracle-gap: %s: %s: %s" % (name, type(e).__name__, str(e)), "obs_of": name}
            self._write(payload)  # TouchGUI's: every byte written or waited for (see _write)
            return None

    # what main.main does before the Specter (src/main.py:21-54)
    display.init(False)
    rampath = platform.mount_sdram()
    Host.SETTINGS_DIR = platform.fpath("/qspi/hosts")
    Specter.SETTINGS_DIR = platform.fpath("/qspi/global")
    BaseApp.TEMPDIR = rampath + "/tmp"
    KeyStore.path = platform.fpath("/flash/keystore")
    # what SpecterGUI.set_network does (src/gui/specter.py:43-45)
    Screen.network = network
    gui = TouchGUI()
    gui.start()
    gui.device = _Device(network, gui, rampath)
    Host.parent = gui.device
    usb = USBHost(rampath + "/usb")
    usb.start(gui.device)

    async def serve():
        # what Specter.mainmenu does for a host without a button (src/specter.py:338)
        await usb.enable()
        while True:
            await asyncio.sleep_ms(1000)

    asyncio.run(serve())


class _Main:
    def main(self, network="main"):
        _boot(network)


sys.modules["main"] = _Main()

import lvgl as lv  # noqa: E402
import rng as _rng  # noqa: E402
import asyncio  # noqa: E402,F401  (vendored in the legacy tree, needs sys.path above)
ts = None  # set by _boot, which trace_sim's import calls

# the state of the one screen the oracle shows
STATE = {"mode": None, "template": None, "step": 0, "event": None, "down": False, "x": 0, "y": 0,
         "under": ("none", None), "hit": None, "unreachable": None, "released": None,
         "pin": None, "pin_how": None, "blocked_at": None}
COMMANDS = {}
ASYNC = set()  # the commands whose function is `async def` (a screen is loaded): awaited by name


def _command(name, async_=False):
    def wrap(fn):
        COMMANDS[name] = fn
        if async_:
            ASYNC.add(name)
        return fn
    return wrap


def _loader(title=None):
    """The loader of a stand-in: it shows nothing."""


class _Device:
    """The Specter the touch oracle runs on: a keystore in memory with the public test secret
    (00 01 .. 1f, rust/model/src/tests/pin_words.rs:8-11, so get_auth_word is the real code over
    a known secret) loaded with the spec's test mnemonic (what the port's `vector` wallet is,
    VectorCrypto), the xpubs app initialised on it (the app whose screens numeric.account and
    derivation.input are, and the one that answers `fingerprint` and `xpub`), and the two doors
    of a host request bound unbound from Specter (src/specter.py:650-729) - the pattern of
    mp_oracle._DoorDevice (:261-278). The exception handler records instead of showing an alert."""

    def __init__(self, network, gui, rampath):
        import apps.xpubs.xpubs as xpubs_module
        import specter as specter_module
        from app import BaseApp
        from keystore.ram import RAMKeyStore
        self.gui = gui
        self.network = network
        keystore = RAMKeyStore()
        keystore.show_loader = _loader
        keystore.secret = bytes(range(32))
        if PHRASE:
            keystore.set_mnemonic(PHRASE, "")
        self.keystore = keystore
        app = xpubs_module.XpubApp(rampath + "/xpubs")
        app.init(keystore, network, _loader, None)
        self.apps = [app]
        self.host_errors = []
        self._specter = specter_module

    def init_apps(self):
        pass

    async def host_exception_handler(self, e):
        self.host_errors.append("%s: %s" % (type(e).__name__, str(e)))

    # the doors of a host request, unbound from Specter: the USB host awaits the coroutine
    # (usb.py:84), so the function's return is passed on as it is
    def process_host_request(self, stream, popup=True, appname=None, show_fn=None):
        return self._specter.Specter.process_host_request(self, stream, popup, appname, show_fn)

    def maybe_import_mnemonic(self, stream, popup=False, show_fn=None):
        return self._specter.Specter.maybe_import_mnemonic(self, stream, popup, show_fn)


# --------------------------------------------------------------------------- the screens
def _pin_map(calls):
    """The map PinScreen gives its pad, replayed from the nine bytes its shuffle drew
    (src/gui/screens/input.py:229-236): three rows of three, a newline after each, then the
    close key, the last digit, a blank and the terminator."""
    buttons = ["%d" % i for i in range(0, 10)]
    btnmap = []
    k = 0
    for j in range(3):
        for i in range(3):
            v = calls[k][0] % len(buttons)
            k += 1
            btnmap.append(buttons.pop(v))
        btnmap.append("\n")
    return btnmap + [lv.SYMBOL.CLOSE, buttons.pop(), " ", ""]


def _pads_of_style(st):
    """(left, right, top, bottom, inner) of a button matrix's background style, or None."""
    try:
        b = st.body.padding
        return (b.left, b.right, b.top, b.bottom, b.inner)
    except Exception:
        return None


def _theme_pads():
    """The paddings of the theme's btnm.bg style: the PIN pad's own object is not reachable,
    and PinScreen leaves that style alone (it copies BTN_REL only, input.py:242-247)."""
    try:
        from gui.common import styles
        return _pads_of_style(styles["theme"].style.btnm.bg)
    except Exception:
        return None


def _layout(x, y, w, h, m, pads):
    """The rectangles of the keys of a button matrix at absolute (x, y, w, h) over the map `m`,
    by lv_btnm_set_map's layout (lv_btnm.c:165-250): rows split by "\\n", a row of n equal
    units of (w - pad.left - pad.right), a height of (h - pads - (rows-1)*pad.inner)//rows - 1,
    the last row to the bottom; with no inner padding a key starts where the previous one ends.
    Inclusive far edges there (:998-1021) become half-open [x, x+w) boxes here, as the port's.
    Every key is one unit wide (no ctrl width is set on these pads)."""
    pl, pr, pt, pb, pi = pads
    max_w = w - pl - pr
    max_h = h - pt - pb
    act_y = pt
    rows = 1
    for entry in m:
        if entry == "":
            break
        if entry == "\n":
            rows += 1
    btn_h = (max_h - (rows - 1) * pi) // rows - 1
    out = []
    rest = list(m)
    prev_x2 = pl
    while True:
        n = 0
        while n < len(rest) and rest[n] != "\n" and rest[n] != "":
            n += 1
        last = n < len(rest) and rest[n] == ""
        row_h = (h - act_y - pb - 1) if last else btn_h
        if n != 0:
            all_unit_w = max_w - (n - 1) * pi
            for i in range(n):
                act_unit_w = all_unit_w // n - 1
                act_x = (i * all_unit_w) // n + i * pi + pl
                x1 = prev_x2 if (pi == 0 and act_x != pl) else act_x
                x2 = act_x + act_unit_w
                out.append([x + x1, y + act_y, x2 - x1 + 1, row_h + 1, rest[i]])
                prev_x2 = x2
        act_y += row_h + pi + 1
        if last:
            break
        rest = rest[n + 1:]
        prev_x2 = pl
    return out


def _btnm_keys(obj, m):
    """The keys of a button matrix object over the map it was given, or None where its
    coordinates or paddings cannot be read (then no key of it is named)."""
    g = ts._geom(obj)
    if g is None:
        return None
    pads = _pads_of_style(obj.get_style(lv.btnm.STYLE.BG))
    if pads is None:
        return None
    return _layout(g[0], g[1], g[2], g[3], m, pads)


# the recover keyboard of src/gui/screens/mnemonic.py:187-223: trace_sim's keys (_RECOVER_KEYS,
# :535-538), put back in their rows - of ten, nine, eight and three
def _recover_map():
    k = ts._RECOVER_KEYS
    return k[:10] + ["\n"] + k[10:19] + ["\n"] + k[19:27] + ["\n"] + k[27:] + [""]


def _pads(scr):
    """The button matrices a finger can reach on `scr`, with the rectangles of their keys:
    the PIN pad (replayed: no object), the screen's visible keyboard over the map the legacy
    keeps (the page of the input keyboard in _trace_extra, as trace_sim reads it, :553-555),
    and the autocomplete bar of the recovery screen over the map trace_sim pins."""
    from gui.screens.input import InputScreen, NumericScreen, DerivationScreen
    name = type(scr).__name__
    pads = []
    if name == "PinScreen" and STATE["pin"] is not None:
        pads.append({"kind": "pin", "keys": STATE["pin"]})
    kb = getattr(scr, "kb", None)
    m = kind = None
    if kb is not None and hasattr(kb, "get_hidden") and not kb.get_hidden():
        if name == "InputScreen":
            m = InputScreen.CHARSET_EXTRA if getattr(scr, "_trace_extra", False) else InputScreen.CHARSET
            kind = "input"
        elif name == "NumericScreen":
            m, kind = NumericScreen.NUMERIC_CHARSET, "digits"
        elif name == "DerivationScreen":
            m, kind = DerivationScreen.PATH_CHARSET, "digits"
        elif name == "RecoverMnemonicScreen":
            m, kind = _recover_map(), "recover"
    if m is not None:
        rects = _btnm_keys(kb, m)
        if rects:
            pads.append({"kind": kind, "keys": rects})
    ac = getattr(scr, "autocomplete", None)
    if ac is not None and name == "RecoverMnemonicScreen":
        m = ts._PINNED_MAPS.get(id(scr))
        if m is None:
            m = scr.lookup("", 4) + [""]
        rects = _btnm_keys(ac, m)
        if rects:
            pads.append({"kind": "autocomplete", "keys": rects})
    return pads


def _areas(scr):
    """[(attribute, box, what is said)] of the screen's text areas, top to bottom."""
    out = []
    for attr in dir(scr):
        if attr.startswith("_") or attr in ts._ATTR_SKIP:
            continue
        try:
            v = getattr(scr, attr)
        except Exception:
            continue
        if type(v).__name__ != "ta" or not hasattr(v, "get_pwd_mode"):
            continue
        g = ts._geom(v)
        if g is None:
            continue
        out.append((attr, g, area_entry(v.get_text(), v.get_pwd_mode())))
    out.sort(key=lambda a: (a[1][1], a[1][0]))
    return out


def _untappable(scr):
    """What a finger can land on that this oracle cannot act on: the word table of the mnemonic
    screens and the 12/24-words switch (both read the indev point on RELEASED, mnemonic.py:105-116;
    the switch's toggle is its own signal's), as (attribute, box)."""
    out = []
    for attr in ("table", "switch"):
        try:
            v = getattr(scr, attr)
        except Exception:
            continue
        if v is None or not hasattr(v, "get_coords"):
            continue
        g = ts._geom(v)
        if g:
            out.append((attr, g))
    return out


def _inside(g, x, y):
    return g[0] <= x < g[0] + g[2] and g[1] <= y < g[1] + g[3]


def _under(scr, x, y):
    """What is under the point, in the order the port's hit goes (tap.rs:30-50): the registered
    buttons, then the keys of the pads; a blank key, a text area and an untappable widget take
    no tap; else nothing."""
    for b in ts._registered_buttons(scr):
        g = ts._geom(b["btn"])
        if g and _inside(g, x, y):
            return ("button", b, ts._button_text(scr, b, g), None)
    for pad in _pads(scr):
        for index, r in enumerate(pad["keys"]):
            if _inside(r, x, y):
                if r[4] in ("", " "):
                    return ("blank", r[4], r[4], None)
                return ("key", pad, r[4], index)
    for attr, g, said in _areas(scr):
        if _inside(g, x, y):
            return ("area", attr, attr, None)
    for attr, g in _untappable(scr):
        if _inside(g, x, y):
            return ("untappable", attr, attr, None)
    return ("none", None, None, None)


def _hit(under):
    if under[0] == "none":
        return None
    return {"kind": under[0], "name": under[2]}


class _KeyBtn:
    """Stands in for the button matrix a keyboard callback asks of its object (trace_sim's
    _FakeBtn, :632-645) and answers get_btn_ctrl from the REAL matrix where one is given:
    RecoverMnemonicScreen.callback returns on an INACTIVE key by that call (mnemonic.py:323),
    and trace_sim's stand-in answers 0 there."""

    def __init__(self, text, num, kb):
        self._t = text
        self._n = num
        self._kb = kb

    def get_active_btn_text(self):
        return self._t

    def get_active_btn(self):
        return self._n

    def get_btn_ctrl(self, num, ctrl):
        if self._kb is None:
            return 0
        return self._kb.get_btn_ctrl(num, ctrl)


def _pressed(scr, under):
    """What the indev does to the object a finger lands on (lv_indev.c:764-767): its callback
    with LV_EVENT_PRESSED. The on_release wrapper ignores it (decorators.py:34-40)."""
    if under[0] != "button":
        return
    b = under[1]
    cb = b.get("cb")
    if cb is None or not callable(cb):
        cb = b["btn"].get_event_cb()
    if cb is not None and callable(cb):
        cb(b["btn"], lv.EVENT.PRESSED)


def _lift(scr, under):
    """The finger lifts off what its last reading found: RELEASED to a button (trace_sim's
    _press, what the indev sends at lift, lv_indev.c:854-886) or to the callback of a key
    through the stand-in; nothing on no control. True when a control was reached."""
    if under[0] == "button":
        return ts._press(scr, under[1]) is None
    if under[0] != "key":
        return False
    pad, name, index = under[1], under[2], under[3]
    if pad["kind"] == "autocomplete":
        scr.select_word(_KeyBtn(name, index, None), lv.EVENT.RELEASED)
        ts._pin_autocomplete_map(scr)
    elif pad["kind"] == "recover":
        scr.callback(_KeyBtn(name, index, scr.kb), lv.EVENT.RELEASED)
        ts._pin_autocomplete_map(scr)
    else:
        # the input, PIN, numeric and derivation pads: their callbacks read no button control
        ts._press_key(scr, index, name)
    return True


# --------------------------------------------------------------------------- the observation
def _screen_of(snap, scr):
    """The snapshot's screen fields: event, class, popup, labels and buttons - its `widgets`
    are left out whole (a password area's real text is among them, trace_sim.py:303-309), and
    so are the title and note labels (the port's screen event does not list them) and the
    anti-phishing words of a PIN screen, which are said apart."""
    words = None
    try:
        if hasattr(scr, "words") and hasattr(scr.words, "get_text"):
            words = scr.words.get_text()
    except Exception:
        words = None
    drop = {snap.get("title"), snap.get("note"), words}
    labels = [l for l in snap.get("labels") or [] if l is not None and l != "" and l not in drop]
    buttons = [{"text": b.get("text"), "key": bool(b.get("key"))} for b in snap.get("buttons") or []]
    return {"event": "screen", "screen": snap.get("screen"), "popup": bool(snap.get("popup")),
            "labels": labels, "buttons": buttons, "anti_phishing_words": words}


def _step(gui):
    """The record of the step, shaped as the port's touch_seq.rs (:238-246): the event as taken,
    the pointer reading, the screen, what the screen holds and the lines said since the last
    observe - the text of no area anywhere in it. A step after the one that released or blocked
    the screen is its `unreachable` record; the step that did it is observed in full and carries
    the flag (`released`, `modal`), for that lift is the last reading of the screen."""
    scr = gui.scr
    if STATE["unreachable"] and STATE["step"] != STATE.get("blocked_at"):
        return {"step": STATE["step"], "event": STATE["event"], "unreachable": STATE["unreachable"]}
    try:
        snap = ts.snapshot(scr, popup=gui.background is not None)
    except Exception as e:
        snap = {"event": "screen", "screen": type(scr).__name__, "popup": gui.background is not None,
                "buttons": [], "labels": []}
        STATE["snapshot_error"] = "%s: %s" % (type(e).__name__, str(e))
    buttons = []
    for b in ts._registered_buttons(scr):
        g = ts._geom(b["btn"])
        try:
            enabled = not (b["btn"].get_state() & lv.btn.STATE.INA)
        except Exception:
            enabled = None
        buttons.append({"text": ts._button_text(scr, b, g), "enabled": enabled, "key": False})
    keys = []
    try:
        for key, inactive in ts._keyboard_keys(scr):
            buttons.append({"text": key, "enabled": not inactive, "key": True})
            if key:
                keys.append(key)
    except Exception as e:
        STATE["keys_error"] = "%s: %s" % (type(e).__name__, str(e))
    keys = sorted(set(keys))
    screen = _screen_of(snap, scr)
    screen["seq"] = gui.seq
    step = {"step": STATE["step"], "event": STATE["event"], "pointer": STATE.get("pointer"),
            "screen_queried": not STATE["down"], "screen": screen,
            "widgets": {"template": STATE["template"], "buttons": buttons, "keys": keys,
                        "areas": [said for _, _, said in _areas(scr)]},
            "said": list(gui.said), "hit": STATE["hit"], "on": STATE["on"]}
    for name in ("released", "modal", "snapshot_error", "keys_error", "host"):
        if STATE.get(name):
            step[name] = STATE[name]
    return step


def _take_event(cmd):
    if cmd.get("event") is not None:
        STATE["event"] = cmd.get("event")
        STATE["step"] = cmd.get("step", STATE["step"])
    STATE["pointer"] = None
    STATE["hit"] = STATE["on"] = None


def _observe(gui, cmd):
    step = _step(gui)
    gui.said = []
    return step


# --------------------------------------------------------------------------- the commands
@_command("hello")
def _hello(gui, cmd):
    return {"touch_seq": True, "v": 1, "seam": SEAM, "network": NETWORK, "code": CODE,
            "legacy_root": LEGACY_ROOT, "phrase": "set" if PHRASE else "none",
            "pin_pad": "replayed from the nine bytes rng gave the pad's shuffle (input.py:229-236)",
            "clock": "not injectable in the legacy simulator: a clock event is observed and moves nothing"}


@_command("show", async_=True)
async def _show(gui, cmd):
    mode = cmd.get("mode")
    if gui.background is not None:
        # a popup of a host request is still open: AsyncGUI.load_screen waits on it forever
        gui.background = None
    gc.collect()
    scr = _build(mode, gui)
    if scr is None:
        return {"unreachable": "oracle-gap: no legacy screen is named for mode %r" % mode}
    await gui.load_screen(scr)
    # the show's own screen event is the show, not something the step made the device say: the
    # port's boot says nothing either (its first screen is read by the observe, not said)
    gui.said = []
    STATE["mode"] = mode
    STATE["template"] = cmd.get("template")
    STATE["down"] = False
    STATE["under"] = ("none", None, None, None)
    STATE["unreachable"] = STATE["released"] = STATE["blocked_at"] = None
    for name in ("modal", "snapshot_error", "keys_error", "host"):
        STATE[name] = None
    _take_event({"event": {"t": "boot", "state": cmd.get("state"), "wallet": cmd.get("wallet")}, "step": 0})
    if type(scr).__name__ == "PinScreen" and STATE["pin"] is None:
        why = STATE["pin_how"]
        return {"unreachable": "oracle-gap: the PIN pad's shuffled order could not be verified at boot: %s" % why,
                "at_step": 0}
    return {"step": _observe(gui, cmd), "geometry": _geometry(scr), "class": type(scr).__name__,
            "pin_pad": STATE["pin_how"], "channel_waits": gui.waits}


@_command("reset", async_=True)
async def _reset(gui, cmd):
    if gui.background is not None:
        gui.background = None
    gc.collect()
    scr = _build(STATE["mode"], gui)
    if scr is None:
        return {"unreachable": "oracle-gap: no legacy screen is named for mode %r" % STATE["mode"]}
    await gui.load_screen(scr)
    gui.said = []  # as in `show`: the load's screen event is the show, not something said
    STATE["down"] = False
    STATE["under"] = ("none", None, None, None)
    STATE["unreachable"] = STATE["released"] = STATE["blocked_at"] = None
    for name in ("modal", "snapshot_error", "keys_error", "host"):
        STATE[name] = None
    _take_event(cmd)
    if type(scr).__name__ == "PinScreen" and STATE["pin"] is None:
        STATE["unreachable"] = "the PIN pad's shuffled order could not be verified: %s" % STATE["pin_how"]
    return {"step": _observe(gui, cmd), "geometry": _geometry(scr), "pin_pad": STATE["pin_how"]}


@_command("touch")
def _touch(gui, cmd):
    _take_event(cmd)
    if STATE["unreachable"]:
        return _step(gui)
    scr = gui.scr
    phase = cmd.get("phase")
    if phase == "up":
        if STATE["down"]:
            under = STATE["under"]
            reached = _lift(scr, under)
            STATE["pointer"] = {"phase": "up", "x": STATE["x"], "y": STATE["y"], "tap": bool(reached)}
            STATE["hit"] = _hit(under)
            STATE["on"] = {"kind": under[0], "name": under[2]}
            STATE["down"] = False
            _after_lift(gui, scr, under)
    else:
        x, y = cmd.get("x"), cmd.get("y")
        under = _under(scr, x, y)
        if not STATE["down"]:
            _pressed(scr, under)
            STATE["pointer"] = {"phase": "down", "x": x, "y": y, "tap": False}
        else:
            # a finger that moves onto another button presses it (lv_indev.c:727-731, :764)
            old = STATE["under"]
            if under[0] == "button" and (old[0] != "button" or old[1] is not under[1]):
                _pressed(scr, under)
            STATE["pointer"] = {"phase": "move", "x": x, "y": y, "tap": False}
        STATE["x"], STATE["y"], STATE["under"] = x, y, under
        STATE["down"] = True
        STATE["hit"] = _hit(under)
        STATE["on"] = {"kind": under[0], "name": under[2]}
    return _observe(gui, cmd)


def _after_lift(gui, scr, under):
    """What a lift may leave: a screen that released (the stand-in has no caller for its value:
    AsyncGUI's result() would return), or the exit modal of the recovery screen, which the
    snapshot cannot see and the oracle cannot tap (mnemonic.py:346-386). The step of the lift is
    still observed in full (`blocked_at`); the steps after it are unreachable."""
    step = STATE["step"]
    try:
        waiting = scr.waiting
    except Exception:
        waiting = True
    if not waiting:
        STATE["released"] = step
        STATE["unreachable"] = "the screen released at step %d: the stand-in has no caller for its value" % step
    elif under[0] == "key" and under[1]["kind"] == "recover" and under[2] == lv.SYMBOL.LEFT + " Back":
        STATE["modal"] = step
        STATE["unreachable"] = ("the exit modal of the recovery screen opened at step %d: "
                                "the snapshot cannot see it and the oracle cannot tap it" % step)
    else:
        return
    STATE["blocked_at"] = step


@_command("observe")
def _observe_cmd(gui, cmd):
    _take_event(cmd)
    return _observe(gui, cmd)


@_command("peek")
def _peek(gui, cmd):
    """Whether a popup is up (what the host's `before_response` waits for); nothing consumed."""
    popup = gui.background is not None
    out = {"popup": popup, "screen": type(gui.scr).__name__ if gui.scr is not None else None, "buttons": []}
    if popup and gui.scr is not None:
        try:
            for b in ts._registered_buttons(gui.scr):
                out["buttons"].append({"text": ts._button_text(gui.scr, b, ts._geom(b["btn"])),
                                       "confirms": bool(b["has_value"] and b["value"] is True)})
        except Exception as e:
            out["error"] = str(e)
    return out


@_command("confirm")
def _confirm(gui, cmd):
    """The confirming button of a popup, as mp_oracle._confirm answers True: the registered
    button whose value is True (Prompt's, prompt.py:24-28)."""
    scr = gui.scr
    for b in ts._registered_buttons(scr):
        if b["has_value"] and b["value"] is True:
            err = ts._press(scr, b)
            return {"confirmed": ts._button_text(scr, b, ts._geom(b["btn"])) if err is None else None,
                    "error": err}
    return {"unreachable": "oracle-gap: the popup %s holds no button that confirms" % type(scr).__name__}


@_command("geometry")
def _geometry_cmd(gui, cmd):
    return _geometry(gui.scr)


@_command("host")
def _host(gui, cmd):
    """What the host paths left: the exception the USB host's loop recorded (hosts/core.py:118-121)."""
    return {"host_errors": list(gui.device.host_errors)}


def _geometry(scr):
    """The rectangles of the screen's controls, [x, y, w, h, name] by kind, in the device's own
    pixels (HOR_RES x VER_RES, gui/common.py:11-12): the coordinates lv_obj_get_coords reports,
    the same 480x800 space the port's layout names. Said apart from the trace, never compared.
    The PIN pad's box is not read - its object is a local (input.py:226): it is where its source
    puts it, 480x480 at the bottom, 100 up (:238-240)."""
    from gui.common import HOR_RES, VER_RES
    buttons, keys, areas, untappable = [], [], [], []
    for b in ts._registered_buttons(scr):
        g = ts._geom(b["btn"])
        if g:
            buttons.append(g + [ts._button_text(scr, b, g)])
    for pad in _pads(scr):
        for r in pad["keys"]:
            if r[4] not in ("", " "):
                keys.append(r)
    for attr, g, said in _areas(scr):
        areas.append(g + [attr])
    for attr, g in _untappable(scr):
        untappable.append(g + [attr])
    return {"keys": keys, "buttons": buttons, "areas": areas, "untappable": untappable,
            "space": "the device's own %dx%d pixels (lv_obj_get_coords), the port's layout space" % (HOR_RES, VER_RES),
            "pin_pad": STATE["pin_how"], "pads": [{"kind": p["kind"], "keys": len(p["keys"])} for p in _pads(scr)]}


# --------------------------------------------------------------------------- building the screens
def _build(mode, gui):
    """The real screen class with the arguments of its call site (touch_oracle_design.md §2.5)."""
    from gui.screens import InputScreen, PinScreen, NumericScreen, DerivationScreen
    from gui.screens import NewMnemonicScreen, RecoverMnemonicScreen
    from embit import bip39
    from helpers import gen_mnemonic, fix_mnemonic
    from gui.common import HOR_RES, VER_RES
    keystore = gui.device.keystore
    STATE["pin"] = None
    STATE["pin_how"] = None
    if mode == "input.passphrase":
        return InputScreen(title="Enter your passphrase:",
                           note="This passphrase creates a completely different set of keys\n"
                                "and it is never stored on the device. Don't forget it!", suggestion="")
    if mode == "wallet.rename":
        return InputScreen(title="Enter new wallet name", note="", suggestion="", min_length=1, strip=True)
    if mode == "wallet.name_input":
        return InputScreen(title="Name your wallet", note="", suggestion="", min_length=1, strip=True)
    if mode == "storage.name":
        return InputScreen(title="Enter a name for this seed",
                           note="Naming your seeds allows you to store multiple.\n"
                                "Give each seed a unique name!", suggestion="", min_length=1, strip=True)
    if mode == "pin.enter":
        return _pin_screen(gui, PinScreen, "Enter your PIN code", "Do you recognize these words?", HOR_RES, VER_RES)
    if mode == "pin.setup.choose":
        return _pin_screen(gui, PinScreen, "Choose your PIN code",
                           "Remember these words,they will stay the same on this device.", HOR_RES, VER_RES)
    if mode == "numeric.account":
        return NumericScreen(current_val=str(gui.device.apps[0].account))
    if mode == "derivation.input":
        return DerivationScreen()
    if mode == "mnemonic.recover":
        return RecoverMnemonicScreen(bip39.mnemonic_is_valid, bip39.find_candidates, fix_mnemonic)
    if mode == "mnemonic.new":
        return NewMnemonicScreen(gen_mnemonic, bip39.WORDLIST, fix_mnemonic)
    return None


def _pin_screen(gui, PinScreen, title, note, HOR_RES, VER_RES):
    """PinScreen as RAMKeyStore.get_pin and setup_pin build it (src/keystore/ram.py:302-333),
    with the bytes its shuffle draws recorded from rng.get_random_bytes - a Python module at
    the pin (src/rng.py), so the record is a plain wrapper and nothing of the lvgl module is
    touched. The pad is replayed from them after, and only when exactly nine one-byte draws
    were made: anything else is a construction this oracle does not understand, and pin.* is
    `unreachable` for it - never a guess at the order."""
    keystore = gui.device.keystore
    calls = []
    real = _rng.get_random_bytes

    def recording(nbytes):
        out = real(nbytes)
        calls.append(out)
        return out

    _rng.get_random_bytes = recording
    try:
        scr = PinScreen(title=title, note=note, get_word=keystore.get_auth_word,
                        subtitle=keystore.pin_subtitle, with_cancel=False)
    finally:
        _rng.get_random_bytes = real
    pads = _theme_pads()
    if len(calls) != 9 or any(len(c) != 1 for c in calls):
        STATE["pin_how"] = "the pad's shuffle drew %d calls, not nine one-byte draws" % len(calls)
    elif pads is None:
        STATE["pin_how"] = "the theme's btnm.bg paddings could not be read"
    else:
        m = _pin_map(calls)
        STATE["pin"] = _layout(0, VER_RES - HOR_RES - 100, HOR_RES, HOR_RES, m, pads)
        STATE["pin_how"] = ("replayed from the nine bytes rng gave the shuffle (input.py:229-236), "
                            "laid out by lv_btnm_set_map over the theme's paddings")
    return scr


# last, after everything it calls is defined: trace_sim's import instruments the gui, defines
# TraceGUI, patches identity into it and ends with `import main; main.main(network=NETWORK)`,
# which reaches the stand-in above and boots this oracle's device (trace_sim.py:902-903)
import trace_sim  # noqa: E402,F401
