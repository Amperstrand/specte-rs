# Research brief: mirroring specter-diy as a Rust rewrite (specte-rs)

## Product context

We are rewriting cryptoadvance/specter-diy (MicroPython + LVGL airgapped Bitcoin
signer for the STM32F469-DISCO board, 480x800 DSI display) in Rust as a private
research project called specte-rs. The acceptance bar is behavioural parity:
a user must not be able to tell the old and new firmware apart (pixel-close UI,
identical screen flows, identical host-protocol responses). Our plan: extract the
legacy UX into a structured spec (JSON: screens, menus, transitions, user
stories), render wireframes from that spec, and run the same Robot Framework
user-story suites against (a) the legacy MicroPython simulator (unix port + SDL,
TCP control channels on 8787 = GUI, 8789 = USB host), (b) the real board over a
UART test console (framebuffer dumps), and (c) later the Rust build on simulator
and board. Rust target stack we already have: embedded-graphics 0.8 on
stm32f4xx-hal (OTM8009A / NT35510 DSI panels, FT6X06 touch).

Legacy repos for reference (read-only): https://github.com/cryptoadvance/specter-diy
(upstream) and https://github.com/Amperstrand/specter-diy (fork; branch
`feature/hil` has a `TEST_*` UART console + framebuffer dump).

## Topics, in priority order

Write one markdown file per topic in `docs/research/` (file names given below).
For EVERY topic: what exists -> what they do well -> what to steal -> what to
avoid, with URLs cited inline at the claim. Mechanisms, not vibes. Prefer
primary sources (repos, docs, specs, test code) over tutorials.

1. `docs/research/legacy-mirror-method.md` - Test methodology for rewriting a
   legacy suite while keeping behaviour: characterization / golden-master /
   approval testing, differential (N-version) testing, running the OLD test
   suite against the NEW implementation (uutils vs GNU coreutils tests, PyPy vs
   CPython, the fish-shell Rust rewrite, other documented rewrites), parallel
   run / strangler patterns, contract tests for UI. Deliverable: an executable
   pass-structure (per pass: inputs, outputs, tool, rough cost) we can start now.
2. `docs/research/screenshot-golden-ui.md` - Screenshot / golden-image UI
   regression for embedded and hardware-wallet firmware: Ledger Ragger
   (Speculos emulator and real-device screenshots), Blockstream Jade, Foundation
   Passport, SeedSigner, Krux, Coldcard, Flipper Zero; comparison tools
   (pixelmatch, odiff, ImageMagick compare, SSIM, cargo-insta / insta image
   snapshots); threshold and anti-aliasing practice; hardware framebuffer capture
   techniques (LTDC readback over UART, OpenOCD/SWD memory dumps, camera rigs).
3. `docs/research/statechart-spec-codegen.md` - UI / state-machine spec formats
   and code generation: SCXML, XState / statecharts JSON, Sismic,
   state-machine-cat; Rust crates (statig, rust-fsm, xstate-rs or similar);
   Gherkin user stories to Robot Framework (robotframework-gherkin-bdd or
   similar), model-based testing with Robot Framework; "wireframe from spec"
   tooling and screenshot galleries.
4. `docs/research/differential-mbt-tooling.md` - Differential and model-based
   testing tooling: hypothesis stateful testing, proptest, TLA+/TLC
   differential testing, fuzzing UI event sequences, trace comparison formats,
   CI patterns for approving baselines.
5. `docs/research/wallet-test-vectors.md` - Bitcoin wallet behaviour vectors
   worth reusing: specter-diy's own tests (test/tests, test/tests_native,
   test/integration), Bitcoin Core regtest harness, PSBT / descriptor / BIP-340 /
   BIP-322 / BIP-85 / BIP-39 vectors, HWI functional tests against a simulator.

## Rules

- Cite only what you actually fetched; skip what 404s or cannot be verified.
- Every file ends with a section "Steal these five": at most five items, each
  naming the specte-rs component it changes (spec extractor, wireframe renderer,
  Robot driver, golden-image comparator, CI gate), plus one "open questions"
  section.
- English only. No invented tools: if a crate/package cannot be confirmed to
  exist (crates.io / PyPI / repo), drop it.
- Write the files directly into this repository under docs/research/.
