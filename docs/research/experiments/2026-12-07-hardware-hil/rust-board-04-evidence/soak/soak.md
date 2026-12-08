# The soak: the final image, fifteen times

The image `specte-board-wallet-v6.bin` (CRC `0x2707073d`) on the board, run after run by
`tools/hw_worker.py --no-flash` and `tools/journey.py` (`/tmp/opencode/mission/soak.sh`, then
`soak.sh` for runs 13 to 15 after one console did not open). Each `run-NN.json` is the journey
report of a run; `soak.log` is what the worker said. The summary, as
`soak-summary.py` writes it:

```
| run | began | recover | export | register | reset | generate | again | s in all |
|---|---|---|---|---|---|---|---|---|
| run-01 | 19:11:10 | PASS | PASS | PASS | PASS | FAIL | PASS | 195 |
| run-02 | 19:15:19 | PASS | PASS | PASS | PASS | FAIL | PASS | 198 |
| run-03 | 19:19:48 | PASS | PASS | PASS | PASS | FAIL | PASS | 194 |
| run-04 | 19:23:58 | PASS | PASS | PASS | PASS | FAIL | PASS | 198 |
| run-05 | 19:28:04 | PASS | PASS | PASS | PASS | FAIL | PASS | 206 |
| run-06 | 19:32:15 | PASS | PASS | PASS | PASS | FAIL | PASS | 194 |
| run-07 | 19:36:14 | PASS | PASS | PASS | PASS | FAIL | PASS | 199 |
| run-08 | 19:40:20 | PASS | PASS | PASS | PASS | FAIL | PASS | 198 |
| run-09 | 19:44:27 | PASS | PASS | PASS | PASS | FAIL | PASS | 197 |
| run-10 | 19:48:28 | PASS | PASS | PASS | PASS | FAIL | PASS | 193 |
| run-11 | 19:52:25 | PASS | PASS | PASS | PASS | FAIL | PASS | 192 |
| run-12 | 19:56:24 | PASS | PASS | PASS | PASS | FAIL | PASS | 199 |
| run-13 | 20:01:14 | PASS | PASS | PASS | PASS | FAIL | PASS | 236 |
| run-14 | 20:05:57 | PASS | PASS | PASS | PASS | FAIL | PASS | 195 |
| run-15 | 20:10:03 | PASS | PASS | PASS | PASS | FAIL | PASS | 205 |

runs with a report: 15 of 15
first began 19:11:10Z to 20:10:03Z; 50 minutes in the journeys of the brief
keys made: 30, 30 different
recover: pass 15 of 15; s min 36.3 median 37.8 max 40.8
export: pass 15 of 15; s min 18.8 median 19.8 max 23.7
register: pass 15 of 15; s min 33.1 median 33.4 max 42.3
reset: pass 15 of 15; s min 12.5 median 12.6 max 17.0
generate: pass 0 of 15; s min 69.8 median 71.6 max 103.2
again: pass 15 of 15; s min 20.2 median 20.4 max 21.7
fails: generate: the_code_on_the_panel_is_derived_from_the_words (first in run-01)
heap free at boot: min 12,216,144 max 12,216,144
draw ms at boot: min 190 max 190; present ms: min 159 max 159
load_mnemonic after recover: min 596788 max 598793 us, over 15 runs
review after recover: min 6295699 max 6297363 us, over 15 runs
sign after recover: min 6384129 max 6387352 us, over 15 runs
answer after recover: min 58316 max 58365 us, over 15 runs
rx errors max 0, tx errors max 0; heap free min 12,207,572 max 12,209,996
```
