# Exploration of python

Command: `/home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux --acknowledged false`

- states: **168** (depth reached 6, unexpanded 61, terminal 2)
- edges tried: **1001** in 1172 boots, 228.1 s
- by outcome: ok 994, ended 3, timeout 4
- two recordings: 168 states verified, 0 drift

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `03b66806` | Disclaimer.show |  | page=1 |  | krux.pages.disclaimer.Disclaimer.show |
| 1 | `41e3fd6f` | Disclaimer._acknowledge/Menu.run_l | Use it at your own risk. | focus=0 window=1..2 | I understand, Shutdown | krux.pages.disclaimer.Disclaimer._acknowledge |
| 2 | `5fc1d901` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `3eb3c9ce` | Disclaimer._acknowledge/Menu.run_l | Use it at your own risk. | focus=1 window=1..2 | I understand, Shutdown | krux.pages.disclaimer.Disclaimer._acknowledge |
| 2 | `4e1433dd` | Page.shutdown/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.shutdown |
| 3 | `7c33ade1` | Disclaimer.show |  | page=1 |  | krux.pages.disclaimer.Disclaimer.show |
| 3 | `48d1a630` | MnemonicLoader.load_key/Menu.run_l |  | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `92115ccf` | Login.new_key/Menu.run_loop |  | focus=0 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 3 | `0141f7cc` | Page.run/Menu.run_loop |  | focus=0 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `76eecc04` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `3a8cbf52` | Disclaimer._acknowledge/Menu.run_l |  | focus=1 window=1..2 | I understand, Shutdown | krux.pages.disclaimer.Disclaimer._acknowledge |
| 3 | `cc7761ec` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `70c6bd7d` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `5f96a319` | boot.power_off |  |  |  |  |
| 4 | `d583850b` | LoadEncryptedMnemonic.load_from_st |  | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 4 | `5615f09d` | Disclaimer._acknowledge/Menu.run_l |  | focus=0 window=1..2 | I understand, Shutdown | krux.pages.disclaimer.Disclaimer._acknowledge |
| 4 | `457fb03b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 4 | `ab54f44c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `e880c06c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `6510547b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 4 | `f9841f25` | FlashTools.flash_tools_menu/Menu.r |  | focus=0 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 4 | `1f1b42c1` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `fc2e56e5` | Page.run/Menu.run_loop |  | focus=0 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 4 | `0fa211d8` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `00427afe` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 4 | `ae9c2876` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `a7387879` | MnemonicLoader.load_other_formats/ |  | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 4 | `8eaa42c7` | MnemonicLoader.load_key/Menu.run_l |  | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `caa75198` | Login.new_key/Menu.run_loop |  | focus=1 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 4 | `f4bfaf85` | Page.run/Menu.run_loop |  | focus=1 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `c56bbc20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `f0b48f98` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 4 | `11ba8b2e` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 4 | `2d857e6d` | MnemonicLoader.load_key/Menu.run_l |  | focus=4 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 4 | `e6d1797a` | Login.new_key/Menu.run_loop |  | focus=4 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 4 | `30faebf1` | Page.run/Menu.run_loop |  | focus=5 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 4 | `25f214a6` | SettingsPage.namespace.handler/Men |  | focus=8 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `dc4bd58a` | Login.about/Page.display_qr_codes | selfcustody.github.io/krux
Hardware: | any button: back; PAGE: br |  | krux.pages.login.Login.about |
| 4 | `1d670db6` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 4 | `86744adf` | SettingsPage.restore_settings/Page |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.restore_settings |
| 4 | `574b8c2f` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `ed5bfdfa` | MnemonicLoader.load_key_from_qr_co |  | scan open |  | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_qr_code |
| 4 | `d80eef1c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `12806074` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `b69404c3` | FlashTools.flash_map |  | any button |  | krux.pages.flash_tools.FlashTools.flash_map |
| 5 | `129bea6e` | Page.load_method/Menu.run_loop |  | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 5 | `5d5d2eae` | MnemonicLoader.load_key_from_1248/ |  | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 5 | `7187526c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `8e9ce3b2` | MnemonicLoader.pre_load_key_from_d |  | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 5 | `93c098ff` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `11ffa095` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `eeec5429` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `a9bf5117` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `db3d29cb` | Page.choose_len_mnemonic/Menu.run_ |  | focus=1 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `b7956b53` | FlashTools.flash_tools_menu/Menu.r |  | focus=1 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 5 | `b3fafc5d` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `fac5d6e3` | Page.run/Menu.run_loop |  | focus=1 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 5 | `1c1f1668` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `810313b1` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `2379c2bb` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `0257b9b9` | MnemonicLoader.load_other_formats/ |  | focus=1 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `c13113a5` | Page.choose_len_mnemonic/Menu.run_ |  | focus=2 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `2abf4cbb` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `9fba0386` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `6eaeecb3` | Page.run/Menu.run_loop |  | focus=2 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 5 | `454d6d56` | MnemonicLoader.load_key/Menu.run_l |  | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 5 | `1cd79358` | Login.new_key/Menu.run_loop |  | focus=2 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 5 | `2172c69c` | Page.run/Menu.run_loop |  | focus=2 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 5 | `fd0c3d7a` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `c7c30196` | Page.choose_len_mnemonic/Menu.run_ |  | focus=3 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 5 | `f858299d` | FlashTools.flash_tools_menu/Menu.r |  | focus=3 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 5 | `c3599a88` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `dcdd3251` | Page.run/Menu.run_loop |  | focus=3 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 5 | `f2c0382e` | MnemonicLoader.load_key/Menu.run_l |  | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 5 | `3d5d3319` | Login.new_key/Menu.run_loop |  | focus=3 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 5 | `2997ae78` | Page.run/Menu.run_loop |  | focus=3 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 5 | `7b0d6bae` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `eb2e75e9` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `b9331746` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `c8007c2b` | Page.run/Menu.run_loop |  | focus=4 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 5 | `d17be672` | SettingsPage.namespace.handler/Men |  | focus=5 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `5b479931` | MnemonicLoader.load_other_formats/ |  | focus=6 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 5 | `c3bbf3d7` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `8ddd8a4a` | SettingsPage.namespace.handler/Men |  | focus=7 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `adb3a48e` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 5 | `acc40111` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `366cb0cd` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 5 | `067c8897` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `eea1b57a` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `77786284` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `0cb49e96` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `53aa61a5` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `40d62774` | DeviceTests.print_test/Page.displa | Krux Printer Test QR | any button: back; PAGE: br |  | krux.pages.device_tests.DeviceTests.print_test |
| 5 | `b68b2272` | SettingsPage.enter_modify_tc_code/ |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 5 | `d766b54e` | FlashTools.erase_users_data/Page.p |  | answer=Yes | No, Yes | krux.pages.flash_tools.FlashTools.erase_users_data |
| 5 | `b02ca228` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `e1d333e5` | MnemonicLoader._load_key_from_keyp | Enter 12 BIP39 words. | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `241d212d` | MnemonicLoader._load_key_from_keyp | Enter 24 BIP39 words. | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `8632d206` | Login.new_key_from_snapshot/Page.p | Use camera's entropy to
create a new | answer=Yes | No, Yes | krux.pages.login.Login.new_key_from_snapshot |
| 5 | `3176bc0c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `843070dc` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `d3372095` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `3230a1a5` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `f7c5a173` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `486ea171` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `3b458a4e` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 5 | `500467d5` | boot.reboot |  |  |  |  |
| 6 | `a55ad7f9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 6 | `5ac098a4` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 6 | `ceb564b9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 6 | `7bd6f12e` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 6 | `eb26c708` | boot.reboot |  |  |  |  |
| 6 | `5238a003` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `636dfed9` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | GRBL, Border Padding, Cut Depth, Cut Method, Depth Per Pass, Feed Rate | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `bcd5547d` | Page.load_method/Menu.run_loop |  | focus=1 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 6 | `ae02b75c` | MnemonicLoader.load_key_from_1248/ |  | focus=1 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 6 | `eee84082` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `4e1269f4` | MnemonicLoader.pre_load_key_from_d |  | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 6 | `9a620c20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `07ca7c2b` | Page.load_method/Menu.run_loop |  | focus=2 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 6 | `fbcd5615` | MnemonicLoader.load_key_from_1248/ |  | focus=2 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 6 | `5f4d024d` | Page.choose_len_mnemonic/Menu.run_ |  | focus=2 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 6 | `a25c6ed6` | FlashTools.flash_tools_menu/Menu.r |  | focus=2 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 6 | `d1c973a5` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `6c55c022` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `9309f8a9` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 6 | `ad6879e4` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `b2f2a4ce` | MnemonicLoader.load_other_formats/ |  | focus=2 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `548de49d` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `8dda8669` | MnemonicLoader.pre_load_key_from_d |  | focus=3 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 6 | `ace55461` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `b0547d59` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 6 | `de448094` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `9100aea4` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `b59ae58b` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `72164103` | MnemonicLoader.load_other_formats/ |  | focus=4 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `961dedd2` | SettingsPage.namespace.handler/Men |  | focus=4 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 6 | `8e0483e5` | MnemonicLoader.load_other_formats/ |  | focus=5 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 6 | `93c627c9` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=1 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `c509d301` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=4 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 6 | `f27ebc7b` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `c0de032f` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `2657726c` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=1 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `4136b50b` | prompt_for_text_update/Page.captur | Custom Text | focus=1 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `70d57827` | prompt_for_text_update/Page.captur | Custom Text | focus=29 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 6 | `492b84fa` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=1 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `30ecd940` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=14 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `006419c7` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=1 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `709fea77` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=14 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `9132537e` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `083810d7` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `e1452ecc` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=0 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 6 | `ecf9a472` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=1 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `02230905` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=14 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 6 | `ec1c024e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `65488d6e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=29 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `20fab7c7` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `ef427ff8` | Page.print_prompt/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.print_prompt |
| 6 | `29273cba` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `459ad0f3` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `ea14192a` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 6 | `e7c7de17` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `eff900e8` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `2a6c8cbe` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `85d936df` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `5787bac9` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `6fac1928` | Stackbit.enter_1248 |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248 |
| 6 | `62408479` | Stackbit.enter_1248_vertical |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248_vertical |

## Edges that are not a transition (7)

| from | input | outcome | error |
|---|---|---|---|
| `4e1433dd` | click:Yes | ended |  |
| `86744adf` | click:Yes | ended |  |
| `00427afe` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `d766b54e` | click:Yes | ended |  |
| `8632d206` | click:Yes | timeout | no acknowledgement in 60 s |
| `810313b1` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `eb2e75e9` | click:Touchscreen | timeout | no acknowledgement in 60 s |
