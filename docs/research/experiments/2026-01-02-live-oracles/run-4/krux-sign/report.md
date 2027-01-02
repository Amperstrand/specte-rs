# Exploration of python

Command: `PYTHONPATH=/home/runner/work/work/upstreams/krux/vendor/embit/src /home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux`

- states: **86** (depth reached 5, unexpanded 33, terminal 1)
- screens (a state symbol and its title, once): **40**
- edges tried: **468** in 556 boots, 104.7 s
- by outcome: ok 467, ended 1
- two recordings: 86 states verified, 0 drift

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `ed5bfdfa` | Home.load_psbt/QRCodeCapture.qr_ca |  | scan open |  | krux.pages.home_pages.home.Home.load_psbt |
| 1 | `25170049` | Home._display_transaction_for_revi |  | any button |  | krux.pages.home_pages.home.Home._display_transaction_for_review |
| 1 | `8cbdf4d7` | Menu._clicked_item |  | any button |  | krux.pages.Menu._clicked_item |
| 1 | `9c9a476e` | Menu._clicked_item |  | any button |  | krux.pages.Menu._clicked_item |
| 1 | `701a2a1e` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 1 | `44f8827f` | Home._fees_psbt_warn/Page.prompt | Warning: High fees!
Warning:
42.9% o | answer=Yes | No, Yes | krux.pages.home_pages.home.Home._fees_psbt_warn |
| 2 | `2c9ca452` | Home._display_transaction_for_revi |  | any button |  | krux.pages.home_pages.home.Home._display_transaction_for_review |
| 2 | `b591d773` | Home._display_transaction_for_revi |  | any button |  | krux.pages.home_pages.home.Home._display_transaction_for_review |
| 2 | `6e5ff6fb` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 2 | `251a2ede` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 2 | `e7f58fb1` | Home.sign/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..3 | PSBT, Message, < Back | krux.pages.home_pages.home.Home.sign |
| 2 | `7b3ba24b` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=4 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 2 | `b02ca228` | Home._fees_psbt_warn/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home._fees_psbt_warn |
| 3 | `9b74fd56` | Home._display_transaction_for_revi |  | any button |  | krux.pages.home_pages.home.Home._display_transaction_for_review |
| 3 | `e877b1fa` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 3 | `4906642b` | Home._sign_menu/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..4 | Review Again, Sign to QR code, < Back | krux.pages.home_pages.home.Home._sign_menu |
| 3 | `94e90102` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=0 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 3 | `c98722a5` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=0 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 3 | `b7da8c80` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 3 | `baa001ea` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 3 | `1d72e91e` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 3 | `002752f9` | Page.load_method/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 3 | `9e8af2f8` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 3 | `9b6b9a2a` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=5 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 3 | `20fab7c7` | Home._fees_psbt_warn/Page.prompt |  | answer=No | No, Yes | krux.pages.home_pages.home.Home._fees_psbt_warn |
| 3 | `4e1433dd` | Page.shutdown/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.shutdown |
| 4 | `e3a96930` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=0 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 4 | `6ae33580` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=0 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 4 | `9567087e` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=0 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 4 | `957d3205` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=0 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 4 | `463e42fc` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=1 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 4 | `733c2972` | Home._sign_menu/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..4 | Review Again, Sign to QR code, < Back | krux.pages.home_pages.home.Home._sign_menu |
| 4 | `ad87cb62` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=1 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 4 | `afea6f7c` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=1 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 4 | `75bc0cb9` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `860ce1af` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=1 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 4 | `43bae241` | Page.run/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Backup Mnemonic, Extended Public Key, Wallet, Address, Sign, Reboot | krux.pages.Page.run |
| 4 | `6e420436` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=3 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 4 | `08fd4b75` | Home._sign_menu/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..4 | Review Again, Sign to QR code, < Back | krux.pages.home_pages.home.Home._sign_menu |
| 4 | `2b98cd9a` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=3 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 4 | `7d3a8fe0` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=4 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 4 | `b8afe539` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=5 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 4 | `8216f532` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
tpubDC8msFG | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `0cd7c1e8` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
vpub5Y6cjg7 | focus=0 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 4 | `154a5a90` | Home._sign_menu/Page.display_qr_co |  | any button: back; PAGE: br |  | krux.pages.home_pages.home.Home._sign_menu |
| 4 | `890bb815` | Home.passphrase/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.passphrase |
| 4 | `db58823c` | Home.bip85/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.bip85 |
| 4 | `e6cc571a` | Home.mnemonic_xor/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.mnemonic_xor |
| 4 | `2a69177f` | Home.customize/Page.prompt | Customizing your wallet
will generat | answer=Yes | No, Yes | krux.pages.home_pages.home.Home.customize |
| 4 | `a72e4353` | WalletDescriptor.wallet/Page.promp | Wallet output descriptor
not found. | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 4 | `5f96a319` | boot.power_off |  |  |  |  |
| 4 | `0469c4fa` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 4 | `2f2d9682` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `09de6d88` | PassphraseEditor.load_passphrase_m |  | focus=0 window=1..3 | Type BIP39 Passphrase, Scan BIP39 Passphrase, < Back | krux.pages.wallet_settings.PassphraseEditor.load_passphrase_menu |
| 5 | `76ef59c7` | WalletSettings.customize_wallet/Me | Testnet
Single-sig
P2WPKH
↳ m/84h/1h | focus=0 window=1..5 | Network, Policy Type, Script Type, Account, < Back | krux.pages.wallet_settings.WalletSettings.customize_wallet |
| 5 | `5a54b8ff` | EncryptionKey.encryption_key/Menu. | ⊚ 73c5da0a | focus=0 window=1..2 | Type Key, Scan Key QR Code | krux.pages.encryption_ui.EncryptionKey.encryption_key |
| 5 | `b25eef68` | Bip85.export/Menu.run_loop | ⊚ 73c5da0a | focus=0 window=1..3 | BIP39 Mnemonic, Base64 Password, < Back | krux.pages.home_pages.bip85.Bip85.export |
| 5 | `fbb83874` | MnemonicsView.stackbit/Menu.run_lo | ⊚ 73c5da0a | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.stackbit |
| 5 | `5afeeea4` | MnemonicsView.display_mnemonic_num | ⊚ 73c5da0a | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_mnemonic_numbers |
| 5 | `063b9ae4` | MnemonicLoader.load_key/Menu.run_l | ⊚ 73c5da0a | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 5 | `c3d4bf67` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=1 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 5 | `22e41bbb` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=1 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 5 | `8d588275` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=1 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 5 | `b4b7cef6` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=1 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 5 | `1723b0b4` | Addresses._receive_change_menu/Men | ⊚ 73c5da0a | focus=2 window=1..3 | Receive, Change, < Back | krux.pages.home_pages.addresses.Addresses._receive_change_menu |
| 5 | `4ca65c39` | MnemonicsView.mnemonic/Menu.run_lo | ⊚ 73c5da0a | focus=2 window=1..4 | QR Code, Encrypted, Other Formats, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.mnemonic |
| 5 | `ad9b42e0` | Home._sign_menu/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..4 | Review Again, Sign to QR code, < Back | krux.pages.home_pages.home.Home._sign_menu |
| 5 | `9811d9d1` | Addresses.addresses_menu/Menu.run_ | ⊚ 73c5da0a | focus=2 window=1..4 | Scan Address, List Addresses, < Back | krux.pages.home_pages.addresses.Addresses.addresses_menu |
| 5 | `6569a613` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=2 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 5 | `26495f96` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=2 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `f09edddf` | EncryptMnemonic.encrypt_menu/Menu. | ⊚ 73c5da0a | focus=3 window=1..4 | Store on Flash, Encrypted QR Code, < Back | krux.pages.encryption_ui.EncryptMnemonic.encrypt_menu |
| 5 | `fab763ed` | PubkeyView.public_key/Menu.run_loo | ⊚ 73c5da0a | focus=3 window=1..5 | TPUB - Text, TPUB - QR Code, VPUB - Text, VPUB - QR Code, < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key |
| 5 | `05e0b32d` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=3 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `02c2cab6` | MnemonicsView.qr_code_backup/Menu. | ⊚ 73c5da0a | focus=4 window=1..5 | Plaintext QR, Compact SeedQR, SeedQR, Encrypted QR Code, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.qr_code_backup |
| 5 | `26622d1e` | MnemonicsView.other_backup_formats | ⊚ 73c5da0a | focus=4 window=1..5 | Words, Numbers, Stackbit 1248, Tinyseed, < Back | krux.pages.home_pages.mnemonic_backup.MnemonicsView.other_backup_formats |
| 5 | `cf111f98` | Home.wallet/Menu.run_loop | ⊚ 73c5da0a | focus=4 window=1..6 | Wallet Descriptor, Passphrase, Customize, BIP85, Mnemonic XOR, < Back | krux.pages.home_pages.home.Home.wallet |
| 5 | `9242f7ad` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
tpubDC8msFG | focus=1 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 5 | `50ca946e` | PubkeyView.public_key._pub_key_tex | ⊚ 73c5da0a
↳ m/84h/1h/0h
vpub5Y6cjg7 | focus=1 window=1..2 | < Back | krux.pages.home_pages.pub_key_view.PubkeyView.public_key._pub_key_text |
| 5 | `21586985` | MnemonicsView.show_mnemonic |  | any button |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.show_mnemonic |
| 5 | `e240626f` | Home._sign_menu/Page.display_qr_co |  | any button: back; PAGE: br |  | krux.pages.home_pages.home.Home._sign_menu |
| 5 | `25ae357c` | MnemonicsView.display_standard_qr/ | Plaintext QR | any button: back; PAGE: br |  | krux.pages.home_pages.mnemonic_backup.MnemonicsView.display_standard_qr |
| 5 | `8106cf86` | Home._sign_menu/Page.prompt |  | answer=Yes | No, Yes | krux.pages.home_pages.home.Home._sign_menu |
| 5 | `5bba8409` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 5 | `c14c2910` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `f689970a` | SeedQRView.display_qr |  | any button |  | krux.pages.qr_view.SeedQRView.display_qr |
| 5 | `6bc82ad8` | TinySeed.export |  | any button |  | krux.pages.tiny_seed.TinySeed.export |

## Edges that are not a transition (1)

| from | input | outcome | error |
|---|---|---|---|
| `4e1433dd` | click:Yes | ended |  |

## Hypothesis edges (6)

Frames: `` — sha256 `800974cabd0245f8` (frames.json beside this report).

| frame | tried | ok | refused | other | what the oracle answered (first two) |
|---|---|---|---|---|---|
| F1-wpkh | 1 | 1 | 0 | 0 |  |
| F2-other | 1 | 1 | 0 | 0 |  |
| F3-garbage | 1 | 1 | 0 | 0 |  |
| F4-highfee | 1 | 1 | 0 | 0 |  |
| F4-no-utxo | 1 | 1 | 0 | 0 |  |
| F5-truncated | 1 | 1 | 0 | 0 |  |
