#!/usr/bin/env python3
"""The card seat tool without a card, and once with the real lease.

  .venv/bin/python rust/board/tools/test_javacard_seat.py
  SPECTE_VCARD_SEAT=1 python3 rust/board/tools/test_javacard_seat.py     # on the bench host only

The first tests need neither pyscard nor the coordinator: a fake card answers as the
bridge answered on 2026-12-10. The last takes the real seat, so it runs only when it is
asked for: it needs labgrid-client, pyscard and the card on the host.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import javacard_seat  # noqa: E402

# what the bridge answered on 2026-12-10, read through the lane pcscd instance
RUN = {
    "atr": "3B858131FE458073C8211084",
    "select": {
        "request": "00A4040009A00000015145434F01",
        "response": "6F168409A00000015145434F019009564A415641434152449000",
        "sw": "9000",
    },
    "echo": {"request": "00B000000470696E67", "response": "70696E679000", "sw": "9000"},
}


class FakeCard:
    """Answers as the bridge does, or as told otherwise.

    The bridge ends what it sends with the status word, and the lane driver reports the
    same status word on its own: so the data of the run carries 9000 at its end.
    """

    def __init__(self, atr: str = javacard_seat.ATR, mark: bool = True, echo: bool = True) -> None:
        self.atr, self.mark, self.echo = atr, mark, echo
        self.connected = False

    def connect(self) -> None:
        self.connected = True

    def getATR(self) -> list:
        return list(bytes.fromhex(self.atr))

    def transmit(self, capdu: list):
        if capdu[:4] == [0x00, 0xA4, 0x04, 0x00]:
            if not self.mark:
                return [], 0x6A, 0x82
            fci = bytes.fromhex("6F168409") + javacard_seat.ECHO_AID + bytes.fromhex("9009") + javacard_seat.MARK
            return list(fci + b"\x90\x00"), 0x90, 0x00
        if self.echo:
            return list(javacard_seat.PING + b"\x90\x00"), 0x90, 0x00
        return [], 0x6D, 0x00

    def disconnect(self) -> None:
        self.connected = False


class TheCommands(unittest.TestCase):
    def test_select_is_the_command_the_card_takes(self) -> None:
        self.assertEqual(javacard_seat.select(javacard_seat.ECHO_AID).hex().upper(), RUN["select"]["request"])

    def test_echo_carries_the_bytes(self) -> None:
        self.assertEqual(javacard_seat.echo(javacard_seat.PING).hex().upper(), RUN["echo"]["request"])


class TheAnswers(unittest.TestCase):
    def test_what_the_run_of_2026_12_10_brought_is_our_card(self) -> None:
        self.assertTrue(javacard_seat.judge(RUN))

    def test_the_fake_card_is_asked_and_judged(self) -> None:
        exchanges = []
        got = javacard_seat.ask(FakeCard(), exchanges)
        self.assertTrue(got["ok"])
        self.assertEqual(got["select"]["response"], RUN["select"]["response"])
        self.assertEqual([e["request"] for e in exchanges], [RUN["select"]["request"], RUN["echo"]["request"]])

    def test_another_atr_is_not_our_card(self) -> None:
        self.assertFalse(javacard_seat.ask(FakeCard(atr="3B00"))["ok"])

    def test_a_select_without_the_mark_is_not_our_card(self) -> None:
        got = javacard_seat.ask(FakeCard(mark=False))
        self.assertFalse(got["ok"])
        self.assertEqual((got["select"]["sw"], got["select"]["response"]), ("6A82", ""))

    def test_an_echo_that_changes_the_bytes_is_not_our_card(self) -> None:
        card = FakeCard()
        answer = card.transmit

        def changed(capdu: list):
            response, sw1, sw2 = answer(capdu)
            return (response[:-1] if capdu[1] == 0xB0 else response), sw1, sw2

        card.transmit = changed
        self.assertFalse(javacard_seat.ask(card)["ok"])


@unittest.skipUnless(os.environ.get("SPECTE_VCARD_SEAT"), "the real lease: SPECTE_VCARD_SEAT=1, on the bench host")
class TheSeat(unittest.TestCase):
    def test_the_card_answers_under_the_lease(self) -> None:
        self.assertEqual(javacard_seat.main(["--identity", f"test-javacard-seat-{os.getpid()}"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
