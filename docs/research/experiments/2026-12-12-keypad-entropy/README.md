# Keypad shuffle from hardware entropy (Refs #59)

Oracle: legacy Specter-DIY at commit `fa39eb7`, `src/gui/screens/input.py:227-236`.

## Reading of the legacy

`PinScreen.__init__` builds the 12-cell PIN keypad from `buttons = ["0", "1", ..., "9"]`:

- Nine cells (3 rows of 3) are drawn one after another with `v = rng.get_random_bytes(1)[0] % len(buttons)` and `buttons.pop(v)`.
- The fourth row is `[lv.SYMBOL.CLOSE, buttons.pop(), " "]` (the clear key `\u{F00D}`, the one remaining tenth digit behind it, and a blank cell).

## Proof under the legacy simulator

Command (run against `/root/src/specter-diy` at `fa39eb7`):

```
/root/src/specter-diy/bin/micropython_unix -X heapsize=64M legacy_keypad.py
```

Output:

```
in-range used= 9
  btnmap= ['3', '0', '2', '\n', '9', '6', '7', '\n', '4', '1', '8', '\n', '\uf00d', '5', ' ', '']
  cells = ['3', '0', '2', '9', '6', '7', '4', '1', '8', '\uf00d', '5', ' ']
with-tail-bytes used= 9
  btnmap= ['0', '5', '6', '\n', '9', '8', '1', '\n', '7', '2', '4', '\n', '\uf00d', '3', ' ', '']
  cells = ['0', '5', '6', '9', '8', '1', '7', '2', '4', '\uf00d', '3', ' ']
```

## Difference in the port (unbiased rejection sampling)

`specte_model::shuffle_keys_from_bytes` (`rust/model/src/lib.rs`) follows the same structure: sorted digits `"0"`..=`"9"`, nine sequential removals, the tenth digit placed behind `\u{F00D}`, clear key and blank fixed at cells 9 and 11.

Instead of taking `byte % n` directly over all 256 byte values (which gives a 26:25, ~4% modulo bias on 10 digits because `256 = 25 * 10 + 6`), the port discards any byte `>= 256 - (256 % n)` and draws the next byte:

- For `in-range` (`[13, 27, 41, 55, 69, 83, 97, 111, 125]`): all 9 bytes lie below their respective cutoffs, so the port produces `["3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", ""]` — matching the legacy byte for byte (with `""` as the blank cell per `spec/theme.json`).
- For `with-tail-bytes` (`[250, 13, 252, 27, 41, 255, 55, 69, 83, 97, 111, 125]`): the legacy accepts `250`, `252`, `255` and stops at 9 bytes; the port rejects `250` (`n=10, limit=250`), `252` (`n=9, limit=252`), and `255` (`n=7, limit=252`), consumes all 12 bytes, and yields the unbiased draw `["3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", ""]`. Nothing recorded or signed depends on the keypad order.

Two other differences from the legacy, both older than this change: the blank cell of the port is `""` where the legacy has `" "` (`spec/theme.json`), and where a host has no source the order is the one the clock seeds (the fallback, unchanged).

## Why the drawing is not `rand`

The draw is a rejection sampling of 25 lines, written here rather than taken from `rand`:

- `rand_core 0.9.5` (in the dependency graph of the firmware through `bitcoin`, in three versions) has no range sampler: `gen_range` is in `rand`, which no crate of this workspace depends on directly.
- Its infallible `RngCore` has no answer for a source that fails; the fallible `TryRngCore` is made infallible by `unwrap_err`, which panics ("The resulting RNG will panic in case the underlying fallible RNG yields an error"). On a board a source that refuses must fall back, not panic.
- Keeping `byte % n` for a byte in range makes the run of the legacy above a test vector of the port (`shuffle_keys_from_bytes_matches_hand_computed_order_and_rejects_tail_bytes`).

## The image of the firmware

`cargo build --release -p specte-board [--features wallet] --target thumbv7em-none-eabihf`, the board's profile (`opt-level = "s"`), `arm-none-eabi-size`, each built from its own tree on 2026-12-12:

| image, release | `main` at `d89c16f` (text, data, bss) | this change (text, data, bss) | more | left in the flash |
|---|---|---|---|---|
| the recorded answers | 588,392, 80, 9,800 | 589,064, 80, 9,808 | 672 of text, 8 of static memory | 1,508,088 |
| the real wallet (`wallet`) | 1,426,324, 84, 10,360 | 1,427,356, 84, 10,400 | 1,032 of text, 40 of static memory | 669,796 |

The 40 bytes of static memory of the wallet image are the one shared generator behind its mutex (`SharedChipEntropy`). Nothing was run on a board: the firmware was built for the target, not flashed.

## Follow-ups seen on the way

- `specte_crypto::Entropy` (`fill(&self)`) and `specte_model::RandomBytes` (`fill(&mut self)`) are two traits for one question. One trait, or a blanket adapter, would remove the two impls `SharedChipEntropy` carries.
- `SharedChipEntropy` has no test of the host: it wraps `ChipEntropy`, which reads the registers of the chip (`firmware/src/entropy.rs` builds for the board alone). The decision it wraps (`specte_device::entropy::Generator`) is tested on the host (`entropy::tests`, `tests/entropy_whole_or_none.rs`).
- A build without the `wallet` feature links the drawing from bytes (672 bytes) and never runs it: a feature of `specte-model` would keep it out.
