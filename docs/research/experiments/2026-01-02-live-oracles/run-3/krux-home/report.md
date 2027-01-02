# Exploration of python

Command: `PYTHONPATH=/home/runner/work/work/upstreams/krux/vendor/embit/src /home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux`

- states: **891** (depth reached 6, unexpanded 400, terminal 0)
- screens (a state symbol and its title, once): **140**
- edges tried: **3975** in 4867 boots, 675.7 s
- by outcome: ok 3973, ended 1, timeout 1
- two recordings: 891 states verified, 0 drift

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
| 1 | `1e43dd72` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=0 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 1 | `aad4dfd0` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=24 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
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
| 2 | `4c01f7c4` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/84 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 2 | `8f52bf95` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/84 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 2 | `724b027b` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=1 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 2 | `75bdec15` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=11 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 2 | `ec1c024e` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `65488d6e` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `c60269ff` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `a204248e` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `df87c67a` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `9d64f35a` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `9017ed69` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `faca3ac0` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `0be315e1` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `716ee792` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `f8bc78b0` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `e1b44bb0` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `70c4edbf` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `4ff8eb63` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `a94a297e` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `47b853f4` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `79544bbb` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `74724afc` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `976f0520` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `73fe3a67` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `4399aa4d` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `2a68e972` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `9144868e` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 2 | `85bf3126` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `d583850b` | LoadEncryptedMnemonic.load_from_st |  | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 3 | `dad1bb78` | WalletSettings._coin_type/Menu.run |  | focus=0 window=1..3 | Mainnet, Testnet, < Back | krux.pages.wallet_settings.WalletSettings._coin_type |
| 3 | `bc68fb3c` | WalletSettings._policy_type/Menu.r |  | focus=0 window=1..4 | Single-sig, Multisig, Miniscript (Experimental), < Back | krux.pages.wallet_settings.WalletSettings._policy_type |
| 3 | `171e870c` | WalletSettings._script_type/Menu.r |  | focus=0 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 3 | `5fc1d901` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `a7387879` | MnemonicLoader.load_other_formats/ |  | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 3 | `f37806a2` | PassphraseEditor.load_passphrase_m |  | focus=1 window=1..3 | Type BIP39 Passphrase, Scan BIP39 Passphrase, < Back | krux.pages.wallet_settings.PassphraseEditor.load_passphrase_menu |
| 3 | `8eaa42c7` | MnemonicLoader.load_key/Menu.run_l |  | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `5814fac1` | PassphraseEditor.load_passphrase_m |  | focus=2 window=1..3 | Type BIP39 Passphrase, Scan BIP39 Passphrase, < Back | krux.pages.wallet_settings.PassphraseEditor.load_passphrase_menu |
| 3 | `2d857e6d` | MnemonicLoader.load_key/Menu.run_l |  | focus=4 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `0fa5efe8` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 3 | `68f1c9f1` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 3 | `701a2a1e` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 3 | `e877b1fa` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 3 | `94e90102` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=0 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 3 | `c98722a5` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=0 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 3 | `baa001ea` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 3 | `75bc0cb9` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 3 | `9b6b9a2a` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=5 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 3 | `86a69516` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/84 | focus=2 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 3 | `a03c8fad` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=25 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 3 | `e5c96860` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=10 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 3 | `c4a521a9` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=2 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 3 | `911b0148` | Utils.capture_index_from_keypad/Pa | Account Index | focus=0 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 3 | `8f7b1c5f` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 3 | `7124cb21` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `b18a7a49` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `7fc10802` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `4336dff3` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `b192e9b9` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `05fef9ba` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `32810d34` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `0dc5fd53` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `32cff14b` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `89339f20` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `407cb7f8` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `ff707e03` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `6c0b6939` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `771cd286` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `7b18831a` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `a6077dab` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `681d094e` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `c1679166` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `c0c20904` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `b6e96068` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `55a411c9` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `2e3b2054` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `7efc3551` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `0a5907f5` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `76e18149` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `5c7ec149` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `c908fdd2` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `f2d97675` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `49706706` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `4c326dfb` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `4ca7760a` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `6f1465fa` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `58815e33` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `da9a4bf1` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `87fbcd4e` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 3 | `c3c03db0` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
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
| 4 | `a2ed6fa1` | WalletSettings._coin_type/Menu.run |  | focus=1 window=1..3 | Mainnet, Testnet, < Back | krux.pages.wallet_settings.WalletSettings._coin_type |
| 4 | `c0df2246` | WalletSettings._policy_type/Menu.r |  | focus=1 window=1..4 | Single-sig, Multisig, Miniscript (Experimental), < Back | krux.pages.wallet_settings.WalletSettings._policy_type |
| 4 | `45d1c980` | WalletSettings._script_type/Menu.r |  | focus=1 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 4 | `cc7761ec` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 4 | `0257b9b9` | MnemonicLoader.load_other_formats/ |  | focus=1 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 4 | `f575134f` | WalletSettings._coin_type/Menu.run |  | focus=2 window=1..3 | Mainnet, Testnet, < Back | krux.pages.wallet_settings.WalletSettings._coin_type |
| 4 | `454d6d56` | MnemonicLoader.load_key/Menu.run_l |  | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `318ba0f7` | WalletSettings._policy_type/Menu.r |  | focus=3 window=1..4 | Single-sig, Multisig, Miniscript (Experimental), < Back | krux.pages.wallet_settings.WalletSettings._policy_type |
| 4 | `f2c0382e` | MnemonicLoader.load_key/Menu.run_l |  | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `2d0cac85` | WalletSettings._script_type/Menu.r |  | focus=4 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 4 | `70c6bd7d` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 4 | `5b479931` | MnemonicLoader.load_other_formats/ |  | focus=6 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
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
| 4 | `c77e825e` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=2 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `49112979` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=3 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 4 | `2644c89d` | Login._load_key_from_words/Menu.ru | ⊚ 244c267a
Testnet
Single-sig
↳ m/84 | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 4 | `6e5ff6fb` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 4 | `e3a96930` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=0 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 4 | `6ae33580` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=0 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 4 | `9567087e` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=0 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 4 | `957d3205` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=0 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 4 | `251a2ede` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 4 | `463e42fc` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=1 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 4 | `ad87cb62` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=1 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 4 | `afea6f7c` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=1 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 4 | `860ce1af` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 4 | `e7f58fb1` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 4 | `43bae241` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `6e420436` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=3 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 4 | `2b98cd9a` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=3 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 4 | `9e8af2f8` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `7d3a8fe0` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=4 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 4 | `7b3ba24b` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=4 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `b8afe539` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=5 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 4 | `8216f532` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
tpubDC8msFG | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `0cd7c1e8` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
vpub5Y6cjg7 | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `489cde94` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=0 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 4 | `61c9b1dd` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=24 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 4 | `910f0d68` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=3 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 4 | `06b4bb6a` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=9 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 4 | `4bc26bee` | Utils.capture_index_from_keypad/Pa | Account Index | focus=1 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 4 | `88ab405a` | Utils.capture_index_from_keypad/Pa | Account Index | focus=14 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 4 | `d8325af9` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=1 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 4 | `0625476e` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 4 | `2e1a267b` | PassphraseEditor._load_passphrase/ | Passphrase | focus=29 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 4 | `5188ec74` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `1d98f64c` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ca5a0761` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `72ca31ac` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `b9f55c33` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `2a670d59` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `198d6702` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `68a77b0b` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `5c51dacb` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `256b060d` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `4fa2c152` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `18d2d49e` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `91700fe7` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `3270406d` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `b89d839b` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `1776bc7a` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `b70e815b` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ad784dcf` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `74f3079d` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `579074cd` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `d61cfcb5` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ae2cdce4` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `1deb0da2` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `7849cbb9` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `6c595fc6` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `41f74399` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `958757ee` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `b54c3eee` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `1680d360` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `3e68cc53` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `7a2af1cb` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `294ce393` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `7a873394` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ae31baa0` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `a4f6192a` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `cb3b325f` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `5991d87c` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `9daeff89` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `98c00d39` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `8704e469` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `a35ddae7` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `b6856d5e` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `27671ec7` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `73e3cb79` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `a4dfe7ec` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `e0e272d6` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `d9fcc01f` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `e5aadaaa` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `abf65c78` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `47c19e3e` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `d419f017` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `8e444a5c` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ab00bfad` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `ca06cf15` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `154df7c2` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `cc5541b2` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `70929806` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `679366a4` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `23b1c1e3` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `6de29d02` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `696123f1` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `019b5c72` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `48a7f375` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `68cee9e0` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `6a1ac1b3` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `982d7a31` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `70ab86c0` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `9b8f5267` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `667ebbe2` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `bcea05f4` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `8f0ff35a` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 4 | `0d92eaf3` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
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
| 5 | `11ffa095` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `8b29ecfb` | WalletSettings._miniscript_type/Me |  | focus=1 window=1..3 | Native Segwit - P2WSH, Taproot - P2TR, < Back | krux.pages.wallet_settings.WalletSettings._miniscript_type |
| 5 | `ae02b75c` | MnemonicLoader.load_key_from_1248/ |  | focus=1 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 5 | `4e1269f4` | MnemonicLoader.pre_load_key_from_d |  | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 5 | `6187d1aa` | WalletSettings._script_type_multis |  | focus=1 window=1..4 | Legacy - 45, Nested Segwit - 48, Native Segwit - 48, < Back | krux.pages.wallet_settings.WalletSettings._script_type_multisig |
| 5 | `caa75198` | Login.new_key/Menu.run_loop |  | focus=1 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 5 | `f4bfaf85` | Page.run/Menu.run_loop |  | focus=1 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 5 | `c56bbc20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `c13113a5` | Page.choose_len_mnemonic/Menu.run_ |  | focus=2 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `50f422f9` | WalletSettings._miniscript_type/Me |  | focus=2 window=1..3 | Native Segwit - P2WSH, Taproot - P2TR, < Back | krux.pages.wallet_settings.WalletSettings._miniscript_type |
| 5 | `fbcd5615` | MnemonicLoader.load_key_from_1248/ |  | focus=2 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 5 | `82193e86` | WalletSettings._policy_type/Menu.r |  | focus=2 window=1..4 | Single-sig, Multisig, Miniscript (Experimental), < Back | krux.pages.wallet_settings.WalletSettings._policy_type |
| 5 | `e085f90a` | WalletSettings._script_type/Menu.r |  | focus=2 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 5 | `f0b48f98` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 5 | `b2f2a4ce` | MnemonicLoader.load_other_formats/ |  | focus=2 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `8dda8669` | MnemonicLoader.pre_load_key_from_d |  | focus=3 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 5 | `a3d68b98` | WalletSettings._script_type_multis |  | focus=3 window=1..4 | Legacy - 45, Nested Segwit - 48, Native Segwit - 48, < Back | krux.pages.wallet_settings.WalletSettings._script_type_multisig |
| 5 | `cbd5bcbc` | WalletSettings._script_type/Menu.r |  | focus=3 window=1..5 | Legacy - 44, Nested Segwit - 49, Native Segwit - 84, Taproot - 86 (Exp | krux.pages.wallet_settings.WalletSettings._script_type |
| 5 | `11ba8b2e` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 5 | `e6d1797a` | Login.new_key/Menu.run_loop |  | focus=4 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 5 | `72164103` | MnemonicLoader.load_other_formats/ |  | focus=4 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `30faebf1` | Page.run/Menu.run_loop |  | focus=5 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 5 | `8e0483e5` | MnemonicLoader.load_other_formats/ |  | focus=5 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `25f214a6` | SettingsPage.namespace.handler/Men |  | focus=8 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `52a87ead` | WalletSettings.customize_wallet/Me | Mainnet
Single-sig
P2WPKH
↳ m/84h/0h | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `c666c9e3` | WalletSettings.customize_wallet/Me | Mainnet
Single-sig
P2WPKH
↳ m/84h/0h | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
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
| 5 | `13c7b02a` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2PKH
↳ m/44h/1h/ | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `e44c8400` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2PKH
↳ m/44h/1h/ | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `7bf4a9ba` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2SH-P2WPKH
↳ m/4 | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `065c8e28` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2SH-P2WPKH
↳ m/4 | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `ea0ea74d` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2TR
↳ m/86h/1h/0 | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `5f6f98cd` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2TR
↳ m/86h/1h/0 | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `d27ec7df` | Page.run/Menu.run_loop | ⊚ 244c267a | focus=0 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 5 | `cf56cc4e` | Login._load_key_from_words/Menu.ru | ⊚ 244c267a
Testnet
Single-sig
↳ m/84 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `445723c7` | Login._load_key_from_words/Menu.ru | ⊚ 244c267a
Testnet
Single-sig
↳ m/84 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 5 | `5a54b8ff` | EncryptionKey.encryption_key/Menu. | ⊚ 73c5da0a | focus=0 window=1..2 | Type Key, Scan Key QR Code | krux.pages.encryption_ui.EncryptionKey.encryption_key |
| 5 | `b25eef68` | Bip85.export/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | BIP39 Mnemonic, Base64 Password, < Back | krux.pages.home_pages.bip85.Bip85.export |
| 5 | `fbb83874` | MnemonicsView.stackbit/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.stackbit |
| 5 | `5afeeea4` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 5 | `063b9ae4` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 5 | `1d72e91e` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 5 | `c3d4bf67` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=1 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 5 | `22e41bbb` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=1 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 5 | `8d588275` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=1 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 5 | `b4b7cef6` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=1 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 5 | `002752f9` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 5 | `1723b0b4` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=2 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 5 | `4ca65c39` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=2 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 5 | `9811d9d1` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=2 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 5 | `6569a613` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=2 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 5 | `26495f96` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `f09edddf` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=3 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 5 | `fab763ed` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=3 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 5 | `05e0b32d` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `02c2cab6` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=4 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 5 | `26622d1e` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=4 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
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
| 5 | `9242f7ad` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
tpubDC8msFG | focus=1 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 5 | `50ca946e` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
vpub5Y6cjg7 | focus=1 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 5 | `bcc1d919` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=1 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 5 | `c47608cb` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=23 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 5 | `e8d08df4` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=4 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 5 | `97c77eb2` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=8 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 5 | `21586985` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 5 | `3b57f9a2` | Utils.capture_index_from_keypad/Pa | Account Index | focus=1 keyset=0 typed=2 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 5 | `7752f44b` | Utils.capture_index_from_keypad/Pa | Account Index | focus=13 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 5 | `f7091a64` | Utils.capture_index_from_keypad/Pa | Account Index | focus=2 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 5 | `5a52eb29` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=1 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `c38d033f` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=2 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `bc9cf12f` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=0 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `da154cca` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=1 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `8baf2a51` | PassphraseEditor._load_passphrase/ | Passphrase | focus=2 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `e6f37948` | PassphraseEditor._load_passphrase/ | Passphrase | focus=28 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `43d7ac47` | PassphraseEditor._load_passphrase/ | Passphrase | focus=29 keyset=1 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 5 | `a068ac60` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `50741061` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `6ff27ac7` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `93c5fdb1` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `955a5915` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `790652bb` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `49219d08` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `9de98c80` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `2a525401` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `32240560` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `d2dc0eb6` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `445a7ae6` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f85a751a` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `621a8dc8` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f774eedc` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `0c436a6e` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `0c27ddb9` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `e6c0a12e` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3cc1fcb0` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `94e0cde4` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `de8a7d39` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `b1c536b4` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `15a9dd0f` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `fefae4bd` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ee7573f9` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `a004b6ea` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `6e61554b` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `143e6a50` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `0b9951a7` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `c1b4bc65` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `67d74869` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3193c8b7` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ed41d4cd` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `dc81e6b0` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `cdb1f1bd` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `e631b710` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f30fca72` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `da37c267` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `735e6022` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `b127a57e` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `c10ffdea` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `fd986d72` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `27f36ab1` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `269144b3` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `b6c24e45` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `8592cdf3` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f7f3662e` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `30e088c5` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `6ea22919` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `51c383de` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `41099236` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `94b4e907` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `6f9e686c` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3c1592d9` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `33a02760` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3df30c2a` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `af04bc91` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `b5a7dde2` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `87fb35c4` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `833e938b` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `13d4dc0d` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3d49a72f` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `460a4d7e` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `e18881cd` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `a4f9a2ca` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `bc1f1e78` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `e8b569cd` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f603a41f` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `db846625` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f68bd271` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `c0193ef4` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `420f25f2` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `2d921b77` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `2f042c43` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ecef3b27` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `7e5e1a2e` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ab5de14f` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `238610bc` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `66762af8` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `445171bf` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `2c73b6b1` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ff72f3de` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `06335fe6` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `74cc9015` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `510e11dd` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `951420ad` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `fcfcb96c` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `71f302db` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `2cac7fb5` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `fa5d9b5e` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `f85be89e` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `874fe4e9` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `d057f5b5` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `70456dd5` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `81767de9` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `305925b6` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `cc396ced` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ba1ce5b1` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `5c745f02` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3b1d6990` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `de926580` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `25da9795` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `155e00bb` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `bf7b56bc` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `7070d376` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `75d52b34` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `a91a9fa6` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `9d14b995` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `ef2cc4c4` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `3ddc2354` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `b7f3ebd9` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `c201fb39` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `c197c804` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `9c4090c8` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `847b78c8` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `268e7e6d` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `4fe835b2` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `83f9b84c` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `63ccf166` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `803788ae` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 5 | `25ae357c` | MnemonicsView.display_standard_qr/ | Plaintext QR | any button: back; PAGE: br |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_standard_qr |
| 5 | `dc4bd58a` | Login.about/Page.display_qr_codes | selfcustody.github.io/krux
Hardware: | any button: back; PAGE: br |  | krux.pages.login.Login.about |
| 5 | `20fab7c7` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `c4e7df10` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `13fa7229` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `fc30742f` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `8c98836a` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `cd22f194` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `88b61b89` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `c415a8d7` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `e059b05f` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `9bbe860c` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `efd6af83` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `a4b21cb4` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 5 | `9a8f4fac` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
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
| 5 | `1c4a7687` | PassphraseEditor.load_passphrase_m | ⊚ 73c5da0a
Passphrase (0): | answer=Yes | No, Yes | krux.pages.wallet_settings.PassphraseEditor.load_passphrase_menu |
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
| 6 | `eeec5429` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `a9bf5117` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `db3d29cb` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 6 | `b7956b53` | FlashTools.flash_tools_menu/Menu.r |  | focus=1 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 6 | `b3fafc5d` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `fac5d6e3` | Page.run/Menu.run_loop |  | focus=1 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 6 | `1c1f1668` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `810313b1` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 6 | `2379c2bb` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `2abf4cbb` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `9fba0386` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `ed6c3434` | MnemonicLoader.pre_load_key_from_d |  | focus=2 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 6 | `a06f0753` | WalletSettings._script_type_multis |  | focus=2 window=1..4 | Legacy - 45, Nested Segwit - 48, Native Segwit - 48, < Back | krux.pages.wallet_settings.WalletSettings._script_type_multisig |
| 6 | `6eaeecb3` | Page.run/Menu.run_loop |  | focus=2 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 6 | `1cd79358` | Login.new_key/Menu.run_loop |  | focus=2 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 6 | `2172c69c` | Page.run/Menu.run_loop |  | focus=2 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `fd0c3d7a` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `c7c30196` | Page.choose_len_mnemonic/Menu.run_ |  | focus=3 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 6 | `f858299d` | FlashTools.flash_tools_menu/Menu.r |  | focus=3 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 6 | `c3599a88` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `dcdd3251` | Page.run/Menu.run_loop |  | focus=3 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 6 | `3d5d3319` | Login.new_key/Menu.run_loop |  | focus=3 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 6 | `2997ae78` | Page.run/Menu.run_loop |  | focus=3 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `c2b225a2` | MnemonicLoader.load_other_formats/ |  | focus=3 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `7b0d6bae` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `eb2e75e9` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 6 | `b9331746` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `c8007c2b` | Page.run/Menu.run_loop |  | focus=4 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 6 | `d17be672` | SettingsPage.namespace.handler/Men |  | focus=5 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `c3bbf3d7` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `8ddd8a4a` | SettingsPage.namespace.handler/Men |  | focus=7 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `bb2bc766` | WalletSettings.customize_wallet/Me | Mainnet
Single-sig
P2WPKH
↳ m/84h/0h | focus=2 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `ceb92046` | WalletSettings.customize_wallet/Me | Mainnet
Single-sig
P2WPKH
↳ m/84h/0h | focus=3 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `adb3a48e` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `0a803496` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2TR
↳ m/48h/1h/0 | focus=1 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `b9aef037` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2TR
↳ m/48h/1h/0 | focus=4 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `7c8a8246` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2WSH
↳ m/48h/1h/ | focus=1 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `20d29436` | WalletSettings.customize_wallet/Me | Testnet
Miniscript
P2WSH
↳ m/48h/1h/ | focus=4 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `31db4740` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH-P2WSH
↳ m/48h/ | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `57478823` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH-P2WSH
↳ m/48h/ | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `0ec6d6d3` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH
↳ m/45h | focus=1 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `4f00f713` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2SH
↳ m/45h | focus=4 window=1..5 | Network, Policy Type, Script Type, Derivation Path, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `8bb84130` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2WSH
↳ m/48h/1h/0h | focus=1 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `786a65f7` | WalletSettings.customize_wallet/Me | Testnet
Multisig
P2WSH
↳ m/48h/1h/0h | focus=4 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `8b6f2af8` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2PKH
↳ m/44h/1h/ | focus=2 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `fee64b7f` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2PKH
↳ m/44h/1h/ | focus=3 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `79762011` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2SH-P2WPKH
↳ m/4 | focus=2 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `e6042413` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2SH-P2WPKH
↳ m/4 | focus=3 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `710cc76e` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2TR
↳ m/86h/1h/0 | focus=2 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `abe0cebb` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2TR
↳ m/86h/1h/0 | focus=3 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 6 | `3a55dcfa` | Home.sign/Menu.run_loop | ⊚ 244c267a | focus=0 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 6 | `b5b40525` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 244c267a | focus=0 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 6 | `1a595f9f` | Addresses.addresses_menu/Menu.run_ | ⊚ 244c267a | focus=0 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 6 | `0158d432` | PubkeyView.public_key/Menu.run_loo | ⊚ 244c267a | focus=0 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 6 | `06383e43` | Home.wallet/Menu.run_loop | ⊚ 244c267a | focus=0 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 6 | `7b74c7b7` | Page.run/Menu.run_loop | ⊚ 244c267a | focus=1 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 6 | `5f1aff80` | Page.run/Menu.run_loop | ⊚ 244c267a | focus=5 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 6 | `eb10e823` | Login._load_key_from_words/Menu.ru | ⊚ 244c267a
Testnet
Single-sig
↳ m/84 | focus=2 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `b84b90f5` | LoadEncryptedMnemonic.load_from_st | ⊚ 73c5da0a | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 6 | `e5edc39c` | Page.choose_len_mnemonic/Menu.run_ | ⊚ 73c5da0a | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 6 | `d9afa821` | MnemonicLoader.load_other_formats/ | ⊚ 73c5da0a | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `ceb54ca6` | EncryptionKey.encryption_key/Menu. | ⊚ 73c5da0a | focus=1 window=1..2 | Type Key, Scan Key QR Code | krux.pages.encryption_ui.EncryptionKey.encryption_key |
| 6 | `8558f81b` | Bip85.export/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..3 | BIP39 Mnemonic, Base64 Password, < Back | krux.pages.home_pages.bip85.Bip85.export |
| 6 | `b00532ea` | MnemonicsView.stackbit/Menu.run_lo | ⊚ 73c5da0a | focus=1 window=1..3 | Standard, Vertical, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.stackbit |
| 6 | `1cb809f7` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 6 | `c9f866e3` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 6 | `a4c18e9d` | Bip85.export/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..3 | BIP39 Mnemonic, Base64 Password, < Back | krux.pages.home_pages.bip85.Bip85.export |
| 6 | `fa572c6c` | MnemonicsView.stackbit/Menu.run_lo | ⊚ 73c5da0a | focus=2 window=1..3 | Standard, Vertical, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.stackbit |
| 6 | `097e63fb` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=2 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 6 | `a5228f3b` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=2 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 6 | `df63ba35` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=2 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 6 | `6f3126d9` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=3 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 6 | `7c97cfaf` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=3 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 6 | `5e9aa3c2` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=3 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 6 | `f70e778a` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=4 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 6 | `adcb64bc` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Mainnet
Single-sig
↳ m/84 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `db4e9ec5` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Mainnet
Single-sig
↳ m/84 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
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
| 6 | `33044e45` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Multisig
↳ m/48h/ | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `a277347d` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/44 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `71865422` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/44 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `1f54659e` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/49 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `20c72c58` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/49 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `a39e2ae0` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/86 | focus=1 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `37b4d22d` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
Single-sig
↳ m/86 | focus=3 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `60891bf1` | Login._load_key_from_words/Menu.ru | ⊚ 73c5da0a
Testnet
TR Miniscript
↳ m | focus=0 window=1..4 | Load Wallet, Passphrase, Customize, < Back | krux.pages.login.Login._load_key_from_words |
| 6 | `bede0c54` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=0 checksum=False |  1. beef,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. aban | krux.pages.login.Login._load_key_from_words |
| 6 | `c2364479` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=1 checksum=False |  1. abandon,  2. beef,  3. abandon,  4. abandon,  5. abandon,  6. aban | krux.pages.login.Login._load_key_from_words |
| 6 | `f3a3dbd0` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=10 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `27b09473` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=11 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `bf4ad356` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=2 checksum=False |  1. abandon,  2. abandon,  3. beef,  4. abandon,  5. abandon,  6. aban | krux.pages.login.Login._load_key_from_words |
| 6 | `c57153b6` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=3 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. beef,  5. abandon,  6. aban | krux.pages.login.Login._load_key_from_words |
| 6 | `903c0811` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=4 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. beef,  6. aban | krux.pages.login.Login._load_key_from_words |
| 6 | `73462194` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=5 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. b | krux.pages.login.Login._load_key_from_words |
| 6 | `2167868d` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=6 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `3134758b` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=7 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `a9902e8b` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=8 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `d95679de` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic | focus=9 checksum=False |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `5d2d8181` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=2 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 6 | `49648d7d` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 244c267a
⊚ 244c267a | focus=22 checksum=True |  1. zoo,  2. zoo,  3. zoo,  4. zoo,  5. zoo,  6. zoo | krux.pages.login.Login._load_key_from_words |
| 6 | `af0397ee` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=5 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `c9fec466` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=6 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `d0b403e7` | Login._load_key_from_words/Mnemoni | BIP39 Mnemonic
⊚ 73c5da0a
⊚ 73c5da0a | focus=7 checksum=True |  1. abandon,  2. abandon,  3. abandon,  4. abandon,  5. abandon,  6. a | krux.pages.login.Login._load_key_from_words |
| 6 | `3e7af6d2` | MnemonicsView._stackbit_standard |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_standard |
| 6 | `ee0096f1` | MnemonicsView._stackbit_vertical_d |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView._stackbit_vertical_default |
| 6 | `6d944be9` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `38fc6a98` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `e6aae4a7` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 6 | `edd94bdd` | Utils.capture_index_from_keypad/Pa | Account Index | focus=0 keyset=0 typed=2 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `f55984d9` | Utils.capture_index_from_keypad/Pa | Account Index | focus=1 keyset=0 typed=3 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `a5e83d23` | Utils.capture_index_from_keypad/Pa | Account Index | focus=12 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `074cf0ab` | Utils.capture_index_from_keypad/Pa | Account Index | focus=2 keyset=0 typed=2 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `56bcef6d` | Utils.capture_index_from_keypad/Pa | Account Index | focus=3 keyset=0 typed=1 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `acc40111` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `366cb0cd` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `2e0cd3fb` | WalletSettings._derivation_path/Pa | Derivation Path | focus=0 keyset=0 typed=14 |  | krux.pages.wallet_settings.WalletSettings._derivation_path |
| 6 | `5c791832` | WalletSettings._derivation_path/Pa | Derivation Path | focus=0 keyset=0 typed=5 |  | krux.pages.wallet_settings.WalletSettings._derivation_path |
| 6 | `4290a82a` | Utils.capture_index_from_keypad/Pa | Index | focus=0 keyset=0 typed=0 |  | krux.pages.utils.Utils.capture_index_from_keypad |
| 6 | `db7408c7` | EncryptionKey.load_key/Page.captur | Key | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.EncryptionKey.load_key |
| 6 | `067c8897` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `229681d2` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=0 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `7b84da5d` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=1 typed=2 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `588ba1b2` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=2 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `83967684` | PassphraseEditor._load_passphrase/ | Passphrase | focus=0 keyset=3 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `78c32bc4` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=0 typed=2 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `c6265315` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=1 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `081222ab` | PassphraseEditor._load_passphrase/ | Passphrase | focus=1 keyset=2 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `3931856e` | PassphraseEditor._load_passphrase/ | Passphrase | focus=2 keyset=0 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `1c7e2426` | PassphraseEditor._load_passphrase/ | Passphrase | focus=2 keyset=1 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `8e1af783` | PassphraseEditor._load_passphrase/ | Passphrase | focus=27 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `259b2afe` | PassphraseEditor._load_passphrase/ | Passphrase | focus=28 keyset=1 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `7dcd1855` | PassphraseEditor._load_passphrase/ | Passphrase | focus=29 keyset=1 typed=1 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `e981bea9` | PassphraseEditor._load_passphrase/ | Passphrase | focus=29 keyset=2 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `cc4233d4` | PassphraseEditor._load_passphrase/ | Passphrase | focus=3 keyset=0 typed=0 |  | krux.pages.wallet_settings.PassphraseEditor._load_passphrase |
| 6 | `eea1b57a` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `77786284` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `0cb49e96` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `76cef9dc` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0f4f6aa5` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `84f2239d` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `740094ee` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `34065ba6` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0b3ab4ca` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `31a79328` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5095ebf4` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8fc4a804` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `427ff0ac` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `71b6a907` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f82aaf7e` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `45b1c51e` | MnemonicEditor.edit_word/Page.capt | Word 1 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f536db58` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8cd5ed28` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c5d934f3` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b325555c` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4feb72ca` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `872e39c2` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `448134db` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `407e8d42` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c9ab8194` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `2701916e` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `12cea00a` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `7f53943c` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8429b441` | MnemonicEditor.edit_word/Page.capt | Word 10 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `2871fde4` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `aea11fa9` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `92ed0450` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `19fa32f1` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `525abb70` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8aeb2169` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0ee47ea0` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5d667682` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4bb46782` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `873af5a5` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `64f9f574` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `bbd236d6` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `88674e03` | MnemonicEditor.edit_word/Page.capt | Word 11 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4d171639` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b250bff9` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9efb1a3c` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4ce5f468` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f01d29c7` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `83dc1212` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `df3abaf3` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `1089bc8f` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `cd4a09cd` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `65b5b971` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `ff999078` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4634c7ad` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `789bd200` | MnemonicEditor.edit_word/Page.capt | Word 12 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `e1a97b36` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `05328754` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `db36c0aa` | MnemonicEditor.edit_word/Page.capt | Word 13 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `2d150831` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `bfe9d0a0` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `20e67b42` | MnemonicEditor.edit_word/Page.capt | Word 14 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `740673dc` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `fd8996bc` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `60ae603d` | MnemonicEditor.edit_word/Page.capt | Word 15 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `3356f778` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4cb42511` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b83bee82` | MnemonicEditor.edit_word/Page.capt | Word 16 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `06014130` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b46a6738` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f3bedca9` | MnemonicEditor.edit_word/Page.capt | Word 17 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `3b1c668a` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `af1d4650` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `65dcda29` | MnemonicEditor.edit_word/Page.capt | Word 18 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `090760f2` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `dbbb62c3` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `35c383d2` | MnemonicEditor.edit_word/Page.capt | Word 19 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `1c11a721` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f9e6f97c` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5813e4d4` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `07167a33` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `974631c8` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c0b5a0c5` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6a62b36c` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `03bd3325` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `619e1ffe` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `13c05cbb` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b2d8ad1d` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d5ae8c97` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `fe408ac0` | MnemonicEditor.edit_word/Page.capt | Word 2 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c8db757d` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5ba903bc` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `42f67b30` | MnemonicEditor.edit_word/Page.capt | Word 20 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6dcf0a8e` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5dcfec0f` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `aa68fc8b` | MnemonicEditor.edit_word/Page.capt | Word 21 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `05bf1140` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `384988ca` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `ba7cd793` | MnemonicEditor.edit_word/Page.capt | Word 22 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0586dbd6` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c638156a` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `a8ef111b` | MnemonicEditor.edit_word/Page.capt | Word 23 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `ef7d9f29` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d6934176` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4c2b848a` | MnemonicEditor.edit_word/Page.capt | Word 24 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4b96edaf` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8bcb2c62` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `7df20d6d` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f9448ee6` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d7944d7b` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0b072e43` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f7ed3793` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9ac16f3e` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b54c0f1d` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6a1fe95e` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `21dcca4b` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `3885c471` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c3e7529d` | MnemonicEditor.edit_word/Page.capt | Word 3 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8bc20b3a` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5d028923` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `2382288f` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b89863b7` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `143c8e5a` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4810ed71` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b1840874` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `763b156a` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `7bf49715` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `bed34c24` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8166bd55` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `572dab00` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `98d685c7` | MnemonicEditor.edit_word/Page.capt | Word 4 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `c7947b86` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `804bda9c` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `cf2724da` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d55b8348` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f5b72236` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8f9b03f7` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5ef92ca1` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `1a37ce07` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `f5b9da19` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `ad67d88f` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9d44582b` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `149b9b30` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `820c9882` | MnemonicEditor.edit_word/Page.capt | Word 5 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `a66e1b32` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6ddd104e` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `1b0fab24` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `bd1e15ae` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `77970d3e` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `16b76840` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5e8a53fb` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6d7e1a64` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `42e44ec1` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `33eef1d7` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `09cbaada` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5e2f1067` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `da80c28b` | MnemonicEditor.edit_word/Page.capt | Word 6 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `92526640` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9c67a121` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `bf3f71be` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `71bf1a25` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b783b0b4` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b90e59ec` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `df579c36` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `08a12095` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `fe436072` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d317ce3e` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `24401250` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `e112fd82` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `40f674e3` | MnemonicEditor.edit_word/Page.capt | Word 7 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `882feea7` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `356a91ac` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `e63eb645` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `1a75565d` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6f3543e0` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `2f5785e9` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `75998e1f` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `4360d389` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `835e9249` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `07ad2cf5` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `8f043db7` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `fb21d425` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `6fd5332c` | MnemonicEditor.edit_word/Page.capt | Word 8 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9e0e7d97` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=0 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `e27bfc10` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=13 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `0a495aa7` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=14 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `b7ed88db` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=14 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `476ec0b2` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=14 keyset=0 typed=3 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `97f5d70e` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=24 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `7f627ffd` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=27 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `5407c932` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=28 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d7e2f821` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=29 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `22a0caf5` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=3 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `d0f93d5a` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=5 keyset=0 typed=0 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `7e27c743` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=5 keyset=0 typed=1 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `9a261989` | MnemonicEditor.edit_word/Page.capt | Word 9 | focus=6 keyset=0 typed=2 |  | krux.pages.mnemonic_editor.MnemonicEditor.edit_word |
| 6 | `40d62774` | DeviceTests.print_test/Page.displa | Krux Printer Test QR | any button: back; PAGE: br |  | krux.pages.device_tests.DeviceTests.print_test |
| 6 | `d7638aca` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `abc75c61` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `ee6d3d8f` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `7a350d4b` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `f62e3c42` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `ab3ce1fa` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `4834bd4a` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `5941cbc2` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `287771f8` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `645bd4c4` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `19ed4fb2` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `38cbc711` | Login._load_key_from_words/Page.pr |  | answer=No | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `0ca3398d` | WalletDescriptor.wallet/Page.promp |  | answer=No | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 6 | `f40fb405` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `03ea42b9` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `7808c5e8` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `425b4560` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `0a2271df` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `8d97740a` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `9f2c4837` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `789f90bd` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `a2a27f13` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `a0b258d6` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `7c2272da` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `27248b57` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `1ff5a6c0` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `47956072` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `c45b8028` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `fd957c76` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `6c023e97` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `fcd85097` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `c63d499f` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `74a77953` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `a5a1f06e` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `a6694909` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `e8bf0b1a` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `32d708a2` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `732837fe` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `81c6d64c` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `336b429b` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `98bff2bb` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `3e8ab758` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `1b1c6c2f` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `96446f68` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `73cc8171` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `a7fb6b46` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `bd5d87d1` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `7a4c9412` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `18752f6c` | Login._load_key_from_words/Page.pr |  | answer=Yes | No, Yes | krux.pages.login.Login._load_key_from_words |
| 6 | `b68b2272` | SettingsPage.enter_modify_tc_code/ |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `d766b54e` | FlashTools.erase_users_data/Page.p |  | answer=Yes | No, Yes | krux.pages.flash_tools.FlashTools.erase_users_data |
| 6 | `8632d206` | Login.new_key_from_snapshot/Page.p | Use camera's entropy to
create a new | answer=Yes | No, Yes | krux.pages.login.Login.new_key_from_snapshot |
| 6 | `249433d3` | MnemonicXOR._load_key_from_words/P | XOR With: 
⊚ 244c267a
⊚ 244c267a
 1. | answer=Yes | No, Yes | krux.pages.home_pages.mnemonic_xor.MnemonicXOR._load_key_from_words |
| 6 | `f4628efb` | MnemonicXOR._load_key_from_words/P | XOR With: 
⊚ 73c5da0a
⊚ 73c5da0a
 1. | answer=Yes | No, Yes | krux.pages.home_pages.mnemonic_xor.MnemonicXOR._load_key_from_words |
| 6 | `48420395` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 6 | `3176bc0c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `843070dc` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `d3372095` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `3230a1a5` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `f7c5a173` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `486ea171` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `3b458a4e` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `500467d5` | boot.reboot |  |  |  |  |
| 6 | `18a36bff` | TinyScanner.scanner |  | any button |  | krux.pages.tiny_seed.TinyScanner.scanner |

## Edges that are not a transition (2)

| from | input | outcome | error |
|---|---|---|---|
| `86744adf` | click:Yes | ended |  |
| `00427afe` | click:Touchscreen | timeout | no acknowledgement in 60 s |

## Hypothesis edges (18)

Frames: `` — sha256 `800974cabd0245f8` (frames.json beside this report).

| frame | tried | ok | refused | other | what the oracle answered (first two) |
|---|---|---|---|---|---|
| F1-wpkh | 1 | 1 | 0 | 0 |  |
| F3-garbage | 1 | 1 | 0 | 0 |  |
| F7-seedqr | 1 | 1 | 0 | 0 |  |
| F7-seedqr-other | 1 | 1 | 0 | 0 |  |
| F9-words | 7 | 7 | 0 | 0 |  |
| F9-words-other | 7 | 7 | 0 | 0 |  |
