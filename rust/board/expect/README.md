# specte-expect: what a step of a story is held to on the wire

The reader of the expectations of a story step — the twelve keys (`READ_KEYS`) — written once,
in Rust, for every runner that drives the device application through its line:

- the story test of the device crate (`device/tests/stories.rs`), which is what the firmware's
  own suite is held to;
- the browser module `specte-wasm`, which exports it as `check_expectation`: the page and the
  node harnesses of `tools/wasm-emulator/` hold no rule of a story in TypeScript.

The Python harness keeps its own reader (`python/specter_harness/keywords.py::check_expectation`),
a judge under D1; this one follows its rules. The model's replay (`rust/model/tests/stories.rs`)
reads the model's own `Snapshot` with its own copy.

The twelfth key, `response_psbt_sigs_like`, is compared by the partial signatures of the two
PSBTs and nothing else they say (`signatures_differ`): the vector of the story carries the
signature alone where the device answers the witness UTXO with it. The PSBT is parsed with
`bitcoin`, the crate the wallet decodes and signs with; the signatures are then taken from the
wire itself, because the reader of rust-bitcoin 0.32 keeps the DER of a signature and not the
sighash byte that ends it. What cannot be read does not pass: a placeholder is not a signed
PSBT.

`#![no_std]`, `#![forbid(unsafe_code)]`: nothing here needs the board, and the firmware links
none of it (the device crate takes it as a dev-dependency alone; the wasm crate as its own).

The tests are among the tests of the device crate (`device/tests/expectations.rs`): the judges
of the tree run the host tests of the board workspace by name (`-p specte-card -p specte-device
-p specte-render`), so the reader is judged beside the stories that hold a device to it.
