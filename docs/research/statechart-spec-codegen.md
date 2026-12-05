# Statechart spec extraction and code generation: legacy flows -> spec -> Robot tests

Research notes for specte-rs, collected 2026-12-05. Every link was fetched and
read; crates and packages were checked on crates.io / PyPI the same day.
Estimates and inferences are marked.

Goal: recover a machine-readable specification of the legacy UI behaviour from
the existing MicroPython code and its simulator, use it to drive the Rust
implementation and to generate Robot Framework suites.

## 0. What the legacy UI actually is (this decides the extraction method)

Facts from `cryptoadvance/specter-diy` `master`:

- **A screen is an awaitable.** Flows are coroutines: `menuitem = await
  show_screen(Menu(buttons, ...))`. The `await` returns when something calls
  `scr.set_value(value)`; for a menu, the value is the one attached to the
  clicked button ([bip85.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/apps/bip85.py),
  [menu.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/gui/screens/menu.py)).
- **So "the next screen" is a function of the call stack, not of the current
  screen alone.** The same `Prompt` can be followed by different screens
  depending on which flow invoked it. A flat FSM is the wrong model; the
  structure is hierarchical (flows calling sub-flows).
- **The screen vocabulary is finite and small**: 23 concrete screen classes
  under `src/gui/screens/` and `src/apps/` (class definitions in
  [gui/screens](https://github.com/cryptoadvance/specter-diy/tree/master/src/gui/screens)
  and [apps](https://github.com/cryptoadvance/specter-diy/tree/master/src/apps)).
- **Menus are data**: `Menu(buttons=[(value, text, enable, color), ...],
  title=..., note=..., last=(back_value, back_text))`.
- **Size of the surface to extract** (counted in the tree): `src/gui/` 25
  files, 2,671 lines; `src/apps/` 23 files, 3,596 lines; 57
  `await show_screen(` call sites; 14 literal `Menu(` constructions plus
  several menus whose button lists are built at run time
  (`buttons.append(...)` in [specter.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/specter.py));
  9 app modules and packages under `src/apps/`, all built on `BaseApp`, which
  declares a main-menu `button` and host-command `prefixes`
  ([app.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/app.py)).
  Only three have a menu button (`bip85`, `xpubs`, `wallets`); the others are
  reached through host commands, the USB/QR transports, or other flows.
- **The simulator already emits the trace**: on every `load_screen()` and
  `open_popup()`, `TCPGUI` writes `type(scr).__name__` to TCP 8787, and it
  consumes a JSON value per line as the screen's input
  ([tcp_gui.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/gui/tcp_gui.py)).
  Limitation: two `Menu` instances with different titles are the same symbol
  in this trace.

---

## 1. What exists

### 1.1 Statechart standards and formats

- **W3C SCXML** is a Recommendation with normative core constructs
  (`<state>`, `<parallel>`, `<transition>`, `<initial>`, `<final>`, `<onentry>`,
  `<onexit>`, `<history>`), executable content, a data model section with
  three normative data models (Null, ECMAScript, XPath), event I/O processors,
  a normative **"Algorithm for SCXML Interpretation"** (Annex D), and a
  conformance appendix (Annex A)
  ([w3.org/TR/scxml](https://www.w3.org/TR/scxml/)).
- **XState** "uses event-driven programming, state machines, statecharts, and
  the actor model", is "Inspired by the SCXML specification", and has a
  visual editor ([README](https://github.com/statelyai/xstate/blob/main/README.md)).
  `@xstate/scxml` converts SCXML documents into machines
  (`createMachineFromSCXML`), but is experimental and warns: "Imported machines
  use SCXML transition domains, event matching, and document ordering, which
  differ from native XState v6 machines"
  ([README](https://github.com/statelyai/xstate/blob/next/packages/xstate-scxml/README.md)).
- **Stately's model-based testing workflow** (XState Test, beta). `testPaths()`
  "walks the machine's state graph and runs every path it finds";
  `propertyTest()` "generates random sequences and shrinks a failing one to a
  minimal counterexample" ([README](https://github.com/statelyai/xstate/blob/next/packages/xstate-test/README.md)).
  The model-based-testing guide documents the same idea as this research,
  including an agent-assisted path: "A coding agent can draft the first model
  from your tests and requirements. Ask it to list the evidence for each
  transition and flag rules the tests leave open. Review the diagram with
  someone who knows the intended behavior. If the agent only reads the
  implementation, it can copy a bug into the model and make the two agree." It
  also states the limits of coverage: "Transition coverage tells you which
  modeled transitions the tests took. It cannot tell you whether a rule is
  missing or whether every event order or input value works." Its `checkUnhandled`
  option tests events the model rejects: the system must not change state
  ([stately.ai/docs/model-based-testing](https://stately.ai/docs/model-based-testing)).
- **Sismic** (Python statechart interpreter): YAML definitions, "a discrete,
  step-by-step, and fully observable simulation engine", Design by Contract
  ("invariants, pre- and postconditions on states and transitions"), "Runtime
  monitoring of behavioral properties expressed as statecharts", BDD support,
  PlantUML visualisation
  ([README](https://github.com/AlexandreDecan/sismic/blob/master/README.rst),
  [PyPI](https://pypi.org/project/sismic/) 1.6.14).
- **state-machine-cat** (`smcat`): text notation for Harel charts with
  entry/do/exit actions; `-T svg|eps|ps|ps2|dot|smcat|json|ast|scxml|...` and
  `-I smcat|json|scxml`, so SCXML can be read and written
  ([README](https://github.com/sverweij/state-machine-cat/blob/main/README.md)).

### 1.2 Rust crates (versions from crates.io)

| Crate | Version, date | What it is | Fit for specte-rs |
|---|---|---|---|
| `statig` | 0.4.1, 2025-07 | hierarchical state machines; `#![no_std]`, "state machines are defined in ROM and no heap memory allocations"; `#[state_machine(initial = "...")]`, superstates, state-local data, optional async; introspection hooks `before_transition(source, target)` / `after_transition` ([README](https://github.com/mdeloof/statig/blob/main/README.md)) | strongest candidate for the firmware: ROM tables, no heap, trace hooks |
| `rust-fsm` | 0.8.0, 2025-07 | `StateMachineImpl` trait with input alphabet, states, output alphabet, transition function, output function, initial state; `dsl` by default; `diagram` feature "generate Mermaid state diagrams in the doc strings"; `no_std` via `default-features = false` ([README](https://github.com/eugene-babichenko/rust-fsm/blob/master/README.md)) | flat machines only; the Mermaid-in-docs idea is worth copying |
| `hsmc` | 0.6.0, 2026-05 | "Hierarchical state machines (statecharts) with a declarative proc macro" | possible alternative to statig, not evaluated in depth |
| `finny` | 0.3.0, 2026-09 | builder-style FSMs "with compile time transition checks" | flat |
| `scxml` | 0.2.3, 2026-09 | "W3C SCXML statechart library: parse, validate, export, and simulate Harel statecharts"; small project, self-described as passively maintained | host-side tooling only: validation and visualisation of exported specs |
| `xstate-core`, `xstate-statemachine` | 0.1.2, 2026-11-20 | "XState v5 / SCXML statechart engine: machine model, JSON parser, sans-I/O step engine, sync interpreter, snapshots" | two weeks old at the time of writing; too young to depend on |
| `xmachines-runtime` | 6.2.0, 2026-12-03 | "XState v6 semantics in Rust: a port of XState's interpreter and actor runtime; not affiliated with Stately" | days old; watch, do not adopt |
| `statechart` 0.0.8 (2017), `statecharts` 0.1.0 (2021), `sm` 0.9.0 (2019), `dd_statechart` 0.7.0 (2022) | - | dormant | avoid |

### 1.3 Robot Framework as the execution layer

- Robot Framework 7.5.1 (PyPI, 2026-11-02). The User Guide defines "living
  documentation" as acceptance tests that "can be used as an executable
  specification", supports Markdown suites (`.robot.md`), and the
  `<!--- comment -->` block for "hiding technical content from generated HTML
  files" ([User Guide](https://robotframework.org/robotframework/latest/RobotFrameworkUserGuide.html)).
- **A JSON data format exists "targeted more for tool developers than normal
  Robot Framework users"** (`.rbt`), i.e. an official codegen target.
- **Custom parsers** (new in 6.1): `robot --parser MyParser tests.custom`. A
  parser is a module or class with an `EXTENSION` attribute and a mandatory
  `parse(source)` that "must return a `TestSuite` object"; `parse_init` and the
  optional `Parser` base class are available. A parser may also act "as a
  preprocessor"
  ([User Guide, section 4.5](https://robotframework.org/robotframework/latest/RobotFrameworkUserGuide.html)).
  This is the documented plug-in point for "statechart file in, Robot suite
  out".
- Behaviour-driven style: step keywords written with `Given`, `When`, `Then`,
  `And`, `But` are implemented without the prefix ("can be omitted when
  creating keywords").
- `robotframework-gherkin-parser` 0.3.2 (2024-02) executes Gherkin `.feature`
  files with "a slightly modified version of the official Cucumber Gherkin
  Parser", needs "Robotframework 7.0 and above", and is itself plugged in
  through the same option (`robot --parser GherkinParser
  path/to/your/feature/file.feature`)
  ([README](https://github.com/d-biehl/robotframework-gherkin-parser/blob/master/README.md)).
  Gherkin itself: `Feature` / `Rule` / `Example (or Scenario)` / `Given, When,
  Then, And, But` / `Scenario Outline` / `Examples`
  ([reference](https://cucumber.io/docs/gherkin/reference/)).
- `robotframework-datadriver` 1.12.0 (PyPI) for table-driven cases.

### 1.4 Galleries and diagrams made from data

- Storybook test-runner "turns stories into executable tests"
  ([repo](https://github.com/storybookjs/test-runner)).
- `embedded-graphics-simulator` can render a frame and exit without a window:
  `EG_SIMULATOR_DUMP=screenshot.png` exports the first frame; SDL2 can be
  disabled with `default-features = false`
  ([docs.rs](https://docs.rs/embedded-graphics-simulator/latest/embedded_graphics_simulator/)).
- `rust-fsm`'s `diagram` feature puts a Mermaid diagram into rustdoc.

---

## 2. What they do well

1. **SCXML** defines the semantics once (algorithm, legal configurations) so
   that tools can exchange charts. It is the only statechart format with a
   normative interpreter description among the sources.
2. **XState Test** keeps model and system under test strictly separate and
   connects them with two functions: one that drives (`sut`), one that reads
   the observable (`read()`, compared with `projectModel(snapshot)`). Tests
   start from a reset state for every path.
3. **Stately's agent workflow** demands evidence per transition and a human
   review of the diagram, and states the two failure modes plainly: missing
   rules are invisible to coverage, and a model written from the code copies
   the code's bugs.
4. **Sismic** treats properties as statecharts and monitors them at runtime:
   a security property ("no secret screen before PIN") is itself a small chart.
5. **statig** gives a `no_std`, ROM-resident machine with transition hooks,
   which is exactly what a firmware needs to emit a trace comparable with the
   legacy simulator's.
6. **Robot Framework** has two sanctioned entry points for generated content
   (JSON data format, custom parsers) and a built-in prefix convention, so the
   choice between Gherkin syntax and plain keywords is cosmetic.
7. **smcat** proves that one text source can render to SVG, JSON and SCXML,
   which makes it a cheap review artifact for a spec.

---

## 3. What to steal

- XState Test's shape: **spec file is the single source**; generated from it
  are Robot suites (transition coverage paths), a diagram, and an invariants
  chart. The Rust firmware is never generated from it in v1; it is checked
  against it.
- Stately's rule: every transition in the spec carries **evidence**
  (`file:line` in the legacy source, or a recorded trace id), and anything
  without evidence is listed as "open", not guessed.
- SCXML's distinctions: **hierarchical states with entry/exit** and a
  normative eventless-transition loop. Legacy "back" is a return from the
  coroutine to the caller, which then re-enters its own state; model it as a
  transition to the parent with an outcome (SCXML `history` is the closest
  standard construct). Use these as the semantic checklist for the Rust
  implementation even if SCXML is only an export format.
- Sismic's **property charts**: write the security invariants as charts and
  check every recorded trace (legacy and Rust) against them.
- Robot Framework's **custom parser**: a `SpecterChartParser` with
  `EXTENSION = '.chart.json'` turns each spec file into a suite without a
  separate code-generation step; a plain generator to `.robot` files remains
  possible for reviewing diffs.
- `rust-fsm`'s **diagram in docs**: export Mermaid into the Rust module docs
  so the implementation and its chart are read together.

---

## 4. What to avoid

- **Making SCXML the canonical format.** `@xstate/scxml` itself warns that
  imported machines behave differently from native ones. Keep an own JSON
  schema as the source and treat SCXML as an export.
- **A flat state machine.** With 57 `await show_screen(...)` sites and shared
  prompts, a flat model needs one state per (screen, call site) and explodes.
- **Trusting the class-name trace for menus.** It cannot tell a wallet menu
  from the settings menu. Record titles and button labels too.
- **An extractor that only reads code**, or one that only replays happy-path
  traces. The first copies mistakes and misses data-dependent menus; the second
  never sees untaken branches. Use both and reconcile.
- **Dropping legacy quirks as "obviously bugs".** The acceptance bar is
  parity; a suspected bug gets a ledger row and a decision, not a silent fix.
- **Adopting week-old crates** (`xstate-core`, `xmachines-runtime`) for
  firmware. They are useful as references for semantics, not as dependencies.
- **Writing Robot suites by hand per flow.** They would drift from the spec
  within weeks.

---

## 5. Proposed pipeline

### 5.1 Spec format (JSON, versioned)

```
{
  "version": 1,
  "source": {"repo": "cryptoadvance/specter-diy", "commit": "<sha>"},
  "states": [
    {"id": "bip85.menu", "kind": "composite", "screen": "Menu",
     "title": "What do you want to derive?",
     "evidence": ["src/apps/bip85.py:79-86"],
     "buttons": [{"value": null, "label": "Mnemonics", "role": "header"},
                 {"value": 0, "label": "12-word mnemonic"},
                 {"value": 1, "label": "18-word mnemonic"},
                 {"value": 2, "label": "24-word mnemonic"}]},
    {"id": "bip85.index", "kind": "atomic", "screen": "NumericScreen",
     "title": "Enter derivation index",
     "evidence": ["src/apps/bip85.py:93-95"]}
  ],
  "transitions": [
    {"from": "bip85.menu", "on": {"set_value": 255}, "to": "main.menu",
     "evidence": ["src/apps/bip85.py:82", "src/apps/bip85.py:90-91"]},
    {"from": "bip85.menu", "on": {"set_value": {"in": [0, 1, 2, 3, 4, 5]}},
     "to": "bip85.index", "evidence": ["src/apps/bip85.py:93-95"]},
    {"from": "bip85.index", "on": {"set_value": null}, "to": "bip85.menu",
     "evidence": ["src/apps/bip85.py:96-97"]}
  ],
  "invariants": ["no.secret_screen.before_unlock"]
}
```

The snippet is the real BIP-85 flow: the menu's back button is
`last=(255, None)` and `menuitem == 255` ends the app; `NumericScreen`
returning `None` makes the flow return `True`, i.e. "stay in the menu"
([bip85.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/apps/bip85.py)).

Rules: a transition exists only with evidence; `on` is the value passed to
`set_value`; `to` may be a composite state; `effects` lists host-protocol
commands and replies observed on the path.

### 5.2 Extraction, in order of confidence

| Step | Input | Output | Tool | Confidence |
|---|---|---|---|---|
| E1 static menu harvest | Python AST of `src/gui`, `src/apps`, `src/specter.py` | every literal `Menu(...)`: title, note, button values and labels; every `await show_screen(` site with the enclosing function and its `if` branches on the resolved value | Python `ast` script (about 150 lines) | exact for literal menus (14 sites + static lists) |
| E2 dynamic trace harvest | stories replayed on the legacy simulator | JSONL: GUI values in, screen names out, host traffic, timestamps; plus a menu snapshot (title, button labels) via a non-invasive wrapper around `Menu.__init__` in the simulator | existing `TCPSocket` + a 30-line subclass of `TCPGUI` | exact for executed paths |
| E3 reconcile | E1 + E2 | transitions with both evidences marked `confirmed`; menu buttons never chosen in any trace marked `untested`; trace transitions without static site marked `dynamic` | script | - |
| E4 model assembly | reconciled transitions | hierarchical spec JSON: each `async def menu` flow is a composite state; nested flows become child states; back buttons become transitions to the caller's state with an outcome | script plus review | medium; needs human review per app |
| E5 conformance check | spec JSON + all recorded traces | every trace must be accepted by the chart; violations reported | host-side chart walker | high |

E1 and E2 are independent; where they agree the transition is certain. The
agent's role (per Stately) is to draft E4 and to list open rules, never to
invent transitions.

Effort estimate: E1 two days, E2 one day for the hook plus half a day per app
for stories (9 apps), E3-E5 two to three days. First useful output after about
a week.

### 5.3 Consumers of the spec

| Consumer | Mechanism | Verified building block |
|---|---|---|
| Robot suites | `robot --parser SpecterChartParser` reads `.chart.json` files; for each state, a "reach state" path; for each transition, a "send value, expect screen" case | RF Parser interface, `TestSuite` API |
| Robot keywords | Python library wrapping the controllers: `Start From <state>`, `Choose <value>`, `Expect Screen <id>`, `Screen Trace Should Match Recording` | static library API ("module or a class with functions/methods which map directly to keyword names") |
| Diagram for review | spec -> Mermaid (docs) and -> SCXML (tools) | `smcat -I json -T scxml`, `scxml` crate validation |
| Wireframes | spec -> boxes and labels rendered with `embedded-graphics-simulator`, `EG_SIMULATOR_DUMP` per state | headless, no SDL2 |
| Firmware trace | Rust emits `state_id` on every transition on TCP 8787, same framing as the legacy `TCPGUI` | `statig` `after_transition` hooks or an explicit state id |
| Security properties | property charts checked against every trace from both builds | Sismic-style monitoring, re-implemented as a small walker |

### 5.4 Mapping table (legacy concept -> spec -> Rust)

| Legacy | Spec | Rust |
|---|---|---|
| screen class | `screen` field on a state | view struct |
| `Menu(buttons=[(value, text)])` | `buttons[]` on a composite state | a menu view built from a const table |
| `await show_screen(x)` | transition into child state `x`, resumable | state entry; result delivered as the next event's payload |
| `set_value(v)` | event `{set_value: v}` | `Event::Value(v)` |
| return from flow to caller | transition to parent with outcome | `Outcome::Transition` to the parent state |
| `last=(255, None)` back button (15 call sites) | transition to the caller's state | return from the flow; the caller re-enters its own menu state |
| host command prefixes | `effects` | protocol dispatcher |

---

## Steal these five

1. **Stately's "evidence per transition, flag open rules, review with a human"**
   -> **spec extractor**. The extractor emits transitions only with a static
   site or a recorded trace as evidence and a separate `open` list; nothing
   inferred.
2. **Robot Framework Parser interface + JSON data format** -> **Robot driver**.
   A `SpecterChartParser` (`EXTENSION = '.chart.json'`) turns spec files into
   suites directly; the keyword library drives any target through one
   controller interface.
3. **XState Test's `sut` / `read()` / `projectModel` split** -> **Robot driver**
   + **CI gate**. Every generated case resets the target, drives one path, and
   compares the observed screen trace with the model; coverage of confirmed
   transitions is reported per run and gated.
4. **SCXML hierarchy and `history`, rendered with smcat / Mermaid** ->
   **wireframe renderer**. Each spec file renders to a review diagram and to
   one wireframe PNG per state (title, note, buttons, QR box) through
   `embedded-graphics-simulator` with `EG_SIMULATOR_DUMP`.
5. **Sismic property charts** -> **CI gate**. Security invariants are small
   charts checked against every trace recorded from the legacy and the Rust
   build; a violation fails the run.

## Open questions

- Which is the parity target for flows: upstream `master` only, or also the
  fork's `feature/hil` test console behaviour?
- The class-name trace cannot distinguish menus. Is adding a non-invasive
  title/button log to the legacy simulator acceptable (it changes only the
  test harness, not the firmware), or must extraction rely on E1 alone for
  menu identity?
- Which Rust state-machine approach should the firmware use: `statig`,
  `hsmc`, `rust-fsm`, or a hand-written enum with an explicit state id? The
  spec is independent of this choice; the trace hook is the only requirement.
- Should generated Robot cases cover every confirmed transition (transition
  coverage), every button of every menu (including untested ones), or every
  path up to length N? The combinatorics differ by orders of magnitude.
- Is Gherkin syntax wanted at all, given that Robot Framework already accepts
  `Given/When/Then` prefixes and has an official parser API?
- How are data-dependent menus (wallet lists, policy lists) represented: as
  parameterised states with an `items` binding, or flattened per fixture?
- What is the review workflow for the spec JSON: PR diff plus diagram, or a
  rendered gallery? Who signs off?
- Does the spec need timing (animation, loader screens), or are those treated
  as unobservable and excluded in the ledger?
