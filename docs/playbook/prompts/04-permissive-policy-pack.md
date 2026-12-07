# Task: permissive policy pack, licence files and cargo-deny allow-list (Part 04)

> **DEFERRED, do not run (owner directive, 2026-12-05 afternoon).** "We can worry about
> licensing issues later." No licence policy pack is produced now. This file stays for later.

You are a release engineer. Goal: every repository the Rust Specter firmware will link carries an
explicit licence file, a licence ledger where the house pattern asks for one, and a `cargo deny`
configuration whose allow-list contains only permissive licences.

## Preconditions

- Run only after the owner has confirmed the licence choice for each repository below. If the
  owner has not confirmed for a repository, skip that repository and list it under Blockers.
- Fresh clones, one per repository, under `/root/src/worktrees/<repo>-licence`
  (`gh repo clone Amperstrand/<repo> <path>`), on a branch `amperstrand/licence-pack`. Never
  touch existing clones or worktrees under `/root/src`.

## Repositories and defaults (owner confirms each)

| Repository | State found on 2026-12-05 | Default to add |
|---|---|---|
| `embassy-stm32f469i-disco` | no licence file | 0BSD (matches `stm32f469i-disc`, `nt35510`, `micronuts`) |
| `amp-embedded-common` | `LICENSES.md` present, no `LICENSE` | 0BSD for the repository; keep the existing per-component decisions unchanged |
| `app-reversing-toolkit` | no licence file | 0BSD, unless it carries third-party material; then record each item in a `LICENSES.md` |
| `ccid-firmware-rs` | README says GPL-2.0-or-later; GitHub shows no detected licence | add the full GPL-2.0-or-later text only if every `Cargo.toml` `license` field and file header agrees; otherwise stop and report the inconsistencies |
| `specter-rs` (`/root/rewrite/specte-rs`) | no commits, no licence | do nothing in this part; list it for the owner |

## What to deliver, per repository

1. `LICENSE` with the full canonical text (no paraphrase).
2. For Rust workspaces: `deny.toml` with `licenses.allow = ["MIT", "Apache-2.0",
   "Apache-2.0 WITH LLVM-exception", "0BSD", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Zlib",
   "Unicode-3.0", "CC0-1.0"]`, `unlicensed = "deny"`, `copyleft = "deny"`, and a confidence
   threshold. For `ccid-firmware-rs` the file documents the GPL status instead of denying it.
3. `Cargo.toml` `license` fields consistent with the chosen licence, where the manifest lacks one.
4. A row in `LICENSES.md` where that file exists (follow its provenance rule).

## Definition of done

Per repository: `python3 -c "import tomllib,sys; tomllib.load(open('deny.toml','rb'))"` passes;
`cargo deny check licenses --disable-fetch` (or without `--disable-fetch` if the network is
available) runs and its output is pasted in the report, including every crate it flags;
`git status --short` shows only the intended files.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Never change the licence of existing code, never delete or reword an existing header or
  licence statement. If headers disagree with the README, report; do not reconcile.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start. Debug builds only; no release builds.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. List each repository separately under Outcome.
