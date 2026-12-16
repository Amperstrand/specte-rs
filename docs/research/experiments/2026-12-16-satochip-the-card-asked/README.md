# The card asked three questions (2026-12-16)

Three questions the owner's priorities put to the Satochip applet, answered where a card could
answer them and from the source where none could: what goes over the console of the board when a
host speaks to the card through it; what a signature asked twice is, and what the card asks for
after its session is gone; what the second factor of the applet is and what the port does with
it; and what the applet gives to tell one card from another. A correction comes first: a sentence
the pull request of report 6 (#419) was wrong. Lane `opencode-satochip`, in the window of
2026-12-15/16. The card asked was the one in the CardMan of the bench, a twin of the card in the
slot of the board (the applet v0.16-0.2, set up and seeded with the test vector), under the flock
of the bench and the lease of `ref-cardman`, let go after each run. The source read is the tag
`v0.16-0.2` of Toporin/SatochipApplet (the commit `3e99a03` of 2026-11-23); the line numbers are
of `src/main/java/org/satochip/applet/Satochip.java` unless another file is named.

## An erratum: the PIN of the card is not on the console in the clear

#419 said, in its body, in its commits, in `docs/satochip.md`, in the README of the board, in the
doc of `firmware/src/scard.rs` and in report 6, that under `card-relay` **the PIN of the card
travels on the console in the clear**. It does not. The port sends the card every command of the
applet but `GET_STATUS` inside the secure channel of the applet: the handshake of INS `0x81`, then
every command wrapped in INS `0x82`, encrypted in AES-128-CBC and sealed with HMAC-SHA1, the keys
of the two from an ECDH of an ephemeral key of the port and one of the card
(`rust/satochip/src/channel.rs`, and `send_inner` of `client.rs`). The console log of the relay
sessions of the night says it: of the 28 APDUs a host sent through the console, every one is a
`SELECT`, a `GET_STATUS`, the handshake `b0 81`, or a wrapped command `b0 82`
([console-apdus.txt](console-apdus.txt)). The PIN went to the card twice over that console, in a
wrapped command both times: in the `setup` that set it (01:09:58 CET) and in the `info` that
verified it (01:38:38 CET).

What is true, and why the feature is of a bench still:

- whoever can write to the console can speak to the card as a host does: read its xpubs, spend its
  tries of the PIN, and sign with the PIN;
- the console daemon of a bench logs the whole exchange. The channel keeps a reader of the log
  from the PIN; a relay that is in the middle of the console is another matter: the tool pins
  no authentikey, so it takes the one the card names on trust at its first handshake, and a relay
  that answers the host and the card both has the PIN inside its own two channels;
- in that image the wallet does not take the card at all.

The four places in the tree say this now. The body of #419 was corrected after the merge, and the
error is said on #419 and on #50.

## A hash signed twice: the nonce is the card's

The hash `fe45a11d…287db` (SHA-256 of `satochip: one hash, asked twice`) was signed twice at
`m/84h/0h/0h/0/0`, each in a session of the card's own: **two different signatures**, each
verified against the key of the card by the tool (542 and 543 ms), in two runs of the experiment
(02:30 and 02:38 CET; [cardman-sign-asked.txt](cardman-sign-asked.txt)). A third hash gave a third
signature. The tries were 5 and 3 before and after.

So the applet does not make the nonce of a signature deterministic: `SignTransactionHash`
(2441-2476) hands the hash to `sigECDSA`, an engine of the card (`Signature.ALG_ECDSA_SHA_256`,
line 584), in `signPreComputedHash` (2473): the nonce is the card provider's. The Schnorr path
takes 32 bytes of the card's random for the `auxrand` of BIP-340 (2676).

What it means:

- a signature asked again is another signature of the same hash, valid as the first. Nothing in a
  PSBT objects to it. The port never asks twice on its own: `sign_staged` sends the command once
  (`Again::Never`, `client.rs:747-753`); where the channel was lost before the signature, the key
  is derived again and both go again, once (`sign_hash`, 734-745). An answer lost on the line is
  an error to the caller, and nothing is signed behind the device's back: the card that signed
  gave its answer to nobody.
- the random of the card is a single point: a weak one costs the key over many signatures, and
  neither the applet nor the port would see it. The legacy speaks to the same applet: it is in
  the same case.

## The PIN belongs to the channel, and the channel ends with the session

The applet binds the PIN to the channel it was verified in: a new handshake logs the PIN out
(`process`, 799-805, and the comment there says why: another process on the same reader must not
use the PIN the rightful client gave); `select` and `deselect` log out too (728-750). So no session
of the card outlives its reset, and a command that needs the PIN after one is refused until the
PIN is given again. Asked of the card: a key derived at `m/84h/0h/0h/0/0` in a session without the
PIN answers `error: the PIN of the card was not verified`.

For the device: a cut of the card's supply or an error of the line ends the session, and nothing
is signed until the PIN is entered on the device again. That is the property the ambiguous case
rests on. What the board still has to show is the cut in the middle of an exchange itself
(report 6).

## The second factor

The applet has one: `set2FAKey` (INS `0x79`, 3184-3210) takes a secret of 20 bytes, with the PIN,
and cannot be changed once it is set (3190). From then every protected operation carries an
HMAC-SHA1 of that secret over 64 bytes made of a value of the operation and 32 bytes of a padding
of its own (the list at 489-502: the import and the reset of a key, the reset of the seed, the
reset of the factor itself, the signature of a hash, the Schnorr signature, MuSig2). For a
signature the data is `[hash | 0x8000 | hmac]`, the HMAC over `hash | 0xCC × 32`, compared in
constant time (2455-2469); a wrong one is `SW_SIGNATURE_INVALID`, and the data is too short
without one.

The port refuses such a card: `Error::TwoFactor`, "the card has a second factor, which is not
supported", for any command inside the channel (`client.rs:407-409`) and where the key is taken
(`key.rs:117`). That is coherent with the device as it is: the factor of the applet is for a card
whose host cannot show anything, and the owner confirms on a second device that holds the secret;
the device shows the transaction on its own screen and would hold the secret itself, which makes
the factor not a second one. It stops being coherent if a card set up by the desktop app, with the
factor on, is to work in the slot: the device would then need the secret imported with the consent
of the owner, and the design of that is the owner's word.

## The card bound at rest

The handshake already carries what tells one card from another. The answer of INS `0x81` is the
ephemeral public key of the card with its self-signature, then the signature of the card's
**authentikey** over everything before (`SecureChannel.java`, 32-41). The port checks that second
signature against the authentikey it was given, and refuses the card with `Error::WrongCard` where
it does not verify; given none, on protocol v0.16 it takes the one the card names and keeps it
(`channel.rs:242-285`). The authentikey is a stable thing to keep: the applet makes it once, from
the random of the card, in its constructor (620-623).

The device keeps it for a boot: `RealCrypto` holds `card_authentikey` in RAM, and
`bind_card_authentikey` keeps the key the first card names after the PIN was verified and
refuses a card that names another (`rust/crypto/src/lib.rs:400-419`); `pin_card_authentikey`
(345-352) would give the key from the keystore at a start, and nothing calls it. So at the first
unlock after a start the PIN goes, inside the channel of whichever card is in the seat, to that
card. With the authentikey in the keystore at rest and given to the port before the first
handshake, a card that is not the one provisioned would be refused at the handshake, before the
PIN is sent: the channel's proof is already checked by the port, and the applet needs nothing
new. That is the difference to close, and it is the owner's word (`DIV.satochip-key-on-a-card`).

## What was not done

- Nothing of the second factor was tried on a card: no card with the factor on was at hand. That
  section reads the source alone.
- The handshake against a card that is not the provisioned one was not tried on a card either.
- The signatures are two runs of one card at one path; the tool masks nothing of them, and the
  card holds the test vector.
- The scripts of the experiment are here as they ran
  (`satochip-cardman-lease-sign.sh` here, `satochip-cardman-sign.sh` on the bench host): the PIN
  came on stdin and is masked in the output.
