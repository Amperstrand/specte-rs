"""Robot keywords of the trusted reader: the device (the loopback, or the same device drawn
into its desktop window) over its console with a Satochip behind the relay of specte-rs, and
Bitcoin Core on a private regtest as the judge of what the card signed.

Reused as it is: `console.LoopbackPort` (the device and its console), `journey.Device` (events,
pictures), `journey.Core` (the private node: a coin for the account of the card, the verdict on
a signature), `satochip_journey` (the card unlocked, the test vector written through the
device). Nothing of `python/specter_harness` is changed: its targets are the spec model, the
legacy simulator and a board, and none of them takes a card.

Environment: `SPECTE_LOOPBACK` names the loopback built (without it the port would compile
one), `SPECTE_WINDOW` the example `window` built (for `surface=window`, which needs a DISPLAY),
`SATOCHIP_TOOL` the tool built (default: `satochip-tool` of the PATH), `TRUSTED_READER_SIM` the
directory of the simulator (`simulator.jar`, `out/`, the directories of applet classes),
`VCARD_SATOCHIP` the script of the virtual reader (default: `vcard/vcard_satochip.sh` next to
this file) and `VCARD_WORK` its directory (default `/tmp/specte-vcard`).

A card in a reader is never started from here: `Use Served Card` takes the socket of a relay
that is served already, under a lease held by whoever runs the suite. What is started here (the
simulator of a run, the relay, the node, the device) is stopped by `Stop Everything`.

The hands of the user exist for a virtual card only (`Take The Card Out`, `Put The Card Back`):
its bridge ejects and re-attaches the slot on the control port written in `VCARD_WORK/ports`.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import console
import journey as j
import satochip_journey as sj
from robot.api import logger
from robot.api.deco import keyword, library

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOL = os.environ.get("SATOCHIP_TOOL", "satochip-tool")
SIM = Path(
    os.environ.get("TRUSTED_READER_SIM", ROOT / "build" / "trusted-reader" / "sim")
)
APPLET_DIRS = {
    "0.14-0.2": "Farm-sato-v0.14-0.2",
    "0.16-0.1": "Farm-sato-v0.16-0.1",
    "0.16-0.2": "Farm-sato-v0.16-0.2",
}
AID = "5361746F43686970"  # "SatoChip"
# test material of the simulator, which is thrown away with its run (not a secret)
SIM_PIN, SIM_PUK = "1234", "1234567890123456"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _listening(port: int) -> bool:
    """Whether a port of this host is listened on, asked of the kernel table: a connection would
    be the one client the simulator of an applet takes."""
    out = subprocess.run(
        ["ss", "-tlnH"], capture_output=True, text=True, check=True
    ).stdout
    return any(
        line.split()[3].endswith(f":{port}")
        for line in out.splitlines()
        if line.split()
    )


@library(scope="SUITE", auto_keywords=False, version="0.1.0")
class TrustedReaderLibrary:
    def __init__(self, out: str = "artifacts/trusted-reader"):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.socket: str | None = None
        self._status_was: str | None = None
        self._jvm: subprocess.Popen | None = None
        self._sockets: Path | None = None
        self._vcard: str | None = None
        self._relay: subprocess.Popen | None = None
        self._core: j.Core | None = None
        self.port = None
        self.device: j.Device | None = None
        self.key: dict = {}
        self.review: dict | None = None
        self._answered: list = []

    # ------------------------------------------------------------------ the card
    @keyword("Start Simulator Card")
    def start_simulator_card(self, version: str = "0.14-0.2") -> str:
        """A factory-fresh applet of `version` in jCardSim (a JVM of this run, on a port of its
        own), the relay to it on a unix socket, and the card set up through the relay (a PIN
        and a PUK of test material; no seed: the device writes the test vector, see
        `Unlock Card`). Said: the socket of the relay."""
        classes = SIM / APPLET_DIRS[version]
        applet = (
            "org.satochip.applet.Satochip"
            if (classes / "org/satochip/applet/Satochip.class").exists()
            else "org.satochip.applet.CardEdge"
        )
        port = _free_port()
        # the log is of this run: a line of an earlier one would say nothing of this JVM
        (self.out / "simulator.log").unlink(missing_ok=True)
        with (self.out / "simulator.log").open("ab") as log:
            self._jvm = subprocess.Popen(
                [
                    "java",
                    "-cp",
                    f"{SIM / 'out'}:{SIM / 'simulator.jar'}",
                    "satochip.sim.PowerSimCli",
                    "-p",
                    str(port),
                    "-a",
                    AID,
                    "-c",
                    applet,
                    "-u",
                    f"file://{classes}/",
                ],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        deadline = time.monotonic() + 60.0
        while not _listening(port):
            if self._jvm.poll() is not None or time.monotonic() > deadline:
                raise AssertionError(
                    f"the simulator of {version} did not come up (see {self.out / 'simulator.log'})"
                )
            time.sleep(0.2)
        self._serve(["--sim", f"127.0.0.1:{port}"])
        setup = self._tool("setup", "--pin", SIM_PIN, "--puk", SIM_PUK)
        logger.info(setup.strip())
        self._status_was = self.card_status()
        return self.socket

    @keyword("Start Virtual Card")
    def start_virtual_card(self, version: str = "0.14-0.2") -> str:
        """A Satochip with no hardware at the level a host sees a card (`vcard_satochip.sh`):
        the applet in jCardSim behind a vpcd slot, a pcscd of the run in a container, and the
        relay of specte-rs on the reader `SatochipSim`. The code that talks to the card of the
        bench talks to this one. Factory-fresh, PIN and PUK of test material set, no seed (the
        device writes the test vector, see `Unlock Card`). Said: the socket of the relay.
        Stopped, container included, by `Stop Everything`."""
        script = os.environ.get(
            "VCARD_SATOCHIP", str(HERE / "vcard" / "vcard_satochip.sh")
        )
        work = os.environ.get("VCARD_WORK", "/tmp/specte-vcard")
        # known as started before it is: a chain that fails to come up is stopped by Stop Everything
        self._vcard = script
        self.socket = os.path.join(work, "satochip.sock")
        try:
            for step in (["up", version], ["fresh", version]):
                done = subprocess.run(
                    [script, *step],
                    capture_output=True,
                    text=True,
                    timeout=900,
                    check=False,
                )
                logger.info(
                    f"vcard_satochip.sh {step[0]}: rc={done.returncode}\n{done.stdout}{done.stderr}"
                )
                if done.returncode:
                    if done.returncode == 2 and step[0] == "up":
                        # refused before it started anything (a chain of another checkout is at
                        # VCARD_WORK: not this run's to stop), or failed and undone: the script
                        # stops what a start that failed had left, and gives back what it took
                        self._vcard = None
                    raise AssertionError(
                        f"vcard_satochip.sh {step[0]} refused (rc={done.returncode}): "
                        f"{(done.stderr or done.stdout).strip()[-400:]}"
                    )
        except subprocess.TimeoutExpired as error:
            raise AssertionError(
                f"vcard_satochip.sh did not end in time: {step}"
            ) from error
        self._status_was = self.card_status()
        return self.socket

    @keyword("Use Served Card")
    def use_served_card(self, socket_: str) -> str:
        """A card behind a relay that is served already (a card in a reader, under a lease
        that is not this library's to take or to let go). Nothing is sent to it here."""
        self.socket = socket_
        self._status_was = self.card_status()
        return self.socket

    @keyword("Serve Reader Card")
    def serve_reader_card(self, reader: str) -> str:
        """The relay to the card in a reader of pcscd, named as `satochip-tool readers` names
        it. The lease of its place and the bench flock are the caller's."""
        self._serve(["--reader", reader])
        self._status_was = self.card_status()
        return self.socket

    def _serve(self, card: list[str]) -> None:
        # the socket of the relay is not under the directory of the run: a unix socket has a
        # path of at most 108 bytes (SUN_LEN), and the directory of the evidence can be long
        if self._sockets is None:
            self._sockets = Path(
                tempfile.mkdtemp(prefix="specte-tr-", dir=tempfile.gettempdir())
            )
        path = str(self._sockets / "satochip.sock")
        Path(path).unlink(missing_ok=True)
        # the log of the relay is of this run: a line of an earlier one would say "serving" too
        # soon. Not the log of the simulator: its JVM is running, and writes to that file still
        # (it is cleared before the JVM starts).
        (self.out / "relay.log").unlink(missing_ok=True)
        with (self.out / "relay.log").open("ab") as log:
            self._relay = subprocess.Popen(
                [TOOL, "serve", *card, "--socket", path],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        deadline = time.monotonic() + 30.0
        while "serving" not in (self.out / "relay.log").read_text(errors="replace"):
            if self._relay.poll() is not None or time.monotonic() > deadline:
                raise AssertionError(
                    f"the relay did not serve {path} (see {self.out / 'relay.log'})"
                )
            time.sleep(0.1)
        self.socket = path

    def _tool(self, *args: str) -> str:
        # bounded: the relay serves one client at a time, and a call made while the device
        # holds it would wait for good (stop the device before asking the card)
        try:
            done = subprocess.run(
                [TOOL, "--socket", self.socket, *args],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise AssertionError(
                f"satochip-tool {args[0]} got no answer in 60 s: is the device still on the relay?"
            ) from error
        if done.returncode:
            raise AssertionError(
                f"satochip-tool {args[0]} refused: {done.stderr.strip() or done.stdout.strip()}"
            )
        return done.stdout

    @keyword("Card Status")
    def card_status(self) -> str:
        """What the card says of itself to a SELECT by its AID and GET STATUS: no PIN, no
        secure channel, nothing written."""
        return self._tool("status").strip()

    @keyword("Card Should Be")
    def card_should_be(self, protocol: str, applet: str, seeded: bool = True) -> None:
        status = self.card_status()
        logger.info(status)
        wanted = f"protocol {protocol}, applet {applet},"
        if (
            wanted not in status
            or ("seeded, set up" if seeded else "no seed, set up") not in status
        ):
            raise AssertionError(
                f"the card is not as wanted ({wanted}{' seeded' if seeded else ' without seed'}): {status}"
            )

    @keyword("Card Status Should Be As It Was")
    def card_status_should_be_as_it_was(self) -> None:
        """The tries and the seed of the card as they were when the card was taken: nothing of
        the card was spent or changed by what the device asked of it."""
        if self._status_was is None:
            raise AssertionError("no card was taken before")
        now = self.card_status()
        if now != self._status_was:
            raise AssertionError(
                f"the card changed:\n  was: {self._status_was}\n  now: {now}"
            )

    # ---------------------------------------------------------------- the device
    @keyword("Start Trusted Reader")
    def start_trusted_reader(
        self, surface: str = "loopback", dump_frames: bool = True
    ) -> None:
        """The device with the wallet of specte-rs and the key of the card (`--wallet=real
        --smartcard=unix:<relay>`): all console on `loopback`; the same, drawn into a desktop
        window with its console on the standard streams too, on `window`."""
        built = os.environ.get("SPECTE_LOOPBACK")
        if surface == "window":
            built = os.environ.get("SPECTE_WINDOW")
        if not built:
            raise AssertionError(
                f"surface={surface}: the program built is not named in the environment "
                "(SPECTE_LOOPBACK, or SPECTE_WINDOW for the window)"
            )
        more = ["--wallet=real", f"--smartcard=unix:{self.socket}"]
        if surface == "window":
            frames = self.out / "window-frames"
            frames.mkdir(parents=True, exist_ok=True)
            more += [f"--dump={frames}"] if dump_frames else []
        was = os.environ.get("SPECTE_LOOPBACK")
        os.environ["SPECTE_LOOPBACK"] = built
        try:
            self.port = console.LoopbackPort("regtest", more=more)
        finally:
            if was is None:
                os.environ.pop("SPECTE_LOOPBACK", None)
            else:
                os.environ["SPECTE_LOOPBACK"] = was
        self.device = j.Device(self.port, self.out)
        if not console.wait_for_boot(self.port, 120.0):
            raise AssertionError("the device did not come up in 120 s")

    @keyword("Device Identity Should Name The Card")
    def device_identity_should_name_the_card(self) -> None:
        identity = self.device.control("!identity")
        logger.info(json.dumps(identity))
        wanted = {
            "smartcard": "satochip",
            "wallet": True,
            "crypto": "specte-wallet",
            "renderer": "embedded-graphics",
        }
        wrong = {
            k: (v, identity.get(k)) for k, v in wanted.items() if identity.get(k) != v
        }
        if wrong:
            raise AssertionError(
                f"the device is not the trusted reader wanted (wanted, said): {wrong}"
            )

    @keyword("Locked Device Should Refuse The Key")
    def locked_device_should_refuse_the_key(self) -> None:
        answers = {
            ask: self.device.host(ask) for ask in ("fingerprint", "xpub m/84h/1h/0h")
        }
        logger.info(json.dumps(answers))
        if not all(str(answer).startswith("error") for answer in answers.values()):
            raise AssertionError(
                f"before the PIN the device answered the key: {answers}"
            )

    @keyword("Unlock Card")
    def unlock_card(self, pin: str = "1234", provision: bool = False) -> None:
        """The PIN typed at the pad of the device, to its main menu. With `provision` the test
        vector is written from the recovery screen of the device (a card without a seed: the
        simulator of a run; never a card of the bench)."""
        record = sj.journey_unlock(self.device, pin, provision)
        if not j.passed(record):
            raise AssertionError(
                f"the card was not unlocked: {record.get('error')} {record.get('checks')}"
            )

    @keyword("Card Key Should Be The Test Vector")
    def card_key_should_be_the_test_vector(self) -> None:
        self.key = j.key_of(self.device)
        logger.info(json.dumps(self.key))
        derived = j.account_of(j.TEST_WORDS)
        if (self.key["fingerprint"], self.key["xpub"]) != derived:
            raise AssertionError(
                f"the key of the card is not the test vector's: {self.key} (derived here: {derived})"
            )

    def _screen_now(self) -> dict:
        events, _ = self.device.ask(json.dumps({"cmd": "screen"}), 30.0)
        shown = [event for event in events if event.get("event") == "screen"]
        return shown[-1] if shown else {}

    @keyword("Tap")
    def tap(self, text: str) -> None:
        """Tap the button `text` of the screen, as `journey.Device.command` does it: a screen
        without that button ends the story."""
        self.device.command(json.dumps({"cmd": "click", "text": text}))

    @keyword("Capture Panel")
    def capture_panel(self, name: str) -> str:
        """What the panel shows, as a PNG of the directory of the run. Said: its path."""
        picture = self.device.picture(name)
        if picture is None:
            raise AssertionError(f"the panel could not be read for {name}")
        return str(picture)

    # ------------------------------------------------------------------ Core
    @keyword("Start Isolated Regtest")
    def start_isolated_regtest(self) -> int:
        """A private node of Bitcoin Core on regtest, in the directory of the run (the shared
        nodes of the bench are not touched); the node of a story before is stopped first. Said:
        its RPC port."""
        if self._core is not None:
            self._core.stop()
        self._core = j.Core(shutil.which("bitcoind") or "bitcoind", datadir=self.out)
        return self._core.port

    @keyword("Fund Card Account")
    def fund_card_account(self) -> str:
        """A wallet of Core that watches the account of the card's key, and a coin at its first
        address. Said: the address, the one of the test vector."""
        funded = self._core.fund(self.key["fingerprint"], self.key["xpub"])
        logger.info(json.dumps(funded))
        if funded["address"] != j.TEST_ADDRESS or funded["btc"] != "0.50000000":
            raise AssertionError(
                f"the account of the card was not funded as the vector says: {funded}"
            )
        return funded["address"]

    @keyword("Request Transaction Signature")
    def request_transaction_signature(self) -> str:
        """A transaction of the card's coin, built by Core, asked of the device. The device
        shows it and waits: the answer comes with `Approve Transaction`, and not before."""
        events, _ = self.device.ask(
            json.dumps({"cmd": "host", "request": "sign " + self._core.psbt()}), 120.0
        )
        self._answered = [event for event in events if event.get("event") == "host"]
        shown = [event for event in events if event.get("event") == "screen"]
        self.review = shown[-1] if shown else None
        return (self.review or {}).get("title", "")

    @keyword("Transaction Review Should Be Shown")
    def transaction_review_should_be_shown(
        self, picture: str, input_btc: str = "0.50000000 tBTC", outputs: int = 2
    ) -> str:
        """The popup of a transaction, as the user sees it: what it spends is in the title of the
        screen the device told of; where it goes is on the panel only, read from the pixels of
        `picture` as `journey.read_page` reads a page (the amounts paid, each under the whole,
        together less than it by the fee); and `Cancel` beside `Confirm`. No answer to the host
        while nobody approved it. Said: what the review says."""
        review = self.review or {}
        if not (review.get("popup") and review.get("template") == "transaction"):
            raise AssertionError(f"the device does not show a transaction: {review}")
        title = str(review.get("title", ""))
        if input_btc not in title:
            raise AssertionError(
                f"the review is not of a spend of {input_btc}: {title!r}"
            )
        buttons = [button.get("text") for button in review.get("buttons") or []]
        if sorted(buttons) != ["Cancel", "Confirm"]:
            raise AssertionError(f"the review offers {buttons}, not Cancel and Confirm")
        if self._answered:
            raise AssertionError(
                f"the device answered before it was approved: {self._answered[-1].get('result')}"
            )
        paid = [amount for _, amount in j.read_page(Path(picture))["amounts"]]
        whole = float(input_btc.split()[0])
        if (
            len(paid) != outputs
            or not 0 < sum(float(amount) for amount in paid) < whole
        ):
            raise AssertionError(
                f"the review pays {paid}, not {outputs} outputs out of {whole}"
            )
        return f"{title} | pays {' and '.join(paid)} tBTC"

    @keyword("Approve Transaction")
    def approve_transaction(self, taps_at_most: int = 8) -> str:
        """`Confirm` tapped as a user would, until the device answers the host. Said: the PSBT
        the card signed (the key never left it)."""
        for _ in range(taps_at_most):
            events, _ = self.device.ask(
                json.dumps({"cmd": "click", "text": "Confirm"}), 120.0
            )
            answers = [event for event in events if event.get("event") == "host"]
            if answers:
                signed = str(answers[-1]["result"])
                if signed.startswith("error"):
                    raise AssertionError(f"the device refused to sign: {signed}")
                return signed
        raise AssertionError(
            f"{taps_at_most} taps of Confirm, and the request is still waiting"
        )

    @keyword("Signature Should Be Judged By Regtest")
    def signature_should_be_judged_by_regtest(self, signed: str) -> str:
        """Core on what the card signed: the PSBT finalized, the transaction taken to the
        mempool, broadcast, mined. Said: the id of the transaction."""
        verdict = self._core.judge(signed)
        logger.info(json.dumps(verdict))
        if not (
            verdict.get("complete")
            and verdict.get("mempool")
            and verdict.get("confirmations", 0) >= 1
        ):
            raise AssertionError(f"Core did not take what the card signed: {verdict}")
        return verdict["txid"]

    # ------------------------------------------------------------- the card in hand
    def _card_control(self, command: str) -> str:
        """One command to the bridge of the virtual card, through its runner ("control"): the
        hands of the user. The bridge answers "OK <command>"; its port is not on the host."""
        if self._vcard is None:
            raise AssertionError(
                "no virtual card to take out: the story needs one (Start Virtual Card)"
            )
        done = subprocess.run(
            [self._vcard, "control", command],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        said = (done.stdout.splitlines() or [""])[0].strip()
        logger.info(f"the card: {command} -> {said}")
        if not said.startswith("OK"):
            raise AssertionError(f"the bridge did not {command} the card: {said}")
        return said

    @keyword("Take The Card Out")
    def take_the_card_out(self) -> None:
        """The card leaves its reader while the device stays up: the slot is ejected (pcscd
        sees the card go) and the card is powered down, as a card taken out is. Then a moment,
        what pcscd takes to see it. Only with a virtual card."""
        self._card_control("unplug")
        time.sleep(1.5)

    @keyword("Put The Card Back")
    def put_the_card_back(self) -> None:
        """The card is back in its reader: the same card (its seed and its PIN stay), its
        session gone with its power. The relay takes it again at its next command. Only with a
        virtual card."""
        self._card_control("replug")
        time.sleep(2.0)

    @keyword("Tap Should Be Refused By The Card")
    def tap_should_be_refused_by_the_card(
        self, button: str = "Confirm", said: str = "card is not present"
    ) -> str:
        """`button` tapped while the card is out of its reader: nothing is
        signed. The host is told what the card said ("error: <said>"), not that the wallet would
        have no key; the panel says that nothing was signed, why, and what to do. Said: what the
        panel says."""
        events, _ = self.device.ask(json.dumps({"cmd": "click", "text": button}), 60.0)
        answers = [event for event in events if event.get("event") == "host"]
        shown = [event for event in events if event.get("event") == "screen"]
        if not answers:
            raise AssertionError(f"the device did not answer the host: {events}")
        answered = str(answers[-1].get("result"))
        if answered != f"error: {said}":
            raise AssertionError(f"the host was told {answered!r}, not 'error: {said}'")
        panel = shown[-1] if shown else {}
        title, message = str(panel.get("title", "")), str(panel.get("message", ""))
        if title != "Smartcard error" or not (
            message.startswith("Nothing was signed (")
            and message.endswith("Put the card back and enter its PIN.")
        ):
            raise AssertionError(
                f"the panel does not say that nothing was signed: {title!r} {message!r}"
            )
        return f"{title}: {message}"

    @keyword("The Panel Should Ask For The Pin")
    def the_panel_should_ask_for_the_pin(self) -> None:
        """The device is at its PIN screen: locked since the card left."""
        screen = self._screen_now()
        if screen.get("template") != "pin" or "PIN" not in str(screen.get("title", "")):
            raise AssertionError(f"the panel does not ask for the PIN: {screen}")

    # ------------------------------------------------------------------ the end
    @keyword("Stop Trusted Reader")
    def stop_trusted_reader(self) -> None:
        """The device only: its console closed. The card stays behind its relay, where the
        status of it can be read (it cannot while the device is on the relay)."""
        if self.port is not None:
            self.port.close()
            self.port = None

    @keyword("Stop Everything")
    def stop_everything(self) -> None:
        """What was started here, stopped here; a served relay (a card in a reader) is left
        to whoever serves it."""
        self.stop_trusted_reader()
        if self._core is not None:
            self._core.stop()
            self._core = None
        for process in (self._relay, self._jvm):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
        self._relay = None
        self._jvm = None
        if self._sockets is not None:
            shutil.rmtree(self._sockets, ignore_errors=True)
            self._sockets = None
        if self._vcard is not None:
            subprocess.run(
                [self._vcard, "down"],
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            self._vcard = None
