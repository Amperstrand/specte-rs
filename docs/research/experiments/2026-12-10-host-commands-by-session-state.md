# Host commands by session state: the legacy, the port, and the gate that was missing

2026-12-10, the lane `session-authz`. Issue #143, the pull request #147. The same rule for the
Python spec model is #148, for the owner's word (D1); the decision is #149. Every statement about
the legacy cites `/root/src/specter-diy/src/` (the tree at `fa39eb7`; the spec names `8eab8c3`,
whose `src/` differs only in `apps/xpubs/xpubs.py`).

The tables of the answers are generated and are not repeated here:

- `2026-12-10-host-session-matrix/rust-model.md`: the Rust model, the real wallet and the
  recorded answers, written and compared by `cargo test -p specte-crypto --test session_authz`.
- `2026-12-10-host-session-matrix/python-spec-model.md`: the Python spec model, written and
  compared by `tools/host_session_matrix.py`.

Both send the eighteen commands of the table of the spec, one request each, to the same eight
places of a session, with the user taking the request on and backing out of it.

## 1. The eight places, and what the legacy has there

A host of the legacy answers nothing while it is disabled: `Host.enabled` is false from its
construction (`src/hosts/core.py:44`) and the loop of a disabled host does nothing
(`:111-116`). What enables and disables the hosts:

| place | the hosts of the legacy | source |
|---|---|---|
| no PIN set | off, all three; the USB port itself is off | `setup` runs `keystore.init` and `unlock` before any menu (`src/specter.py:174-191`); the hosts are enabled by the menus only; `load_settings` of the USB host is called from `unlock` (`:637-648`), its setting defaults to disabled (`src/hosts/usb.py:21-22`) |
| PIN set, locked (a start) | off, all three | the same: nothing was enabled yet |
| PIN entered, no key (the init menu) | QR and SD on, **USB off** | `if host.button: await host.enable()` (`src/specter.py:243-247`); the USB host has no button and is enabled by the main menu only (`:334-338`) |
| unlocked (the main menu) | on, all three | `if not host.button: await host.enable()` (`src/specter.py:334-338`) |
| locked by `Lock device` | off, all three, until the PIN is entered again | `self.lock()`: `keystore.lock()` and `host.disable()` for every host (`src/specter.py:366-369`, `:629-635`); `unlock` (`:637-648`) enables nothing |
| unlocked again | USB on; **QR and SD stay off** until a reboot | only the main menu runs again (`src/specter.py:334-338`); `USBHost.enable()` drops what arrived meanwhile (`src/hosts/usb.py:41-46`) |
| export of the key: the PIN asked | on, all three, **the keystore locked** | `keystore.show_mnemonic` asks for the PIN after `self.lock()` of the keystore alone: no host is disabled (`src/keystore/ram.py:367-374`, from the settings menu, `src/specter.py:425-426`) |
| the PIN pad of a card switch | on, all three, **the keystore locked** | `self.lock()`, `unlock`, `self.lock()` again (src/keystore/memorycard.py:415-417), from the storage menu of the card |
| after a wipe | off, as at the first start | `wipe` (`src/specter.py:624-627`) erases the files and ends in a hard reset (`src/platform.py:360-387`, `reboot()` at its end); every host starts disabled (`src/specter.py:121-123`, `src/hosts/core.py:44`) |

So in four of the eight places the legacy answers the host nothing at all, and in the two
where it has no key it serves the button hosts only. In one place the legacy has its hosts on
with the keystore locked: the PIN prompt of the export. The PIN pad of a card switch, which is
not a place of the table, is the same. What the legacy does there is the next section.

## 2. The legacy with its keystore locked and its hosts on (the export's PIN prompt)

Only two apps of the legacy look at the lock: the xpubs app (`src/apps/xpubs/xpubs.py:258-259`)
and the blinding keys app (`src/apps/blindingkeys/app.py:39-40`), both with `Device is locked`.

| command | the legacy there | source |
|---|---|---|
| `fingerprint`, `xpub` | `error: Device is locked` | `src/apps/xpubs/xpubs.py:258-259` |
| `slip77` | `error: Device is locked` | `src/apps/blindingkeys/app.py:39-40` |
| `sign` | **signs**: the prompt comes over the PIN prompt, and the signature is made with the root that stays in memory | no `is_locked` in the wallets app (`process_host_command`, `sign_psbt`, `src/apps/wallets/manager.py:206-294`); the signature with `keystore.sign_input` (`:1028-1030`) |
| `backup` | **loads the mnemonic the host sent** | `src/apps/backup.py:32`, no check of the lock |
| `import_mnemonic` | **loads the mnemonic the host sent** | `maybe_import_mnemonic`, `src/specter.py:650-675` |
| `showaddr` | `error: Keystore is not ready` | `get_xpub` refuses when locked, `src/keystore/ram.py:114-116` |
| `signmessage` | the prompt opens; then `error: Keystore is not ready` | the app reads the key with `get_xpub` (`src/apps/signmessage/signmessage.py:78`) |
| `listwallets`, `addwallet`, `verify_address` | answered as when unlocked | the wallets app checks no lock |
| `getrandom`, `getlabel`, `setlabel` | answered as when unlocked | `src/apps/getrandom.py`, `src/apps/label.py`: no key at all |

This is a weakness of the legacy, not a behaviour to mirror: a device that asks for its PIN
signs for the host meanwhile. The port refuses everything in that place (requirement R3).

## 3. The port before the change, reproduced

The gate of the Rust model asked the wallet only (`crypto.is_locked()`), and the wallet's lock
is a flag that nothing sets before a key is loaded or `Lock device` is tapped
(`rust/crypto/src/lib.rs`, `locked: false` at the start). So the device answered the host from
its first screen.

On the tree of `d5b3af9`, with the wallet of the recorded answers (the tests of
`rust/model/tests/session_authz.rs`, the fix stashed): 8 of the 10 tests the file had
then fail. `fingerprint`
at "no PIN set" answers `73c5da0a`; `addwallet` draws its screen over `pin.setup.choose` and
over `pin.enter`; `bip39:` answers `success` at a closed place.

On the same tree, with the real wallet (`RealCrypto`, regtest, the entropy of the host), a
device booted with a PIN set, on `pin.enter`, and no PIN ever entered:

```
getrandom    -> no screen, answered
abandon …    -> screen mnemonic.imported, answer success      (the host's words, loaded)
sign cHNidP8… -> screen tx.confirm, a psbt                     (signed)
the device is on alert.tx_signed
```

A request of the host opened its screen over the PIN pad, its Confirm loaded the key the host
sent, and the next request signed with it. The wallet of the recorded answers locks nothing by
itself (`VectorCrypto`), so the firmware built without the real wallet answered the host after
`Lock device` too.

The Python spec model has the same hole and keeps it: `python/specter_harness/spec.py` has no
notion of the lock and answers all the eighteen commands in all the eight places
(`python-spec-model.md`). That file judges the work, so the same rule for it is prepared in a pull request of its
own, #148, for the owner's word (D1).

## 4. The port now

The gate is in the model, `Model::host_closed` (`rust/model/src/lib.rs`), so that it holds for
every wallet:

- closed from the start of the device, on the screens of the boot, of the PIN setup, of the
  PIN entry and of its alerts, until the PIN is set or entered;
- closed by `Lock device`, until the PIN is entered again;
- closed on the way to the export of the key, as the keystore locks before it asks for the PIN;
- closed on the way to another smartcard, for the same reason (`src/keystore/memorycard.py:415-417`);
- closed by a wipe: the device starts over, as at its first start. The legacy reboots there.

While the device is closed every request answers `error: Device is locked`, no screen opens,
and the wallet is asked nothing. `pin.change.old` is not closed, nor the alert and the PIN
pad that a wrong old PIN leads to: the legacy changes the PIN without locking anything
(`src/keystore/ram.py:351-365`), and the device there is unlocked.

What the host gets in every place is in `rust-model.md`. In the five closed places: the
refusal, for all the eighteen commands, with both wallets. On the PIN pad of a card switch: the
same (`the_way_to_another_smartcard_closes_the_device_until_the_pin`, in both test files).

## 5. The differences that stay

1. **USB in the init menu.** The port answers the host once the PIN is entered and no key is
   loaded: `getrandom`, `getlabel`, `setlabel`, `listwallets`, and `backup` and
   `import_mnemonic` load a key after a Confirm. The legacy has its USB host off there
   (`src/specter.py:243-247`, `:334-338`). The PIN is entered, so no key is exposed; a key
   loaded by the host is what the legacy lets the QR and SD hosts do from that menu.
2. **A closed device answers.** The legacy answers nothing (its hosts are disabled); the port
   answers the line of a locked device. A host learns that a device is there and is locked.
3. **The Python spec model has no gate** (section 3); the rule that closes it is #148. It
   has no screen for `slip77`,
   `showaddr` and `verify_address` either, which it answers from its tables (`success`, or the
   example): `prompt.slip77` and `wallet.address` are screens of the Rust model only.
4. **QR and SD after `Lock device`.** The legacy leaves them off until a reboot
   (`src/specter.py:366-369`, `:334-338`); the port has no QR or SD host yet, so nothing to
   mirror or to fix today. Written here so that the hosts, when they come, are enabled by the
   main menu and not by the init menu.
5. **The compatibility exports** (a Coldcard wallet file, a software wallet export): the
   legacy converts them and routes them to its wallets app (`src/apps/compatibility.py:1-8`,
   `:85-141`); both models of the port answer `Can't find matching app for this request`.
   A functional gap, not an authorization one: already the second line of #88.
6. **`addasset` and `dumpassets`** belong to the Liquid wallet manager of the legacy
   (`src/apps/wallets/liquid/manager.py:38`, `:90-92`); the real wallet of the port answers
   `error: not in this build`. A known limit (`rust/crypto/README.md`, "Known limits").
7. **The answer of a confirmed import.** `maybe_import_mnemonic` returns nothing when the user
   confirms (`src/specter.py:673-675`), and the USB host answers `error: User cancelled` to
   nothing (`src/hosts/usb.py:78-79`); the Rust model answers `success`, the Python model
   nothing, and for a cancelled import the Python model answers nothing where the legacy and
   the Rust model answer `error: User cancelled`. From the source; to see once on the legacy
   simulator: #150.

## 6. The requirements, and the tests that hold them

Written independently of the legacy, which is the reference for the behaviour and not for what
is safe.

| | requirement | tests |
|---|---|---|
| R1 | Before the PIN is set or entered, the host gets nothing: no signature, no xpub, no fingerprint, no descriptor, no mnemonic, and no key is loaded | `every_command_is_refused_while_the_device_is_closed`, `no_key_is_loaded_and_nothing_is_signed_before_the_pin` (`rust/crypto/tests/session_authz.rs`); `the_wallet_is_asked_nothing_while_the_device_is_closed`; the same with the recorded answers in `rust/model/tests/session_authz.rs`; the console of the device in `rust/board/device/tests/session_authz.rs` |
| R2 | After `Lock device`, and on the way to the export or to another smartcard, the same, until the PIN is entered again | the same tests, the places `locked by Lock device`, `export of the key: PIN asked`, `unlocked again`; `the_way_to_another_smartcard_closes_the_device_until_the_pin` in both test files |
| R3 | A locked device signs nothing: the port is stricter than the legacy of section 2 | the same; `the_export_asks_for_the_pin_with_the_device_closed` |
| R4 | A pending request does not outlive the cancellation, the lock or the reset | `a_request_the_user_did_not_confirm_signs_nothing_and_changes_nothing`, `what_was_read_before_a_lock_is_not_signed_after_it`, `a_request_is_over_when_the_next_one_arrives`, `after_a_wipe_the_key_is_gone_and_the_device_is_closed`; `a_request_open_refuses_the_next_and_is_gone_with_the_wipe` on the console; `a_request_the_user_backs_out_of_changes_nothing`, `a_request_still_open_is_over_when_the_next_one_arrives` in the model |
| R5 | What the user did not confirm is not signed | `a_request_the_user_did_not_confirm_signs_nothing_and_changes_nothing`, with its control: confirmed, the same request is signed |
| R6 | A request is answered for the key that is unlocked now, not for one that was unlocked before | `the_answer_is_for_the_key_that_is_unlocked_now` |

On the panel, a popup of a request is modal: `Lock device` cannot be tapped under it (asserted
in `what_was_read_before_a_lock_is_not_signed_after_it` and, on the model, in
`the_device_is_not_locked_under_an_open_request`). The lock under an open request is
reached by the wallet alone (read, lock, unlock: nothing is left to sign). `!wipe` on the console
is a flow of reset, on which the firmware makes a system reset (`rust/board/firmware/src/main.rs`,
after the loop of a session); no command of the host opens the screens whose rows lead to `boot`,
so no request is open when the device starts over from the panel.

One test that existed pinned the wrong behaviour and is corrected with its evidence:
`the_wipe_ends_the_lock` (`rust/model/tests/crypto.rs`) said the host is answered right after a
wipe; the legacy reboots there (table of section 1, "after a wipe"). The test now expects the
refusal until a PIN is set, and the same answer as before after it.

## 7. The decision for the owner

#149 lists the points with a proposal and a first step each: the two differences of section 5
that are a policy (USB in the init menu; a closed device answers), the gate of the Python model
(one of the files that judge the work, #148), and the step of the gate that compares the page of
the Python model (#148).
