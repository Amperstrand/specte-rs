# IMP-002, the fallback journal in the Rust model: 95 of 124 stories pass through a stand-in; 28 of the 91 rows done rest on such stories

Experiment of 2026-12-09, from 15:50 CET, on host ai-legion, by the session of the owner (Herdr
pane `w16:p3W`, worktree `specte-rs-rust-anything`, branch `imp-002/fallback-journal`). Issue #79.
On `origin/main` at `211fe46`: the Rust model with its default wallet, the recorded answers of the
spec. From `2026-12-09-rust-anything.md`, M1. The raw outputs are in the directory beside this
file.

## Question

IMP-002: a row of the port map is `done` on the strength of a story that passed on three executors,
and a story can pass while a stand-in answered. Of the 124 stories, how many pass through a stand-in
in the Rust model, through which ones, and can the verdict of a story be made to say so?

## Method

1. **The seam.** Everything that needs a key goes through `Crypto` (`rust/model/src/crypto.rs`). Its
   implementation of the recorded answers, `VectorCrypto`, has no key: every answer it gives is a
   stand-in. It now writes one line per answer: the kind, the call, and what was asked for.
   `Model::fallbacks()` gives the journal. Behind a wallet it is empty. A device carries none of it:
   the journal exists under the crate's `std` feature only, and nothing is formatted on the way in.
2. **The verdict.** The crate's story test, the one the gate reads (`test result: ok. 1 passed`),
   prints one line per stand-in with the story and the step, and carries in the verdict of each
   story the number of its distinct stand-ins. A stand-in asked for again by a screen drawn again
   is one.
3. **The ratchet.** `rust/model/tests/fallbacks.json` keeps that number per story. The replay fails
   when a story passes through more, when it passes through fewer (its number is to be lowered
   there), and when the file names a story that is not in the spec.
4. **The kinds** are a reading of `VectorCrypto`, by hand: `recorded` (an example of the spec or a
   vector), `shaped` (a string of the right shape), `placeholder` (nothing is known: the screen keeps
   its tables), `rule` (a rule of the tables in place of the request).
5. **The port map** was read with its own rule for done (`tools/gen_port_map.py`: `rust`, `ui`, and
   a story that passed on every executor). A row is counted here when every story that proves it is
   among those named.

## Result

One replay of the 124 stories writes 157 lines; 144 are distinct to a story.

| The stand-in | Kind | Stories |
|---|---|---:|
| The words shown when a key is generated (`generate`) | recorded | 89 |
| The fingerprint of the device (`answer`) | recorded | 17 |
| The xpub of a wallet screen (`answer`): one table entry for every path | recorded | 17 |
| An address screen that keeps the placeholders of its tables (`wallet_address`) | placeholder | 13 |
| The review of a PSBT: the plain regtest vector, whatever was sent (`review`) | recorded | 2 |
| A descriptor accepted because its path is not the one the model holds (`check_wallet`) | rule | 2 |
| A signed PSBT: the recorded vector (`sign`) | recorded | 1 |
| A message signature: 87 times the letter A (`sign_message`) | shaped | 1 |
| The message on the screen of a signature: `{{message}}` (`show_message`) | placeholder | 1 |
| The recovery phrase exported: the recorded words (`phrase`) | recorded | 1 |

- **95 of 124 stories pass through a stand-in.** 60 of them through one only: the key fixture, the
  recorded words shown when a key is generated. A story needs a known key, and that is not the
  finding.
- **35 pass through an answer** that the host or the user got and nothing computed. 22 are in the
  gate tier and 13 are tagged `edge`. By name: 13 `edge.*`, 8 `crawl.*`, 5 `host.*`, 4
  `wallet_type.*`, `wallets.browse_default`, `wallets.rename`, `onboarding.recover`,
  `xpubs.single_key`, `divergence.wallet_address_after_info` (`stories.txt`).
- **Of the 91 rows the port map calls done, 67 are proved only by stories that pass through a
  stand-in.** 28 of them only by stories that pass through an answer: 18 states, 6 host commands
  (`addwallet`, `fingerprint`, `listwallets`, `sign`, `signmessage`, `xpub`) and 4 menus
  (`port-map.txt`). The other 39 rest on the key fixture alone. The remaining 24 rows have a proving
  story that passes through none.
- The replay is green with the measured table. The `rust_sim` suite of the gate runs this same
  wallet: the gate builds the simulator without its `wallet` feature (`tools/gate.sh:54`).
- **The ratchet, checked four times.** None of the four changes is in the tree.
  - One number of the file raised (`wallets.rename`, 3 to 4): the replay fails, "passes through 3
    stand-ins now, fewer than the 4 in tests/fallbacks.json: lower it there".
  - One number lowered (3 to 2): the replay fails, "passes through 3 stand-ins;
    tests/fallbacks.json keeps 2".
  - A story named that is not in the spec (`no.such_story`): the replay fails, "names the story
    no.such_story, which is not in spec/stories".
  - One more answer from the recorded wallet added to the model, where a wallet screen draws
    (`show_xpub`): 16 stories fail, each "passes through 4 stand-ins; tests/fallbacks.json keeps 3".
- The crate without `std`: `cargo check -p specte-model --no-default-features` gives no error and
  no warning.

## What this says

1. **"Passed" did not mean "computed".** 124 stories pass. 35 of them pass through an answer that
   nothing computed, and 28 rows are done on the strength of those stories alone, among them `sign`,
   `signmessage`, `xpub` and `fingerprint`.
2. **Now the verdict says so.** The number travels with the story, and it cannot go up unnoticed: the
   fourth check above is what a new stand-in does to the gate.
3. **What a real wallet would change can be measured from here.** Run the 124 stories on the
   simulator built with `wallet`, and read the 28 rows again.
4. **What this does not do.** The port map still calls those 28 rows done. Changing that needs the
   count from every executor and a change to `tools/gen_port_map.py` and `tools/status.py`, files
   of D1. The Python model keeps its stand-ins unjournaled (`python/specter_harness/spec.py:607-616`),
   and no keyword of the Robot suites reads the count.

## Limits

- Counted in the crate's replay of the Rust model, without the renderer. The simulator was not read.
- Distinct is by kind, call and what. A stand-in whose `what` is empty (`generate`, `sign`,
  `sign_message`, `slip77`, `phrase`, `mnemonic_is_valid`) is one line per story, whatever it was
  asked.
- The kinds are a reading by hand. A row counts when every story that proves it is among those
  named, whether or not the stand-in was the row's own answer.
- The board was not built. The crate was checked without `std`, which is where the journal is
  compiled out.

## Next

1. The owner's word for three changes: the same journal in the Python model; the rule of the port
   map, done only when the proving story passed through none; a keyword that reads the count of a
   story from the snapshot of the simulator.
2. Then the run with the real wallet: the simulator built with `wallet`, the 124 stories, and the
   28 rows read again.

## Reproduce

```
cd rust
cargo test -p specte-model --test stories -- --nocapture
```

The lines that begin with `stand-in` are the journal: the story, the step, the kind, the call, and
what was asked for. Then come the table by story, the two totals, and the table as
`tests/fallbacks.json` keeps it.
