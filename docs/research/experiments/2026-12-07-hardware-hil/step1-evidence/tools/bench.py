#!/usr/bin/env python3
"""Run a command while holding the bench lock (ai-legion side, like ccid bench.py).

The lock file belongs to user `ubuntu`; with fs.protected_regular=2 root must open
the EXISTING file without O_CREAT. Non-blocking: a held lock skips the run.
"""
import fcntl
import os
import subprocess
import sys

LOCK = "/tmp/amperstrand-bench.lock"


def main():
    fd = os.open(LOCK, os.O_RDWR | os.O_NOFOLLOW)  # never O_CREAT
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("bench lock held by another lane: not touching hardware")
        return 3
    try:
        rc = subprocess.call(sys.argv[1:])
        return rc
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
