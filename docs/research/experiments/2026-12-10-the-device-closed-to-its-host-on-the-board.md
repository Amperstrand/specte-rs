# #147 on the board: the device is closed to its host until a PIN is set or entered (2026-12-10)

Written at 13:42Z by the coordinator session of the window of 2026-12-10. The evidence is in the directory beside
this file; the table is read from it by the coordinator's script. Sources (commits, images, times): `sources.json`.

## Question

#147 (merged 12:17Z, `main` at `3cf5861`) makes the Rust model refuse every request of the host while the device is
closed: from the start until a PIN is set or entered, from `Lock device`, from a card switch, from a wipe. Before
it, on the host and with the real wallet, the words of a host were loaded on a device that waited for its PIN, and
the request after them signed (the pull request says how it was reproduced). **Does the image with #147 do that on
the board, and does everything else still pass there?**

## The images

| which | `main` | sha256 | bytes | crc32 |
|---|---|---|---|---|
| before #147 | `7d4bf6e` (the bytes of `cd4e6de`) | `88ac4f67a33152d9db127082e85b5d4ae960980bd40ac77f9596b35383ddd53b` | 1617932 | `0xabbac94a` |
| with #147 | `3cf5861` | `c226ff1964ee6fcba87d4183283ebca709f92708ee70b8bddb443ecd1b58b90e` | 1618396 | `0x7293e48b` |
| `main` now (with #131: `getrandom`) | `59740cf`, the same bytes at `5a200cc` | `3f259435a22473221e0186b276e7f2d6fcf2a462acf7c85a20511d7f4c56ab8c` | 1619596 | `0xc283e623` |

## Result

**1. The journeys on the image with #147: 12 of 12, 54 checks, none false** (`with-147/`).
The `session` journey, on both images, already said that a device locked by `Lock device` refuses `fingerprint`
and `xpub` and shows no transaction: {"a_locked_device_refuses_fingerprint": true, "a_locked_device_refuses_xpub": true, "a_locked_device_shows_no_transaction": true}.

**2. The story suites on the image with #147: 96 pass, 0 fail, 5 skipped, of 101** (`with-147/`), the
same counts as on the image before it.

| suite | stories | passed | failed | skipped | not judged | seconds |
|---|---|---|---|---|---|---|
| `recorded` | 38 | 35 | 0 | 3 | 0 | 315 |
| `edges` | 59 | 57 | 0 | 2 | 0 | 474 |
| `wallet_types` | 4 | 4 | 0 | 0 | 0 | 40 |

The five skipped are the stories of the SD card (`crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`), as
in `2026-12-10-m2-story-suites-on-the-board.md`.

**3. The table of the host (`commands.py`) shows no change, and that is the finding.** Before #147
(`before-147/table/`) and with it (`with-147/table/`): 23 and 23 requests, 32 and 32 checks, all judged. 20 rows read the same;
the 3 that differ are `getrandom`, `sign`, `slip77 after a key made on the device`, each only in bytes that are random or new by construction
(the bytes of `getrandom`, the signature of a new transaction, the blinding key of a key made for the run). The table
asks an unlocked device only (it taps Confirm as a user would), so the state #147 closes is a state it never asks.
Nothing on the board asked for it: not the journeys, not the table.

**4. The journeys of #156 ask it: the `reset` journey sends the host's `bip39:` words to the fresh device, with no
PIN and no key, and taps nothing.**

| where | image | journeys | what the device answered | checks of `reset` |
|---|---|---|---|---|
| the host, loopback with the real wallet | `main` + the change | 12 of 12, 54 checks | `{"answer": "error: Device is locked", "screens": 0, "last_screen": null}`; checks: `the_words_of_the_host_are_refused_without_a_pin` true, `no_screen_opens_over_the_pin_pad` true; the journey passes |
| the board, run A | `main` now (`3f259435…`) | 12 of 12, 56 checks, none false | `{"answer": "error: Device is locked", "screens": 0, "last_screen": null}`; checks: `the_words_of_the_host_are_refused_without_a_pin` true, `no_screen_opens_over_the_pin_pad` true; the journey passes |
| the board, run B | before #147 (`88ac4f67…`) | 11 of 12 pass; `reset` fails its two new checks | `{"answer": null, "screens": 1, "last_screen": "Prompt"}`; checks: `the_words_of_the_host_are_refused_without_a_pin` false, `no_screen_opens_over_the_pin_pad` false; the journey FAILS |
| the board, run C | `main` now | 12 of 12, 56 checks, none false | `{"answer": "error: Device is locked", "screens": 0, "last_screen": null}`; checks: `the_words_of_the_host_are_refused_without_a_pin` true, `no_screen_opens_over_the_pin_pad` true; the journey passes |

**5. The image before #147, four times.** 3 runs of the journeys in a row on it from 11:59Z (`before-147/soak.txt`),
each twelve of twelve, after the run of 07:15Z: 4 runs, 48 journeys, none failed.

## What this says, and what it does not

- The image with #147 passes on the board what passed before it (journeys, suites, the table of an unlocked
  device): the change took nothing away that the board can see.
- The state that #147 closes is verified on the board by the journeys of #156 and by nothing else: one request
  (`bip39:` with the words of the public vector) on a device without a PIN. The states a reset cannot reach on a
  device that keeps nothing (a PIN set and not entered after a boot, a card switch) are covered by the tests of
  #147 with the real wallet on the host, not by the board.
- The five stories of the card are still not judged (#54).

## Evidence

`before-147/` (the table of 11:50Z with its pictures, the soak), `with-147/` (`board.json`, `journey.json`,
`hw_worker.log`, the table of 12:30Z with its pictures, the three logs of the suites), `journey-156/`
(`runs.txt`; `A/`, `B/`, `C/`: `board.json`, `journey.json`, `hw_worker.log`; `loopback-journey.json`), the three
`image.json`, `sources.json`. Nothing in it was edited.

## The board

It is left on the image of `main` at `3f259435…`, up, as the last journey left it. The place is free.
