# rewrite-harness (`rw`)

A contract-gated, ledger-driven rewrite harness for cheap LLMs. It started as
"migrate a bunch of tests into Robot Framework with a cheap model" and is now
generic over the rewrite: a *migration* says what a unit is, what the model is
told, what is checked, and how the artifact is extracted. Two ship today:

| migration | unit | target | gates |
|---|---|---|---|
| `pytest-robot` | one pytest/unittest file | one Robot Framework suite | `robot --dryrun`, contract parity, [robotidy], [run + verdict parity] |
| `python-rust` | one Python module + the tests that import it | one Rust source file | `cargo check`, contract parity, `cargo test`, differential replay of calls recorded from the legacy module |

    unit
      -> contract   (extracted from the source, mechanically)
      -> generate    (cheap model, pure completion, tools off)
      -> gates       (the target's own tools; gate output is the repair prompt)
      -> repair      (N rounds)
      -> verdict     (done | stuck)  -> ledger.jsonl  -> status tables

The model proposes; the contract disposes.

## Why a harness and not a prompt

The one published measurement of LLM test-framework migration (unittest ->
pytest, GPT-4o and Claude Sonnet 4, 480 executed variants; Alves, Montandon,
Hora, AST 2026, arXiv:2602.02964) reports:

- 48.5% of the 480 generated migrations executed successfully.
- "Simple" migrations (assertions, raises): 51%. "Complex" (fixtures, mocks,
  I/O): 40%. Per project the rate ranged from 0% (redis-py, airflow, ray) to
  99% (ansible).
- One-shot prompting did worse than zero-shot (anchoring on the example);
  chain-of-thought was marginally best; temperature did not matter.
- Failure classes: dropped fixtures, signature drift, structural mismatch, and
  AssertionError from changed expected values. Successful migrations kept
  coverage identical.

Consequences baked into this harness:

1. A cheap model at low reasoning will be worse than those numbers, so the
   model can only be a proposal generator. Correctness lives in mechanical
   gates, not in the prompt.
2. Difficulty is classified before spending a call. The inventory marks a unit
   `complex` and the run skips those by default. Send them to a stronger model
   (`rw repair`) or a human.
3. "Changed expected values" is a silent failure: a test that passes while
   asserting something else. The contract gate requires every literal from the
   source assertions to appear in the migrated test, and the assertion count
   never to drop. A software port gets a stronger oracle still: calls recorded
   from the legacy implementation and replayed against the port.
4. Measure, do not assume: every attempt is a ledger row with the prompt hash,
   model, tokens and per-gate outcome. `rw run --label a` vs `--label b` then
   `rw status` is the prompt-iteration loop.

## What exists already (and why it did not fit)

| Tool | What it does | Gap for this job |
|---|---|---|
| IntentTester (arXiv:2606.25588) | Multi-agent intent-driven cross-library test migration via a Test Description Language, with iterative validation | Research code; designed for cross-library reuse, not "my suite -> Robot" |
| vitest-migrator-mcp | AST codemods + diagnostics for Karma/Mocha -> Vitest | Fixed target |
| testers.ai convert | Commercial batch test conversion across 19 frameworks | Closed service; outputs to their servers |
| Robot Framework + AI (robotframework.org/ai): RobotCode CLI, MarketSquare skills (rf-core, rf-web, ...), RobotMCP | Agent tooling for RF: keyword lookup, run/debug, live keyword stepping | For an interactive agent, not a batch loop; no contract oracle, no ledger |
| Copilot CLI dynamic workflows (`copilot workflow run`) | Deterministic multi-step programs with agents, resumable, credit limits | Public preview, `--experimental`; steps still agentic |
| Ralph loop / agent-loop / Looper / evolution-kernel | Generic "run agent until verify command passes" loops | Agent-in-the-loop (tools on): wanders, costs more, harder to debug; no source-side contract |

None of these gives you a cheap pure-completion model behind a per-unit
contract oracle with a resumable ledger.

## Install

    uv venv .venv
    uv pip install --python .venv/bin/python robotframework robotframework-tidy pytest
    uv pip install --python .venv/bin/python -e .
    .venv/bin/python -m pytest -q          # harness self-tests (real robot --dryrun and cargo in the loop)

Zero runtime dependencies for the harness itself (stdlib only). Robot
Framework is only needed by the `pytest-robot` gates, in whatever environment
has your target libraries installed (`robot_cmd` / `robot_pythonpath`).
`python-rust` needs `cargo` on `PATH`; it builds in its own target directory
under `.rewrite/` and, by default, `--offline`.

## Usage

    cd /path/to/repo
    rw init --migration pytest-robot    # or python-rust: writes rw.toml and prompts/<migration>/
    rw probe                            # backend smoke test, AND a check that tools are really off
    rw inventory                        # units, contracts, simple/complex with reasons
    rw vectors [--refresh]              # python-rust: the calls recorded from the legacy module
    rw run --label base                 # generate -> gates -> repair; resumable
    rw status                           # verdicts, repairs, tokens, final failing gate
    rw repair --model <stronger>        # escalate stuck units
    rw show <unit>                      # contract + failing events
    rw gates --source X --target Y      # the gates on an existing candidate
    rw land --dest <dir>                # copy done outputs into the tree
    rw keywords --libraries BuiltIn,Collections --out keywords.txt   # pytest-robot: keyword catalogue

A/B a prompt or a model: change `prompts/<migration>/*.md` or pass `--model`,
run with a new `--label`, compare in `rw status`. The prompt hash is in every
ledger row.

`.rewrite/` is the state: `ledger.jsonl` (append-only), `attempts/` (prompt,
reply and candidate of every attempt, file names
`<unit>.<label>.<attempt>.reply.txt|.<suffix>`, so A/B runs keep their
evidence), `out/` (only candidates that passed every gate, which is what
`rw land` copies), and for `python-rust` `vectors/` (the recorded oracle) and
`rust/` + `rust-target/` (scratch crates). `jobs > 1` is safe: each unit runs
on its own copy of the config.

## Migration `pytest-robot`

One pytest/unittest file becomes one Robot Framework suite.

    rw.toml:
    migration = "pytest-robot"
    include = ["tests/**/*.py"]
    golden = ["examples/golden/test_calc.py", "examples/golden/test_calc.robot"]
    keywords_file = "keywords/robot_builtin.txt"   # rw keywords --out ...
    name_transform = "title"       # title | identity
    run_cmd = ["robot", "--log", "NONE", "{file}"]                 # optional behavioural gate
    source_run_cmd = ["pytest", "-q", "{path}"]                    # optional verdict parity

### The oracle

Source contract (Python AST, pytest and unittest): per test, the node id,
markers, fixtures, assertion count, expected literals (constants inside
assert statements and assert calls; the `msg` argument is excluded), expected
exception types (`pytest.raises`, `assertRaises`), setUp/tearDown presence,
and feature flags (parametrize, mocks, async, I/O).

Target contract (Robot parsing model): per test case, tags, the number of
assertion keywords (name matches `should|expect|^fail$|passexecution`, plus
user keywords whose bodies assert, plus a configurable regex for project
keywords like `^verify`), the keyword text, setup/teardown/template presence;
suite-level default/force tags, test setup/teardown, libraries, resources.

Parity rules (errors): every source test has a test case (normalized name,
`title` or `identity` transform); assertion count does not drop; every
expected literal and exception type appears in the test case; non-structural
markers appear as tags; skip -> `robot:skip`; xfail -> `xfail` + `robot:skip`;
no extra test cases (configurable); a suite that refers to the file being migrated
(`calls_legacy_test`), in an import or in any keyword call, because with a behavioural
gate the cheapest way to green is to run the legacy test from Robot. Warnings: dropped class setUp/tearDown.

Then `robot --dryrun` resolves every keyword and import: a hallucinated
keyword is caught here with the exact message (`No keyword with name 'Verify
Login' found.`), which goes straight into the repair prompt. Then, if
configured, the behavioural gate: the migrated suite must pass, and if
`source_run_cmd` is set, both sides must agree on pass/fail. The dryrun does not evaluate Python inside
`Evaluate`: a suite that passed both offline gates failed all 13 of its tests on the real
firmware simulator, so a suite that drives real I/O needs the behavioural gate in the
loop, not only at the end.

Prompt design: pure completion, one file in, one file out; a keyword
catalogue generated from the libraries actually installed, so the model cannot
invent keywords it was not shown; one or two golden pairs; the source contract
in plain text so the model sees what will be checked; repair prompts list the
gate violations verbatim and say "change nothing else".

## Migration `python-rust`

One Python module plus the unit tests that import it become one Rust source
file, implementation and `#[cfg(test)] mod tests` together, because a port is
only accepted together with the tests that pin it.

    rw.toml:
    migration = "python-rust"
    include = ["src/*.py"]                  # the modules to port
    test_include = ["test/**/test_*.py"]    # a test file that imports a module becomes part of its unit
    rust_deps = ["sha2 = \"0.10\""]         # what the port may use
    portable_imports = []                   # third-party Python packages that have a crate
    require_differential = true             # a port with nothing to compare against is not done
    source_pythonpath = ["src"]             # where the legacy module is importable
    source_prelude = ""                     # Python run before importing it (stubs, sys.path fixes)
    vector_extra = true                     # also record generated inputs for functions the tests call
    vector_exclude = []                     # functions the recorder must never call

A module no test imports has no recorded oracle and is skipped, not guessed.

### The oracle

The unit: `discover` pairs a module with every test file that imports it, by
dotted name (`apps.wallets.wallet`, not `wallet`).

Source contract (AST of the module): every function with its parameters and
the module-level names it reads, every class with its attributes, every
module-level constant, the imports, and code defined under import-time
branches. A module is `complex` when it imports MicroPython or hardware
modules, imports a third-party package that has no crate configured, has
async functions, generators, functions that assign module state, or I/O.

Gates, in order:

1. `rust_compile`: `cargo check` on a scratch crate whose `src/lib.rs` is the
   candidate. The compiler's own words, with line and column, become the
   repair prompt (`src/lib.rs:4:29: error[E0308]: mismatched types: expected
   `usize`, found `&str``).
2. `contract`: every function, class and constant of the module has a
   counterpart with the same name; every test is ported as a `#[test] fn` with
   the same name or declared `// rw-omit: <test name>: <reason>` at the top of
   the file (an omission is a reviewable warning, a silent drop is an error);
   a ported test with fewer assert macros than the source is a warning.
3. `rust_test` (needs a clean compile): `cargo test`; each failing test is
   reported with its own panic message.
4. `differential` (needs a clean compile): the recorded calls, replayed.

The recorded calls are the part that makes a port more than "the tests the
model also wrote pass":

- Before anything is generated, the harness harvests every call of the
  module's functions from the test files, with its arguments. An argument
  that is the variable of an enclosing `for n in (1, 4, 8)` loop becomes one
  call per element; keyword and default arguments are resolved to the
  effective positional call. For functions the tests already call, inputs of
  the same shape are generated too (one argument varied at a time).
- Each call is executed against the LEGACY module in a subprocess, twice.
  A call whose two results differ is nondeterministic and excluded; a call
  that raises the same exception both times is kept as "raises". The
  recording is stamped with the legacy commit and the test file hashes and
  stored under `.rewrite/vectors/`. `rw vectors` shows it.
- The model never sees a recorded result, only the count of calls that will be
  replayed.
- After the port compiles, a dispatcher is generated from the port's OWN
  signatures and appended as a child module (so private functions are
  reachable); the same calls are run through it and every result must match
  the legacy one (same value, or error on both sides). A panic in the port is
  a mismatch.

What the dispatcher can drive: integers, floats, bool, `String`/`&str`,
`Vec<u8>`/`&[u8]`, vectors and slices of those, `Option<T>`, tuples, and
returns of those plus `Result<T, E>`, `HashMap<String, T>`/`BTreeMap<String,
T>`. Functions with type generics or variadic arguments, and types outside
this set, are reported as "not driven" in the gate's warnings, never silently
skipped. When nothing can be compared, the gate passes with a "no oracle"
warning, or fails if `require_differential = true`.

## The migration map

One JSON says what of the old repo exists in the new repo, and in which state. It is
generated: every unit the axis configs discover, with what the ledger recorded for
it. The only hand-written input is one annotations file.

    rw map --spec dogfood/map.toml      # regenerate the JSON, print the table
    rw map --check                      # exit 1 when the map contradicts the two repos
    rw map --list stuck                 # one status in detail (--all adds not-started)

    dogfood/map.toml                   source repo, target repo, the axis configs
    dogfood/map-annotations.toml       what a person declares
    dogfood/migration-map.json         generated, never hand-edit

| status | meaning | comes from |
|---|---|---|
| `done` | in the new repo, and verified there | declared; needs a target that exists |
| `generated` | passed every gate of its axis in the harness; not in the new repo | ledger: last verdict `done` |
| `stubbed` | a placeholder is in the new repo | declared; needs a target that exists |
| `stuck` | attempted; the gates still fail | ledger: last verdict `stuck` |
| `blocked` | needs a decision or a person | declared |
| `skipped` | not going to be migrated; the note says why | declared |
| `not-started` | nothing done yet | no verdict, or skipped at discovery (the reason is kept) |

An entry is `legacy` (a path in the old repo, optionally `path::symbol`), a `target`
(where it lives or would land in the new repo), the evidence (every label's verdict,
attempts, the gates that ran, the first failing gate) and notes. A target may also be
a row of the new repo's own spec map (`spec:commands:sign`), so a legacy test or
feature can point at the state, menu or command that replaces it.

What the map says about specter-diy -> specte-rs today:

    axis                    done   generated     stubbed       stuck     blocked     skipped not-started  entries   tests
    module-ports               0           1           0           0           0           0          76       77     120
    tests-to-robot             0           1           0           1           0           0          14       16     115

## Backends

- `opencode`: `opencode serve` message API with every tool switched off by
  name, a `system` field, an explicit `model` and an optional reasoning
  `variant`. Fresh session per call, deleted after. Tested here.
- `copilot`: `copilot -s --no-ask-user --model MODEL --reasoning-effort LEVEL`
  with the prompt on stdin and no `--allow-*` flags; `variant` in rw.toml
  becomes `--reasoning-effort` (`low` for a cheap model). In the CLI's own
  words, "non-interactive mode cannot ask, so it denies tool requests that no
  allow rule approves", so the call degrades to a completion. Flags verified
  against `copilot --help` (GitHub Copilot CLI 1.0.121); there is no Copilot
  login on this host, so the call itself is unexecuted: run `rw probe` once
  before trusting it. Model ids are the ones `/model` lists in an interactive
  session (a November 2026 build listed `gemini-3.8-flash` and
  `mai-code-1.1-flash`, among others). This backend reports no token counts;
  cap a batch with `extra_args = ["--max-ai-credits", "200"]`.
- `openai`: any `/chat/completions` endpoint (`api_key_env` names the env var).
- `mock`: scripted replies; the harness tests run the full loop on it.

### Tools are off by name, and `rw probe` checks it

A pure completion needs the agent's tools disabled. On opencode 1.19.3 an
empty `tools: {}` in the request does NOT do that: it means "no restriction".
Measured: a `glm-5.3-flash` session handed the `rng.py` port made 35 tool
calls (`write`, `bash`, `edit`, `webfetch`), created a file in the workspace,
ran `cargo test` in a scratch crate for six minutes, and only then answered.
The harness now switches every tool off by name in the request (ids from
`GET /experimental/tool?provider=..&model=..`) and in the lean agent config,
fails closed when a reply contains a tool call (`tools` is a ledger field),
and `rw probe` baits the model with a `touch <marker>` request: zero tool
calls and no marker file, or the probe fails. Verified on a lean server and
on a plain one.

### Reasoning effort is not optional for a cheap model

The same model on the same `rng.py` prompt: with the provider's default
reasoning it spent 328 s and its whole 32,000-token output budget thinking
and returned no text; with `variant = "low"` it returned the port in 105 s
(3.9k output tokens).

### Escalation needs a reasoning effort too

`rw repair` redoes a stuck unit from scratch with `escalate_backend`, under the label
`<label>+escalate` or `--as-label`. The same rule applies to the stronger model:
`glm-5.4` at its default reasoning spent the whole 32,000-token output budget thinking
in each of four attempts on `test_with_rpc.py` (422 to 469 s each, 1,738 model-seconds,
185k tokens) and returned no text, so the escalate backend needs a `variant` as well. Two
failed model calls in a row now stop a unit (`stuck`, "model call failed 2 times in a
row): repeating the task after a systematic failure only burns the budget. With
`variant = "low"` the same model answered on every call (51 to 89 s) but did not finish
the unit either: stuck after 4 attempts, 105k tokens, 13 failing tests on each real run.

### Measured

`pytest-robot`, `examples/sample` (3 files, 7 tests, pytest style: plain
functions, a class with one fixture, markers, skip, `pytest.raises`) with
`zai-coding-plan/glm-5.3-flash`, run gate and verdict parity on, `jobs = 2`:
3/3 done on the first attempt, 13.6-13.7k input tokens and 5-9 s per call, 43k
tokens for the whole run. A previous run of the same units with the same
prompt (identical template hash) needed one repair: that completion used `Get
From Dictionary` without `Library Collections`, the dryrun reported `No
keyword with name 'Get From Dictionary' found`, and the repair round added
exactly that import.

`pytest-robot`, specter-diy's simulator tests against the real firmware. The two
integration test files of specter-diy drive the firmware over TCP. `dogfood/simrig.py`
runs the legacy rig (MicroPython simulator plus an isolated bitcoind on regtest) from a
scratch copy of the checkout, and `dogfood/specter-tests.toml` wires it as `run_cmd` and
`source_run_cmd`. Through that rig the legacy files pass (`test_basic.py` 3 passed,
`test_with_rpc.py` 13 passed). `glm-5.3-flash`, `variant = "low"`, `tools = 0` on every
call. Details and frozen expectations are in `spikes/`:

| run | gates | `test_basic.py` (3 tests) | `test_with_rpc.py` (13 tests) |
|---|---|---|---|
| `flash-low` | dryrun + contract | (`flash-low-pkg`) done, 2 attempts | done, 4 attempts; on the simulator 0 of 13 pass |
| `sim-2` | plus the real run with verdict parity | (`sim-1`) done, 3 attempts | stuck, 4 attempts, 97k tokens: 12 failing tests, then 1 |
| `lib-1`, `lib-2` | same, plus a 40-line keyword library over the simulator | done, 2 attempts, 2 `Evaluate` lines instead of 18 | stuck, 4 attempts, 127k tokens: 1 failing test from attempt 1 on |
| `spikes/003` | real run only, repairs starting from the `flash-low` suite | | 13 -> 12 of 13 passing after 3 repairs, no further progress in 2 |
| `sim-2-glm54-low` | same as `sim-2`, the whole unit redone by `glm-5.4` at `variant = "low"` (`rw repair`) | | stuck, 4 attempts, 105k tokens: 13 failing tests on every real run |

- The `flash-low` suite is a real migration that never ran: every test fails on a
  `NameError` inside a user keyword (`Evaluate` without `namespace=`).
- `sim-2` reached 12 of 13 by not migrating. Its last attempt calls the legacy test class
  from Robot (`__import__('test_with_rpc')` plus `Call Method`), which passes because the
  legacy tests pass. The contract gate now rejects that (`calls_legacy_test`).
- `lib-2` and `spikes/003` are real migrations and stop on the same test,
  `test_miniscript` (88 lines in the legacy file): an expected-error pattern that does
  not match the exception (`*Exception*` against `RpcError: non-BIP68-final`), a `bytes`
  used as an object. In `sim-2` the contract rule "must expect the error `Exception`" was
  met by evaluating `1/0`; only the real run showed that the test no longer tests the
  same thing.
- Ordering the model to fix the whole class of mistakes changed nothing: with one
  sentence added to the repair prompt the loop peeled the same names in the same order
  (`spikes/004`: 13, 13, 13, 1 failing tests, as in `spikes/003`).
- A stronger model at a fixed reasoning effort did not do better. `glm-5.4` at `low`
  answered on every call but left 13 tests failing on each of its three real runs
  (`73c5da0a.decode()` after a variable was substituted into an expression, a
  `combinepsbt` call with wrong arguments, a variable `${EMPTY LIST}` that does not
  exist). The cheap model reached 12 of 13 in the same loop. What separates the runs is
  the style of the suite, not the model: the single attempt to 12 of 13 is the keyword
  library (`lib-2`).

`python-rust`, the worked example (`examples/golden-rs`, 2 functions, 6
tests): one 53 s call of `glm-5.3-flash`, 644 output tokens, passed all four
gates first try, 19 recorded calls agreeing. The port chose `fn
top_tags<'a>(tags: &[&'a str], limit: usize) -> Vec<&'a str>`; the dispatcher
followed that signature.

`python-rust`, specter-diy `src/rng.py` (116 lines, 4 functions, 1 class, 16
tests; the TRNG health check of the firmware), `glm-5.3-flash` with
`variant = "low"`:

- inventory: `complex` (`get_random_bytes` and `feed` assign module state,
  `get_trng_bytes` does I/O), run deliberately with `--include-complex`.
- oracle: 34 calls harvested from `test_rng.py`, 41 generated, 67 comparable
  (`_expected_distinct` 38, `_looks_dead` 29), recorded from commit `8eab8c3`
  of the legacy repo.
- result: done in 3 attempts, 150 s of model time, 45k tokens, `tools = 0`
  on every call. First attempt (63 s): `cargo check` clean and contract
  preserved, but the test target did not compile (`RNGError doesn't implement
  Debug`, `downcast_ref` on `Box<dyn BaseError>`); repaired with the
  compiler's messages. Third attempt: all four gates pass, all 16 tests ported
  (none omitted), 67 recorded calls agree with the legacy module. What a
  reader must still review: `get_trng_bytes` panics when no source is
  installed instead of reading the OS entropy (a design choice for firmware),
  and three ported tests carry one assert macro fewer than their Python
  originals (the contract gate lists them as warnings).
- the same unit in the tools-on session before the fix: "done" in one attempt
  after 353 s and 35 tool calls. That artifact also passes the gates, but it
  is not a completion and is not a measurement of the cheap model.

Seven specter-diy modules have tests that import them (`errors`, `rng`,
`helpers`, `platform`, `apps/compatibility`, `apps/wallets/manager`,
`apps/wallets/wallet`): one is simple, six are complex for stated reasons
(embit, lvgl, pyb, ucryptolib, module state). The other 70 source files have
no importing test file, so they have no recorded oracle and are skipped.

## Writing a migration

`rewrite/migration.py` defines the plug-in; the loop never looks at the
target language:

    class Migration:
        name, default_toml
        discover(root, cfg) -> (units, skipped)       what is a unit
        unit_for(cfg, path) -> Unit                   for `rw gates` / `rw show`
        describe(unit) -> str                         the contract shown to the model
        prompt_vars(cfg, unit) / repair_vars(...)     template variables
        fingerprint(cfg) -> str                       prompt inputs outside the templates (ledger hash)
        extract(reply) -> (text | None, reason)       fail-closed artifact extraction
        gates(cfg) -> [Gate]                          `Gate.run(contract, text, cfg) -> GateResult`;
                                                     `requires = "<gate>"` skips it when that gate failed
        prepare(cfg, unit, ledger, label)             hook before the first generation (record the oracle)

Templates live in `rewrite/prompts/<migration>/` (`system.md`, `migrate.md`,
`repair.md`; `{{name}}` placeholders, substituted in one pass).

## Repository layout

    rewrite/migration.py     the plug-in interface, Unit, shared discovery helpers
    rewrite/pytest_robot.py  migration: pytest/unittest -> Robot Framework
    rewrite/python_rust.py   migration: Python module + tests -> Rust
    rewrite/contracts.py     source contract of a test file, Robot contract, parity rules
    rewrite/contracts_py.py  contract of a Python module about to be ported
    rewrite/contracts_rs.py  Rust scanner (no syn), parity between module, tests and port
    rewrite/gates.py         dryrun, contract, robotidy, run gates
    rewrite/rustgates.py     cargo check, port contract, cargo test, differential gates
    rewrite/vectors.py       recorded calls: harvest, legacy shim, dispatcher, replay
    rewrite/rustcrate.py     the scratch cargo crate
    rewrite/pipeline.py      the loop
    rewrite/backends.py      opencode serve, copilot CLI, OpenAI-compatible, mock
    rewrite/ledger.py        JSONL ledger + status summaries
    rewrite/cli.py           `rw`
    rewrite/prompts/<migration>/   templates
    rewrite/keywords/        bundled BuiltIn + Collections catalogue
    examples/golden/         two hand-written pytest -> Robot pairs (few-shot)
    examples/golden-rs/      one hand-written Python -> Rust triple (few-shot, self-test)
    examples/sample/         three pytest files used for the live smoke run
    dogfood/                 configs and state of the real-repo runs (specter-diy)
    tests/                   harness self-tests

## Limits

- Complex units are skipped by default, not migrated. They need their own
  templates, a crate for every imported package, or a stronger model.
- Literal parity (both migrations) is substring-based; it proves the value is
  mentioned, not that it is asserted. Run parity and differential replay are
  the real checks.
- `pytest-robot` maps one source file to one `.robot` file. Resource files,
  `__init__.py` suites and generating a keyword library are not done. Tests
  whose I/O hides behind a helper classify as simple although they need a
  running system; enable `run_cmd` when one is available.
- `python-rust` drives a fixed set of types (listed above); module-level state
  cannot be replayed, so tests that patch it have to be omitted with a reason.
  One module maps to one file; traits, generics and async are not ported for
  the caller, they are only reported.
- `robocop` is not wired as a gate (`robotidy --check` is, opt-in).
