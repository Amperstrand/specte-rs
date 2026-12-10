#!/usr/bin/env python3
"""An image of the card, read and written with the DOS tools of the host: never with the code under test.

The card of the port is a file on the host (`--sd=<image>` of the loopback): a raw FAT volume,
as the legacy mounts its card (`pyb.SDCard()` at `/sd`, with no partition table). This tool
makes such a file and reads it back with `mkfs.vfat`, `mtools` and `fsck.fat`. Each command is
one call of a DOS tool, so that what reads an image is never the Rust that wrote it:

    python3 rust/board/tools/sdcard.py make  card.img                 # an empty raw volume of 32 MiB
    python3 rust/board/tools/sdcard.py make  card.img --size 1        # of 1 MiB (FAT12: little room)
    python3 rust/board/tools/sdcard.py list  card.img                 # the root: name, file or directory, size
    python3 rust/board/tools/sdcard.py cat   card.img Default.json    # the bytes of a file, to stdout
    python3 rust/board/tools/sdcard.py put   card.img a.txt a.txt     # a file of the host onto the card
    python3 rust/board/tools/sdcard.py get   card.img a.txt out.txt   # a file of the card onto the host
    python3 rust/board/tools/sdcard.py fsck  card.img                 # fsck.fat -n: the exit code is its own

A file that is not a FAT volume is refused with a clear error, before any tool is called: the
boot sector is read for what a volume says of itself (the jump, the bytes of a sector, the
signature). `list` prints one JSON object per entry. The exit code is 0 when the command did
what was asked, 1 when a DOS tool failed, 2 for a file that is not a volume or a wrong use.

Tests and journeys import the functions (`make`, `list_`, `cat`, `put`, `get`, `fsck`).
`mtype` and `mcopy` give the bytes as they are: no end of line is translated. A function never
ends the interpreter: a tool that could not do what was asked raises `DosFailed`, and a file
that is no volume raises `NotAVolume`.

Tests and journeys import the functions (`make`, `list_`, `cat`, `put`, `get`, `fsck`).
`mtype` and `mcopy` give the bytes as they are: no end of line is translated.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


class NotAVolume(Exception):
    """The file is not a FAT volume."""


class DosFailed(OSError):
    """A DOS tool could not do what was asked of it: its message is the error. An `OSError`,
    so that a tool which catches the failures of a host catches this one too: a journey ends
    as failed, never as passed without having looked."""


@dataclass(frozen=True)
class Entry:
    """One entry of the root of the card, as `os.ilistdir` gives the legacy the entries."""
    name: str
    directory: bool
    size: int


def is_volume(image: Path) -> bool:
    """Whether the file says of itself that it is a FAT volume: the first bytes of its boot
    sector (a jump, a sane count of bytes per sector, the signature at its end)."""
    try:
        with open(image, "rb") as held:
            boot = held.read(512)
    except OSError:
        return False
    if len(boot) < 512 or boot[510:512] != b"\x55\xaa" or boot[0] not in (0xEB, 0xE9):
        return False
    per_sector = int.from_bytes(boot[11:13], "little")
    return per_sector in (512, 1024, 2048, 4096)


def checked(image: Path) -> Path:
    """The image, once it is known to be a volume."""
    if not image.is_file():
        raise NotAVolume(f"{image} is not a file")
    if not is_volume(image):
        raise NotAVolume(f"{image} is not a FAT volume: its boot sector is not one of a volume "
                         "(make one with `sdcard.py make`, which runs `mkfs.vfat -I`)")
    return image


def dos(*command: str, stdout: int = subprocess.PIPE) -> subprocess.CompletedProcess:
    """One call of a DOS tool."""
    return subprocess.run(command, stdout=stdout, stderr=subprocess.PIPE, check=False)


def make(image: Path, mib: int = 32, label: str = "SPECTE") -> Path:
    """An empty raw FAT volume in `image`: `mkfs.vfat -I`, because the legacy mounts the card
    raw. The file is made first, of `mib` MiB."""
    image = Path(image)
    with open(image, "wb") as empty:
        empty.truncate(mib * 1024 * 1024)
    done = dos("mkfs.vfat", "-I", "-n", label, str(image))
    if done.returncode != 0:
        raise DosFailed(f"mkfs.vfat could not make the volume: {done.stderr.decode(errors='replace')}")
    return image


def list_(image: Path) -> list[Entry]:
    """The root of the card, as `mdir` lists it: the long name of a file where it has one."""
    checked(image)
    # `-i`: the file is the volume itself, with no partition table around it
    done = dos("mdir", "-i", str(image), "::/")
    if done.returncode != 0:
        raise DosFailed(f"mdir could not read the root of {image}: {done.stderr.decode(errors='replace')}")
    entries: list[Entry] = []
    # `hello    txt        12 2026-12-10  16:57 `, `DEFAUL~1 JSO        19 2026-12-10  16:57 Default.json`,
    # `.                   <DIR> 2026-12-10  16:57 `. The port writes no clock: `1980-00-00   0:00`.
    line = re.compile(r"^\S{1,8}\s+\S{0,3}\s+(<DIR>|\d[\d,]*)\s+\d{4}-\d\d-\d\d\s+\d{1,2}:\d\d(?: (.*))?$")
    for said in done.stdout.decode("utf-8", errors="replace").splitlines():
        found = line.match(said.rstrip())
        if not found:
            continue
        if found.group(1) == "<DIR>":
            if (found.group(2) or "").strip() in ("", ".", ".."):
                continue
            entries.append(Entry((found.group(2) or "").strip(), True, 0))
            continue
        # the name as the card holds it where it has no long one: 8 characters, a dot, 3
        short = f"{said[:8].strip()}.{said[9:12].strip()}".rstrip(".")
        name = (found.group(2) or "").strip() or short
        entries.append(Entry(name, False, int(found.group(1).replace(",", ""))))
    return entries


def cat(image: Path, name: str) -> bytes:
    """The bytes of a file of the root, as `mtype` gives them."""
    checked(image)
    done = dos("mtype", "-i", str(image), f"::/{name}")
    if done.returncode != 0:
        raise DosFailed(f"mtype could not read {name} on {image}: {done.stderr.decode(errors='replace')}")
    return done.stdout


def put(image: Path, name: str, data: bytes | os.PathLike) -> None:
    """A file onto the root of the card under `name`: `mcopy`. `data` is the bytes of the
    file, or a file of the host."""
    checked(image)
    temporary = None
    source = Path(data) if isinstance(data, os.PathLike) else None
    if source is None:
        with tempfile.NamedTemporaryFile(delete=False) as held:
            held.write(bytes(data))
            source = temporary = Path(held.name)
    try:
        done = dos("mcopy", "-i", str(image), str(source), f"::/{name}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    if done.returncode != 0:
        raise DosFailed(f"mcopy could not put {name} on {image}: {done.stderr.decode(errors='replace')}")


def get(image: Path, name: str, to: os.PathLike | None = None) -> bytes:
    """A file of the root onto the host: to the file `to`, or to its bytes when none is
    named: `mcopy`."""
    checked(image)
    if to is not None:
        target = Path(to)
        temporary = False
    else:
        with tempfile.NamedTemporaryFile(delete=True) as held:
            target = Path(held.name)
        temporary = True
    done = dos("mcopy", "-i", str(image), f"::/{name}", str(target))
    if done.returncode != 0:
        raise DosFailed(f"mcopy could not get {name} from {image}: {done.stderr.decode(errors='replace')}")
    content = target.read_bytes()
    if temporary:
        target.unlink(missing_ok=True)
    return content


def fsck(image: Path) -> tuple[int, str]:
    """`fsck.fat -n`: it changes nothing. Its exit code and what it says (0 is a clean volume)."""
    checked(image)
    done = dos("fsck.fat", "-n", str(image))
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["make", "list", "cat", "put", "get", "fsck"])
    ap.add_argument("image", type=Path)
    ap.add_argument("name", nargs="?", help="the file on the card")
    ap.add_argument("file", nargs="?", help="for put: the file of the host (default: the same); for get: where to write it")
    ap.add_argument("--size", type=int, default=32, help="for make: the volume in MiB (default 32)")
    args = ap.parse_args()
    try:
        if args.command == "make":
            make(args.image, args.size)
        elif args.command == "list":
            for entry in list_(args.image):
                print(json.dumps({"name": entry.name, "directory": entry.directory, "size": entry.size}))
        elif args.command == "cat":
            if args.name is None:
                ap.error("cat needs the name of a file")
            sys.stdout.buffer.write(cat(args.image, args.name))
        elif args.command == "put":
            if args.name is None:
                ap.error("put needs the name of the file on the card")
            put(args.image, args.name, Path(args.file) if args.file else Path(args.name))
        elif args.command == "get":
            if args.name is None:
                ap.error("get needs the name of the file on the card")
            if args.file is None:
                sys.stdout.buffer.write(get(args.image, args.name))
            else:
                get(args.image, args.name, args.file)
        elif args.command == "fsck":
            code, said = fsck(args.image)
            sys.stdout.write(said)
            return 1 if code else 0
    except NotAVolume as not_one:
        print(f"{not_one}", file=sys.stderr)
        return 2
    except DosFailed as failed:
        print(f"{failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
