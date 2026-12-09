#!/usr/bin/env python3
"""Run a recorded story on the board over the direct console path, spike helper.

usage: story_direct.py <story-id> [wipe]      wipe: factory-fresh the board first (!wipe)
"""
import json
import sys
import time
from pathlib import Path

import board
import direct

LOG = []
raw_path = "/tmp/opencode/hil-spike/story-direct.raw.bin"

SPEC = Path("/root/rewrite/specte-rs/spec/stories/recorded.json")


def load_story(story_id):
    d = json.loads(SPEC.read_text())
    stories = d if isinstance(d, list) else d.get("stories", d)
    it = stories if isinstance(stories, list) else stories.values()
    return next(x for x in it if x.get("id") == story_id)


def to_cmd(step):
    a = step["action"]
    if a == "pin":
        return {"cmd": "pin", "value": step["value"]}
    if a == "click":
        return {"cmd": "click", "text": step["label"]}
    return {"cmd": a, "value": step.get("value")}


class D:
    def __init__(self, ser):
        self.ser = ser
        self.events = []
        direct.RAW = open(raw_path, "wb")

    def command(self, cmd, timeout=90):
        t0 = time.monotonic()
        n0 = len(self.events)
        self.ser.write((json.dumps(cmd) + "\n").encode())
        ack = scr = None
        while time.monotonic() - t0 < timeout and scr is None:
            n = len(self.events)
            self.events += direct.collect(self.ser, 0.3)
            for e in self.events[n:]:
                e.pop("_t", None)
                LOG.append({"at": round(time.monotonic() - self.t_run, 2), "step": cmd.get("value"),
                            "event": e.get("event"), "seq": e.get("seq"), "raw": (e.get("raw") or "")[:40]})
            new = self.events[n0:]
            if ack is None:
                ack = next((e for e in new if e.get("event") == "ack" and e.get("cmd") == cmd["cmd"]), None)
            if ack is not None:
                scr = next((e for e in new if e.get("event") == "screen" and e.get("seq", 0) >= ack.get("seq", 0)), None)
        return ack, scr, time.monotonic() - t0


if __name__ == "__main__":
    story_id = sys.argv[1]
    story = load_story(story_id)
    ser = direct.open_console()
    try:
        d = D(ser)
        d.t_run = time.monotonic()
        if len(sys.argv) > 2 and sys.argv[2] == "wipe":
            print(json.dumps({"start": time.strftime("%H:%M:%S"), "wipe": True}), flush=True)
            ser.write(b"!wipe\n")
            boot = direct.collect(ser, 45, until=lambda e: e.get("event") == "screen" and e.get("screen") == "PinScreen")
            print(json.dumps({"boot_screens": [[e.get("_t"), e.get("title")] for e in boot if e.get("event") == "screen"]}), flush=True)
            d.events += boot
        time.sleep(2)
        d.events += direct.collect(ser, 1)
        passed = 0
        for i, step in enumerate(story["steps"]):
            cmd = to_cmd(step)
            ack, scr, dt = d.command(cmd)
            r = board.check(scr, step["expect"])
            r.update(step=i + 1, cmd=cmd, ack=ack, secs=round(dt, 2), got=board.brief(scr))
            print(json.dumps(r, ensure_ascii=False)[:700], flush=True)
            if not r["pass"]:
                break
            passed += 1
        print(json.dumps({"story": story_id, "steps_passed": passed, "steps_total": len(story["steps"]),
                          "end": time.strftime("%H:%M:%S")}), flush=True)
        json.dump(LOG, open("/tmp/opencode/hil-spike/story-direct.log.json", "w"), indent=0)
    finally:
        ser.close()
