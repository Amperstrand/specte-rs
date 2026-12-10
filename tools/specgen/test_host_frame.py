#!/usr/bin/env python3
"""Known-answer tests for the frame a request of the host leaves under the screen.

  .venv/bin/python tools/specgen/test_host_frame.py

A request of the host that opens a screen puts the screen it was made on under it, and the
device goes back there when the screen closes. A request that opens no screen puts nothing
under: in the legacy a screen goes up only when an app calls the function that `show_screen`
returns (src/gui/async_gui.py:67-83), and the apps that answer `fingerprint`
(src/apps/xpubs/xpubs.py:263-264), `getlabel` (src/apps/label.py:27-30) and `listwallets`
(src/apps/wallets/manager.py:163-164) return without calling it. The Rust model pushes only
where a screen opens (`open_host` in rust/model/src/lib.rs, and the review of a signature in
`host_begin`). Found as #92: the spec model pushed for every request, so Back stayed on the
same screen after such a request.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from specter_harness.spec import SpecModel, load_spec  # noqa: E402

WITHOUT_A_SCREEN = [
    ("fingerprint", "xpubs app, src/apps/xpubs/xpubs.py:263-264"),
    ("listwallets", "wallets app, src/apps/wallets/manager.py:163-164"),
    ("getlabel", "label app, src/apps/label.py:27-30"),
]


def on_the_settings(spec):
    """A model standing on the settings, the main menu one screen under, as a story leaves it."""
    model = SpecModel(spec, start="menu.main")
    model.act({"do": "click", "label": "Settings"})
    return model


class TheFrameUnderAHostRequest(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec()

    def test_a_request_that_opens_no_screen_leaves_no_frame(self):
        # src/gui/async_gui.py:67-83: the screen goes up inside the function an app must call
        for request, where in WITHOUT_A_SCREEN:
            with self.subTest(request):
                model = on_the_settings(self.spec)
                self.assertEqual(model.stack, ["menu.main"])
                model.act({"do": "host", "request": request})
                self.assertEqual(model.stack, ["menu.main"], where)
                model.act({"do": "click", "label": "Back"})
                self.assertEqual((model.state, model.stack), ("menu.main", []), where)

    def test_a_request_no_app_knows_leaves_no_frame(self):
        # src/specter.py, process_host_request: HostError, and no screen
        model = on_the_settings(self.spec)
        out = model.act({"do": "host", "request": "backup"})
        self.assertIsNone(out["screen"])
        self.assertTrue(model.host_result.startswith("error: Can't find matching app"))
        self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]))
        model.act({"do": "click", "label": "Back"})
        self.assertEqual((model.state, model.stack), ("menu.main", []))

    def test_a_request_that_opens_a_screen_goes_back_to_where_it_was_made(self):
        # src/apps/label.py: the screen of setlabel is shown, and closed with its answer
        model = on_the_settings(self.spec)
        out = model.act({"do": "host", "request": "setlabel Foo"})
        self.assertEqual(out["screen"], "Prompt")
        self.assertEqual((model.state, model.stack), ("settings", ["menu.main"]))
        model.act({"do": "click", "label": "Back"})
        self.assertEqual((model.state, model.stack), ("menu.main", []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
