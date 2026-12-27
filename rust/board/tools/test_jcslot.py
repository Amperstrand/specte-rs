#!/usr/bin/env python3
"""The consumer of a JavaCard slot (`jcslot/jcslot.py`) without a slot: the contract, the exit
codes, the status, the record and the evidence.

  .venv/bin/python rust/board/tools/test_jcslot.py
  JCSLOT_PCSC_SOCKET=<the socket of a lane> SATOCHIP_TOOL=<satochip-tool built> \\
      .venv/bin/python rust/board/tools/test_jcslot.py TheRealSlot     # a real slot: the journey sets its card up

Nothing of a bench is touched and no pcscd is reached. The socket of the lane is a real
`AF_UNIX` socket of the test that answers nothing (the run asks nothing of it but that it is a
socket); the control socket is a thread that answers the commands of the contract; and
`satochip-tool` is a stand-in: the card is a file of state, and its signatures are made with the
private key of the public test vector at the path (`journey.TEST_WORDS`), as the applet's would
be. The slot a job VM lends is a directory of the test standing in for `/run/javacard`, named
in `JCSLOT_LENT_ROOT`. The tests of the journey need `cryptography`, as the journey does.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path
from subprocess import CompletedProcess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "jcslot"))
import jcslot  # noqa: E402

JCSLOT = HERE / "jcslot" / "jcslot.py"
WORDS = " ".join(["abandon"] * 11 + ["about"])
ATR = "3B858131FE458073C8211084"   # the ATR of the bridge, as `javacard_seat.py` read it
FRESH = {"unplugged": False, "setup_done": False, "seeded": False, "pin": None, "pin_tries": 5, "puk_tries": 3,
         "protocol": [0, 16], "applet": [0, 2], "atr": ATR}
# a manifest as the farm writes them (`reports/javacard-farm/slots/vjc-satochip-0.16-0.2.json`)
MANIFEST = {
    "schema": "amperstrand.javacard.slot/v1",
    "id": "vjc-satochip-0.16-0.2",
    "kind": "single",
    "backend": "oracle-jcdk-26.1",
    "card": {"persistent": False},
    "gp": {"scp": "03", "kvn": "0x20", "keys": "globalplatform-default-test"},
    "applets": [{"family": "satochip", "version": "0.16-0.2",
                 "cap": {"sha256": "4a" * 32, "url": "https://example.invalid/satochip-v0.16-0.2.cap"},
                 "package_aid": "5361746F43686970",
                 "instances": [{"aid": "5361746F4368697000", "class": "org.satochip.applet.Satochip"}]}],
    "consumers": ["specte-rs"],
    "status": "declared",
}
JOURNEY = ["get-status", "applet-version", "setup", "import-seed", "xpub-without-pin-refused", "verify-pin",
           "bip32-get-extended-key", "sign-transaction-hash", "get-status-after"]
TRANSPORT = ["get-status", "readers", "atr", "select", "get-status-through-the-relay", "unplug", "replug", "cycle",
             "reset", "get-status-after"]

# `satochip-tool`, as a stand-in: the card is a file of state (`JCSLOT_FAKE_STATE`) and every
# call is written down (`JCSLOT_FAKE_LOG`). It answers as the tool answers, and fails as it
# fails; `JCSLOT_FAKE_XPUB` and `JCSLOT_FAKE_SIGNER` make it answer wrongly, `JCSLOT_FAKE_NO_JSON`
# makes it a tool built before `status --json`.
FAKE_TOOL = r'''import hmac
import json
import os
import socket
import sys

STATE, LOG = os.environ["JCSLOT_FAKE_STATE"], os.environ["JCSLOT_FAKE_LOG"]
sys.path.insert(0, os.environ["JCSLOT_FAKE_TOOLS"])   # `journey`: the public vector and its arithmetic
READER = "JCDK Simulator 00 00"
FINGERPRINT = "73c5da0a"
argv = sys.argv[1:]
reader = None
if argv[:1] == ["--reader"]:
    reader, argv = argv[1], argv[2:]
with open(LOG, "a") as log:
    log.write(json.dumps({"pid": os.getpid(), "argv": argv, "reader": reader,
                          "PCSCLITE_CSOCK_NAME": os.environ.get("PCSCLITE_CSOCK_NAME")}) + "\n")


def state():
    with open(STATE) as file:
        return json.load(file)


def save(card):
    tmp = STATE + f".{os.getpid()}"
    with open(tmp, "w") as file:
        json.dump(card, file)
    os.replace(tmp, STATE)


def take(card):  # the card in the reader, or what the tool says of a seat that is empty
    if card["unplugged"]:
        sys.exit("error: card is not present")


def value(option):
    return argv[argv.index(option) + 1]


def key_at(text):  # the private key at a path under the words of the public vector, as BIP-32 derives it
    import journey
    digest = hmac.new(b"Bitcoin seed", journey.seed_of(journey.TEST_WORDS), "sha512").digest()
    key, chain = int.from_bytes(digest[:32], "big"), digest[32:]
    for step in text[2:].split("/"):
        key, chain = journey.child(key, chain, int(step[:-1]) | 0x80000000 if step.endswith("h") else int(step))
    return key


command = argv[0] if argv else ""
if command == "readers":
    print(READER)
    sys.exit()
card = state()
take(card)
if command == "status":
    if "--json" in argv:
        if os.environ.get("JCSLOT_FAKE_NO_JSON"):
            sys.exit("error: --json wants a value")
        print(json.dumps({"reader": READER, "atr": card["atr"], "protocol": card["protocol"], "applet": card["applet"],
                          "pin_tries": card["pin_tries"], "puk_tries": card["puk_tries"], "needs_2fa": False,
                          "seeded": card["seeded"], "setup_done": card["setup_done"]}))
    else:
        print(f"reader: {READER}\nstatus: protocol 0.16, applet 0.2, PIN tries 5, PUK tries 3, no seed, not set up")
elif command == "setup":
    if card["setup_done"]:
        sys.exit("error: the card was set up already")
    card.update(setup_done=True, pin=value("--pin"))
    print(f"reader: {READER}\nset up: PIN and PUK of the card are set")
    if "--mnemonic" in argv:
        card["seeded"] = True
        print(f"seed imported, authentikey {'02' + '11' * 32}\nmaster fingerprint: {FINGERPRINT}")
    save(card)
elif command in ("unlock", "xpub", "sign"):
    if "--pin" not in argv:
        sys.exit("error: the PIN of the card was not verified")
    if value("--pin") != card["pin"]:
        sys.exit("error: wrong PIN, 4 tries left")
    print(f"reader: {READER}")
    if command == "unlock":
        print("PIN verified, 5 tries left")
    elif command == "xpub":
        import journey
        print(f"fingerprint: {FINGERPRINT}\n{value('--path')}: {os.environ.get('JCSLOT_FAKE_XPUB') or journey.TEST_XPUB}")
    else:
        text = value("--path")
        if os.environ.get("JCSLOT_FAKE_SIGNER") == "another key":  # the neighbour of the key, at the same depth
            text = text[:-1] + str(int(text[-1]) + 1)
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, utils
        private = ec.derive_private_key(key_at(text), ec.SECP256K1())
        signature = private.sign(bytes.fromhex(value("--hash")), ec.ECDSA(utils.Prehashed(hashes.SHA256())))
        print(f"signature: {signature.hex()}\nverified against the key of the card, 12 ms")
elif command == "serve":
    # the relay over `PcscCard`: the card taken again where pcscd said it left, and not back
    path = value("--socket")
    if os.path.exists(path):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(path)
    server.listen(4)
    print(f"serving {path}", flush=True)

    def read(stream, count):
        data = b""
        while len(data) < count:
            chunk = stream.recv(count - len(data))
            if not chunk:
                raise EOFError
            data += chunk
        return data

    while True:
        stream, _ = server.accept()
        with stream:
            try:
                while True:
                    head = read(stream, 3)
                    payload = read(stream, int.from_bytes(head[1:], "big"))
                    card = state()
                    if head[0] == 1:
                        if card["unplugged"]:
                            answer = (0x80, b"card is not present")
                        else:
                            status = bytes(card["protocol"] + card["applet"] + [card["pin_tries"], card["puk_tries"], 5, 3, 0,
                                                                                 int(card["seeded"]), int(card["setup_done"]), 0])
                            body = status if payload[:4] == bytes.fromhex("B03C0000") else b""
                            answer = (0x81, body + b"\x90\x00")
                    elif head[0] == 2:
                        answer = (0x80, b"card is not present") if card["unplugged"] else (0x81, bytes.fromhex(card["atr"]))
                    elif head[0] == 3:  # PcscCard cannot feel the seat: a card, card or no card
                        answer = (0x81, b"\x01")
                    else:
                        answer = (0x80, f"unknown request {head[0]}".encode())
                    stream.sendall(bytes([answer[0]]) + len(answer[1]).to_bytes(2, "big") + answer[1])
            except (EOFError, OSError):
                pass
else:
    sys.exit("error: unknown command")
'''


class Hands:
    """The control socket of the slot, as a stand-in: one text command per connection over a
    real Unix socket, answered `OK ...`. `unplug` takes the card of the stand-in out, `replug`
    and `cycle` put it back, `fresh` makes it factory-fresh."""

    def __init__(self, path: Path, state: Path) -> None:
        self.state, self.serving = state, True
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.settimeout(0.5)
        self.socket.bind(str(path))
        self.socket.listen(4)
        self.thread = threading.Thread(target=self.answer, daemon=True)
        self.thread.start()

    def answer(self) -> None:
        while self.serving:
            try:
                conn, _ = self.socket.accept()
            except OSError:
                continue
            with conn:
                asked = conn.makefile("rb").readline().decode(errors="replace").strip()
                conn.sendall(f"{self.handle(asked)}\n".encode())

    def handle(self, asked: str) -> str:
        card = json.loads(self.state.read_text())
        if asked == "ping":
            return "OK pong"
        if asked == "fresh":
            card = dict(FRESH)
        elif asked in ("unplug", "replug", "cycle"):
            card["unplugged"] = asked == "unplug"
        else:
            return f"ERR unknown command {asked}"
        self.state.write_text(json.dumps(card))
        return f"OK {asked}"

    def close(self) -> None:
        self.serving = False
        self.socket.close()


class Lane:
    """A slot of the test: the two sockets of the contract, a manifest, the stand-ins."""

    def __init__(self, top: Path) -> None:
        self.dir = top / "lane"
        self.dir.mkdir(parents=True)
        self.pcsc = self.dir / "pcscd.comm"
        self.pcsc_socket = socket.socket(socket.AF_UNIX)   # a socket nothing answers
        self.pcsc_socket.bind(str(self.pcsc))
        self.control = self.dir / "control.sock"
        self.state = top / "card.json"
        self.state.write_text(json.dumps(FRESH))
        self.hands = Hands(self.control, self.state)
        self.manifest = top / "vjc-satochip-0.16-0.2.json"
        self.manifest.write_text(json.dumps(MANIFEST))
        self.bin = top / "bin"
        self.bin.mkdir()
        tool = self.bin / "satochip-tool"
        tool.write_text(f"#!{sys.executable}\n" + FAKE_TOOL)
        tool.chmod(0o755)
        self.log = top / "calls.log"

    def env(self, **more) -> dict[str, str]:
        """The environment of a run: nothing of the host's slot, the slot of the test."""
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("JCSLOT_") and key not in ("SATOCHIP_TOOL", "PCSCLITE_CSOCK_NAME")}
        env.update({jcslot.ENV_PCSC: str(self.pcsc), jcslot.ENV_CONTROL: str(self.control),
                    jcslot.ENV_MANIFEST: str(self.manifest), jcslot.ENV_TOOL: str(self.bin / "satochip-tool"),
                    "JCSLOT_FAKE_STATE": str(self.state), "JCSLOT_FAKE_LOG": str(self.log), "JCSLOT_FAKE_TOOLS": str(HERE)})
        for key, value in more.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def run(self, *args: str, **more) -> CompletedProcess:
        env = more.pop("env", None)
        return subprocess.run([sys.executable, str(JCSLOT), *args], env=env or self.env(**more),
                              capture_output=True, text=True, timeout=120)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def card(self) -> dict:
        return json.loads(self.state.read_text())

    def close(self) -> None:
        self.hands.close()
        self.pcsc_socket.close()


def a_lane(test: unittest.TestCase) -> Lane:
    tmp = tempfile.TemporaryDirectory(prefix="jcslot-test-")
    test.addCleanup(tmp.cleanup)
    lane = Lane(Path(tmp.name))
    test.addCleanup(lane.close)
    return lane


class TheSlotOfTheEnvironment(unittest.TestCase):
    def test_no_slot_configured_is_99_and_nothing_is_asked(self) -> None:
        for asked in (["check"], ["status"], ["journey"], ["transport"], ["evidence", "/nonexistent/out.json", "--record", "/x"],
                      ["control", "ping"]):
            with self.subTest(asked):
                done = subprocess.run([sys.executable, str(JCSLOT), *asked], env={k: v for k, v in os.environ.items() if not k.startswith("JCSLOT_")},
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 99, done.stderr)
                self.assertIn(jcslot.ENV_PCSC, done.stderr)

    def test_a_socket_that_is_not_there_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as top:
            done = subprocess.run([sys.executable, str(JCSLOT), "check"], env={**os.environ, jcslot.ENV_PCSC: f"{top}/none.comm"},
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2)
        self.assertIn(f"{jcslot.ENV_PCSC}={top}/none.comm: no such file", done.stderr)

    def test_a_file_that_is_not_a_socket_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as top:
            Path(top, "pcscd.comm").write_text("not a socket\n")
            done = subprocess.run([sys.executable, str(JCSLOT), "check"], env={**os.environ, jcslot.ENV_PCSC: f"{top}/pcscd.comm"},
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2)
        self.assertIn("is not a socket", done.stderr)

    def test_the_socket_of_the_system_pcscd_is_refused(self) -> None:
        lane = a_lane(self)
        with unittest.mock.patch.object(jcslot, "SYSTEM_SOCKETS", (str(lane.pcsc),)):
            with self.assertRaises(jcslot.Refused) as refused:
                jcslot.load_slot(lane.env())
        self.assertIn("is the socket of the system pcscd", str(refused.exception))
        self.assertEqual(jcslot.load_slot(lane.env()).pcsc, lane.pcsc)

    def test_a_control_path_that_is_not_a_socket_is_refused(self) -> None:
        lane = a_lane(self)
        not_a_socket = lane.dir / "control.txt"
        not_a_socket.write_text("")
        with self.assertRaises(jcslot.Refused) as refused:
            jcslot.load_slot(lane.env(**{jcslot.ENV_CONTROL: str(not_a_socket)}))
        self.assertIn(f"{jcslot.ENV_CONTROL}={not_a_socket} is not a socket", str(refused.exception))

    def test_a_manifest_of_another_applet_is_refused(self) -> None:
        lane = a_lane(self)
        doc = {**MANIFEST, "id": "vjc-seedkeeper-0.2-0.1", "applets": [{"family": "seedkeeper", "version": "0.2-0.1"}]}
        lane.manifest.write_text(json.dumps(doc))
        done = lane.run("check")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("the slot vjc-seedkeeper-0.2-0.1 has no satochip applet (seedkeeper): "
                      "this consumer is the Satochip client of specte-rs", done.stderr)
        self.assertEqual(lane.calls(), [], "the card was asked something")
        blank = {**MANIFEST, "id": "vjc-blank", "kind": "blank", "applets": []}
        lane.manifest.write_text(json.dumps(blank))
        done = lane.run("status")
        self.assertEqual(done.returncode, 2)
        self.assertIn("the slot vjc-blank has no satochip applet (none)", done.stderr)

    def test_a_manifest_of_another_schema_or_shape_is_refused(self) -> None:
        lane = a_lane(self)
        for doc, said in (({"schema": "other/v1", "id": "x"}, "is not of the schema"),
                          ({**MANIFEST, "schema": None}, "is not of the schema"),
                          ({k: v for k, v in MANIFEST.items() if k != "backend"}, "has no backend")):
            with self.subTest(said):
                lane.manifest.write_text(json.dumps(doc))
                with self.assertRaises(jcslot.Refused) as refused:
                    jcslot.load_slot(lane.env())
                self.assertIn(said, str(refused.exception))
        lane.manifest.write_text("{not json")
        with self.assertRaises(jcslot.Refused) as refused:
            jcslot.load_slot(lane.env())
        self.assertIn("is not JSON", str(refused.exception))
        lane.manifest.write_text(json.dumps({**MANIFEST, "applets": [MANIFEST["applets"][0], MANIFEST["applets"][0]]}))
        with self.assertRaises(jcslot.Refused) as refused:
            jcslot.load_slot(lane.env())
        self.assertIn("lists 2 satochip applets", str(refused.exception))

    def test_check_says_what_it_found_and_reaches_the_lane_only(self) -> None:
        lane = a_lane(self)
        done = lane.run("check", JCSLOT_READER="JCDK")
        self.assertEqual(done.returncode, 0, done.stderr)
        for said in (f"pcsc:    {lane.pcsc} (a socket)", f"control: {lane.control} (a socket)",
                     "slot:    vjc-satochip-0.16-0.2 (single), backend oracle-jcdk-26.1",
                     "applet:  satochip 0.16-0.2, package 5361746F43686970, instances 5361746F4368697000",
                     f"manifest: {lane.manifest} (sha256 {hashlib.sha256(lane.manifest.read_bytes()).hexdigest()})",
                     f"consumer: {jcslot.REPO} at ", "reader:  JCDK", "tool:    " + str(lane.bin / "satochip-tool"),
                     "control answers: OK pong", "readers of the lane: ['JCDK Simulator 00 00']"):
            self.assertIn(said, done.stdout)
        self.assertEqual([(call["argv"], call["reader"], call["PCSCLITE_CSOCK_NAME"]) for call in lane.calls()],
                         [(["readers"], "JCDK", str(lane.pcsc))])

    def test_check_without_a_tool_without_a_control_without_a_manifest(self) -> None:
        lane = a_lane(self)
        done = lane.run("check", SATOCHIP_TOOL="/nonexistent/satochip-tool")
        self.assertEqual(done.returncode, 2)
        self.assertIn("no /nonexistent/satochip-tool on the PATH", done.stdout)
        self.assertIn(jcslot.BUILD, done.stdout)
        done = lane.run("check", **{jcslot.ENV_CONTROL: None, jcslot.ENV_MANIFEST: None})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("control: none", done.stdout)
        self.assertIn(f"slot:    no {jcslot.ENV_MANIFEST}", done.stdout)
        self.assertNotIn("control answers", done.stdout)

    def test_a_pcscd_that_does_not_answer_refuses_the_check(self) -> None:
        lane = a_lane(self)
        Path(lane.bin, "satochip-tool").write_text(f"#!{sys.executable}\nimport sys\nsys.exit('error: no readers of the pcscd')\n")
        done = lane.run("check")
        self.assertEqual(done.returncode, 2)
        self.assertIn("pcscd:   no readers listed: error: no readers of the pcscd", done.stdout)

    def test_a_version_is_named_as_the_slots_name_it(self) -> None:
        self.assertEqual(jcslot.version_of([0, 14], [0, 2]), "0.14-0.2")
        self.assertEqual(jcslot.version_of([0, 16], [0, 2]), "0.16-0.2")


class TheStatus(unittest.TestCase):
    def test_the_status_of_the_card_as_json(self) -> None:
        lane = a_lane(self)
        done = lane.run("status", JCSLOT_READER="Simulator")
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        self.assertEqual(said, {
            "id": "vjc-satochip-0.16-0.2", "kind": "single", "backend": "oracle-jcdk-26.1", "applet_version": "0.16-0.2",
            "manifest": str(lane.manifest), "manifest_sha256": hashlib.sha256(lane.manifest.read_bytes()).hexdigest(),
            "pcsc_socket": str(lane.pcsc), "control_socket": str(lane.control), "lent_by": None,
            "reader": "JCDK Simulator 00 00", "atr": ATR, "protocol": [0, 16], "applet": [0, 2], "version": "0.16-0.2",
            "pin_tries": 5, "puk_tries": 3, "needs_2fa": False, "seeded": False, "setup_done": False, "ok": True,
        })
        self.assertEqual([(call["argv"], call["reader"], call["PCSCLITE_CSOCK_NAME"]) for call in lane.calls()],
                         [(["status", "--json"], "Simulator", str(lane.pcsc))])

    def test_the_socket_of_the_environment_is_never_taken(self) -> None:
        lane = a_lane(self)
        done = lane.run("status", PCSCLITE_CSOCK_NAME="/run/pcscd/pcscd.comm")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(lane.calls()[0]["PCSCLITE_CSOCK_NAME"], str(lane.pcsc))

    def test_no_card_says_so(self) -> None:
        lane = a_lane(self)
        lane.hands.handle("unplug")
        done = lane.run("status")
        self.assertEqual(done.returncode, 1)
        said = json.loads(done.stdout)
        self.assertEqual((said["ok"], said["error"], said["id"]), (False, "error: card is not present", "vjc-satochip-0.16-0.2"))

    def test_a_tool_built_before_the_json_is_refused(self) -> None:
        lane = a_lane(self)
        done = lane.run("status", JCSLOT_FAKE_NO_JSON="1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("has no `status --json`", done.stderr)
        self.assertIn(jcslot.BUILD, done.stderr)

    def test_the_status_word_behind_what_the_tool_said(self) -> None:
        said = lambda code, err: CompletedProcess([], code, "", err)  # noqa: E731
        self.assertEqual(jcslot.sw_of(said(0, "")), "9000")
        self.assertEqual(jcslot.sw_of(said(1, "error: the card refused with SW 9C06\n")), "9C06")
        self.assertEqual(jcslot.sw_of(said(1, "error: the PIN of the card was not verified\n")), "9C06")
        self.assertEqual(jcslot.sw_of(said(1, "error: card is not present\n")), None)
        self.assertEqual(jcslot.sw_of(said(1, "error: wrong PIN, 4 tries left\n")), None)


class TheControl(unittest.TestCase):
    def test_the_hands_of_the_user_pass(self) -> None:
        lane = a_lane(self)
        self.assertEqual(lane.run("control", "ping").stdout, "OK pong\n")
        self.assertEqual(lane.run("control", "ping").returncode, 0)
        done = lane.run("control", "fresh")
        self.assertEqual((done.returncode, done.stdout), (0, "OK fresh\n"))
        done = lane.run("control", "reformat")
        self.assertEqual(done.returncode, 2)
        self.assertIn("'reformat' is not a command of a control socket: ping, unplug, replug, cycle, fresh", done.stderr)
        done = lane.run("control", "ping", **{jcslot.ENV_CONTROL: None})
        self.assertEqual(done.returncode, 2)
        self.assertIn(f"no {jcslot.ENV_CONTROL}", done.stderr)

    def test_nobody_answering_is_a_failure(self) -> None:
        lane = a_lane(self)
        dead = lane.dir / "dead.sock"
        with socket.socket(socket.AF_UNIX) as bound:
            bound.bind(str(dead))   # a socket nobody listens on
            done = lane.run("control", "ping", **{jcslot.ENV_CONTROL: str(dead)})
        self.assertEqual(done.returncode, 1)
        self.assertIn("no answer from the control socket", done.stderr)


def needs_the_vector(test: unittest.TestCase) -> None:
    try:
        import cryptography  # noqa: F401
        import journey  # noqa: F401
    except ImportError as error:
        test.skipTest(f"the journey needs cryptography and the tools of the repository: {error}")


class TheJourney(unittest.TestCase):
    def setUp(self) -> None:
        needs_the_vector(self)
        self.lane = a_lane(self)

    def journey(self, lane: Lane, *more: str, **env) -> tuple[CompletedProcess, list[dict]]:
        with tempfile.TemporaryDirectory() as out:
            record = Path(out, "journey.jsonl")
            done = lane.run("journey", "--record", str(record), *more, **env)
            entries = [json.loads(line) for line in record.read_text().splitlines()] if record.exists() else []
        return done, entries

    def test_a_factory_fresh_card_passes_every_step_and_the_record_keeps_no_pin(self) -> None:
        done, entries = self.journey(self.lane)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([entry["name"] for entry in entries[1:]], JOURNEY)
        self.assertTrue(all(entry["ok"] and entry["level"] == "L1" for entry in entries[1:]), entries)
        words = {entry["name"]: entry["sw"] for entry in entries[1:]}
        self.assertEqual(words["xpub-without-pin-refused"], "9C06")
        self.assertEqual(words["setup"], "9000")
        self.assertEqual(words["sign-transaction-hash"], "9000")
        self.assertEqual(words["applet-version"], None)
        self.assertIn("journey: 9 of 9 steps ok (L1)", done.stdout)
        self.assertEqual(self.lane.card()["seeded"], True)
        # the record: the head, and the steps with what the tool said, never a PIN or the words
        head = entries[0]
        self.assertEqual((head["record"], head["level"], head["slot"]["id"]), ("jcslot", "L1", "vjc-satochip-0.16-0.2"))
        self.assertEqual(len(head["tool_sha256"]), 64)
        commands = [entry["command"] for entry in entries[1:] if "command" in entry]
        self.assertIn(["setup", "--pin", "<given>", "--puk", "<given>", "--mnemonic", "<given>"], commands)
        self.assertIn(["sign", "--pin", "<given>", "--path", "m/84h/1h/0h/0/0", "--hash", entries[-2]["command"][-1]], commands)
        text = json.dumps(entries)
        for secret in ("abandon", "about", jcslot.PUK, "--pin 1234"):
            self.assertNotIn(secret, text)
        # every call of the tool went to the lane's socket
        self.assertTrue(all(call["PCSCLITE_CSOCK_NAME"] == str(self.lane.pcsc) for call in self.lane.calls()))
        self.assertEqual([call["argv"][0] for call in self.lane.calls()],
                         ["status", "setup", "xpub", "unlock", "xpub", "sign", "status"])

    def test_a_card_set_up_already_fails_at_setup_and_sets_up_nothing(self) -> None:
        card = self.lane.card()
        self.lane.state.write_text(json.dumps({**card, "setup_done": True, "pin": "1234"}))
        done, entries = self.journey(self.lane)
        self.assertEqual(done.returncode, 1)
        names = [entry["name"] for entry in entries[1:]]
        self.assertEqual(names, ["get-status", "applet-version", "setup"])
        self.assertEqual((entries[-1]["ok"], entries[-1]["sw"]), (False, None))
        self.assertIn("the card is set up already: SETUP is not sent", entries[-1]["note"])
        self.assertEqual([call["argv"][0] for call in self.lane.calls()], ["status"])

    def test_another_key_than_the_vectors_fails_the_journey(self) -> None:
        done, entries = self.journey(self.lane, JCSLOT_FAKE_XPUB="tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba")
        self.assertEqual(done.returncode, 1)
        self.assertEqual([entry["name"] for entry in entries[1:]][-1], "bip32-get-extended-key")
        self.assertFalse(entries[-1]["ok"])
        self.assertIn("the card said 73c5da0a and tpubDC5FS", entries[-1]["note"])

    def test_a_signature_of_another_key_fails_the_journey(self) -> None:
        done, entries = self.journey(self.lane, JCSLOT_FAKE_SIGNER="another key")
        self.assertEqual(done.returncode, 1)
        self.assertEqual([entry["name"] for entry in entries[1:]][-1], "sign-transaction-hash")
        self.assertFalse(entries[-1]["ok"])
        self.assertIn("does not verify under the key derived here", entries[-1]["note"])

    def test_another_applet_than_the_manifest_says_fails_before_anything_is_written(self) -> None:
        doc = json.loads(json.dumps(MANIFEST))
        doc["applets"][0]["version"] = "0.14-0.2"
        self.lane.manifest.write_text(json.dumps(doc))
        done, entries = self.journey(self.lane)
        self.assertEqual(done.returncode, 1)
        self.assertEqual([entry["name"] for entry in entries[1:]], ["get-status", "applet-version"])
        self.assertIn("the card says 0.16-0.2, the manifest 0.14-0.2", entries[-1]["note"])
        self.assertEqual([call["argv"][0] for call in self.lane.calls()], ["status"])

    def test_a_wrong_pin_costs_no_try_of_a_card_that_was_not_set_up(self) -> None:
        # the PIN is given by the run: the card is set up with it, and opened with it
        done, _ = self.journey(self.lane, "--pin", "9999")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.lane.card()["pin"], "9999")

    def test_the_journey_needs_no_package_a_job_vm_has_not(self) -> None:
        # the Python of a job VM has no `mnemonic` (PyPI is not on the allowlist), so `commands`
        # is not to be imported there: the journey takes the vector from `journey` alone
        with tempfile.TemporaryDirectory() as bare:
            Path(bare, "mnemonic.py").write_text("raise ImportError('no mnemonic in a job VM')\n")
            done, entries = self.journey(self.lane, PYTHONPATH=bare)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(len(entries) - 1, len(JOURNEY))

    def test_what_the_journey_says_here_is_what_commands_says(self) -> None:
        # the message of the device's journey is said in two places; this holds them together
        try:
            import commands as c
        except ImportError as error:
            self.skipTest(f"no `mnemonic` in this Python: {error}")
        import journey as j
        self.assertEqual((jcslot.MESSAGE, jcslot.SIGN_MESSAGE_PATH), (c.MESSAGE, c.SIGN_MESSAGE_PATH))
        self.assertEqual(jcslot.path_text(jcslot.SIGN_MESSAGE_PATH), c.path_text(c.SIGN_MESSAGE_PATH))
        self.assertEqual(jcslot.message_digest(jcslot.MESSAGE), c.message_digest(c.MESSAGE))
        self.assertEqual(jcslot.public_key_at(j, jcslot.SIGN_MESSAGE_PATH), c.public_key_at(c.SIGN_MESSAGE_PATH))

    def test_a_host_that_cannot_derive_the_key_fails_it_and_says_so(self) -> None:
        # no RIPEMD-160 in the Python of the host (OpenSSL without its legacy provider): the
        # key is not derived there, and the step that judges it fails with the reason
        with tempfile.TemporaryDirectory() as bare:
            Path(bare, "sitecustomize.py").write_text(
                "import sys\n"
                f"sys.path.insert(0, {str(HERE)!r})\n"
                "import journey\n"
                "def unsupported(data):\n"
                "    raise ValueError('[digital envelope routines] unsupported')\n"
                "journey.hash160 = unsupported\n")
            done, entries = self.journey(self.lane, PYTHONPATH=bare)
        self.assertEqual(done.returncode, 1)
        self.assertEqual([entry["name"] for entry in entries[1:]][-1], "bip32-get-extended-key")
        self.assertIn("the key cannot be derived on this host: [digital envelope routines] unsupported", entries[-1]["note"])


class TheTransport(unittest.TestCase):
    def setUp(self) -> None:
        self.lane = a_lane(self)

    def test_the_card_taken_out_and_put_back_through_the_relay(self) -> None:
        lane = self.lane
        record, relay = Path(lane.dir, "transport.jsonl"), Path(lane.dir, "relay.sock")
        done = lane.run("transport", "--record", str(record), "--relay-socket", str(relay))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        entries = [json.loads(line) for line in record.read_text().splitlines()]
        self.assertEqual([entry["name"] for entry in entries[1:]], TRANSPORT)
        self.assertTrue(all(entry["ok"] and entry["level"] == "L2" for entry in entries[1:]), entries)
        steps = {entry["name"]: entry for entry in entries[1:]}
        self.assertIn("card is not present", steps["unplug"]["note"])
        self.assertIn("`present` says 01", steps["unplug"]["note"])
        self.assertEqual(steps["reset"]["note"], f"the ATR {ATR}")
        self.assertIn("transport: 10 of 10 steps ok (L2)", done.stdout)
        # the relay was this run's process, and is gone: its socket stands, as the tool leaves it
        served = [call for call in lane.calls() if call["argv"][0] == "serve"]
        self.assertEqual(len(served), 1)
        self.assertEqual(served[0]["argv"], ["serve", "--socket", str(relay)])
        self.assertFalse(Path(f"/proc/{served[0]['pid']}").exists(), "the relay was left running")
        self.assertTrue(all(call["PCSCLITE_CSOCK_NAME"] == str(lane.pcsc) for call in lane.calls()))
        self.assertEqual(lane.card()["unplugged"], False)

    def test_transport_needs_the_control_socket(self) -> None:
        done = self.lane.run("transport", **{jcslot.ENV_CONTROL: None})
        self.assertEqual(done.returncode, 2)
        self.assertIn(f"L2 needs {jcslot.ENV_CONTROL}", done.stderr)
        self.assertEqual(self.lane.calls(), [])

    def test_no_card_at_the_start_fails_at_once(self) -> None:
        self.lane.hands.handle("unplug")
        with tempfile.TemporaryDirectory() as out:
            record = Path(out, "transport.jsonl")
            done = self.lane.run("transport", "--record", str(record))
            entries = [json.loads(line) for line in record.read_text().splitlines()]
        self.assertEqual(done.returncode, 1)
        self.assertEqual([entry["name"] for entry in entries[1:]], ["get-status"])
        self.assertEqual(entries[-1]["note"], "error: card is not present")


class TheLentSlot(unittest.TestCase):
    """A job VM lends a slot: `/run/javacard/<slot>/status.json` saying ready, its socket, and
    the manifest under `/usr/share/javacard-slots`. A directory of the test stands in for `/run`
    and for `/usr/share` (`JCSLOT_LENT_ROOT`, `JCSLOT_LENT_MANIFESTS`); the real ones are not read."""
    SLOT = "vjc-satochip-0.16-0.2"

    def setUp(self) -> None:
        self.lane = a_lane(self)
        self.top = Path(tempfile.mkdtemp(prefix="jcslot-lent-"))
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        self.run_root = self.top / "run" / "javacard"
        self.share = self.top / "usr" / "share" / "javacard-slots"
        self.share.mkdir(parents=True)
        self.sockets: list[socket.socket] = []
        self.addCleanup(self.close_sockets)

    def close_sockets(self) -> None:
        for bound in self.sockets:
            bound.close()

    def lent(self, name: str = SLOT, said: dict | None = None, ready: bool = True, manifest: str | None = None) -> dict:
        """The layout of a lent slot; `said` is written into its status, `ready=False` leaves `ready` false."""
        place = self.run_root / name
        place.mkdir(parents=True)
        (self.share / f"{name}.json").write_text(manifest if manifest is not None else json.dumps({**MANIFEST, "id": name}))
        status = {"ready": ready, "slot": name, "reader": "JCDK Simulator 00 00", "pcsc_socket": str(place / "pcscd.comm"),
                  "manifest_sha256": hashlib.sha256((self.share / f"{name}.json").read_bytes()).hexdigest(),
                  "cap_sha256": "4a" * 32, "gp_list": [name]}
        status.update(said or {})
        bound = socket.socket(socket.AF_UNIX)   # the pcscd of the slot: a socket nothing answers
        bound.bind(status["pcsc_socket"])
        self.sockets.append(bound)
        (place / "status.json").write_text(json.dumps(status))
        return status

    def env(self, **more) -> dict[str, str]:
        return self.lane.env(JCSLOT_PCSC_SOCKET=None, JCSLOT_CONTROL_SOCKET=None, JCSLOT_MANIFEST=None,
                             JCSLOT_LENT_ROOT=str(self.run_root), JCSLOT_LENT_MANIFESTS=str(self.share), **more)

    def test_a_slot_ready_at_once_is_taken_with_its_socket_its_reader_and_its_manifest(self) -> None:
        status = self.lent()
        done = self.lane.run("check", env=self.env(JCSLOT_READER=None))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for said in (f"pcsc:    {status['pcsc_socket']} (a socket)", f"lent:    {self.run_root / self.SLOT / 'status.json'} says ready",
                     f"manifest: {self.share / self.SLOT}.json (sha256 {status['manifest_sha256']})",
                     "reader:  JCDK Simulator 00 00", "control: none"):
            self.assertIn(said, done.stdout)
        self.assertEqual([(call["argv"], call["reader"], call["PCSCLITE_CSOCK_NAME"]) for call in self.lane.calls()],
                         [(["readers"], "JCDK Simulator 00 00", status["pcsc_socket"])])
        done = self.lane.run("status", env=self.env())
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        self.assertEqual((said["id"], said["manifest"], said["pcsc_socket"], said["lent_by"], said["reader"]),
                         (self.SLOT, str(self.share / f"{self.SLOT}.json"), status["pcsc_socket"],
                          str(self.run_root / self.SLOT / "status.json"), "JCDK Simulator 00 00"))
        self.assertEqual(said["manifest_sha256"], status["manifest_sha256"])

    def test_the_reader_the_environment_names_wins(self) -> None:
        self.lent()
        self.lane.run("status", env=self.env(JCSLOT_READER="Simulator"))
        self.assertEqual(self.lane.calls()[-1]["reader"], "Simulator")

    def test_a_slot_ready_after_two_polls(self) -> None:
        place = self.run_root / self.SLOT
        place.mkdir(parents=True)
        (self.share / f"{self.SLOT}.json").write_text(json.dumps({**MANIFEST, "id": self.SLOT}))
        now, sleeps = [0.0], []
        status = {"ready": True, "slot": self.SLOT, "pcsc_socket": str(place / "pcscd.comm")}

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds
            if len(sleeps) == 1:   # the service writes the status while the job waits
                (place / "status.json").write_text(json.dumps(status))

        with unittest.mock.patch.object(jcslot, "read_json", wraps=jcslot.read_json) as read:
            slot = jcslot.lent(self.env(), clock=lambda: now[0], sleep=sleep)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(sleeps, [jcslot.POLL])
        self.assertEqual(slot.pcsc, Path(status["pcsc_socket"]))
        self.assertEqual(slot.digest, hashlib.sha256((self.share / f"{self.SLOT}.json").read_bytes()).hexdigest())

    def test_a_slot_that_never_says_ready_is_refused_after_the_wait(self) -> None:
        (self.run_root / self.SLOT).mkdir(parents=True)
        now, sleeps = [0.0], []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        with self.assertRaises(jcslot.Refused) as refused:
            jcslot.lent(self.env(JCSLOT_WAIT="3"), clock=lambda: now[0], sleep=sleep)
        self.assertEqual(str(refused.exception),
                         f"the slot {self.SLOT} is not ready: no status.json yet "
                         f"({self.run_root / self.SLOT / 'status.json'}, 3 s)")
        self.assertEqual(len(sleeps), 6)
        done = self.lane.run("check", env=self.env(JCSLOT_WAIT="0.6"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("is not ready: no status.json yet", done.stderr)
        self.assertIn("waiting for", done.stderr)
        self.assertEqual(self.lane.calls(), [])

    def test_ready_false_is_reported_with_its_reason(self) -> None:
        self.lent(said={"ready": False, "reason": "the Oracle kit is not in the VM"})
        done = self.lane.run("check", env=self.env(JCSLOT_WAIT="0.3"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("the slot vjc-satochip-0.16-0.2 is not ready: it says ready false: the Oracle kit is not in the VM", done.stderr)
        self.assertIn("waiting for", done.stderr)
        self.assertEqual(self.lane.calls(), [])

    def test_nothing_lent_is_99(self) -> None:
        env = self.env()
        env[jcslot.ENV_LENT] = str(self.top / "elsewhere")
        done = self.lane.run("check", env=env)
        self.assertEqual(done.returncode, 99)
        self.assertIn(f"nothing is lent: {self.top / 'elsewhere'} is not there", done.stderr)

    def test_the_manifest_is_the_one_the_service_hashed(self) -> None:
        self.lent(said={"manifest_sha256": "0" * 64})
        done = self.lane.run("check", env=self.env())
        self.assertEqual(done.returncode, 2)
        self.assertIn("is not the one the service hashed: sha256", done.stderr)
        self.assertIn(f"{'0' * 64} in {self.run_root / self.SLOT / 'status.json'}", done.stderr)
        (self.share / f"{self.SLOT}.json").unlink()
        done = self.lane.run("status", env=self.env())
        self.assertEqual(done.returncode, 2)
        self.assertIn(f"the manifest {self.share / self.SLOT}.json cannot be read", done.stderr)
        self.lent(name="vjc-seedkeeper-0.2-0.1", manifest=json.dumps({**MANIFEST, "id": "vjc-seedkeeper-0.2-0.1", "applets": [{"family": "seedkeeper"}]}))
        done = self.lane.run("status", env=self.env(JCSLOT_SLOT="vjc-seedkeeper-0.2-0.1"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("the slot vjc-seedkeeper-0.2-0.1 has no satochip applet (seedkeeper)", done.stderr)

    def test_the_status_of_another_slot_is_refused(self) -> None:
        self.lent(said={"slot": "vjc-satochip-0.14-0.2"})
        done = self.lane.run("check", env=self.env())
        self.assertEqual(done.returncode, 2)
        self.assertIn("says it lends the slot 'vjc-satochip-0.14-0.2', not 'vjc-satochip-0.16-0.2'", done.stderr)

    def test_another_slot_is_asked_by_name(self) -> None:
        other = "vjc-satochip-0.14-0.2"
        self.lent(name=other)
        done = self.lane.run("status", env=self.env(JCSLOT_SLOT=other))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["id"], other)
        self.assertEqual(self.lane.calls()[-1]["PCSCLITE_CSOCK_NAME"], str(self.run_root / other / "pcscd.comm"))

    def test_a_socket_named_by_the_environment_is_taken_as_before(self) -> None:
        status = self.lent()
        env = self.env()
        env[jcslot.ENV_PCSC] = str(self.lane.pcsc)
        done = self.lane.run("status", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        self.assertEqual((said["pcsc_socket"], said["lent_by"], said["manifest"]), (str(self.lane.pcsc), None, None))
        self.assertEqual(self.lane.calls()[-1]["PCSCLITE_CSOCK_NAME"], str(self.lane.pcsc))
        self.assertNotEqual(status["pcsc_socket"], str(self.lane.pcsc))

    def test_a_wait_that_is_not_a_number_is_refused(self) -> None:
        self.lent()
        done = self.lane.run("check", env=self.env(JCSLOT_WAIT="soon"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("JCSLOT_WAIT='soon' is not a number of seconds", done.stderr)


class TheEvidence(unittest.TestCase):
    def setUp(self) -> None:
        self.lane = a_lane(self)

    def records(self, top: Path, *files: tuple[str, list[dict]]) -> list[Path]:
        paths = []
        for name, entries in files:
            path = Path(top, name)
            path.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
            paths.append(path)
        return paths

    def test_the_result_names_its_slot_its_level_and_the_digest_of_the_records(self) -> None:
        lane = self.lane
        with tempfile.TemporaryDirectory() as out:
            journey = self.records(Path(out), ("journey.jsonl", [
                {"record": "jcslot", "level": "L1", "commit": "c0ffee"},
                {"level": "L1", "name": "get-status", "ok": True, "sw": "9000", "stdout": "reader: X\n"},
                {"level": "L1", "name": "setup", "ok": True, "sw": "9000", "command": ["setup", "--pin", "<given>"]}]))
            transport = self.records(Path(out), ("transport.jsonl", [
                {"level": "L2", "name": "readers", "ok": True, "sw": None},
                {"level": "L2", "name": "unplug", "ok": True, "sw": None, "note": "the command is refused: card is not present"}]))
            target = Path(out, "result.json")
            done = lane.run("evidence", str(target), "--record", str(journey[0]), "--record", str(transport[0]))
            self.assertEqual(done.returncode, 0, done.stderr)
            doc = json.loads(target.read_text())
            transcript = hashlib.sha256()
            for path in (*journey, *transport):
                transcript.update(path.read_bytes())
        self.assertEqual(sorted(doc), ["backend", "consumer", "level", "result", "schema", "slot", "steps", "transcript_sha256"])
        self.assertEqual(doc["schema"], "amperstrand.javacard.result/v1")
        self.assertEqual(doc["slot"], {"id": "vjc-satochip-0.16-0.2", "manifest_sha256": hashlib.sha256(lane.manifest.read_bytes()).hexdigest()})
        self.assertEqual(doc["consumer"], {"repo": "Amperstrand/specte-rs", "commit": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()})
        self.assertEqual(doc["backend"], "oracle-jcdk-26.1")
        self.assertEqual(doc["level"], "L2")
        self.assertEqual(doc["result"], "pass")
        self.assertEqual(doc["steps"], [
            {"name": "get-status", "sw": "9000", "ok": True},
            {"name": "setup", "sw": "9000", "ok": True},
            {"name": "readers", "sw": None, "ok": True},
            {"name": "unplug", "sw": None, "ok": True, "note": "the command is refused: card is not present"}])
        self.assertEqual(doc["transcript_sha256"], transcript.hexdigest())
        self.assertIn("result.json: pass (L2, 4 steps, slot vjc-satochip-0.16-0.2)", done.stdout)

    def test_a_failed_step_is_a_fail_and_l1_alone_stays_l1(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            record = self.records(Path(out), ("journey.jsonl", [
                {"level": "L1", "name": "setup", "ok": True, "sw": "9000"},
                {"level": "L1", "name": "sign-transaction-hash", "ok": False, "sw": None, "note": "does not verify"}]))[0]
            target = Path(out, "result.json")
            done = self.lane.run("evidence", str(target), "--record", str(record))
            self.assertEqual(done.returncode, 1)
            doc = json.loads(target.read_text())
        self.assertEqual((doc["level"], doc["result"]), ("L1", "fail"))
        self.assertEqual(doc["steps"][1], {"name": "sign-transaction-hash", "sw": None, "ok": False, "note": "does not verify"})

    def test_no_manifest_no_steps_or_a_broken_record_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            record = self.records(Path(out), ("journey.jsonl", [{"record": "jcslot"}]))[0]
            target = Path(out, "result.json")
            done = self.lane.run("evidence", str(target), "--record", str(record))
            self.assertEqual(done.returncode, 2)
            self.assertIn("no step in the records: nothing ran", done.stderr)
            record.write_text("{not json\n")
            done = self.lane.run("evidence", str(target), "--record", str(record))
            self.assertIn("has a line that is not JSON", done.stderr)
            record.write_text("")
            done = self.lane.run("evidence", str(target), "--record", str(record), **{jcslot.ENV_MANIFEST: None})
            self.assertEqual(done.returncode, 2)
            self.assertIn(f"no {jcslot.ENV_MANIFEST}: a result names its slot and its backend", done.stderr)
            self.assertFalse(target.exists())
            done = self.lane.run("evidence", str(target), "--record", str(Path(out, "never-written.jsonl")))
            self.assertIn("cannot be read", done.stderr)

    def test_what_is_not_for_a_record_is_not_written(self) -> None:
        self.assertEqual(jcslot.redacted(["setup", "--pin", "1234", "--puk", "1234567890123456", "--mnemonic", "abandon ... about"]),
                         ["setup", "--pin", "<given>", "--puk", "<given>", "--mnemonic", "<given>"])
        self.assertEqual(jcslot.redacted(["xpub", "--path", "m/84h/1h/0h", "--testnet", "--pin"]), ["xpub", "--path", "m/84h/1h/0h", "--testnet", "--pin"])


class OneRun(unittest.TestCase):
    def test_the_journey_then_the_transport_then_the_evidence(self) -> None:
        needs_the_vector(self)
        lane = a_lane(self)
        with tempfile.TemporaryDirectory() as out:
            journey, transport, target = Path(out, "journey.jsonl"), Path(out, "transport.jsonl"), Path(out, "result.json")
            done = lane.run("journey", "--record", str(journey))
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = lane.run("transport", "--record", str(transport))
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = lane.run("evidence", str(target), "--record", str(journey), "--record", str(transport))
            self.assertEqual(done.returncode, 0, done.stderr)
            doc = json.loads(target.read_text())
            text = target.read_text()
        self.assertEqual((doc["level"], doc["result"], len(doc["steps"])), ("L2", "pass", len(JOURNEY) + len(TRANSPORT)))
        # the card that came back is the one set up: seeded, and the same after the warm cycle
        self.assertEqual(lane.card()["seeded"], True)
        for secret in (WORDS, "abandon", "about", jcslot.PUK, "--pin", "mnemonic", "stdout"):
            self.assertNotIn(secret, text)
        self.assertTrue(all(sorted(step) in (["name", "ok", "sw"], ["name", "note", "ok", "sw"]) for step in doc["steps"]), doc["steps"])


def a_slot_is_lent() -> bool:
    """Whether the host lends a slot of itself (a job VM): `/run/javacard/` is there. The root
    the tests name stands in for it nowhere here: the real one, alone."""
    return Path(os.environ.get(jcslot.ENV_LENT) or jcslot.LENT).is_dir()


@unittest.skipUnless(os.environ.get(jcslot.ENV_PCSC) or a_slot_is_lent(),
                     "a real slot: JCSLOT_PCSC_SOCKET=<the socket of a lane>, or a job VM that lends one; "
                     "SATOCHIP_TOOL=<satochip-tool built from this tree>")
class TheRealSlot(unittest.TestCase):
    """The lane of the environment, or the slot a job VM lends. `check` and `status` ask the
    card nothing but its status; the journey sets a factory-fresh card up, and `transport`
    takes the card out and puts it back where a control socket is."""

    def run_tool(self, *args: str) -> CompletedProcess:
        return subprocess.run([sys.executable, str(JCSLOT), *args], capture_output=True, text=True, timeout=600)

    def test_check(self) -> None:
        done = self.run_tool("check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_status(self) -> None:
        done = self.run_tool("status")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(json.loads(done.stdout)["ok"])

    def test_journey(self) -> None:
        needs_the_vector(self)
        with tempfile.TemporaryDirectory(prefix="jcslot-") as out:
            record = Path(out, "journey.jsonl")
            done = self.run_tool("journey", "--record", str(record))
            print(done.stdout)
            for line in record.read_text().splitlines():
                entry = json.loads(line)
                if not entry.get("ok", True):
                    print(entry.get("stderr", ""))
        self.assertEqual(done.returncode, 0, "the journey did not pass")

    def test_transport(self) -> None:
        if not os.environ.get(jcslot.ENV_CONTROL):
            self.skipTest(f"no {jcslot.ENV_CONTROL}: the card is not taken out and put back")
        done = self.run_tool("transport")
        print(done.stdout)
        self.assertEqual(done.returncode, 0, "the transport did not pass")


if __name__ == "__main__":
    unittest.main()
