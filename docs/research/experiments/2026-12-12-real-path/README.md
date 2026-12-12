# The normal path of the loopback runs the real wallet (2026-12-12)

Lane `real-path`: issue #288, pull request #292. Everything below ran at `a2d0156` (the lane on
`origin/main` `8805fa4`), unless a line says otherwise. Host: ai-legion; toolchain 1.100.1
(`rust/board/rust-toolchain.toml`); the tree of the legacy at `fa39eb7`
(`SPECTER_LEGACY_ROOT=/root/src/specter-diy`), the commit the spec names (`legacy_commit` of
`rust/model/spec.json`). Nothing ran on a board.

## Five questions of scope

1. **The obligation** (#288): the loopback example (`rust/board/device/examples/loopback.rs`) and
   its console (`rust/board/tools/loopback_console.py`) came up with the recorded answers
   (`specte_model::VectorCrypto`) unless `--wallet=real` / `--real` was passed. Every run that
   forgot the flag was green on the stand-in and said so in one field of `!identity` alone.
2. **The capability:** the same command lines now run the wallet (`RealCrypto` behind
   `TimedCrypto`, the entropy of the host), and `!identity` says `"wallet": true`,
   `"crypto": "specte-wallet"`, `"entropy": "host-urandom"`. The recorded answers stay behind
   `--wallet=recorded` (`--recorded` on the console), and `!identity` says `"crypto": "recorded"`
   there. The stand-ins of the peripherals (card image, USB wire on TCP, the console for taps)
   are not touched.
3. **The reuse:** `specte_device::timed::TimedCrypto`, `specte_crypto::RealCrypto::with_entropy`,
   the `HostEntropy` of the example, `specte_model::VectorCrypto`, `loopback_console.py`,
   `tools/run_stories.py --target serial`, `rust/board/tools/journey.py`, `sdcard.py make`.
   Nothing of the model, the wallet or the crypto was written again; the tools that already
   passed `--wallet=real` (`journey.py`, `commands.py`, `test_sdcard.py`, `sparrow_card.py`,
   `qr_evidence.py`, `qr_payloads.py`, `usb_wire.py`) are unchanged and keep working.
4. **The smallest slice:** `specte_device::WalletMode` (`rust/board/device/src/wallet.rs`: the
   default is the real wallet, `--wallet=real` selects it too, `--wallet=recorded` selects the
   recorded answers, another value is refused with exit 2); `DeviceArgs::parse` and
   `build_device` of the examples read it; the console has `--recorded` (and `--real`, now the
   default: the two together are refused); `rust/board/README.md` says the new default; the
   ledger is written again. Not in it: `VectorCrypto`, the tools that opt in by themselves,
   the shard tool (its `--real` still starts the real wallet), anything that judges.
5. **The independent test:** `rust/board/tools/test_loopback_console.py` (`TheWalletIdentity`)
   starts the console with no flag, with `--real` and with `--recorded`, and reads `!identity`
   and `!status` over its socket. On the example of `main` (`2e951f9`) two of its three tests
   fail (`fail-on-main.txt`); on this head the 14 tests of the file pass (`tests.txt`). Beside
   it `rust/board/device/tests/loopback_wallet.rs` judges `WalletMode` and the `!identity` of a
   session on both paths, on the host.

## What ran, and what came out

The stories over the console of the loopback (`tools/run_stories.py --target serial --wipe`,
the default pacing, a card image of 8 MiB with a fresh copy per connection), each path on a
console of its own. The counts are `result.json`; the logs are under `logs/`.

| File | Recorded answers (`--recorded`) | Real wallet (the default) | Differences of trace |
|---|---|---|---|
| `recorded` | 38 of 38 pass, 0 skipped, 0 fail | 38 of 38 pass, 0 skipped, 0 fail | 0 |
| `edges` | 59 of 59 pass, 0 skipped, 0 fail | 59 of 59 pass, 0 skipped, 0 fail | 0 |
| `wallet_types` | 4 of 4 pass, 0 skipped, 0 fail | 4 of 4 pass, 0 skipped, 0 fail | 0 |
| `ways_back` | 13 of 13 pass, 0 skipped, 0 fail | 13 of 13 pass, 0 skipped, 0 fail | 0 |
| `legacy_v1.json` (not a suite of the gate) | 29 of 29 pass, 0 skipped, 0 fail | 29 of 29 pass, 0 skipped, 0 fail | not compared |
| `divergences_v1.json` (not a suite of the gate) | 6 of 6 pass, 0 skipped, 0 fail | 6 of 6 pass, 0 skipped, 0 fail | not compared |
| `qr_payloads_v1.json` (not a suite of the gate) | 19 of 19 pass, 0 skipped, 0 fail | 19 of 19 pass, 0 skipped, 0 fail | not compared |
| `research.json` (not a suite of the gate) | 1 of 1 pass, 0 skipped, 0 fail | 1 of 1 pass, 0 skipped, 0 fail | not compared |

- **Stories that pass on the recorded answers and fail on the real wallet: none**, of 169 on each
  path. Nothing was changed in a story, a mock or a stand-in.
- **No verdict tells the two paths apart**, and in the four suites no step of a trace does: a
  green suite on the stand-in looks exactly like a green suite on the wallet. The four suites
  send no request of the host (none of their 114 stories has a `host` step); the files that do
  (`legacy_v1.json`: 11 stories, 3 with `sign`) pass on the wallet too, `host.sign_confirm` with
  the signature of the legacy vector. The recorded `sign` answers that vector without reading the
  sighash or what was confirmed (`rust/model/src/crypto.rs:832`), which is why the pass looks
  the same. What does tell them apart is `!identity` (`identity.txt`):

  | | no flag | `--wallet=real` | `--wallet=recorded` | `--wallet=bogus` |
  |---|---|---|---|---|
  | `!identity` | `"wallet":true,"crypto":"specte-wallet","entropy":"host-urandom"` | the same | `"wallet":false,"crypto":"recorded","entropy":"not built in"` | refused, exit 2 |
  | `!status` | `"crypto":{"phrase":{..}}` | the same | `"crypto":null` | |

- The same 114 + 55 stories gave the same counts at `63f1beb` (the lane on `8958521`, before
  #287, #291, #293 and #290 were merged into it).

## The tests (`tests.txt`, `journey.txt`, `firmware-check.txt`)

- `rust/board`: `cargo host-test --locked --no-fail-fast -p specte-card -p specte-device
  -p specte-render`: 227 passed in 15 targets, 0 failed (2 new, in `loopback_wallet.rs`).
- `rust/board`: `cargo check --locked -p specte-board --target thumbv7em-none-eabihf`, without
  and with `--features wallet`: exit 0 both.
- `test_loopback_console.py` 14, `test_loopback_line.py` 3, `test_loopback_shard.py` 15,
  `test_fb_window.py` 2 (of #293), `test_sdcard.py` 11: all pass on the example of this head.
- `journey.py --loopback --real`: the 12 journeys pass (`register` and `session` are judged by
  Bitcoin Core).
- Run at `63f1beb` only, not again on this head: `test_usb_wire.py` whole (20 tests, 1 skipped:
  `hwilib` is not installed here) and `commands.py --loopback --real` (23 requests answered or
  refused as its table says).

## Found on the way, and not of this unit

- `rust/board/tools/test_usb_wire.py`, `TheConsoleTool::test_the_example_reads_the_flag_the_tool_writes`,
  is red on `main` since #293: it reads `examples/loopback.rs` for the parse of `--usb=`, which
  #293 moved into `examples/loopback/common.rs`. Of its 6 tests 5 pass and that one fails on this
  head (`tests.txt`). It is not changed here.
- A first run of the four other files on the real wallet was cut by a limit of 600 s that I had
  set for both paths together; nothing stalled (`wipe.confirm` alone: 11.8 s on each path), and
  the run above took 438 s on each path.

## Not done

- `tools/gate.sh` (a lane does not run it).
- The size of the image of the firmware was not measured. The new module is in the device crate,
  which the firmware links, and nothing of the firmware calls it; only `cargo check` above says
  the firmware still builds.
- The window example of #293 reads the same `DeviceArgs`, so it has the real wallet by default
  too; it was run by its two tests alone, not by a story.
