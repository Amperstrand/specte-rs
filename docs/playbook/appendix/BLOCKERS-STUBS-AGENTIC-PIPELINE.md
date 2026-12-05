# Blockers, stubs and the agentic pipeline

Date: 2026-12-05. Companion to `FEASIBILITY-REPORT.md` and `ROADMAP.md`. Read-only research;
nothing in this note was created in any repository.

## 0. Two findings that change the plan

1. **The idea you describe is already being built** by the specte-rs lane in
   `/root/rewrite/specte-rs` (files dated 09:23-10:53 today). It already has:
   - a JSON spec: `theme.json` (480x800, colours, Roboto 12/16/22/28 + mono, layout constants),
     `screens.json` (widget templates with boxes), `menus.json`, `flows/{core,host,wallets,keys}.json`
     (4 statecharts, 246 transitions, 18 host commands), `stories/legacy_v1.json` (15 stories as
     `expect` / `action` steps), `legacy/inventory.json` (77 modules), `legacy/strings.json` (914 strings);
   - `validate_spec.py` (integrity + story replay through the spec model: "the TDD anchor"),
     `gen_robot.py` (stories -> Robot suites, generated, never hand-edited), `render_wireframes.py`
     (one SVG per screen state, HTML gallery, Mermaid state diagram);
   - `legacy_sim/trace_sim.py`: runs the **unmodified** legacy simulator and injects a structured
     snapshot protocol at runtime (screen id, title, note, button labels, widget boxes over TCP 8787);
   - `python/specter_harness`: one Robot vocabulary (`start_device`, `click_button`, `enter_pin`,
     `device_should_show`, `host_request_should_return`, `screenshot_should_match_baseline`, ...)
     with the target chosen by `SPECTER_TARGET:spec|legacy_sim`.

   So my earlier RF roadmap is partly superseded. The remaining work is: extend that, add the Rust
   target behind stubs, and generalise the prompts. Two items of my roadmap survive unchanged:
   test-bed repair (RF-1) and the board target (RF-7).

2. **The board is already enabled in Rust, in-house.** Verified:

| Capability | In-house repo | Facts |
|---|---|---|
| Display + SDRAM | `embassy-stm32f469i-disco` (async BSP) | features `display` (DSI/LTDC via `embedded-display-controller`, SDRAM via `stm32-fmc`, panels `nt35510` and `otm8009a`), `touch` (FT6X06 over I2C) |
| Display, sync alternative | `stm32f469i-disc` 0.3.1 (crates.io) | stm32f4xx-hal style, features `usb_fs`, `framebuffer` |
| QR reader | `gm65-scanner` | no_std driver for GM65 modules; the Specter shield uses the **GROW GM65-S** (`docs/shield.md`). 149 unit tests, F469 firmware with QR display and USB CDC, `tools/hil` |
| Smartcard | `ccid-firmware-rs` | F469 USB CCID firmware; README lists "STM32F469-DISCO / Specter DIY Shield Lite contact slot, T=0/T=1 + PIN" as primary; crates `card-interface`, `ccid-protocol`, `ccid-pcsc-host` |
| Full application precedent | `micronuts` | F469I hardware wallet in Rust: embassy-stm32 (`stm32f469ni`), embassy-usb, embedded-graphics, `qrcodegen-no-heap`, gm65-scanner; **`micronuts-app` = one application core shared by firmware and simulator**; `micronuts-satocash` = JavaCard client |
| Shared utilities | `amp-embedded-common` | DWT watchdog with a host-buildable test double |
| Linux-host executor | `embassy-executor-linux-fix` | embassy-executor patched to run on the Linux host |
| Prompt-methodology precedent | `app-reversing-toolkit` | "Target-agnostic methodology, prompts, and tools" - the house pattern for what you ask for below |

## 1. Blockers and challenges, with solutions

### A. Environment and process

| # | Blocker | Why it bites | Solution |
|---|---|---|---|
| A1 | Fixed simulator ports; foreign service on 8787 | The unix port silently moves to the next free port, so a harness connects to the wrong service. This is the likely cause of the lane's hung runs. | Always run under a network namespace (`tools/netns-exec` exists); add a protocol handshake before the first test; longer term a port override in the Amperstrand f469-disco fork. |
| A2 | Leaked simulators | 3 `trace_sim.py` processes from the other lane are running now (PIDs 3424507, 3426299, 3456079, 77-84 min old). | Process-group teardown in `stop_device` plus an atexit hook; report leftovers to the owning lane, never kill them. |
| A3 | Legacy test-bed | Integration runner loader broken on Python 3.12; BDB wallet removed in Core >= 28; `prepare_rpc()` mutates whatever node it finds. | Fixed loader, disposable `bitcoind` per run, skip rule, random RPC password. |
| A4 | Bench access | One F469, exclusive with the Javacard dev loop and ccid roles; no CI runner on ai-legion. | Board sessions stay by-hand and owner-triggered; agent prepares everything else. |
| A5 | Two lanes on one problem | This session and the specte-rs lane produced overlapping plans. | specte-rs is the home; this session contributes test-bed repair, the board target and the licence/Stub decisions. |
| A6 | Harness mid-refactor | Prompt templates and catalogue paths moved during this session. | Pin a harness commit before depending on it. |

### B. Specification and oracle

| # | Challenge | Why it bites | Solution |
|---|---|---|---|
| B1 | No approved story catalogue | 15 stories exist; my draft has 113 candidates. Stories read out of code say what *is*, not what users need. | Two-source reconciliation (docs/issues vs flows); owner reviews in batches with a generated diff view. |
| B2 | **Minimal-human-time trick** | Reviewing stories is the biggest human cost. | **The legacy simulator is the automatic approver.** An agent-written story is accepted as true about legacy when `legacy_sim` passes it. Humans only see stories legacy fails (bug or wrong story). |
| B3 | Legacy bugs become spec | Mirroring encodes bugs (fork issue #8). | Parity ledger with a verdict per behaviour: mirror / fix / out of scope. Agent pre-fills; owner decides disputes only. |
| B4 | Passing tests do not prove identical behaviour | A suite only checks what it asserts. | Coverage over all 246 transitions and every button of every menu, bounded path walk through the spec model, mutation testing (flip each `expect`, test must fail), random differential traces legacy vs Rust. |
| B5 | Signature determinism | Board uses the hardware RNG. | Byte-exact vectors only in the simulator with a seeded RNG; on the board verify signatures instead of comparing bytes. |
| B6 | Time-dependent behaviour | PIN lockout timers, delays, animations. | Virtual clock in the host build; assert ordering, not wall-clock. |
| B7 | CPython-with-stubs vs MicroPython | They can disagree. | MicroPython simulator is the oracle; CPython tier is a fast smoke only. |
| B8 | Scope unknowns | Liquid/PSET, taproot aux bytes, BIP-322, blinding keys. | Ledger rows; default "mirror legacy", mark optional crates. |

### C. Observation

| # | Challenge | Why it bites | Solution |
|---|---|---|---|
| C1 | Legacy simulator is blind | `TCPGUI` emits class names only; LVGL `get_child` segfaults in this build. | Use the lane's runtime tracer protocol as **the** device protocol for every target. |
| C2 | Pixel identity is not available cheaply | Legacy renders with an old LVGL generation (per the tracer notes); the Rust `lvgl` crate (0.6.2) binds LVGL 9; LVGL-on-SDL and LVGL-on-LTDC may not blend identically (the lane's own open question). | Define "identical" as a ladder (section 4). Pixel similarity is reported, structural identity is the gate. Pixel-identical would mean linking legacy LVGL C code - an owner decision. |
| C3 | Reading the real screen | No framebuffer access in the simulator; on the board `TEST_FB_DUMP` exists for legacy firmware; OpenOCD throughput and tearing are unmeasured. | Rust firmware implements the same dump command from the non-scanning buffer; measure once on the board. |
| C4 | Injecting touch on the board | REPL injection conflicts with the GUI loop (fork issue #28). | Firmware-owned test console on the UART VCP, same JSON protocol; click by label. |
| C5 | Physical inputs | SD insert, card swap, GM65 scan, USB cable. | Virtual peripherals behind the protocol for 95% of tests; a short manual checklist for the physical variants in board sessions. |
| C6 | Camera as oracle | Moire, glare, perspective, focus drift, rolling shutter; slow. | Camera is evidence and physical sanity, not the gate (section 5). |
| C7 | Widget identity | Two menus with the same class name. | Already solved by the tracer's per-screen registries. |

### D. The Rust target

| # | Blocker | Why it bites | Solution |
|---|---|---|---|
| D1 | **Licence of the Rust firmware** | `ccid-firmware-rs` is GPL-2.0-or-later; linking its smartcard layer makes the firmware GPL. `embassy-stm32f469i-disco`, `amp-embedded-common` and `app-reversing-toolkit` have **no licence file**; `ccid-firmware-rs` shows as undetected on GitHub. Everything else is 0BSD/MIT/Apache; upstream Specter is MIT. | Owner decision: GPL firmware, or a permissive ISO 7816 layer (the `iso7816` crate 0.2.3 is permissive). Add licence files first. |
| D2 | UI stack | Pixel identity vs in-house precedent. | embedded-graphics 0.8.2 + embedded-text 0.7.3 (gm65-scanner, micronuts pattern) for v1. |
| D3 | USB mass storage (SD over USB) | `embassy-usb` 0.6.0 has no MSC feature; `usbd-mass-storage` is 0.1.0. | Stub in v1; implement late. |
| D4 | Wallet crates on a Cortex-M4 | `bitcoin`/`miniscript` with a heap, large PSBT buffers: unproven on target. | Prove logic on the host first; allocator in SDRAM; measure the largest PSBT before committing. |
| D5 | Stub leakage | A fake that ships is a vulnerability. | Fakes in separate `*-fake` crates behind `hal` traits; release build fails if any fake feature is on. |
| D6 | Build and debug | Release builds are heavy; on-target tracing needed. | `heavy` for release builds; defmt/RTT; flash through labgrid; verify the ccid restore after every session. |

### E. Agentic process

| # | Challenge | Why it bites | Solution |
|---|---|---|---|
| E1 | Agent drift in long loops | Hallucinated keywords, language drift, self-approval. | Every step ends in a machine-checked artifact; nothing is "done" on prose. English only. |
| E2 | Agent writes tests that restate the code | Tautologies. | Stories come from user-visible strings and docs, are replayed through the spec model, then confirmed by the legacy run; an adversary prompt adds negative cases; mutation testing measures sensitivity. |
| E3 | User-visible text re-typed by the model | Typos become "identical" screens. | The Rust UI consumes generated constants from `strings.json`; tests compare string ids. |
| E4 | Spec goes stale | Upstream moved from 115 to 162 tests since the fork base. | Deterministic extractors, regenerate and `--check` in every run. |
| E5 | External repositories | devtools, playground, rf-mcp, SeedSigner are outside Amperstrand. | Read-only, pin commits, no upstream posts without sign-off. |
| E6 | Human time | The constraint you named. | Section 6: seven touchpoints, everything else gates. |

## 2. Stub map: what to fake, how, and what it becomes

Rule: **one protocol, two builds.** The same application core is compiled into a host binary
(speaks the tracer protocol over TCP, uses fakes) and the board firmware (uses real drivers).
One Robot suite runs on both via `SPECTER_TARGET`. Every test carries dependency tags
(`dep-crypto`, `dep-ui`, `dep-usb`, `dep-sd`, `dep-card`, `dep-qr`, `dep-rng`), so a build that
still fakes a capability simply excludes those tests instead of failing them.

| Capability | Fake (v1, host build) | Real (board) | Verified crates |
|---|---|---|---|
| Crypto primitives (hash, AES, ECDSA, Schnorr) | `VectorCrypto`: returns recorded legacy outputs keyed by request hash. An unrecorded request is a **hard error**, never a default. | Real crates | `bitcoin` 0.32, `miniscript` 13.2, `secp256k1` 0.33 or `k256` 0.14 (in-house use), `sha2` 0.11, `aes` 0.9, `hmac` 0.13 |
| Keys (BIP-39, BIP-32, BIP-85) | same `VectorCrypto` | Real crates | `bip39` 3.0, `bip32` 0.6 |
| Entropy | Seeded deterministic RNG, seed recorded in the trace | Hardware TRNG | `embassy-stm32` 0.6 (`stm32f469ni`), `rand_core` |
| Clock | Virtual clock | Real timers | `embassy-time` 0.5.1 |
| Display | RGB565 buffer in host memory -> PNG + widget registry snapshot | DSI/LTDC + SDRAM | `embassy-stm32f469i-disco` `display`; `stm32-fmc` 0.4, `embedded-display-controller` 0.2, `nt35510`, `otm8009a`; sync alternative `stm32f469i-disc` 0.3.1 |
| Rendering | same code on both | same | `embedded-graphics` 0.8.2, `embedded-text` 0.7.3 (Roboto set from `theme.json`) |
| Touch | Protocol `click` by label | FT6X06 over I2C | BSP `touch`; `ft6x06-rs` |
| QR display | Not faked: works in no_std from day one | same | `qrcodegen-no-heap` 1.8.1 (in-house use), `ur` 0.5.2, `bbqr` 0.6.0 |
| QR reader | `FakeGm65`: feeds payloads as serial lines | GM65-S over UART | `gm65-scanner` (in-house) |
| USB host link | TCP or pty line channel with legacy framing | USB CDC | `embassy-usb` 0.6 + embassy-usb-synopsys-otg (in-house use), or `usb-device` 0.3.3 + `usbd-serial` 0.2.2 |
| USB mass storage | None in v1 | MSC class | `usbd-mass-storage` 0.1.0 (immature) - late |
| SD card | Host directory, optionally a FAT image | SDMMC + FAT | `embedded-sdmmc` 0.10.0 (needs a block-device adapter) |
| QSPI flash (wallets, settings, labels) | Host directory | QSPI NOR | `embedded-storage` 0.3.2, `sequential-storage` 8.0.2; keep the MicroPython file layout |
| Smartcard | vpcd virtual card running the real applets (the fork already has this tier), or an APDU transcript | USART ISO 7816 T=0/T=1 | `ccid-firmware-rs` layer (GPL, see D1), `iso7816` 0.2.3; host side `ccid-pcsc-host` |
| Test console / observation | The host build *is* the console | USART VCP speaking the tracer protocol, plus framebuffer dump | `embedded-io` 0.7.1 |
| Battery, LED, power | Constants | ADC / GPIO | `embassy-stm32` |

What "stub the crypto first" should and should not mean:

- **Do not** stub crypto with tautologies in the tests. The existing native tier passes with
  `ecdsa_verify -> True`, which verifies nothing.
- **Do** use `VectorCrypto` as scaffolding: it lets UI, menus, flows and host framing get built and
  tested on day one against *recorded legacy answers*.
- Switch to the real crates before any story that checks an xpub, address or signature. About half
  of the stories (wallets, signing, messages, BIP-85, blinding keys) depend on them. On the host the
  real crates cost nothing, so the crypto-stub period can be days, not weeks.
- The flip is one line (which crypto implementation the host build links) and zero test changes.

Workspace shape (the micronuts pattern):

```
specter-core      wallet logic, descriptors, PSBT, signing policy (no I/O)
specter-ui        screens + menus + state machine; renders into a DrawTarget; emits snapshots
specter-hal       hardware traits
specter-hal-fake  host fakes (never in a release build)
specter-hal-f469  board drivers (the right-hand column above)
specter-sim       host binary: app core + fakes + tracer protocol over TCP
specter-fw        board binary: app core + f469 drivers + VCP console
```

## 3. The pipeline, target-agnostic

```
 0 Scout        -> project.yaml      how to launch, inject, observe, build, test; story sources
 1 Extract      -> spec/legacy/*     deterministic scripts where possible (inventory, strings)
 2 Story mine   -> stories/*.json    agent writes expect/action steps; validate_spec replays them
 3 Confirm      -> legacy run        legacy_sim must pass the story, else it goes to the dispute queue
 4 Generate     -> *.robot           deterministic (gen_robot.py) + adversary scenarios
 5 Scaffold     -> Rust/TS workspace screens from screens.json, menus -> state machine, strings -> constants
 6 Converge     -> green on rust_sim repair loop; mutation gate; differential traces vs legacy_sim
 7 Bring-up     -> green on board    one real driver at a time, by-hand session, camera evidence
```

Steps 0, 2, 5, 6 and the adversary part of 4 are LLM work; 1, the main part of 4, and all gates are
scripts. Steps 0-4 are identical for any project; step 5 depends on the chosen target language;
step 7 depends on the hardware.

### Prompts (skeletons; each ends in a file that a script validates)

**0 Scout**

```
You are surveying a repository to make it testable through a device protocol. Read only.
Produce project.yaml with: launch (how to run each build: host, simulator, device), inputs
(every user or host input and the channel it arrives on), observation (everything a user can
see or a host can read, and how to capture it), storage (what persists, where), build and test
commands, story sources (docs, UI code, issues), constraints (licences, hardware, secrets).
For every field cite file:line. Write "UNKNOWN" rather than guessing.
```

**2 Story Miner**

```
Write user stories as JSON for the device described in spec/. A story is: id, title, setup
(state and variables), steps. A step is either {expect: screen, title, note, buttons} or
{action: pin|click|type|host|..., value}.
Rules: use only screen ids from screens.json and button labels from strings.json; cover the
normal path, then cancel/back, malformed input, locked device, and persistence after restart.
Never describe internals; only what a user sees or a host receives. Output stories/*.json.
Then run validate_spec.py and fix every story it rejects. Finish with the validator output.
```

**2b Adversary**

```
For each story in stories/*.json add the cases its author avoided: empty and maximum-length
input, wrong PIN one attempt before lockout, interrupted action, unsupported command, file
missing, card removed mid-operation. Each case must be a story the device can either accept or
reject visibly. Do not invent screens; if the expected screen is unknown, write expect:
"error" and mark the story "needs-confirmation". Run them against legacy_sim and keep only
stories that pass; list the failures for human review.
```

**5 Scaffold**

```
Generate the target workspace from spec/ only. Screens: one module per entry in screens.json,
layout from theme.json, text from generated string constants (never retype user-visible text).
Menus: a state machine with one state per menus.json entry and one transition per row in
flows/*.json; every transition emits a snapshot through the trace hook. Hardware: behind the
traits in hal/; the fake build must compile and pass the suite with dep-* tests excluded.
Report: generated files, validator output, robot result, list of spec gaps as UNKNOWN rows.
```

**6 Repair loop**

```
The suite failed on target X. For each failure: reproduce, classify as (a) implementation bug,
(b) spec gap, (c) flaky observation. Fix (a) in code. For (b) do not edit the spec unless the
legacy target shows the same behaviour; otherwise add the case to the dispute queue. For (c)
fix the settle/poll in the driver, never the assertion. Re-run until green or three
consecutive loops without progress; then stop and report. Never weaken or delete an assertion.
```

**7 Evidence curator**

```
Assemble the evidence pack for milestone M: merged rebot report, per-story coverage, the parity
ledger rows decided in this milestone, screenshots (framebuffer dumps and camera), the commands
that were run, and every skip with its reason. Claims only from files in this run. English.
```

Why these keep humans out of the loop: every prompt ends in a validator or a test run; the
legacy system arbitrates agent-written stories; the model never retypes user-visible text;
assertions can only be changed by a human decision.

### Reuse on another project (SeedSigner checked read-only)

SeedSigner: Python, MIT, default branch `dev`, Raspberry Pi Zero + LCD hat + camera, input by
camera only; `tests/` already has about 30 files including flow tests and a screenshot generator.

| Piece | Specter | SeedSigner | Reusable? |
|---|---|---|---|
| Story schema, validators, Robot generator | yes | same | yes, unchanged |
| Device protocol (snapshot / commands) | tracer over TCP | adapter over its existing renderer and input emulation | yes |
| Scout / Story / Adversary / Repair prompts | yes | same | yes |
| Extractors | LVGL widget registry | its view classes | per project |
| Host build of the new implementation | Rust host binary | whatever the target is | per target |

A second target is the proof that the skill is target-agnostic; without it the prompts will
silently assume Specter.

## 4. What "identical" means (acceptance ladder)

| Level | Compared | Gate? |
|---|---|---|
| L0 protocol | host command in -> exact response bytes | yes, exact |
| L1 structure | screen id, title, note, button labels and order | yes, exact |
| L2 geometry | widget boxes | yes, with tolerance |
| L3 pixels | framebuffer vs baseline (separate baselines for simulator and board) | reported now, gate later |
| L4 physical | camera photo vs the firmware's own framebuffer dump | evidence only |

Owner direction (2026-12-05): pixels are **not** a requirement; the structure is. L2 stays as a
tolerance check, L3 is dropped as a goal, L4 stays physical sanity only.

## 5. Computer vision (the phone camera)

Useful, with one rule: the camera must be compared against **what the firmware says it drew**,
not against simulator goldens. That makes it a check of the physical chain (panel, orientation,
brightness, dead pixels, bezel) and removes the simulator-vs-panel colour question.

- Rig: the existing `f469-specter-film` seat already has an S20 filming the screen; capture path to
  be confirmed from the labgrid exporter. Lock exposure and focus.
- Pipeline: four corner markers -> perspective correction -> OCR (`rapidocr-onnxruntime` 1.4.4 or
  `pytesseract`) compared with the L1 expectation -> perceptual hash / structural similarity
  against the framebuffer dump (`opencv-python-headless` 5.1.0, `pillow` 13.0.0, all verified on PyPI).
- Robot keyword: `panel_should_match_framebuffer`.
- Precedent in-house: labgrid-driven phone testing over adb (`phone-hil-handoff.md`), Kotlin app
  experience (`fipsdroid`).
- Not used for: functional gates (slow, non-deterministic), or anything the framebuffer dump
  already proves.

## 6. Human touchpoints (everything else is gates)

| Touchpoint | What you decide | Cadence |
|---|---|---|
| 1 Scope and parity target | which ref, GPL or permissive, UI stack, Liquid scope | once |
| 2 Story disputes | stories legacy fails: bug or wrong story | batches, agent pre-filled |
| 3 Ledger disputes | mirror / fix / out of scope | batches |
| 4 Board sessions | trigger, physical swaps, watch the restore | per bring-up step |
| 5 Milestone sign-off | evidence pack | per milestone |
| 6 External contact | none planned | - |
| 7 Budget | token spend check | weekly |

## 7. Estimates

- Tokens for specter-diy end to end (stories, scaffold, convergence, bring-up): roughly
  40-100 million. At typical budget-model list prices that is consistent with "a couple of hundred
  dollars"; I have not priced your plan.
- Time, fully agentic with the touchpoints above: stories for the full catalogue 1-2 weeks; Rust
  simulator convergence 3-6 weeks; board bring-up 2-4 weeks including sessions.
- The earlier "a thousand tokens" figure would not pay for a single harness call.

## 8. Decisions for the owner

Taken 2026-12-05: permissive licence for everything; structure must be preserved, pixels need not;
the UI toolkit is free to be whatever the ecosystem does best.

Still open:

1. Confirm specte-rs as the single home; retire the overlapping parts of my RF roadmap.
2. Who clears the three leaked simulator processes (they belong to the specte-rs lane).
3. Whether the shared pieces below go into the existing homes (recommended) or a new repository.
4. Whether SeedSigner becomes the second target now (recommended: after Specter reaches step 6).

## 9. Stack recommendation (permissive, structure-preserving, reusable on the same board)

### 9.1 UI toolkit

| Option | Licence (verified) | Verdict |
|---|---|---|
| `embedded-graphics` 0.8.2 + `embedded-text` 0.7.3 (+ `embedded-layout` 0.4.0, `morphorm` 0.6.0 if layout help is wanted) | MIT OR Apache-2.0 / MIT / MIT | **Recommended.** Already running on this board in-house with display and QR output (micronuts, gm65-scanner). It is a drawing library, not a widget toolkit, which suits spec-driven UI: screens are data derived from `screens.json`, and a small in-house widget layer draws them *and* emits the structural snapshot. |
| Slint 1.16 | `GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR LicenseRef-Slint-Software-3.0` | Technically the best fit (declarative markup that could be generated from the spec, layout and widgets built in, same markup on host and MCU; in-house experience exists in `micronuts-wallet` and `embassy-hello-esp32`). Fails "permissive". Revisit only if GPL or the royalty-free terms become acceptable. |
| Qt | LGPL-3.0 / GPL-3.0 / commercial (general knowledge, not re-verified in this pass) | Out: needs an OS-level platform, the MCU edition is a commercial product, and the licence is not permissive. |
| LVGL via the `lvgl` crate 0.6.2 | crate MIT, LVGL itself MIT | Permissive, but carries a C dependency and a heavier runtime for no benefit now that pixels do not matter. |

The piece that makes any toolkit testable is the **observable widget registry**: every widget the
UI creates is registered with role, kind, style, box and text. That registry is what the legacy
tracer reconstructs by monkey-patching; in new firmware it is a first-class object and the
snapshot is a dump of it.

### 9.2 Embassy, and sync versus async

**Use Embassy, async at the edges, synchronous at the core.**

- In-house state: micronuts and microfips firmware are on Embassy (`embassy-stm32` 0.6,
  `embassy-executor` 0.10, `embassy-usb` 0.6); the async BSP is Embassy-based and already runs
  unit tests on the target with `embedded-test`; an Embassy executor that runs on the Linux host
  exists (`embassy-executor-linux-fix`). The one hold-out is the ccid firmware (sync,
  `stm32f4xx-hal`, `usb-device` 0.3), and gm65-scanner ships both variants.
- Why async here: the device juggles five concurrent streams (touch and UI, USB host link, QR
  scanner UART, SD, smartcard) plus timers. Tasks over channels express that without an RTOS.
- Why the core stays synchronous: the state machine and the rendering are pure functions
  (`event in -> new state + effects`), with no `await` inside screens or menus. That makes them
  unit-testable on the host without an executor, deterministic under the virtual clock, and
  reusable by sync consumers.
- Shape: driver tasks own peripherals and push events into channels; one app task runs the
  reducer; rendering writes into a framebuffer synchronously; the trace hook emits a snapshot
  after every transition.

### 9.3 What benefits the other Amperstrand projects on this target

| Asset | Home | Built because Specter needs it | Also used by |
|---|---|---|---|
| QSPI NOR storage, SD card, backlight, framebuffer dump, USB CDC helper; licence file; keep `embedded-test` | `embassy-stm32f469i-disco` | yes | micronuts, microfips, gm65-scanner (async), specter |
| `amp-iso7816`: sans-IO T=0/T=1 protocol core (permissive) with Embassy and stm32f4xx-hal drivers | `amp-embedded-common` | yes (permissive smartcard layer) | ccid-firmware-rs, micronuts-satocash, any card project |
| `amp-trace`: the device side of the test protocol (snapshot, command parsing, framebuffer dump, virtual clock, seeded RNG) over any `embedded-io` transport | `amp-embedded-common` | yes | every firmware that wants Robot-driven UI tests |
| `amp-fake`: host fakes for display, UART, SD, card | `amp-embedded-common` | yes | all |
| `amp-ui`: the observable widget registry on embedded-graphics | `amp-embedded-common` | yes | every UI firmware |
| `gm65-scanner` driver | already shared | no | micronuts, specter |
| Target-agnostic Robot library (protocol client + keywords), promoted out of `specter_harness` | shared repository | yes | gm65-scanner HIL tests, micronuts phone tests, nucula |
| Story-to-spec-to-Robot prompts, schemas, validators | target-agnostic methodology repository (house pattern: `app-reversing-toolkit`) | yes | SeedSigner and any rewrite |

Rules that make the pieces compose across projects:

1. Protocol cores are sans-IO (the gm65-scanner pattern: one core, sync and async drivers).
2. Drivers implement `embedded-hal` 1.0 / `embedded-io` 0.7 traits, so ESP32 projects can use them too.
3. Displays implement the embedded-graphics `DrawTarget`.
4. `cargo deny` with an allow-list (MIT, Apache-2.0, 0BSD, BSD-3, ISC, Zlib, Unicode-3.0) makes
   "all permissive" a build failure instead of a policy.
5. Tests pin to quoted spec clauses (`specquotes.toml`, already the convention in ccid-firmware-rs,
   micronuts and microfips).
6. Status is an evidence page (`TESTED_AND_WORKING.md` pattern), never prose.
5. Whether SeedSigner becomes the second target now (recommended: after Specter reaches step 6).
