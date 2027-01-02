# Exploration of python

Command: `/home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux`

- states: **231** (depth reached 10, unexpanded 2, terminal 2)
- edges tried: **1283** in 1517 boots, 445.8 s
- by outcome: ok 1268, ended 4, closed 1, timeout 3, drift 7
- two recordings: 231 states verified, 0 drift

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `8a218d60` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=25 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 1 | `e3ace091` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/84 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 1 | `53aa61a5` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `c6d3dcb9` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `e5286e6a` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `41c977a7` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `6fa4e95b` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `ff58617f` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `9c223e9f` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `81ada485` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `bddef0f7` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `11962704` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `ebdb930f` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `8dc73394` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 1 | `4e1433dd` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 2 | `09de6d88` | PassphraseEditor.load_passphrase_m |  | focus=0 window=1..3 | Type BIP39 Passphrase, Scan BIP39 Passphrase, < Back | krux.pages.wallet_settings.PassphraseEditor.load_passphrase_menu |
| 2 | `48d1a630` | MnemonicLoader.load_key/Menu.run_l |  | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 2 | `76ef59c7` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 2 | `b7da8c80` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 2 | `aad4dfd0` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=24 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 3 | `d583850b` | LoadEncryptedMnemonic.load_from_st |  | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 3 | `dad1bb78` | WalletSettings._coin_type/Menu.run |  | focus=0 window=1..3 | Mainnet, Testnet, < Back | krux.pages.wallet_settings.WalletSettings._coin_type |
| 3 | `bc68fb3c` | WalletSettings._policy_type/Menu.r |  | focus=0 window=1..4 | Single-sig, Multisig, Miniscript (Experimental), < Back | krux.pages.wallet_settings.WalletSettings._policy_type |
| 3 | `171e870c` | WalletSettings._script_type/Menu.r |  | focus=0 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 3 | `5fc1d901` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `a7387879` | MnemonicLoader.load_other_formats/ |  | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 3 | `701a2a1e` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 3 | `e877b1fa` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 3 | `94e90102` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=0 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 3 | `c98722a5` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=0 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 3 | `baa001ea` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 3 | `911b0148` | Utils.capture_index_from_keypad/Pa | Account Index | focus=0 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 3 | `8f7b1c5f` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 3 | `574b8c2f` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `ed5bfdfa` | MnemonicLoader.load_key_from_qr_co |  | scan open |  | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_qr_code |
| 4 | `7c33ade1` | Disclaimer.show |  | page=1 |  | krux.pages.disclaimer.Disclaimer.show |
| 4 | `457fb03b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 4 | `963bc21f` | WalletSettings._miniscript_type/Me |  | focus=0 window=1..3 | Native Segwit - P2WSH, Taproot - P2TR, < Back | krux.pages.wallet_settings.WalletSettings._miniscript_type |
| 4 | `5d5d2eae` | MnemonicLoader.load_key_from_1248/ |  | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 4 | `8e9ce3b2` | MnemonicLoader.pre_load_key_from_d |  | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 4 | `5bc10818` | WalletSettings._script_type_multis |  | focus=0 window=1..4 | Legacy - 45, Nested Segwit - 48, Native Segwit - 48, < Back | krux.pages.wallet_settings.WalletSettings._script_type_multisig |
| 4 | `92115ccf` | Login.new_key/Menu.run_loop |  | focus=0 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 4 | `0141f7cc` | Page.run/Menu.run_loop |  | focus=0 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `76eecc04` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `8eaa42c7` | MnemonicLoader.load_key/Menu.run_l |  | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `454d6d56` | MnemonicLoader.load_key/Menu.run_l |  | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `f2c0382e` | MnemonicLoader.load_key/Menu.run_l |  | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `7e049cbf` | WalletSettings.customize_wallet/Me | Mainnet
Single-sig
P2WPKH
↳ m/84h/0h | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `d59605c4` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2PKH
↳ m/44h/1h/ | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `ea7127d4` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2SH-P2WPKH
↳ m/4 | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `0518fdbb` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2TR
↳ m/86h/1h/0 | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `6e5ff6fb` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 4 | `e3a96930` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=0 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 4 | `6ae33580` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=0 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 4 | `9567087e` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=0 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 4 | `957d3205` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=0 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 4 | `75bc0cb9` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `43bae241` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `9e8af2f8` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `7b3ba24b` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=4 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `8216f532` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
tpubDC8msFG | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `0cd7c1e8` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
vpub5Y6cjg7 | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `890bb815` | Home.passphrase/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.passphrase |
| 4 | `db58823c` | Home.bip85/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.bip85 |
| 4 | `b02ca228` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `e6cc571a` | Home.mnemonic_xor/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.mnemonic_xor |
| 4 | `2a69177f` | Home.customize/Page.prompt | Customizing your wallet
will generat | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.customize |
| 4 | `a72e4353` | WalletDescriptor.wallet/Page.promp | Wallet output descriptor
not found. | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 4 | `0469c4fa` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 4 | `2f2d9682` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `ab54f44c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `e880c06c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `6510547b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `f9841f25` | FlashTools.flash_tools_menu/Menu.r |  | focus=0 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 5 | `1f1b42c1` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `fc2e56e5` | Page.run/Menu.run_loop |  | focus=0 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 5 | `0fa211d8` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `00427afe` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `ae9c2876` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `cc7761ec` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 5 | `f0b48f98` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 5 | `11ba8b2e` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 5 | `72164103` | MnemonicLoader.load_other_formats/ |  | focus=4 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `8e0483e5` | MnemonicLoader.load_other_formats/ |  | focus=5 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `b5cf9077` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2TR
↳ m/48h/1h/0 | focus=0 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `1d3e0fb4` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2WSH
↳ m/48h/1h/ | focus=0 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `ee7db18e` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH-P2WSH
↳ m/48h/ | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `8bc2fd75` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH
↳ m/45h | focus=0 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `f2e090ab` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2WSH
↳ m/48h/1h/0h | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `5a54b8ff` | EncryptionKey.encryption_key/Menu. | ⊚ 73c5da0a | focus=0 window=1..2 | Type Key, Scan Key QR Code | krux.pages.encryption_ui.EncryptionKey.encryption_key |
| 5 | `b25eef68` | Bip85.export/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | BIP39 Mnemonic, Base64 Password, < Back | krux.pages.home_pages.bip85.Bip85.export |
| 5 | `fbb83874` | MnemonicsView.stackbit/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.stackbit |
| 5 | `5afeeea4` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 5 | `063b9ae4` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 5 | `860ce1af` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `4ca65c39` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=2 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 5 | `26495f96` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `05e0b32d` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `cf111f98` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=4 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `a57954ae` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Mainnet
Single-sig
↳ m/84 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `b731b97e` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/44 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `abdbad45` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/49 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `d3aa5757` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/86 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `21586985` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 5 | `25ae357c` | MnemonicsView.display_standard_qr/ | Plaintext QR | any button: back; PAGE: br |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_standard_qr |
| 5 | `dc4bd58a` | Login.about/Page.display_qr_codes | selfcustody.github.io/krux
Hardware: | any button: back; PAGE: br |  | krux.pages.login.Login.about |
| 5 | `20fab7c7` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `1d670db6` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 5 | `5bba8409` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 5 | `86744adf` | SettingsPage.restore_settings/Page |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.restore_settings |
| 5 | `29273cba` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `459ad0f3` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `ea14192a` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `9baf1059` | MnemonicLoader.load_key_from_tiny_ | Paint punched dots black
so they can | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_tiny_seed_image |
| 5 | `c14c2910` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `f689970a` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `d80eef1c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `12806074` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `6fac1928` | Stackbit.enter_1248 |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248 |
| 5 | `62408479` | Stackbit.enter_1248_vertical |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248_vertical |
| 5 | `6bc82ad8` | TinySeed.export |  | any button |  | krux.pages.tiny_seed.TinySeed.export |
| 6 | `b69404c3` | FlashTools.flash_map |  | any button |  | krux.pages.flash_tools.FlashTools.flash_map |
| 6 | `129bea6e` | Page.load_method/Menu.run_loop |  | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 6 | `7187526c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `93c098ff` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `4e1269f4` | MnemonicLoader.pre_load_key_from_d |  | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 6 | `b7956b53` | FlashTools.flash_tools_menu/Menu.r |  | focus=1 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 6 | `f4bfaf85` | Page.run/Menu.run_loop |  | focus=1 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `c56bbc20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `ed6c3434` | MnemonicLoader.pre_load_key_from_d |  | focus=2 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 6 | `6eaeecb3` | Page.run/Menu.run_loop |  | focus=2 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 6 | `2172c69c` | Page.run/Menu.run_loop |  | focus=2 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `fd0c3d7a` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `2997ae78` | Page.run/Menu.run_loop |  | focus=3 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `70c6bd7d` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 6 | `d17be672` | SettingsPage.namespace.handler/Men |  | focus=5 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `c3bbf3d7` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `8ddd8a4a` | SettingsPage.namespace.handler/Men |  | focus=7 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `adb3a48e` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `b84b90f5` | LoadEncryptedMnemonic.load_from_st | ⊚ 73c5da0a | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 6 | `e5edc39c` | Page.choose_len_mnemonic/Menu.run_ | ⊚ 73c5da0a | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 6 | `d9afa821` | MnemonicLoader.load_other_formats/ | ⊚ 73c5da0a | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `b4b7cef6` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=1 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 6 | `df63ba35` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=2 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 6 | `5e9aa3c2` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=3 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 6 | `83549756` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Miniscript
↳ m/48 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `309b654d` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Multisig
↳ m/45h
 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `6e8820fc` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Multisig
↳ m/48h/ | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `60891bf1` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
TR Miniscript
↳ m | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `3e7af6d2` | MnemonicsView._stackbit_standard |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_standard |
| 6 | `ee0096f1` | MnemonicsView._stackbit_vertical_d |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_vertical_default |
| 6 | `6d944be9` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `38fc6a98` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `e6aae4a7` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `acc40111` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `366cb0cd` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `2e0cd3fb` | WalletSettings._derivation_path/Pa | Derivation Path | focus=0 keyset=0 typed=14 |  | krux.pages.wallet_settings.WalletSettings._derivation_path |
| 6 | `5c791832` | WalletSettings._derivation_path/Pa | Derivation Path | focus=0 keyset=0 typed=5 |  | krux.pages.wallet_settings.WalletSettings._derivation_path |
| 6 | `4290a82a` | Utils.capture_index_from_keypad/Pa | Index | focus=0 keyset=0 typed=0 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `067c8897` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `eea1b57a` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `77786284` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `0cb49e96` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `ec1c024e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `40d62774` | DeviceTests.print_test/Page.displa | Krux Printer Test QR | any button: back; PAGE: br |  | krux.pages.device_tests.DeviceTests.print_test |
| 6 | `0ca3398d` | WalletDescriptor.wallet/Page.promp |  | answer=No | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 6 | `b68b2272` | SettingsPage.enter_modify_tc_code/ |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `d766b54e` | FlashTools.erase_users_data/Page.p |  | answer=Yes | No, Yes | krux.pages.flash_tools.FlashTools.erase_users_data |
| 6 | `8632d206` | Login.new_key_from_snapshot/Page.p | Use camera's entropy to
create a new | answer=Yes | No, Yes | krux.pages.login.Login.new_key_from_snapshot |
| 6 | `3176bc0c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `843070dc` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `d3372095` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `3230a1a5` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `f7c5a173` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `486ea171` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `3b458a4e` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `500467d5` | boot.reboot |  |  |  |  |
| 6 | `18a36bff` | TinyScanner.scanner |  | any button |  | krux.pages.tiny_seed.TinyScanner.scanner |
| 7 | `a55ad7f9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 7 | `5ac098a4` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 7 | `ceb564b9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 7 | `7bd6f12e` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 7 | `eb26c708` | boot.reboot |  |  |  |  |
| 7 | `5238a003` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 7 | `636dfed9` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | GRBL, Border Padding, Cut Depth, Cut Method, Depth Per Pass, Feed Rate | krux.pages.settings_page.SettingsPage.namespace.handler |
| 7 | `1c1f1668` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 7 | `a25c6ed6` | FlashTools.flash_tools_menu/Menu.r |  | focus=2 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 7 | `6c55c022` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 7 | `9309f8a9` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 7 | `de448094` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 7 | `989a6fe1` | MnemonicXOR.choose_len_mnemonic/Me | ⊚ 73c5da0a | focus=0 window=1..2 | 12 words, < Back | krux.pages.home_pages.mnemonic_xor.MnemonicXOR.choose_len_mnemonic |
| 7 | `1cb809f7` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 7 | `715f084b` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=2 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 7 | `c6348b3f` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 7 | `83310db8` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 7 | `26622d1e` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=4 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 7 | `b2469c26` | MnemonicsView._stackbit_standard |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_standard |
| 7 | `dae272c3` | MnemonicsView._stackbit_vertical_d |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_vertical_default |
| 7 | `e1452ecc` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=0 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 7 | `ef427ff8` | Page.print_prompt/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.print_prompt |
| 7 | `e7c7de17` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 7 | `eff900e8` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 7 | `2a6c8cbe` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 7 | `85d936df` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 7 | `5787bac9` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 8 | `f5483535` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 8 | `1b87f973` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Baudrate, RX Pin, TX Pin, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 8 | `eee84082` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 8 | `810313b1` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 8 | `6f3126d9` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=3 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 8 | `5a0f7ec4` | MnemonicsView._stackbit_vertical_d |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_vertical_default |
| 8 | `15562176` | SettingsPage.number_setting/Page.c | Border Padding | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `4b6cc835` | SettingsPage.number_setting/Page.c | Cut Depth | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `0e24b912` | SettingsPage.number_setting/Page.c | Depth Per Pass | focus=0 keyset=0 typed=7 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `26543df5` | SettingsPage.number_setting/Page.c | Feed Rate | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `c28ea53a` | SettingsPage.number_setting/Page.c | Flute Diameter | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `f4c6d5b2` | SettingsPage.number_setting/Page.c | Line Delay | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `f53ad222` | SettingsPage.number_setting/Page.c | Paper Width | focus=0 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `d7c4580c` | SettingsPage.number_setting/Page.c | Power | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `6e9d6db5` | SettingsPage.number_setting/Page.c | RX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `57ab5ba6` | SettingsPage.number_setting/Page.c | Scale | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `a0091093` | SettingsPage.number_setting/Page.c | TX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 8 | `be584a22` | SettingsPage._category_change_spec |  | any button |  | krux.pages.settings_page.SettingsPage._category_change_special_cases |
| 8 | `4a3efd8c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 8 | `d47c4b4d` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 8 | `9e0c7bfa` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 9 | `4747f7ea` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 9 | `457815be` | SettingsPage._category_change_spec |  | any button |  | krux.pages.settings_page.SettingsPage._category_change_special_cases |
| 9 | `4d7c52ce` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 10 | `1424ef9c` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 10 | `66459144` | boot.reboot |  |  |  |  |

## Edges that are not a transition (15)

| from | input | outcome | error |
|---|---|---|---|
| `6ae33580` |  | drift | the recording differs at step 4 |
| `5a54b8ff` |  | drift | boot: the oracle did not show a first screen (None) |
| `f2e090ab` |  | drift | step 3 mnemonic:abandon abandon abandon abandon abandon abandon abandon abandon abandon ab |
| `d3aa5757` | button:KEY2 | drift | the recording differs at step 4 |
| `86744adf` | click:Yes | ended |  |
| `00427afe` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `6e8820fc` |  | drift | step 3 mnemonic:abandon abandon abandon abandon abandon abandon abandon abandon abandon ab |
| `d766b54e` | click:Yes | ended |  |
| `8632d206` | click:Yes | timeout | no acknowledgement in 60 s |
| `1cb809f7` | click:Hexadecimal | drift | the recording differs at step 4 |
| `9309f8a9` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `5a0f7ec4` |  | drift | the recording differs at step 4 |
| `810313b1` | click:Touchscreen | closed | the oracle closed its console before the ack |
| `457815be` | button:PRESS | ended |  |
| `457815be` | button:KEY1 | ended |  |

## Drift

- `6ae33580`: the recording differs at step 4
- `5a54b8ff`: boot: the oracle did not show a first screen (None)
- `f2e090ab`: step 3 mnemonic:abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about: refused mnemonic: the upstream is not where a mnemonic is entered
- `d3aa5757`: the recording differs at step 4
- `6e8820fc`: step 3 mnemonic:abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about: refused mnemonic: the upstream is not where a mnemonic is entered
- `1cb809f7`: the recording differs at step 4
- `5a0f7ec4`: the recording differs at step 4
