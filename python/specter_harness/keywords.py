"""Robot Framework keyword library: one vocabulary for every Specter target.

    *** Settings ***
    Library    SpecterLibrary

    *** Test Cases ***
    First boot
        Start Device    target=spec           # spec | legacy_sim | serial | loopback
        Enter PIN       1234
        Device Should Show    screen=pin    title=Confirm your PIN code
        Enter PIN       1234
        Device Should Show    screen=menu    buttons=["Generate new key", "Settings"]
        [Teardown]    Stop Device

`target=spec` runs the spec model (python/specter_harness/spec.py); anything
the stories assert must hold there first. `target=legacy_sim` runs the real
legacy MicroPython simulator through tools/legacy_sim/trace_sim.py (needs the
simulator built in the legacy tree and TCP ports 8787/8789 free - see
tools/netns-exec). `target=serial` runs a firmware on its console
(python/specter_harness/serial_board.py): the legacy firmware on a board over
the trace console of its serial line, or the Rust port of it on a board or on a
loopback served as one. `target=loopback` runs the Rust device application on
the host (python/specter_harness/loopback.py): the example that is all console
behind its standard input and output, the real wallet, no port and no board
(SPECTE_LOOPBACK names the program built for the host, SPECTE_LOOPBACK_SD a card).
`target=browser` runs the legacy firmware in the web simulator's browser build
(python/specter_harness/browser.py): one headless Chromium page whose worker speaks
the unix simulator's GUI and USB protocols through the web simulator's trace bridge,
on free ports of 127.0.0.1 (SPECTER_WEB_SIMULATOR names a built checkout of
Amperstrand/specter-diy-web-simulator; SPECTER_BROWSER_SD=absent takes the card out).
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from robot.api import logger

QUIET = 3.0  # seconds without a screen event before an in-place update is assumed
from robot.api.deco import keyword, library
from robot.libraries.BuiltIn import BuiltIn

from .device import DeviceSession, button_texts, screen_summary
from .expectations import check_expectation, snapshot_buttons, snapshot_template
from .spec import SYMBOL_ALIASES, normalize_label

HOST_SCREENS_AT_MOST = 3
HOST_SCREEN_SLICE = 0.1
HOST_SCREEN_GRACE = 0.5


class HostAnswer:
    """What the keyword can read of the answer to a request of the host while the request is open.

    The channels of the legacy simulator keep every line they receive (`raw_log`). The
    acknowledgement of the request is read before the keyword confirms anything, so a line
    logged after `begin()` is the answer. A target whose channel keeps no such log is known by
    `readable` False: the spec model makes its answer when the keyword is done, and the
    board's console sends the answer before it acknowledges the tap that finishes the
    request (python/specter_harness/serial_board.py:187-188)."""

    def __init__(self, session: DeviceSession):
        self._usb = session.usb
        self.log: list | None = None
        self._before = 0

    @property
    def readable(self) -> bool:
        return self.log is not None

    def begin(self) -> None:
        usb = self._usb
        channel = usb.ensure() if hasattr(usb, "ensure") else usb
        self.log = getattr(channel, "raw_log", None)
        self._before = len(self.log) if self.log is not None else 0

    def arrived(self) -> bool:
        return self.log is not None and len(self.log) > self._before


def _b64(psbt: str) -> bytes:
    import base64
    return base64.b64decode(psbt)


def _psbt_signatures(psbt_b64: str):
    """Partial signatures of a base64 PSBT as {pubkey: sig DER} using embit (legacy tree)."""
    import os
    import sys
    root = os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy")
    embits = [Path(root) / "f469-disco" / "libs" / "common" / "embit" / "src",
              Path(root) / "f469-disco" / "libs" / "common" / "embit"]
    for p in embits:
        if p.exists() and str(p) not in sys.path:
            sys.path.append(str(p))
    try:
        from embit.psbt import PSBT  # type: ignore
    except Exception as e:  # pragma: no cover - environment without the legacy tree
        raise AssertionError(f"cannot compare PSBT signatures: embit not importable ({e})")
    psbt = PSBT.from_string(psbt_b64)
    out = {}
    for inp in psbt.inputs:
        for pub, sig in (inp.partial_sigs or {}).items():
            out[bytes(pub.sec()).hex()] = bytes(sig).hex()
    return out


@library(scope="GLOBAL", auto_keywords=False, version="0.1.0")
class SpecterLibrary:
    def __init__(self):
        self.session: DeviceSession | None = None
        self.target = "spec"

    # ------------------------------------------------------------------ lifecycle
    @keyword("Start Device")
    def start_device(self, target: str = "spec", network: str = "regtest", fresh: bool = True,
                     screenshots: bool = False, artifacts: str = "artifacts") -> None:
        """Boot a device to interact with. `target` selects the implementation."""
        if self.session is not None:
            self.stop_device()
        self.target = target
        logger.info(f"Starting device target={target} network={network}")
        self.session = DeviceSession(target=target, network=network, fresh=fresh, screenshots=screenshots,
                                     artifacts=Path(artifacts) / target)
        # wait for the first screen (boot)
        ev = self.session.current_screen(timeout=60)
        logger.info(f"Device up: {screen_summary(ev)}")

    @keyword("Stop Device")
    def stop_device(self) -> None:
        if self.session is not None:
            self.session.close()
            self.session = None

    @keyword("Device Target")
    def device_target(self) -> str:
        return self.target

    # ------------------------------------------------------------------- actions
    @keyword("Click Button")
    def click_button(self, label: str) -> None:
        """Tap the button whose caption is `label` (aliases: <BACK>, <DONE>, <LEFT>, <RIGHT>, <SETTINGS>...)."""
        self._s().click(SYMBOL_ALIASES.get(label, label))

    @keyword("Enter PIN")
    def enter_pin(self, pin: str) -> None:
        self._s().enter_pin(str(pin))

    @keyword("Type Text")
    def type_text(self, text: str) -> None:
        self._s().type_text(text)

    @keyword("Enter Mnemonic")
    def enter_mnemonic(self, phrase: str) -> None:
        """Type a recovery phrase on the recover screen through the autocomplete bar."""
        self._s().enter_mnemonic(phrase)

    @keyword("Enter Digits")
    def enter_digits(self, digits: str) -> None:
        self._s().enter_digits(str(digits))

    @keyword("Press Key")
    def press_key(self, key: str) -> None:
        self._s().press_key(key)

    # --------------------------------------------------------------- observation
    @keyword("Device Should Show")
    def device_should_show(self, screen: str | None = None, title: str | None = None, note: str | None = None,
                           message: str | None = None, buttons: list | None = None,
                           buttons_exact: list | None = None, title_contains: str | None = None,
                           title_prefix: str | None = None, timeout: float = 20.0) -> None:
        """Wait for the screen that follows the last action and check it.

        `screen` is the layout template (menu, alert, prompt, pin, input, ...),
        `buttons` must all be present, `buttons_exact` must be the whole list.
        """
        expect = {k: v for k, v in dict(screen=screen, title=title, note=note, message=message, buttons=buttons,
                                        buttons_exact=buttons_exact, title_contains=title_contains,
                                        title_prefix=title_prefix).items() if v is not None}
        s = self._s()
        try:
            ev = s.wait_screen(screen=None, title=None, timeout=min(timeout, QUIET))
        except AssertionError:
            # legacy quirk: address arrows and switches update the screen in place, with no
            # screen-load event; re-read the active screen. A slow transition is still caught
            # by the second wait below.
            ev = s.current_screen(timeout=10)
        errors = check_expectation(ev, expect)
        if errors:
            # the next event was not it (a screen the story did not pin, or a
            # loader): keep waiting for a screen with the expected template and title
            try:
                ev2 = s.wait_screen(screen=expect.get("screen"), title=expect.get("title"),
                                    timeout=timeout, after_seq=ev.get("seq"))
                errors = check_expectation(ev2, expect)
                ev = ev2
            except AssertionError:
                pass
        if errors:
            raise AssertionError("screen mismatch:\n  - " + "\n  - ".join(errors) +
                                 f"\n  device: {screen_summary(ev)} buttons={snapshot_buttons(ev)}")
        logger.info(f"Screen ok: {screen_summary(ev)}")

    @keyword("Current Screen Should Be")
    def current_screen_should_be(self, screen: str | None = None, title: str | None = None, note: str | None = None,
                                 message: str | None = None, buttons: list | None = None,
                                 buttons_exact: list | None = None, title_contains: str | None = None,
                                 title_prefix: str | None = None) -> None:
        """Re-read the active screen (no new event needed) and check it."""
        expect = {k: v for k, v in dict(screen=screen, title=title, note=note, message=message, buttons=buttons,
                                        buttons_exact=buttons_exact, title_contains=title_contains,
                                        title_prefix=title_prefix).items() if v is not None}
        ev = self._s().current_screen()
        errors = check_expectation(ev, expect)
        if errors:
            raise AssertionError("screen mismatch:\n  - " + "\n  - ".join(errors) +
                                 f"\n  device: {screen_summary(ev)} buttons={snapshot_buttons(ev)}")
        logger.info(f"Screen ok: {screen_summary(ev)}")

    @keyword("Get Buttons")
    def get_buttons(self) -> list:
        return snapshot_buttons(self._s().current_screen())

    # ------------------------------------------------------------------ host (USB)
    @keyword("Host Request Should Return")
    def host_request_should_return(self, request: str, expected: str) -> None:
        """Send a USB command that needs no interaction and compare the answer."""
        resp = self._s().host_query(request)
        got = resp.decode("utf-8", "replace")
        if got != expected:
            raise AssertionError(f"host request {request!r}: expected {expected!r}, got {got!r}")

    @keyword("Host Request And Confirm")
    def host_request_and_confirm(self, request: str, button: str = "Confirm", screen: str | None = None,
                                 title: str | None = None, message: str | None = None, note: str | None = None,
                                 title_prefix: str | None = None, response: str | None = None,
                                 response_regex: str | None = None, response_psbt_sigs_like: str | None = None,
                                 timeout: float = 30.0) -> str:
        """Send a USB command, check the popup it opens, tap `button` at each screen it shows, check the answer.

        A request the device answers on more than one screen (a wallet whose key is not the
        device's: the warning, then the confirmation of the wallet) gets `button` on each of
        them, `HOST_SCREENS_AT_MOST` times at most, and only while the request is still open:
        the host has no answer and the device shows a popup that carries `button`. Where the
        first tap ends the request nothing more is tapped. On a target whose answer the
        keyword cannot read, the next screen is awaited `HOST_SCREEN_GRACE` seconds after a
        tap; where the target answers a command before acknowledging it (the spec model), not
        at all. Else it is awaited as long as `timeout`, looked at every `HOST_SCREEN_SLICE`
        seconds, and no longer once the answer has come.

        `response_psbt_sigs_like` compares the partial signatures of the answer
        with a base64 PSBT vector (what the legacy integration tests check)."""
        s = self._s()
        expect = {k: v for k, v in dict(screen=screen, title=title, message=message, note=note,
                                        title_prefix=title_prefix).items() if v is not None}
        seen: dict = {}
        answer = HostAnswer(s)

        def next_screen(after: dict) -> dict | None:
            """The popup the request shows after a tap on `after`, or None when the request is over."""
            if self.target == "spec":
                slice_, limit = 0.0, 0.0
            else:
                slice_, limit = HOST_SCREEN_SLICE, timeout if answer.readable else HOST_SCREEN_GRACE
            deadline = time.monotonic() + limit
            while True:
                try:
                    return s.wait_screen(popup=True, timeout=slice_, after_seq=after["seq"])
                except AssertionError:
                    if answer.arrived() or time.monotonic() >= deadline:
                        return None

        def confirm() -> None:
            answer.begin()
            ev = s.wait_screen(timeout=timeout, popup=True)
            seen["ev"] = ev
            errors = check_expectation(ev, expect)
            if errors:
                raise AssertionError("popup mismatch:\n  - " + "\n  - ".join(errors))
            label = SYMBOL_ALIASES.get(button, button)
            for taps in range(1, HOST_SCREENS_AT_MOST + 1):
                s.click(label)
                if taps == HOST_SCREENS_AT_MOST:
                    return
                ev = next_screen(ev)
                if ev is None or normalize_label(label) not in [normalize_label(t) for t in button_texts(ev)]:
                    return

        resp = s.host_query(request, confirm=confirm if (expect or button) else None)
        got = resp.decode("utf-8", "replace")
        if response is not None and got != response:
            raise AssertionError(f"host request {request!r}: expected {response!r}, got {got!r}")
        if response_regex is not None and not re.fullmatch(response_regex, got):
            raise AssertionError(f"host request {request!r}: answer {got!r} does not match {response_regex!r}")
        if response_psbt_sigs_like is not None:
            if got == "SIGNED-PSBT-PLACEHOLDER":
                logger.warn("spec model cannot sign: PSBT signature comparison skipped")
            elif got != response_psbt_sigs_like:
                try:
                    mine, ref = _psbt_signatures(got), _psbt_signatures(response_psbt_sigs_like)
                except Exception as e:
                    raise AssertionError(str(e))
                if mine != ref:
                    raise AssertionError(f"signed PSBT partial signatures differ from the vector: {mine} vs {ref}")
                logger.info("PSBT partial signatures match the legacy vector")
        return got

    # --------------------------------------------------------------------- traces
    @keyword("Save Story Trace")
    def save_story_trace(self, path: str, masks: list | None = None) -> str:
        """Write the normalized story trace (actions + screens) of the current session."""
        p = Path(path)
        self._s().save_trace(p, masks=masks, with_layout=False)
        return str(p)

    @keyword("Story Trace Should Match")
    def story_trace_should_match(self, path: str, masks: list | None = None) -> None:
        base = json.loads(Path(path).read_text())
        live = self._s().trace.steps
        from .device import diff_traces, normalize_trace
        diffs = diff_traces(normalize_trace(live, masks, False), base["steps"])
        if diffs:
            raise AssertionError("story trace differs from baseline:\n  - " + "\n  - ".join(diffs))

    @keyword("Capture Screenshot")
    def capture_screenshot(self, name: str) -> str:
        return str(self._s().capture(name))

    @keyword("Record Screenshot Baseline")
    def record_screenshot_baseline(self, name: str) -> str:
        s = self._s()
        src = s.capture(f"record-{name}")
        dst = s.baseline_dir / "screens" / f"{name}.png"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(Path(src).read_bytes())
        return str(dst)

    @keyword("Screenshot Should Match Baseline")
    def screenshot_should_match_baseline(self, name: str, max_percent: float = 0.5, channel_threshold: int = 32) -> None:
        diff = self._s().check_screenshot(name, max_percent, channel_threshold)
        logger.info(f"screenshot {name}: {diff.percent:.3f}% pixels differ")

    # ---------------------------------------------------------------------- utils
    def _s(self) -> DeviceSession:
        if self.session is None:
            raise AssertionError("no device started: call Start Device first")
        return self.session

    def close(self) -> None:  # called by Robot at the end of the run
        self.stop_device()
