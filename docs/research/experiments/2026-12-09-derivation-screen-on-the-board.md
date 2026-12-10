# The derivation screen on the board's own panel, 2026-12-09 (11:49 to 11:53:47 UTC)

The report of 2026-12-08 ended with "Not seen: the board's own panel". This is it, seen. The place
`f469-specter-film` was taken by the research lane with the seat held for 15 minutes at a time and
released twice (11:49:46 to 11:52:30, then 11:53:02 to 11:53:47 UTC: the second hold repeats the
reading because the first ended with a line of the lane's own output that was false, a check that
compared two files that were not there). The console only: nothing was written to the flash and
nothing was reset. The board ran the image of `main` that #70 had left on it (built from `1e76e9e`
with `opt-level = "s"`), at its main menu, unlocked by the journeys of the morning, its PIN `1234`.

## How

`rust/board/tools/fb.py --port 'rfc2217://ai-legion-small:<port>?ign_set_control' --out <file> <console lines>`:
the way to the screen (click "Master public keys", click "Enter custom derivation"), then the keys
(`{"cmd":"key","value":"1"}` and so on), each followed by a read of the framebuffer. The tool's
decoder agrees with the harness's (`tools/legacy_sim`); the pictures are 480 by 800.

## What the panel shows

| on the board | on the loopback (`tools/fb.py --loopback`, 2026-12-08) | bytes | sha256 of the board's file | the two files | what was done |
|---|---|---|---|---|---|
| `01-derivation-empty.png` | `loopback/derivation-empty.png` | `4082` | `0fb71a6e2ad6abc8a464e320d7d100a8e02029456d661ddb679a952e109e64a5` | the same file | the entry empty |
| `02-derivation-typed.png` | `loopback/derivation-typed.png` | `4253` | `d7e8d36ac26a223ef67d912d3442e7fe41b443c25defbd0ade161740971be1a7` | the same file | after the keys `1`, `h`, `/`, `3`, `4`: `1h/34` |
| `03-derivation-left-arrow.png` | `loopback/derivation-left-arrow.png` | `4225` | `e9f0389deb073446901bf55445c5dfc21e584a835222e9f84cb743edec174e5b` | the same file | after the left arrow: `1h/3` |

- The keypad of #41 is drawn on the board's panel: sixteen keys in four rows, `1 2 3` and the left
  arrow, `4 5 6 h`, `7 8 9 /`, `Back 0` and the clear key and OK, legible, nothing overlapping.
- The keys of #42 act on the board: `1h/34`, then the left arrow leaving `1h/3`.
- The label `m/` of the legacy's screen is not drawn, on the board as on the loopback, and the entry
  stands centred in its text area: both models give the state an empty list of labels, and the board
  draws what they say. That is #72 (GEN-032); its issue carries the comment of the day.

Not done on the board: the OK key was not pressed, so the path the port derives is not read here
(the defect of the custom derivation is the wallet stack lane's, #31's third decision); and the
screen was left with the Back key, which goes to the main menu at once.

## As found, as left

`main-menu-as-found-and-as-left.png`: the main menu ("What do you want to do?"), 6752 bytes,
sha256 `b19f36856c57fb08570af3b561a60411e9056eb1d61660dd133b0331b42666fd`. The picture taken before the lane touched the board and the picture taken after
it let go are this same file.

## Where else

`/root/bench/SEATS.md` has the two holds and the correction. The same six pictures are on ai-legion
under `/root/evidence/specte-rs/generative-migration/proposals/derivation-keypad-board/` and
`.../derivation-keypad-panel/`.
