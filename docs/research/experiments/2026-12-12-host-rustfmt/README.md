# `rust/model/src/host.rs` formatted with `rustfmt` (2026-12-12)

2026-12-12 — Coordinator `w16:p4R`, lane `model/host-rustfmt`, issue #280 (following #309, commit `f8ed08a`), based on `origin/main` `a8533dd41be92d901709328d06737eda03d5de48`.

## What was asked

Format `rust/model/src/host.rs` alone with `rustfmt` (edition 2021), without touching any other file of `specte-model` or editing any behaviour, identifier, string literal, or comment text. In #309, `host.rs` kept its lines verbatim from `lib.rs` (leaving `names_an_index` and `first_popup` at column 0 inside `impl Model { ... }`).

## Command

```sh
cd rust && rustfmt --edition 2021 model/src/host.rs
```

Tool versions on host: `rustfmt 1.11.0-stable (20ddd01716 2026-11-25)`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`.

## Lines moved

- File length: 380 lines -> 447 lines (+67 net).
- `git diff --stat`: `rust/model/src/host.rs | 139 ++++++++++++++++++++++++++++++++++++-------------` (1 file changed, 103 insertions(+), 36 deletions(-)).
- `git diff -w --stat`: `rust/model/src/host.rs | 107 ++++++++++++++++++++++++++++++++++++++++---------` (1 file changed, 87 insertions(+), 20 deletions(-)), across 12 hunks.

## Proof that no behaviour, comment, or literal changed

1. **Indentation-only region (lines 13-31):** `names_an_index` and `first_popup` were indented 4 spaces inside `impl Model`; `git diff -w` omits them entirely, and every line is byte-for-byte identical after stripping leading spaces.
2. **Comments and string literals untouched:**
   - All 83 comment lines (including doc-comments) match in exact sequence after stripping leading indentation (`0` inline comments; `0` words changed or reflowed).
   - All 102 string and byte-string literals match in exact sequence (`True`).
3. **Every hunk in `git diff -w` accounted for:**
   `git diff -w` shows line wraps (splitting single-line expressions across lines) plus 6 canonical `rustfmt` syntactic normalizations. Stripping all whitespace (`\s+`) from the before and after files yields 13,063 bytes before and 13,070 bytes after (+7 bytes); applying only those 6 normalizations to the stripped before-file produces exact byte-for-byte identity (`True`):
   - **Hunk 1 (line 10):** `use crate::{Action, Model, Review, Reviewed, Snapshot, Var, json_string, python_bytes};` reordered to `use crate::{json_string, python_bytes, Action, Model, Review, Reviewed, Snapshot, Var};` (same 8 imports, sorted; 0 net bytes).
   - **Hunk 4 (`command_screens`, lines 79-83):** multiline closure body `|g| g.as_str()...` wrapped in `{ ... }` (+2 bytes).
   - **Hunk 5 (`host_first_screen`, lines 93-95):** multiline closure body `|g| self.spec.states...` wrapped in `{ ... }` (+2 bytes).
   - **Hunk 7 (`table_answer`, line 116):** trailing comma added to final wrapped match arm `_ => vec![],` (+1 byte).
   - **Hunk 11 (`host_begin`, line 367):** trailing comma added to final wrapped struct field `page2: review.page2.clone(),` (+1 byte).
   - **Hunk 12 (`host`, line 418):** trailing semicolon added to wrapped `let ... else { return Ok(self.snapshot()); };` (+1 byte).
   - **Hunks 2, 3, 6, 8, 9, 10** (and the remaining parts of hunks 4, 5, 7, 12): pure line-breaking and indentation of the exact same tokens in the exact same order (0 non-whitespace byte difference).
4. **Idempotence:** `cd rust && rustfmt --edition 2021 --check model/src/host.rs` exits 0.

## What ran

| Command | Exit | Result |
|---|---:|---|
| `CARGO_TARGET_DIR=/root/.cargo-target-specte-host-fmt heavy cargo clippy -p specte-model` (on `main` `a8533dd`, before formatting) | 0 | Not clean on `main`: 15 pre-existing warnings (3 in `host.rs`, 2 in `qrhost.rs`, 1 in `smartcard.rs`, 9 in `lib.rs`); none reported as ours. |
| `cd rust && rustfmt --edition 2021 model/src/host.rs` | 0 | Formatted `rust/model/src/host.rs` only. |
| `cd rust && rustfmt --edition 2021 --check model/src/host.rs` | 0 | Clean. |
| `CARGO_TARGET_DIR=/root/.cargo-target-specte-host-fmt heavy cargo test -p specte-model` | 0 | 274 passed, 0 failed, 0 ignored across 14 test suites + 0 doc-tests. |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/regen.py --check` | 0 | 6 checks passed (`spec`, `robot`, `port map`, `legacy map`, `obligations`, `host session matrix`); ledger untouched. |

## What was not run

- `tools/gate.sh` (run by the coordinator at integration).
- `cargo check -p specte-board --target thumbv7em-none-eabihf` and any hardware/bench run (`specte-board` does not use `specte-model`).
- `cargo clippy -p specte-model` as a cleanliness check after formatting (`main` already carries 15 warnings).
