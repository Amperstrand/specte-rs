# Cross-check: krux, the live run against the catalogue

Executed by: krux oracle (the live upstream v26.11.0 659df8d, run-1 on the HP 2027-01-02: login+home+disclaimer). Catalogue: schema wallet-catalogue/1, pin 659df8d, read wallet-catalogue/1.

## Counts

| kind | total | exercised | reached-unverified | named | unreached |
|---|---|---|---|---|---|
| views | 40 | 29 | 0 | 0 | 11 |
| controls | 114 | 97 | 0 | 4 | 13 |
| capabilities | 114 | 97 | 0 | 4 | 13 |
| transitions | 105 | 31 | 0 | 0 | 74 |
| settings | 73 | 0 | 0 | 0 | 73 |
| security | 90 | 17 | 0 | 0 | 73 |

Reached states (the union of the setups, by key): 238; verified by a second recording: 238; not: 0. Recordings: 478, verified 474. Setups: login (128), home (231), disclaimer (119).

## How the reached states named a record of the catalogue

| match | states | what it means |
|---|---|---|
| view | 5 | the exact name of a view |
| symbol | 189 | a method or function of the catalogue (a method: its class is the view) |
| enclosing | 22 | a nested function: its enclosing method is a symbol |
| class | 3 | the class alone |
| labels | 19 | a base class's frame (Page.run): the rows named the view |
| none | 0 | no record at all |

States reached under two frames (one key, two pages: a scan opened from either): 1. Recordings on a base class's frame: 50; states without a symbol (a final screen): 3.

## Edges

1335 edges over the union; by outcome: ok 1312, drift 14, ended 4, timeout 4, closed 1. Clicks that led somewhere: a control of a view on the screen: 302; (a destination reached under several pages: its page frame is not certain): 153; navigation-or-no-control: 155; a row no view of this screen has as a control: 170. A transition is observed when the click's own destination is the target view (or the same view, for `stay`; the end of the run, for `exit`); a target reached later in the journey is not counted.

## Live-only: reached, and the catalogue does not have it

States with no record: 0; page frames that are no symbol of the catalogue: 2; rows offered that are no control of any view on the screen: 63; transitions observed that the catalogue does not read: 27.

### States

(none)

### Page frames that are no symbol of the catalogue

| live symbol | the enclosing record | states | an example journey |
|---|---|---|---|
| krux.pages.settings_page.SettingsPage.namespace.handler | sym:src/krux/pages/settings_page.py#SettingsPage.namespace | 20 | click:< Back > click:Settings |
| krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text | sym:src/krux/pages/home_pages/pub_key_view.py#PubkeyView.public_key | 2 | click:Go > click:Load Wallet > click:Extended Public Key > click:TPUB - Text |

### Rows offered that are no control of any view on the screen

| the view of the menu | row | states | an example journey |
|---|---|---|---|
| view:DeviceTests | deflate_compression    ok | 2 | click:Tools > click:Device Tests > click:Test Suite |
| view:DeviceTests | hw_acc_hashing         ok | 2 | click:Tools > click:Device Tests > click:Test Suite |
| view:DeviceTests | multi_layer_decrypt    ok | 2 | click:Tools > click:Device Tests > click:Test Suite |
| view:DeviceTests | touch_gestures          X | 1 | click:Tools > click:Device Tests > click:Test Suite > click:touch_gestures         ok > bu |
| view:DeviceTests | touch_gestures         ok | 1 | click:Tools > click:Device Tests > click:Test Suite |
| view:Home | Load Wallet | 9 | click:Go |
| view:MnemonicLoader | Binary Grid (manual) | 4 | click:Other Formats |
| view:MnemonicLoader | Binary Grid (scan) | 4 | click:Other Formats |
| view:MnemonicLoader | OneKey KeyTag (scan) | 4 | click:Other Formats |
| view:MnemonicLoader | Tinyseed (scan) | 4 | click:Other Formats |
| view:MnemonicXOR | 12 words | 1 | click:Go > click:Load Wallet > click:Wallet > click:Mnemonic XOR > click:Yes > click:Other |
| view:Page.choose_len_mnemonic | Double mnemonic | 1 | click:New Mnemonic > click:Via Camera |
| view:PubkeyView | TPUB - QR Code | 1 | click:Go > click:Load Wallet > click:Extended Public Key |
| view:PubkeyView | TPUB - Text | 1 | click:Go > click:Load Wallet > click:Extended Public Key |
| view:PubkeyView | VPUB - QR Code | 1 | click:Go > click:Load Wallet > click:Extended Public Key |
| view:PubkeyView | VPUB - Text | 1 | click:Go > click:Load Wallet > click:Extended Public Key |
| view:SettingsPage | Appearance | 6 | click:< Back > click:Settings |
| view:SettingsPage | Default Wallet | 6 | click:< Back > click:Settings |
| view:SettingsPage | Encryption | 6 | click:< Back > click:Settings |
| view:SettingsPage | Factory Settings | 6 | click:< Back > click:Settings |
| view:SettingsPage | Hardware | 6 | click:< Back > click:Settings |
| view:SettingsPage | Language | 6 | click:< Back > click:Settings |
| view:SettingsPage | Persist | 6 | click:< Back > click:Settings |
| view:SettingsPage | Security | 6 | click:< Back > click:Settings |
| view:SettingsPage | Buttons | 3 | click:Settings > click:Hardware |
| view:SettingsPage | Display | 3 | click:Settings > click:Hardware |
| view:SettingsPage | Printer | 3 | click:Settings > click:Hardware |
| view:SettingsPage | Touchscreen | 3 | click:Settings > click:Hardware |
| view:SettingsPage | Baudrate | 2 | click:Settings > click:Hardware > click:Printer > click:Thermal |
| view:SettingsPage | CNC | 2 | click:Settings > click:Hardware > click:Printer |
| view:SettingsPage | Driver | 2 | click:Settings > click:Hardware > click:Printer |
| view:SettingsPage | Hide Mnemonics | 2 | click:Settings > click:Security |
| view:SettingsPage | RX Pin | 2 | click:Settings > click:Hardware > click:Printer > click:Thermal |
| view:SettingsPage | Shutdown Time | 2 | click:Settings > click:Security |
| view:SettingsPage | TC Flash Hash at Boot | 2 | click:Settings > click:Security |
| view:SettingsPage | TX Pin | 2 | click:Settings > click:Hardware > click:Printer > click:Thermal |
| view:SettingsPage | Tamper Check Code | 2 | click:Settings > click:Security |
| view:SettingsPage | Thermal | 2 | click:Settings > click:Hardware > click:Printer |
| view:SettingsPage | BGR Colors | 1 | click:Settings > click:Hardware > click:Display |
| view:SettingsPage | Border Padding | 1 | click:Settings > click:Hardware > click:Printer > click:CNC |

### Transitions observed that the catalogue does not read

| from | row | led to | the catalogue says | verified | an example journey |
|---|---|---|---|---|---|
| view:Addresses | Change | view:QRCodeCapture | nothing by that row | True | click:Go > click:Load Wallet > click:Address > click:Scan Address > click:Change |
| view:Addresses | List Addresses | view:Addresses | nothing by that row | True | click:Go > click:Load Wallet > click:Address > click:List Addresses |
| view:Addresses | Receive | view:QRCodeCapture | nothing by that row | True | click:Go > click:Load Wallet > click:Address > click:Scan Address > click:Receive |
| view:Addresses | Scan Address | view:Addresses | nothing by that row | True | click:Go > click:Load Wallet > click:Address > click:Scan Address |
| view:MnemonicLoader | Decimal | view:MnemonicLoader | unknown | True | click:Other Formats > click:Word Numbers > click:Decimal |
| view:MnemonicLoader | Hexadecimal | view:MnemonicLoader | unknown | True | click:Other Formats > click:Word Numbers > click:Hexadecimal |
| view:MnemonicLoader | Octal | view:MnemonicLoader | unknown | True | click:Other Formats > click:Word Numbers > click:Octal |
| view:MnemonicsView | Decimal | view:MnemonicsView | nothing by that row | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:Other Formats > click:Numbers |
| view:MnemonicsView | Encrypted QR Code | view:EncryptionKey | view:EncryptMnemonic | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:QR Code > click:Encrypted QR  |
| view:MnemonicsView | Hexadecimal | view:MnemonicsView | nothing by that row | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:Other Formats > click:Numbers |
| view:MnemonicsView | Octal | view:MnemonicsView | nothing by that row | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:Other Formats > click:Numbers |
| view:MnemonicsView | Vertical | view:MnemonicsView | unknown | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:Other Formats > click:Stackbi |
| view:MnemonicsView | Words | view:MnemonicsView | nothing by that row | True | click:Go > click:Load Wallet > click:Backup Mnemonic > click:Other Formats > click:Words |
| view:Page.choose_len_mnemonic | 12 words | view:Login | nothing by that row | True | click:< Back > click:New Mnemonic > click:Via Camera > click:12 words |
| view:Page.choose_len_mnemonic | 12 words | view:MnemonicLoader | nothing by that row | True | click:New Mnemonic > click:Via Words > click:12 words |
| view:Page.choose_len_mnemonic | 24 words | view:Login | nothing by that row | True | click:Esc > click:Yes > click:< Back > click:New Mnemonic > click:Via Camera > click:24 wo |
| view:Page.choose_len_mnemonic | 24 words | view:MnemonicLoader | nothing by that row | True | click:New Mnemonic > click:Via Words > click:24 words |
| view:Page.load_method | Load from camera | view:QRCodeCapture | nothing by that row | True | click:< Back > click:Tools > click:Descriptor Addresses > click:Yes > click:Load from came |
| view:PassphraseEditor | Type BIP39 Passphrase | view:PassphraseEditor | unknown | True | click:Go > click:Passphrase > click:Type BIP39 Passphrase |
| view:WalletSettings | Native Segwit - 48 | view:WalletSettings | nothing by that row | True | click:Go > click:Customize > click:Policy Type > click:Multisig > click:Native Segwit - 48 |
| view:WalletSettings | Nested Segwit - 48 | view:WalletSettings | nothing by that row | True | click:Go > click:Customize > click:Policy Type > click:Multisig > click:Nested Segwit - 48 |
| view:WalletSettings | Network | view:SettingsPage | nothing by that row | True | click:< Back > click:Settings > click:Default Wallet > click:Network |
| view:WalletSettings | Network | view:WalletSettings | nothing by that row | True | click:Go > click:Customize > click:Network |
| view:WalletSettings | Policy Type | view:SettingsPage | nothing by that row | True | click:< Back > click:Settings > click:Default Wallet > click:Policy Type |
| view:WalletSettings | Policy Type | view:WalletSettings | nothing by that row | True | click:Go > click:Customize > click:Policy Type |
| view:WalletSettings | Script Type | view:SettingsPage | nothing by that row | True | click:< Back > click:Settings > click:Default Wallet > click:Script Type |
| view:WalletSettings | Script Type | view:WalletSettings | nothing by that row | True | click:Go > click:Customize > click:Script Type |

## Unreached records, by module (the top 40 of each in the tables)

### security: 73 unreached of 90

- `src/krux/auto_shutdown.py`: src-krux-auto-shutdown.py#35:lock
- `src/krux/bip39.py`: src-krux-bip39.py#10:entropy
- `src/krux/encryption.py`: src-krux-encryption.py#64:encryption, src-krux-encryption.py#99:encryption, src-krux-encryption.py#122:encryption
- `src/krux/format.py`: src-krux-format.py#30:wipe, src-krux-format.py#76:wipe
- `src/krux/input.py`: src-krux-input.py#178:wipe, src-krux-input.py#184:wipe, src-krux-input.py#190:wipe, src-krux-input.py#196:wipe, src-krux-input.py#202:entropy
- `src/krux/kef.py`: src-krux-kef.py#146:encryption, src-krux-kef.py#222:encryption
- `src/krux/key.py`: src-krux-key.py#245:signing, src-krux-key.py#249:signing, src-krux-key.py#320:wipe, src-krux-key.py#326:wipe
- `src/krux/krux_settings.py`: src-krux-krux-settings.py#419:encryption
- `src/krux/pages/__init__.py`: src-krux-pages-init-.py#103:confirmation, src-krux-pages-init-.py#380:secret-exposure, src-krux-pages-init-.py#569:lock, src-krux-pages-init-.py#724:lock, src-krux-pages-init-.py#748:wipe, src-krux-pages-init-.py#758:wipe
- `src/krux/pages/capture_entropy.py`: src-krux-pages-capture-entropy.py#47:entropy, src-krux-pages-capture-entropy.py#86:entropy
- `src/krux/pages/datum_tool.py`: src-krux-pages-datum-tool.py#726:encryption
- `src/krux/pages/device_tests.py`: src-krux-pages-device-tests.py#286:encryption
- `src/krux/pages/encryption_ui.py`: src-krux-pages-encryption-ui.py#52:encryption, src-krux-pages-encryption-ui.py#171:encryption, src-krux-pages-encryption-ui.py#176:encryption, src-krux-pages-encryption-ui.py#551:encryption, src-krux-pages-encryption-ui.py#578:encryption, src-krux-pages-encryption-ui.py#663:encryption, src-krux-pages-encryption-ui.py#725:encryption, src-krux-pages-encryption-ui.py#759:encryption
- `src/krux/pages/fill_flash.py`: src-krux-pages-fill-flash.py#51:entropy, src-krux-pages-fill-flash.py#70:entropy
- `src/krux/pages/flash_tools.py`: src-krux-pages-flash-tools.py#172:wipe, src-krux-pages-flash-tools.py#214:pin, src-krux-pages-flash-tools.py#244:entropy
- `src/krux/pages/home_pages/home.py`: src-krux-pages-home-pages-home.py#68:secret-exposure, src-krux-pages-home-pages-home.py#250:signing, src-krux-pages-home-pages-home.py#328:wipe, src-krux-pages-home-pages-home.py#505:signing, src-krux-pages-home-pages-home.py#565:signing
- `src/krux/pages/home_pages/mnemonic_backup.py`: src-krux-pages-home-pages-mnemonic-backup.py#82:encryption, src-krux-pages-home-pages-mnemonic-backup.py#89:encryption
- `src/krux/pages/home_pages/mnemonic_xor.py`: src-krux-pages-home-pages-mnemonic-xor.py#57:entropy, src-krux-pages-home-pages-mnemonic-xor.py#66:review
- `src/krux/pages/home_pages/sign_message_ui.py`: src-krux-pages-home-pages-sign-message-ui.py#139:signing, src-krux-pages-home-pages-sign-message-ui.py#159:signing, src-krux-pages-home-pages-sign-message-ui.py#193:signing, src-krux-pages-home-pages-sign-message-ui.py#213:signing, src-krux-pages-home-pages-sign-message-ui.py#236:signing, src-krux-pages-home-pages-sign-message-ui.py#370:signing
- `src/krux/pages/login.py`: src-krux-pages-login.py#105:entropy
- `src/krux/pages/new_mnemonic/dice_rolls.py`: src-krux-pages-new-mnemonic-dice-rolls.py#58:entropy, src-krux-pages-new-mnemonic-dice-rolls.py#83:entropy
- `src/krux/pages/screensaver.py`: src-krux-pages-screensaver.py#28:lock
- `src/krux/pages/stack_1248.py`: src-krux-pages-stack-1248.py#605:review
- `src/krux/pages/tiny_seed.py`: src-krux-pages-tiny-seed.py#162:secret-exposure
- `src/krux/pages/tools.py`: src-krux-pages-tools.py#68:wipe
- `src/krux/pages/wallet_settings.py`: src-krux-pages-wallet-settings.py#137:passphrase
- `src/krux/power.py`: src-krux-power.py#90:lock
- `src/krux/psbt.py`: src-krux-psbt.py#489:signing, src-krux-psbt.py#546:signing
- `src/krux/touch.py`: src-krux-touch.py#268:wipe, src-krux-touch.py#275:wipe, src-krux-touch.py#282:wipe, src-krux-touch.py#289:wipe
- `src/krux/translations/fr.py`: src-krux-translations-fr.py#159:warning-text

| id | module | line | kind: the texts the rule fired on, or the symbol it is named by |
|---|---|---|---|
| sec:src-krux-pages-init-.py#103:confirmation | src/krux/pages/__init__.py | 103 | confirmation: Page.esc_prompt |  |
| sec:src-krux-encryption.py#64:encryption | src/krux/encryption.py | 64 | encryption: MnemonicStorage._deprecated_decrypt |  |
| sec:src-krux-encryption.py#99:encryption | src/krux/encryption.py | 99 | encryption: MnemonicStorage.decrypt |  |
| sec:src-krux-encryption.py#122:encryption | src/krux/encryption.py | 122 | encryption: MnemonicStorage.store_encrypted_kef |  |
| sec:src-krux-kef.py#146:encryption | src/krux/kef.py | 146 | encryption: Cipher.encrypt |  |
| sec:src-krux-kef.py#222:encryption | src/krux/kef.py | 222 | encryption: Cipher.decrypt |  |
| sec:src-krux-krux-settings.py#419:encryption | src/krux/krux_settings.py | 419 | encryption: EncryptionSettings |  |
| sec:src-krux-pages-datum-tool.py#726:encryption | src/krux/pages/datum_tool.py | 726 | encryption: DatumTool._decrypt_as_kef_envelope |  |
| sec:src-krux-pages-device-tests.py#286:encryption | src/krux/pages/device_tests.py | 286 | encryption: DeviceTests.multi_layer_decrypt |  |
| sec:src-krux-pages-encryption-ui.py#52:encryption | src/krux/pages/encryption_ui.py | 52 | encryption: decrypt_kef |  |
| sec:src-krux-pages-encryption-ui.py#171:encryption | src/krux/pages/encryption_ui.py | 171 | encryption: KEFEnvelope.note_decrypt_failure |  |
| sec:src-krux-pages-encryption-ui.py#176:encryption | src/krux/pages/encryption_ui.py | 176 | encryption: KEFEnvelope.note_decrypt_success |  |
| sec:src-krux-pages-encryption-ui.py#551:encryption | src/krux/pages/encryption_ui.py | 551 | encryption: EncryptionKey.load_qr_encryption_key |  |
| sec:src-krux-pages-encryption-ui.py#578:encryption | src/krux/pages/encryption_ui.py | 578 | encryption: EncryptMnemonic._encrypt_mnemonic_with_label |  |
| sec:src-krux-pages-encryption-ui.py#663:encryption | src/krux/pages/encryption_ui.py | 663 | encryption: EncryptMnemonic.encrypted_qr_code |  |
| sec:src-krux-pages-encryption-ui.py#725:encryption | src/krux/pages/encryption_ui.py | 725 | encryption: LoadEncryptedMnemonic._load_encrypted_mnemonic |  |
| sec:src-krux-pages-encryption-ui.py#759:encryption | src/krux/pages/encryption_ui.py | 759 | encryption: LoadEncryptedMnemonic._remove_encrypted_mnemonic |  |
| sec:src-krux-pages-home-pages-mnemonic-backup.py#82:encryption | src/krux/pages/home_pages/mnemonic_backup.py | 82 | encryption: MnemonicsView.encrypt_mnemonic_menu |  |
| sec:src-krux-pages-home-pages-mnemonic-backup.py#89:encryption | src/krux/pages/home_pages/mnemonic_backup.py | 89 | encryption: MnemonicsView.encrypt_qr_code |  |
| sec:src-krux-bip39.py#10:entropy | src/krux/bip39.py | 10 | entropy: entropy_checksum |  |
| sec:src-krux-input.py#202:entropy | src/krux/input.py | 202 | entropy: Input.wdt_feed_inc_entropy |  |
| sec:src-krux-pages-capture-entropy.py#47:entropy | src/krux/pages/capture_entropy.py | 47 | entropy: CameraEntropy |  |
| sec:src-krux-pages-capture-entropy.py#86:entropy | src/krux/pages/capture_entropy.py | 86 | entropy: CameraEntropy.entropy_measurement_update |  |
| sec:src-krux-pages-fill-flash.py#51:entropy | src/krux/pages/fill_flash.py | 51 | entropy: FillFlash.capture_image_with_sufficient_entropy |  |
| sec:src-krux-pages-fill-flash.py#70:entropy | src/krux/pages/fill_flash.py | 70 | entropy: FillFlash.fill_flash_with_camera_entropy |  |
| sec:src-krux-pages-flash-tools.py#244:entropy | src/krux/pages/flash_tools.py | 244 | entropy: FlashHash.hash_to_random_color |  |
| sec:src-krux-pages-home-pages-mnemonic-xor.py#57:entropy | src/krux/pages/home_pages/mnemonic_xor.py | 57 | entropy: MnemonicXOR._validate_entropy |  |
| sec:src-krux-pages-login.py#105:entropy | src/krux/pages/login.py | 105 | entropy: Login.new_key_from_dice |  |
| sec:src-krux-pages-new-mnemonic-dice-rolls.py#58:entropy | src/krux/pages/new_mnemonic/dice_rolls.py | 58 | entropy: DiceEntropy |  |
| sec:src-krux-pages-new-mnemonic-dice-rolls.py#83:entropy | src/krux/pages/new_mnemonic/dice_rolls.py | 83 | entropy: DiceEntropy.calculate_entropy |  |
| sec:src-krux-auto-shutdown.py#35:lock | src/krux/auto_shutdown.py | 35 | lock: AutoShutdown |  |
| sec:src-krux-pages-init-.py#569:lock | src/krux/pages/__init__.py | 569 | lock: Page.shutdown |  |
| sec:src-krux-pages-init-.py#724:lock | src/krux/pages/__init__.py | 724 | lock: Menu.screensaver |  |
| sec:src-krux-pages-screensaver.py#28:lock | src/krux/pages/screensaver.py | 28 | lock: ScreenSaver |  |
| sec:src-krux-power.py#90:lock | src/krux/power.py | 90 | lock: PowerManager.shutdown |  |
| sec:src-krux-pages-wallet-settings.py#137:passphrase | src/krux/pages/wallet_settings.py | 137 | passphrase: PassphraseEditor._load_qr_passphrase |  |
| sec:src-krux-pages-flash-tools.py#214:pin | src/krux/pages/flash_tools.py | 214 | pin: FlashHash.hash_pin_with_flash |  |
| sec:src-krux-pages-home-pages-mnemonic-xor.py#66:review | src/krux/pages/home_pages/mnemonic_xor.py | 66 | review: MnemonicXOR._check_last_word |  |
| sec:src-krux-pages-stack-1248.py#605:review | src/krux/pages/stack_1248.py | 605 | review: Stackbit.preview_word |  |
| sec:src-krux-pages-init-.py#380:secret-exposure | src/krux/pages/__init__.py | 380 | secret-exposure: Page.display_mnemonic |  |
### views: 11 unreached of 40

- `src/krux/pages/capture_entropy.py`: CameraEntropy
- `src/krux/pages/datum_tool.py`: DatumTool
- `src/krux/pages/encryption_ui.py`: KEFEnvelope
- `src/krux/pages/file_manager.py`: FileManager
- `src/krux/pages/file_operations.py`: SaveFile
- `src/krux/pages/fill_flash.py`: FillFlash
- `src/krux/pages/flash_tools.py`: FlashHash
- `src/krux/pages/home_pages/sign_message_ui.py`: SignMessage
- `src/krux/pages/new_mnemonic/dice_rolls.py`: DiceEntropy
- `src/krux/pages/print_page.py`: PrintPage
- `src/krux/pages/tc_code_verification.py`: TCCodeVerification

| id | module | line | doc |
|---|---|---|---|
| view:CameraEntropy | src/krux/pages/capture_entropy.py | 47 | Class for capturing entropy from a snapshot |  |
| view:DatumTool | src/krux/pages/datum_tool.py | 412 | Krux Datum Tool |  |
| view:KEFEnvelope | src/krux/pages/encryption_ui.py | 153 | UI to handle KEF-Encryption-Format Envelopes |  |
| view:FileManager | src/krux/pages/file_manager.py | 34 | Helper class to handle files interface |  |
| view:SaveFile | src/krux/pages/file_operations.py | 36 | File saver user interface |  |
| view:FillFlash | src/krux/pages/fill_flash.py | 44 | Fill the flash memory with entropy data from the camera. |  |
| view:FlashHash | src/krux/pages/flash_tools.py | 205 | Generate a human recognizable snapshot of the flash memory tied to a t |  |
| view:SignMessage | src/krux/pages/home_pages/sign_message_ui.py | 53 | Message Signing user interface |  |
| view:DiceEntropy | src/krux/pages/new_mnemonic/dice_rolls.py | 58 | Capture and analise entropy from dice rolls |  |
| view:PrintPage | src/krux/pages/print_page.py | 29 | Printing user interface |  |
| view:TCCodeVerification | src/krux/pages/tc_code_verification.py | 34 | Tamper Check Code Verification Page |  |
### controls: 13 unreached of 114

- `src/krux/pages/home_pages/bip85.py`: Bip85:qr-code, Bip85:save-to-sd-card
- `src/krux/pages/home_pages/home.py`: Home:review-again, Home:sign-to-qr-code, Home:sign-to-sd-card
- `src/krux/pages/home_pages/sign_message_ui.py`: SignMessage:sign-to-qr-code, SignMessage:sign-to-sd-card
- `src/krux/pages/home_pages/wallet_descriptor.py`: WalletDescriptor:plaintext, WalletDescriptor:encrypted
- `src/krux/pages/new_mnemonic/dice_rolls.py`: DiceEntropy:stats-for-nerds, DiceEntropy:generate-mnemonic
- `src/krux/pages/qr_view.py`: SeedQRView:save-qr-image-to-sd-card, SeedQRView:print-as-qr

| id | module | line | label |
|---|---|---|---|
| ctl:Bip85:qr-code | src/krux/pages/home_pages/bip85.py | 168 | QR Code |  |
| ctl:Bip85:save-to-sd-card | src/krux/pages/home_pages/bip85.py | 168 | Save to SD card |  |
| ctl:Home:review-again | src/krux/pages/home_pages/home.py | 251 | Review Again |  |
| ctl:Home:sign-to-qr-code | src/krux/pages/home_pages/home.py | 251 | Sign to QR code |  |
| ctl:Home:sign-to-sd-card | src/krux/pages/home_pages/home.py | 251 | Sign to SD card |  |
| ctl:SignMessage:sign-to-qr-code | src/krux/pages/home_pages/sign_message_ui.py | 285 | Sign to QR code |  |
| ctl:SignMessage:sign-to-sd-card | src/krux/pages/home_pages/sign_message_ui.py | 285 | Sign to SD card |  |
| ctl:WalletDescriptor:plaintext | src/krux/pages/home_pages/wallet_descriptor.py | 75 | Plaintext |  |
| ctl:WalletDescriptor:encrypted | src/krux/pages/home_pages/wallet_descriptor.py | 75 | Encrypted |  |
| ctl:DiceEntropy:stats-for-nerds | src/krux/pages/new_mnemonic/dice_rolls.py | 322 | Stats for Nerds |  |
| ctl:DiceEntropy:generate-mnemonic | src/krux/pages/new_mnemonic/dice_rolls.py | 322 | Generate Mnemonic |  |
| ctl:SeedQRView:save-qr-image-to-sd-card | src/krux/pages/qr_view.py | 576 | Save QR Image to SD Card |  |
| ctl:SeedQRView:print-as-qr | src/krux/pages/qr_view.py | 576 | Print as QR |  |
### capabilities: 13 unreached of 114

- `src/krux/pages/home_pages/bip85.py`: bip85/qr-code, bip85/save-to-sd-card
- `src/krux/pages/home_pages/home.py`: review-again, sign-to-qr-code, sign-to-sd-card
- `src/krux/pages/home_pages/sign_message_ui.py`: message/sign-to-qr-code, message/sign-to-sd-card
- `src/krux/pages/home_pages/wallet_descriptor.py`: wallet-descriptor/encrypted, wallet-descriptor/plaintext
- `src/krux/pages/new_mnemonic/dice_rolls.py`: via-d6/generate-mnemonic, via-d6/stats-for-nerds
- `src/krux/pages/qr_view.py`: backup-mnemonic/seedqr/print-as-qr, backup-mnemonic/seedqr/save-qr-image-to-sd-card
### transitions: 74 unreached of 105

- `src/boot.py`: 678a1e43, 4a53473c, a90ebae1, 2db6eb3b
- `src/krux/pages/__init__.py`: ec1cccf4, bac13691, c82af990, 16fef940
- `src/krux/pages/datum_tool.py`: e6f62f16, 7b44f4f3, 475116fa, 5d89aee0, adb73ef3, 2bee72c9
- `src/krux/pages/device_tests.py`: 87859151, 907c0289, ce4aa098, c3be4f17, 0bfa4ef1
- `src/krux/pages/encryption_ui.py`: af16e74d, e69a7cda, f365ad8a, 4e32a697, c51ae02c, e264ae16
- `src/krux/pages/flash_tools.py`: 9482ff92, a37a0248
- `src/krux/pages/home_pages/bip85.py`: de518b19, 0f9e702a, 1a5e44a1, 9fc845f0
- `src/krux/pages/home_pages/home.py`: aee2cce0, a83d7e1b, 0968ac67, 962cb477, 7821772b, 9a359dbd, 37bfc3f1, af1fe309, a8cf7d1b, 507bed28, 2a1c91bf
- `src/krux/pages/home_pages/mnemonic_backup.py`: 3e5ab4b2, 56843706, 57acb33b, dc29d416, aade4e05, 48dc8faa, 50b2b275
- `src/krux/pages/login.py`: 4b3e86f8, 7148ed04, d709ea38, 2004271e, 48626e44, ed21589e
- `src/krux/pages/mnemonic_loader.py`: 97276d69, b6249b56, c8dfefe9, 41375742, 75a34b39, b5b6b779, 5c8ef0b3, 7602037c, fe2dea46, d0839176, dff9e232
- `src/krux/pages/qr_view.py`: 7cbd14b5
- `src/krux/pages/tools.py`: 06cbb230, 95f2018f, 2fd4ae7f, 2b3a95a0, e77e859f
- `src/krux/pages/wallet_settings.py`: 7c722f00, 621a79bf

22 of them are `stay` by a row the live run pressed, and whether the menu stayed is not read from the graph:
- e6f62f16 (DatumToolMenu --[Via Camera]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 475116fa (DatumToolMenu --[Via Manual Input]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- ce4aa098 (DeviceTests --[Print Test QR]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- c3be4f17 (DeviceTests --[Test Suite]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- de518b19 (Bip85 --[BIP39 Mnemonic]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 9fc845f0 (Bip85 --[Base64 Password]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 0968ac67 (Home --[Wallet]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 7821772b (Home --[Sign]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 16fef940 (Home --[Shutdown]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 507bed28 (Home --[PSBT]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- dc29d416 (MnemonicsView --[Numbers]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- aade4e05 (MnemonicsView --[Stackbit 1248]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 97276d69 (Login --[Load Mnemonic]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 4b3e86f8 (Login --[New Mnemonic]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- d709ea38 (Login --[Via Camera]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- ed21589e (Login --[Via D6]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- b6249b56 (MnemonicLoader --[QR Code]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 75a34b39 (MnemonicLoader --[From Storage]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- b5b6b779 (MnemonicLoader --[Other Formats]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- dff9e232 (MnemonicLoader --[Standard]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 2b3a95a0 (Tools --[Flash Tools]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph
- 621a79bf (PassphraseEditor --[Scan BIP39 Passphrase]): the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph

| id | module |  | what the AST read: from --[row]--> to |
|---|---|---|---|
| tr:e6f62f16 | src/krux/pages/datum_tool.py |  | DatumToolMenu --[Via Camera]--> stay: return MENU_CONTINUE |  |
| tr:7b44f4f3 | src/krux/pages/datum_tool.py |  | DatumToolMenu --[Via Camera]--> DatumTool: opens DatumTool |  |
| tr:475116fa | src/krux/pages/datum_tool.py |  | DatumToolMenu --[Via Manual Input]--> stay: return MENU_CONTINUE |  |
| tr:5d89aee0 | src/krux/pages/datum_tool.py |  | DatumToolMenu --[Via Manual Input]--> DatumTool: opens DatumTool |  |
| tr:adb73ef3 | src/krux/pages/datum_tool.py |  | DatumToolMenu --[From Storage]--> Utils: opens Utils |  |
| tr:2bee72c9 | src/krux/pages/datum_tool.py |  | DatumToolMenu --[From Storage]--> DatumTool: opens DatumTool |  |
| tr:87859151 | src/krux/pages/device_tests.py |  | DeviceTests --[Check SD Card]--> FileManager: opens FileManager |  |
| tr:907c0289 | src/krux/pages/device_tests.py |  | DeviceTests --[Print Test QR]--> Utils: opens Utils |  |
| tr:ce4aa098 | src/krux/pages/device_tests.py |  | DeviceTests --[Print Test QR]--> stay: return MENU_CONTINUE |  |
| tr:c3be4f17 | src/krux/pages/device_tests.py |  | DeviceTests --[Test Suite]--> stay: return MENU_CONTINUE |  |
| tr:0bfa4ef1 | src/krux/pages/device_tests.py |  | DeviceTests --[Touchscreen]--> stay: return MENU_CONTINUE |  |
| tr:ec1cccf4 | src/krux/pages/__init__.py |  | Disclaimer --[Shutdown]--> exit: return MENU_SHUTDOWN |  |
| tr:bac13691 | src/krux/pages/__init__.py |  | Disclaimer --[Shutdown]--> stay: return MENU_CONTINUE |  |
| tr:af16e74d | src/krux/pages/encryption_ui.py |  | EncryptionKey --[Type Key]--> unknown: no effect read |  |
| tr:e69a7cda | src/krux/pages/encryption_ui.py |  | EncryptionKey --[Scan Key QR Code]--> QRCodeCapture: opens QRCodeCapture |  |
| tr:f365ad8a | src/krux/pages/encryption_ui.py |  | EncryptionKey --[Scan Key QR Code]--> pop: return None |  |
| tr:4e32a697 | src/krux/pages/encryption_ui.py |  | EncryptMnemonic --[Store on Flash]--> stay: returns None |  |
| tr:c51ae02c | src/krux/pages/encryption_ui.py |  | EncryptMnemonic --[Encrypted QR Code]--> stay: returns None |  |
| tr:e264ae16 | src/krux/pages/encryption_ui.py |  | EncryptMnemonic --[Encrypted QR Code]--> SeedQRView: opens SeedQRView |  |
| tr:9482ff92 | src/krux/pages/flash_tools.py |  | FlashTools --[TC Flash Hash]--> TCCodeVerification: opens TCCodeVerification |  |
| tr:a37a0248 | src/krux/pages/flash_tools.py |  | FlashTools --[TC Flash Hash]--> FlashHash: opens FlashHash |  |
| tr:de518b19 | src/krux/pages/home_pages/bip85.py |  | Bip85 --[BIP39 Mnemonic]--> stay: return MENU_CONTINUE |  |
| tr:0f9e702a | src/krux/pages/home_pages/bip85.py |  | Bip85 --[BIP39 Mnemonic]--> Utils: opens Utils |  |
| tr:1a5e44a1 | src/krux/pages/home_pages/bip85.py |  | Bip85 --[Base64 Password]--> Utils: opens Utils |  |
| tr:9fc845f0 | src/krux/pages/home_pages/bip85.py |  | Bip85 --[Base64 Password]--> stay: return MENU_CONTINUE |  |
| tr:aee2cce0 | src/krux/pages/home_pages/home.py |  | Home --[Backup Mnemonic]--> MnemonicsView: opens MnemonicsView |  |
| tr:a83d7e1b | src/krux/pages/home_pages/home.py |  | Home --[Extended Public Key]--> PubkeyView: opens PubkeyView |  |
| tr:0968ac67 | src/krux/pages/home_pages/home.py |  | Home --[Wallet]--> stay: return MENU_CONTINUE |  |
| tr:962cb477 | src/krux/pages/home_pages/home.py |  | Home --[Address]--> Addresses: opens Addresses |  |
| tr:7821772b | src/krux/pages/home_pages/home.py |  | Home --[Sign]--> stay: return MENU_CONTINUE |  |
| tr:c82af990 | src/krux/pages/__init__.py |  | Home --[Shutdown]--> exit: return MENU_SHUTDOWN |  |
| tr:16fef940 | src/krux/pages/__init__.py |  | Home --[Shutdown]--> stay: return MENU_CONTINUE |  |
| tr:9a359dbd | src/krux/pages/home_pages/home.py |  | Home --[Passphrase]--> PassphraseEditor: opens PassphraseEditor |  |
| tr:37bfc3f1 | src/krux/pages/home_pages/home.py |  | Home --[Customize]--> WalletSettings: opens WalletSettings |  |
| tr:af1fe309 | src/krux/pages/home_pages/home.py |  | Home --[BIP85]--> Bip85: opens Bip85 |  |
| tr:a8cf7d1b | src/krux/pages/home_pages/home.py |  | Home --[Mnemonic XOR]--> MnemonicXOR: opens MnemonicXOR |  |
| tr:507bed28 | src/krux/pages/home_pages/home.py |  | Home --[PSBT]--> stay: return MENU_CONTINUE |  |
| tr:2a1c91bf | src/krux/pages/home_pages/home.py |  | Home --[Message]--> SignMessage: opens SignMessage |  |
| tr:3e5ab4b2 | src/krux/pages/home_pages/mnemonic_backup.py |  | MnemonicsView --[Plaintext QR]--> Utils: opens Utils |  |
| tr:56843706 | src/krux/pages/home_pages/mnemonic_backup.py |  | MnemonicsView --[SeedQR]--> SeedQRView: opens SeedQRView |  |
### settings: 73 unreached of 73

- `src/krux/krux_settings.py`: I18nSettings.namespace, I18nSettings.locale, DefaultWallet.namespace, DefaultWallet.network, DefaultWallet.script_type, DefaultWallet.policy_type, ThermalSettings.namespace, AdafruitPrinterSettings.namespace, AdafruitPrinterSettings.baudrate, AdafruitPrinterSettings.paper_width, AdafruitPrinterSettings.tx_pin, AdafruitPrinterSettings.rx_pin, AdafruitPrinterSettings.line_delay, AdafruitPrinterSettings.scale, CNCSettings.namespace, CNCSettings.invert, CNCSettings.cut_method, CNCSettings.unit, CNCSettings.flute_diameter, CNCSettings.plunge_rate, CNCSettings.feed_rate, CNCSettings.cut_depth, CNCSettings.depth_per_pass, CNCSettings.part_size, CNCSettings.border_padding, CNCSettings.head_type, CNCSettings.head_power, GRBLSettings.namespace, GRBLSettings.baudrate, GRBLSettings.tx_pin, GRBLSettings.rx_pin, PrinterSettings.PRINTERS, PrinterSettings.namespace, PrinterSettings.driver, ButtonsSettings.namespace, ButtonsSettings.default_deb, ButtonsSettings.debounce, TouchSettings.namespace, TouchSettings.default_th, TouchSettings.threshold, DisplayAmgSettings.namespace, DisplayAmgSettings.flipped_x_coordinates, DisplayAmgSettings.inverted_colors, DisplayAmgSettings.bgr_colors, DisplayAmgSettings.lcd_type, DisplaySettings.namespace, HardwareSettings.namespace, PersistSettings.namespace, PersistSettings.location, EncryptionSettings.MODE_NAMES, EncryptionSettings.namespace, EncryptionSettings.version, EncryptionSettings.pbkdf2_iterations, ThemeSettings.DARK_THEME, ThemeSettings.LIGHT_THEME, ThemeSettings.ORANGE_THEME, ThemeSettings.GREEN_THEME, ThemeSettings.PINK_THEME, ThemeSettings.DARK_THEME_NAME, ThemeSettings.LIGHT_THEME_NAME, ThemeSettings.ORANGE_THEME_NAME, ThemeSettings.GREEN_THEME_NAME, ThemeSettings.PINK_THEME_NAME, ThemeSettings.THEME_NAMES, ThemeSettings.namespace, ThemeSettings.theme, ThemeSettings.screensaver_time, SecuritySettings.namespace, SecuritySettings.auto_shutdown, SecuritySettings.hide_mnemonic, SecuritySettings.boot_flash_hash, Settings.namespace, Settings._instance

Not joinable: a setting has no label in the catalogue, and the screen shows labels only (the live settings menus are rows without a record: the table of live-only controls). Their class is the template's, or unreached.


## Named (not reached live; the template names them)

- security (0): 
- views (0): 
- controls (4): Disclaimer:i-understand, Disclaimer:shutdown, SeedQRView:return-to-qr-viewer, SeedQRView:toggle-brightness
- capabilities (4): backup-mnemonic/seedqr/return-to-qr-viewer, backup-mnemonic/seedqr/toggle-brightness, i-understand, shutdown
- transitions (0): 
- settings (0): 

## Reached, not verified (reached-unverified)

(none)

States not verified: 0.

| states | symbols | depth | drift |
|---|---|---|---|

## Exercised (reached live and verified)

- views (29): DatumToolMenu [rows], DeviceTests [rows, shown], Disclaimer [shown], EncryptionKey [shown], EncryptMnemonic [shown], LoadEncryptedMnemonic [shown], FlashTools [shown], Addresses [shown], Bip85 [shown], Home [rows, shown], MnemonicsView [shown], MnemonicXOR [shown], PubkeyView [shown], WalletDescriptor [shown], Login [rows, shown], MnemonicEditor [widget, shown], MnemonicLoader [shown, rows], QRCodeCapture [widget], SeedQRView [shown], SettingsPage [shown], Stackbit [shown], TinySeed [shown], TinyScanner [shown], Tools [rows], Utils [shown], PassphraseEditor [shown], WalletSettings [rows, shown], Page.load_method [shown], Page.choose_len_mnemonic [shown]
- controls (97): Page.load_method:load-from-camera [offered, pressed], Page.load_method:load-from-sd-card [offered], Page.choose_len_mnemonic:12-words [offered, pressed], Page.choose_len_mnemonic:24-words [offered, pressed], DatumToolMenu:via-camera [offered, pressed], DatumToolMenu:via-manual-input [offered, pressed], DatumToolMenu:from-storage [offered, pressed], DeviceTests:check-sd-card [offered, pressed], DeviceTests:print-test-qr [offered, pressed], DeviceTests:test-suite [offered, pressed], DeviceTests:touchscreen [offered], EncryptionKey:type-key [offered], EncryptionKey:scan-key-qr-code [offered], EncryptMnemonic:store-on-flash [offered], EncryptMnemonic:store-on-sd-card [offered], EncryptMnemonic:encrypted-qr-code [offered], FlashTools:flash-map [offered, pressed], FlashTools:tc-flash-hash [offered, pressed], FlashTools:erase-user-s-data [offered, pressed], Addresses:scan-address [offered, pressed], Addresses:list-addresses [offered, pressed], Addresses:export-addresses [offered], Addresses:receive [offered, pressed], Addresses:change [offered, pressed], Bip85:bip39-mnemonic [offered, pressed], Bip85:base64-password [offered, pressed], Home:backup-mnemonic [offered, pressed], Home:extended-public-key [offered, pressed], Home:wallet [offered, pressed], Home:address [offered, pressed], Home:sign [offered, pressed], Home:shutdown [offered, pressed], Home:wallet-descriptor [offered, pressed], Home:passphrase [offered, pressed], Home:customize [offered, pressed], Home:bip85 [offered, pressed], Home:mnemonic-xor [offered, pressed], Home:psbt [offered, pressed], Home:message [offered, pressed], MnemonicsView:qr-code [offered, pressed]
- capabilities (97): encryptionkey/scan-key-qr-code [offered], encryptionkey/type-key [offered], mnemonicloader/decimal [offered, pressed], mnemonicloader/from-storage [offered, pressed], mnemonicloader/hexadecimal [offered, pressed], mnemonicloader/octal [offered, pressed], mnemonicloader/other-formats [offered, pressed], mnemonicloader/qr-code [offered, pressed], mnemonicloader/stackbit-1248 [offered, pressed], mnemonicloader/standard [offered, pressed], mnemonicloader/vertical [offered, pressed], mnemonicloader/word-numbers [offered, pressed], mnemonicloader/words [offered, pressed], page-choose-len-mnemonic/12-words [offered, pressed], page-choose-len-mnemonic/24-words [offered, pressed], page-load-method/load-from-sd-card [offered], page-load-method/load-from-camera [offered, pressed], about [offered, pressed], address [offered, pressed], address/change [offered, pressed], address/export-addresses [offered], address/list-addresses [offered, pressed], address/receive [offered, pressed], address/scan-address [offered, pressed], bip85 [offered, pressed], bip85/bip39-mnemonic [offered, pressed], bip85/base64-password [offered, pressed], backup-mnemonic [offered, pressed], backup-mnemonic/compact-seedqr [offered, pressed], backup-mnemonic/decimal [offered, pressed], backup-mnemonic/encrypted [offered, pressed], backup-mnemonic/encrypted/encrypted-qr-code [offered], backup-mnemonic/encrypted/store-on-flash [offered], backup-mnemonic/encrypted/store-on-sd-card [offered], backup-mnemonic/encrypted-qr-code [offered, pressed], backup-mnemonic/hexadecimal [offered, pressed], backup-mnemonic/numbers [offered, pressed], backup-mnemonic/octal [offered, pressed], backup-mnemonic/other-formats [offered, pressed], backup-mnemonic/plaintext-qr [offered, pressed]
- transitions (31): 33edcc64 [edge], 04c1efdc [edge], ac696a78 [edge], f4849be0 [edge], 53efe4df [edge], f69f35ba [edge], 752a88ce [edge], b5a745af [edge], b6d2a251 [edge], ce3f4e46 [edge], 149dd8be [edge], 37da4929 [edge], de10efe1 [edge], ffc0e8d4 [edge], 7ef665b5 [edge], 364032d9 [edge], 64962aae [edge], 3370a901 [edge], e972ef59 [edge], 507d3d7a [edge], b5feddc6 [edge], 514fe220 [edge], ec3ae6cc [edge], 74de20db [edge], 06491189 [edge], cce36088 [edge], d1bdd426 [edge], 6a0910a4 [edge], 527ab994 [edge], d472b594 [edge], b4263502 [edge]
- settings (0): 
- security (17): src-krux-pages-init-.py#448:confirmation [frame], src-krux-pages-disclaimer.py#67:warning-text [frame, text], src-krux-pages-encryption-ui.py#417:encryption [class], src-krux-pages-encryption-ui.py#476:encryption [frame], src-krux-pages-encryption-ui.py#570:encryption [class], src-krux-pages-encryption-ui.py#597:encryption [frame], src-krux-pages-encryption-ui.py#679:encryption [class], src-krux-pages-flash-tools.py#184:wipe [frame], src-krux-pages-flash-tools.py#197:warning-text [frame], src-krux-pages-home-pages-home.py#89:passphrase [frame], src-krux-pages-home-pages-home.py#207:signing [frame], src-krux-pages-home-pages-mnemonic-backup.py#96:secret-exposure [frame], src-krux-pages-qr-view.py#50:secret-exposure [class], src-krux-pages-settings-page.py#179:warning-text [frame], src-krux-pages-wallet-settings.py#61:passphrase [class], src-krux-pages-wallet-settings.py#68:passphrase [frame], src-krux-pages-wallet-settings.py#128:passphrase [frame]
