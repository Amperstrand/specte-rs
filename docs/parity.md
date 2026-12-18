# Parity: what "the same device" means for specte-rs

The goal is that a user cannot tell the legacy specter-diy and the Rust port
apart by using them. That is a behavioural contract, not a pixel contract.

## The three layers

| layer | contract | how it is enforced |
|---|---|---|
| Behaviour (hard gate) | same screens in the same situations, same texts verbatim, same buttons, same flows, same host protocol answers, same error messages | the Robot suites assert snapshots on every target (spec model, legacy firmware, Rust port) |
| Look and feel (soft gate) | same theme tokens: colors, font sizes, spacing, roles, symbol usage | `spec/theme.json` is the single token table; each renderer maps tokens to toolkit styles; reviewed on screenshots, never diffed pixel by pixel |
| Rendering (free choice) | which toolkit draws the screen | none: `embedded-graphics` (`specte-render`) is the one renderer since 2026-12-12 (D11); Slint is deferred to a later pass; the legacy LVGL 6 is the reference look |

A pixel may differ; a text, a button or a missing step may not.

## Renderer independence

The firmware is split in two halves with one interface between them:

- **Core**: navigation, guards, wallets, keys, host protocol. It is the spec
  interpreter (`rust/model`) specialised for the device. It does not draw.
- **Renderer**: turns what the core wants to show into pixels.

The interface between them is the UI model: the screen template (which roles
the screen has: title, note, body, button list, keypad, QR, progress, table)
plus the content for each role, styled through theme tokens. The test
snapshot the Robot suites see is a projection of the same UI model, so a
screen that passes the tests is a screen the core describes correctly, and
the renderer only decides how it looks.

Consequences:

- A renderer is a small crate implementing "UI model + tokens -> screen", so
  changing it touches no core code and no test. `specte-render`
  (`rust/board/render`, embedded-graphics) draws for the firmware, the desktop
  window and the loopback, from the pixels of the same framebuffer (`!fb`).
  The Slint window of the first Rust executor (`rust/sim`) is deleted (D16);
  Slint as a renderer of a later pass stays deferred, not dropped (D11,
  2026-12-12).
- A toolkit can be chosen per board (Slint needs more RAM and an allocator;
  embedded-graphics runs on the smallest MCUs) while the UX stays identical.
- Legacy quirks that are behaviour (an always visible "Load key", "OK" on error
  alerts, the exact wording of a prompt) live in the spec and therefore in every
  backend. Quirks that are only pixels (LVGL 6 glyph blending) do not.

`tools/spikes/font_probe.py` stays available for the day someone wants the
legacy glyph look; it is not a gate.

## Definition of done for a screen or flow

1. It has recorded evidence from the legacy firmware (a crawled or hand-written story).
2. The story passes on the spec model, on the legacy simulator and on the Rust port.
3. `port/map.json` names the Rust module, the UI element and the tests for it.
4. A screenshot of the Rust port next to the legacy one has been looked at once.

## Known divergences

The port aligns with the legacy device. Where it does not, the difference is recorded
as a known divergence, with or before the change that makes it, never after it and
never only in what a session remembers (D21, 2026-12-18). A difference is recorded
where it lives:

- `port/ledger.json`, rendered as the `DIV.*` rows of `docs/coordination/OBLIGATIONS.md`:
  a difference a user or a host can meet (a screen, a flow, a command, what a key is
  made of). A row is open until the owner accepts it or a change takes it out; a
  closed one says who closed it, on what word, and cites what proves it. The count
  only goes down (`tools/obligations.py`).
- `tools/differential/known_divergences.json`: what the differential run claims,
  function by function (`tools/differential/README.md`, "The ledger"). It is the
  memory of the tool, not the ledger of the port: an entry moves to one of the two
  other places when the owner decides.
- the ledger of known deviations of the README of the crate that carries the
  difference (`rust/wallet/README.md`, `rust/crypto/README.md`): a difference of a
  library.

A difference the port keeps on purpose is recorded the same way, even when what it
does not copy is an error of the legacy.

## Keeping two projects in sync

The same machinery works after the port exists. When the upstream project
ships a release: re-run the inventory, the crawl and the host crawl against the
new version, diff the recorded stories with the committed ones. Added or
changed stories are the upstream delta, each one a bounded unit of work for an
agent (update spec row, port map, Rust, regenerate, run the gates). Removed
stories show what the port no longer needs. Nothing is translated by hand.
