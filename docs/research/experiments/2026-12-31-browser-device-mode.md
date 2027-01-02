# The device mode of the browser page, and its ways on a phone (2026-12-31)

Written 2026-12-31, on the lane `wasm/mobile-device-mode`, over `main` `baa7b9d` (the deploy of
#650). The owner's words of the day: improve the mobile experience of the SeedSigner and Specter
pages, with a full-screen mode that better emulates the STM32F469 — full screen, more like a
real device; identify the patterns, the best practices and the libraries with zread and the web;
work unattended; review, merge, deploy to GitHub Pages. An experiment report: it says what was
true at the commits it names. Every number here was printed by a probe or a driver on the lane's
workstation (playwright's chromium headless shell, 390 by 844 at 3 device pixels a pixel unless
named); nothing is taken from another page.

**A record, not a plan.** No hardware was taken; no key of value was typed, pasted or sent
anywhere. The page is the research page, and its warning is on every load of every mode.

## 1. What the research found

Sought with the web and with zread (the repositories it had indexed: `copy/v86`,
`ruffle-rs/ruffle`, `SeedSigner/seedsigner`; the private simulators of this account and
`mdn/content` were not indexed, and the reads of the latter were lost before they answered).

| source | what it says | what became of it |
|---|---|---|
| MDN, *ScreenOrientation.lock()*; caniuse "full screen"; a PlayCanvas thread; an iOS game-UI gist | the orientation lock is granted only in a fullscreen document, only by Chrome and Firefox on Android; iOS has no lock and ignores the manifest's `orientation`; iPhone Safari has no Fullscreen API for anything but video (iPadOS has it) | asked for after the fullscreen request, in a `try` — a refusal leaves the mode in the viewport; the style shows one line on a phone held sideways ("the device stands upright"); for an iPhone the page is installable as an app, which is its one full screen |
| MDN, *Web application manifest*; web.dev, *Web app manifest*; Chrome, *Revisiting Chrome's installability criteria*; a 2025 note on the criteria; StackOverflow, *Inline the Web App Manifest?* | a manifest makes a page installable; Chromium's criteria are a name, icons of 192 and 512, a `start_url` — and no service worker since the criteria were revised; a manifest can be a data URL, though relative members then have no base | a real `manifest.webmanifest` written beside the page by the packer (the deploy uploads the directory), `display: standalone`, `orientation: portrait`, `start_url: ./`; no service worker: nothing offline is asked for or claimed |
| MDN, *Screen Wake Lock API*; whatpwacando.today | the lock is released when the page is hidden and must be asked for again | held while the device mode is up, asked again on `visibilitychange` |
| MDN, *touch-action*; notes on the double-tap zoom | `touch-action: none` on a surface that takes gestures, `manipulation` on buttons: no double-tap zoom, no click delay | the panel already had `none`; the buttons get `manipulation`, the stage of the device mode `none` |
| `copy/v86` (zread) | the screen adapter separates the device from the DOM: a screen container with a canvas, touch that simulates the mouse, a scale the adapter applies | the page already had the seam (`PanelView`: a surface, a blit); the device mode adds only a frame around the canvas and sizes it in JS, as v86 sizes its container |
| `ruffle-rs/ruffle` (zread) | letterboxing is a preference (`off`, `fullscreen`, `on`) the player keeps | the device mode is a preference the page keeps in its settings, and it is its own fullscreen |
| `SeedSigner/seedsigner` (zread, *Hardware Assembly Guide*, *Button Input Handling*) | the device is a Raspberry Pi Zero under a Waveshare 240×240 LCD HAT with an ST7789 panel, a five-way joystick and three tactile buttons: KEY1 (a soft button, "typically Back"), KEY2 (select), KEY3 ("typically OK", the checkmark); a press reads LOW on its GPIO pin | the SeedSigner frame: the joystick at the left and the three keys in a column at the right under the screen, the same arrangement the HAT has beside its screen; the keys keep the page's names |

**No library was adopted.** A device skin, a fullscreen helper and a wake-lock helper each exist
on npm, and each would be a dependency for what the platform gives: the Fullscreen API, the
Screen Orientation API, the Screen Wake Lock API, `navigator.vibrate`, the manifest and CSS. The
page's one runtime dependency stays jsQR. Nothing was added to `package.json` or its lock.

## 2. What was built

- **The device mode** (`⤢ Device` in the header): the device alone on the screen. The Specter-DIY
  panel in its glass — a bezel with a sheen and a printed label — on the strip of an
  STM32F469I-DISCO board, with the RESET button (the page's Reset: the device starts over, its
  storage stays) and the power light; the SeedSigner panel in an orange case with the joystick
  and KEY1–KEY3 under it. The frame of each is a box `fitDevice` sizes to the stage at the
  ratio of `FRAMES` (532×956 and 268×408, the pixels of the panel and its frame), and the panel,
  the strip and the controls are placed in it by percentages of its box. The header steps
  aside; the banner is the strip over the device: the warning stays on it, with **full screen**
  (where the browser has the API and the page is not in it), **tools** (the drawer, as a sheet)
  and **back**. The mode is kept in the settings: the page comes up in it. Entered by the button,
  the browser's fullscreen is asked for and the orientation lock after it; the browser's own way
  out of its fullscreen, Esc, and the strip's button leave the mode; the Screen Wake Lock is
  held while it is up.
- **The page as an app**: `pack_emulator.py` writes `manifest.webmanifest` and its icons beside
  the page (192 and 512 pixels, a 512 that bleeds to its edges for a launcher that masks its
  icons, and an iPhone's 180), each a PNG the packer draws from the geometry of the favicon in
  pure Python (zlib and struct; about 1.5 s for the whole pack on the lane's workstation, most
  of it the base64 of the module and the stories — 3 s measured once under a gate's load). `pages.yml` checks the manifest before the deploy (`--check` re-draws and
  compares). A browser's `beforeinstallprompt` shows an **Install** button; the Help says how
  the others install a page.
- **The page on a phone**: the SeedSigner joystick stands under its panel (it stood beside it,
  squeezing it); the header and the banner take less of the screen (the subtitle, the long
  buttons and the fine print of the banner give way under 720 pixels: the bold sentence stays,
  the modal of every load says the rest); the warning scrolls to its button where the screen is
  short; the safe areas are kept (`viewport-fit=cover`, `env(safe-area-inset-*)`); the drawer is
  a sheet with a handle a finger drags down; a finger presses a button of the device on the
  touch-down and a press vibrates where the device has an actuator; the panel takes no callout
  and no context menu.

## 3. What was measured

**The page on a phone, before (`main` `baa7b9d`) and after (this lane).** The same module, the
two pages; chromium's headless shell, `is_mobile`, touch.

| | 390 by 844, Specter-DIY | 390 by 844, SeedSigner | 320 by 568 |
|---|---|---|---|
| the panel, before | 326.5 by 544 at x 31.7 | 377.5 wide **at x −86.8**: a fifth of it off the screen, the joystick at the right edge | 250.5 wide at x −58.3 (SeedSigner); 150.3 by 250.5 (Specter) |
| the panel, after | 377.5 by 629 at x 6.2 | 377.5 square at x 6.2, the joystick under it | 127.9 square (SeedSigner), 211 by 351.7 (Specter) |
| the banner, the header, before | 105.9 and 181.3 tall | the same | 124.1 and 181.3 |
| the banner, the header, after | 51.4 and 119.7 | the same | 51.4 and 119.7 (152.9 under Specter-DIY: its one more button) |
| the warning's button, before | at y 726, in the screen | the same | **at y 674.8, outside the 568 screen: not clickable — the page could not be acknowledged** |
| the warning's button, after | at y 778 | the same | at y 367.5, in the screen: the box scrolls |

**The device mode** (the probe of the lane, seven contexts; and the legs of
`verify_browser.py` and `verify_live.py` on the same headless shell):

| context | the frame | the panel in it | what was driven |
|---|---|---|---|
| 390 by 844, Specter-DIY | 377 by 678 at (6.5, 99.9) | 340.1 by 567.4 | the strip (33.8 tall, one line), the tools as a sheet and closed, a touch on the keypad (`ack digits ok`), RESET (the PIN screen again), a reload in the mode, back to the page with the panel where it stood |
| 390 by 844, SeedSigner | 377 by 574 | 337.6 square | the joystick under the screen, its buttons 56 by 53.5 (the keys in a column at x 296.4, y 540.2, 600.6, 661.1), a touch on DOWN (`focus=2`), a touch on Settings (`SettingsMenuView`) |
| 320 by 568, SeedSigner | 308 by 468 | 275.8 square | the same two touches |
| 360 by 740, Specter-DIY | 348 by 625 | 314 by 523 | the strip at 57.9: two lines at this width |
| 1280 by 800 | Specter-DIY 403 by 725; SeedSigner 476 by 725 | 363.6 by 606.7; 426.3 square | the panel where it stood before the mode, under either frontend |
| 844 by 390 (sideways) | 183 by 329 | 165.1 by 275.3 | the device upright in the middle, the one line over it |

The headless shell granted the fullscreen (`document.fullscreenElement` set; the strip's
**full screen** button hidden while in it) and reported the manifest parsed with no error and no
installability error (`Page.getAppManifest`, `Page.getInstallabilityErrors`, over http).

**The runs.** `verify_browser.py` on the packed page served over http: the path, a story, the
SeedSigner leg and the device mode legs, 0 page error. `verify_live.py` on the packed page over
http: 66 ok, 0 failed (56 before this lane; the ten new: eight of the device mode on a phone,
two of the manifest and its icons served). `rust/board/tools/test_wasm_emulator.py`: 27 tests OK
(one skipped, as before, where no module built without the feature is named).

**Found by the independent read of the first head, and put right in the second.** The reader
that wrote none of the code found no MAJOR and three MINOR: on a narrow page the sheet was a
sheet only after the warning and the boot (the class is set by the first script of the page
now, and measured present at the click of the warning's button); the stage of the ordinary page
kept no safe area while the two new metas handed it the whole screen (the base rule of the
stage carries the insets now); a request of the wake lock in flight was not owned by the hold
that asked for it (every ask carries the number of its hold, and a sentinel that arrives for a
hold that is over is released). Nits put right with them: a press that ends off a button no
longer swallows the next click (a click is the press's by its time, 700 ms); a throw of
`requestFullscreen` is caught as its rejection is; the board's light goes out when the device
stops answering (`guard`, the poll, the scan); the header's button carries `aria-pressed` from
the page; the RESET button, its label and the light follow the scale of the frame (in `em`, the
frame's font set by `fitDevice`: 39.7 at 390 by 844, 19.3 inside the 35.8 strip of a phone held
sideways, where a fixed 44 outgrew it); the maskable icon is its own file, bleeding to its
edges; the packer needs Python 3.9 as it says (the future import); `verify_live.py` drops only
the browser's two lines for a manifest on `file://`, not every line with the word; and the two
numbers above are measured again at the second head. The confirmation of that head (APPROVE
WITH NITS) found one MINOR and two nits, put right in the third: a touch held for 700 ms or
more on a key pressed twice (the stamp is renewed on the touch-up, and only where the finger
lifted on the button: a second's hold is one press, measured — and a touch that slides off
makes no click and takes no stamp); the HUD of a story stood in the home-indicator zone of an
iPhone (the inset is in its `bottom`); RESET was 39.7 px at 390 by 844, under the 44 held for the
keys (49.6 at 390 by 844 and 45.8 at 360 by 740 now, in the strip's room).

**Found on the way, and put right in the lane.** (1) The wide SeedSigner page sized its panel
by the backing store of the canvas — a canvas with no size of its own takes the size of its
last frame's store — so the panel stood at one size before the device mode and at another after
it (524 and 472 at 1280 by 800): the panel is now given the height of the stage there, and
stands at 605.2 before and after the mode. (2) The
warning of a small phone could not be acknowledged (the table above). (3) On a narrow page the
joystick's cells shrank the SeedSigner panel to a thumbnail beside it; it stands under the
panel now, and on the smallest phones the page is still the page: the device mode is the way to
hold the device there (275.8 of the 320 against 127.9).

## 4. What is not verified, and what is left

- **Not a phone.** Every measurement is the headless shell's. Not measured anywhere: the
  orientation lock on Android (asked in a `try`; its refusal is the designed path), the wake
  lock, the vibration, the install prompt of Chrome, and the standalone mode and the safe areas
  of an iPhone. The APIs are asked and nothing is assumed; a phone's run is the next leg
  (`verify_live.py` on a device of the lab, or the owner's).
- **The frames are the lane's drawing**, from the board's and the HAT's facts: the DISCO's
  strip is red with RESET and one light, the SeedSigner's case orange — not measured against a
  photograph, and with no logo of anyone's. The Specter-DIY has a second board of its own (the
  custom PCB with a joystick and a 1.8-inch panel, no touch): no frame for it here.
- **The size of the panel is the screen's**, not the device's: a 4-inch panel is 480 by 800
  pixels at 233 ppi, and the page scales it to the phone. A scale that drew the panel at its
  physical size (a CSS inch being what it is) would be a visitor's option, not a default.
- **The launcher's label is `specte-rs`**: a launcher cuts `short_name` to about twelve
  characters, so the label under the icon cannot carry the warning; the manifest's `name` and
  description do, and so does the first thing the app shows — the modal of every load — and the
  strip of its device mode.
- **The manifest's `start_url` is `./`**: an installed app boots the Specter-DIY page; the
  SeedSigner frontend is chosen in the header, and the device mode comes up as the page was
  left. A manifest per frontend would be two pages or a query the manifest cannot know.
