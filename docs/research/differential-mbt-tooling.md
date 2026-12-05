# Differential and model-based stateful testing: tooling for a parity rewrite

Research notes for specte-rs, collected 2026-12-05. Every link was fetched and
read; crates were checked on crates.io the same day. Estimates and inferences
are marked.

Goal: find behaviour differences between the legacy firmware and the Rust
build that scripted stories miss, with reproducible, shrunk failures.

## 0. Three oracles, not one

The literature and the tools below differ mainly in *what plays the role of
the model*. For specte-rs three oracles exist, and they answer different
questions:

| Oracle | Answers | Available today | Speed |
|---|---|---|---|
| A. Reference implementation (legacy) | "Is Rust behaving like the legacy build?" | legacy simulator over TCP 8787/8789; legacy wallet logic (`embit`) as a pure-Python library | slow (simulator) / fast (library) |
| B. Specification (statechart from [statechart-spec-codegen.md](statechart-spec-codegen.md)) | "Is this transition allowed? Is this screen reachable?" | to be extracted | fast |
| C. Independent third party (Bitcoin Core) | "Is the result valid, independent of both builds?" | upstream `test_with_rpc.py` pattern | medium |

Which pair disagrees locates the fault: legacy vs spec = undocumented legacy
behaviour; spec vs Rust = implementation bug; all three differ = investigate.

---

## 1. What exists

### 1.1 Property-based stateful testing libraries

**Hypothesis `stateful`** (Python 6.170.28 on PyPI). Tests are
`RuleBasedStateMachine` classes with `@rule` methods; `@initialize` rules are
"guaranteed to be run exactly once before any normal rule is called";
`@precondition` filters rules by state; `@invariant` checks
properties after every step; **bundles** carry values from one rule to another
("using bundles encourages Hypothesis to choose the same keys and values for
multiple operations"; `target=bundle` adds, `consumes()` removes). The guide
prefers preconditions over filtering: "By using precondition() here instead of
assume(), Hypothesis can filter the inapplicable rules before running them.
This makes it much more likely that a useful sequence of steps will be
generated." Both preconditions and invariants "can't access bundles". Settings
can be changed per test class; the guide shows `max_examples = 50,
stateful_step_count = 100` as an example override
([stateful guide](https://hypothesis.readthedocs.io/en/latest/stateful.html)).
Defaults, from the API reference: "The default max examples is 100", "The
default stateful step count is 50"
([API reference](https://hypothesis.readthedocs.io/en/latest/reference/api.html)).

**proptest state machine** (Rust; crate `proptest-state-machine` 0.9.0,
2026-10-10, a workspace member of the proptest repository; `proptest` itself
is 1.12.0). "State machine testing automates the checking of properties of a
system under test (SUT) against an abstract reference state machine
definition" and "attempts to shrink it to a minimal sequence". In short: "use
`ReferenceStateMachine` and `StateMachineTest` ... and `prop_state_machine!`
macro to run it". The reference side has `type State`, `type Transition`,
`init_state()`, `transitions(&State)` and `apply(state, transition)`; the test
side has `init_test`, `apply` (post-conditions) and `check_invariants`
  (checked after every transition). `preconditions(state, transition)` is
  optional: "Pre-conditions are a way of restricting what transitions are
  valid for a given state". "It
  will capture regressions file with a seed that can be used to deterministically
  repeat the found case." `PROPTEST_VERBOSE=1` prints the applied transitions
([book page](https://proptest-rs.github.io/proptest/proptest/state-machine.html),
[README](https://github.com/proptest-rs/proptest/blob/main/proptest-state-machine/README.md)).
Features: `default = ["std"]`, so `no_std` use means `default-features = false`.

Supporting pages of the proptest book:

- **Failure persistence**: "By default, when Proptest finds a failing test
  case, it persists that failing case in a file named after the source
  containing the failing test, but in a separate directory tree rooted at
  `proptest-regressions`. Later runs of tests will replay those test cases
  before generating novel cases." Controlled by the `failure_persistence` flag
  on `Config`
  ([failure-persistence](https://altsysrq.github.io/proptest-book/proptest/failure-persistence.html)).
- **Forking and timeouts**: "As of version 0.7.1, proptest has optional 'fork'
  and 'timeout' features" that run a test "in a subprocess and limit how long
  they may run"; `timeout` implies `fork`; environment overrides
  `PROPTEST_FORK`, `PROPTEST_TIMEOUT`
  ([forking](https://altsysrq.github.io/proptest-book/proptest/forking.html)).
- **Limitations**: "property testing is extremely unlikely to find
  single-value edge cases in a large space"; "traditional unit testing with
  intelligently selected cases is still necessary for many kinds of problems"
  ([limitations](https://altsysrq.github.io/proptest-book/proptest/limitations.html)).
- **no_std**: "Proptest has partial support for being used in no_std
  contexts. You will need a nightly compiler version"; features `alloc` and
  `unstable` ([no-std](https://altsysrq.github.io/proptest-book/proptest/no-std.html)).

**`proptest-stateful`** 0.1.3 (2023-07, Readyset): "generate a sequence of
operations to run, executes them one at a time, and checks postconditions for
each operation"; on failure it "will attempt to remove individual steps in the
test sequence to find a minimal failing case"
([README](https://github.com/readysettech/proptest-stateful/blob/main/README.md)).
Dormant for three years.

**XState Test** (`@xstate/test`, beta): `testPaths()` walks every path;
`propertyTest()` "generates random sequences and shrinks a failing one to a
minimal counterexample"; `checkUnhandled` verifies that events the model
rejects leave the system unchanged
([README](https://github.com/statelyai/xstate/blob/next/packages/xstate-test/README.md)).

Name collision to avoid: the crates.io crate `hypothesis` (0.12.0, 2024) is
"a Rust wrapper and CLI for the Hypothesis API", unrelated
([crates.io](https://crates.io/crates/hypothesis)).

### 1.2 Exhaustive model checking

- **Stateright** 0.31.0 (2025-07): "a Rust actor library that aims to solve
  this problem by providing an embedded model checker, a UI for exploring
  system behavior, and a lightweight actor runtime"
  ([README](https://github.com/stateright/stateright/blob/master/README.md)).
  Besides runnable actors it checks system models: a `Model` trait with
  `init_states()`, `actions()` and `next_state()`, a `Property` type ("An
  always Property (also known as a safety property or invariant)") and
  `checker.assert_properties()`
  ([docs.rs](https://docs.rs/stateright/latest/stateright/)). Its comparison
  with TLA+ lists what TLC has that Stateright lacks (brevity, symmetry
  reduction, temporal properties, refinement mapping) and what Stateright adds
  (code shared with the implementation, "Checker Performance: Stateright tends
  to be faster")
  ([comparison](https://www.stateright.rs/comparison-with-tlaplus.html)).
- **Kani** (`kani-verifier` 0.68.0, 2026-09): "The Kani Rust Verifier is a
  bit-precise model checker for Rust." It checks undefined behaviour and
  "automatically checks panics (e.g. `unwrap()` on `None`), arithmetic
  overflows, and custom correctness properties"; harnesses use `kani::any()`;
  "Rust 1.58+; Linux or Mac"
  ([README](https://github.com/model-checking/kani/blob/main/README.md)).
- `tlaplus-engine` 0.1.0 (2026-10, "Exact breadth-first exploration of
  transition systems") is a few weeks old and was not evaluated further.

### 1.3 Differential testing between two implementations of one system

- **FuzzTLA** (technical report, arXiv 2612.06013, December 2026; code in
  [tlaplus/model-checker-hardening](https://github.com/tlaplus/model-checker-hardening/blob/main/README.md)).
  "Following differential testing, we run both checkers on generated inputs
  and cross-check their results; for features unsupported by Apalache, we
  compare single-worker TLC against multi-worker TLC. Test generation combines
  property-based, mutation, and metamorphic testing with random graph
  generation. Running the framework in August–December 2026, while building
  it, we found 110 issues"
  ([paper](https://arxiv.org/html/2612.06013v1)). Two results matter here.
  First, mutating passing inputs works: "Only mutants triggered the 48
  instances of `tlc-014`, whose parents had passed differential testing."
  Second, triage is engineered: the framework "is built with LLM-assisted
  triage in mind. By programmatically filtering out known issues, we reduce
  the token costs when triaging new failures", and it "exports the corpus
  statistics to SQLite". The repository separates "Conformance reports [
  that ] document corpus-confirmed differences between TLC and Apalache, with
  counts, classifications, and reduced TLA+ examples" from "Filed findings [
  that ] document confirmed defects in the checked tools".
- **MicroPython's test runner** runs a test first under CPython, records the
  output, then runs it under MicroPython and compares (no `.exp` file needed)
  ([tests/README.md](https://github.com/micropython/micropython/blob/master/tests/README.md)).
- **uutils** compares against the GNU test suite daily and keeps a reasoned
  list of structurally unfixable tests
  ([coreutils-tracking](https://github.com/uutils/coreutils-tracking/blob/main/README.md)).

### 1.4 Random input generators for devices

- **Android Monkey**: "generates pseudo-random streams of user events such as
  clicks, touches, or gestures ... in a random yet repeatable manner"; `-s
  <seed>`: "If you re-run the Monkey with the same seed value, it will
  generate the same sequence of events"; `--throttle`, `--pct-touch`,
  `--ignore-crashes`, `--monitor-native-crashes`
  ([developer.android.com](https://developer.android.com/studio/test/other-testing-tools/monkey)).
- **Jade's CI firmware** auto-accepts every dialog so random or scripted
  protocol sequences can run unattended
  ([test_fw.yml](https://github.com/Blockstream/Jade/blob/master/gitlab/test_fw.yml)).

### 1.5 Trace artifacts and formats

- **Playwright Trace Viewer**: "a GUI tool that helps you explore recorded
  Playwright traces after the script has run"; per action "Action snapshots"
  and "Action log"; "each trace records a screencast and renders it as a film
  strip"; selecting actions in the timeline filters "all console logs and
  network logs ... to only show the logs for the actions selected"; CI
  recommendation `trace: 'on-first-retry'`; `npx playwright show-trace
  path/to/trace.zip`
  ([trace-viewer](https://playwright.dev/docs/trace-viewer)).
- **OTLP** 1.12.0: "describes the encoding, transport, and delivery mechanism
  of telemetry data"; "implemented over gRPC and HTTP transports"; Protobuf
  payloads with a JSON encoding; default path for traces `/v1/traces`
  ([spec](https://opentelemetry.io/docs/specs/otlp/)).

### 1.6 What specter-diy already has

- `test_basic.py::test_sign_psbt` compares the simulator's `partial_sigs`
  with those of a fixed PSBT
  ([test_basic.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/tests/test_basic.py)).
  Inference: such an assertion can only hold if the nonce is deterministic for
  a given key and PSBT.
- `test_with_rpc.py` is an oracle-C test: the simulator signs, Bitcoin Core
  `finalizepsbt` must report `complete`, `testmempoolaccept` must report
  `allowed` ([test_with_rpc.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/tests/test_with_rpc.py)).
- A regression test for a real differential-class bug: `SIGHASH.DEFAULT == 0`
  treated as falsy, producing a 65-byte taproot signature
  ([test_wallet_manager_sighash_e2e.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/tests_native/test_wallet_manager_sighash_e2e.py)).
- The legacy wallet logic is `embit`, "A minimal bitcoin library for
  MicroPython and Python3", vendored as a pure-Python package (`bip32.py`,
  `psbt.py`, `psbtview.py`, `finalizer.py`, `descriptor/...`) with an optional
  ctypes binding to libsecp256k1
  ([diybitcoinhardware/embit](https://github.com/diybitcoinhardware/embit)).
  It therefore runs under CPython on the host without the simulator.

---

## 2. What they do well

1. **proptest / Hypothesis separate "what can happen" from "what must hold"**:
   `transitions(state)` plus `preconditions` generate valid steps;
   `check_invariants` states the property; shrinking reduces a failure to a
   minimal sequence that becomes a regression test.
2. **proptest persists failures and replays them first**. A divergence found
   once is never lost.
3. **proptest's fork/timeout** contains hangs and crashes, which simulator
   drives do produce (a screen waiting for a value that never comes).
4. **FuzzTLA** found a whole defect class only by mutating inputs that had
   already passed, and it treats "known differences" as a first-class artifact
   separate from "defects".
5. **Kani** covers single-value edge cases exactly where random generation is
   weak (the proptest limitations page's own example).
6. **Monkey** proves the value of a seed as the complete repro for a device
  session.
7. **Playwright's trace** answers "which step diverged" visually, with the
   state before and after each action.

---

## 3. What to avoid

- **A hand-written model as the only oracle for parity.** It encodes what the
  author believes; Stately's warning applies ("it can copy a bug into the
  model and make the two agree"). The legacy build is the parity oracle.
- **Comparing nondeterministic fields.** Anything derived from time, random
  nonces or SD-card state will produce false divergences. Normalise or mask.
- **Property testing in place of curated vectors.** "Extremely unlikely to
  find single-value edge cases in a large space"; keep
  [wallet-test-vectors.md](wallet-test-vectors.md) as the primary gate.
- **Blind event generation.** Random values sent to the legacy UI mostly hit
  ignored inputs; the generator must know the valid values of the current
  screen (from the spec) or it will spend its budget on no-ops.
- **Unshrunk failure reports.** A 200-step divergence nobody can read is not a
  bug report.
- **One giant oracle function.** Compare per step (screen id, protocol reply),
  so the first divergent step is known immediately.
- **Untreated hangs.** Always run each sequence with a timeout, in a
  subprocess.

---

## 4. Proposed harness

Language: Python, because both simulators are driven over TCP by the existing
`TCPSocket`/`SimController` code and the Robot keywords are Python
([controller.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/util/controller.py)).
Rust-side `proptest` is used where the code under test is a Rust crate and the
reference is recorded data.

### 4.1 Layer L1: library-level differential (fast)

- System under test: Rust wallet crates.
- Reference: `embit` under CPython (oracle A) plus BIP vectors and Bitcoin
  Core (oracle C).
- Inputs: descriptors (valid and mutated), PSBTs (upstream fixtures, mutated),
  derivation paths.
- Compare: script pubkey, addresses, xpubs byte-for-byte; finalised transaction
  byte-for-byte where nonces are deterministic; otherwise signature validity
  against the input's pubkey.
- Tools: Hypothesis for generation on the Python side, feeding a small CLI
  that runs the Rust function; or `proptest` inside `cargo test` against
  recorded embit outputs. Byte-level fuzzing of the Rust parsers with
  `cargo-fuzz` 0.13.2 / `arbitrary` 1.5.0 / `bolero` 0.13.7 (all on crates.io).
- Output: `divergences/L1-<id>.json` (input, both outputs).

### 4.2 Layer L2: simulator-level differential (slow, highest value)

- Systems under test: legacy simulator and Rust simulator, each reset to a
  clean state per sequence (the legacy controller deletes `./fs/` and starts a
  new process).
- Generator (own code, seeded; a seeded PRNG is the whole repro, as with
  Monkey): strategy mix = (i) spec-guided: pick a valid value for the current
  screen from the spec, (ii) random walk over the known alphabet including
  invalid values, (iii) mutants of sequences that passed, (iv) replay of the
  persisted corpus first.
- Step: send the same event to both; after each step compare the observed
  screen id and the host-protocol reply (normalised). Optional: framebuffer
  hash at settled points.
- On divergence: shrink by deleting steps (proptest-stateful's method, "remove
  individual steps") until minimal; write `divergences/L2-<id>.robot` and a
  `trace/` artifact: per step `event.json`, `legacy.png`, `rust.png`,
  `legacy.txt`, `rust.txt`, plus an `index.html` film strip (the Playwright
  layout, static files only).
- CI: replay every `divergences/*.robot` on every run (deterministic, seconds
  each); generate N fresh seeds on a schedule. This matches proptest's
  "replay those test cases before generating novel cases".
- Timeout: each sequence in a subprocess with a wall-clock limit (proptest's
  fork/timeout idea applied at the harness level).
- Throughput estimate from the fixed sleeps in `controller.py`
  (`shutdown()` 1.3 s, `start()` 1 s, `load()` 1 s, and 0.3 s per GUI answer
  in `query()`): at most about 1,000 sequences per hour per worker, so short
  sequences (5 to 15 steps) and targeted strategies are essential.

### 4.3 Layer L3: spec-level exhaustive check

- The spec JSON from topic 3 has tens of states and a few hundred transitions.
  Exhaustive exploration is cheap: run Stateright (or a simple BFS) on it to
  prove structural properties: every screen reachable, no dead end, no secret
  screen before unlock, every menu button leads somewhere. Kani can do the
  same for the Rust state enum with `kani::any()` transitions up to a bound.
- This replaces random path generation for transition coverage: paths are
  enumerated, not sampled, and emitted as Robot suites.

### 4.4 Layer L4: board

- Seeded Monkey-style sequences through the fork's `TEST_UI_SET` console on
  the legacy board and the Rust board; by hand, per the host rule.

### 4.5 Divergence ledger

One file, two sections, following FuzzTLA: **conformance** (documented,
classified differences that are accepted or pending a decision) and
**findings** (open defects). The generator loads the conformance section to
suppress known differences ("programmatically filtering out known issues").

### 4.6 Suite power check

`cargo-mutants` 27.1.0 ("Inject bugs and see if your tests catch them",
[crates.io](https://crates.io/crates/cargo-mutants)) measures whether the
parity suite would notice a wrong amount, a swapped derivation or an inverted
condition in the Rust crates. Run it on the wallet crates once the L1 and L2
suites exist.

---

## Steal these five

1. **proptest failure persistence** -> **CI gate**. Persist every divergence
   as a deterministic Robot file under `divergences/` and replay the whole
   directory before any new generation; a deleted regression file needs an
   explicit ledger entry.
2. **FuzzTLA's mutated-passing-inputs + conformance-vs-findings split** ->
   **Robot driver** + **spec extractor**. Mutate passing sequences for new
   candidates; classify known differences in a ledger the driver reads to
   suppress them; feed undocumented but confirmed legacy behaviour back into
   the spec as new transitions with trace evidence.
3. **proptest `preconditions` / Hypothesis `precondition`** ->
   **spec extractor**. The generator asks the spec for the valid values of the
   current screen; every rejected-by-legacy value is recorded as a spec gap.
4. **Playwright trace (before/after per action, film strip, filtered logs)** ->
   **wireframe renderer**. Every divergence ships as a static HTML film strip
   with the legacy and Rust frame side by side per step and the two protocol
   transcripts, so review never needs the simulator.
5. **Monkey seed / MicroPython record-then-compare** -> **Robot driver**. A
   seed is the complete repro; the driver can run in "record" mode against the
   legacy target and "compare" mode against the Rust target with the same
   seed, on simulator or board.

## Open questions

- Are legacy signatures deterministic enough for byte comparison? `test_basic.py`
  implies yes for ECDSA in the simulator; what about Schnorr aux bytes and
  signatures made on the board (hardware RNG)?
- Can several legacy simulator instances run in parallel, or are ports
  8787/8789 fixed in the unix port (`pyb.UART('"S')`)? Throughput depends on
  it.
- Which legacy behaviours are time-dependent (timelock descriptors, PIN
  attempt counters, lockout timers) and how are they pinned or excluded?
- What does the legacy UI do with an invalid `set_value` on a given screen?
  That behaviour is itself part of parity and is currently undocumented.
- Should the L1 harness talk to Rust through a CLI (simple, slow) or through a
  long-lived helper process (fast, more code)?
- Is exhaustive path enumeration from the spec small enough to emit every path
  as a Robot case, or is a length bound needed?
- Should trace artifacts also be exported in OTLP/JSON for existing viewers, or
  is the static HTML film strip sufficient?
- What is the policy when a divergence reveals a legacy bug (as with the
  sighash case): mirror it, or record it as a conformance entry and fix?
