# The slide of a review on the loopback and on the simulator (2026-12-12)

The third change of #144 as the tools feel it: `DIV.review-slide-not-felt-by-the-tools` of
`port/ledger.json`. The first two are in `2026-12-10-tx-review/` (#154).

## What was asked

A console command for the slide, that a story or a journey moves the window of a page on
the simulator and on the loopback, and one does: a journey reads a review longer than two
screens to its last line from the framebuffer.

## What ran

All on the host, in the worktree of the lane, with the build directory the lane was given.
Nothing ran on a board: the slide of a real finger on the real panel stays
`INV.review-read-whole`. The gate was not run (a lane never runs it).

| What | Result | Where it is said |
|---|---|---|
| `cargo test -p specte-device --lib` (host target) | 160 passed, 0 failed | this note |
| `cargo test -p specte-device --test review` (host target) | 11 passed, 0 failed, among them the new `the_slide_command_moves_the_page_as_a_finger_does_and_confirms_nothing` | this note |
| `cargo test -p specte-sim` | 25 passed, 0 failed, among them `the_slide_command_answers_as_the_device_does` and the drag on the window | this note |
| `.venv/bin/python -m unittest discover -s rust/board/tools` | 161 tests, OK (3 skipped) | this note |
| `journey.py --loopback --real --probe slide`, (B) the binary of the branch | PASS, 30 of 30 checks, 42.127 s | `journey-b.json` |
| the same journey, (A) the binary of `origin/main` (`6ae0703`) | FAIL, 9 of 14 checks, 10.14 s | `journey-a.json` |
| the same journey, (A′) the branch with the slide neutralised | FAIL, 6 of 14 checks, 9.623 s | `journey-a-mutant.json` |
| after the merge of `origin/main` at `c4a912e` (tree `f237578`): the journey again, (B) | PASS, 30 of 30 checks, 41.549 s | `journey-b-merged.json` |

The three binaries are debug builds (`dev` profile), not release ones, and none is kept (the
build directory of the lane is removed at its end). Their sha256: (A) `0ee609850703ff922fea91ceb9f8ff36c32679b51ed4ea607e2721c329ab0749`,
(B) `21cbafe2b3ac8935fee5929d04615e71529036bc3ddf9c47e802aec780970082`, (A′) `7eba6ca4d60a3f06e270584b45223b13621f642df63c62af1fdc4db642ae7694`.
The binary of the last line is `532795f741aa3ba03e8ac982ab418fe301c074c3b9a6dda599bff1b82beca287`; on that
tree the three test commands above were run again: 160, 11 and 25 passed, 0 failed. (A) and
(A′) were not run again after the merge: `origin/main` `c4a912e` changed no file of the device
crate.

## The journey

`tools/journey.py` gains the probe `slide`: the journey `slide` reads a review of 101 rows
to its last line on the loopback (25 blocks of four rows and the fee line; the last slide
moves 2 rows to the end, from 77). A private node of Bitcoin Core funds the device's coin;
a transaction pays 24 addresses of the miner, each 0.005 BTC and a satoshi more than the one
before, the change to another. The `slide` command goes 11 rows at a time (half a
screen), then to the end, then back; every screen is read from `!fb` by `tesseract`: the
rows, and the amounts from the left of their rows, with the digits and the point as the only
characters it may say.

What the 30 checks say (42.127 s, 10 screens):

- on the menu, where there is no page, `slide` is refused (`no page on this screen`) and the
  menu is still shown;
- the first screen holds 22 rows and no fee line; the last holds the fee line, and the fee
  it says is the fee Core says for the transaction (854 satoshi);
- every payment is read (25 amounts in all, the change among them), in the
  order of their amounts, wherever the change stands;
- each slide moves whole rows ([11, 11, 11, 11, 11, 11, 11, 2, None, None, -13], then refusals); consecutive screens say the same of
  the rows they share, 11 when the slide moved 11 and 20 when it moved 2 (`shared` in
  `journey.py`);
- at the end of the page the slide is refused (`the page is at that end`); a slide without
  rows too (`a slide wants rows: above zero, or below`);
- the way back (-13) reads what the screen of two slides before read, and shows its page:
  `b-05` and `b-04` are the same page pixel for pixel (compared with the picture of the run
  itself, `08-slide-06.png` and `11-slide-back.png`);
- no slide answers the host; `Cancel` after the slides answers `error: User cancelled`:
  nothing was confirmed.

The rows as `tesseract` reads them whole are in the `journey-*.json` (`screens`): the
addresses are read poorly there (they are 12 lines of a small font), the amounts are not
read from them but from the left of their rows.

## A, B, A′

The tool is the branch's `journey.py` each time; `SPECTE_LOOPBACK` names the binary.

- **(A)** the binary built from `git archive origin/main rust` at `6ae0703`: FAIL. `main`
  answers `slide` with `unknown command`, so nothing moves. The checks that fail are
  `no_page_on_the_menu_is_refused`, `more_than_two_screens`, `the_last_screen_holds_the_fee_line`, `every_payment_is_read`, `the_payments_are_read_in_their_order`, `at_an_end_the_slide_is_refused`, `a_slide_without_rows_is_refused`, `the_way_back_moves_its_rows`, `the_way_back_reads_what_was_read`.
- **(B)** the binary of the branch: PASS, 30 of 30.
- **(A′)** the branch with one line changed, `drag(x as i32, y as i32, 0, line_h)` in
  `Session::slide`: the finger of the command goes nowhere. FAIL: `more_than_two_screens`, `the_last_screen_holds_the_fee_line`, `every_payment_is_read`, `the_payments_are_read_in_their_order`, `the_way_back_moves_its_rows`, `the_way_back_reads_what_was_read`.
  The line was restored (`git checkout` of the file; `git status` clean for it).

## Pictures

| picture | bytes | sha256 | what it shows |
|---|---|---|---|
| `a-01-main-first-screen.png` | 7725 | `6d4f954adffc8e7b784f29c83293cd5aeaf700002cdd27f0b6424ae4a3b1d3e9` | (A) the binary of `origin/main`: the first screen of the review; no slide moves it |
| `b-01-first-screen.png` | 11830 | `33949d4167f5efffde75c4eba4ab7eaea392611ca69c71c3359fff43e6d26f5a` | (B) the first screen: the first payments, no fee line |
| `b-02-fourth-slide.png` | 11866 | `3e69aa056426294c1fcdd32abf4ec455a8bca45e7b21a3a0a74976165f9efa96` | (B) after four slides of 11 rows: other payments, the change among them |
| `b-03-last-screen.png` | 12092 | `0d3aee71cfdddf140c00cb0cd5cba380e71d156ec318e3c938cab83a0c0211a4` | (B) the last screen: the last payment and `Fee: 854 satoshi` |
| `b-04-the-way-back.png` | 11793 | `96ee236c5597da68ea1a37546d241c0a89840f1e6605792b226bbb56eee1eacc` | (B) after a slide of -13 from the end |
| `b-05-the-screen-the-way-back-returns-to.png` | 11793 | `96ee236c5597da68ea1a37546d241c0a89840f1e6605792b226bbb56eee1eacc` | (B) the screen of two slides before the end: the page of `b-04`, pixel for pixel |

## What was not run, and why

- The gate, and anything on a board: hardware is owner-gated.
- The journey on the simulator over its port: its `slide` command is checked against the
  device's lines (`the_slide_command_answers_as_the_device_does` in `rust/sim/src/main.rs`),
  and a drag on its window by the pointer events of the window, in the test of the renderer;
  no run spoke to the simulator over a socket.
- A story that uses `slide`: the spec and its stories are not changed here (D1).
- `cargo clippy`.
- `python3 -m unittest discover -s rust/board/tools` with the Python of the system: its
  `test_requirements` fails there for a module the system's Python lacks (`zxingcpp`); the
  numbers above are the interpreter of `.venv`.

## How to reproduce

    heavy env CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=<dir> cargo test --manifest-path rust/board/Cargo.toml \
        --target x86_64-unknown-linux-gnu -p specte-device --lib
    heavy env CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=<dir> cargo test --manifest-path rust/Cargo.toml -p specte-sim
    heavy env CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=<dir> .venv/bin/python rust/board/tools/journey.py \
        --loopback --real --probe slide --out <dir>/journey

For (A), build the example from the tree of `origin/main` in a directory of its own
(`cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback` of
`rust/board` there) and name it in `SPECTE_LOOPBACK`; for (A′), change the one line named
above, build, run, and restore it.
