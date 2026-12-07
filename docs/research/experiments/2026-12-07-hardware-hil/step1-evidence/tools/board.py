#!/usr/bin/env python3
import ast
import json
import os
import re
import sys
import time

FIFO = "/tmp/opencode/f469-console.in"
LOG = "/tmp/opencode/f469-console.log"

STORY = [
    ("pin", {"value": "1234"}, {"screen": "pin", "title": "Confirm your PIN code",
                                "buttons": ["Next"], "note_prefix": None}),
    ("pin", {"value": "1234"}, {"screen": "menu", "title": "What do you want to do?",
                                "buttons": ["Generate new key", "Enter recovery phrase",
                                            "Import recovery phrase", "Load key", "Device settings"],
                                "note_prefix": None}),
    ("click", {"text": "Device settings"}, {"screen": "menu", "title": "Device settings",
                                            "buttons": ["Communication", "About this device",
                                                        "Change PIN code", "Reboot", "Wipe the device", "Back"],
                                            "note_prefix": "Firmware version"}),
    ("click", {"text": "About this device"}, {"screen": "alert", "title": "About this device",
                                              "buttons": ["Close"], "note_prefix": None}),
]


def norm(text):
    return "".join(c for c in (text or "") if not 0xE000 <= ord(c) <= 0xF8FF).strip()


class Board:
    def __init__(self):
        self.raw = b""
        self.events = []
        self.text = []
        self.partial = b""
        self.pos = os.path.getsize(LOG)

    def pump(self):
        with open(LOG, "rb") as f:
            f.seek(self.pos)
            data = f.read()
            self.pos = f.tell()
        lines = (self.partial + data).split(b"\n")
        self.partial = lines.pop()
        for line in lines:
            if len(line) < 22 or line[4:5] != b"-" or b" b'" not in line:
                continue
            try:
                chunk = ast.literal_eval(line.split(b" ", 1)[1].decode("ascii", "backslashreplace"))
            except Exception:
                continue
            self.raw += chunk
            while b"\r\n" in self.raw:
                msg, self.raw = self.raw.split(b"\r\n", 1)
                if msg.startswith(b"{"):
                    try:
                        self.events.append((time.time(), json.loads(msg)))
                    except Exception as e:
                        self.text.append("bad json: %r (%s)" % (msg[:120], e))
                elif msg:
                    self.text.append(msg.decode("utf-8", "replace"))

    def send(self, cmd):
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
        os.write(fd, (json.dumps(cmd) + "\n").encode())
        os.close(fd)

    def settle(self, quiet=12.0, timeout=60.0):
        t0 = last = time.time()
        while time.time() - t0 < timeout:
            before = self.pos
            self.pump()
            if self.pos != before:
                last = time.time()
            if time.time() - last >= quiet:
                return True
            time.sleep(0.3)
        return False

    def command(self, cmd, timeout=75):
        t0 = time.time()
        n0 = len(self.events)
        self.send(cmd)
        ack = None
        scr = None
        while time.time() - t0 < timeout and scr is None:
            self.pump()
            if ack is None:
                for _, e in self.events[n0:]:
                    if e.get("event") == "ack" and e.get("cmd") == cmd["cmd"]:
                        ack = e
                        break
            if ack is not None:
                for _, e in self.events[n0:]:
                    if e.get("event") == "screen" and e.get("seq", 0) >= ack.get("seq", 0):
                        scr = e
                        break
            time.sleep(0.2)
        return ack, scr, time.time() - t0


def brief(snap):
    if snap is None:
        return None
    return {"seq": snap.get("seq"), "screen": snap.get("screen"), "popup": snap.get("popup"),
            "title": snap.get("title"), "note": (snap.get("note") or "")[:90],
            "buttons": [norm(b.get("text")) for b in snap.get("buttons", [])]}


TEMPLATE = {"Menu": "menu", "Alert": "alert", "PinScreen": "pin"}
ALIASES = {"<NEXT>": "Next \uf054", "<BACK>": "\uf053 Back", "<OK>": "\uf00c", "<CANCEL>": "\uf053 Cancel"}


def nlabel(label):
    if label is None:
        return ""
    s = re.sub(r"[\uf000-\uf0ff\s]+", " ", label).strip()
    return s if s else label


def check(snap, expect):
    if snap is None:
        return {"pass": False, "checks": {"snapshot": "missing"}}
    have = [nlabel(b.get("text")) for b in snap.get("buttons", [])]
    tpl = TEMPLATE.get(snap.get("screen"), snap.get("screen"))
    screen_ok = tpl == expect["screen"]
    title_ok = (snap.get("title") or "") == expect["title"]
    missing = [b for b in expect["buttons"] if nlabel(ALIASES.get(b, b)) not in have]
    ok = screen_ok and title_ok and not missing
    r = {"pass": ok, "template": tpl, "screen_ok": screen_ok, "title_ok": title_ok, "buttons_missing": missing}
    if expect.get("note_prefix"):
        texts = [snap.get("note") or ""] + list(snap.get("labels") or [])
        r["note_prefix_ok"] = any(t.startswith(expect["note_prefix"]) for t in texts)
    return r


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "screen"
    out = sys.argv[2] if len(sys.argv) > 2 else None
    b = Board()
    print(json.dumps({"start": time.strftime("%H:%M:%S"), "mode": mode}), flush=True)
    if mode == "screen":
        ack, scr, dt = b.command({"cmd": "screen"})
        print(json.dumps({"ack": ack, "secs": round(dt, 1), "screen": brief(scr)}, ensure_ascii=False), flush=True)
    elif mode == "story":
        start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        t_s = time.time()
        quiet = b.settle()
        print(json.dumps({"settle": quiet, "secs": round(time.time() - t_s, 1),
                          "seq_seen": max([e.get("seq", 0) for _, e in b.events] or [0]),
                          "title": next((e.get("title") for _, e in reversed(b.events) if e.get("event") == "screen"), None)}), flush=True)
        passed = 0
        for action, args, expect in STORY[start:]:
            cmd = dict(cmd=action, **args)
            ack, scr, dt = b.command(cmd)
            r = check(scr, expect)
            r.update(step=cmd, ack=ack, secs=round(dt, 1), got=brief(scr))
            print(json.dumps(r, ensure_ascii=False), flush=True)
            if not r["pass"]:
                break
            passed += 1
        print(json.dumps({"story": "crawl.033", "start": start, "steps_passed": passed, "steps_total": len(STORY) - start}), flush=True)
    b.pump()
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"events": [[t, e] for t, e in b.events], "text": b.text}, f, indent=1, ensure_ascii=False)
    print(json.dumps({"end": time.strftime("%H:%M:%S"), "events": len(b.events), "text": b.text[:5]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
