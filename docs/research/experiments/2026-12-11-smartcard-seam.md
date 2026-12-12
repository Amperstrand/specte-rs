# The smartcard seam in the model: what the legacy does, what the port answered for nothing, and the two tiers that need no hardware

Date: 2026-12-11 (`card-seam` lane, an `opencode` session). Issue: #137; the plan is
`2026-12-10-software-smartcard.md` in this directory, and this is its first task and its
fourth (measured, not built). Nothing was run at a bench and no card was touched: the card of
this note is a transcript in the tree. The seat `vcard-javacard` was not taken.

## Question

What does the legacy's smartcard keystore do, what did the port do behind its screens, and
what is the smallest seam behind which a card can stand without any hardware? And, for the
card that is simulated: what would it take to have the applet of the legacy on it?

## Method

Read: the legacy (`/root/src/specter-diy` at `fa39eb7`: `src/keystore/memorycard.py`,
`src/keystore/javacard/applets/*.py`, `src/helpers.py`), the applet of the legacy
(`Amperstrand/specter-javacard` at `563e0e8`, MIT: its two docs and `src/main/java/toys/`), the
spec of the flow (`spec/flows/keys.json`, `spec/menus.json`) and the model (`rust/model/src/`).

Measured: the two simulators, with `javap` on the jars and nothing built
(`2026-12-11-smartcard-seam/simulators-crypto-api.txt`); the fingerprint of the recorded card
with the `hashlib` the legacy runs on; the tests below.

## Result

### 1. The port answered a success for nothing

The screens of the keystore were in the spec since it was compiled, read from the source: no
recording reaches them, no story walks them, and `card_inserted` and `card_data` are set by no
row. The menu of the model does not honour `enabled_when`, so on 2026-12-11, with no card
anywhere:

| row | the legacy, without a card | the port, before | the port, now |
|---|---|---|---|
| Save key to the card | waits: "Smartcard is not inserted" | `prompt.card_encrypt`, then "Your key is stored on the smartcard now." | `progress.card_wait` |
| Load key from the card | waits | "Your key is loaded." | `progress.card_wait` |
| Delete key from the card, Confirm | waits | "Your key is deleted from the smartcard." | `progress.card_wait` |
| Get card info | an exception it did not expect | the sketch of the spec | `Unknown error: Card is not present` |

### 2. The seam

`rust/model/src/smartcard.rs`: the trait `Smartcard` with the four calls its screens make
(`present`, `fingerprint`, `secret`, `save_secret`), beside `Storage` and under it in `act`:
what a row asks of the card is asked before anything of the row is set. The name is the
legacy's (`MemoryCard.NAME` is "Smartcard", the state is `storage.smartcard`): `Card` and
`card` are the SD card everywhere else in the model (`set_card`, `AbsentCard`, `MemoryCard`,
`specte-card`).

- `AbsentSmartcard`: no card. It is what every model has by default, and it journals one line
  (`placeholder`, `smartcard`, `no card`).
- `RecordedSmartcard`: the card of a transcript (`rust/board/tools/card_record.py`). It answers
  that the card is in, its fingerprint, and nothing else: nothing inside the secure channel was
  ever recorded, so a call the transcript does not hold is refused with `Unrecorded`, never a
  made-up shape. A transcript whose SELECT was refused is a card without the applet (the
  virtual card as it is today: `6A82`).

The refusals are the lines of the legacy (`SmartcardError::line`): "Failed to communicate with
the card.", "Failed to select the applet", "Key is not saved", and, for an exception it did not
expect, the port's "Unknown error: …", as `saves` writes the errors of the SD card.

### 3. What the port says it cannot do

- **Save and load are refused with a card that answers.** What the legacy puts on the card is
  packed with the device secret and its AEAD (`serialize_data`, `aead_encrypt`), and the model
  has neither: the two end on a line that says so, and nothing is written. A delete is whole:
  it is the empty write of the legacy.
- **The PIN of the card, the channel and the random bytes are not calls of the model.** No
  screen reaches them without the keystore being the smartcard's from the boot on. They are in
  the module's documentation, with every APDU, for the backend that comes.
- **The wait has no end in the port.** Without a card the port goes to `progress.card_wait`, as
  the legacy does; the legacy leaves it when a card arrives, and the port has no event for that
  (the one row of the spec that leads there, after the swap, has none out of it either). The
  screen stays until the device starts over.
- **Info shows the line of `check_card` for a card it cannot select**, where the legacy shows
  its alert for an exception it did not expect.
- **A row the legacy disables is taken.** Without a card the legacy greys "Save key to the card"
  and a tap does nothing; the model has no disabled rows, so the tap goes to the wait screen,
  which is where the legacy goes when the card is pulled between the drawing of the menu and
  the tap.

### 4. What installing the applet of the legacy on the virtual card takes

Measured, not built; written on #137 with this note.

- **The simulator that is deployed cannot run the applet.** The applet names
  `ALG_EC_SVDP_DH_PLAIN` (3), `ALG_EC_PACE_GM` (5), `ALG_EC_SVDP_DH_PLAIN_XY` (6),
  `ALG_AES_CBC_ISO9797_M2` and `ALG_ECDSA_SHA_256`; the jCardSim 2.2.2 behind the bridge
  (built 2014, 344 classes) has `KeyAgreement` for algorithms 1 and 2 only, AES in CBC and ECB
  with no padding only, and no ECDSA with SHA-256. Its `KeyAgreementImpl` throws
  `CryptoException(3)`, no such algorithm, for everything else.
- **The fork has a simulator that can.** `simulator.jar` in `Amperstrand/specter-javacard`
  (542,499 bytes, sha256 `f482d64f…`, built 2020-02-26, 474 classes) declares all of them and
  builds engines for `KeyAgreement` algorithms 1 to 7; it carries the same
  `com.licel.jcardsim.io.JavaxSmartCardInterface` the bridge is written against, and
  `io.cryptoadvance.jcsimcli.JcSimCli` as its main class. It is what the fork's own vpcd tier
  ran the applet on (`f344bc0`). Its licence text (`META-INF/LICENSE.txt`, 11,358 bytes) is to
  be read before it is deployed anywhere.
- **So the install is not a classpath entry on the unit that is deployed; it is one of:**
  1. a second bridge process, with that simulator jar instead of the 2.2.2 one and the classes
     of the applet on its classpath, bound to another port: a private one that a test of the
     port starts and stops (no bench change), or a second place with its lane pcscd (a change
     of the bench, which is the owner's word);
  2. jCardSim built from its sources at the API level the applet needs, and the bridge compiled
     against it: not on this hub, and not on Maven (the 3.0.5 in the local cache is a failed
     download, `.lastUpdated` only).
- **The applet itself is the small part**: 17 files under `src/main/java/toys/` at `563e0e8`,
  MIT, built by `ant` with a Java Card 3.0.4 kit (`build.xml`, `ant -DJCKIT=sdks/jc304_kit …`);
  the kits are on this hub (`/root/src/ntag424-applet/ext/ant-javacard/sdks/jc304_kit`), and a
  CAP of that applet with the sha256 `dadeb630…` was built here on 2026-12-10 for the real card.
  The simulator takes classes, not a CAP (`run_sim.py`: `-c toys.MemoryCardApplet` over
  `build/classes`).
- **Unknown until it is built:** whether that simulator's engines for algorithms 5 and 6 are
  the curves the applet drives them with (secp256k1 through `Secp256k1.java`), and what the
  transcript of a whole flow looks like; that transcript is what a `Recorded` card needs to
  answer anything inside the channel.

## Evidence

- `rust/model/tests/smartcard.rs`, six tests: no card (nothing ends on a success, nothing is
  set); the recorded card (what it answers, and that everything else is refused); a transcript
  without the applet; a card that answers (delete whole, save and load refused, nothing
  written); a card that does not answer (the lines of the legacy); the way to another card
  unchanged. With the seam neutralised, every row answered as if the card had agreed, five of
  the six fail; the sixth passes by design, it pins what must not change. `cargo test -p specte-model`: 185 tests, all green, the story suites with their
  budgets among them; the workspace of the host (`cargo test --workspace` under `rust/`): 2,648
  tests in 16 binaries, none failed. The ledger of the obligations is what the tree gives
  (`tools/obligations.py --check`): the 44 values it changed are the line numbers it cites in
  `lib.rs`.
- `rust/model/src/smartcard.rs`: the lines of the refusals, what a transcript says it lacks.
- `rust/board/tools/test_card_record.py`, eight tests: the recorder writes the fingerprint the
  legacy computes (`legacy_hexid`) into the transcripts it takes from now on, and the fixture
  of 2026-12-10 gives `bca4e01f`, which the recorded card names.
- `2026-12-11-smartcard-seam/simulators-crypto-api.txt`: the measurement of the two simulators.
- The image of the firmware, built in its box by `rust/board/tools/build_image.py` on the same
  toolchain (1.100.1), on this hub: `main` at `41f2106` is 1,859,356 bytes and this change makes
  it 1,862,716, so the seam costs 3,360 bytes of the 2 MiB of the chip, 234,436 of which stay
  free. Not run on a board.

## Limits

- The journal names of the seam (`smartcard`, `smartcard.fingerprint`) are not read by the
  ledger yet (`CARD_BY` in `tools/obligations.py`): no story reaches the menu of the card, so
  `--check` is green; a story that does will need the ledger to learn them, as #196 did for
  the lines of the SD card.
- No backend speaks to a card: the virtual card has no applet to speak to, and the real card is
  the owner's word.
- The model has no SHA-256, so the recorded card carries its fingerprint as data: what the
  recorder wrote, or `J3R180_HEXID` for the transcript recorded before it did.

## Next

1. Pack and read what the card holds, behind `Crypto`: then save and load are whole.
2. A transcript of a whole flow on a simulator that runs the applet (above), then a `Recorded`
   card that answers inside the channel, and a backend that speaks PC/SC.
3. The PIN of the card as calls of the model, when the keystore can be the smartcard's from
   the boot on.
