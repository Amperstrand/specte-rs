# A finger down on one screen when another comes up: what the legacy confirms (2026-12-20)

The lane `parity/gesture-bound-to-its-screen` (an opencode session), for #515, on the base
`main` at `98b1f3fa`. The oracle is `fa39eb7` (`bin/micropython_unix`, sha256
`110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0`), read only; its LVGL is 6.0.2
(`f469-disco/usermods/udisplay_f469/lvgl`, at `dd100e5`).

The question: a finger goes down on the screen that is up and stays there; a request of the
host comes and another screen comes up under it; the finger is lifted. What does the device take
it as? The port said: a tap on the widget under the finger, which is now one of the new screen:
a transaction is confirmed by a finger that never chose to (#515). The signer keeps a tap on the
page the finger went down on (`trusted-display::Pointer`, Amperstrand/signer `6651cbb`, A17).
The legacy had not been asked.

## What the sources say

- `indev_proc_press` (lv_indev.c:683-767) is run on every read of the pointer while it is down.
  With no drag in progress and the object not protected against `PRESS_LOST`, it searches the
  object under the point again, on the screen that is up (`lv_disp_get_scr_act`, :698-702). A
  different object gets `PRESS_LOST`, the new one gets `PRESSED` (:720-767), and the press is
  counted from then (`pr_timestamp`, :741).
- `indev_proc_release` (lv_indev.c:836+) sends `RELEASED`, `SHORT_CLICKED` and `CLICKED` to
  `act_obj`, the object of the screen that is up.
- A request of the host is a popup: `Specter.process_host_request` (src/specter.py:679) shows
  it with `show_screen(popup)` (src/gui/async_gui.py:67-83), `open_popup` does `lv.scr_load(scr)`
  (src/gui/async_gui.py:54-60), and `on_release` (src/gui/decorators.py:32-41) runs the
  callback of a button on `lv.EVENT.RELEASED`.

So the sources say the legacy confirms. The sources are not a measurement: the simulator answers
`{"cmd":"click"}` from the console by calling the callback of the button
(`tools/legacy_sim/trace_sim.py`), which never holds a finger, and the same answers are what the
recorded stories are made of. Nothing recorded had asked the question.

## The measurement

`measure_legacy.py` boots the legacy simulator of the oracle on a private X server, chooses a
PIN, generates a key (the USB host is enabled by the main menu, which comes with a key), and
drives the pointer with `xdotool` on the window of SDL 1.2: its button and motion events are
what `SDL.mouse_read` gives LVGL (`lv_sdl_hal/SDL/SDL_mouse.c:49-69`), the way the touch
controller's readings reach it on the board. The `click` of the console is used for nothing but
the boot and the turns-down.

The request is `setlabel <name>` (`src/apps/label.py`): a prompt as a popup over the menu, and
an answer that tells the ends apart: confirmed, the host gets the name back; turned down,
`error: User cancelled`. On the prompt, Cancel is at `[20, 700, 210, 70]` and Confirm at
`[250, 700, 210, 70]`; the pointer is put at the centre of Confirm, `(355, 735)`. On the main
menu a button is there: Settings, `[20, 705, 440, 70]`.

| Scenario | What was done | What the host got |
|---|---|---|
| `probe` | The request comes; Cancel is pressed from the console. | `error: User cancelled` |
| `rest` | The pointer goes down on the main menu over Settings and stays (1.1 s); the request comes (the prompt is up 35 ms after it was sent); 1.0 s later the pointer is lifted. | `rest`: **the request was confirmed** |
| `press` | The request comes; the pointer goes down on Confirm and up. | `press` |

The label of the device was `Specter-DIY` before and `press` after (`getlabel`). The console of
the trace saw, for `rest`: the menu (seq 8), the prompt `Set device label to: rest` (seq 9,
popup), then the menu (seq 10): no settings screen, no button of the menu was taken. The whole
record is `result.json` (the identity of the simulator, the three scenarios, the console of the
trace); the console of the simulator is `legacy-sim.log`. One run, on the code of the oracle,
unchanged.

## What it means

- The legacy firmware has the race of #515: a finger that went down on the menu confirms the
  request of the host that came up under it. The button it went down on is not taken; the
  request is.
- The port closes it (#515): a tap is made on the screen the finger went down on, and a lift
  that ends on another screen taps nothing. That is a difference a user can meet, on purpose,
  and it is recorded as a known divergence (`tap-on-the-screen-it-went-down-on` of
  `port/ledger.json`, D21), with this record as its evidence. The number of the decision, if the
  owner wants one, is the owner's.
- What stays open in both: the host chooses when its request comes, and can change the screen
  just before a tap begins; a finger that goes down on the prompt confirms. The rule is about
  the lift, not about the press.

## Running it again

From the root of the repository, in a network namespace of its own:

    tools/netns-exec .venv/bin/python \
        docs/research/experiments/2026-12-20-gesture-across-screens/measure_legacy.py

`SPECTER_LEGACY_ROOT` names the oracle (the default is the tree of the oracle of the host).
Needs `xdotool` and `Xvfb`; takes about two minutes. It rewrites `result.json` and
`legacy-sim.log` next to itself.
