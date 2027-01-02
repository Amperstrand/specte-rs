# Exploration of python

Command: `/home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux`

- states: **234** (depth reached 6, unexpanded 62, terminal 2)
- edges tried: **1545** in 1782 boots, 401.0 s
- by outcome: ok 1537, ended 1, timeout 7
- two recordings: 234 states verified, 0 drift

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `48d1a630` | MnemonicLoader.load_key/Menu.run_l |  | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 1 | `d583850b` | LoadEncryptedMnemonic.load_from_st |  | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 1 | `5fc1d901` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 1 | `a7387879` | MnemonicLoader.load_other_formats/ |  | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 1 | `8eaa42c7` | MnemonicLoader.load_key/Menu.run_l |  | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 1 | `2d857e6d` | MnemonicLoader.load_key/Menu.run_l |  | focus=4 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 1 | `574b8c2f` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 1 | `ed5bfdfa` | MnemonicLoader.load_key_from_qr_co |  | scan open |  | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_qr_code |
| 2 | `7c33ade1` | Disclaimer.show |  | page=1 |  | krux.pages.disclaimer.Disclaimer.show |
| 2 | `457fb03b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 2 | `5d5d2eae` | MnemonicLoader.load_key_from_1248/ |  | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 2 | `8e9ce3b2` | MnemonicLoader.pre_load_key_from_d |  | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 2 | `92115ccf` | Login.new_key/Menu.run_loop |  | focus=0 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 2 | `0141f7cc` | Page.run/Menu.run_loop |  | focus=0 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 2 | `76eecc04` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `cc7761ec` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `0257b9b9` | MnemonicLoader.load_other_formats/ |  | focus=1 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 2 | `454d6d56` | MnemonicLoader.load_key/Menu.run_l |  | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 2 | `f2c0382e` | MnemonicLoader.load_key/Menu.run_l |  | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 2 | `70c6bd7d` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `5b479931` | MnemonicLoader.load_other_formats/ |  | focus=6 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 2 | `53aa61a5` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 2 | `b02ca228` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `ab54f44c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `e880c06c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `6510547b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 3 | `f9841f25` | FlashTools.flash_tools_menu/Menu.r |  | focus=0 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 3 | `1f1b42c1` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `fc2e56e5` | Page.run/Menu.run_loop |  | focus=0 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 3 | `0fa211d8` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `00427afe` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 3 | `ae9c2876` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `11ffa095` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 3 | `ae02b75c` | MnemonicLoader.load_key_from_1248/ |  | focus=1 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 3 | `4e1269f4` | MnemonicLoader.pre_load_key_from_d |  | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 3 | `caa75198` | Login.new_key/Menu.run_loop |  | focus=1 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 3 | `f4bfaf85` | Page.run/Menu.run_loop |  | focus=1 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `c56bbc20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `c13113a5` | Page.choose_len_mnemonic/Menu.run_ |  | focus=2 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 3 | `fbcd5615` | MnemonicLoader.load_key_from_1248/ |  | focus=2 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 3 | `f0b48f98` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `b2f2a4ce` | MnemonicLoader.load_other_formats/ |  | focus=2 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 3 | `8dda8669` | MnemonicLoader.pre_load_key_from_d |  | focus=3 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 3 | `11ba8b2e` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `e6d1797a` | Login.new_key/Menu.run_loop |  | focus=4 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 3 | `72164103` | MnemonicLoader.load_other_formats/ |  | focus=4 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 3 | `30faebf1` | Page.run/Menu.run_loop |  | focus=5 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `8e0483e5` | MnemonicLoader.load_other_formats/ |  | focus=5 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 3 | `25f214a6` | SettingsPage.namespace.handler/Men |  | focus=8 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `ec1c024e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `65488d6e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `dc4bd58a` | Login.about/Page.display_qr_codes | selfcustody.github.io/krux
Hardware: | any button: back; PAGE: br |  | krux.pages.login.Login.about |
| 3 | `20fab7c7` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `1d670db6` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 3 | `86744adf` | SettingsPage.restore_settings/Page |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.restore_settings |
| 3 | `29273cba` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `459ad0f3` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `ea14192a` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `9baf1059` | MnemonicLoader.load_key_from_tiny_ | Paint punched dots black
so they can | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_tiny_seed_image |
| 3 | `d80eef1c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `12806074` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `6fac1928` | Stackbit.enter_1248 |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248 |
| 3 | `62408479` | Stackbit.enter_1248_vertical |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248_vertical |
| 4 | `b69404c3` | FlashTools.flash_map |  | any button |  | krux.pages.flash_tools.FlashTools.flash_map |
| 4 | `129bea6e` | Page.load_method/Menu.run_loop |  | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 4 | `7187526c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `93c098ff` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `eeec5429` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `a9bf5117` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `db3d29cb` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 4 | `b7956b53` | FlashTools.flash_tools_menu/Menu.r |  | focus=1 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 4 | `b3fafc5d` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `fac5d6e3` | Page.run/Menu.run_loop |  | focus=1 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 4 | `1c1f1668` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `810313b1` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 4 | `2379c2bb` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `2abf4cbb` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `9fba0386` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `ed6c3434` | MnemonicLoader.pre_load_key_from_d |  | focus=2 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 4 | `6eaeecb3` | Page.run/Menu.run_loop |  | focus=2 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 4 | `1cd79358` | Login.new_key/Menu.run_loop |  | focus=2 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 4 | `2172c69c` | Page.run/Menu.run_loop |  | focus=2 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `fd0c3d7a` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `c7c30196` | Page.choose_len_mnemonic/Menu.run_ |  | focus=3 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 4 | `f858299d` | FlashTools.flash_tools_menu/Menu.r |  | focus=3 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 4 | `c3599a88` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `dcdd3251` | Page.run/Menu.run_loop |  | focus=3 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 4 | `3d5d3319` | Login.new_key/Menu.run_loop |  | focus=3 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 4 | `2997ae78` | Page.run/Menu.run_loop |  | focus=3 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `c2b225a2` | MnemonicLoader.load_other_formats/ |  | focus=3 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 4 | `7b0d6bae` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `eb2e75e9` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 4 | `b9331746` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `c8007c2b` | Page.run/Menu.run_loop |  | focus=4 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `d17be672` | SettingsPage.namespace.handler/Men |  | focus=5 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `c3bbf3d7` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `8ddd8a4a` | SettingsPage.namespace.handler/Men |  | focus=7 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `adb3a48e` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 4 | `acc40111` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 4 | `366cb0cd` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 4 | `067c8897` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 4 | `eea1b57a` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 4 | `77786284` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 4 | `0cb49e96` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 4 | `7124cb21` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=2 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `b18a7a49` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=28 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `7fc10802` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=4 keyset=0 typed=1 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `40d62774` | DeviceTests.print_test/Page.displa | Krux Printer Test QR | any button: back; PAGE: br |  | krux.pages.device_tests.DeviceTests.print_test |
| 4 | `b68b2272` | SettingsPage.enter_modify_tc_code/ |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 4 | `d766b54e` | FlashTools.erase_users_data/Page.p |  | answer=Yes | No, Yes | krux.pages.flash_tools.FlashTools.erase_users_data |
| 4 | `8632d206` | Login.new_key_from_snapshot/Page.p | Use camera's entropy to
create a new | answer=Yes | No, Yes | krux.pages.login.Login.new_key_from_snapshot |
| 4 | `3176bc0c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `843070dc` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `d3372095` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `3230a1a5` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `f7c5a173` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `486ea171` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `3b458a4e` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `500467d5` | boot.reboot |  |  |  |  |
| 4 | `18a36bff` | TinyScanner.scanner |  | any button |  | krux.pages.tiny_seed.TinyScanner.scanner |
| 5 | `a55ad7f9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 5 | `5ac098a4` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 5 | `ceb564b9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 5 | `7bd6f12e` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 5 | `eb26c708` | boot.reboot |  |  |  |  |
| 5 | `5238a003` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `636dfed9` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | GRBL, Border Padding, Cut Depth, Cut Method, Depth Per Pass, Feed Rate | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `bcd5547d` | Page.load_method/Menu.run_loop |  | focus=1 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 5 | `eee84082` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `9a620c20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `07ca7c2b` | Page.load_method/Menu.run_loop |  | focus=2 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 5 | `5f4d024d` | Page.choose_len_mnemonic/Menu.run_ |  | focus=2 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `a25c6ed6` | FlashTools.flash_tools_menu/Menu.r |  | focus=2 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 5 | `d1c973a5` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `6c55c022` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `9309f8a9` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `ad6879e4` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `548de49d` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `ace55461` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `b0547d59` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `de448094` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `9100aea4` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `b59ae58b` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `961dedd2` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `93c627c9` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=1 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 5 | `c509d301` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=4 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 5 | `f27ebc7b` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `c0de032f` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `2657726c` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=1 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 5 | `4136b50b` | prompt_for_text_update/Page.captur | Custom Text | focus=1 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 5 | `70d57827` | prompt_for_text_update/Page.captur | Custom Text | focus=29 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 5 | `492b84fa` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=1 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `30ecd940` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=14 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `006419c7` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=1 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `709fea77` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=14 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `9132537e` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `083810d7` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `e1452ecc` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=0 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 5 | `ecf9a472` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `02230905` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `5188ec74` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=0 keyset=0 typed=1 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `1d98f64c` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=27 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `ca5a0761` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=3 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `72ca31ac` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=4 keyset=0 typed=2 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `b9f55c33` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=8 keyset=0 typed=1 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `4e1433dd` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `ef427ff8` | Page.print_prompt/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.print_prompt |
| 5 | `e7c7de17` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `eff900e8` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `2a6c8cbe` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `85d936df` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `5787bac9` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `f5483535` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 6 | `1b87f973` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Baudrate, RX Pin, TX Pin, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `6aa76e2e` | SettingsPage.namespace.handler/Men |  | focus=0 window=10..14 | Invert, Part Size, Plunge Rate, Unit, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `3026f3af` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `5ac4ea40` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | GRBL, Border Padding, Cut Depth, Cut Method, Depth Per Pass, Feed Rate | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `0a6fdab0` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `69e16b77` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `94b47699` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `f55c9123` | SettingsPage.namespace.handler/Men |  | focus=4 window=10..14 | Invert, Part Size, Plunge Rate, Unit, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `29129691` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `2a4bd783` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=2 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `af781065` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=3 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `15562176` | SettingsPage.number_setting/Page.c | Border Padding | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `de5cc243` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=1 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `ca79948e` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=13 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `862c9ff6` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=2 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `3a1744e5` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=1 typed=1 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `e4180810` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=2 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `299b684f` | prompt_for_text_update/Page.captur | Custom Text | focus=1 keyset=0 typed=1 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `7896be90` | prompt_for_text_update/Page.captur | Custom Text | focus=1 keyset=1 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `124eee95` | prompt_for_text_update/Page.captur | Custom Text | focus=2 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `83c2aff1` | prompt_for_text_update/Page.captur | Custom Text | focus=28 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `8f91bce3` | prompt_for_text_update/Page.captur | Custom Text | focus=29 keyset=1 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `4b6cc835` | SettingsPage.number_setting/Page.c | Cut Depth | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `0e24b912` | SettingsPage.number_setting/Page.c | Depth Per Pass | focus=0 keyset=0 typed=7 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `26543df5` | SettingsPage.number_setting/Page.c | Feed Rate | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `c28ea53a` | SettingsPage.number_setting/Page.c | Flute Diameter | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `f4c6d5b2` | SettingsPage.number_setting/Page.c | Line Delay | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `4fe3067e` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=1 keyset=0 typed=7 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `08107282` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=13 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `b33be8e7` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=2 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `f53ad222` | SettingsPage.number_setting/Page.c | Paper Width | focus=0 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `d7c4580c` | SettingsPage.number_setting/Page.c | Power | focus=0 keyset=0 typed=4 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `6e9d6db5` | SettingsPage.number_setting/Page.c | RX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `57ab5ba6` | SettingsPage.number_setting/Page.c | Scale | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `f264a72b` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `8267c5db` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=13 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `b4e2336e` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=2 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `4f0a759a` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=1 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `1765456d` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=13 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `fcd69386` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=2 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `a0091093` | SettingsPage.number_setting/Page.c | TX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `47eedf7b` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=0 keyset=1 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `711d9fda` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=1 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `c3347a31` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=29 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `09205c2a` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=1 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `f7b5945b` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=13 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `23bde7fe` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=2 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `a068ac60` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=1 keyset=0 typed=2 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `50741061` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=10 keyset=0 typed=2 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `6ff27ac7` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=11 keyset=0 typed=1 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `93c5fdb1` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=2 keyset=0 typed=2 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `955a5915` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=25 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `790652bb` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=29 keyset=0 typed=1 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `49219d08` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=4 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `9de98c80` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=5 keyset=0 typed=2 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `c7bfe0d5` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `c4e7df10` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `be584a22` | SettingsPage._category_change_spec |  | any button |  | krux.pages.settings_page.SettingsPage._category_change_special_cases |
| 6 | `4a3efd8c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `d47c4b4d` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `9e0c7bfa` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |

## Edges that are not a transition (8)

| from | input | outcome | error |
|---|---|---|---|
| `00427afe` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `d766b54e` | click:Yes | ended |  |
| `8632d206` | click:Yes | timeout | no acknowledgement in 60 s |
| `eb2e75e9` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `810313b1` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `9309f8a9` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `b0547d59` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `b0547d59` | button:PRESS | timeout | no acknowledgement in 60 s |
