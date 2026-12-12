# A clock a line steps on the loopback: the frames of an animated code (2026-12-12)

What #299 alone carried — a clock a line steps, the bounds of a scan, the acknowledgement of
a frame — rebuilt on the camera host of #296 (pull request #306, branch `device/stepped-clock`).
The figures and the frames here are what the loopback of `main` gave once that was carried:
the frames are from the loopback itself, through its console and its frame buffer, with no
file of the branch in the build.

## What was run

A loopback built for the host from this branch (`cargo build --locked --target
x86_64-unknown-linux-gnu -p specte-device --example loopback`, in `rust/board`), started with
`--clock=step`: its clock stands still until a `tick` line steps it. `rust/board/tools/
test_stepped_clock.py` drives it through its console alone and reads the panel with `!fb`:

```
SPECTE_LOOPBACK=<the example built for the host> \
SPECTE_STEPPED_OUT=docs/research/experiments/2026-12-12-stepped-clock/loopback \
    .venv/bin/python rust/board/tools/test_stepped_clock.py \
    AClockALineSteps.test_the_frame_of_an_animated_code_is_read_on_demand
```

The PSBT is `rust/board/tools/fixtures/seven-payment.psbt.base64`, made by
`rust/board/device/tests/qr_io.rs` (`SPECTE_FIXTURES=<repo>/rust/board/tools/fixtures cargo
host-test --test qr_io`): one input and seventeen outputs, for the test mnemonic of the
stories, with a made-up outpoint. It is long enough that its signature is a code in parts.

## What was measured (`loopback/result.json`)

- `!identity` says `"clock": "step"`, `"crypto": "specte-wallet"` (the real wallet),
  `"renderer": "embedded-graphics"`.
- The test mnemonic was recovered over the console; the PSBT came in as a code of Text in
  **8 parts** on the `qr` line, each part said with `part` and `of`; Confirm signed it with
  the real wallet and the signed transaction is the code on the panel.
- The code of the signed transaction has **4 parts**, and **4 frames** that differ.
- Read twice without a tick, the panel is the same bytes (`panel-00.png`, `panel-01.png`).
- Each `tick` of 500 ms showed the next part, as its acknowledgement said (`part` 2, 3, 4,
  then 1 again) and as the code on the panel said: `zbarimg` read `p1of4` … `p4of4` on the
  frames.
- After the last part the first is back, pixel for pixel (`panel-05.png` = `panel-00.png`).
- The parts read from the panel are the signed transaction: decoded, they start with the
  magic of a PSBT; SHA-256 of the bytes `13c8061597bc6f522b0e31d13a5cdc28185c5d244d07ae506b6467d3fe8722be`.

| file | the panel after | the part it shows |
| --- | --- | --- |
| `loopback/panel-00.png` | the code came up | 1 |
| `loopback/panel-01.png` | read again, no tick | 1 (the same bytes) |
| `loopback/panel-02.png` | one tick | 2 |
| `loopback/panel-03.png` | two ticks | 3 |
| `loopback/panel-04.png` | three ticks | 4 |
| `loopback/panel-05.png` | four ticks | 1 (the same bytes as the first) |

`loopback/console.log` is the whole exchange: every line sent and every line the device
answered, among them the marks of the scan screen as the parts came in.

The second test of the file starts a loopback without the flag: `!identity` says
`"clock": "wall"` and `tick` is refused (`the clock of this board is not one a line steps`),
with the sequence where it was.

## Where the rest is verified

- The bounds of a scan, on both sides of each bound: `rust/model/tests/qr_scan.rs`.
- The `qr`/`scan` and `tick` lines as the console of the device answers them:
  `rust/board/device/src/session.rs` (tests) and `rust/sim/src/main.rs` (tests).
- The journey by the camera with the real wallet, the three forms, the frames of the answer
  read one at a time by stepping the clock: `rust/crypto/tests/qr_scan_sign.rs`;
  with the session and the renderer: `rust/board/device/tests/qr_io.rs`.

## Credit, and what this does not show

The design of the stepped clock, of the bounds and of the acknowledgement is #299's, and so
is the way these frames were captured (its evidence is in
`docs/research/experiments/2026-12-12-qr-virtual-scanner/` on its branch, with the three
forms on the loopback it built: 8 → 4 frames in Text, 9 → 6 in Legacy BC-UR, 7 → 4 in
Crypto-psbt). Here the frames on the loopback are in Text alone; the other two forms were run
at the model only.

Not shown here: a board (the firmware keeps the default of `Board::step_clock`: no line
steps its clock), a camera, and a transaction that could be spent: the PSBT is a fixture.
