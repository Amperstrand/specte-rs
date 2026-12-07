# Task: shared crates amp-trace, amp-fake, amp-ui (Part 06)

> **UNDER REVISION, do not run as written (after Part 00, 2026-12-05).** `prior-art.md` found that
> in-house code already provides the hardware seam, the simulator and the screenshot tool
> (`micronuts-app`, 0BSD); only the trace protocol is new, and whether it is a crate at all is
> an owner decision. The file is rewritten against that survey before it is used again.


You are an embedded-Rust engineer. Goal: the device side of the test protocol, the host fakes and
the observable widget registry become reusable crates, proven by driving a small example from the
existing Specter keyword library without modifying specte-rs.

## Preconditions (stop if any fails)

- `/root/rewrite/specte-rs` has a working `target=rust_sim` (the keyword library docstring names
  it) and the owner confirms its wire protocol is stable.
- Part 04 has given `amp-embedded-common` a licence file, or the owner names the licence.

## Where things are

- Fresh clone: `gh repo clone Amperstrand/amp-embedded-common /root/src/worktrees/amp-embedded-common-shared`,
  branch `amperstrand/amp-trace-fake-ui`. Read `AGENTS.md`, `README.md`, `LICENSES.md` first.
- Protocol reference, read-only: `/root/rewrite/specte-rs/tools/legacy_sim/trace_sim.py` (events
  `screen` and `ack`, commands `set`, `click`, `pin`, `cancel`, `type`, `key`, `screen`) and
  `/root/rewrite/specte-rs/python/specter_harness/legacy_sim.py` (how the host side frames and
  reads them).
- Never write under `/root/rewrite/specte-rs`.

## What to deliver

Three crates under `crates/`, permissively licensed, sans-IO cores with transports behind
feature flags:

1. `amp-trace`: command parser and snapshot emitter; framing of newline-delimited JSON events;
   a std TCP transport (`std` feature) and an `embedded-io` transport (`embedded-io` feature);
   optional framebuffer dump event. JSON handling: pick a small permissive `no_std` crate after
   checking its licence with `cargo deny`.
2. `amp-fake`: host fakes implementing the traits a firmware would expect: a display that renders
   into an RGB565 buffer and can be written to PNG, byte-stream endpoints (USB host link, QR
   scanner UART), block storage (SD, flash), a virtual clock, a seeded random source.
3. `amp-ui`: the observable widget registry over `embedded-graphics`: `Widget { role, kind,
   style, box, text }`, one registry per screen, a snapshot that is the registry dump emitted
   through `amp-trace` after every transition.
4. An example in the clone (not in specte-rs): a host binary with three screens (PIN entry, a
   menu, a confirm dialog) that speaks the protocol on TCP.

## Definition of done

- `cargo test` passes for all three crates; `cargo clippy --all-targets` is clean.
- `cargo deny check licenses` passes with the allow-list from Part 04.
- Each crate builds for `thumbv7em-none-eabihf` with default features.
- A Robot smoke suite in the clone drives the example binary through the Specter keyword
  library, imported read-only from `/root/rewrite/specte-rs/python` with `--pythonpath`, and
  passes: start device, enter PIN, `Device Should Show`, click a button, host request.
- README per crate: verified on host, not verified on hardware.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start. Debug builds only.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
