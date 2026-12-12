# EXP-E, 2026-12-10: every mutant the stories leave alive, under every other test of the crate

Completion window of 2026-12-10, work unit 12. Base: `origin/main` at `ce72164`, branch
`research/mutants-under-every-test`, own worktree, draft PR #179. Under `rust/model/src` nothing changed but by seven
tests added to its test module (`5b0e012`). Nothing under `spec/`, `tests/`, `tools/gate.sh`,
`tools/supervisor.py`, `tools/status.py`, `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py` or
`python/specter_harness/` was changed. Issues: #61, #94.

- Tool: `tools/research/mutate_model.py`, its defects of #61 fixed (#179), with the two subcommands this
  record is made of: `others` runs the tests of the crate beside the stories on a mutant, and `oreport`
  writes the JSON.
- The command measured: `cargo test -p specte-model --no-fail-fast` without the stories, which is
  144 tests per mutant on the tree after the seven tests (137 on `main`): the unit tests and the
  integration tests `crypto` and `session_authz` (the crate has no doc test).
- JSON beside this record: `2026-12-10-mutants-under-every-test.json` (on `main`) and
  `2026-12-10-mutants-under-every-test-after.json` (after the seven tests), one row per mutant taken.

## What was measured, and what was not

Measured: 452 mutants of `rust/model/src/lib.rs`, `crypto.rs` and `page.rs`, each built and replayed against the
stories; the 331 the stories leave alive, each run against every other test of the crate; which tests fail
on each and which fails first; the same again after the seven tests, to say how many they see.
One row per mutant alive under everything: file, line, column, what was replaced, the tests that ran.

Not measured: `cargo-mutants`. The 117 mutants the stories kill were not run against the other tests. A test that hangs
was not told from a slow one: a test over its time is a timeout, counted apart. No equivalent mutant is removed
from a count: those known to be equivalent are counted where they are and named in section 7.

## Commands

```
S=/tmp/opencode/mutation/S               # before the seven tests: outside the repository
S2=/tmp/opencode/mutation/S-after        # after them
export CARGO_TARGET_DIR=/root/.cargo-target-specte-rs-mutation
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python tools/research/mutate_model.py enumerate --files lib.rs crypto.rs page.rs --out $S/mutants.json
.venv/bin/python tools/research/mutate_model.py run --scratch $S --mutants $S/mutants.json --jobs 4 --build-jobs 1
.venv/bin/python tools/research/mutate_model.py report --scratch $S --mutants $S/mutants.json --json $S/report-stories.json
.venv/bin/python tools/research/mutate_model.py others --scratch $S --mutants $S/mutants.json --jobs 4 --build-jobs 1
.venv/bin/python tools/research/mutate_model.py oreport --scratch $S --mutants $S/mutants.json --json /tmp/x/before.json
cp /tmp/x/before.json docs/research/exp/e/2026-12-10-mutants-under-every-test.json   # the tool writes nothing inside the checkout
# the seven tests, then the same five commands with $S2, the last one writing
# docs/research/exp/e/2026-12-10-mutants-under-every-test-after.json the same way
```

Each worker judges the unmutated model at its start and at its end, and stops if it is not alive. In the second
measurement the unmutated model was judged 8 times against the other tests (at the start and at the end of each worker:
8 alive of 8) and 8 times under the stories (8 alive), with 0 rows of a stopped worker; in the
first 8 (8 alive), 20 under the stories (20 alive; two story runs, the second after the fix of the
tool), and 0. It ran the 144 tests (alive). The builds of the second
measurement took 375.2 s in sum and the runs 1623.2 s, four workers at a time. Every number and table of
sections 1 to 6, the controls, the rows of the unviable and the count of the stand-in kills among them, is read from the
two JSON files beside this record; the reasons in section 7 are the lane's, each with how it was tried.

## Numbers

### 1. Under the stories: 452 mutants

| class | on `main` | after the seven tests |
|---|---|---|
| killed-gate | 97 | 97 |
| killed-other | 18 | 18 |
| no-story | 2 | 2 |
| timeout | 0 | 0 |
| no-end | 0 | 0 |
| alive | 331 | 331 |
| build-timeout | 0 | 0 |
| unviable | 4 | 4 |

The seven tests change nothing here (the classes are the same): the stories did not change.

### 2. Under every test of the crate: the 331 mutants the stories leave alive

| what became of the mutant | on `main` | after the seven tests |
|---|---|---|
| failed | 225 | 248 |
| timeout | 4 | 4 |
| no-end | 0 | 0 |
| alive | 102 | 79 |
| build-timeout | 0 | 0 |
| unviable | 0 | 0 |

`failed`: a test of the crate fails on the mutant, a kill. `timeout`: a test hangs on it, counted apart.
`alive`: every test passes on the mutant. So on `main` the 137 tests beside the stories see 225 of
the 331 (68%), and 102 mutants pass the stories and every other test of the crate.

By file (alive: on `main`, and after the seven tests):

| file | taken | failed | timeout | alive |
|---|---|---|---|---|
| `crypto.rs` | 18 | 15 | 0 | 3 (3) |
| `lib.rs` | 308 | 208 | 3 | 97 (74) |
| `page.rs` | 5 | 2 | 1 | 2 (2) |

By operator, on `main` (alive: on `main`, and after the seven tests):

| operator | taken | failed | timeout | alive |
|---|---|---|---|---|
| `false to true` | 55 | 25 | 1 | 29 (24) |
| `eq to ne` | 102 | 83 | 2 | 17 (10) |
| `and to or` | 47 | 31 | 0 | 16 (12) |
| `true to false` | 34 | 23 | 0 | 11 (10) |
| `ge to gt` | 10 | 4 | 0 | 6 (3) |
| `or to and` | 23 | 17 | 0 | 6 (6) |
| `ne to eq` | 23 | 17 | 1 | 5 (2) |
| `gt to le` | 9 | 5 | 0 | 4 (4) |
| `le to lt` | 4 | 0 | 0 | 4 (4) |
| `not removed` | 19 | 15 | 0 | 4 (4) |
| `lt to ge` | 5 | 5 | 0 | 0 (0) |

### 3. The tests that fail on the most mutants, and those that are the only one failing

115 of the 137 tests fail on at least one of the 331 mutants; the others fail on none.
32 tests are the only one failing on at least one mutant: such a mutant is seen by that
test and by nothing else on `main`. The first ten, on `main`:

| test | mutants it fails on | of them, where it is the only one |
|---|---|---|
| `lib::view_model_tests::qr_encoder_draws_the_standard_patterns` | 36 | 30 |
| `lib::view_model_tests::xpub_screen_qr_switches_and_captions` | 27 | 8 |
| `lib::view_model_tests::mnemonic_new_table_switch_and_buttons` | 26 | 5 |
| `crypto::a_request_told_by_its_payload_is_read_the_same` | 17 | 0 |
| `crypto::a_new_key_is_asked_for_with_the_count_of_words_the_screen_shows` | 15 | 2 |
| `crypto::an_import_loads_what_its_screen_showed` | 15 | 0 |
| `crypto::a_long_page_is_scrolled_by_rows_and_never_loses_a_line` | 14 | 2 |
| `crypto::a_request_with_no_answer_of_its_own_ends_the_way_the_user_left_it` | 14 | 1 |
| `lib::view_model_tests::mnemonic_new_switch_follows_the_toggled_variable` | 14 | 2 |
| `crypto::the_export_shows_the_words_of_the_wallet_however_it_is_reached` | 13 | 0 |

### 4. The mutants a test hangs on, and those that do not build

| mutant | function | what was replaced | the tests that hang on it, after the seven tests |
|---|---|---|---|
| `lib.rs:704:20:false_to_true` | `scroll` | `false` for `true` | `crypto::a_long_page_is_scrolled_by_rows_and_never_loses_a_line` |
| `lib.rs:2125:17:ne_to_eq` | `gf_mul` | `!=` for `==` | `lib::view_model_tests::qr_encoder_draws_the_standard_patterns`, `lib::view_model_tests::qr_encoder_draws_whole_codes_of_versions_2_7_and_10`, `lib::view_model_tests::wallet_address_qr_code`, `lib::view_model_tests::xpub_screen_code_follows_the_key_of_the_model`, `lib::view_model_tests::xpub_screen_qr_switches_and_captions` |
| `lib.rs:2274:22:eq_to_ne` | `encode` | `==` for `!=` | `lib::view_model_tests::qr_encoder_draws_the_standard_patterns`, `lib::view_model_tests::qr_encoder_draws_whole_codes_of_versions_2_7_and_10`, `lib::view_model_tests::wallet_address_qr_code`, `lib::view_model_tests::xpub_screen_code_follows_the_key_of_the_model`, `lib::view_model_tests::xpub_screen_qr_switches_and_captions` |
| `page.rs:118:23:eq_to_ne` | `cut` | `==` for `!=` | `lib::page::tests::a_line_that_fits_is_one_row_and_the_rest_follow_its_last_space`, `lib::page::tests::a_line_without_a_space_is_cut_anywhere_and_spaces_leave_no_empty_row` |

A hanging test is not a kill and not a pass: these are counted apart. There are 4 before the seven tests and
4 after. The new test `lib::view_model_tests::qr_encoder_draws_whole_codes_of_versions_2_7_and_10` is among the tests that hang on them, as four tests were before it, since it draws codes too. None of the
23 mutants the seven tests see hangs a test. Such a mutant stops a `cargo test` before its end.
The unviable mutants do not build (4), so the stories never judge them:

| mutant | what was replaced | the first line of the error |
|---|---|---|
| `crypto.rs:473:35:false_to_true` | `false` for `true` | error[E0004]: non-exhaustive patterns: `(None, false)` not covered |
| `crypto.rs:474:20:true_to_false` | `true` for `false` | error[E0004]: non-exhaustive patterns: `(None, true)` not covered |
| `lib.rs:1926:24:true_to_false` | `true` for `false` | error[E0004]: non-exhaustive patterns: `Ok(true)` not covered |
| `lib.rs:1927:24:false_to_true` | `false` for `true` | error[E0004]: non-exhaustive patterns: `Ok(false)` not covered |

### 5. The seven tests, and the 23 mutants they see

Every one of the 23 is `alive` under every test on `main` and `failed` after the seven tests; 23 of them are
seen by the new tests only. The proof of each is its row in the second JSON: the tool ran the tests of the crate on
that mutant, and `failed` names the new test. Before the measurement each test was also run on its mutant alone, on
a scratch copy, and failed there; on the tree without a mutant the tests of the crate pass (`cargo test -p
specte-model`, run at the stop, #179). The second measurement is of `5b0e012`. After the review the
comparison test gained four cases (null against a value of another kind), which change no count: the eight mutants of
`cmp` fail it as before, tried one by one.

| test, in `view_model_tests` | mutants it sees |
|---|---|
| `nothing_is_signed_where_a_page_of_the_review_is_not_a_list` | 1 |
| `a_signature_asked_over_usb_leaves_no_alert_on_the_screen` | 2 |
| `a_signature_backed_out_of_over_usb_shows_the_screen_under_it_once` | 2 |
| `a_request_backed_out_of_leaves_the_label_of_the_device_alone` | 1 |
| `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` | 8 |
| `a_guard_that_is_no_expression_holds` | 1 |
| `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` | 9 |

| mutant | function | what was replaced | the new test that sees it |
|---|---|---|---|
| `lib.rs:1445:18:false_to_true` | `confirmation_given` | `false` for `true` | `nothing_is_signed_where_a_page_of_the_review_is_not_a_list` |
| `lib.rs:2093:24:eq_to_ne` | `host` | `==` for `!=` | `a_request_backed_out_of_leaves_the_label_of_the_device_alone` |
| `lib.rs:2097:37:eq_to_ne` | `host` | `==` for `!=` | `a_signature_asked_over_usb_leaves_no_alert_on_the_screen` |
| `lib.rs:2097:53:and_to_or` | `host` | `&&` for `||` | `a_signature_backed_out_of_over_usb_shows_the_screen_under_it_once` |
| `lib.rs:2097:67:eq_to_ne` | `host` | `==` for `!=` | `a_signature_asked_over_usb_leaves_no_alert_on_the_screen`, `a_signature_backed_out_of_over_usb_shows_the_screen_under_it_once` |
| `lib.rs:2199:43:ge_to_gt` | `encode` | `>=` for `>` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2232:29:false_to_true` | `encode` | `false` for `true` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2249:27:and_to_or` | `encode` | `&&` for `||` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2249:47:and_to_or` | `encode` | `&&` for `||` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2249:73:and_to_or` | `encode` | `&&` for `||` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2252:109:ne_to_eq` | `encode` | `!=` for `==` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2258:15:ge_to_gt` | `encode` | `>=` for `>` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2265:66:eq_to_ne` | `encode` | `==` for `!=` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:2266:66:eq_to_ne` | `encode` | `==` for `!=` | `qr_encoder_draws_whole_codes_of_versions_2_7_and_10` |
| `lib.rs:229:27:ne_to_eq` | `cmp` | `!=` for `==` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:232:27:ge_to_gt` | `cmp` | `>=` for `>` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:234:22:false_to_true` | `cmp` | `false` for `true` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:239:22:false_to_true` | `cmp` | `false` for `true` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:242:27:eq_to_ne` | `cmp` | `==` for `!=` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:243:27:ne_to_eq` | `cmp` | `!=` for `==` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:244:22:false_to_true` | `cmp` | `false` for `true` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:246:32:eq_to_ne` | `cmp` | `==` for `!=` | `a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds` |
| `lib.rs:256:46:true_to_false` | `eval` | `true` for `false` | `a_guard_that_is_no_expression_holds` |

### 6. What is left: 79 mutants alive under the stories and every other test of the crate

| function | file | alive on `main` | alive after the seven tests |
|---|---|---|---|
| `widgets_of` | `lib.rs` | 44 | 44 |
| `encode` | `lib.rs` | 11 | 2 |
| `act` | `lib.rs` | 6 | 6 |
| `host` | `lib.rs` | 6 | 2 |
| `phrase_for` | `lib.rs` | 4 | 4 |
| `enter` | `lib.rs` | 3 | 3 |
| `buttons_of` | `lib.rs` | 2 | 2 |
| `cut` | `page.rs` | 2 | 2 |
| `host_begin` | `lib.rs` | 2 | 2 |
| `apply_set` | `lib.rs` | 1 | 1 |
| `find_transition` | `lib.rs` | 1 | 1 |
| `first_popup` | `lib.rs` | 1 | 1 |
| `host_first_screen` | `lib.rs` | 1 | 1 |
| `leave_request` | `lib.rs` | 1 | 1 |
| `read_verify_address` | `crypto.rs` | 1 | 1 |
| `scroll` | `lib.rs` | 1 | 1 |
| `set_passphrase` | `crypto.rs` | 1 | 1 |
| `show_message` | `crypto.rs` | 1 | 1 |
| `show_screen` | `lib.rs` | 1 | 1 |
| `start_pipeline` | `lib.rs` | 1 | 1 |
| `typed_path` | `lib.rs` | 1 | 1 |

44 of the 79 are in `widgets_of`, the view model of the screen (labels, buttons, tables and their
boxes), where the tests look at a few screens only. 7 are equivalent (2 of them in the QR encoder's
`encode`) and 8 are reached by no flow of the tests: both named in section 7. The other 20 are `phrase_for` (4), `enter` (3), `buttons_of` (2), `cut` (2), `apply_set`, `first_popup`, `host_first_screen`, `read_verify_address`, `scroll`, `set_passphrase`, `show_message`, `show_screen`, `typed_path`. By file: `crypto.rs` 3, `lib.rs` 74, `page.rs` 2.
Functions that had an alive mutant on `main` and have none now: `cmp`, `confirmation_given`, `eval`.

### 7. Equivalent mutants among them, and those no flow of the tests reaches

Known to be equivalent (the mutated line cannot change what the model does); each is counted where it is:

| mutant | why |
|---|---|
| `lib.rs:1141:23:eq_to_ne` | the body of the `if` is a comment: the PIN is set at line 1205, not here |
| `lib.rs:1141:60:ne_to_eq` | the body of the `if` is a comment: the PIN is set at line 1205, not here |
| `lib.rs:1075:61:eq_to_ne` | the pad of a masked screen holds twelve keys, so `any(p == k)` and `any(p != k)` are both true for its clear key: the entry starts over and the screen stays under the mutant too, tried on all four screens with a masked entry |
| `lib.rs:1846:36:false_to_true` | `host_begin` gives `in_host_request` and `as_popup` their value again, unconditionally, at lines 1866 and 1867 |
| `lib.rs:1847:29:false_to_true` | `host_begin` gives `in_host_request` and `as_popup` their value again, unconditionally, at lines 1866 and 1867 |
| `lib.rs:2192:64:le_to_lt` | the bit stream is 8·L + 4 + 8 or 16 bits and the capacity 8·data codewords: they are never equal, so the `<=` and the `<` choose the same version |
| `lib.rs:2203:47:false_to_true` | by the same arithmetic no pad bit is ever pushed before the codeword boundary, so `false` and `true` in it are never read |

Alive, and not known to be equivalent: no flow of the tests tells them apart, and whether the legacy does is a
question for the stories, not for a unit test:

| mutant | where |
|---|---|
| `lib.rs:2087:38:or_to_and` | `host()`: when its loop of Confirm taps stops |
| `lib.rs:2087:68:or_to_and` | `host()`: when its loop of Confirm taps stops |
| `lib.rs:1157:32:or_to_and` | `act()`: whether the screen a request ends on is a popup; the comment above says `modal` only, the line says `modal || as_popup`: which is right is for the legacy to say |
| `lib.rs:1199:23:ne_to_eq` | `act()`: the screens whose typed entry is kept; read by one row only (`input.passphrase`, Done) |
| `lib.rs:1174:87:or_to_and` | `act()`: a request ended by a button whose label starts with Back; no request of the model ends that way |
| `lib.rs:1429:13:false_to_true` | `leave_request()`: its answer where no request is open, read only where a request was open |
| `lib.rs:1009:81:true_to_false` | the `unwrap_or(true)` of a row without a guard; every one of the 274 rows of the spec has one (209 a bool, 65 a list), so the default is never read |
| `lib.rs:947:94:true_to_false` | the `unwrap_or(true)` of a row without a guard; every one of the 274 rows of the spec has one (209 a bool, 65 a list), so the default is never read |

## What this says

- On `main` the 137 tests beside the stories see 225 of the 331 mutants the stories leave alive, and 102 pass
  everything. After the seven tests 248 are seen and 79 pass everything. The stories alone are not a mutation score
  of the model, and the tests of the crate alone are not either: 23 mutants were seen by nothing before the seven tests.
- A story that goes through a stand-in the journal of `tests/fallbacks.json` does not keep kills the mutant too: 92 of the 117
  mutants killed under the stories are killed that way in the second run, whose rows all come from the fixed tool; in the
  first run the tool did not keep the line yet, and its JSON counts 12.
- A test that hangs is neither a kill nor a pass: 4 mutants hang a test of the crate (loops without a bound).

## Not done

- The PIN code needed no test: the two mutants in its `if` at `lib.rs:1141` are equivalent, and so is the one of the clear
  key. In the code of the signature and of the label (`confirmation_given`, `host`) the seven tests see 5 mutants.
- 79 mutants are alive under everything: 8 reached by no flow of the tests and 7 equivalent (section 7),
  44 in the drawing of the screen, 20 in other functions (section 6).
- The fourth deliverable of the window, each plant of `seeded_defects.py` naming the check meant to notice it (#94), is in its own
  record: `docs/research/experiments/2026-12-10-seeded-defects-checks.md`.


## The kills that went through a stand-in: what the record keeps (2026-12-11)

The lane `kills-standins` (#230) read both JSONs of this record with `tools/research/mutate_model.py standins`, on the tree of the record (`5b0e012`, enumerated again). The count of the kills through a stand-in is in them; no row of one is, and the scratch of the runs is gone. The 117 mutants killed under the stories are named in `docs/research/experiments/2026-12-11-kills-through-a-stand-in/killed-under-the-stories.json`. One of the 92 was replayed on the tree of the record with the tool as #230 leaves it, and is read in `docs/research/experiments/2026-12-11-kills-through-a-stand-in.md`. What follows is what the tool wrote (`record.md` in that directory):

Read from `2026-12-10-mutants-under-every-test-after.json` by `tools/research/mutate_model.py standins`: 117 mutants killed under the stories (killed-gate 97, killed-other 18, no-story 2); through a stand-in: 92; rows of them the record keeps: 0 (none: the count alone).

| story | kills through it | no step of a story otherwise | it alone | gate, other | passed through / the journal keeps | the stand-ins the kills added | the stand-ins the kills lost |
|---|---|---|---|---|---|---|---|

Of the mutants of the list given with `--mutants`, 117 have no row in the record: `lib.rs` 115, `crypto.rs` 2; by function: `act` 10, `find_transition` 10, `match_templated` 9, `enter` 8, `key_taken` 8, `cmp` 7, `wallet_before` 7, `confirmation_given` 6, `host_begin` 6, `host` 4, `truthy` 4, `apply_set` 3, `cmd_of` 3, `normalize_label` 3, `phrase_for` 3, `json_string` 2, `open_host` 2, `recommended_type` 2, `refuses_random_count` 2, `signed` 2, `typed_path` 2, `value_of` 2, `words_leave_with_their_screens` 2, `button_named` 1, `check_wallet` 1, `eval` 1, `first_popup` 1, `host_first_screen` 1, `is_locked` 1, `menu_items` 1, `snapshot` 1, `widgets_of` 1, `without_markup` 1.

Read from `2026-12-10-mutants-under-every-test.json` by `tools/research/mutate_model.py standins`: 117 mutants killed under the stories (killed-gate 97, killed-other 18, no-story 2); through a stand-in: 12; rows of them the record keeps: 0 (none: the count alone).

| story | kills through it | no step of a story otherwise | it alone | gate, other | passed through / the journal keeps | the stand-ins the kills added | the stand-ins the kills lost |
|---|---|---|---|---|---|---|---|

Of the mutants of the list given with `--mutants`, 117 have no row in the record: `lib.rs` 115, `crypto.rs` 2; by function: `act` 10, `find_transition` 10, `match_templated` 9, `enter` 8, `key_taken` 8, `cmp` 7, `wallet_before` 7, `confirmation_given` 6, `host_begin` 6, `host` 4, `truthy` 4, `apply_set` 3, `cmd_of` 3, `normalize_label` 3, `phrase_for` 3, `json_string` 2, `open_host` 2, `recommended_type` 2, `refuses_random_count` 2, `signed` 2, `typed_path` 2, `value_of` 2, `words_leave_with_their_screens` 2, `button_named` 1, `check_wallet` 1, `eval` 1, `first_popup` 1, `host_first_screen` 1, `is_locked` 1, `menu_items` 1, `snapshot` 1, `widgets_of` 1, `without_markup` 1.
