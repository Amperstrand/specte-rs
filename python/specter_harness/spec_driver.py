"""Spec target: the UX spec executed as if it were a device.

Speaks the same three-object protocol as the legacy simulator harness
(gui.command / gui.wait_screen / usb.query), so `DeviceSession` and the Robot
keywords do not know whether a real firmware or the model is behind them.
"""

from __future__ import annotations

import re
import threading

from .spec import SpecError, SpecModel, SYMBOL_ALIASES, load_spec

# responses the model cannot compute; the Robot layer recognises them
PLACEHOLDER_SIGNED = "SIGNED-PSBT-PLACEHOLDER"


def _ack(cmd: str, seq: int, ok: bool = True, error: str | None = None) -> dict:
    return {"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq}


class SpecGUI:
    """ gui.command(dict) -> ack, gui.wait_screen(...), gui.trace, gui.lock """

    def __init__(self, backend: "SpecBackend"):
        self._b = backend
        self.lock = threading.Lock()
        self.trace = backend.model.trace

    def command(self, cmd: dict, timeout: float = 10.0) -> dict:
        m = self._b.model
        kind = cmd.get("cmd")
        try:
            if kind == "click":
                m.act({"do": "click", "label": cmd.get("text", "")})
            elif kind == "set":
                m.act({"do": "click", "label": str(cmd.get("value"))})
            elif kind == "pin":
                m.act_pin(str(cmd.get("value", "")))
            elif kind == "type":
                m.act({"do": "text", "value": cmd.get("value", "")})
            elif kind == "mnemonic":
                m.act({"do": "mnemonic", "value": cmd.get("value", "")})
            elif kind == "digits":
                m.act({"do": "digits", "value": cmd.get("value", "")})
            elif kind == "key":
                value = cmd.get("value", "")
                try:
                    m.act({"do": "key", "value": value[0] if value else value})
                except SpecError:
                    # "<OK> Done" style keys act as buttons on screens without a keyboard callback
                    m.act({"do": "click", "label": value})
            elif kind == "screen":
                m.seq += 1
                m.trace.append(m.snapshot())
            elif kind == "cancel":
                m.act({"do": "click", "label": SYMBOL_ALIASES["<CANCEL>"]})
            elif kind == "quit":
                pass
            else:
                return _ack(kind, m.seq, False, "unknown command")
            return _ack(kind, m.seq)
        except SpecError as e:
            return _ack(kind, m.seq, False, str(e))

    def wait_screen(self, predicate=None, timeout: float | None = None, after_seq: int | None = None) -> dict | None:
        with self.lock:
            for ev in reversed(self.trace):
                if ev.get("event") != "screen":
                    continue
                if after_seq is not None and ev.get("seq", 0) <= after_seq:
                    return None
                if predicate is None or predicate(ev):
                    return ev
                return None
        return None

    def send_line(self, data) -> None:  # protocol compatibility (quit)
        pass

    def close(self) -> None:
        pass


class SpecUSB:
    """ usb.query(bytes, before_response) -> bytes  (USB protocol against the model) """

    def __init__(self, backend: "SpecBackend"):
        self._b = backend
        self.request_lock = threading.Lock()

    def query(self, data: str | bytes, before_response=None) -> bytes:
        m = self._b.model
        request = data.decode() if isinstance(data, bytes) else data
        with self.request_lock:
            was_in_host = m.in_host_request
            m.act({"do": "host", "request": request, "stop_at_prompt": True})
            if m.in_host_request and before_response is not None:
                before_response()
            if m.in_host_request and not m.host_result:
                # no popup was shown: answer from the command tables
                m.host_result = self._b.answer(request)
            m.in_host_request = False
            result = m.host_result or ""
            if m.state == "alert.tx_signed" and m.pending_confirm and m.pending_confirm[0] == "sign":
                # USB answers with the PSBT itself, there is no QR alert
                result = PLACEHOLDER_SIGNED
                m._enter("$pop")
            m.pending_confirm = None
            return str(result).encode()

    def close(self) -> None:
        pass


class SpecBackend:
    def __init__(self, network: str = "regtest", fresh: bool = True):
        self.spec = load_spec()
        self.model = SpecModel(self.spec, start="boot", variables={"pin_set": False, "network": network, "first_boot": True})
        self.gui = SpecGUI(self)
        self.usb = SpecUSB(self)
        self.xvfb = None

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def answer(self, request: str) -> str:
        """Non-interactive host answers (fingerprint, xpub, listwallets, getlabel)."""
        prefix = request.split(" ", 1)[0]
        cmd = self.spec["commands"].get(prefix, {})
        example = cmd.get("example", {})
        if prefix == "fingerprint":
            return self.spec["story_meta"]["test_mnemonic"]["fingerprint"]
        if prefix == "listwallets":
            import json
            return json.dumps([(w["name"] if isinstance(w, dict) else w) for w in self.model.vars.get("wallets", [])])
        if prefix == "getlabel":
            return self.model.vars.get("label") or "Specter-DIY"
        if example.get("response"):
            return example["response"]
        return "success"
