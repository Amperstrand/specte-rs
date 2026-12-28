# A Satochip slot in a job VM

The farm's hands-on work runs in ephemeral job VMs, never as root on a bench host (the owner's
ruling of 2026-12-27). A job VM is made by the factory of `Amperstrand/kali-live-headless`
(`tools/ci-jobvm.sh`, its `docs/ci-jobvm.md`): an image of the `javacard` profile, one VM for
one job, destroyed with its layer when the job ends, no route but an allowlisted egress proxy,
and no sudo for the job. This page says what such a job is lent, what it proves, and how it is
run. The consumer itself is `jcslot.py` next to this page; its `README.md` has the contract of
a slot in general.

## What the job is lent

The job user cannot bring a slot up: a service of the VM, root at boot, brings **one** slot up
and lends it to the job. Nothing of it is in the environment; it is on the filesystem:

| path | what it is |
|---|---|
| `/run/javacard/<slot>/pcscd.comm` | the socket of a private pcscd, the only way to the card. The consumer sets `PCSCLITE_CSOCK_NAME` to it for every process it starts, and never reaches a system pcscd (a job VM has none) |
| `/run/javacard/<slot>/status.json` | `{"ready": true, "slot", "reader", "pcsc_socket", "manifest_sha256", "cap_sha256", "gp_list"}` when the slot is up; `{"ready": false, "reason"}` when the service could not |
| `/usr/share/javacard-slots/<slot>.json` | the manifest of the slot, `amperstrand.javacard.slot/v1` (the farm's `reports/javacard-farm/slots/`) |

`jcslot.py` takes the slot from there when `JCSLOT_PCSC_SOCKET` is not set and `/run/javacard/`
is: the slot `JCSLOT_SLOT` names (default `vjc-satochip-0.16-0.2`), its `status.json` polled
until it says `ready` (up to `JCSLOT_WAIT` seconds, 120 by default: the service starts with the
VM and may be behind the job), then the socket from `pcsc_socket`, the reader from `reader`
(`JCSLOT_READER` names another), and the manifest, checked against the `manifest_sha256` the
service wrote. A slot that never says ready, or says `ready: false`, is refused with its reason
(exit 2); nothing lent at all is exit 99, and the test of a real slot skips.

## What the job proves, and what it does not

- **It proves L1, application**: the protocol of specte-rs's Satochip client against the
  applet instance of the slot — SELECT, GET STATUS, SETUP, the import of the public test vector,
  the account key and one signature, judged on the host from the words (`jcslot.py journey`).
- **Over the client's own pcsc path.** Every APDU travels the consumer's own transport,
  `PcscCard` (`rust/satochip/src/pcsc.rs`), over pcsc-lite to the private pcscd of the slot:
  the reader is enumerated, the card connected, its ATR read. That is the pcsc-lite part of L2
  on the path; the result says **L1** alone, because the rest of L2 — a card taken out and put
  back, a reset, a warm cycle — needs a control socket, which a job is not lent.
- **It proves nothing of L3 or L4**: no USB level (a host kernel and libccid against a gadget),
  no physical reader and no physical card. And as on any simulator: none of what a secure
  element is trusted for. That the applet is the CAP that ships is the service's word, named in
  the manifest and hashed in `status.json` (`cap_sha256`); the backend is the manifest's.

The result is `amperstrand.javacard.result/v1` (`jcslot.py evidence`): the slot and the sha256
of its manifest, the consumer and its commit, the backend, the level, the steps with their
status words, `pass` or `fail`, and the sha256 of the record of the run. No PIN, no words.

## The runbook, in four commands

Each is said in full in `Amperstrand/kali-live-headless`, `docs/ci-jobvm.md` — the sections
named beside them; this page does not repeat them.

```
tools/ci-jobvm.sh image build --profile <the javacard profile>                  # 1. the image: sections 2 and 3, "The images"
tools/ci-jobvm.sh run --repo Amperstrand/specte-rs --jobs 1                     # 2. BY HAND: the factory; it prints its session label
gh workflow run javacard-lane.yml --repo Amperstrand/specte-rs --ref REF -f lane=ci-…   # 3. the dispatch, naming that label
gh run download <run> --repo Amperstrand/specte-rs -n runner-jcslot-result     # 4. the result and its record
```

- The image is the `javacard` profile carrying the toolchain of specte-rs (the lane's,
  kali-live-headless #109); a factory finds the image of a repository by the profile's project
  (section 3, "The images").
- The factory is started by hand, and only a dispatch that carries the label it printed
  reaches the VMs of that run (section 7, "Trigger policy"). The workflow is dispatch-only —
  never on push, never on pull_request: CI on our hardware is manually approved and manually
  triggered. A dispatch with another label waits for up to 24 h, then fails.
- The job (`.github/workflows/javacard-lane.yml`, `timeout-minutes: 30`) builds `satochip-tool`
  from the checkout with the image's cargo, waits for the slot (`jcslot.py check`), reads the
  card (`status`), runs the journey (`journey --record`), and writes, prints and uploads the
  result (`evidence runner-jcslot-result.json`, the artifact `runner-jcslot-result`). The
  journey sets a factory-fresh card up; a slot is disposable, and the next job has a new one.

## What the job needs of the image

The run installs nothing (the job has no sudo, and PyPI is not on the allowlist): the image
has `cargo` with the toolchain `rust/rust-toolchain.toml` pins (1.100.1), a C compiler,
`libpcsclite-dev` (the `pcsc` crate builds against it), and `python3` with `cryptography`.
The crates come from `crates.io` and `static.rust-lang.org`, which the allowlist names
(section 6). The journey needs no package beyond those: it takes the public vector and the
arithmetic of the keys from `journey.py`, and never `commands.py` (which imports `mnemonic`).
It needs RIPEMD-160 in the Python's OpenSSL (`journey.hash160`). Measured 2026-12-27:
Debian 13's libssl 3.5.10 serves it from the DEFAULT provider, and CPython 3.13 takes every
digest by `EVP_MD_fetch` (Ubuntu 24.04 is the same) — the legacy provider is neither loaded nor
needed; the worry dates from OpenSSL 3.0.0, where RIPEMD-160 was legacy-only. The javacard
image gates it at build time. Where a host has none, the step that derives the key on the host
fails and says so, rather than passing on the vector alone.

## What a VM on the HP proved, and what waits (2026-12-28)

Local mode, by hand (`kali-live-headless` `tools/javacard-first-run.sh`, the javacard image
built on the HP; Amperstrand/amperstrand-ops PR #427 carries the evidence), three runs:

- **Held:** the preflight of the workflow's first step — `cargo`/`rustc` 1.100.1, Python 3.13.5
  with `cryptography` 43.0.0, `libpcsclite` 2.3.3, `hashlib.new("ripemd160")` — and
  `cargo build --locked -p specte-satochip --features tool --bin satochip-tool` finished in
  51 s from the carried checkout, with no `.git` in it.
- **Held:** the kit reached the VM on the seed disc as a licensed input, was taken off at boot,
  passed its eleven digests, and the CAP came through the egress proxy and verified against the
  manifest.
- **Held:** `jcslot.py check` reads the slot's verdict and refuses with its reason the moment
  the service writes it.
- **Not yet:** `ready`. The simulator is refused execution where the service unpacks the kit
  (`/run/ci-jobvm-licensed`, and Debian mounts `/run` `noexec`), so the lane never came up and
  `status`, `journey` and `evidence` have not run against a real slot. The factory side's fix
  and the next run are in that PR's `HANDOFF.md`.

Still the lane's to prove after that: `runs-on` matching a VM of the label (else the job
waits), the socket usable by the job user, the card answering the journey, and the result
reaching the artifact. `test_jcslot.py` covers the consumer's side of each with stand-ins.
