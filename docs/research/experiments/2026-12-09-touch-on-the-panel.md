# Touch on the panel: the first pointer events of the board (2026-12-09)

**What this is.** The first taps of a finger on the panel of the STM32F469I-DISCO that runs the
Rust firmware, with the console open. It is item 1 of #39 ("one tap on the panel"): before this
run the touch controller answered its ID and no pointer event had been seen. Item 2 (a photo of
the panel with the S20) was taken alongside. Done at about 17:30 UTC, before the 19:00 UTC slot
of that list, on the owner's word: the owner's hand on the panel, an agent on the console and
on the camera. The place `f469-specter-film` was taken from 17:29:51 to 17:52:49 UTC. Nothing
was written to the board, and the debugger was not opened.

**The board.** The image of #70, which `main` at `1e76e9e` builds with the wallet: 1,599,820
bytes, `image.crc32` `0x8d1c2dbd`. Up since 11:12 UTC. On the main menu when the run began.

**How it ran.** Three watches of the console, read only, and the owner tapping by hand between
them. The third was asked for as one finger only.

| watch | UTC | lines from the board |
|---|---|---|
| first | 17:30:59 to 17:36:10 | 0 |
| second | 17:38:30 to 17:41:30 | 27 |
| third | 17:44:24 to 17:47:36 | 12 |

The owner's word after the third: "i tapped maybe 3 times and it seems like it works perfectly".

**What was seen.**

- **A tap is two lines, and it acts.** Every tap of the second and the third watch is a `down`
  and, about a second later, an `up` with `"tap": true`; the next second the board prints the
  screen it drew and the ack of the click.

| UTC of the `up` | the tap, as the controller reports it | what the board printed after it |
|---|---|---|
| 17:41:23 | (326, 146) | `YOUR WALLETS`: `Default`, `Back` |
| 17:41:27 | (322, 130) | nothing: no line, and the screen stays as it was |
| 17:46:51 | (306, 741) | the main menu (`Back`, from the list of wallets) |
| 17:47:07 | (329, 142) | `YOUR WALLETS` (`Wallets`) |
| 17:47:11 | (326, 744) | the main menu (`Back`) |

  The tap at (322, 130) is sixteen pixels above the one that opened the list, and nothing was
  taken. The frame of the list was not taken, so where its first row begins is not in the
  evidence.
- **A slide is not a tap.** Before the first tap of the second watch the board printed 19 `move`
  lines along y = 748 (x going 223, 279, 232), one `move` to (299, 229) and an `up` with
  `"tap": false`. A `move` is printed only between a `down` and its `up`, so a touch was down
  from before the watch began, and it slid by more than the 8 pixels of `MOVE_THRESHOLD_PX`. It
  lay in the row of the last button of the menu (taps at y = 741 and y = 744 take that button)
  and took nothing. In the third watch, with one finger, there is no `move` at all.
- **The first round is counted, not read.** The first watch saw nothing: the owner tapped
  between the first watch and the second, when no reader was attached. The count `n` of the
  pointer events is 42 at the first line of the second watch, so 41 events came before it, and
  the session's counter `seq` went from 25 to 34 in that time: nine commands were answered that
  nothing but the owner's finger was there to ask for. Those lines were not kept, because the
  board prints to whoever is listening.
- **One command refused.** At 17:43 UTC a `{"cmd":"screen"}` of the agent reached the board with
  two stray bytes in front of it (0x05, and one that is not UTF-8, which the board prints as
  U+FFFD) and was refused (`bad command`, `ok: false`). It is one of the twelve commands of the
  run; the next one, at 17:44 UTC, went through. The board's count of receive errors stayed at
  0. Where the two bytes came from, the console line or the panel, is not known. That answer
  was read on the terminal and is not in the evidence.
- **The panel and the console agree.** The photos show the main menu before, the list of
  wallets after the first tap, and the main menu at the end; the last `!status` says
  `screen: Menu`, `seq` 39, `rx_errors` 0, `tx_errors` 0.

**What it says.**

- Touch works on the Rust firmware as it stands: the controller reports the finger, the firmware
  makes pointer events of it (a look every 20 ms), tells a tap from a slide, and a tap is the
  command of the widget it lands on. The open question of #39 is answered.
- Only a tap reaches the session: `rust/board/firmware/src/main.rs` passes a pointer event on
  when `ev.tap` is set, and a slide does nothing on any screen. That is enough for the menu,
  where every button is on the screen. What a list longer than the screen will need is not
  asked here.
- Not done of item 2: the PIN screen and a transaction screen are not photographed.

**The evidence, and what is not in it.** In `2026-12-09-touch-on-the-panel/`:

- `console-1-state-1730.log`: the state at the start (`!identity`, `!status`, the screen).
- `console-2-first-watch.log`, `console-4-second-watch.log`, `console-5-third-watch.log`: the
  three watches, as the agent's reader gave them (each line cut at 220 characters).
- `console-3-state-1736.log`, `console-6-state-1749.log`: the state at 17:36 UTC and at 17:49
  UTC.
- `menu-frame.png`: the frame of the menu as the board gave it at 17:37 UTC through `!fb`
  (480 by 800).
- `01-panel-before-960.jpg`, `04-panel-after-tap-960.jpg`, `05-panel-final-960.jpg`: the panel
  as the S20 saw it at 17:30, 17:43 and 17:48 UTC: the main menu, the list of wallets, the main
  menu. The pictures are turned by a quarter turn (the phone lies on its mount) and the panel
  is seen through its film wrap. They are downscaled to 960 by 720; the originals (4032 by 3024)
  are not in the repository (sha256 `f0b734ae…`, `7eb8911f…`, `ab2deaaf…`).

The console files are whole, apart from the cut named above. The wallet on the panel is the test
wallet: nothing on these screens is a secret. The ID of the chip is in the first file, as the
board prints it.
