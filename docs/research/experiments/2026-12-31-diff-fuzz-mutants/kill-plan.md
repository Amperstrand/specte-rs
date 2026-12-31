# The kill plan — every mutant of `screen_entry.rs`, the test that observes it, the expected verdict

SPECTER-DIFF-FUZZ (specte-rs#442; amperstrand-ops#761), authored on x280 (no cargo run here),
to be verified on the HP. The hypothesis list of the package "toolchain pins + mutation
coverage": the HP run of `tools/research/mutate_model.py` (or `cargo mutants`) over
`rust/model/src/screen_entry.rs` with the new unit tests must turn every `KILL` row into a kill.

## What is known and what is not

- mutate-1 (`docs/research/experiments/2026-12-31-diff-fuzz-controls/README.md`): 41 mutants
  enumerated in `screen_entry.rs`, **the first 24 judged** (`--limit 24`: the list of `enumerate`
  is in file order), 5 killed by gate stories, 2 killed with no story named, **17 alive**.
- **The record of mutate-1 (which 7 of the 24 were killed) stayed on the HP**; the tree has the
  counts only. So the 17 survivors cannot be named from the tree. This plan therefore covers
  **all 24 judged sites** — a test for a site the stories already killed costs nothing and
  makes the kill independent of the story replay — and, because they are the same three
  functions, the 16 sites after the slice.
- The sites below were derived by hand from the scanner of `tools/research/mutate_model.py`
  (`scan`, :307-412) over the file at `bf67df2`: a comparison only with whitespace on both
  sides, `&&`/`||` only behind an operand, a `!` not behind an identifier (so `if !x` is no
  site), `true`/`false` anywhere outside strings and comments. That reading finds **40** sites
  where the tool enumerated 41: one site is unaccounted for. It does not matter for the slice:
  the candidates for the 41st (`123:54`, `149:12`, `251:29`) are all sites this plan covers by
  test or names below, and each has a test. **The HP run's `enumerate` is the list of record**;
  a site it names that is not in the table is to be added to it.

Ids are `<line>:<col>:<kind>` in `screen_entry.rs`. Tests are in
`rust/model/src/tests/screen_entry_mutants.rs` (registered in `tests/mod.rs`); each test names
its mutants in a comment on its first line.

## Notation

- `typed()` is `Model::typed()` — the entry of the screen's buffer before masking.
- "refused" is `Model::act` returning `Err("no transition for …")` (`act.rs:165-173`): an action
  no row takes. It is the model's contract for an action of another screen, and what the
  doc of `key_taken` means by "otherwise the rows decide".
- A stand-in wallet with a card (`Card`, in the test file) answers `card_pin_tries()` with
  `Some((2, 3))`; the crate's own `VectorCrypto` answers `None`, which is why the boot block of
  `enter` is reached by no existing test.

## A. The 24 judged sites (the slice: 17 alive, 7 killed, identities not in the tree)

| # | mutant id | what is mutated | the behavior it changes | test | expectation | measured on the HP (2026-12-31) |
|---|---|---|---|---|---|---|
| 1 | `18:19:eq_to_ne` | `target == "$pop"` → `!=` | `$pop` is no longer a pop (the state becomes the literal `$pop`), and every named entry pops the stack | `a_pop_returns_under_the_screen_and_only_a_pop_pops` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 2 | `28:25:false_to_true` | `as_popup = false` → `true` on a pop | the screen a closed popup uncovers is still reported `popup: true` (`request_over` does not reset the flag; `leave_request` only runs from a row that walks out) | `a_closed_popup_is_no_popup` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 3 | `32:26:eq_to_ne` | `target == "$pipeline"` → `!=` | every named entry starts pipeline `""` (ends on `tx.confirm`); `$pipeline` itself is not one | `a_pipeline_entry_starts_the_pipeline_and_no_other_entry_does` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 4 | `35:26:eq_to_ne` | `target == "$self"` → `!=` | every named entry becomes `$self` (the state never changes); `$self` goes to the named (literal) state | `a_self_entry_shows_the_same_screen_again_and_a_named_entry_goes_there` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 5 | `37:26:eq_to_ne` | `target == "error"` → `!=` | every non-error entry overwrites `error_title`/`error_message` with the unexpected-error alert; an error entry leaves them stale | `an_error_entry_sets_its_title_and_message_and_no_other_entry_touches_them` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 6 | `46:41:eq_to_ne` | `title == "Unknown error"` → `!=` | "Unknown error" is shown under its own name instead of the alert `Error!`; a named error is replaced by the unexpected-error alert | `an_unknown_error_is_the_alert_of_the_unexpected` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 7 | `58:23:eq_to_ne` | `self.state == "boot"` → `!=` | the tries of the card are read on every screen but boot; at boot `pin_set`/`first_boot`/attempts stay unset, so boot takes the "no PIN" row | `the_boot_shows_the_tries_of_the_card` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 8 | `60:47:true_to_false` | `pin_set = true` → `false` | a device whose card holds a PIN boots as one without (`pin.setup.choose`, not the attempts warning) | `the_boot_shows_the_tries_of_the_card` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 9 | `61:50:true_to_false` | `first_boot = true` → `false` | the first boot skips the attempts warning and goes straight to the PIN | `the_boot_shows_the_tries_of_the_card` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 10 | `73:28:eq_to_ne` | `t.from == self.state` → `!=` | an automatic row runs from every state but its own | `an_automatic_row_runs_from_its_own_state_only` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 11 | `74:21:and_to_or` | `from == state && do == auto` → `\|\|` | every row of the screen whose `when` holds runs by itself (a click row without a click) | `entering_a_screen_without_an_automatic_row_stays_there` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 12 | `74:31:eq_to_ne` | `t.do_ == Some("auto")` → `!=` | the non-automatic rows run by themselves; the automatic ones never | `entering_a_screen_without_an_automatic_row_stays_there` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 13 | `75:25:and_to_or` | `… && t.when…unwrap_or(true)` → `\|\|` | a row's `when` no longer gates it: the first automatic row of the state runs whatever it says | `a_boot_with_a_pin_set_goes_straight_to_the_pin_screen`, `entering_a_screen_without_an_automatic_row_stays_there` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 14 | `119:30:eq_to_ne` | `t.from == state` → `!=` in `text_row_buffer` | the buffer of the `text` row is read from other states' rows; a state without one gets one | `the_text_row_names_the_buffer_of_its_own_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 15 | `119:39:and_to_or` | `from == state && do == text` → `\|\|` | the first row of the state, text or not, is read | `the_text_row_names_the_buffer_of_its_own_screen` (text rows moved last among their state's rows) | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 16 | `119:61:eq_to_ne` | `t.do_.as_deref() == Some("text")` → `!=` | a non-text row of the state is read | `the_text_row_names_the_buffer_of_its_own_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 17 | `123:40:eq_to_ne` | `s["op"] == "set_from"` → `!=` | the `set_from` operation is no longer recognised | `the_text_row_names_the_buffer_of_its_own_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 18 | `123:67:eq_to_ne` | `s["from"] == "text"` → `!=` | idem | `the_text_row_names_the_buffer_of_its_own_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 19 | `148:36:eq_to_ne` | `template == Some("derivation_input")` → `!=` | every screen but the derivation one is treated as one (`h` and `/` add `h/` and `/` on the numeric screen), and the derivation screen takes no key | `h_and_slash_belong_to_the_derivation_screen_alone`, `the_derivation_screen_takes_h_after_a_digit_and_slash_after_a_digit_or_an_h` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 20 | `149:25:and_to_or` | `!derivation && template != numeric` → `\|\|` | the guard is always true: no screen takes a key (a digit is refused) | `a_digit_key_goes_into_the_entry_of_its_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 21 | `149:37:ne_to_eq` | `template != Some("numeric_input")` → `==` | the numeric screen takes no key, and every other screen appends keys to `account_input` | `a_screen_without_a_keypad_takes_no_key`, `a_digit_key_goes_into_the_entry_of_its_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 22 | `150:20:false_to_true` | early `return false` → `true` | a key on a screen without a keypad is swallowed (`Ok`, screen unchanged) instead of refused by the rows | `a_screen_without_a_keypad_takes_no_key` | KILL | **unmeasured**: cargo-mutants mutates no literal, so this site has no mutant in its grammar; its test is green (23/23) |
| 23 | `155:22:eq_to_ne` | `key.len() == 1` → `!=` | a one-character key is no digit; a longer key that starts with a digit is | `a_digit_key_goes_into_the_entry_of_its_screen` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |
| 24 | `155:27:and_to_or` | `len == 1 && is_ascii_digit` → `\|\|` | any one-character key (`h`, `/`) is pushed as a digit | `a_digit_key_goes_into_the_entry_of_its_screen`, `the_numeric_screen_takes_neither_h_nor_slash_nor_the_clear_key` | KILL | **caught** — pins-9 (in place, the unit tests as judge); which test caught it is not on the console (outcomes.json stayed in the VM): the plan's `test` column names it |

## B. The sites after the slice (not judged by mutate-1; same functions)

| # | mutant id | what is mutated | the behavior it changes | test | expectation | measured on the HP (2026-12-31) |
|---|---|---|---|---|---|---|
| 25 | `157:23:eq_to_ne` | `key == LEFT` → `!=` | the left arrow no longer deletes; every other non-digit key does | `the_left_arrow_takes_the_last_character_and_only_the_left_arrow_does` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 26 | `159:30:and_to_or` | `derivation && key == "h"` → `\|\|` | `h` adds `h/` on the numeric screen too | `the_numeric_screen_takes_neither_h_nor_slash_nor_the_clear_key` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 27 | `159:37:eq_to_ne` | `key == "h"` → `!=` | on the derivation screen `/` and the clear key act as `h`; `h` is refused | `the_derivation_screen_takes_h_after_a_digit_and_slash_after_a_digit_or_an_h` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 28 | `163:30:and_to_or` | `derivation && key == "/"` → `\|\|` | `/` adds a slash on the numeric screen | `the_numeric_screen_takes_neither_h_nor_slash_nor_the_clear_key` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 29 | `163:37:eq_to_ne` | `key == "/"` → `!=` | `/` is refused on the derivation screen; other keys add a slash | `the_derivation_screen_takes_h_after_a_digit_and_slash_after_a_digit_or_an_h` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 30 | `164:56:or_to_and` | `is_ascii_digit() \|\| c == 'h'` → `&&` | a slash after an `h` adds nothing | `a_slash_goes_after_an_h_and_after_nothing_else` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 31 | `164:61:eq_to_ne` | `c == 'h'` → `!=` | a slash goes after any character but an `h` | `a_slash_goes_after_an_h_and_after_nothing_else` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 32 | `167:30:and_to_or` | `derivation && key == CLOSE` → `\|\|` | the clear key empties the numeric entry | `the_numeric_screen_takes_neither_h_nor_slash_nor_the_clear_key` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 33 | `167:37:eq_to_ne` | `key == CLOSE` → `!=` | the clear key no longer empties the derivation entry; any other unknown key does | `the_clear_key_empties_the_derivation_entry_and_no_other_key_does` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 34 | `170:20:false_to_true` | final `return false` → `true` | a key that is not on the screen is swallowed (`Ok`) instead of refused | `the_clear_key_empties_the_derivation_entry_and_no_other_key_does` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 35 | `173:9:true_to_false` | `true` → `false` after a taken key | the rows run after the entry changed: a taken digit is refused (or a `key` row acts on it) | `a_taken_key_returns_ok_and_leaves_the_screen` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 36 | `190:46:and_to_or` | `keypad_shuffled && !keys.is_empty()` → `\|\|` | the numeric and derivation pads are shuffled from the clock | `the_keys_of_an_unshuffled_keypad_are_the_theme_keys_whatever_the_clock` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 37 | `190:49:not_removed` | `!keys.is_empty()` → `keys.is_empty()` | the PIN pad is never rolled | `a_shuffled_pad_rolls_its_digits_and_keeps_the_clear_key_and_the_blank` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 38 | `194:34:not_removed` | `!keys[i].is_empty()` → `is_empty()` | only the blank cell is "a digit": the PIN digits keep the theme's order | `a_shuffled_pad_rolls_its_digits_and_keeps_the_clear_key_and_the_blank` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 39 | `194:53:and_to_or` | `is_empty() && all digits` → `\|\|` | the blank cell is rolled among the digits | `a_shuffled_pad_rolls_its_digits_and_keeps_the_clear_key_and_the_blank` | KILL | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| 40 | `227:40:true_to_false` | `unwrap_or(true)` → `false` in `start_pipeline` | a pipeline stage without a `when` never runs | `a_pipeline_runs_its_stages_whose_when_holds_and_one_without_a_when_always` | KILL with an injected pipeline. **Equivalent-candidate on `spec.json` as it stands**: its only pipeline (`tx.sign`) names a `when` on all four stages, so the mutant changes nothing a story can see | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |
| — | `251:29:or_to_and` (if the tool lists it) | `\|\|` of a closure → `&&` | does not compile | — | unviable by construction, not a mutant | **not reached**: no mutation run completed (pins-1…5); its test is green on the unmutated tree (23/23, pins-5) |

No site is argued equivalent on the spec as it stands except #40 without the injected pipeline.
Two kills rest on a refusal being the intended answer of a foreign key (#22, #34): the doc of
`key_taken` ("Whether the key was this screen's to take; otherwise the rows decide") and the
model's `act` ("no transition for …") are their warrant.

## C. What only the device can observe — directed corpus cases proposed (not added here)

`tools/differential/**` belongs to another agent; these are for the coordinator to add as
directed cases of the touch tier (`touch.py generate`), mode → event sequence → observation.

| case id | mode | events | what must be seen (port alone; the legacy side is an oracle-gap) |
|---|---|---|---|
| `directed-numeric-two-then-delete` | `numeric.account` | tap `1`; settle; tap `2`; settle; tap the left arrow | the area's `len` goes 1 → 2 → **1** (today's `delete-grows` only forbids growth; the plant `delete-adds` survived the tier, and this case plus a "a delete takes one back or does nothing" check is what catches it on the device) |
| `directed-derivation-digit-h-slash` | `derivation.input` | tap `1`; tap `h`; tap `/`; tap `2`; tap `h` | `len` 1 → **3** (`h/`) → 3 (nothing) → 4 → **6** (`h/` again): the `h` rule of `key_taken` on the real panel |
| `directed-pin-clear-keeps-screen` | `pin.enter` | tap a digit; tap another; tap the clear key | masked `len` 1 → 2 → **0**, the screen stays `pin.enter`, the pad order unchanged |
| `directed-pin-masked-pair` | `pin.enter` | (a) tap `1` four times; (b) tap `9` four times | the masked area's print is identical in (a) and (b) and contains no digit — the cross-case property that let the plant `pin-drawn-unmasked` survive (why it did not fire is open on the device side; at the model level `the_mask_shows_one_dot_per_digit_and_nothing_of_the_digits` kills it) |

## D. How the HP verifies this plan

1. `cargo test -p specte-model --offline --locked --lib tests::screen_entry_mutants` — every
   test passes on the unmutated tree (a test that fails here is a wrong test, not a kill).
2. Re-run the mutation slice with the unit tests in the judge: `mutate_model.py others` (every
   other test of the crate per mutant) or `cargo mutants --offline --locked -p specte-model --
   rust/model/src/screen_entry.rs` (`rust/.cargo/mutants.toml` scopes it). Every row `KILL`
   above must be `failed`; a row that is `alive` is a wrong hypothesis and is written up as
   such — never a criterion relaxed.

## E. What the HP measured (2026-12-31, rounds pins-1…5; consoles beside `2026-12-31-diff-fuzz-pins/`)

- **The 23 tests pass on the unmutated tree**: `23 passed; 0 failed` (pins-4, pins-5). Two were
  wrong as first written and were corrected with their reason — no expectation was loosened:
  `a_screen_without_a_keypad_takes_no_key` asserted that `account_input` is *absent* on the main
  menu (it exists, empty): it now asserts the entry is *unchanged*, which is what "nothing is
  written" means, and kills #21/#22 the same way. `the_numeric_screen_takes_neither_h_nor_slash_
  nor_the_clear_key` took the close key for the numeric pad's OK: the pad's last glyph is the OK
  (LVGL SYMBOL.OK, read from the theme now) and the close key is *refused* on the numeric
  screen — the test now refuses it, which kills #32 directly (the mutant empties the entry and
  answers `Ok`).
- **The proptests pass**: 256 cases in the crate (5.3 s), 128 through the public API (2.3 s).
- **No mutant was run to a verdict.** cargo-mutants did not reach its totals in five rounds: its
  copy of the tree cannot build `specte-model` (the crate's integration tests include files of
  `docs/`, outside the workspace's directory, so `--in-place` is needed); `--offline`/`--locked`
  are not its flags (the config carries them, once); `--in-place` takes no `--jobs`; `--lib` for
  the test run is a config key only; and the last round lost the command to an edit of mine
  (`MI: unbound variable`). The measured column says so for every site: **nothing here is a kill
  yet**. The job that runs it is `tools/differential/jobs/pins.sh` (repaired after pins-5; its
  next run is the first measurement of this table).

## F. Measured at last — pins-9 (2026-12-31 18:40–18:53Z, v2 image, 0 egress; console and receipt beside `2026-12-31-diff-fuzz-pins/`)

`cargo mutants --list --test-package specte-model --examine-re 'screen_entry\.rs:(119|123|148|149|155):'`
listed **16** mutants: the 12 of cargo-mutants' grammar on the lines of rows #14–#24, and 4 off-file
(struct-field deletions in `VectorCrypto::review`, `crypto.rs:973–975`, and in
`RecordedSmartcard::from_transcript`, `smartcard.rs:376`) that the regex also matched — an
unexplained behaviour of `--examine-re`, recorded as seen. Run in place (`--in-place`, which takes
no `--jobs`), the unit tests as the judge (`--lib`): **16 tested in 3 min: 13 caught, 3 missed.**

| what | verdict |
|---|---|
| the 12 mutants on the plan's lines 119, 123, 148, 149, 155 (rows #14–#21, #23, #24, and the `!` of line 149 that the custom tool does not list) | **11 caught, 0 missed** |
| `screen_entry.rs:123:53: replace && with \|\|` in `text_row_buffer` — the `&&` behind a string, which the custom tool's scanner skips | **missed**: equivalent on `spec.json` as it stands (each text row's `set` holds the one `set_from` the closure looks for); a kill would inject a text row whose `set` holds another `set_from` first — a test to write |
| `crypto.rs:974:13` (field `signed` of `Review`), `smartcard.rs:376:13` (field `applet`) | **missed** — outside this plan: struct expressions whose deleted field no unit test observes (a finding for the model's coverage, not for `screen_entry.rs`) |
| `crypto.rs:973:13`, `crypto.rs:975:13` | caught |
| rows #1–#13 (`enter`), #22 (a literal: no mutant in this grammar), #25–#40 | **not measured** |

Which test caught which mutant is **not measured by name**: cargo-mutants 27.1.0 prints only
`MISSED` mutants to the console, and `outcomes.json` stayed in the guest (the job's next version
must copy it into the receipt). The `test` column of the table names the test written for each
row; all 23 pass on the unmutated tree (pins-9: `23 passed`).

What the HP taught about the tool (27.1.0), all on the console of pins-7…9: no `list` subcommand
(`--list`); `--file` filters nothing (2566 mutants for one file); `--offline`/`--locked` are not
flags (the config carries them); `--in-place` takes no `--jobs` but with 16 mutants takes 3
minutes where the unsliced 2566 did not fit an hour (pins-6); a copy's baseline builds every test
target unless `--lib` is among the *cargo* args — and then it must not also be among the test
args ("cannot be used multiple times").

## G. The other rows measured — pins-10 and pins-11 (2026-12-31 20:09–20:21Z, v2 image, 0 egress; consoles and receipts beside `2026-12-31-diff-fuzz-pins/`)

Two slices by the same regex on the plan's remaining lines, run in place (`--in-place`), the unit tests as the judge (`--lib`), `PINS_ONLY=mutants` (nothing else of the job ran: 242 s and 301 s):

| slice | listed | tested | caught | missed |
|---|---|---|---|---|
| `enter` — rows #1–#13, lines 18, 28, 32, 35, 37, 46, 58, 60, 61, 73, 74, 75 (`pins-slice-enter.sh`) | 14 | 14 in 2 min | **12** | 2 |
| `key_taken`'s tail, the pad and `start_pipeline` — rows #25–#40, lines 157, 159, 163, 164, 167, 170, 173, 190, 194, 227 (`pins-slice-keys.sh`) | 17 | 17 in 3 min | **14** | 3 |

| what | verdict |
|---|---|
| the 10 mutants cargo-mutants' grammar has on `enter`'s lines — rows #1, #3–#7, #10–#13 (`18:19`, `32:26`, `35:26`, `37:26`, `46:45`, `58:23`, `73:28`, `74:25`, `74:34`, `75:25`) | **10 caught, 0 missed** |
| rows #2, #8, #9 (`false_to_true` / `true_to_false` of a literal at `28:25`, `60:47`, `61:50`) | **unmeasurable in this grammar** — a literal boolean is not replaced (as row #22 in §F) |
| 12 of the 13 mutants on the plan's later lines — rows #25–#33 and #37–#39 (`157:23`, `159:30`, `159:37`, `163:30`, `163:37`, `164:56`, `164:61`, `167:30`, `167:37`, `190:49`, `194:30`, `194:50`) | **caught** |
| **`screen_entry.rs:190:46: replace && with ||` in `Model::show_screen` — row #36** (`keypad_shuffled && !keys.is_empty()` → `\|\|`: the numeric and derivation pads are shuffled from the clock) | **MISSED — alive.** The plan's row says KILL by `the_keys_of_an_unshuffled_keypad_are_the_theme_keys_whatever_the_clock`; that test does not see it. Either the test is strengthened (an unshuffled screen with keys, read after a clock event, must show the theme's order — whatever the predicate's second half) or the row is equivalent on `spec.json` as it stands; that is for the package's next round |
| rows #34, #35 (`170:20` `false_to_true`, `173:9` `true_to_false`) and row #40 (`227:40` `unwrap_or(true)`) | **unmeasurable in this grammar** — a literal boolean |
| off-file, listed by the regex in both slices again: `crypto.rs:973`, `975`; `crypto.rs:974` (`Review.signed`), `smartcard.rs:376` (`RecordedSmartcard.applet`) | `973`, `975` caught; **`974` and `376` missed** — outside this plan (§F); `PINS_FILE='**/screen_entry.rs'` did not bind them out: `--file` took no effect under `--test-package` |

The receipt still names the missed mutants only (every `MISSED` line is on the console; the caught
are counted by the summary line, `N mutants tested in Mm: X missed, Y caught`): no `outcomes.json`
was read. The job now prints what the output directory holds and how `outcomes.json` begins
(`44e9b47`); the next run says why. Which test caught which mutant is **still not measured by name**.

**The plan as a whole, now** (counted again from the three consoles; the first version of this
paragraph said 35 rows and 5 literals — wrong): of its 40 rows, **33 are mutated by this grammar,
in 34 mutants: 33 caught, 1 missed (row #36)** — §F's 11 (rows #14–#21, #23, #24), `enter`'s 10,
the later rows' 12 of 13. The 7 others — #2, #8, #9, #22, #34, #35, #40 — are a literal boolean
or `unwrap_or(true)`, which no mutant of this grammar replaces. One mutant off the plan's rows
(`123:53`, §F) is equivalent on `spec.json` as it stands. The two off-file survivors are a
coverage finding for `specte-model`, not for `screen_entry.rs`.
