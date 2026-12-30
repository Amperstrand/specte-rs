# The research page live: what a visitor meets (the overnight window of 2026-12-30)

Written 2026-12-30, between 02:00Z and 04:00Z, on the lane of the browser module (`wasm/overnight`);
the page as it stood at `main` `7fcb797` (the deploy of #612) and then at `main` `029c8e7` (the
merge of #613, deployed 02:59:58Z). The driver is `tools/wasm-emulator/verify_live.py` (this
branch); the browsers are playwright's chromium 1xx (the full chromium, `channel="chromium"`,
for its fake camera), Firefox 162.0.1, and WebKit, which the workstation could not run (below).
Every number here was printed by the driver or by a probe kept beside it, on the lane's
workstation; nothing is taken from another page. An experiment report: it says what was true at
the commits it names.

**A record, not a plan.** No hardware was taken. Every key is the public test vector (`abandon`
eleven times and `about`; fingerprint `73c5da0a`) and the first regtest address of its wallet
`Default` (`bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk`); no key of value was typed, pasted,
or sent anywhere.

## 1. What was run, and where

| what | at | by |
|---|---|---|
| the driver, whole (50 checks) | the live page, `7fcb797` | chromium, 02:27–02:30Z |
| the driver, whole | the live page, `029c8e7` | chromium, Firefox, 03:00–03:04Z and again after the last fix of the driver (section 2) |
| the driver, whole | the packed page of #613's head, `46878e1`, before the merge | chromium, Firefox |
| the whole suite in the page's own player | the live page, `029c8e7` (its HTML, byte for byte) | chromium (section 5) |
| the exploration: every screen by taps, the paste and image paths, two tabs, reloads, the console, a second profile | the packed page of `46878e1` | chromium (section 4) |

The Y4M of the webcam path: one 392 by 392 frame of the BIP-21 request
`bitcoin:bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk?index=0` (a QR of version 4, 33 modules,
a quiet zone of four), grey, 30 frames at 30 frames a second, 6.9 MB; chromium's
`--use-fake-device-for-media-stream` and `--use-file-for-fake-video-capture` show it as the camera.

## 2. What passed, and what was found

**On the live page at `7fcb797`: 44 of 49 checks passed; the five failures were one defect.**
The warning is shown on every load and again on reload, with the banner under it; the header and
the main are `inert` behind it; three Tabs cannot reach the page behind it; the device has not
booted before the button; the warning carries the three phrases the owner asked for ("not
production ready", "not safe to use other than for testing", "real funds"). After the button the
device boots to the PIN setup in 2.1 s; the page (7,807,166 bytes) took 6.1 s to the warning over
https.

**The taps of #611, after #612.** A PIN set by coordinate taps alone on the shuffled keypad, at a
person's pace (0.4 s a tap): the first entry reaches the confirm screen, the second the menu,
and the console counts `ack digits ok` eight times of eight. The same eight taps 0.12 s apart,
on a screen that had changed 0.12 s before: eight of eight. Before #612 the page dropped the
first tap of every new screen and every second tap on the keypad (five taps gave `[1, 1, 2, 2,
3]`); the first drivers had counted the `pointer` events the page logs — a press is always
*seen* — not the digits the device *took*. `verify_browser.py` asserts four taps, four digits,
since #612.

**The console protocol** (`!identity`: `board browser, wallet specte-wallet, clock wall,
entropy browser-csprng, keystore flash, storage absent`; `!status`; `!fb`; `{"cmd":"screen"}`;
a frame with no scan open refused with a reason; a click the model refuses; an unknown command
refused by name). One fact to know: `{"cmd":"tick"}` is refused on the page — `ack tick ERR — the
clock of this board is not one a line steps` — because the browser module's clock is the wall's
(`Date.now()`); the animated code of a signed transaction moves by itself, and the page's poll
draws it.

**Persistence.** On reload the warning is shown again, the PIN survives (the flash image of 96 KiB
in `localStorage`), the PIN unlocks to the menu; a card inserted from the Storage tab is a FAT
volume (55 AA at 510) kept in IndexedDB, and `!identity` says `storage image`.

**The Storage tab.** A wipe the visitor dismisses erases nothing; "take the card out" dismissed
leaves the card; a stored flash image of another size (1,000 bytes) is refused on the next load —
*the saved flash image is 1000 bytes, not the 98304 of the board: the device does not use it and
does not replace it* — and left as it is; a wrong-size flash file and a wrong-size card file are
refused, nothing replaced.

**The webcam path, end to end.** With the key loaded, "Scan QR code" on the main menu opens the
scan (the menu without a key has no such entry: it offers *Generate new key*, *Enter recovery
phrase*, *Import recovery phrase*, *Load key*, *Device settings*). The fake camera shows the
Y4M; jsQR decodes `bitcoin:bcrt1q…?index=0`; the device answers `ack qr ok`, and the wallet that
owns the address shows it: the chip reads `wallet_address · Default`. The code stays in view
after the scan is over, and the page shows it to the device again 1.2 s later: the device refuses
it (`no scan`), and since #613 the status says so. No page error on the leg. The headless shell
of playwright has no camera (`camera unavailable here (Not supported)`): the leg needs the full
chromium.

**The page's own player.** `wallets.browse_default` (27 steps) plays whole at fast in 3.8 s; a
second story on the heels of the first plays whole; "back to my device" shows the device the
visitor had.

**A phone** (chromium, 390 by 844, a touch): a tap on the keypad reaches the device (`touch
down`); no page error. **Firefox** 162.0.1: boots, recovers the vector, the fingerprint is the
documented one, no page error; load 6.7 s, boot 1.3 s.

**WebKit: not run.** The browser is installed; its host libraries are not (the launcher wants
`libicu74`, `libbacktrace.so.0`, `libjxl.so.0.8`, which the workstation's distribution names
otherwise or does not carry), and installing them is a root action the window does not take.
The driver says `skip webkit` rather than `ok`.

### 2.1 The defect of the start-over (#613, merged `029c8e7`)

The five failures at `7fcb797` were one thing: **after a start-over of the device the console
was dead for the rest of the visit.** The device made by Reset, by a wipe, by "reboot with these",
by an uploaded card image, or by the way back from a story never received `onEvent`: nothing it
said reached the console, and the chip in the header stayed on the screen before the start-over.
Measured: after a Reset from the saved flash the device showed *Enter your PIN* while the chip
said *Choose your PIN code*; the induced failure of the module (`device.emu.free()`, then a
command: `Error: null pointer passed to rust`) was logged by the first boot's device and by no
device after a Reset.

With it, three more, found by the same driver once it ran past that point:

- **Two stories in a row lost the visitor's device, and leaked.** The play handler kept the
  device on show as "my device"; after a first story, that is the story's device. The renderer's
  resident memory after six stories in a row: +30 MiB against +9 MiB with the fix (chromium,
  `SystemInfo.getProcessInfo`, the renderer processes' `VmRSS`).
- **The camera status said of a refused frame that it went.** Every 1.2 s the page showed the
  code again and said *a frame went to the device* while the device answered `ack qr ERR — no
  scan is open`.
- Small: a console error at every load (the favicon's 404), a deprecation warning at every load
  (the module initialised in the positional form), and a console line that repeated the last one
  was repeated, not counted.

**The fix** (`tools/wasm-emulator/web/app.js`, one line of `template.html`): `showMain(d, booted)`
for every start-over, so the new device's events reach the console and the chip as on the first
boot; `startOver(d)`, so a start-over during a story makes the new device the one the story
returns to (an independent read of the diff found that the first commit returned it to the device
from before the start-over, which after a wipe still held the keystore in its memory); the player
keeps the visitor's device (`mainDeviceKeep` only when no story device is on show, or it is
freed) and each finished story device is freed; `scanFromPage` reads the acknowledgement of the
frame for the camera, a pasted line and an image; a repeated line is counted on it (`×N`); `<link
rel="icon" href="data:,">`; `wasm_bindgen({ module_or_path })`.

**Verified before the merge** (the packed page at `46878e1`): the driver 50 ok, 0 failed;
`verify_browser.py` rc=0, 0 page errors; `verify_stories_browser.py 24`: 24 passed, 0 page
errors; `rust/board/tools/test_wasm_emulator.py`: 14 tests OK; build `--locked`; the seven
oracle-free steps of `hosted-oracle-free.yml` green on the pull request (3 min 51 s). The oracle
steps of the full gate were not run (no oracle on the lane's hosts), as for #606 and #612.

**On the live page after the deploy (`029c8e7`):** LIVE_RUN_AFTER.

## 3. Facts of the device, not defects

- The main menu with a key: *Wallets, Master public keys, Deterministic derivation (BIP-85),
  Scan QR code, Open SD card file, Lock device, Settings*. Without a key: the five of the
  onboarding (above).
- A code read whole from the main menu is a request of the host, as over USB: the BIP-21 request
  with `index=0` shows the address of the wallet that owns it, `Default`, its first.
- `{"cmd":"tick"}` is refused (the wall clock), section 2. The other lines of the protocol
  answer or refuse with a reason, never silently: `cancel` at the main menu (*no transition for
  "click" in state "menu.main"*), `set` (taken), `slide` where there is no page (*no page on this
  screen*), `type` and `key` where no text is read, `card` without its fields (*a card command
  wants apdu, reset or present*), a line that is not JSON (*bad command: expected ident*), an
  unknown spike command.
- The list of wallets carries the title of the main menu (*What do you want to do?*): a tool
  that tells screens apart by their title does not; by their buttons it does.
- The address screen of a wallet and the menu of the master public keys draw a button over
  another (the README of the crate says it; #596 and #608 are on them). The driver taps by the
  centre of a button's rectangle, so it does not land in the overlap; a finger can.

## 4. What a visitor does over an hour

**The paste and the image paths** (the Scan tab, the scan open from the main menu): a pasted
BIP-21 line and an image of the same code both reach the device and the wallet shows the address
(*Default*); a line pasted with no scan open is refused and, since #613, the status says *the
device took no frame: no scan*; an image with no code says *no code found in that image*. No
page error.

**Reloads in the middle of flows.** After the first PIN entry, before *Next*: the PIN setup
again, nothing saved. In the recovery, before *Done*: the PIN is asked (it was set first), and
after it the menu of a device with no key — the key of a session lives in the memory of the
module and is gone when the page starts over, as the page says. During a story: the visitor's
device, at its PIN screen. With the scan open: the PIN screen. No page error.

**Two tabs of one origin — #615.** Tab A sets a PIN and recovers the vector; tab B loads and is
asked for A's PIN (the keystore at rest is shared). In B the visitor wipes and sets another PIN,
9999. In A the visitor locks and unlocks with the old PIN: A's device saves its own image over
B's. A fresh tab: 9999 is refused (*alert · PIN error*), 1234 opens the menu. The wipe and the
new PIN of B are gone, and nothing said so. Filed as #615 with a proposed fix, for the owner's
word: it touches the keystore at rest.

**A second browser profile** sees nothing of the first: a fresh profile boots to *Choose your
PIN code*. The storage is the profile's, per origin.

**Every screen by taps from the home menu:** EXPLORER_SUMMARY

## 5. Timings

| what | value | where |
|---|---|---|
| the page | 7,807,166 bytes at `7fcb797`; 7,809,886 at `029c8e7` | over https |
| load to the warning | 6.1 s (chromium), 6.7 s (Firefox) | the live page |
| the button to the first screen | 2.1 s (chromium), 1.3 s (Firefox) | the live page |
| eight taps on the keypad | 8 of 8 at 0.4 s, 8 of 8 at 0.12 s | the live page |
| `wallets.browse_default`, 27 steps, at fast | 3.8 s in the page's own player | the live page |
| six stories in a row, the renderer's resident memory | +30 MiB before #613, +9 MiB after | the packed page, chromium |
| the device's own time for the mnemonic, by `!status` | 218 ms (`load_mnemonic`), `is_locked` 1 ms | Firefox |
| the whole suite, 170 stories, in the page's own player at fast | SUITE_170 |

In Firefox each line sent through the console by playwright took 0.6 to 2.2 s where chromium
took 0.3 s: the round trips of the automation, not the device (the line above).

## 6. What is not wired, and a question for the owner

The crate's README says it and the live test confirms it: **the Satochip smartcard slot, the USB
wire transport** (the console `{"cmd":"host"}` carrier is wired, so the stories of the USB host
pass), **and the `--scanner=<host:port>` TCP source** (the camera, a paste or a file stand in).
Nothing on the page reaches for them, and nothing breaks without them. **Question for the owner:**
are issues wanted for the three — a smartcard slot over WebUSB/WebSCard in the page, the wire
over WebUSB, the scanner over a WebSocket — or do they stay documented as not wired? The lane's
recommendation: one issue for the slot and the wire (they share WebUSB and the permissions it
asks), none for the TCP source (the webcam is the browser's shape of a camera).

## 7. What is left

- WebKit: the libraries of the host, a root action (the owner's hand).
- #615 (two tabs) waits for the owner's word.
- The driver's check of "back to my device" after two stories passes on the page before #613
  too, by accident of the stale chip; it is a real check only since #613.
- A pan of the page under a slow network and a cold cache was not taken: the 7.8 MB of the page
  are one file, and the first screen waits for all of it (the wasm is inlined as base64).

## 8. The WebKit leg in a job VM on the HP (2026-12-30, #627)

Written 2026-12-30, 10:59Z to 11:14Z, by the lane `specte-rs-lift` (ops #653), on the owner's
decision of #627: *"test and fix it autonomously on the HP — in a disposable job VM on hp-tg01
(the agent-dev profile, the session runner's door), where the libraries can be installed without a
word, and the page reached over https."* An addition to this report, dated; sections 1 to 7 say what
was true at the commits they name and are not rewritten. The driver is `tools/wasm-emulator/verify_live.py`
at `c5268fa` (the branch of #627: the option `--engine=webkit` is its change), run by
`tools/wasm-emulator/webkit_on_hp.sh`; the page is the live page, deployed from `main` `fb4871b`
(#633, 2026-12-30).

**Where it ran.** Not on a workstation: a job VM of the session host's factory
(`kali-live-headless` `tools/ci-jobvm.sh`, the `shell` mode — one VM, a copy of a checkout in, the
egress proxy of a job, the VM's layer in memory and gone with it). The VM user has no sudo there, as
in a job, so the libraries are an image's: a layer on the factory's core image, `specte-webkit`, built
by the script in a build VM (154 s, cold, once) with pip, the 56 packages of Playwright's own
`install-deps webkit` for `debian13-x64` plus its 8 fonts (read from the bundle of playwright 1.66.1,
`coreBundle.js`), and nothing else: a build VM reaches `deb.debian.org` alone, and the list the host
installed for builds has no PyPI (the first build, which pip-installed in the build VM, was refused:
`DENY pypi.org:443 not on the allowlist`). In the VM, as its user, the script installs playwright 1.66.1
from PyPI and WebKit 27.2 (`webkit-debian-13.zip`, 103.9 MiB) from `cdn.playwright.dev`, through the
run's own allowlist (the tree's default plus `github.io` and Playwright's two download hosts); the
factory's default list and its store are not touched, and the VM has no token and imports nothing.
The VM: Debian 13 (trixie), Linux 6.12.118, 4 vCPU, 3921 MiB.

**The WebKit column.** The leg of the engine as the driver writes it (`ok`/`FAIL`, verbatim):

```
ok   webkit: boots, recovers the vector, fingerprint 73c5da0a
ok   webkit: no page error
     (webkit: load 1.2 s, boot 0.9 s, recovered in 4.2 s)

2 ok, 0 failed
```

So, beside chromium and Firefox of section 2: on WebKit the page loads over https, the warning is
accepted, the device boots, the public vector is recovered by the console, the fingerprint is the
documented one, and no error reaches the console of the page. No defect was found in the leg.

**Timings.** Cold, from the script's first line to the end of the leg with the image to build: the
image 154 s (the build VM's boot, apt over the proxy, the capture, and the tool's own `image verify`),
then the warm part below; warm, the image in the store: **37 s** wall, of which the VM's wall is 32 s
(boot 6.5 s of the guest's uptime; the leg 23 s in the VM: pip 7 s, the download of WebKit 10 s, the
leg itself 4.2 s to recover). In the VM, per the driver's lines: load 1.2 s, boot 0.9 s.

**What was not done.**

- The leg of WebKit is the engine's leg alone (two checks): the warning, the boot, the recovery, the
  fingerprint, the page's errors. The fifty checks of the whole visit — the PIN by taps, the console
  protocol, persistence, the Storage tab, the player, the two tabs — ran on chromium and Firefox
  (section 2), not on WebKit: the driver's whole visit begins with chromium's launch. Giving WebKit
  the whole visit is the driver's next change, not this one.
- The webcam path is chromium's fake camera and the phone leg chromium's emulation: neither has a
  WebKit form in the driver.
- One run on the live page at `fb4871b`; not a second run for a repeat, not the packed page of a branch.
- The layer was built once; a Playwright of another version may name other packages (`playwright
  install-deps webkit --dry-run` prints its list), and the image says which version it was made for.
- Firefox was not run in the VM: the image has no Firefox libraries, and the sweep of the driver
  skips it there.
