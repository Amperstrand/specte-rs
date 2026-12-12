# 2026-12-12: the data the legacy puts on its smartcard

Lane `smartcard-data`. Issue: #137. Unit: what goes on the card, byte for byte as the legacy
writes it, read and written by the port and cross-checked against the legacy's own code; and
a `Smartcard` of the port over the protocol of the card that does it (`CardKeystore`). This
directory is the evidence of the unit.

Status: done for what needs no decision of the owner. What is left for the owner is the last
section.

## What the legacy does (read, and run)

Oracle: `/root/src/specter-diy`, read only, at `fa39eb7f9787` (`f469-disco` at `6388913bad68`,
its `embit` at `eb6104fd85d3`). Lines are of that checkout.

- The card holds one blob, read and written whole over the secure channel (`GET_SECRET`,
  `SET_SECRET`: `src/keystore/javacard/applets/memorycard.py:6-18`). An empty blob is the delete
  (`delete_mnemonic`, `src/keystore/memorycard.py:294-298`).
- `serialize_data` (`memorycard.py:155-172`): the records `<tag> <len: 1 byte> <value>`, the key
  (`b"\x01"`, `enc`) and then the entropy of the phrase (`b"\x02"`, `entropy`), each only when
  there is one, wrapped once by `aead_encrypt`. The entropy is `bip39.mnemonic_to_bytes(mnemonic)`
  (`:260`).
- `aead_encrypt` (`src/helpers.py:70-82`): `<compact len(adata)> <adata> [<iv 16> <ciphertext>]
  <HMAC-SHA256 32>`, where the ciphertext is AES-256-CBC of the records padded with `80` and
  zeros (`encrypt`, `:39-49`), and nothing is encrypted when the records are empty. The keys are
  `tagged_hash("aes", key)` and `tagged_hash("hmac", key)`.
- `adata` and `key` (`memorycard.py:164-170`): for this device `b"sdiy\x00"` followed by the first
  4 bytes of `tagged_hash("scid", secret)`, with `key = tagged_hash("scenc", secret)`; in the plain
  form `b"sdiy\x00"` followed by four zero bytes, with `key = b"\xcc" * 32`.
- `tagged_hash(tag, data)` is `sha256(sha256(tag) + sha256(tag) + data)` (`helpers.py:33-36`).
- `parse_data` (`memorycard.py:174-203`): the first 10 bytes say which form and which device
  (`KeyStoreError("Looks like stored data is created on a different device.")`, `:188-190`), the
  MAC is checked, the records are read; a tag the legacy does not know is skipped when it is
  well-formed.
- The device secret is 32 random bytes in `/flash/keystore/secret` (`src/keystore/ram.py:155-163`).
  Nothing derives them.
- The fingerprint the device shows is `tagged_hash("smartcard/pubkey", <key of the card>)[:4]`
  (`memorycard.py:356-358`), and the key of the card is what `secp256k1.ec_pubkey_parse` keeps
  (`securechannel.py:57`): x then y, each a 256-bit little-endian number.

## How the file was made

`legacy_card_data.py` (here) imports the legacy's own modules under the legacy's own simulator
and writes what they answer. The random bytes are the one thing the legacy takes from its
entropy source, the IV of every encryption: `helpers.rng` is replaced by a fixed one, so that
bytes can be compared.

    cd /tmp/opencode/smartcard-data
    FS=$(mktemp -d /tmp/opencode/smartcard-data/fs.XXXXXX)
    /root/src/specter-diy/bin/micropython_unix -X heapsize=64M legacy_card_data.py "$FS" \
        card-data-legacy.json /root/src/specter-diy \
        <worktree>/rust/board/tools/fixtures/card-j3r180-50920920.json
    rm -rf "$FS"

The first argument is a scratch directory: the simulator keeps its files under it
(`storage_root`, `src/platform.py:122-127`). The checkout of the legacy is read, never changed:
after a run, `find /root/src/specter-diy -newermt "<time of the run>" -type f` prints nothing.

The output is the fixture of the tests, `rust/smartcard/tests/fixtures/card-data-legacy.json`
(60295 bytes, sha256 `8fb014e35e0c2a26b273e7b71c4d442ccb9dd543d7b500f8c27c63f23e6d5118`). It is
never edited by hand: the script is run again.

Fixed inputs: the IV is `a0` to `af`; the secret of the device is `00` to `1f`; the secret of
another device is `20` to `3f`.

## What the file holds

133 rows (130 vectors across 13 sections, plus 3 `pubkey_layouts`), by section, with the number of them:

| section | rows | what |
|---|---|---|
| `tagged_hash` | 7 | the hash of tags and data |
| `compact_lengths` | 13 | the length prefix of embit, 0 to 2^64 - 1 |
| `aead` | 28 | 13 wrappings (key, adata, plaintext, ciphertext) and 15 the legacy refuses |
| `decrypt` | 15 | the padding rule, block by block |
| `records` | 16 | 8 objects in the two forms, read by the device and by another |
| `refused` | 9 | blobs of a card the legacy refuses |
| `odd_records` | 10 | records the legacy never writes, wrapped by its own `aead_encrypt` |
| `not_written` | 4 | values of more than 255 bytes, which the legacy cannot write |
| `mnemonics` | 7 | phrases of 12, 15, 18, 21 and 24 words and their entropy |
| `phrase_refused` | 8 | phrases the legacy refuses |
| `from_bytes_refused` | 7 | entropy the legacy cannot make words of |
| `fingerprints` | 3 | the fingerprint of three keys, the legacy's way and over the 65 bytes |
| `pubkeys_refused` | 3 | keys `ec_pubkey_parse` and `ec_pubkey_create` refuse |
| `pubkey_layouts` | 3 | the two field representations of libsecp256k1, computed |

## What the port answers

`cargo test -p specte-smartcard` (via `heavy`):

- `rust/smartcard/src/data.rs` is the format: `tagged_hash`, `compact_to_bytes`, `read_compact`,
  `encrypt`, `decrypt`, `aead_encrypt`, `aead_decrypt`, `serialize_data`, `parse_data`,
  `words_to_entropy`, `entropy_to_words`, `hexid`; `DataError` carries the class and the message
  of the exception the legacy raises.
- `rust/smartcard/tests/card_data.rs` (19 tests) answers the file, section by section:
  `tagged_hash_is_the_legacy_s`, `the_compact_length_is_embit_s`,
  `the_aead_round_trips_as_the_legacy_did_it`, `what_the_legacy_refuses_is_refused_the_same_way`,
  `decrypt_follows_the_legacy`, `the_records_are_the_legacy_s`,
  `data_the_legacy_refuses_is_refused_the_same_way`,
  `records_the_legacy_never_writes_are_read_as_it_reads_them`,
  `what_the_legacy_cannot_write_is_refused_the_same_way`,
  `the_phrase_and_its_entropy_go_both_ways_as_in_the_legacy`,
  `the_fingerprint_of_the_card_is_the_one_the_legacy_shows`.
- The same file, over the protocol of the card (`CardKeystore` on `VirtualMemoryCard`):
  `a_card_of_the_protocol_holds_what_the_legacy_wrote_and_gives_it_back` (the card holds the
  bytes of the file, byte for byte, after a save through the secure channel),
  `what_the_legacy_wrote_on_a_card_is_read_as_the_legacy_reads_it`,
  `tampered_and_odd_data_on_a_card_is_refused_with_the_line_of_the_legacy`,
  `a_card_that_is_not_there_or_says_nothing_is_named_as_in_the_legacy`,
  `a_locked_card_answers_its_code`, `without_a_source_of_entropy_nothing_is_saved`,
  `the_channel_is_opened_again_when_it_is_gone`,
  `what_the_legacy_cannot_make_of_words_is_refused_with_its_line`.
- `rust/smartcard/tests/card_model.rs`: the rows of the spec, with a real wallet behind the
  model and the card behind the seam: save, load, delete, and the fingerprint of the key of the
  wallet changing to the key of the card.
- `rust/model/tests/smartcard.rs`: the rows with a stand-in that packs and reads
  (`a_card_that_packs_and_reads_as_the_legacy_does_is_asked_by_the_rows`), and every line the
  stand-ins refuse with (`a_card_that_does_not_answer_gives_the_line_of_the_legacy`).

Three things in the file are a reference and are not answered by a test of the port:

- `pubkeys_refused`: the lines are those of the `secp256k1` module of the legacy. The client of
  the port refuses a malformed key as `InvalidPubkey` (`rust/smartcard/src/client.rs`,
  `get_pubkey`), with the line of the port. The applet of the legacy answers 65 bytes from `04`
  or no `9000`, so no card reaches it.
- `decrypt`, the row "a key that is not one": `ucryptolib` takes a key of 16 bytes (AES-128);
  the port takes `[u8; 32]`, by type.
- `pubkey_layouts`: arithmetic in CPython, that the two representations of libsecp256k1 (5x52 on
  a 64-bit host, 10x26 on the board) are each x then y in little-endian. The test asserts the
  file says so (`same`), and `fingerprints` was taken through the legacy's own
  `SecureChannel.get_card_pubkey()`.

## Differences that remain

- The fingerprint: the legacy hashes the key as its `ec_pubkey_parse` keeps it (x then y, each
  backwards), `memorycard.py:356-358` and `securechannel.py:57`; the port hashed the 65 bytes as
  the card answers them (`rust/board/tools/card_record.py`, `legacy_hexid`;
  `J3R180_HEXID` in `rust/model/src/smartcard.rs`). Closed in the commit that follows the unit,
  measured above: `016149f8` against `bca4e01f` for the card of the transcript of 2026-12-10.
- What a card holds: the guard of the rows asks whether the card holds bytes
  (`data_of_the_card`, `rust/model/src/smartcard.rs`); the legacy asks whether it holds a key it
  can read (`check_saved`, `memorycard.py:139-154`, and `is_key_saved`, `:276-277`). The load
  says the same in the end: a card without a readable key refuses with "Key is not saved".
- The prompt before an overwrite: the legacy has three messages, by whether the card can be
  read, holds the same key, and is encrypted (`memorycard.py:229-241`); the spec has one screen
  with `{{depends on card content}}` (`spec/flows/keys.json:303-313`).
- The PIN of the card: no screen of the port asks for it. A card that is locked answers `0501`,
  and the row refuses with `Unknown error: the card answered 0501`; the legacy asks for the PIN
  inside `check_card` (`memorycard.py:330-332`, `get_pin`).
- A save of the legacy loads the key it just saved (`memorycard.py:266`), which replaces the
  wallet's passphrase by the empty one (`load_mnemonic`, `:289-292`); the port leaves the wallet
  as it is.
- An exception the legacy did not expect is shown as "Something unexpected happened" and its
  trace (`src/specter.py:146-154`); the port shows `Unknown error: <message>`.
- `get_deterministic_entropy`, `convert_mnemonic_to_bytes`: named in the brief of the unit, and
  nowhere in the legacy.

## Left for the owner

- Where the port keeps the secret of the device (the legacy: `/flash/keystore/secret`), and
  which keystore boots: `CardKeystore` is not behind any host yet (loopback, sim, board).
- The PIN of the card as screens of the port, and with it the lock of the card and the wipe after
  the last attempt.
- The messages of the prompt before an overwrite (`memorycard.py:229-241`), and the lines of
  `alert.card_info` (the spec
  has literals and three variables nobody sets: `platform`, `applet`, `version`).
- The plain form of the legacy uses a key anybody knows (`b"\xcc" * 32`): whoever holds the card
  holds the key. The port writes it as the legacy does, to stay compatible.
- Whether a card of the legacy and the virtual card of the port should be tried against each
  other over a socket (interop).
