# The owner's direction for a twelve-hour unattended block on 2026-12-13

What the owner gave the coordinator (`w16:p4R`, `/root/src/worktrees/specte-rs-owner`) on
2026-12-13, verbatim, for an unattended block of twelve hours (read as through about
`2026-12-14T05:00Z`). Relayed by the session of Herdr pane `w16:p51` at `2026-12-13T17:08Z`
(written by the owner at about `06:50Z`). Durable record on #50: comment `7676590330`.

## 1. The owner's words, verbatim

> analyze the project and then pass a message to the co-ordinator about what it should do or prioritize in the next 12 hour window (it should continue to work unattended for another 12 hour block and spawn opencode sessions via herdr as needed). The latest architectural and workflow improvements are very good. Continue in this direction.

## 2. Feedback passed on at the owner's request, verbatim

> Recognize the completed work:
> - Autonomous QR animation through the shared device session.
> - Deterministic stepped clock.
> - Allocation-free animation checks between frame boundaries.
> - Deadline-driven loopback execution.
> - Substantially faster native Rust tests.
> - Genuine loopback included in the authoritative gate.
> - Unique Slint rendering assertions transferred.
> - Host-command extraction from the central model.
> - Stronger oracle identity and gate verification.
> Do not recreate or substantially redesign these capabilities.
>
> Prioritize the following:
> 1. Complete #305. Enforce resource and processing limits inside specte-qr-encode itself, before input-derived allocations or expensive fountain operations. Protect all callers, not merely the application scanner interface.
> 2. Complete the gradual retirement of the separate Slint simulator. I approve the architectural direction of replacing it with the genuine device executor, subject to the existing procedure for protected verification changes. Preserve independent legacy verification and all meaningful test coverage. Preserve fast model-level testing without maintaining a duplicate GUI.
> 3. Continue extracting cohesive responsibilities from oversized modules. The host.rs extraction is a good example. Prefer typed interfaces, shared application services and small behaviour-preserving changes.
> 4. Resolve the missing genuine wallet-policy information on wallet-confirmation screens. Obtain the actual policy from the wallet service rather than presenting a recorded or assumed value.
> 5. Move increasing implementation effort towards persistence, physical peripheral adapters, genuine smartcard operation and remaining security invariants.
> 6. Continue simulation-first development. Use deterministic time, genuine virtual peripherals and independent correctness oracles. Consolidate existing tools rather than create another testing framework.
>
> Keep embedded-graphics as the primary renderer. Defer Slint framework evaluation and additional wallet profiles until Specter-DIY is genuinely usable.
> Do not let further infrastructure development displace product completion. The existing infrastructure is now sufficiently capable.
> Maintain the established coordination split. Communicate these priorities to the existing agents through Herdr. Continue integrating small verified improvements and retiring superseded implementations.
> The primary objective remains a complete, independently verified physical Specter-DIY signing workflow without developer-console shortcuts.

## 3. State of `main` at the start of the block (`f794f01`, 2026-12-13T17:08Z)

- **Priority 1 (#305):** on `main` via #312 (`45635fd5`), all four criteria read on `main` at `13:10Z`; #305 closed.
- **Priority 2 (Slint simulator retirement):** approved today; not yet begun (`rust_sim` still in `tools/gate.sh` and `rust/sim` in `rust/Cargo.toml`).
- **Priority 3 (module extraction):** #280 slice 1 (`host.rs`, #309/#316) on `main`; slices 2 (`pub mod qr`) and 3 (`view_model_tests`) of `rust/model/src/lib.rs` (6,217 lines), plus `rust/crypto/src/lib.rs` (2,272 lines) and `rust/board/device/src/session.rs` (2,084 lines) open.
- **Priority 4 (wallet policy on confirmation screens):** on `main` via #335 (`07:47Z`).
- **Priority 5 (persistence, peripherals, smartcard, invariants):** #336, #337, #345, #350 on `main`; #338, #341, #354, #356 open (#356, #341, #338(b) reserved for the Hermes session resuming at `19:13Z`).
- **Priority 6 (simulation-first, verification):** #327, #339, #340, #343, #347, #348, #352, #353, #357 on `main`; generated ladder at 0 refused / 0 differing expectations across 287 stories.
- **Completed issues closed at start of block:** #305, #132, #143, #149, #193, #226, #271, #273, #274, #288.
