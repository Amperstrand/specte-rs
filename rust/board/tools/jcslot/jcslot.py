#!/usr/bin/env python3
"""A consumer of a JavaCard slot: the Satochip client of specte-rs through the socket of a lane.

The contract of a slot, what L1 and L2 say of a run, and how to run one: `README.md` next to
this file. In short: a provider gives `JCSLOT_PCSC_SOCKET` (the socket of a private pcscd),
`JCSLOT_CONTROL_SOCKET` (optional: the hands of the user) and `JCSLOT_MANIFEST` (optional:
a slot of `amperstrand.javacard.slot/v1`). Every process started here has
`PCSCLITE_CSOCK_NAME` set to that socket, so that nothing reaches the system pcscd and a
physical reader; the card is asked through `satochip-tool`, built from this tree with the
feature `tool` and named in `SATOCHIP_TOOL`.

In a job VM (kali-live-headless `tools/ci-jobvm.sh`, profile `javacard`) no slot is named in
the environment: a service of the VM brings one up at boot and lends it, and this tool takes
it — `/run/javacard/<slot>/status.json` saying `ready` (waited for), the socket of its pcscd
from it, the manifest from `/usr/share/javacard-slots/<slot>.json`. `JOB-VM.md` next to this
file says what that run proves.

    python3 rust/board/tools/jcslot/jcslot.py check
    python3 rust/board/tools/jcslot/jcslot.py status
    python3 rust/board/tools/jcslot/jcslot.py journey --record journey.jsonl
    python3 rust/board/tools/jcslot/jcslot.py transport --record transport.jsonl
    python3 rust/board/tools/jcslot/jcslot.py evidence result.json --record journey.jsonl --record transport.jsonl
    python3 rust/board/tools/jcslot/jcslot.py control ping | unplug | replug | cycle | fresh

The standard library alone, but for `journey`, which takes the public test vector and the
arithmetic of the keys from `journey.py` of the tools, and `cryptography` to judge a signature
(the package of Debian, or the `.venv` of the repository). The exit code is 0 when what was
asked passed, 1 when it failed, 2 when the slot is not as the contract wants it (said before
anything is asked of the card), 99 when no slot is configured and none is lent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent                   # rust/board/tools
ROOT = HERE.parents[3]                # the checkout
SCHEMA = "amperstrand.javacard.slot/v1"
RESULT_SCHEMA = "amperstrand.javacard.result/v1"
REPO = "Amperstrand/specte-rs"
FAMILY = "satochip"
ENV_PCSC = "JCSLOT_PCSC_SOCKET"
ENV_CONTROL = "JCSLOT_CONTROL_SOCKET"
ENV_MANIFEST = "JCSLOT_MANIFEST"
ENV_READER = "JCSLOT_READER"
ENV_SLOT = "JCSLOT_SLOT"              # the slot a job VM is lent (default: DEFAULT_SLOT)
ENV_WAIT = "JCSLOT_WAIT"              # seconds to wait for it to say ready (default: DEFAULT_WAIT)
ENV_TOOL = "SATOCHIP_TOOL"            # as `vsatochip.sh` names the tool built
# what a job VM lends a job: `/run/javacard/<slot>/status.json` and its `pcscd.comm`; its
# manifest under /usr/share/javacard-slots. Two variables of the environment say other places,
# for a test (the real ones are root's to write).
ENV_LENT = "JCSLOT_LENT_ROOT"
ENV_LENT_MANIFESTS = "JCSLOT_LENT_MANIFESTS"
LENT = Path("/run/javacard")
MANIFESTS = Path("/usr/share/javacard-slots")
DEFAULT_SLOT = "vjc-satochip-0.16-0.2"
DEFAULT_WAIT = 120.0
POLL = 0.5                            # seconds between two readings of the status of a lent slot
CONTROL_COMMANDS = ("ping", "unplug", "replug", "cycle", "fresh")
# the socket of the system pcscd: where the readers of the bench are, and a physical card
SYSTEM_SOCKETS = ("/run/pcscd/pcscd.comm", "/var/run/pcscd/pcscd.comm")
# the two commands of the applet in the clear (`rust/satochip/src/protocol.rs`): the SELECT of
# the applet, and GET STATUS, which every version answers without a channel
SELECT_APPLET = bytes.fromhex("00A40400095361746F4368697000")
GET_STATUS = bytes.fromhex("B03C000000")
# the options of the tool whose value is not for a record: the PIN and the PUK of test
# material, the words of the public vector, a seed
PRIVATE = ("--pin", "--puk", "--old", "--new", "--new-pin", "--mnemonic", "--seed-hex")
# what the tool says of a refusal the client named (`rust/satochip/src/error.rs`): the status
# word behind the words
NAMED = {
    "the PIN of the card was not verified": "9C06",
    "the card was not set up": "9C04",
    "the card was set up already": "9C07",
    "the card holds no seed": "9C14",
    "the card holds a seed already": "9C17",
    "the PIN is blocked": "9C0C",
}
# the message of the journey of the device, which `commands.py` signs through it (`MESSAGE`,
# `SIGN_MESSAGE_PATH`): said here too, because `commands` needs the `mnemonic` package and the
# Python of a job VM has not (PyPI is not on the allowlist); a test holds the two together.
MESSAGE = b"hello from the host"
SIGN_MESSAGE_PATH = (84 | 1 << 31, 1 | 1 << 31, 1 << 31, 0, 0)
# the PIN of the test material of the journeys (`journey.PIN`), and the PUK `vsatochip.sh` sets
PIN = "1234"
PUK = "1234567890123456"
BUILD = "cd rust && cargo build -p specte-satochip --features tool"
OK, FAIL, REFUSED, NO_SLOT = 0, 1, 2, 99


class NoSlot(Exception):
    """No slot is configured: a run has nothing to ask (the tests skip)."""


class Refused(Exception):
    """The slot, the manifest or the tool is not as the contract wants it."""


# The environment, as the contract gives it.


def is_socket(path: Path) -> bool:
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


def satochip_applet(doc: object, path: Path) -> dict:
    """The `satochip` applet of a manifest of the farm, or a refusal that says what the slot
    holds instead: this consumer is the Satochip client of specte-rs, and nothing else."""
    schema = doc.get("schema") if isinstance(doc, dict) else None
    if schema != SCHEMA:
        raise Refused(f"the manifest {path} is not of the schema {SCHEMA}: {schema!r}")
    for key in ("id", "backend", "applets"):
        if key not in doc:
            raise Refused(f"the manifest {path} has no {key}")
    applets = doc["applets"]
    if not isinstance(applets, list):
        raise Refused(f"the manifest {path}: applets is not a list")
    ours = [applet for applet in applets if isinstance(applet, dict) and applet.get("family") == FAMILY]
    if not ours:
        families = ", ".join(sorted(str(applet.get("family") if isinstance(applet, dict) else applet) for applet in applets)) or "none"
        raise Refused(f"the slot {doc['id']} has no {FAMILY} applet ({families}): "
                      "this consumer is the Satochip client of specte-rs")
    if len(ours) > 1:
        raise Refused(f"the slot {doc['id']} lists {len(ours)} {FAMILY} applets: one is asked")
    return ours[0]


@dataclass
class Slot:
    """A slot as the environment names it: the socket of its pcscd, its control socket, its manifest."""
    pcsc: Path
    control: Path | None = None
    manifest: Path | None = None
    digest: str | None = None       # sha256 of the manifest file
    doc: dict | None = None
    reader: str | None = None       # a part of the name of the reader the card is in
    lent_by: Path | None = None     # the `status.json` that lent the slot, in a job VM

    @property
    def id(self) -> str | None:
        return self.doc["id"] if self.doc else None

    @property
    def backend(self) -> str | None:
        return self.doc["backend"] if self.doc else None

    @property
    def kind(self) -> str | None:
        return self.doc.get("kind") if self.doc else None

    @property
    def applet(self) -> dict | None:
        return satochip_applet(self.doc, self.manifest) if self.doc else None

    def named(self) -> dict:
        """What the slot is called, for the status and the records."""
        applet = self.applet
        return {
            "id": self.id, "kind": self.kind, "backend": self.backend,
            "applet_version": applet.get("version") if applet else None,
            "manifest": str(self.manifest) if self.manifest else None,
            "manifest_sha256": self.digest,
            "reader": self.reader,
            "lent_by": str(self.lent_by) if self.lent_by else None,
        }


def manifest_at(path: Path) -> tuple[dict, str]:
    """The manifest at `path`, checked for this consumer, and the sha256 of the file as it is."""
    try:
        text = path.read_bytes()
    except OSError as error:
        raise Refused(f"the manifest {path} cannot be read: {error}") from error
    try:
        doc = json.loads(text)
    except ValueError as error:
        raise Refused(f"the manifest {path} is not JSON: {error}") from error
    satochip_applet(doc, path)
    return doc, hashlib.sha256(text).hexdigest()


def named_slot(env: Mapping[str, str]) -> Slot:
    """The slot as the environment names it, path by path: the socket, the control socket, the manifest."""
    slot = Slot(pcsc=Path(env.get(ENV_PCSC, "").strip()))
    if env.get(ENV_CONTROL, "").strip():
        slot.control = Path(env.get(ENV_CONTROL, "").strip())
    if env.get(ENV_MANIFEST, "").strip():
        slot.manifest = Path(env.get(ENV_MANIFEST, "").strip())
        slot.doc, slot.digest = manifest_at(slot.manifest)
    return slot


def read_json(path: Path) -> dict | None:
    """What a JSON file says; `None` where it is not there yet or is not JSON (being written)."""
    try:
        said = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    return said if isinstance(said, dict) else None


def not_ready(said: dict | None) -> str:
    """Why a status of a lent slot is not a slot yet, in its own words."""
    if said is None:
        return "no status.json yet"
    if said.get("reason"):
        return f"it says ready false: {said['reason']}"
    return "it does not say ready"


def lent(env: Mapping[str, str], clock=time.monotonic, sleep=time.sleep) -> Slot:
    """The slot a job VM is lent: `/run/javacard/<slot>/status.json` saying `ready`, polled up
    to `JCSLOT_WAIT` seconds (the service that brings the slot up starts with the VM, and may
    be behind the job); the socket of its pcscd from it; its manifest from
    `/usr/share/javacard-slots/<slot>.json`, checked against the digest the service names.
    `NoSlot` when nothing is lent; `Refused` when the slot never says it is ready, with the
    reason it gives."""
    root = Path(env.get(ENV_LENT, "").strip() or LENT)
    name = env.get(ENV_SLOT, "").strip() or DEFAULT_SLOT
    try:
        wait = float(env.get(ENV_WAIT, "").strip() or DEFAULT_WAIT)
    except ValueError:
        raise Refused(f"{ENV_WAIT}={env.get(ENV_WAIT)!r} is not a number of seconds") from None
    if not root.is_dir():
        raise NoSlot(f"no slot is configured ({ENV_PCSC} is not set) and nothing is lent: {root} is not there")
    status = root / name / "status.json"
    deadline = clock() + wait
    said, polls = None, 0
    while True:
        polls += 1
        said = read_json(status)
        if said is not None and said.get("ready") is True:
            break
        if polls == 1:
            print(f"waiting for {status} to say ready, up to {wait:g} s: {not_ready(said)}", file=sys.stderr)
        if clock() >= deadline:
            raise Refused(f"the slot {name} is not ready: {not_ready(said)} ({status}, {wait:g} s)")
        sleep(POLL)
    return lent_from(said, root, name, env)


def lent_from(said: dict, root: Path, name: str, env: Mapping[str, str]) -> Slot:
    """What a `status.json` that says ready lends: the slot of it, before the socket is asked."""
    status = root / name / "status.json"
    if said.get("slot", name) != name:
        raise Refused(f"{status} says it lends the slot {said.get('slot')!r}, not {name!r}")
    manifest = Path(env.get(ENV_LENT_MANIFESTS, "").strip() or MANIFESTS) / f"{name}.json"
    slot = Slot(pcsc=Path(said.get("pcsc_socket") or root / name / "pcscd.comm"), manifest=manifest,
                reader=said.get("reader") or None, lent_by=status)
    slot.doc, slot.digest = manifest_at(manifest)
    if said.get("manifest_sha256") and said["manifest_sha256"] != slot.digest:
        raise Refused(f"the manifest {manifest} is not the one the service hashed: sha256 {slot.digest} there, "
                      f"{said['manifest_sha256']} in {status}")
    if said.get("control_socket"):
        slot.control = Path(said["control_socket"])
    return slot


def checked(slot: Slot, env: Mapping[str, str]) -> Slot:
    """The paths of a slot are what they say, before anything is asked of the lane."""
    if not slot.pcsc.exists():
        raise Refused(f"{ENV_PCSC}={slot.pcsc}: no such file (is the lane up?)")
    if not is_socket(slot.pcsc):
        raise Refused(f"{ENV_PCSC}={slot.pcsc} is not a socket")
    if os.path.realpath(slot.pcsc) in SYSTEM_SOCKETS:
        raise Refused(f"{ENV_PCSC}={slot.pcsc} is the socket of the system pcscd: the readers of the bench are "
                      "behind it, and a physical card; a consumer takes the socket of a lane")
    if slot.control is not None and not is_socket(slot.control):
        raise Refused(f"{ENV_CONTROL}={slot.control} is not a socket")
    if env.get(ENV_READER, "").strip():
        slot.reader = env.get(ENV_READER, "").strip()   # what the environment names wins
    return slot


def load_slot(env: Mapping[str, str], clock=time.monotonic, sleep=time.sleep) -> Slot:
    """The slot of the environment, checked before anything is asked: the one `JCSLOT_PCSC_SOCKET`
    names, else the one a job VM lends. `NoSlot` when there is neither; `Refused` when a path or
    a manifest is not what it says."""
    slot = named_slot(env) if env.get(ENV_PCSC, "").strip() else lent(env, clock, sleep)
    return checked(slot, env)


def control(path: Path, command: str, timeout: float = 10.0) -> str:
    """One command to the control socket of the slot: the first line of the reply, `OK ...`
    or `ERR ...`. An `OSError` says that nobody answered."""
    if command not in CONTROL_COMMANDS:
        raise Refused(f"{command!r} is not a command of a control socket: {', '.join(CONTROL_COMMANDS)}")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        stream.settimeout(timeout)
        stream.connect(str(path))
        stream.sendall(f"{command}\n".encode())
        line = stream.makefile("rb").readline()
    return line.decode(errors="replace").strip()


# The client: `satochip-tool` through the lane.


class Tool:
    """`satochip-tool` through the lane. Every call has `PCSCLITE_CSOCK_NAME` the socket of
    the slot, whatever the environment of the host says: the system pcscd is never reached."""

    def __init__(self, slot: Slot, name: str, reader: str | None) -> None:
        found = shutil.which(name)
        if found is None:
            raise Refused(f"no {name} on the PATH: build it from this tree ({BUILD}) and name it in {ENV_TOOL}")
        self.slot, self.name, self.reader, self.path = slot, name, reader, Path(found)

    def env(self) -> dict[str, str]:
        return {**os.environ, "PCSCLITE_CSOCK_NAME": str(self.slot.pcsc)}

    def argv(self, *args: str) -> list[str]:
        return [self.name, *(["--reader", self.reader] if self.reader else []), *args]

    def run(self, *args: str, timeout: float = 120.0) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(self.argv(*args), env=self.env(), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(self.argv(*args), 124, "", f"no answer in {timeout:g} s")
        except OSError as error:
            return subprocess.CompletedProcess(self.argv(*args), 127, "", str(error))

    def popen(self, *args: str) -> subprocess.Popen:
        return subprocess.Popen(self.argv(*args), env=self.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, start_new_session=True)

    def sha256(self) -> str | None:
        try:
            return hashlib.sha256(self.path.read_bytes()).hexdigest()
        except OSError:
            return None


def version_of(protocol: list[int], applet: list[int]) -> str:
    """The version as the slots and the journeys name it: the protocol, then the applet."""
    return f"{protocol[0]}.{protocol[1]}-{applet[0]}.{applet[1]}"


def card_of(said: dict) -> dict:
    """What `status --json` of the tool answered, as this tool says it: the version in bytes
    and as a word, the ATR in the capitals of the tools."""
    protocol, applet = said["protocol"], said["applet"]
    atr = said.get("atr")
    return {
        "reader": said.get("reader"),
        "atr": atr.upper() if atr else None,
        "protocol": protocol,
        "applet": applet,
        "version": version_of(protocol, applet),
        "pin_tries": said.get("pin_tries"),
        "puk_tries": said.get("puk_tries"),
        "needs_2fa": said.get("needs_2fa"),
        "seeded": said.get("seeded"),
        "setup_done": said.get("setup_done"),
    }


def describe(card: dict) -> str:
    return (f"protocol {card['protocol'][0]}.{card['protocol'][1]}, applet {card['applet'][0]}.{card['applet'][1]}, "
            f"PIN tries {card['pin_tries']}, PUK tries {card['puk_tries']}, "
            f"{'seeded' if card['seeded'] else 'no seed'}, {'set up' if card['setup_done'] else 'not set up'}")


def state_of(card: dict) -> tuple:
    """What stays with a card that is taken out and put back, or reset warm."""
    return card["protocol"], card["applet"], card["setup_done"], card["seeded"]


def status_of(tool: Tool) -> tuple[dict | None, subprocess.CompletedProcess]:
    """SELECT and GET STATUS through the tool. Said: the card, or `None` when the tool did not
    answer one (no card in the reader, no reader, a card that is no Satochip)."""
    done = tool.run("status", "--json")
    if done.returncode == 0:
        try:
            return card_of(json.loads(done.stdout.strip().splitlines()[-1])), done
        except (ValueError, IndexError, KeyError, TypeError) as error:
            raise Refused(f"{tool.name} status --json did not answer one line of JSON ({error}): {done.stdout!r}") from error
    if "wants a value" in done.stderr:
        raise Refused(f"this {tool.name} has no `status --json`: it was built from another tree. Build it from this one ({BUILD})")
    return None, done


def said_of(done: subprocess.CompletedProcess) -> str:
    """The last line of what the tool said, when it said nothing good."""
    lines = (done.stderr or done.stdout).strip().splitlines()
    return lines[-1] if lines else f"exit {done.returncode}, nothing said"


def sw_of(done: subprocess.CompletedProcess) -> str | None:
    """The status word behind a command of the tool: `9000` when it succeeded (it stops at the
    first word that is not), the word in its error, `None` where no APDU was answered."""
    if done.returncode == 0:
        return "9000"
    found = re.search(r"SW ([0-9A-F]{4})", done.stderr)
    if found:
        return found.group(1)
    for words, sw in NAMED.items():
        if words in done.stderr:
            return sw
    return None


def redacted(args: list[str]) -> list[str]:
    """The arguments of a command of the tool as a record keeps them: the PIN, the PUK and the
    words are not written, only that they were given."""
    out: list[str] = []
    hide = False
    for arg in args:
        if hide:
            out.append("<given>")
            hide = False
        else:
            out.append(arg)
            hide = arg in PRIVATE
    return out


# A run and its record.


class Record:
    """The steps of a run, one JSON line each where a record is asked for: what was asked of
    the card and what came back. No PIN, no words: the arguments go through `redacted`."""

    def __init__(self, level: str, slot: Slot, tool: Tool | None, path: Path | None) -> None:
        self.level, self.steps = level, []
        self.path = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            # the record of this run: what an earlier run left is not a step of it
            path.write_text(json.dumps({**head(), "level": level, "slot": slot.named(),
                                        "tool": tool.path.name if tool else None,
                                        "tool_sha256": tool.sha256() if tool else None}) + "\n", encoding="utf-8")
            self.path = path

    def step(self, name: str, ok: bool, sw: str | None = None, note: str | None = None,
             done: subprocess.CompletedProcess | None = None, args: list[str] | None = None, **more) -> dict:
        if done is not None and sw is None:
            sw = sw_of(done)
        entry = {"level": self.level, "name": name, "ok": ok, "sw": sw}
        if note:
            entry["note"] = note
        if done is not None:
            entry.update(returncode=done.returncode, stdout=done.stdout, stderr=done.stderr)
        if args is not None:
            entry["command"] = redacted(args)
        entry.update(more)
        self.steps.append(entry)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(f"{'ok' if ok else 'FAILS'}  {name}" + (f": {note}" if note else ""))
        return entry

    def failed(self) -> bool:
        return any(not step["ok"] for step in self.steps)


def head() -> dict:
    """Who ran: the checkout and the tool, as far as git says."""
    def git(*args: str) -> str | None:
        done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else None
    return {"record": "jcslot", "repo": REPO, "commit": git("rev-parse", "HEAD"),
            "dirty": bool(git("status", "--porcelain"))}


def until(seconds: float, probe):
    """`probe` again and again, a third of a second apart, until it answers `True`. Said:
    whether it did, and what it last said."""
    deadline = time.monotonic() + seconds
    last = None
    while True:
        ok, last = probe()
        if ok or time.monotonic() > deadline:
            return ok, last
        time.sleep(0.3)


class Relay:
    """A client of the relay of the tool (`satochip-tool serve`): the frames of
    `rust/satochip/src/unix.rs`, a tag, a length of two bytes and a payload. Through the relay
    the card is the one `PcscCard` holds, across the steps that follow."""

    TRANSMIT, RESET, PRESENT, ANSWER, FAILURE = 0x01, 0x02, 0x03, 0x81, 0x80

    def __init__(self, path: Path, timeout: float = 20.0) -> None:
        self.stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.stream.settimeout(timeout)
        self.stream.connect(str(path))

    def _read(self, count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = self.stream.recv(count - len(data))
            if not chunk:
                raise OSError("the relay closed the connection")
            data += chunk
        return bytes(data)

    def call(self, tag: int, payload: bytes = b"") -> tuple[bool, bytes]:
        """Said: whether the relay answered (and not failed), and the payload."""
        self.stream.sendall(bytes([tag]) + len(payload).to_bytes(2, "big") + payload)
        head = self._read(3)
        return head[0] == self.ANSWER, self._read(int.from_bytes(head[1:], "big"))

    def close(self) -> None:
        self.stream.close()


@contextmanager
def relay_of(tool: Tool, path: Path, log: dict[str, str], timeout: float = 15.0):
    """`satochip-tool serve` on a socket of its own, holding the card of the lane. The process
    is this one's: it is stopped at the end, whatever came, and what it said is in `log`."""
    proc = tool.popen("serve", "--socket", str(path))
    try:
        deadline = time.monotonic() + timeout
        while not path.exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                break
            time.sleep(0.1)
        yield log
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        log["text"] = (proc.stdout.read() if proc.stdout else "") or ""
        if proc.stdout:
            proc.stdout.close()


def select_through(relay: Relay, apdu: bytes = SELECT_APPLET) -> tuple[bool, str]:
    """A command in the clear through the relay. Said: whether the card answered `9000`, and
    what came back (the failure of the transport in the relay's words)."""
    try:
        answered, body = relay.call(Relay.TRANSMIT, apdu)
    except OSError as error:
        return False, f"the relay did not answer: {error}"
    if not answered:
        return False, body.decode(errors="replace")
    return body[-2:] == b"\x90\x00", body.hex().upper()


def absent_through(relay: Relay) -> tuple[bool, str]:
    """Whether the relay refuses the command as a card that is not there: `PcscCard::transmit`
    took the card again where pcscd said it left, and could not."""
    ok, said = select_through(relay)
    return not ok and said == "card is not present", said


# The commands.


def do_check(slot: Slot, env: Mapping[str, str], out) -> int:
    """What the environment gives, checked before a card is asked; then the readers the lane
    lists, which is the one thing asked of its pcscd."""
    lines = [f"pcsc:    {slot.pcsc} (a socket)"]
    lines.append(f"control: {slot.control} (a socket)" if slot.control else
                 "control: none (the card is not taken out nor put back by this tool: `transport` needs it)")
    if slot.doc:
        applet = slot.applet
        lines.append(f"slot:    {slot.id} ({slot.kind}), backend {slot.backend}")
        lines.append(f"applet:  {FAMILY} {applet.get('version')}, package {applet.get('package_aid')}, instances "
                     f"{', '.join(instance.get('aid') for instance in applet.get('instances', []))}")
        lines.append(f"manifest: {slot.manifest} (sha256 {slot.digest})")
    else:
        lines.append(f"slot:    no {ENV_MANIFEST}: the id and the backend of the slot are unknown, and no result can be written")
    if slot.lent_by:
        lines.append(f"lent:    {slot.lent_by} says ready")
    who = head()
    lines.append(f"consumer: {REPO} at {who['commit']}" + (" (with changes not committed)" if who["dirty"] else ""))
    lines.append(f"reader:  {slot.reader}" if slot.reader else "reader:  the one reader of the lane that has a card")
    for line in lines:
        print(line, file=out)
    try:
        tool = Tool(slot, env.get(ENV_TOOL, "").strip() or "satochip-tool", slot.reader)
    except Refused as error:
        print(f"tool:    none: {error}", file=out)
        return REFUSED
    print(f"tool:    {tool.path} (sha256 {tool.sha256()})", file=out)
    if slot.control:
        try:
            print(f"control answers: {control(slot.control, 'ping')}", file=out)
        except OSError as error:
            print(f"control: no answer ({error})", file=out)
    done = tool.run("readers", timeout=20.0)
    if done.returncode != 0:
        print(f"pcscd:   no readers listed: {said_of(done)}", file=out)
        return REFUSED
    print(f"readers of the lane: {done.stdout.splitlines() or 'none'}", file=out)
    return OK


def do_status(slot: Slot, tool: Tool) -> int:
    """SELECT and GET STATUS through the tool, as one JSON document."""
    card, done = status_of(tool)
    said = {**slot.named(), "pcsc_socket": str(slot.pcsc), "control_socket": str(slot.control) if slot.control else None}
    if card is None:
        print(json.dumps({**said, "ok": False, "error": said_of(done)}, indent=2))
        return FAIL
    print(json.dumps({**said, **card, "ok": True}, indent=2))
    return OK


def do_control(slot: Slot, command: str) -> int:
    if slot.control is None:
        raise Refused(f"no {ENV_CONTROL}: the hands of the user are not had")
    try:
        reply = control(slot.control, command)
    except OSError as error:
        print(f"no answer from the control socket: {error}", file=sys.stderr)
        return FAIL
    print(reply)
    return OK if reply.startswith("OK") else FAIL


def path_text(steps: tuple[int, ...]) -> str:
    """A derivation path as the hosts and the device write it: `h` after a hardened step only
    (`commands.path_text`)."""
    return "m/" + "/".join(f"{step & ((1 << 31) - 1)}{'h' if step & (1 << 31) else ''}" for step in steps)


def message_digest(message: bytes) -> int:
    """The hash Bitcoin signs a message with: twice SHA-256 of the magic and the message
    (`commands.message_digest`)."""
    length = bytes([len(message)]) if len(message) < 0xfd else b"\xfd" + len(message).to_bytes(2, "little")
    hashed = hashlib.sha256(hashlib.sha256(b"\x18Bitcoin Signed Message:\n" + length + message).digest())
    return int.from_bytes(hashed.digest(), "big")


def public_key_at(j, path: tuple[int, ...]) -> bytes:
    """The public key at `path` under the account of the test vector, derived here with the
    arithmetic of `journey.py` (`commands.public_key_at`)."""
    key, _, chain = j.xpub_of(j.account_of(j.TEST_WORDS, path[:3])[1])
    for index in path[3:]:
        key, chain = j.public_child(key, chain, index)
    return key


def derive(j) -> tuple[tuple[str, str] | None, bytes | None, str]:
    """The fingerprint and the account key of the words, and the key of the message, derived on
    this host. Where this Python's OpenSSL has no RIPEMD-160 (`journey.hash160`), `None` for
    both and why: the steps that wanted them fail, and say so."""
    try:
        return j.account_of(j.TEST_WORDS), public_key_at(j, SIGN_MESSAGE_PATH), ""
    except (ValueError, TypeError) as error:
        return None, None, f"the key cannot be derived on this host: {error}"


def journey(slot: Slot, tool: Tool, record: Record, pin: str) -> int:
    """L1: the protocol of the client against the applet instance of the slot. A card
    factory-fresh is set up with the PIN and the PUK of test material, the public vector is
    written to it, nothing of the key is answered before the PIN, the account key is the one
    the host derives from the words, and one signature is the key's: the checks of the `boot`,
    `key` and `signmessage` journeys of `satochip_journey.py`, judged as it judges them (the
    words and the arithmetic of `journey.py`)."""
    try:
        sys.path.insert(0, str(TOOLS))
        import journey as j  # noqa: E402
    except ImportError as error:
        raise Refused(f"the journey needs the tools of the repository: {error}") from error
    account = j.path_text(j.ACCOUNT)                      # m/84h/1h/0h, every step hardened
    sign_path = path_text(SIGN_MESSAGE_PATH)              # the first key of the account
    digest = message_digest(MESSAGE).to_bytes(32, "big")  # the message of the journey of the device
    derived, public, why = derive(j)

    card, done = status_of(tool)
    if card is None or card["needs_2fa"]:
        record.step("get-status", False, done=done, args=["status", "--json"],
                    note="no Satochip answered" if card is None else "the card has a second factor")
        return FAIL
    record.step("get-status", True, done=done, args=["status", "--json"], note=describe(card))
    if slot.applet and slot.applet.get("version"):
        wanted = slot.applet["version"]
        record.step("applet-version", card["version"] == wanted, note=f"the card says {card['version']}, the manifest {wanted}")
        if record.failed():
            return FAIL
    if card["setup_done"]:
        record.step("setup", False, done=None,
                    note="the card is set up already: SETUP is not sent. A card factory-fresh is asked for (`control fresh`, or a new lane)")
        return FAIL
    args = ["setup", "--pin", pin, "--puk", PUK, "--mnemonic", j.TEST_WORDS]
    done = tool.run(*args)
    recorded = record.step("setup", done.returncode == 0 and "set up: PIN and PUK of the card are set" in done.stdout,
                           note=None if done.returncode == 0 else said_of(done), done=done, args=args)
    if recorded["ok"]:
        record.step("import-seed", "seed imported" in done.stdout and f"master fingerprint: {j.TEST_FINGERPRINT}" in done.stdout,
                    done=done, note=f"the master fingerprint is {j.TEST_FINGERPRINT}")
    if record.failed():
        return FAIL
    args = ["xpub", "--path", account, "--testnet"]
    done = tool.run(*args)
    refused = done.returncode != 0 and "the PIN of the card was not verified" in done.stderr
    record.step("xpub-without-pin-refused", refused and j.TEST_XPUB not in done.stdout, done=done, args=args,
                note=None if refused else "the card answered an extended key with no PIN given")
    if record.failed():
        return FAIL
    args = ["unlock", "--pin", pin]
    done = tool.run(*args)
    record.step("verify-pin", "PIN verified" in done.stdout, done=done, args=args)
    if record.failed():
        return FAIL
    args = ["xpub", "--pin", pin, "--path", account, "--testnet"]
    done = tool.run(*args)
    said = dict(line.split(": ", 1) for line in done.stdout.splitlines() if ": " in line)
    ok = derived is not None and done.returncode == 0 and said.get("fingerprint") == j.TEST_FINGERPRINT == derived[0] \
        and said.get(account) == j.TEST_XPUB == derived[1]
    record.step("bip32-get-extended-key", ok, done=done, args=args,
                note=None if ok else f"the card said {said.get('fingerprint')} and {said.get(account)}" + (f"; {why}" if why else ""))
    if record.failed():
        return FAIL
    args = ["sign", "--pin", pin, "--path", sign_path, "--hash", digest.hex()]
    done = tool.run(*args)
    signature = next((line.split(": ", 1)[1] for line in done.stdout.splitlines() if line.startswith("signature: ")), "")
    try:
        ok = public is not None and verifies(bytes.fromhex(signature), digest, public)
    except ValueError:   # not hex digits: not a signature
        ok = False
    record.step("sign-transaction-hash", ok, done=done, args=args,
                note=None if ok else f"the signature does not verify under the key derived here at {sign_path}")
    if record.failed():
        return FAIL
    card, done = status_of(tool)
    record.step("get-status-after", card is not None and bool(card["seeded"]) and bool(card["setup_done"]) and not card["needs_2fa"],
                done=done, args=["status", "--json"], note=describe(card) if card else said_of(done))
    return FAIL if record.failed() else OK


def verifies(signature: bytes, digest: bytes, public: bytes) -> bool:
    """Whether `signature` (DER) is the signature of the 32 `digest` bytes under the compressed
    `public` key: the library's check (`cryptography`, as `journey.py` derives with it)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils

    try:
        key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(), public)
        key.verify(signature, digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    except (InvalidSignature, ValueError):
        return False
    return True


def transport(slot: Slot, tool: Tool, record: Record, relay_socket: Path | None) -> int:
    """L2: the transport of the consumer itself, `PcscCard` through the lane. The readers it
    enumerates, the ATR it reads, and the card taken out and put back while the relay holds
    it: the command refused where pcscd says the card left, the card taken again and the
    command answered, a reset of the slot, a warm cycle. The card that comes back is the same."""
    if slot.control is None:
        raise Refused(f"L2 needs {ENV_CONTROL}: the card taken out and put back are the hands of the provider")
    before, done = status_of(tool)
    if before is None:
        record.step("get-status", False, done=done, args=["status", "--json"], note=said_of(done))
        return FAIL
    record.step("get-status", True, done=done, args=["status", "--json"], note=describe(before))
    done = tool.run("readers")
    listed = done.stdout.splitlines()
    record.step("readers", done.returncode == 0 and before["reader"] in listed, sw=None, done=done, args=["readers"],
                note=f"the lane lists {listed}")
    record.step("atr", bool(before["atr"]), sw=None, note=f"ATR {before['atr']}" if before["atr"] else "the reader says no ATR")
    if record.failed():
        return FAIL
    work = Path(tempfile.mkdtemp(prefix="jcslot-")) if relay_socket is None else relay_socket.parent
    path = relay_socket or work / "relay.sock"
    path.parent.mkdir(parents=True, exist_ok=True)
    log: dict[str, str] = {"text": ""}
    try:
        with relay_of(tool, path, log):
            relay = Relay(path)
            try:
                return through_the_relay(slot, tool, record, relay, before)
            finally:
                relay.close()
    except OSError as error:
        record.step("relay", False, note=f"{error}; the relay said: {log['text'].strip()[-300:]}")
        return FAIL
    finally:
        if relay_socket is None:
            shutil.rmtree(work, ignore_errors=True)


def hands(slot: Slot, command: str) -> tuple[str | None, str]:
    """A command to the control socket in a run: the reply, or what went wrong (nobody answered)."""
    try:
        return control(slot.control, command), ""
    except OSError as error:
        return None, str(error)


def through_the_relay(slot: Slot, tool: Tool, record: Record, relay: Relay, before: dict) -> int:
    ok, said = select_through(relay)
    record.step("select", ok, note=None if ok else said)
    ok, said = select_through(relay, GET_STATUS)
    record.step("get-status-through-the-relay", ok and len(said) >= 28, note=said)   # 12 bytes and 9000
    if record.failed():
        return FAIL
    reply, wrong = hands(slot, "unplug")
    gone, said = until(10.0, lambda: absent_through(relay))
    present = "nothing"
    try:
        answered, body = relay.call(Relay.PRESENT)
        present = body.hex() if answered else body.decode(errors="replace")
    except OSError:
        pass
    whence = f"the reply {reply}" if reply else f"the control socket: {wrong}"
    record.step("unplug", gone and bool(reply) and reply.startswith("OK"), reply=reply,
                note=f"the command is refused: {said}; {whence}; `present` says {present}")
    if record.failed():
        return FAIL
    reply, wrong = hands(slot, "replug")
    back, said = until(20.0, lambda: select_through(relay))
    record.step("replug", back and bool(reply) and reply.startswith("OK"), reply=reply,
                note=None if back else f"the card did not answer: {said}; {f'the reply {reply}' if reply else wrong}")
    if record.failed():
        return FAIL
    reply, wrong = hands(slot, "cycle")
    back, said = until(20.0, lambda: select_through(relay))
    record.step("cycle", back and bool(reply) and reply.startswith("OK"), reply=reply,
                note=None if back else f"the card did not answer after the warm reset: {said}; {f'the reply {reply}' if reply else wrong}")
    if record.failed():
        return FAIL
    try:
        answered, body = relay.call(Relay.RESET)
        reset = answered and body.hex().upper() == before["atr"]
        record.step("reset", reset, note=f"the ATR {body.hex().upper()}" if answered else body.decode(errors="replace"))
    except OSError as error:
        record.step("reset", False, note=str(error))
    if record.failed():
        return FAIL
    after, done = status_of(tool)
    record.step("get-status-after", after is not None and state_of(after) == state_of(before), done=done, args=["status", "--json"],
                note=describe(after) if after else said_of(done))
    return FAIL if record.failed() else OK


def evidence(out: Path, records: list[Path], slot: Slot) -> dict:
    """`amperstrand.javacard.result/v1` from the records of one run: the steps, their status
    words, and the digest of the records as they were written. The level is the highest that
    ran (L2 where a step of the transport is among them); the result is a pass when every
    step passed. Nothing of a record but the steps goes in: no key, no PIN."""
    if slot.doc is None:
        raise Refused(f"no {ENV_MANIFEST}: a result names its slot and its backend")
    steps: list[dict] = []
    digest = hashlib.sha256()
    for path in records:
        try:
            data = path.read_bytes()
        except OSError as error:
            raise Refused(f"the record {path} cannot be read: {error}") from error
        digest.update(data)
        for line in data.splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError as error:
                raise Refused(f"the record {path} has a line that is not JSON: {error}") from error
            if "name" not in entry:
                continue   # the head of a record
            step = {"level": entry.get("level", "L1"), "name": entry["name"], "sw": entry.get("sw"), "ok": entry.get("ok")}
            if entry.get("note"):
                step["note"] = entry["note"]
            steps.append(step)
    if not steps:
        raise Refused("no step in the records: nothing ran")
    levels = {step.pop("level") for step in steps}
    doc = {
        "schema": RESULT_SCHEMA,
        "slot": {"id": slot.id, "manifest_sha256": slot.digest},
        "consumer": {"repo": REPO, "commit": head()["commit"]},
        "backend": slot.backend,
        "level": "L2" if "L2" in levels else "L1",
        "steps": steps,
        "result": "pass" if all(step["ok"] is True for step in steps) else "fail",
        "transcript_sha256": digest.hexdigest(),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="jcslot", description="the Satochip client of specte-rs through the socket of a JavaCard slot")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help in (
        ("check", "the slot, the manifest and the tool, before a card is asked; then the readers the lane lists"),
        ("status", "SELECT and GET STATUS through satochip-tool, as JSON"),
        ("journey", "L1: set a factory-fresh card up, the PIN, the account key, one signature; judged as satochip_journey.py judges them"),
        ("transport", "L2: the transport of the consumer through the lane, the card taken out and put back"),
        ("evidence", "amperstrand.javacard.result/v1 from the records of a run"),
        ("control", "a command to the control socket of the slot (ping, unplug, replug, cycle, fresh)"),
    ):
        sub.add_parser(name, help=help)
    for name in ("status", "journey", "transport"):
        sub.choices[name].add_argument("--tool", help=f"satochip-tool built from this tree (default: {ENV_TOOL}, else satochip-tool)")
    for name in ("journey", "transport"):
        sub.choices[name].add_argument("--record", type=Path, help="the steps of the run, one JSON line each; what an earlier run left there is not kept")
    sub.choices["journey"].add_argument("--pin", default=PIN, help="the PIN the card is set up with (default: the PIN of test material)")
    sub.choices["transport"].add_argument("--relay-socket", type=Path, help="the socket of the relay for the run (default: a directory of the temporary ones; a short path)")
    sub.choices["evidence"].add_argument("out", type=Path, help="the result, as JSON")
    sub.choices["evidence"].add_argument("--record", type=Path, action="append", required=True, help="a record of a run, in the order they ran")
    sub.choices["control"].add_argument("asked", help=f"{', '.join(CONTROL_COMMANDS)}")
    args = parser.parse_args(argv)
    env = os.environ
    try:
        slot = load_slot(env)
        if args.command == "control":
            return do_control(slot, args.asked)
        if args.command == "evidence":
            doc = evidence(args.out, args.record, slot)
            print(f"{args.out}: {doc['result']} ({doc['level']}, {len(doc['steps'])} steps, slot {doc['slot']['id']})")
            return OK if doc["result"] == "pass" else FAIL
        if args.command == "check":
            return do_check(slot, env, sys.stdout)
        tool = Tool(slot, args.tool or env.get(ENV_TOOL, "").strip() or "satochip-tool", slot.reader)
        if args.command == "status":
            return do_status(slot, tool)
        record = Record("L1" if args.command == "journey" else "L2", slot, tool, args.record)
        if args.command == "journey":
            code = journey(slot, tool, record, args.pin)
        else:
            code = transport(slot, tool, record, args.relay_socket)
        print(f"{args.command}: {sum(step['ok'] for step in record.steps)} of {len(record.steps)} steps ok ({record.level})")
        return code
    except NoSlot as error:
        print(error, file=sys.stderr)
        return NO_SLOT
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return REFUSED
    except OSError as error:
        print(f"failed: {error}", file=sys.stderr)
        return FAIL


if __name__ == "__main__":
    sys.exit(main())
