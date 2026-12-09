#!/usr/bin/env python3
"""What a Robot output.xml says, one line per test, and the count.

usage: robot_lines.py <output.xml> [<output.xml>...]        (a failed test's first message follows its line)
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET


def lines(path: str) -> list[str]:
    root = ET.parse(path).getroot()
    out = []
    for test in root.iter("test"):
        status = test.find("status").get("status")
        name = test.get("name")
        out.append(f"{name:<52} {status}")
        for msg in test.iter("msg"):
            if status == "FAIL" and "device shows" in (msg.text or ""):
                first = next((l.strip() for l in msg.text.splitlines() if "device shows" in l), "")
                out.append(f"    {first}")
                break
    stats = root.find(".//statistics/total/stat")
    if stats is not None:
        passed, failed = int(stats.get("pass", 0)), int(stats.get("fail", 0))
        out.append(f"{passed} passed, {failed} failed, of {passed + failed} tests")
    return out


def main() -> None:
    for path in sys.argv[1:]:
        for line in lines(path):
            print(re.sub(r" :: .*$", "", line) if " :: " in line else line)


if __name__ == "__main__":
    main()
