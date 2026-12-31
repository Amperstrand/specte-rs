# specte-seedsigner

The SeedSigner frontend of the device: its views, its joystick navigation, its text entry
and its screens, written over what the Specter frontend is written over — `specte-model`
(the seams `Crypto` and `Clock`, the snapshot a screen is told by, the text entry, the
BIP-39 word list, the buttons of the device), `specte-render` (the drawing) and
`specte-device::Session` (the engine that takes the inputs and answers on the console).
Nothing here is a second renderer, a second wallet or a second word list.

The upstream is read, never changed (SeedSigner/seedsigner, MIT; the pin and the
evidence are in `docs/seedsigner.md` of the repository). What is mirrored is what the
user sees and does: the screens by their names, the buttons in their order, where the
focus goes, which letters the keyboard takes, which words match. The fonts, the icons
and the pixels are not copied: a build of this frontend draws with `specte-render`.

## Layout

- `theme.rs`: the colours, the metrics and the sizes of the upstream's `GUIConstants`.
- `nav.rs`: the rules of navigation, each named by the upstream method it mirrors:
  `ListNav` (`ButtonListScreen`), `GridNav` (`LargeButtonScreen`), `PlainNav`
  (`BaseTopNavScreen`), the `Keyboard` and the `WordEntry` of a mnemonic
  (`SeedMnemonicEntryScreen`), with the live letter, the locked letters, the letters the
  keyboard takes and the words that match.
- `view.rs`: the `View` the device is on, each named by the upstream's View class; the
  settings, the pages of the passphrase keyboard; `fresh`, what a new instance is.
- `ui/mod.rs`: `Ui`, the frontend behind the `Session`: the stack of views, what a key
  and a tap do on each, the seeds in memory (each in a `Zeroizing` buffer), the
  passphrase and the xpub through the `Crypto` seam.
- `layout.rs`: the snapshot a screen is told by (what the console and the tests read:
  never a letter typed in secret) and the widgets drawn on the panel, with what a tap
  on each does.

## Build and test

The frontend is behind the feature `seedsigner` of `specte-device`; a build without it
has no SeedSigner code (`Frontend::SeedSigner.built` says so).

```
cd rust/board && cargo host-test -p specte-seedsigner
cd rust/board && cargo host-test -p specte-device --features seedsigner --test seedsigner_session --test seedsigner_stories
cd rust/board && cargo build -p specte-device --features seedsigner --example loopback --target x86_64-unknown-linux-gnu
cd rust/board && cargo host-run -p specte-device --features seedsigner --example window -- regtest --scale 1 --frontend=seedsigner
```

`tests/journeys.rs` runs the journeys on the real wallet (`RealCrypto`, regtest). The
stories of the upstream (`spec/seedsigner/stories`) are replayed by
`device/tests/seedsigner_stories.rs`; with `SPECTE_STORY_OUT=<dir>` it writes what the
console heard at each step and the frame drawn, for the comparison with the recording
of the actual upstream (`docs/seedsigner.md`).
