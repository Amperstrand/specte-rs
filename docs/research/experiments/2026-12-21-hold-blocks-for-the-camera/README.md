# The blocks of a hold, for the camera of the bench (2026-12-21)

The lane `device/hold-line-at-the-top` (an opencode session), for #540, on `main` at `2fc7bbe2`.
The bench run it prepares is #541.

Reviewed the day after it landed, 2026-12-22. What the review corrected is in the text, and marked
where it is: the scale read off the photo, the limits of the model, and the claim that a frame is
set upright by the corners of its lit panel, which holds for the made frames and for no real
photo yet. `sweep.py` and `sweep.txt` came with it.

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
  strip of the network is the one clean landmark, a cyan line from (33, 151) to (105, 501): about
  355 px long for the 480 px of the panel (0.74), about 12 degrees off the vertical. The panel's
  800 px take 614 to 625 px of the photo (0.77 to 0.78), between the rims of its lit surface.
  Read first on a grid, by eye, these came out as 329 and 650 px (0.69 and 0.81); the model below
  keeps that first reading, within 7 per cent. So a block of the hold, 40 by 12 on the panel, is
  about 28 by 10 px in the model's frames, 30 by 9 by the rims of the photo.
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
the panel"): bright on the background, where white keeps about 130 levels (about 60 on a
button); 12 px or more on every side; and counted in whole blocks, not placed by an edge.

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

The model has four knobs. `sweep.py` turns each alone, until the count misses, and writes
`sweep.txt` as it ran:

```
python3 sweep.py <SPECTE_RENDER_OUT> .
```

| knob | counted to | first missed at |
|---|---|---|
| blur | 6 px (the blocks are 10 px tall) | 7 px |
| exposure | 120 levels darker and 120 brighter | 150 darker: the panel's background is black and its corners are taken on noise. 150 brighter: the lit blocks clip to within 12 levels of the background |
| contrast (the response's spread, about its black) | 0.22 of the photo's: a lit block is then 27 levels above the background | 0.2: that is the counter's floor, 25 levels (`LEAST_LEVELS`) |
| noise | a standard deviation of 150 levels | not tried further |

The exposure was first written down as "130 levels darker and 100 brighter, not a limit": it had
not been tried further than that. It is a limit, 150 levels either way.

With a fixed threshold, 162, halfway of the photo, the count misses at a blur of 6 px, 90 levels
darker, 90 brighter, and at every contrast tried (0.5 and below): in frames where the blocks
were still plainly there. **The threshold taken from the frame is what a bench wants**; the
fixed one is what the photo gives, no more.

## What it does not show

- **The model is not the camera, and a real photo is not set upright by it.** It is fitted to
  one photo. The blur is a guess. The highlights of the wrap are not in it. The exposure is the
  camera's own per shot. And `corners` fails on the one real photo there is, the photo of
  2026-12-09 (the main menu): the wrap's white glare on the circuit board passes for the panel,
  and it gives (33, 150), (772, 211), (707, 392), (105, 501), where the panel's rim runs from
  (33, 151) by its top right corner, at about (640, 6) on the top edge of the frame, to (707,
  390) and (105, 501). Found in
  the review of 2026-12-22, measured, and not put right:
  - a mask that asks for blue beyond red by 15 keeps to the panel on that photo (x from 33 to
    705), but the corners still fall inside it where the glare covers a rim: (624, 161) for the
    top right. And it costs the margin on contrast in the made frames: with the mask as it is
    the count holds to 0.22, with that one it misses from 0.35, for the photo's black is warm,
    (62, 39, 48), and the made panel loses its tint below a contrast of 0.73. The panel's colour
    wants reading from the frame, as `count` reads its threshold.
  - three rims are straight: the strip (275 of its rows within 2 px of a line), the upper side
    (170 of 462 columns; the rest is under glare) and the lower side (410 of 462). The fourth,
    the far one, bulges by about 8 px and is under glare along half its length. With those three
    the long edges of the buttons come within 1.1 px of where the renderer has them, and the
    rows are 8 to 12 px off: the far rim's doing. The corners want lines fitted to the outer
    edge of the mask, column by column, with nothing left outside; a start was made and is not
    in the tree.
- **The camera of the jig points down** (the owner's word, 2026-12-22: *"the camera is likely
  facing down now and not worth using when it is facing down like this. we will have to skip the
  camera review when the camera is pointing wrong"*). While it does, the camera's part of the
  bench run is skipped, and a photo of the jig shows nothing either way.
- **`count` reads rows it trusts.** The blocks at rows 5..17 and empty rows at 20..26 are where
  they are on the screen of a transaction; a photo taken on another screen, or set upright a
  few rows off, wants them found first.
- **No board was run.** Every frame here is the renderer's, on the host. Whether the blocks are
  seen on the panel, and how the hold feels, is for a hand at the bench (#541), by its eyes
  while the camera points as it does.
