# specte-krux

The Krux frontend of the device: its pages, its menus, its keypads and its screens, written
over what the Specter frontend is written over — `specte-model` (the seams `Crypto` and
`Clock`, the snapshot a screen is told by, the BIP-39 word list, the QR encoder, the
buttons of the device), `specte-render` (the drawing) and `specte-device::Session` (the
engine that takes the inputs and answers on the console). Nothing here is a second
renderer, a second wallet, a second word list or a second QR encoder, and nothing here is
a fork of Krux: the upstream is read, never changed (selfcustody/krux, MIT; the pin and
the evidence are in `docs/krux.md` of the repository). **This is a Specte-RS frontend that
mirrors Krux, not an official Krux firmware distribution.**

What is mirrored is what the user sees and does on the upstream's primary device, the Amigo
(a 320×480 panel with a touch and three buttons): the screens by the names of the
upstream's pages, the menus and their items in their order, where the focus goes, which
letters the keypad takes, which words match, what each QR code encodes. The fonts and the
pixels are not copied: a build of this frontend draws with `specte-render`.

## Layout

- `menus.rs`: every menu the frontend reaches, as data, each citing the line of the upstream
  that builds it; whether an item is built, says it is not, or is disabled. This is the
  feature inventory (`tools/krux/inventory.py` reads it through the `inventory` example).
- `nav.rs`: the rules of navigation, each named by the upstream method it mirrors: the touch
  menu (`Menu.run_loop`, its pages and its swipes), the keypad (`Keypad`, the autocomplete
  of `compute_possible_keys`), the editor of a mnemonic.
- `view.rs`: the `View` the device is on, each named by the upstream's page; the settings;
  the styles of a QR code; the outcomes a screen hands the one under it.
- `ui/mod.rs`: `Ui`, the frontend behind the `Session`: the stack of views, what a key and
  a tap do on each, the key in memory (its words and passphrase in `Zeroizing` buffers),
  the account key, the addresses and the passphrase through the `Crypto` seam, the key's
  wallet on the device's list.
- `layout.rs`: the log of the calls a screen makes as the upstream's display makes them
  (`Draw`, what the comparison reads), the snapshot a screen is told by (never a letter
  typed in secret) and the widgets drawn on the panel, with what a tap on each does.
- `format.rs`, `theme.rs`: the texts as the upstream lays them out and the metrics and
  colours of its theme.

## Build and test

The frontend is behind the feature `krux` of `specte-device`; a build without it has no
Krux code (`Frontend::Krux.built` says so).

```
cd rust/board && cargo host-test -p specte-krux
cd rust/board && cargo host-test -p specte-device --features krux --test krux_stories
cd rust/board && cargo build -p specte-device --features krux --example loopback --target x86_64-unknown-linux-gnu
cd rust/board && cargo run -q -p specte-krux --example inventory --target x86_64-unknown-linux-gnu > /tmp/krux-menus.json
```

The tests of the crate hold its screens to the numbers the reference recorded, and the
account key and the addresses of the test mnemonic to the test vector of BIP-84
(bitcoin/bips, bip-0084.mediawiki). The stories (`spec/krux/stories`) are replayed on the
session by `krux_stories`, which writes the recording of each step under
`SPECTE_KRUX_OUT` for `tools/krux/all.py` and `tools/krux/compare.py` (`docs/krux.md`).
