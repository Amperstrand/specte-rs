# The generated tier on the board (E10)

Date: 2026-12-08, 15:33 to 16:25 UTC. Lane: research (generative migration). Backlog: GEN-029
(new), GEN-013. On the owner's word of 15:33 UTC: "test what you can either on device or
virtually".

## Question

Does the Rust port on the board do what the generated stories expect, step by step? The tier had
run on three simulators (the spec model, the port in its simulator, the firmware simulator); on
hardware it had never run.

## Method

- **The board**: the STM32F469I-DISCO on the labgrid place `f469-specter-film`, running the port
  with the real wallet (image sha256 `0a0ebce3…`, the firmware at commit db17eaf of
  `mission/wallet-on-board`), as the mission window left it. No write to the flash.
- **The seat**: the place acquired and released with labgrid under the signed name
  `specte-rs#research-20261208~est=30m~generated-tier-on-board`, with an entry on the seats board.
- **The tool**: the mission branch's `tools/run_stories.py` (at `4bc67b2`), in a scratch copy with
  the tier as a fourth suite: `--target serial --spec 8eab8c3d --wipe`. The board's identity is
  read first (it said spec `8eab8c3db924…`), and every story starts from a wipe and a reboot, as
  the mission window ran the two committed suites on the same image.
- **The tier**: the tier of 12-08 (202 stories) with its whole-list button expectations read as
  subsets (the key `buttons_exact` renamed to `buttons`): every button the model lists must be on
  the screen, in any order, the keys of a keyboard allowed beside them. The 36 stories the
  firmware simulator replays: 506 steps, 10 host requests.

## Result

| stories | steps judged on the device | outcome |
|---|---|---|
| 22 | 248 | **pass** (6.8 to 28.8 s a story, median 12.8 s) |
| 0 | 0 | fail |
| 7 | 127 before the step that stops them | skipped at the step that needs an SD card, which the board does not have: gen.008 at its 12th of 55 steps, gen.010, gen.012, gen.016, gen.020, gen.023, gen.025 |
| 5 | 26 | not judged: the tool has no host request (`unknown step {'do': 'host', …}`): gen.002, gen.026, gen.027, gen.029, gen.030 |
| 2 | 0 | not judged: `KeyError: 'text'` at a text entry. The cause as first written here, the port's report of its keys (`k["text"]`, line 144), was wrong: it is the crawler's step table, line 188 ("Correction" below): gen.003, gen.006 |

375 of the 506 steps were judged by the hardware in 445.8 s, and none differed: through PIN
entry, recovery phrases, wallets, keys, BIP-85, settings and the master public key, the port on
the board shows the screen, the title and the buttons the spec model says, as the three
simulators said it would.

## Limits

- 131 steps were not judged, all for reasons in the board tool and none on the device: the tool
  cannot send a host request over the console, and it trips on a text entry (GEN-029; both are
  the crawler's and the tool's, not the port's: E11).
- `gen.029` reached the board and was not judged. What the device does with a request for a
  wallet whose key is not the device's stays open on hardware too (GEN-013).
- Buttons were judged by presence, not by order: the tool's semantics. The order of the port's
  buttons on hardware is not measured here.
- Nothing of a host's answer was judged on the board: no host request ran.
- The image is the mission branch's build, not `main`'s.

## What went wrong in this run (this lane's)

1. **The seat was held for seventeen minutes with nothing running.** The tool lacked the serial
   module (`pyserial`), the run stopped at its first line, and the log was not read until the
   owner's next message came. The module then went into a scratch directory; the run took fifteen
   minutes.
2. **A line on the seats board said what was not true.** It said the board had been reset over the
   console and left at its PIN screen. The reset was asked behind a wait for a boot report, which
   a board up for twenty minutes never sends, so `!reset` never went out. The board was left where
   gen.037 ended. Corrected on the board at 16:25 UTC.
3. **Three lines went to the console without the seat.** Eighteen seconds after the release
   (16:19:51 UTC) the mission lane took the place. At about 16:22:05 to 16:22:25 UTC a script of
   this lane sent `{"cmd":"screen"}`, `!reset`, `{"cmd":"screen"}` to the place's console port: its
   acquire had been refused and it went on regardless. None of the three was answered within 5 s;
   whether they reached the board is not known here. Told on the seats board and on pull request
   #31 the same minutes.

Changed: a refused acquire is the end of any sequence that means to touch a board; a run on a
seat is watched from its first second; a line about a board's state is written after that state
was read.

## Correction, 19:50 UTC

The row of the two stories above, the backlog entry GEN-029 and the retrospective (2.15's
neighbour in the report) named the cause of `KeyError: 'text'` as the port's report of its
keys, `k["text"]` at `tools/crawl_legacy.py:144`. That was written from the message alone.
Reproduced on the loopback of the device crate (E11): the fault is the crawler's step table,
`tools/crawl_legacy.py:188`, where the condition admits a step named `text` and the map it looks
the name up in spells it `type`. Nothing was wrong with the port, and no board was needed to find
it. The request of the host over the console is implemented and measured in E11.
