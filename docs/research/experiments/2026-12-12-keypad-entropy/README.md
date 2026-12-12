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
