"""Robot Framework keyword library over specter-diy's simulator controller.

    *** Settings ***
    Library    SpecterSim

The simulator itself is started by dogfood/simrig.py; this module only talks to it
through the legacy controller (`util.controller.sim`), so a suite exercises the same
driver code as the legacy tests. USB payloads are bytes on the wire: keywords take and
return text (utf-8, undecodable bytes become U+FFFD); raw bytes go through `Query Hex`.
"""

import robot.api.deco as _deco
from util.controller import sim

ROBOT_AUTO_KEYWORDS = False  # only the decorated functions are keywords

_BUTTONS = {"true": True, "false": False, "none": None}


def _attached():
    if sim.usb is None or sim.gui is None:
        raise RuntimeError("not attached to a simulator: run the suite through simrig.py run")


def _bytes(payload) -> bytes:
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload)
    return str(payload).encode("utf-8")


def _button(value):
    """Robot passes arguments as text unless they are written as `${True}`, `${None}`, `${2}`."""
    if isinstance(value, str):
        low = value.strip().lower()
        if low in _BUTTONS:
            return _BUTTONS[low]
        if low.lstrip("-").isdigit():
            return int(low)
        raise ValueError(f"unknown button {value!r}: use True, False, None or a number")
    return value


def _text(data) -> str:
    return bytes(data).decode("utf-8", errors="replace").strip()


@_deco.keyword("Query")
def query(payload, *buttons):
    """Send a command to the device over USB and return its reply as text. One buttons argument per confirmation the device asks for (True, False, None or a number)."""
    _attached()
    try:
        return _text(sim.query(_bytes(payload), [_button(b) for b in buttons]))
    except AssertionError:
        raise AssertionError(f"the device did not acknowledge the command {str(payload)[:80]!r}")


@_deco.keyword("Query Hex")
def query_hex(hex_payload, *buttons):
    """Send raw bytes given as hex over USB and return the reply as text."""
    return query(bytes.fromhex("".join(str(hex_payload).split())), *buttons)


@_deco.keyword("Send To Display")
def send_to_display(command):
    """Send a raw GUI command to the simulator display: a menu index (pass it as ${1}), a PIN digit, a recovery word."""
    _attached()
    sim.gui.send(command)


@_deco.keyword("Receive From Device")
def receive_from_device():
    """Read the next USB message from the device and return it as text (multi-packet replies)."""
    _attached()
    return _text(sim.usb.receive())
