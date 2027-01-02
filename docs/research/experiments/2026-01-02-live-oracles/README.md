# The live oracles of Krux and SeedSigner: four batches on the HP (2026-01-02)

A report: it says what was true at its commits, and is not rewritten. The lane is
**WALLET-BEHAVIOR-08, leg 2** (amperstrand-ops #840); the page written from this evidence is
`docs/wallets-run.md`; the tools are `tools/wallets/oracles/` (their README says how they run).
Every number below was read from a file under `~/.cache/wb08/results/` on x280 on 2027-01-02
(between 08:22Z and 08:36Z), or computed from those files by the one-line scripts named where
it is; nothing is taken from another page.

**Question.** What do the two upstream wallets do, live, with the inputs a user or a QR code
can give them — and can that be recorded so that two recordings agree?

**Answer, in short.** The real upstreams at their pins ran headlessly in a disposable VM of the
HP job host, driven over the console protocol of `specte-device`'s loopback, four times. In the
three batches after the first fixes, every state was reached again by a second recording and the
two agreed: 2,847, 3,095 and 86 states, zero drift. The comparative page says what the screens
showed; this directory keeps what the numbers rest on.

## 1. What was run

An **oracle** is the real upstream application, at its pin, run headlessly and deterministically
as a process that speaks the console of the loopback: one JSON command a line on its standard
input, a `screen` event and an `ack` back (`tools/wallets/oracles/README.md`). The **explorer**
(`explore.py`) walks an oracle by its shortest journeys: a state is what the device shows when
it waits for an input, keyed on `(screen, title, note, message, controls, popup)`; to try the
inputs a state offers, it boots the oracle again, replays the journey that reached the state and
sends one more command (one **boot** an edge). With `--verify` every shortest journey is replayed
a second time: a state is **verified** when the two recordings agree at every step, and an edge
is **drift** when they do not. With `--hypotheses`, every open scan is also offered prepared
**frames** — the text of a QR code, each a named hypothesis (`frames.py`, `hypotheses.py`): a
valid PSBT for the loaded key (F1-wpkh), a PSBT of another key (F2-other), garbage (F3-garbage),
a truncated PSBT (F5-truncated), a high fee (F4-highfee), a PSBT without its input's UTXO
(F4-no-utxo), a wallet policy (F6-policy), SeedQRs and phrases (F7, F9), a message to sign
(F8-signmessage). At most 6 frames a scan were offered (`WB08_FRAMES_PER_STATE=6`).

**Where.** The HP job host hp-tg01 (`192.168.13.237`), in a disposable VM started by
`ci-jobvm.sh shell` from the lane's private store with the stock `ops` image — **no image was
built**. The VM had no network need: everything travelled on its seed disc in one bundle
(380,739,129 bytes at the last batch; the VM's own line says `bundle 364M`): a standalone CPython
3.12.14, a wheelhouse of 21 wheels, the two upstreams at their pins as trees, and Debian 13's
libzbar chain. No X: `SDL_VIDEODRIVER=dummy` and
`opencv-python-headless`. Eight oracles ran at once (`WB08_JOBS=8`), one process a core while it
boots.

**The pins.** Krux: selfcustody/krux `v26.11.0` (`659df8d`) with its submodules, the Amigo
(`maixpy_amigo`). SeedSigner: SeedSigner/SeedSigner `cffdf248` (the Version screen, read
live, says `cffdf24`; the timestamp it shows is that of the tree's files in the bundle, the
upstream's own fallback outside a repository). The network is `regtest` (Krux's `test`). The key is the
lab's public test mnemonic, fingerprint `73c5da0a`; the other phrase of the frames is `244c267a`.
**embit:** SeedSigner 0.8.0 as it pins it. Krux pins its vendored `vendor/embit` (0.8.1): in
batches 1 and 2 the oracle ran the wheelhouse's PyPI `embit==0.8.0`; from batch 3 the job gives
the oracle's process `PYTHONPATH=<krux>/vendor/embit/src` (`explore.py --env`, recorded in the
graph's `env`). The two differ only in signing (under 0.8.0 a live "Sign to QR code" ends on an
error page), which no journey of batches 1 and 2 reached.

**The commit of the tools, per batch.** The payload of each batch is a commit of the lane's
payload repository; the table names the commit of `wb08/02-run` whose files under `tools/` are
blob-identical to it (compared by git blob hash on 2027-01-02): batches 3 and 4 differ from
theirs in two test files only, which the job does not run.

| batch | payload | tools = `wb08/02-run` at | VM | started → ended (UTC, the VM's own `started`/`ended`) |
|---|---|---|---|---|
| run-1 | `9d892c2` | `0857cd7` (6 files identical) | 4 vCPU / 5120 MB | 02:10:12Z → 02:28:05Z (1,073 s) |
| run-2 | `46aeea7` | `3eadc14` (12 identical) | 6 vCPU / 6144 MB | 04:43:06Z → 05:44:29Z (3,683 s) |
| run-3 | `b112a92` | `84f3fc9` (13 of 15) | 6 vCPU / 6144 MB | 06:46:58Z → 07:52:22Z (3,924 s) |
| run-4 | `fd038b7` | `3980658` (13 of 15) | 6 vCPU / 6144 MB | 08:11:33Z → 08:13:29Z (116 s) |

The VM sizes are the launcher's parameters as the lane recorded them (`launch-run.sh`: 6/6144
only while no other VM was live); the HP's own logs were not re-read for this page.

## 2. The four batches

The scope is each batch's `wb08.env` (jobs 8 and `--verify` everywhere; the depth, the budget in
seconds and the cap in states are the explorer's).

| batch | wallet | setups | keys | depth | budget | cap | hypotheses |
|---|---|---|---|---|---|---|---|
| run-1 | Krux | login, home, disclaimer | PRESS, KEY1, KEY2 | 10 | 3000 s | — | off |
| run-2 | Krux, SeedSigner | krux login, home, disclaimer; seedsigner home, key | Krux: PRESS, KEY1, KEY2 and the three long presses; SeedSigner: UP, DOWN, LEFT, RIGHT, PRESS, KEY1–KEY3 | 10 (Krux 6) | 1500 s (Krux 3000 s) | 1000 (Krux 2000) | off |
| run-3 | Krux, SeedSigner | krux home; seedsigner sign, home, key | the six | 6 (Krux), 9 (SeedSigner; sign 8) | 1800 s (Krux), 1500 s (sign 600 s) | 1500 (Krux), 1000 (sign 600) | on, 6 frames a scan |
| run-4 | Krux | krux sign | the six | 5 | 900 s | 600 | on, 6 frames a scan |

The setups (`hp_job.sh`): `krux:login` is PRESS, PRESS (the loader's menu); `krux:home` is PRESS,
PRESS, `mnemonic` (the review of the words); `krux:sign` the same then Go, Load Wallet, Sign,
PSBT, Load from camera (the open PSBT scan with the key loaded); `krux:disclaimer` nothing, on a
device that has not acknowledged the version (`--acknowledged false`; in batch 1 the oracle
ran acknowledged by a defect of the job, so that setup's root was the login menu — batch 2
proves the fix: its root is `Disclaimer.show`); `seedsigner:home` nothing; `seedsigner:key`
`mnemonic`, at Finalize Seed; `seedsigner:sign` `mnemonic`, Done, Scan transaction.

### Per setup

From each `summary.json`; *a screen* is a state symbol with its title, once
(`explore.py`, "screens"): the batches 1 and 2 have no `screens` in their summaries (the count
was added later), so theirs were computed here by the explorer's own definition over
`graph.json` — the same computation reproduces the five summaries of batches 3 and 4 that carry
it (140, 68, 87, 60, 40). `*` marks a computed value.

| batch | setup | states | screens | edges | boots | seconds | depth | stopped by | verified | drift edges | hypothesis edges |
|---|---|---|---|---|---|---|---|---|---|---|---|
| run-1 | krux-login | 128 | 56 * | 674 | 806 | 317.2 | 10 | — | 127 | 4 | — |
| run-1 | krux-home | 231 | 132 * | 1,283 | 1,517 | 445.8 | 10 | — | 231 | 7 | — |
| run-1 | krux-disclaimer | 119 | 51 * | 643 | 766 | 298.8 | 10 | — | 116 | 3 | — |
| run-2 | krux-login | 234 | 56 * | 1,545 | 1,782 | 401.0 | 6 | — | 234 | 0 | — |
| run-2 | krux-home | 798 | 118 * | 3,539 | 4,338 | 543.7 | 6 | — | 798 | 0 | — |
| run-2 | krux-disclaimer | 168 | 48 * | 1,001 | 1,172 | 228.1 | 6 | — | 168 | 0 | — |
| run-2 | seedsigner-home | 1,001 | 28 * | 6,916 | 8,148 | 800.5 | 9 | max-states | 1,001 | 0 | — |
| run-2 | seedsigner-key | 646 | 79 * | 6,109 | 6,888 | 1,698.6 | 9 | budget | 646 | 0 | — |
| run-3 | krux-home | 891 | 140 | 3,975 | 4,867 | 675.7 | 6 | — | 891 | 0 | 18 |
| run-3 | seedsigner-sign | 451 | 60 | 2,528 | 3,072 | 721.3 | 6 | budget | 451 | 0 | 56 |
| run-3 | seedsigner-home | 1,003 | 68 | 6,923 | 8,123 | 824.5 | 8 | max-states | 1,003 | 0 | 70 |
| run-3 | seedsigner-key | 750 | 87 | 6,458 | 7,297 | 1,690.0 | 8 | budget | 750 | 0 | 56 |
| run-4 | krux-sign | 86 | 40 | 468 | 556 | 104.7 | 5 | — | 86 | 0 | 6 |

Per batch, the sums of those rows (states of one setup are not comparable with another's: the
same screen is a state of each):

| batch | states | edges | boots | exploring (s) | verified | drift | hypothesis edges |
|---|---|---|---|---|---|---|---|
| run-1 | 478 | 2,600 | 3,089 | 1,061.8 | 474 | 14 | 0 |
| run-2 | 2,847 | 19,110 | 22,328 | 3,671.9 | 2,847 | 0 | 0 |
| run-3 | 3,095 | 19,884 | 23,359 | 3,911.5 | 3,095 | 0 | 200 |
| run-4 | 86 | 468 | 556 | 104.7 | 86 | 0 | 6 |

The frame corpus is the same in every setup of a wallet: `sha256(frames)` `800974ca…2963` (Krux,
14 frames) and `62147051…3d73` (SeedSigner, 15: one more, the CompactSeedQR), in every summary of
batches 3 and 4.

## 3. Verification

- **What the VM wrote is what is here.** `job.sh` ends with a `SHA256SUMS` of `.ci-out/`, in the
  VM; on x280, `sha256sum -c SHA256SUMS` over each extracted batch read OK for every entry at
  08:22:54–57Z: run-1 17 of 17, run-2 25 of 25, run-3 27 of 27, run-4 11 of 11. `MANIFEST.sha256`
  here names every file under `~/.cache/wb08/results/` (90 files, 88,041,508 bytes, hashed at
  08:35Z) with its digest and its size; the file says how to check it.
- **Two recordings a state.** Every shortest journey was replayed a second time inside the
  batch (`--verify`): a state counts as verified when the two recordings agree at every step.
  Batches 2, 3 and 4: every state verified, drift 0. Batch 1: 474 of 478 verified and 14 drift
  edges, one closed console and 7 boots with no first screen.
- **What batch 1's drift was.** The 14 drift edges, by their own texts (`graph.json`): 4 a
  replay whose recording differed at step 4, 3 a boot with no first screen, 2 a refused `no row
  Settings`, 3 a refused `no row < Back`, 2 a `mnemonic` refused because the upstream was not
  where a mnemonic is entered. The lane's triage of that day (`REPORT-run-2.md`, x280) names
  three causes, all in the oracle and the job, none in the wallet: every oracle emptied the
  checkout's shared simulator storage at boot, so parallel oracles read one another's; the
  oracle never read back the settings it had just written (a mainnet key menu where testnet was
  meant); and the first input of a replay was sent before the first screen was up. Each state
  that drifted was replayed eight times after the fixes — 144 replays, 0 mismatches, on x280 —
  and batch 2 on the HP is the proof: drift 0 in 2,847 states.
- **The copies here are the originals.** The 28 files of this directory were compared with `cmp`
  against their sources at 08:32:21Z: none differs.

## 4. What is here, and what is not

Here (2,164,583 bytes): the `summary.json` and the `report.md` of every setup under
`run-N/<setup>/`, and the cross-check of batch 1 (`run-1/crosscheck/crosscheck.md`,
`crosscheck.json`). Not here, by size, all named in `MANIFEST.sha256` and kept under
`~/.cache/wb08/results/` on x280 (`/home/user/.cache/wb08/results/`, not in any repository):

| what | bytes | why it matters |
|---|---|---|
| `graph.json` (13) | 14,381,730 | every state with its full `screen` object and every edge |
| `journeys.jsonl` (13) | 11,188,421 | the shortest journey of every state |
| `stderr.log` (4) | 57,162,369 | what the oracles said on their stderr |
| `*-frames.json` (8), `evidence-krux.live.json` (1) | 75,392 + 715,393 | the frame corpus (the same file at two places a setup); the evidence file in the shape of #829's `evidence.py` |
| `SHA256SUMS`, `console.log`, `SUMMARY.md`, `started`, `ended` (16) | 37,737 | the VM's own sums and timeline |
| the three fetched `.tar.gz` (3) | 2,315,883 | what `scp` brought back, as it came |

The graphs and the journeys together are 25,570,151 bytes (25.6 MB), over the size this tree
keeps; a successor who needs a state's full observation reads it there.

## 5. How to read the numbers

- **States are not screens.** A keypad makes a state of every cursor position: in batch 2
  `SeedMnemonicEntryScreen` is 775 of the 1,001 states of `seedsigner-home` and
  `Page.capture_from_keypad` 430 of the 798 of `krux-home` (counted over `graph.json`), against
  28 and 118 screens in those setups. A statement of coverage counts screens.
- **A state is one key.** Two journeys that land on the same key — a PSBT for the key and a PSBT
  of another key that show the same review, for instance — are one state, expanded once, from
  the shortest journey that reached it first. What follows such a state is proven for that
  journey only: `docs/wallets-run.md` says where that binds.
- **A budget stops a walk, a cap stops a count.** `stopped_by` names the one that ended a setup;
  `unexpanded` in a summary is the number of states whose inputs were not all tried.
- **The endings are intended.** Every `ended` edge is a power-off, a restart or a reboot the
  journey asked for: Krux's `Are you sure?` › Yes, `Restore factory settings and reboot?` › Yes,
  `Permanently remove all stored encrypted …` › Yes; SeedSigner's `Reset / Power` › Restart or
  Power off (12 such edges a SeedSigner setup). The SeedSigner oracle ends its run on Restart and
  Power Off where the Rust device stays on the screen (`tools/wallets/oracles/README.md`).

## 6. The dead ends under the oracle

Edges that are neither a transition nor an ending, the same in every batch that reaches them
(`graph.json`, outcome `timeout`, "no acknowledgement in 60 s"):

- Krux, **Settings › Hardware › Touchscreen** (`click:Touchscreen` at `Page.run/Menu.run_loop`):
  the upstream's `DeviceTests.test_touch` waits for touches, and the oracle's `tap` is not
  something the explorer offers.
- Krux, **New Mnemonic › Via Camera › Proceed? › Yes** (`click:Yes` at
  `Login.new_key_from_snapshot/Page.prompt`): `CameraEntropy.capture()` never completes on the
  black frames of the simulator's camera.

These are the upstream's own waits under a device the oracle does not model, not findings about
the wallets. A reader of a summary counts them under `timeout`.

## 7. The job on the HP, as it ran

For a successor who wants a fifth batch (the full scout's recipe and the launchers are the
lane's, kept on x280 under `~/.cache/wb08/recipes/` — `RECIPE-hp-vm.md`, `launch-run.sh`,
`ORACLE-PROTOCOL.md` — and not in this tree):

1. **The payload** is a git repository of plain files (the bundle, `job.sh`, `wb08.env`, the
   oracle tools, a `SHA256SUMS`), copied to the HP under the lane's own `/scratch/<issue>/<job>/`
   and owned by root (git in the door refuses a repository of another uid). The bundle is
   unpacked in the VM from the payload: no download, no pip in the VM.
2. **The VM** is started from the lane's private store (a byte copy of the factory's core and
   layers, bound over the path the image's header names inside a private mount namespace, so the
   factory's store is never written):
   `/toolchain/ops-ci/enter.sh … env CI_JOBVM_STORE=<store> bash ci-jobvm.sh shell --profile ops.sh --dir <payload> --smp 6 --mem 6144 --max-lifetime 21600 --artifacts <results>/run-N.tar.gz -- bash /home/runner/work/job.sh`.
   The payload goes in on the seed disc (≤ 2 GiB); when the command ends the VM tars `.ci-out/`
   out through a second serial port into the `--artifacts` file.
3. **Inside**, `job.sh` reads `wb08.env`, sets `SDL_VIDEODRIVER=dummy`, puts the carried libzbar
   on `LD_LIBRARY_PATH`, runs `tools/wallets/oracles/hp_job.sh <wallet …>` with `WB08_BUNDLE`,
   `WB08_OUT` and `WB08_WORK`, returns the job's own status, and writes `started`, `ended` and
   the `SHA256SUMS`.
4. **Back on x280**: `scp` the `.tar.gz`, extract under `~/.cache/wb08/results/run-N/`,
   `sha256sum -c` its `SHA256SUMS`, and read `out/*/summary.json` and `report.md`.
5. **Before the launch**: `ps … | grep qemu-system` on the host (6 vCPU and 6 GB only while no
   other VM is live; 4 and 5 GB otherwise), the ops check-in for the place, and nothing of
   another lane's directories. **After the last batch**: the lane removes its `/scratch/<issue>/`
   (list it first).

What a batch costs: a setup's time is its boots. With eight oracles at once, 8,148 boots took
800.5 s in SeedSigner's `home` (batch 2) and 556 took 104.7 s in Krux's `sign` (batch 4): 0.2 s
a boot of wall-clock, boots and the second pass of `--verify` together (the summaries' `boots`
and `seconds`).

## 8. What was not run

- Specter-DIY has no live oracle here: its legacy simulator stays with the gate's image
  (amperstrand-ops #822, #838).
- No batch has a card in the slot, a hardware-wallet slot, a printer, or the other boards of
  Krux; time is frozen while an oracle waits, so no screensaver, no auto-shutdown and no notice
  that times out was ever reached by itself. SeedSigner's tools that make a seed of entropy
  (dice, camera, coin) were not driven. Krux's `tap` was not offered by the explorer (the
  explorer offers buttons and rows), so the touch gestures of the upstream are unreached.
- The frames offered were at most 6 a scan, in a fixed order: at a transaction scan, both
  wallets got F1-wpkh, F2-other, F3-garbage, F4-highfee, F4-no-utxo and F5-truncated; so F1-pkh
  and F4-unverified were never offered to a live transaction scan, and Krux's `krux:sign` got no
  F6-policy or F8-signmessage either. `WB08_FRAMES_PER_STATE=14` and a deeper walk would.
- The text of a signed PSBT's QR code is in no artifact: the signed state was reached (Krux
  `Home._sign_menu/Page.display_qr_codes`, SeedSigner `PSBTSignedQRDisplayView`) and verified,
  but nothing decoded the code. The next refinement is a `proof` field read from the live PSBT
  object (the count of partial signatures, the txid).
- The cross-check against the catalogue of leg 1 (#829) was run for Krux and batch 1 only; the
  SeedSigner graphs and the later batches were not put through `crosscheck.py`.
