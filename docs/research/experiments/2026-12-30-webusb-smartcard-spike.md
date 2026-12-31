# The WebUSB smartcard spike: a reader lent to a VM, chromium's chooser, CCID from a page

Specte-rs #625, the owner's decision of 2026-12-30: "A research spike first, and the virtual card
before the physical one." The rig: a VM on the HP, the reader lent to it by USB/IP, the card behind
it. **A spike proves or fails to prove a chain; it builds no product.** Nothing was built in the
tree: this report, its evidence, and two lines in `docs/satochip.md`. Session of 2026-12-30,
08:58Z to 09:53Z on the HP; the worktree at `origin/main` `02d894d`, branch `wasm/webusb-spike`.

## The short of it

1. **The lending is proven.** A VM on the HP sees the reader over USB/IP, and its PC/SC stack lists
   it under the name the bench knows: `Gemalto PC Twin Reader (BCF852F0) 00 00`. The host's kernel
   never binds a class driver to the lent device, the stub cleans up by itself when a VM dies with
   the device attached, and the undo is two commands. One defect on the way: the acceptor listens on
   every address of the host while it runs (below).
2. **The reader on the HP is not the one the brief names.** The bus holds a Gemalto PC Twin
   (`08e6:3437`, serial `BCF852F0`, the reader of the bench's real-card journeys in `docs/satochip.md`)
   and an ACS ACR1252 (`072f:223b`, untouched). There is no OMNIKEY CardMan 3021 (`076b:3021`) on it.
3. **Chromium's chooser works as a human's, and is a wall for an unattended test.** Under Xvfb the
   dialog is drawn inside the browser's own window (no window of its own, no CDP domain); synthetic
   X input (xdotool) made the two clicks a human makes, and the grant then persists in the profile:
   a headless run on that profile lists the reader without a chooser.
4. **A page cannot drive a CCID reader in Chromium.** The grant is given, `open()` succeeds, and
   `claimInterface(0)` answers `SecurityError: The requested interface implements a protected class`:
   smart-card interfaces (class `0x0B`) are on WebUSB's protected list. No byte can reach the reader
   from a page. This build has no WebSCard surface either. **"Build it in the page" is closed for a
   CCID reader in Chromium**, whatever the JS.
5. **The virtual card was not reached on this host, so the physical card was asked nothing** — the
   owner's rule held. The farm's slot failed on the HP the day before (its Oracle JCDK runtime was
   never unpacked where its service looks), and an emulated reader with an identified stand-in card
   (QEMU's `usb-ccid`) enumerated and was listed by pcscd, but its card was never inserted: the
   APDU-level chain is **not green** in this spike.
6. **Recommendation for the next decision (#625): a bridge** — the tree's own relay
   (`satochip-tool serve`) behind a loopback WebSocket to pcscd — and not the page. The trade-offs
   are below, for a research page that must never look safe.

## The rig as found

What the brief assumed and what the HP had, since the difference shaped the work:

| The brief | The HP, 2026-12-30 |
|---|---|
| the CardMan 3021 lent to the VM | a **Gemalto PC Twin** `08e6:3437` at busid `1-1` (CCID, `0b/00/00`; bulk OUT `0x01`, bulk IN `0x82`, interrupt IN `0x83`; full speed). No CardMan on the bus. Held by the kernel's generic `usb` driver; no `ccid` module, no pcscd on the host image |
| the store `/var/lib/ci-jobvm/store-accel20` (golden-core, golden-javacard, golden-agent-dev) | **gone on this boot**: the HP boots a read-only Debian 13 image whose `/var` is an overlay; QEMU 10.0.13 and the factory live in a Debian build root (a chroot) on a writable partition, entered with `/toolchain/ops-ci/enter.sh` |
| the JavaCard farm's `vcard-satochip` reached "as the jcslot lane does it" | the farm's own end-to-end run of 2026-12-28 failed at the slot (below); its images survive in its directory on the HP |
| a labgrid place for the reader, if one exists | **none exists**: the bench registry names no place for it, and the canonical coordinator held only an emulator place and one access point. Nothing was acquired |
| a VM image that can do USB/IP | the golden images run Debian's cloud kernel, which the lending design itself measured without `CONFIG_USB_SUPPORT`; not re-measured here. The guest was **Kali 2026.4** (kernel `7.2.15+kali-amd64`, a full kernel with `vhci-hcd`), an image already on the host, run as a qcow2 **overlay** (the base never written): 4 vCPUs, 6 GiB, QEMU's user-mode network, one loopback `hostfwd` for ssh |

The host kernel (6.12, Debian) had the three modules needed (`usbip-host`, `usbip-core`,
`vhci-hcd`) and no `usbip` tool and no `nft` on its read-only image. The tool came from Debian's
`usbip` package (`2.0+6.12.117-1`), downloaded by URL and unpacked **privately** into the lane's
directory (`usr/sbin/usbip`, `usr/sbin/usbipd`), run inside the build root: nothing was installed
into the shared chroot or the host.

In the guest: `usbip 2.0+7.3.7`, `pcscd 2.5.5`, `libccid 1.8.4`, `chromium 156.0.8078.149`, `xvfb`,
`xdotool`, `python3-pyscard`, `python3-usb`, from Kali's repository over the user-mode network.

## Link 1 — the lending (USB/IP), proven

The shape of the lending design (the ci-jobvm note, §10; D-79): lending only by USB/IP into the
VM, pcscd and class drivers kept off the lent device, identity re-checked after the lease. On the
HP the device host and the VM host are one machine; the design's three-machine separation is not
what was measured.

**What it took** (the host side inside the build root, the guest over ssh):

```
# host
modprobe usbip-core && modprobe usbip-host                 # the stub driver; no listener appears
usbip bind -b 1-1                                          # -> bind device on busid 1-1: complete
usbipd -4 &                                                # the userspace acceptor: the ONLY listener
# guest (Kali, vhci-hcd)
usbip list -r 10.0.2.2                                     # 1-1: Gemalto (was Gemplus) : GemPC Twin SmartCard Reader (08e6:3437)
usbip attach -r 10.0.2.2 -b 1-1                            # Port 00: <Port in Use> at Full Speed(12Mbps)
kill <usbipd>                                              # the kernel stub keeps the socket: the guest keeps the device
```

Measurements, in order (UTC):

| Time | What was seen |
|---|---|
| 09:27:24 | `usbipd -4` listens on **`0.0.0.0:3240`** — every IPv4 address of the host, its LAN address included. Its man page offers `-4`/`-6`, a pid file, and libwrap (`hosts_access`) for the clients; **no bind address** |
| 09:28:21 | `attach` rc=0; the guest's `lsusb`: `Bus 001 Device 002: ID 08e6:3437 Gemalto GemPC Twin SmartCard Reader`, `If 0, Class=Chip/SmartCard, Driver=[none], 12M`; the descriptors come through whole (`lsusb -v`: `bEndpointAddress 0x01 EP 1 OUT`, `0x82 EP 2 IN`, `0x83 EP 3 IN`, `bmAttributes 3`) |
| 09:28:3x | **the acceptor killed right after the attach: no listener on 3240 any more, the connection `127.0.0.1:3240 ↔ 127.0.0.1:46336` stays (QEMU's user-mode stack is the client), `usbip_status` stays 2 (in use), and the guest still has the device.** The acceptor is needed for the attach moment only |
| 09:29:07 | pcscd up in the guest: the interface moves to `usbfs` (libccid through libusb), `Driver=usbfs` |
| 09:29:34 | PC/SC in the guest: `readers: ['Gemalto PC Twin Reader (BCF852F0) 00 00']` — the reader listed, **nothing connected, nothing asked of the card** |
| 09:29:3x | **abrupt end**: the VM killed with the device attached. The host's kernel: `usbip-host 1-1: recv a header, 0` → `stopped by a call to usb_kill_urb() because of cleaning up a virtual connection` → `reset full-speed USB device number 9 using xhci_hcd` → `device reset`. `usbip_status` back to 1 (available), the stub still bound. The VM restarted (25 s to ssh) and re-attached: rc=0 |
| 09:30:29 | **the undo**: guest `usbip detach -p 00` (`Port 0 is now detached!`), host `usbip unbind -b 1-1` (`unbind device on busid 1-1: complete`): the device is back on the generic `usb` driver, the stub's sysfs nodes are gone, `authorized=1`; the kernel resets the reader's USB device on the way out (logged). Then `modprobe -r usbip-host usbip-core` at the stop: `usbcore: deregistering device driver usbip-host` |

What holds, against the design:

- **pcscd and class drivers kept off a lent device**: proven. The host image has no pcscd at all;
  while the stub held the device, `1-1:1.0` had no driver (`readlink …/1-1:1.0/driver` empty) and
  the guest's kernel bound nothing either until pcscd's libusb took it.
- **identity after the lease**: after the unbind the reader read back `product='USB SmartCard
  Reader' serial=BCF852F0'` on the generic driver, as before. The design's quarantine step (a
  comparison the broker makes) is not built; the readings a broker would compare are these.
- **survives a VM restart**: the bind persists on the host; after a clean detach, an abrupt end, or
  a restart the stub has the device available again and the guest re-attaches (the acceptor must run
  for the attach moment). The kernel resets the *reader's USB device* at each cleanup; whether a
  seated card sees that as a power cycle was not observed — nothing was asked of it.

The two defects on the way:

1. **The acceptor's exposure.** `usbipd` has no bind address and listens on all of them; while it
   runs, anyone who can reach the host's port 3240 can attach the lent reader and talk to whatever
   card is in it. The spike kept the window to the attach moment (seconds: start, attach, kill). A
   lending that keeps the acceptor up needs one of: a firewall rule to loopback (the host image
   here has no `nft`; the build root does), a relay the broker owns (the design's own shape: the
   guest reaches the device host through the broker's socket, never directly), or a libwrap rule.
   This is a finding for the lending design, not for specte-rs.
2. **`usbcore.authorized_default=0`** (D-79) is not set on this host: every device is authorized
   (`1`). A reboot is the owner's; it was not touched.

## Link 2 — chromium's chooser

Chromium 156 (Kali's package) headed under Xvfb in the guest, `--no-sandbox` (root in a disposable
VM), a page on `http://localhost:8000` (a secure context: `isSecureContext=true`), xdotool for the
human's hands. The lent reader was attached and unclaimed (pcscd stopped).

- **Before any grant:** `navigator.usb.getDevices()` answers `[]` — "no device granted to this
  origin yet". The lent reader is invisible to the page.
- **The chooser** (`navigator.usb.requestDevice({filters:[{vendorId:0x08e6}]})` from a click): a
  native dialog *inside the browser's window* — `xdotool search --onlyvisible --name .` finds no
  window of its own — titled `http://localhost:8000 wants to connect`, listing
  **`USB SmartCard Reader`**, **Cancel** focused by default and **Connect** disabled until a device
  is picked: `2026-12-30-webusb-smartcard-spike/chooser.png`.
- **What a human does:** click the device's name, then **Connect**. xdotool did exactly that
  (`xdotool mousemove 242 151 click 1; xdotool mousemove 504 487 click 1`): XTEST input, which the
  browser cannot tell from a hand. That is an automation surface at the X server, **not** a CDP
  domain (there is none for the chooser) and not a flag. After it the page logs
  (`2026-12-30-webusb-smartcard-spike/pagelog.txt`, `granted.png`):

```
granted: 08e6:3437 "USB SmartCard Reader" serial=BCF852F0 class=0/0/0
open(): ok; configuration 1, 1 interface
error: SecurityError: Failed to execute 'claimInterface' on 'USBDevice': The requested interface implements a protected class.
```

- **The grant persists.** On a fresh load of the same profile `getDevices()` answers `08e6:3437`
  with no chooser; a **headless** run (`--headless=new --dump-dom`) on that profile lists it too.
  So an unattended test *can* see a granted reader in a profile a human granted once; it cannot
  make the grant itself, and — below — seeing is all it gets.
- **No WebSCard surface** on this build: `'webcard' in navigator` is `false` (`navigator.usb`,
  `navigator.hid`, `navigator.serial` are objects).
- **Any flag that pretends to grant is a security hole and is not a recommendation**: none was
  sought. A profile pre-granted by a human is not a bypass — the human did grant — but it is a
  artefact of a hand, and the protected-class rule below is not touched by it.

## Link 3 — the wall: a page cannot claim a smart-card interface

The probe page, on the granted device (`pagelog.txt`):

```
interface 0: class=000b subclass=0000 protocol=0000
transferOut without a claim: NotFoundError: … The specified endpoint is not part of a claimed and selected alternate interface.
claimInterface(0): SecurityError: … The requested interface implements a protected class.
reset(): ok
```

`0x0B` is the Chip/SmartCard interface class, i.e. CCID. WebUSB protects whole classes from pages
(audio, HID, mass storage, **smart card**, video, audio/video, wireless controller): the browser
hands the device over (`open()` works, descriptors are readable, even `reset()` is allowed — the
probe sent one USB reset to the reader, a bus reset, not a card command), and refuses the one call
without which no transfer exists. This is the WebUSB specification's protected-class list as
Chromium implements it, not a bug of this build; an implementation that let a page claim these
interfaces would not be conforming. Only Chromium was measured.

So the chain "the page drives the reader's bulk endpoints" ends here for every stock browser, and
the cost of the JS is moot. The two ways around it are both decisions, not engineering:

- **a reader whose interface class is not protected** (vendor-specific, `0xFF`): a reader of the
  lab's own CCID firmware could declare one. It is a deliberate step around a browser security
  boundary, and on a page that must never look safe it would look exactly like the safe thing;
  it needs the owner's word and a row in the ledger, and is not recommended here.
- **a browser with WebSCard** (the W3C Web Smart Card community group's API): none here.

## Link 4 — the virtual card first, and CCID over raw endpoints

**The farm's virtual card was not reached on this host.** Its end-to-end run of 2026-12-28
(`javacard-first-run.sh` in the farm's directory) failed in the slot: the service's `status.json`
says `card not ready: … CardConnectionException('Unable to connect with protocol: T0 or T1. Unknown
reader specified.')`, the lane's log `SCardConnect() Reader JCDK Simulator 00 00 Not Found`, and
above it `sh: 10: /run/ci-jobvm-licensed/jcdk/sim/runtime/bin/jcsl-configured: Permission denied`.
Read first-hand on the host: the licensed kit's directory is there (`jcdk-26.1`, with the Oracle
JCDK 26.1 simulator tarball and three Satochip `.cap` files) but its **`sim/` is empty** — the
runtime the service execs was never unpacked where the service looks. That is the farm's unit and a
licensed input; it was not rebuilt here. The tree's own virtual Satochip (jCardSim behind vpcd,
`docs/research/experiments/2026-12-17-virtual-satochip/`) was not run either: its inputs are built
by a script of the bench and no simulator jar is on the HP.

**An emulated reader with an identified stand-in, to prove the CCID framing with no hardware:**
QEMU's `usb-ccid` + `ccid-card-passthru` on a chardev socket, and a stand-in that answers the two
commands a host asks first with the bytes the tree's own model records (`rust/satochip/src/mock.rs`;
the ATR is the bridge's, `3B858131FE458073C8211084`): SELECT of `5361746F4368697000` → `9000`,
`GET_STATUS B0 3C 00 00 00` → `00 10 00 02 00 00 00 00 00 00 00 01 9000` (a v0.16 card, fresh).
A **stand-in, explicitly not the applet.**

- The emulated reader enumerated in the guest (`08e6:4433 Gemalto GemPC433-Swap`, bulk OUT `0x03`,
  IN `0x82`, interrupt `0x81`) and pcscd listed it: `Gemalto Gemplus USB SmartCard Reader
  433-Swap [CCID Interface] (1-0000:00:03.0-1) 00 00` — beside the lent physical reader.
- **The card was never inserted.** The installed QEMU's documentation says the chardev carries the
  vscard protocol (`VSC_Init`, `VSC_ReaderAdd`, `VSC_ATR`, `VSC_APDU`: `type u8, reader u8, length
  u32, data`); messages in that shape (big-endian and host-order lengths, 6- and 8-byte headers)
  produced no insertion: `SCardConnect` → `NoCardException('Unable to connect')` every time.
- A hand-written CCID driver over the raw endpoints (pyusb; `PC_to_RDR_IccPowerOn`) stalled on its
  first bulk OUT: `usb.core.USBError: [Errno 32] Pipe error`, and `clear_halt` → `[Errno None]
  Other error`. Whether the stall is QEMU's answer to "no card" or to the framing was not settled;
  the spike stopped there (09:50Z).

**So the APDU-level chain is not green**: not on the farm's card (its slot is broken on this host),
not on the emulated reader (its card never stood up). Per the owner's rule the physical card was
then **asked nothing**: no power-on, no ATR, no SELECT. The applet's first APDU (`00 A4 04 00 09 53
61 74 6F 43 68 69 70 00 00`, SELECT of the whole AID, `docs/satochip.md` and
`rust/satochip/src/protocol.rs`) was not sent to it.

**What a page would have needed** (for the record, since no page can claim the interface): the
CCID messages of rev 1.1 — `IccPowerOn` (`0x62`, the ATR in a `DataBlock`), `IccStatus`/`GetSlotStatus`
(`0x65`), `XfrBlock` (`0x6F`, one APDU or one TPDU), `GetParameters`/`SetParameters`, `IccPowerOff`,
`Abort` — the 10-byte header (`dwLength` little-endian, `bSeq` echoed, `bmCommandStatus` bit 7 for a
failure), the interrupt endpoint for insertion, time extensions (the host polls the slot while the
reader asks for more time), and **the level the reader declares** (`dwFeatures`): at APDU level the
reader runs T=1 itself; at TPDU level the host does (I/S/R blocks, LRC or CRC, resends, chaining),
which the tree already has in Rust (`rust/satochip/src/channel.rs`, `tests/t1.rs`). The real card's
ATR on the bench is `3BD518FF8191FE1FC38073C821100A`, T=1 with 254 bytes to a block
(`docs/satochip.md`). The ecosystem-first reading: `web-sys` binds WebUSB (`Usb`, `UsbDevice`), and
the protocol, the secure channel and T=1 are the tree's `specte-satochip`; the hand-written part
would have been the CCID framing, a protocol codec that the rule asks an issue for. It should not
be written: Chromium refuses the interface it would drive.

## The recommendation for #625: a bridge

**Build a bridge, not the page.** The tree already has the relay: `satochip-tool serve --reader …`
speaks the frames of `rust/satochip/src/unix.rs` over a Unix socket to pcscd. A bridge is the same
relay with a loopback WebSocket listener instead of the socket; the browser module keeps its
`{"cmd":"host"}` console carrier and writes no CCID, no T=1 and no crypto. On the HP the bridge runs
inside the VM with the lent reader (the PC/SC listing of link 1 is exactly what it needs).

| | in the page (WebUSB) | a bridge (loopback WebSocket → the relay → pcscd) |
|---|---|---|
| Chromium | **closed**: `claimInterface` is refused for class `0x0B` | works: WebSocket only |
| the chooser | a human per grant; persists in a profile; no CDP domain; unattended only on a pre-granted profile | none: the page never sees a USB device |
| what is written | a CCID codec + WebUSB glue (and it cannot run) | a listener on the existing relay (~100 lines Rust) and a page-side socket |
| what the user runs | nothing but the browser | **a native binary, deliberately**: a trust boundary the page must show |
| the risks a research page must say | the reader is open to the origin while granted | the bridge must bind `127.0.0.1` only, check `Origin` (any page on the origin could otherwise reach the card while it runs), answer the preflight of a public HTTPS page to a loopback address (`Access-Control-Allow-Private-Network`), and ask per connection. **The page's warning stays, and the bridge adds its own** |
| unattended tests | the grant is a hand's; the claim is refused | trivial: a bridge flag that admits one test origin |
| other browsers | none has WebSCard; the protected list is the specification's | every browser with WebSocket |

The in-page road has one shape left — a reader of the lab's own firmware declaring a
vendor-specific class — and it is a circumvention of a browser boundary that would make the page
look safe; it belongs to the owner's word, not to this recommendation. The lending stays as proven,
with the acceptor kept to the attach moment until the lending design has its loopback-only relay.

## What is not proven, and the decisions owed

- The APDU-level chain on a virtual card (the farm's slot on the HP; the stand-in's insertion).
- The physical card: its presence in the reader, its ATR, its applet — **the owner's separate word**.
- The CardMan 3021: not on the bus; nothing of it was measured.
- The golden images with USB/IP: quoted from the design note, not re-measured.

## Cleanup

At 09:52:41Z the HP was left as found: the guest `usbip detach -p 00`, the VM stopped (no QEMU of
the lane), no listener on 3240, `usbip unbind -b 1-1`, `modprobe -r usbip-host usbip-core` (no usbip
or vhci module loaded), the reader on the kernel's generic `usb` driver, authorized, no stub nodes.
The VM's overlay disk was removed (regenerable); the lane's directory keeps the scripts, the logs
and this evidence (3.6 MB), with an `INDEX.md` that says how to remove it. No place was acquired.

## Evidence

`2026-12-30-webusb-smartcard-spike/`: `chooser.png` (the dialog as the human sees it), `granted.png`
(the page after Connect), `pagelog.txt` (the page's log, both pages). The commands and outputs of
link 1 are in the tables above, from the session's own transcripts; the scripts are in the lane's
directory on the HP, not in the tree.
