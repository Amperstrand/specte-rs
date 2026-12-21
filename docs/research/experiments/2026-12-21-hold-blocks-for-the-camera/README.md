# The blocks of a hold, for the camera of the bench (2026-12-21)

The lane `device/hold-line-at-the-top` (an opencode session), for #540, on `main` at `2fc7bbe2`.
The bench run it prepares is #541.

The owner's word, 2026-12-21, to the lane: *"you can consider having display patterns that are
better for us to test on with our camera. our camera quality is pretty poor and tilted, but we
will have to make do with what we have since thats how our current jig is and i dont want to
take time to improve it"*. So the camera stays, and what the panel shows for a test is made
for it. The first thing made to that rule is what a hold on Confirm shows: until #540 a bar
along the bottom of the button, which the finger holding it covers; then, for a moment, a 6 px
line at the top of the screen, which this photo would have lost next to the strip of the
network.

## What the photo says

One photo of the panel on the jig, `../2026-12-09-touch-on-the-panel/01-panel-before-960.jpg`
(960 by 720, the main menu). Measured on it, not guessed:

- **The board lies on its side, its top to the left, and is seen from aside and tilted.** The
  strip of the network is the one clean landmark (648 pixels of it stand out): 329 px long for
  the 480 px of the panel (0.69), 12.8 degrees off the vertical. The panel's 800 px take about
  650 px of the photo (0.81), read off a grid laid over it. So a block of the hold, 40 by 12 on
  the panel, is about 32 by 8 px in the photo.
- **It lifts the middle of the range and keeps the ends.** Three surfaces of the panel sampled
  in the photo, each in a place found on a grid laid over it: the background of the theme,
  (25, 36, 50), comes out (87, 86, 113); a button's face, (80, 96, 114), comes out (142, 164,
  196), and anywhere from 142 to 177 in luminance across the panel; white, 238, comes out at
  about 227 (the brightest 2% of the text). So on the panel a button is 60 levels above its
  background and white 201; in the photo 71 and 131, and white on a button 141 on the panel
  and 60 in the photo. Not lost, but next to highlights as big, in a photo where the face of a
  button already varies by 35 across the panel.
  (The first fit of this lane was made on samples taken off the grid, on points that were not
  the background: it had the dark lifted to 134 and white brought down to 218, and a camera
  that lost white on a button. The photo says otherwise.)
- **The wrap over the panel throws highlights as bright as anything on the panel.** In this
  photo they lie in the right half of the panel, not along its top edge, where the blocks are.
  That is this shot's luck, not the jig's.
- It is soft, by about two pixels. And the top right corner of the panel is at the edge of the
  frame: the jig does not promise the whole panel.

The rule that comes out of it, in `rust/board/README.md` ("What the camera of the bench reads of
the panel"): bright on the background, never a shade apart; 12 px or more on every side; and
counted in whole blocks, not placed by an edge.

## What the hold shows now

Ten blocks, 40 by 12 px with a gap of 8, across the top of the screen under the strip of the
network (`HOLD_BLOCKS`, `HOLD_BLOCK`, `HOLD_LINE` in `rust/board/render/src/draw.rs`). A block
lights in the colour of the button's text when the hold has passed its tenth (`hold_lit`); a
block that is not lit is not drawn. Nothing on the panel is as bright or as large that a photo
could mistake for one.

## The check

`bench_camera.py` takes the four frames the screen test writes
(`a_hold_on_confirm_is_looked_at_and_its_blocks_lie_on_the_background_of_every_screen`, in
`rust/board/render/tests/screens.rs`: the review before the hold, at 200, 500 and 980 of 1000),
makes each to the numbers of the photo (its response, a straight piece per channel through the
three surfaces above; noise; the board on its side; the tilt; the scale; the blur; JPEG), sets
each upright by the corners of its lit panel, and counts the blocks: the mean of rows 6..16 at a
block's centre, against the middle between the empty rows under the blocks (20..26) and the
brightest centre.

```
python3 bench_camera.py <SPECTE_RENDER_OUT> .
```

`count.txt`, as it ran:

| frame | counted | at the block centres, left to right | between two lit blocks |
|---|---|---|---|
| before | 0 | 98 to 101 | 97 to 100 |
| 200 | 2 | **223, 226**, then 99 to 101 | 114 |
| 500 | 5 | **224 to 227**, then 99 to 101 | 102 to 109 |
| 980 | 10 | 221 to 226 | 109 to 114 |

A lit block is 125 levels above the background in the photo, and the gap between two lit ones
stays within 16 of it.

The sheets: `sheet-bench-camera.png` is the four frames as the camera would give them (the
blocks are the white dashes along the left edge of the panel); `sheet-rectified.png` is each set
upright.

## How far it holds

The model has four knobs. Each was turned alone, until the count missed:

| knob | counted to | missed at |
|---|---|---|
| blur | 6 px | 7 px (the blocks are 8 px tall) |
| exposure | 130 levels darker and 100 brighter | not a limit: the threshold follows the frame |
| contrast (the response's spread, about its black) | 0.22 of the photo's: a lit block is then 27 levels above the background | 0.2: that is the counter's floor, 25 levels (`LEAST_LEVELS`) |
| noise | a standard deviation of 75 levels | not tried further |

The first counter had a fixed threshold, 162, halfway of the photo: it missed at a blur of 6 px,
80 levels darker, 100 brighter and a contrast of 0.25, in frames where the blocks were still
plainly there. **The threshold taken from the frame is what a bench wants**; the fixed one is
what the photo gives, no more.

## What it does not show

- **The model is not the camera.** It is fitted to one photo. The blur is a guess. The
  highlights of the wrap are not in it. The exposure is the camera's own per shot. On a photo
  that shows the blocks, the mask that finds the lit panel (`corners`) is the first thing to
  look at: it broke up on the photo of 2026-12-09 itself, where the wrap, its shadow and the
  board's circuit board beyond the panel are. It held on the made frames, which have none of
  them.
- **`count` reads rows it trusts.** The blocks at rows 5..17 and empty rows at 20..26 are where
  they are on the screen of a transaction; a photo taken on another screen, or set upright a
  few rows off, wants them found first.
- **No board was run.** Every frame here is the renderer's, on the host. Whether the blocks are
  seen on the panel, and counted in a photo of the jig, is for a hand at the bench (#541).
- Nothing here says how the hold feels to a person; that is #541's as well.
