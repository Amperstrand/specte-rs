The journeys on the board, the final image (`opt-level = 3`, four runs) against the image of
the same source built with `CARGO_PROFILE_RELEASE_OPT_LEVEL=s` (three runs). The reports are
`journey-*.json` beside; `generate` fails in every run on its code check alone (defect 2).
`load_mnemonic`, `review`, `sign` and `answer` are what `!status` says after the journey
`recover`.

| | 3, 15:31Z | 3, 16:32Z | 3, 17:29Z | 3, 18:05Z | s, 16:26Z | s, 17:22Z | s, 17:59Z |
|---|---|---|---|---|---|---|---|
| began | 2026-12-08T15:17:38Z | 2026-12-08T16:36:10Z | 2026-12-08T17:30:28Z | 2026-12-08T18:07:09Z | 2026-12-08T16:25:58Z | 2026-12-08T17:22:26Z | 2026-12-08T18:01:10Z |
| image | 2,090,244 bytes, 0x2707073d | 2,090,244 bytes, 0x2707073d | 2,090,244 bytes, 0x2707073d | 2,090,244 bytes, 0x2707073d | 1,581,124 bytes, 0xa4ee673e | 1,581,124 bytes, 0xa4ee673e | 1,581,124 bytes, 0xa4ee673e |
| recover | 36.3 s | 37.6 s | 37.5 s | 37.6 s | 37.1 s | 35.1 s | 35.9 s |
| export | 19.5 s | 19.8 s | 20.6 s | 19.8 s | 19.9 s | 19.8 s | 19.5 s |
| register | 32.9 s | 33.7 s | 32.1 s | 32.5 s | 33.8 s | 29.8 s | 31.2 s |
| reset | 12.6 s | 12.6 s | 12.6 s | 12.6 s | 13.0 s | 12.9 s | 12.9 s |
| generate | 69.9 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 70.8 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 72.3 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 73.7 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 70.4 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 70.2 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) | 69.4 s (FAIL ['the_code_on_the_panel_is_derived_from_the_words']) |
| again | 20.2 s | 20.3 s | 20.3 s | 21.4 s | 22.0 s | 21.0 s | 20.9 s |
| load_mnemonic (after recover) | 597.86 ms | 598.10 ms | 596.72 ms | 597.38 ms | 859.99 ms | 860.12 ms | 860.82 ms |
| review (after recover) | 6.30 s | 6.30 s | 6.30 s | 6.30 s | 5.59 s | 5.59 s | 5.59 s |
| sign (after recover) | 6.38 s | 6.38 s | 6.38 s | 6.39 s | 5.67 s | 5.67 s | 5.67 s |
| answer (after recover) | 58.36 ms | 58.34 ms | 58.32 ms | 58.35 ms | 53.46 ms | 53.45 ms | 53.42 ms |
| heap free at boot | 12,216,144 | 12,216,144 | 12,216,144 | 12,216,144 | 12,216,144 | 12,216,144 | 12,216,144 |
| heap free at the end of generate | 12,207,580 | 12,207,572 | 12,207,576 | 12,207,576 | 12,207,580 | 12,207,580 | 12,207,576 |
| draw / present (ms) | 190 / 159 | 190 / 159 | 190 / 159 | 190 / 159 | 191 / 140 | 191 / 140 | 191 / 140 |
| rx / tx errors | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
