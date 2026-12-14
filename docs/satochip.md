# The Satochip: the key on a card

`specte-satochip` (`rust/satochip`) speaks to the Satochip applet of a JavaCard, so that
the key of the device is one the device never holds. The seed stays on the card; the device
asks it, inside the secure channel of the applet, for extended public keys (BIP-32) and for
signatures over the 32-byte digests of a transaction, and it asks the card whether the PIN
its user typed is the one of the card. The client speaks protocol v0.14 and protocol v0.16
with one handshake, and gates the commands that differ by the version the card reports.

## Where it runs

| where | how | proved |
|---|---|---|
| the loopback of the host, a real card | `--wallet=real --smartcard=unix:<socket>`, the socket of a relay (`satochip-tool serve`) over a reader of pcscd | 10 journeys of 10 on a Gemalto J3R180 with the applet v0.14-0.2, on a bench reader, on 2026-12-14 (`satochip_journey.py`) |
| the loopback of the host, the simulators | the same, the relay over `--sim` to jcardsim | the same 10 journeys of 10 on v0.14-0.2 and on v0.16-0.1, and the lifecycle of a card to the end (setup, block, unblock, reset, factory reset) |
| the device crate without hardware | `SatochipKey` over `MockCard`: `rust/satochip/tests/device_flow.rs` (5) and `cross.rs` (2) | the flows of the model with a card behind the `Crypto` seam |
| T=1 over a line of characters | `rust/satochip/tests/t1.rs` (12), a peer that speaks T=1 as a card does (the side of the standard, over `MockCard`) | the protocol: the ATR, the PPS, the sizes, the numbers of the blocks over a session, the chaining both ways, the S-blocks both ways, the faults of the line, the card taken from cold, the seats that are empty or deaf |
| the tool | `satochip-tool` (`cargo run -p specte-satochip --features tool -- …`) | the commands of the applet from a host, on the real card and on the simulators |
| the firmware | the feature `satochip` of `specte-board` (`firmware/src/scard.rs`) | **built, never run on a board** (below) |

## The parts

- `protocol.rs`: the instructions, the status words and the AIDs. `error.rs`: the refusals,
   each one named.
- `channel.rs`: the secure channel (INS 0x81 and 0x82). The shared secret is the x
   coordinate of the ECDH point (never the SHA-256 of the compressed point, which is what
   `SharedSecret::new` of `secp256k1` returns); the keys are `HMAC-SHA1(x, "sc_key")` and
   `HMAC-SHA1(x, "sc_mac")`, the MAC is truncated to 16 bytes, the encryption AES-128-CBC
   with PKCS#7, and the IV is 12 random bytes and a counter that is odd and counted up by
   the card.
- `client.rs`: the commands of the applet a wallet needs, with the retries of `pysatochip`:
   a new handshake and the command again on `9C20` to `9C23`. A SELECT closes the channel,
   so the client opens one again when it needs it.
- `key.rs`: `SatochipKey`, the card behind `RemoteKey` of `specte-crypto`: the tries of the
   PIN, the PIN, the change of it, the import of a seed, the fingerprint, the extended
   public keys, the signatures. It never asks the card to reset its seed or to go back to
   the factory. The account keys are asked of the card once and kept; the keys below an
   account are derived by the wallet, as the legacy does.
- `iso7816.rs`: T=1, the protocol of the blocks, over a line of characters (`Characters`:
   send one, receive one until a deadline, the clock, the card from cold and back without
   supply, the guard time). `T1::reset` always takes the card from cold: the supply off for
   the line's wait (`tDEACT` is 250 µs at most), then the activation. A reset with the
   supply on is a warm reset, and the card keeps over it what a power cycle makes it forget
   (the applet of v0.14 counts power cycles). `T1` reads the ATR (and refuses a card that
   speaks T=0 only, a card in the specific mode, a card that wants the CRC), does the PPS,
   asks for the size of the blocks the device sends, and exchanges the I, R and S blocks
   with the LRC. The numbers of the blocks are the session's: a reset or a resynchronization
   starts them over, a command does not. An R-block names the error of the block its sender
   awaited (`0`: it took it, `1`: the checksum failed, `2`: anything else), and only the
   first is an acknowledgment; a block that fails the LRC, comes out of turn, or does not
   come is asked for again with that code, ten times, then the exchange starts over
   (S(RESYNCH), three times: the sizes go back to 32, and the size the device takes is
   asked for again). A card that asks to start over is answered, and the command goes again
   from its first block; one that asks for time (S(WTX)) gets it; one that ends the
   exchange (S(ABORT)) is answered, and the session is over: the next command takes the
   card from cold.
- `unix.rs`: a card reached through a socket of the host. The frame is a tag and a body:
   `0x01` transmits, `0x02` resets, `0x03` asks whether a card is there; `0x81` answers,
   `0x80` fails. The relay is the tool's `serve`.
- `pcsc.rs`, `sim.rs`: the reader of pcscd and a simulator of jcardsim, for the tool.
- `mock.rs`: the applet as a mock, for the tests of every crate above it.

In the model, the card is behind the `Crypto` seam (`rust/model/src/crypto.rs`):
`card_pin_tries`, `verify_pin`, `change_pin` and `card_setup` are hooks a wallet with a card
answers and a wallet without one leaves to its default. `RealCrypto::with_card`
(`rust/crypto/src/lib.rs`) is the wallet with a card: it starts locked, refuses every
export of a secret with `error: Not available with a smartcard key`, and forgets the PIN
with the card (`LOGOUT`) when the device is locked.

## What a user sees

- **At boot**, "Enter your PIN code": the PIN of the card. The count of the tries is the
   card's. A wrong PIN is an alert with the tries left; a card whose PIN is blocked is an
   error, not the alert of a wipe: "The PIN of the smartcard is blocked. No more PIN
   attempts! Unblock it with its PUK code." The seed is safe on the card, and the PUK of the
   card unblocks it (`satochip-tool unblock`).
- **A card without a seed** comes to the menu of the first boot. "Generate new key" makes
  words from the entropy of the chip, shows them once ("Your recovery phrase:"), and writes
  the seed to the card; "Enter recovery phrase" writes the seed of the words of the user.
  The seed goes in over the secure channel and stays there. On a card with a seed no words
  are made (`error: The smartcard has a seed already`): shown, they would pass for the key
  of the device, and they would not be it.
- **"Lock device"** forgets the PIN, on the card too: the next screen asks for it again.
- **"Change PIN code"** in the device settings changes the PIN of the card; the card checks
   the old one itself.
- **"Wipe the device"** wipes the device, not the card: the host is closed, the wallets are
   forgotten and the network goes back to `main`; the card keeps its PIN and its seed.
- **Refused, with the line of the legacy's wallet or a line of its own**: the recovery
   phrase, the slip77 key, the BIP-85 derivations, a passphrase (`error: Not available with
   a smartcard key`); a card that was never set up: "The smartcard is not set up. Set it up
   from a host first (satochip-tool setup), then enter its PIN here." The device does not
   choose the PIN of a card, and does not set one up.

## Differences from the legacy

The legacy (Specter-DIY) takes the Satochip as one keystore among others, chosen by a
button of the menu of the first boot, and its device lock does nothing with one. Here the
card is the key: there is one boot, and it asks for the PIN of the card. What the legacy
does not have, and the port does: the import of a seed from the recovery phrase to a card
without one, the change of the PIN of the card from the device, and a card that is blocked
shown as blocked. What the legacy has, and the port does not: the screen of the card's
information (the version of the applet, its authentikey). The ledger keeps the list:
`satochip-key-on-a-card`.

## Running it

The tool, on a host with a reader:

```
cargo run -q -p specte-satochip --features tool -- --reader "Gemalto PC Twin Reader (BCF852F0) 00 00" status
cargo run -q -p specte-satochip --features tool -- --reader "…" xpub --path m/84h/1h/0h --testnet --slip132 --pin 1234
```

The commands: `status`, `info`, `setup`, `import-seed`, `unlock`, `xpub`, `sign`,
`change-pin`, `unblock`, `reset-seed`, `factory-reset`, `selftest`, `serve`. Each command
is one session with the card, so a command that needs the PIN takes `--pin`. The tool
relays the card to the device with `serve --socket <path>`; a simulator of jcardsim is a
reader with `--sim <host>:<port>`.

The device of the loopback, with the card behind the relay:

```
cargo run -q -p specte-satochip --features tool -- --reader "…" serve --socket /tmp/satochip.sock &
cd rust/board && cargo host-run -p specte-device --example loopback -- regtest \
    --wallet=real --smartcard=unix:/tmp/satochip.sock
# or the journey, which starts the loopback itself (built beforehand, `SPECTE_LOOPBACK`)
python3 rust/board/tools/satochip_journey.py --socket /tmp/satochip.sock \
    --wrong-pin --wipe-device --out /tmp/satochip-journey
```

`!identity` says `"smartcard": "satochip"`. The journey is the journey of the device with
the keys it expects from a card that holds the test words: boot, a wrong PIN, the unlock,
the fingerprint and the xpub, a signature judged by Bitcoin Core on a private regtest node,
a signed message, the refusals, the session (the lock and a reset), and with the options
the change of the PIN (`--change-pin`, which restores it) and the wipe (`--wipe-device`).
`--provision` is for a card without a seed: the words are imported through the device.
On a simulator the journey runs whole, with the lifecycle of the card at the end; on a real
card, `reset-seed` and `factory-reset` are never run.

The tests:

```
cargo test -q -p specte-satochip                                   # the crate
cargo test -q -p specte-satochip --test t1                         # T=1 over a line
cargo test -q -p specte-satochip --test device_flow                # the model with a card
cargo check -q -p specte-satochip --no-default-features --features crypto,low-memory
cd rust/board && cargo build --release -p specte-board --features satochip
```

## The firmware, and what is not proved

The feature `satochip` of `specte-board` puts USART2 in its smartcard mode
(`rust/board/firmware/src/scard.rs`) and the card behind the wallet. The line is the one of
the legacy's reader on the Specter Shield: `PA2` is the I/O line of the card (open drain,
pulled up), `PA4` its clock, `PG10` its reset, `PC5` the `CMDVCC` of the ST8034HN, `PC2`
its `OFF` pin (read while the card has no supply: high with a card in the seat, low without
one). The card is always taken from cold: the supply goes off for a millisecond before
every activation. The clock of the card is 4.5 MHz (the
clock of APB1 by twice the prescaler of 5) and one element of time is 372 clocks of it, as
the legacy leaves it; the ATR comes in 1.5 stop bits and a guard time of 16, the blocks of
T=1 in one stop bit and the guard time the card asks for. The receiver is switched off
while a character goes out, so the line does not hear itself. The image with the card takes
27,780 bytes of the flash more than the image with the wallet alone (`rust/board/README.md`).

**Nothing of it has run on a board.** The board has to show that the receiver hears the
card on the one wire of the slot (the shield wires the I/O line to `PA2` alone, and the
legacy heard its own characters until it switched its receiver off), that `PC2` reads
high with a card seated and the card unpowered, and the journey with a card in the slot of
the board. The first check on the board is `PC2`: the datasheet of the ST8034HN says that
outside a session `OFF` is low without a card and high with one (section 6.10), and `T1`
asks for the pin before the supply comes. A note of the bench read the pin low with a card
seated: a unit that reads it so makes every reset answer `CardAbsent`. Until the board is
run, the card is proved on the loopback alone, and the framing of the line and the drain of
its receiver at each activation (written, built, not read by a board) with it.

## Limits

- A card that two factors protect (`needs_2fa`) is refused; so is a passphrase.
- The authentikey of the card (the key it signs its answers with) is read and not used.
- A card with protocol v0.14 does not restore a try after a right PIN: a wrong PIN costs
  one, and the count comes back with the change of the PIN. The device shows the count of
  the card.
- T=0, the CRC of T=1 and the specific mode of an ATR are refused by `T1` (the cards of the
  bench are T=1 with the LRC, in the negotiable mode).
- A simulator of jcardsim cannot be reset by a relay (`reset-seed` on v0.14 and
  `factory-reset` on v0.14 need it): the tool says so.
