# tools/seedsigner: the reference tools of the SeedSigner campaign

The tools the lane `seedsigner-mode-06` (Amperstrand/amperstrand-ops #766) made to run the actual upstream SeedSigner
at its pin, headlessly, and to compare it with the Rust SeedSigner frontend (`rust/board/seedsigner`, `docs/seedsigner.md`):
in the tree since 2027-01-02, copied byte for byte and changed in nothing, so that the stories, the recordings and the
inventories that page cites can be made again. The same shape as `tools/krux/` (a reference executor, `krux/ref.py` and
`ssref/executor.py`; a comparison, `compare.py` in both; a story generator, `krux/gen_stories.py` and `ssref/make_stories.py`;
an inventory, `krux/inventory.py` and `scripts/inventory_*`); the Krux tools are this repository's and run the upstream's
simulator, these are the campaign's as it left them, and the Krux comparison judges the calls the displays made where this
one judges what the Screen object and the console say (compare.py:9-13). This README is their only addition; each tool's docstring says the rest.

## The files, and their command lines

From the root of the repository, with `UP=~/.cache/specte-rs/upstreams/seedsigner`, the checkout at the pin. The tools
of `ssref/` take its `src/`; the AST inventory takes the checkout (Known limits, 1).

- `ssref/executor.py`: the reference executor: the upstream's `Controller`, Views, Screens and Renderer with a scripted
  joystick, a virtual clock and the hardware mocked as the upstream's own tests mock it; per step a frame (PNG) and
  what the live Screen object says, in `<out>/<story>.json` and `<out>/<story>-<n>.png`.
  `python tools/seedsigner/ssref/executor.py --upstream $UP/src --stories <a story JSON or a directory> --out <dir> [--pin <commit>] [--check-pin]`
- `ssref/make_stories.py`: writes the stories of `spec/seedsigner/stories` (`p0`, `p1`, `p2`, `fuzz.json`), the keys
  planned with the upstream's own `Keyboard` and the BIP-39 word list of `embit`; random, only the thirty walks, from a
  fixed seed.
  `python tools/seedsigner/ssref/make_stories.py --upstream $UP/src --out <dir>`
- `ssref/compare.py`: the recordings of the executor against those of the Rust frontend (`device/tests/seedsigner_stories.rs`
  with `SPECTE_STORY_OUT`), key by key; writes `index.html` (the frames side by side, not judged) and `summary.json`.
  `python tools/seedsigner/ssref/compare.py --reference <the executor's out> --rust <the frontend's out> --out <dir> [--pinned <commit>]`
- `scripts/inventory_seedsigner_ast.py`: every module of the upstream parsed, none imported (classes, functions, constants,
  imports); with a third argument, a Markdown page. `python tools/seedsigner/scripts/inventory_seedsigner_ast.py $UP <out.json> [<out.md>]`
- `scripts/inventory_workflows.py`: every upstream View against the frontend (`rust/board/seedsigner/src`) and the two
  recordings: `verified`, `diverges`, `unverified` or `missing`; the routes that are not built.
  `python tools/seedsigner/scripts/inventory_workflows.py --ast <the AST json> --crate rust/board/seedsigner/src --reference <out> --rust <out> --out <dir>`
- `scripts/cargo-env.sh`: a cargo environment to source (Known limits, 7). `ssref/__init__.py` is empty.

## What it needs

The upstream at `cffdf248151ed1b7fc1984c5ee3aa198db756e3c` (MIT), read and never changed, where `docs/wallets.md` ("How
to run") clones it. The standard library alone imports the seven files and runs `compare.py`, the two inventories and
every `--help`. What imports the upstream needs more: `make_stories.py` Pillow and `embit` (make_stories.py:76);
`executor.py` Pillow, `embit`, `qrcode` and `urtypes`: the upstream's own `requirements.txt` (embit 0.8.0, Pillow
10.3.0, qrcode 8.0, urtypes at a commit). The executor mocks its `pyzbar` and `numpy`, `picamera`, `RPi`, `RPi.GPIO` and
the display, camera, screensaver and toast modules (executor.py:82-100), and `uhashlib` falls back to `hashlib`
(`seedsigner/helpers/ur2/xoshiro256.py:9-15`). A virtual environment with that file installed is a lane's, made on its
host, never by this tree; `--check-pin` reads the HEAD of the checkout with git.

## Provenance

The lane `lane/seedsigner-mode-06` left them in an evidence pack under `/tmp` of another session, which `docs/seedsigner.md`
called "the evidence tree". WALLET-BEHAVIOR-08 (amperstrand-ops #829) copied that pack to `~/.cache/specte-rs/ssref-evidence-pack/`
on 2027-01-01/02 and the seven files from there into this tree, verbatim, on 2027-01-02: never tracked in specte-rs before.
The pack's `PINNED_COMMIT.txt` and `INDEX.md` were not copied: the pin is above and this section is what they said. The sha256 of
each file as copied, which `tools/test_seedsigner_tools.py` holds the tree to (a deliberate change updates its row):

| file | sha256 |
|---|---|
| `ssref/__init__.py` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `ssref/executor.py` | `96569c24b677731e6d7c2b91563445fbc93362b1e463c716bd626ca7206fe7bd` |
| `ssref/compare.py` | `470039062b35c4a62f883d5b1e9d4ddfe73b700742bded4fa2cc51cd6152e39a` |
| `ssref/make_stories.py` | `9b222e19205b73ff50cc1fda5367fbf151c4b9f081108a36cd4ad527599cecff` |
| `scripts/inventory_seedsigner_ast.py` | `846b96c168cb278e20cc639d3de491be5fccbe2047db5432c2b97f1a692d93ce` |
| `scripts/inventory_workflows.py` | `144160d050287b2ee7e957f74dd64019645a62fd32ba3129167a75317cfdf761` |
| `scripts/cargo-env.sh` | `a8f0249016d74efe1615f1cd744e12ed31408fded9c7b801bef8f45ca0400c7d` |

## What ran on x280, and what did not (2027-01-02; Python 3.14.10, Pillow 13.0.0; no embit, qrcode, urtypes)

RAN: the `--help` of `executor.py`, `compare.py` and `inventory_workflows.py`; `inventory_seedsigner_ast.py`, the same in every run of the day:
64 files, 25,638 lines, 342 classes; `inventory_workflows.py` on the crate of this tree with no recording on either side: 117 upstream Views,
25 named by the frontend (unverified), 92 missing, 24 routes not built, the figures of `docs/seedsigner.md`; `compare.py` on two recordings the test writes;
`executor.py --check-pin` on a wrong pin (exit 2, nothing written); `tools/test_seedsigner_tools.py`.

NOT_RUN, for want of the modules above on this host:
- `make_stories.py` stops at make_stories.py:76 (`No module named 'embit'`) and writes nothing. Seen with a stand-in for
  `embit.bip39.WORDLIST` (the English list of the `bip39` crate's source, not committed): the four files come out byte
  for byte as committed (59 stories, 4,653 keys). A preview, not the proof: the proof is the test's, where `embit` is.
- `executor.py` on `spec/seedsigner/stories/p0.json`: with this venv every journey is recorded with `error:
  ModuleNotFoundError: No module named 'embit'`, exit 1, and a JSON per story is written all the same. Seen with stand-ins for
  the three modules, from a directory that is no repository: the ten journeys play to their last key in 12 s (the key pressed on
  the Version screen draws no step). From inside the checkout of specte-rs, `p0_settings_menu` waits after the choice of Version
  and ends by the time limit (Known limits, 5). Not a result: the libraries were stand-ins.
- `compare.py` and `inventory_workflows.py` on real recordings (the executor's; the frontend's, by `cargo test` with `SPECTE_STORY_OUT`):
  neither was made here. `scripts/cargo-env.sh`: not sourced.

## Known limits (left as they were)

1. `--upstream` means two things: `ssref/executor.py` and `ssref/make_stories.py` take `<checkout>/src` (executor.py:81,
   make_stories.py:30), `scripts/inventory_seedsigner_ast.py` the checkout (line 92). Given the checkout, `make_stories.py`
   fails with `No module named 'seedsigner'`.
2. The docstring of `executor.py` (line 28) says `python3 -I -m ssref.executor`: `-I` keeps the current directory off
   the path, so `ssref` is not found. From `tools/seedsigner/`, `python -m ssref.executor` works; from anywhere, the line above.
3. The docstrings and the page `compare.py` writes name the layout of the campaign (`ref/ssref/executor.py`, `ref/out`,
   `evidence/stories-rust`: compare.py:17, 186-188). The tools are here now.
4. A journey that stops before its last key (a key the screen does not take, 200 frames, a power screen, the time limit
   of executor.py:500-501) is recorded with `error: null`, or with the time-limit error as the signal lands: `JourneyComplete`
   and `JourneyError` return the upstream's `StopFlowBasedTest` (executor.py:61-72), the `except` clauses at executor.py:504-506
   never match, and the Controller's loop catches that exception itself (`seedsigner/controller.py:316`). Compare `keys_played`
   with the length of the story's `keys`; the exit code (executor.py:591) only says that no story recorded an error.
5. The Version screen reads git with `os.popen("git ...")` in the working directory of the process (`seedsigner/helpers/version.py:556-618`)
   and the executor changes no directory (executor.py:546-556): run from inside a checkout of specte-rs, the reference records
   that repository's branch, remote and commit time as SeedSigner's version. The test runs the executor from no repository.
6. `inventory_seedsigner_ast.py` tells third-party imports from the standard library by a hand-written set (lines 126-129)
   that names `qrcode` and `PIL` as standard and omits `argparse`, `pathlib`, `subprocess` and more: at the pin `third_party_imports`
   lists fourteen standard modules and neither of the two. `imports` is right; the roots not standard: PIL, RPi, embit, picamera, pyzbar, qrcode, spidev, uhashlib, urtypes.
7. `scripts/cargo-env.sh` is the environment of that lane's sandbox (a target directory under `/tmp`, line 4), not this
   repository's rule for a build cache.

## The test

`.venv/bin/python tools/test_seedsigner_tools.py`: what needs the upstream tree skips where it is not read (`SEEDSIGNER_UPSTREAM=0`,
or no `$SPECTE_UPSTREAM_ROOT/seedsigner/src`); what needs the upstream's Python requirements looks in `SEEDSIGNER_PYTHON`,
else in the interpreter, and skips naming what is missing. Not in the list of the gate (`tools/gate.sh`, "Never a glob").
