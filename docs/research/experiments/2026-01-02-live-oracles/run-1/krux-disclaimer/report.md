# Exploration of python

Command: `/home/runner/work/work/krux-venv/bin/python /home/runner/work/tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux /home/runner/work/work/upstreams/krux`

- states: **119** (depth reached 10, unexpanded 1, terminal 3)
- edges tried: **643** in 766 boots, 298.8 s
- by outcome: ok 632, ended 4, timeout 4, drift 3
- two recordings: 116 states verified, 3 drift

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `5fc1d901` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 1 | `7c33ade1` | Disclaimer.show |  | page=1 |  | krux.pages.disclaimer.Disclaimer.show |
| 1 | `48d1a630` | MnemonicLoader.load_key/Menu.run_l |  | focus=0 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 1 | `92115ccf` | Login.new_key/Menu.run_loop |  | focus=0 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 1 | `0141f7cc` | Page.run/Menu.run_loop |  | focus=0 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 1 | `76eecc04` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `d583850b` | LoadEncryptedMnemonic.load_from_st |  | focus=0 window=1..1 | < Back | krux.pages.encryption_ui.LoadEncryptedMnemonic.load_from_storage |
| 2 | `457fb03b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..3 | 12 words, 24 words, < Back | krux.pages.Page.choose_len_mnemonic |
| 2 | `ab54f44c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | PBKDF2 iter., Encryption Mode, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `e880c06c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..3 | Screensaver Time, Theme, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `6510547b` | Page.choose_len_mnemonic/Menu.run_ |  | focus=0 window=1..4 | 12 words, 24 words, Double mnemonic, < Back | krux.pages.Page.choose_len_mnemonic |
| 2 | `f9841f25` | FlashTools.flash_tools_menu/Menu.r |  | focus=0 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 2 | `1f1b42c1` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | Network, Policy Type, Script Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `fc2e56e5` | Page.run/Menu.run_loop |  | focus=0 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 2 | `0fa211d8` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `00427afe` | Page.run/Menu.run_loop |  | focus=0 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 2 | `ae9c2876` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 2 | `a7387879` | MnemonicLoader.load_other_formats/ |  | focus=0 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 2 | `cc7761ec` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `f0b48f98` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `11ba8b2e` | Page.run/Menu.run_loop |  | focus=3 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 2 | `dc4bd58a` | Login.about/Page.display_qr_codes | selfcustody.github.io/krux
Hardware: | any button: back; PAGE: br |  | krux.pages.login.Login.about |
| 2 | `1d670db6` | WalletDescriptor.wallet/Page.promp |  | answer=Yes | No, Yes | krux.pages.home_pages.wallet_descriptor.WalletDescriptor.wallet |
| 2 | `86744adf` | SettingsPage.restore_settings/Page |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.restore_settings |
| 2 | `574b8c2f` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 2 | `ed5bfdfa` | MnemonicLoader.load_key_from_qr_co |  | scan open |  | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_qr_code |
| 2 | `d80eef1c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 2 | `12806074` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `b69404c3` | FlashTools.flash_map |  | any button |  | krux.pages.flash_tools.FlashTools.flash_map |
| 3 | `129bea6e` | Page.load_method/Menu.run_loop |  | focus=0 window=1..3 | Load from camera, < Back | krux.pages.Page.load_method |
| 3 | `5d5d2eae` | MnemonicLoader.load_key_from_1248/ |  | focus=0 window=1..3 | Standard, Vertical, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key_from_1248 |
| 3 | `7187526c` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `8e9ce3b2` | MnemonicLoader.pre_load_key_from_d |  | focus=0 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 3 | `93c098ff` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..5 | BGR Colors, Mirror X Coordinates, Inverted Colors, LCD Type, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `b7956b53` | FlashTools.flash_tools_menu/Menu.r |  | focus=1 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 3 | `8eaa42c7` | MnemonicLoader.load_key/Menu.run_l |  | focus=1 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `caa75198` | Login.new_key/Menu.run_loop |  | focus=1 window=1..5 | Via Camera, Via Words, Via D6, Via D20, < Back | krux.pages.login.Login.new_key |
| 3 | `f4bfaf85` | Page.run/Menu.run_loop |  | focus=1 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `c56bbc20` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `6eaeecb3` | Page.run/Menu.run_loop |  | focus=2 window=1..4 | Via Camera, Via Manual Input, From Storage, < Back | krux.pages.Page.run |
| 3 | `454d6d56` | MnemonicLoader.load_key/Menu.run_l |  | focus=2 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `2172c69c` | Page.run/Menu.run_loop |  | focus=2 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `fd0c3d7a` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `f2c0382e` | MnemonicLoader.load_key/Menu.run_l |  | focus=3 window=1..5 | QR Code, Words, From Storage, Other Formats, < Back | krux.pages.mnemonic_loader.MnemonicLoader.load_key |
| 3 | `2997ae78` | Page.run/Menu.run_loop |  | focus=3 window=1..6 | Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mn | krux.pages.Page.run |
| 3 | `70c6bd7d` | Page.run/Menu.run_loop |  | focus=4 window=1..5 | Load Mnemonic, New Mnemonic, Settings, Tools, About | krux.pages.Page.run |
| 3 | `d17be672` | SettingsPage.namespace.handler/Men |  | focus=5 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `c3bbf3d7` | SettingsPage.namespace.handler/Men |  | focus=6 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `8ddd8a4a` | SettingsPage.namespace.handler/Men |  | focus=7 window=1..9 | Default Wallet, Encryption, Hardware, Language, Persist, Security | krux.pages.settings_page.SettingsPage.namespace.handler |
| 3 | `adb3a48e` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 100 | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |
| 3 | `acc40111` | SettingsPage.number_setting/Page.c | Buttons Debounce | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 3 | `366cb0cd` | prompt_for_text_update/Page.captur | Custom Text | focus=0 keyset=0 typed=0 |  | krux.pages.encryption_ui.prompt_for_text_update |
| 3 | `067c8897` | SettingsPage.number_setting/Page.c | PBKDF2 iter. | focus=0 keyset=0 typed=6 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 3 | `eea1b57a` | SettingsPage.number_setting/Page.c | Screensaver Time | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 3 | `77786284` | SettingsPage.number_setting/Page.c | Shutdown Time | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 3 | `0cb49e96` | SettingsPage.number_setting/Page.c | Touch Threshold | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 3 | `53aa61a5` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=0 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `40d62774` | DeviceTests.print_test/Page.displa | Krux Printer Test QR | any button: back; PAGE: br |  | krux.pages.device_tests.DeviceTests.print_test |
| 3 | `b68b2272` | SettingsPage.enter_modify_tc_code/ |  | answer=Yes | No, Yes | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 3 | `d766b54e` | FlashTools.erase_users_data/Page.p |  | answer=Yes | No, Yes | krux.pages.flash_tools.FlashTools.erase_users_data |
| 3 | `b02ca228` | MnemonicLoader._load_key_from_keyp |  | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `e1d333e5` | MnemonicLoader._load_key_from_keyp | Enter 12 BIP39 words. | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `241d212d` | MnemonicLoader._load_key_from_keyp | Enter 24 BIP39 words. | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 3 | `8632d206` | Login.new_key_from_snapshot/Page.p | Use camera's entropy to
create a new | answer=Yes | No, Yes | krux.pages.login.Login.new_key_from_snapshot |
| 3 | `3176bc0c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `843070dc` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `d3372095` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `3230a1a5` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `f7c5a173` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `486ea171` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `3b458a4e` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 3 | `500467d5` | boot.reboot |  |  |  |  |
| 4 | `a55ad7f9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 4 | `5ac098a4` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 4 | `ceb564b9` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 4 | `7bd6f12e` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 4 | `eb26c708` | boot.reboot |  |  |  |  |
| 4 | `5238a003` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..7 | Baudrate, Line Delay, Paper Width, RX Pin, Scale, TX Pin | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `636dfed9` | SettingsPage.namespace.handler/Men |  | focus=0 window=1..9 | GRBL, Border Padding, Cut Depth, Cut Method, Depth Per Pass, Feed Rate | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `1c1f1668` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `a25c6ed6` | FlashTools.flash_tools_menu/Menu.r |  | focus=2 window=1..4 | Flash Map, TC Flash Hash, Erase User's Data, < Back | krux.pages.flash_tools.FlashTools.flash_tools_menu |
| 4 | `6c55c022` | SettingsPage.namespace.handler/Men |  | focus=2 window=1..5 | Buttons, Display, Printer, Touchscreen, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `9309f8a9` | Page.run/Menu.run_loop |  | focus=2 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 4 | `de448094` | SettingsPage.namespace.handler/Men |  | focus=3 window=1..5 | Shutdown Time, TC Flash Hash at Boot, Hide Mnemonics, Tamper Check Cod | krux.pages.settings_page.SettingsPage.namespace.handler |
| 4 | `72164103` | MnemonicLoader.load_other_formats/ |  | focus=4 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 4 | `8e0483e5` | MnemonicLoader.load_other_formats/ |  | focus=5 window=1..7 | Tinyseed (scan), Binary Grid (manual), OneKey KeyTag (scan), Binary Gr | krux.pages.mnemonic_loader.MnemonicLoader.load_other_formats |
| 4 | `e1452ecc` | SettingsPage.enter_modify_tc_code/ | Tamper Check Code | focus=0 keyset=0 typed=0 |  | krux.pages.settings_page.SettingsPage.enter_modify_tc_code |
| 4 | `20fab7c7` | MnemonicLoader._load_key_from_keyp |  | answer=No | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `ef427ff8` | Page.print_prompt/Page.prompt |  | answer=Yes | No, Yes | krux.pages.Page.print_prompt |
| 4 | `29273cba` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `459ad0f3` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `ea14192a` | MnemonicLoader._load_key_from_keyp | Enter each word of your
BIP39 mnemon | answer=Yes | No, Yes | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 4 | `e7c7de17` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `eff900e8` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `2a6c8cbe` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `85d936df` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `5787bac9` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 4 | `6fac1928` | Stackbit.enter_1248 |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248 |
| 4 | `62408479` | Stackbit.enter_1248_vertical |  | any button |  | krux.pages.stack_1248.Stackbit.enter_1248_vertical |
| 5 | `f5483535` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 5 | `eee84082` | SettingsPage.namespace.handler/Men |  | focus=1 window=1..4 | CNC, Thermal, Driver, < Back | krux.pages.settings_page.SettingsPage.namespace.handler |
| 5 | `4e1269f4` | MnemonicLoader.pre_load_key_from_d |  | focus=1 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 5 | `810313b1` | Page.run/Menu.run_loop |  | focus=1 window=1..5 | Check SD Card, Print Test QR, Test Suite, Touchscreen, < Back | krux.pages.Page.run |
| 5 | `ed6c3434` | MnemonicLoader.pre_load_key_from_d |  | focus=2 window=1..4 | Decimal, Hexadecimal, Octal, < Back | krux.pages.mnemonic_loader.MnemonicLoader.pre_load_key_from_digits |
| 5 | `f4c6d5b2` | SettingsPage.number_setting/Page.c | Line Delay | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `f53ad222` | SettingsPage.number_setting/Page.c | Paper Width | focus=0 keyset=0 typed=3 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `6e9d6db5` | SettingsPage.number_setting/Page.c | RX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `57ab5ba6` | SettingsPage.number_setting/Page.c | Scale | focus=0 keyset=0 typed=2 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `a0091093` | SettingsPage.number_setting/Page.c | TX Pin | focus=0 keyset=0 typed=1 |  | krux.pages.settings_page.SettingsPage.number_setting |
| 5 | `ec1c024e` | MnemonicLoader._load_key_from_keyp | Word 1 | focus=1 keyset=0 typed=0 |  | krux.pages.mnemonic_loader.MnemonicLoader._load_key_from_keypad |
| 5 | `be584a22` | SettingsPage._category_change_spec |  | any button |  | krux.pages.settings_page.SettingsPage._category_change_special_cases |
| 5 | `4a3efd8c` | SettingsPage.category_setting |  | any button |  | krux.pages.settings_page.SettingsPage.category_setting |
| 6 | `4747f7ea` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 6 | `457815be` | SettingsPage._category_change_spec |  | any button |  | krux.pages.settings_page.SettingsPage._category_change_special_cases |
| 7 | `1424ef9c` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 7 | `66459144` | boot.reboot |  |  |  |  |
| 8 | `1cf4364f` | DeviceTests.touch_gestures |  | any button |  | krux.pages.device_tests.DeviceTests.touch_gestures |
| 9 | `5859dea4` | DeviceTests.run_one_test |  | any button |  | krux.pages.device_tests.DeviceTests.run_one_test |
| 10 | `563198af` | DeviceTests.test_suite/Menu.run_lo | Test Suite Results
success rate: 75% | focus=0 window=1..5 | multi_layer_decrypt    ok, hw_acc_hashing         ok, deflate_compress | krux.pages.device_tests.DeviceTests.test_suite |

## Edges that are not a transition (11)

| from | input | outcome | error |
|---|---|---|---|
| `1f1b42c1` | button:PRESS | drift | step 1 click:Settings: refused no row Settings |
| `12806074` | button:KEY2 | drift | step 1 click:Settings: refused no row Settings |
| `86744adf` | click:Yes | ended |  |
| `00427afe` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `d766b54e` | click:Yes | ended |  |
| `8632d206` | click:Yes | timeout | no acknowledgement in 60 s |
| `636dfed9` |  | drift | boot: the oracle did not show a first screen (None) |
| `9309f8a9` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `810313b1` | click:Touchscreen | timeout | no acknowledgement in 60 s |
| `457815be` | button:PRESS | ended |  |
| `457815be` | button:KEY1 | ended |  |

## Drift

- `1f1b42c1`: step 1 click:Settings: refused no row Settings
- `12806074`: step 1 click:Settings: refused no row Settings
- `636dfed9`: boot: the oracle did not show a first screen (None)
