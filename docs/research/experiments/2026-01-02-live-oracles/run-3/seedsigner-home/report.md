# Exploration of python

Command: `/home/runner/work/work/ss-venv/bin/python /home/runner/work/tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner /home/runner/work/work/upstreams/seedsigner`

- states: **1003** (depth reached 8, unexpanded 135, terminal 2)
- screens (a state symbol and its title, once): **68**
- edges tried: **6923** in 8123 boots, 824.5 s
- by outcome: ok 6909, ended 14
- two recordings: 1003 states verified, 0 drift
- stopped by: max-states

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `e020c972` | MainMenuView.MainMenuScreen | Home | focus=0 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 1 | `fee08f69` | LoadSeedView.ButtonListScreen | Load a Seed | focus=0 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 1 | `0c211c9e` | MainMenuView.MainMenuScreen | Home | focus=1 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 1 | `78648d12` | MainMenuView.MainMenuScreen | Home | focus=2 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 1 | `ddb76955` | MainMenuView.MainMenuScreen | Home | focus=top | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 1 | `5ea4fb19` | ScanView.ScanScreen | Scan a QR code |  |  | ScanView.ScanScreen.screen |
| 1 | `43dfd023` | SettingsMenuView.ButtonListScreen | Settings | focus=0 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 1 | `eb6e2190` | ToolsMenuView.ButtonListScreen | Tools | focus=0 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 2 | `09c39670` | DonateView.DonateScreen | Donate |  |  | DonateView.DonateScreen.plain |
| 2 | `9f0c2739` | IOTestView.IOTestScreen | I/O Test |  |  | IOTestView.IOTestScreen.plain |
| 2 | `93b65d89` | LoadSeedView.ButtonListScreen | Load a Seed | focus=1 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 2 | `78ef46ee` | LoadSeedView.ButtonListScreen | Load a Seed | focus=top | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 2 | `9a980545` | LocaleSelectionView.SettingsEntryU | Settings | focus=0 | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 2 | `e3cdd022` | MainMenuView.MainMenuScreen | Home | focus=3 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 2 | `299a14db` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=0 | OK | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 2 | `5e235252` | OptionDisabledView.WarningScreen | Option Disabled | focus=0 | Update setting, Back to Main Menu | OptionDisabledView.WarningScreen.list |
| 2 | `a28e418f` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 2 | `48cc7efa` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=0 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 2 | `7be9e31a` | ScanAddressView.ScanScreen | Scan address QR |  |  | ScanAddressView.ScanScreen.screen |
| 2 | `f1317395` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=0 | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 2 | `87aaed6c` | ScanSeedQRView.ScanScreen | Scan SeedQR |  |  | ScanSeedQRView.ScanScreen.screen |
| 2 | `628fd7d5` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 2 | `8e127fc3` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 2 | `a2aa57cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 2 | `30549dea` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 2 | `3c271865` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 2 | `c814d6b3` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 2 | `841f54be` | SettingsMenuView.ButtonListScreen | Advanced | focus=0 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 2 | `02ab0387` | SettingsMenuView.ButtonListScreen | Settings | focus=1 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 2 | `81b1dfd1` | SettingsMenuView.ButtonListScreen | Settings | focus=top | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 2 | `5ae61880` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=0 | Scan a seed, Scan wallet descriptor, Enter 12-word seed, Enter 24-word | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 2 | `9a1b0667` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=0 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 2 | `e402c55f` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 2 | `9df91d58` | ToolsMenuView.ButtonListScreen | Tools | focus=1 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 2 | `17feec55` | ToolsMenuView.ButtonListScreen | Tools | focus=top | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 2 | `d4bda91b` | VersionView.VersionScreen | Version |  |  | VersionView.VersionScreen.plain |
| 3 | `04771b9c` | DonateView.DonateScreen | Donate | focus=top |  | DonateView.DonateScreen.plain |
| 3 | `6f377ffc` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 3 | `f2ae426e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 3 | `a9a14535` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 3 | `a9558aec` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 3 | `12a0687c` | LoadSeedView.ButtonListScreen | Load a Seed | focus=2 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 3 | `3951aed9` | LocaleSelectionView.SettingsEntryU | Settings | focus=top | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `5e6cc330` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=top | OK | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 3 | `ae4da314` | OptionDisabledView.WarningScreen | Option Disabled | focus=1 | Update setting, Back to Main Menu | OptionDisabledView.WarningScreen.list |
| 3 | `2bfd4211` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 3 | `62713901` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 3 | `d1f4ed17` | PowerOffView.PowerOffNotRequiredSc | Just Unplug It |  |  | PowerOffView.PowerOffNotRequiredScreen.plain |
| 3 | `bdaed12d` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=1 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 3 | `fd60b68f` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=top | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 3 | `7c81ed35` | RestartView.ResetScreen | Restarting |  |  | RestartView.ResetScreen.plain |
| 3 | `9a5f0f20` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=top | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 3 | `7dbc3304` | ScanWalletDescriptorView.ScanScree | Scan descriptor |  |  | ScanWalletDescriptorView.ScanScreen.screen |
| 3 | `51e3e1c9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `bd7e977d` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 3 | `0cfec5de` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 3 | `0d6b24f4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `46fd6cbd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `88be7e6c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `5a8da0c4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `3b2ce71f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `7e895f35` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `a6a3ed0a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `8596b3c9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `fff4f4e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `029afb7b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 3 | `ee8eeaf8` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 3 | `d7dc086e` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 3 | `f2ddf48d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `b4611d80` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `14c4b05c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `92119144` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `0dd7c748` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `dd18dffd` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `bad7402f` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `7bf3a23e` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `b67a6305` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `cdd5c9bb` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `d9181243` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `944a535c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `737e5b18` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `160e099e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `863ee419` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `0c4d10ac` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `a9874c5e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `eaddfa26` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `174bd408` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `cb352d98` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `0eb2524a` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `85f9bf2c` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `99b43c44` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `1d0db5f8` | SettingsMenuView.ButtonListScreen | Advanced | focus=1 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 3 | `ba8db9ad` | SettingsMenuView.ButtonListScreen | Advanced | focus=top | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 3 | `f8c75a9d` | SettingsMenuView.ButtonListScreen | Hardware | focus=0 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 3 | `e0679dd3` | SettingsMenuView.ButtonListScreen | Settings | focus=2 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 3 | `a5a3e59f` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=1 | Scan a seed, Scan wallet descriptor, Enter 12-word seed, Enter 24-word | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 3 | `f5d0b354` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=top | Scan a seed, Scan wallet descriptor, Enter 12-word seed, Enter 24-word | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 3 | `a7651be9` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=1 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 3 | `85ba2619` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=top | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 3 | `176eb919` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=0 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 3 | `1b45eab7` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 3 | `adb2395c` | ToolsMenuView.ButtonListScreen | Tools | focus=2 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 3 | `f050a6d7` | VersionView.VersionScreen | Version | focus=top |  | VersionView.VersionScreen.plain |
| 4 | `d00a36b3` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `d282849c` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `74852445` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `d0651f3e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 4 | `eb997ddd` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 4 | `28d5e5e0` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 4 | `1f834e19` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 4 | `44a36edc` | LoadSeedView.ButtonListScreen | Load a Seed | focus=3 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 4 | `4e914d92` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=0 | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 4 | `37ebaf05` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `2516e9a1` | ScanPSBTView.ScanScreen | Scan Transaction |  |  | ScanPSBTView.ScanScreen.screen |
| 4 | `62a4343e` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=0 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 4 | `854b879c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `b21a6398` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `95441d24` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `0de876f2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `fa63885b` | SeedBackupView.ButtonListScreen | Backup Seed | focus=0 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 4 | `d82d0df3` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 4 | `8d64c960` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 4 | `7e1ec179` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=0 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 4 | `e62d6ba0` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=0 | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 4 | `272e9aae` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `c6cc59e7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `305717fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `1dcff0b7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `b853fef7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `6348dd0e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `8f9de3d5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `b095d221` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `b98c9853` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `ec7ccd69` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `d83cf610` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `8a0956e9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `d96441ad` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `26cf24f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `075814a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `5e6ae11e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `e3846162` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `659b590c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `9f4b53bc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `b3b918c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `2d747a71` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `0ac10063` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `00a313f3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `a0ef1c22` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `bb8b2e82` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `b0944107` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `77ee2a6a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `19b7066e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `9f7d5702` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `72d5f818` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `27eccb2a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `94aafaca` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `0d4d175d` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `a2285355` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `fcb5823c` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `1ca5e68b` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `33356b95` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `be3c77a5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `a8e7f2b5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `ea392da6` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `b811400b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `dfd60f0d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `b6b7804b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `9ec37951` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `e3d9ce8e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `5078aeb1` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `32714bb3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `bd1729e8` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `6804ad4b` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `c08fdda6` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `c1988800` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `d7299358` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `2ce18dfe` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `3af0ebea` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `a1b859c3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `26b07baf` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `45c1c21f` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `78f8738a` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `11a810bf` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `ffd1cd16` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `1b2a0358` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `f14138a2` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `2a6c18e4` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `64a8612e` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `f71bd75d` | SettingsEntryUpdateSelectionView.S | Settings | focus=4 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `c5c2b3de` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `7c8fe848` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `b54a897b` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `848ed687` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `81fd8589` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `98c372d2` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `d2bb2d20` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `55a87a17` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `4cd80171` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `226b618e` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `e3a2fe98` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `2027dc74` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `18cdf3ec` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `c301cb0f` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `2ef6cdd5` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `386042b0` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `68a201d1` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `f28e8d03` | SettingsMenuView.ButtonListScreen | Advanced | focus=10 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `70ffe43e` | SettingsMenuView.ButtonListScreen | Advanced | focus=11 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `29af2a9d` | SettingsMenuView.ButtonListScreen | Advanced | focus=12 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `850d251d` | SettingsMenuView.ButtonListScreen | Advanced | focus=13 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `4c33eeba` | SettingsMenuView.ButtonListScreen | Advanced | focus=14 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `56dfc8ef` | SettingsMenuView.ButtonListScreen | Advanced | focus=15 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `1d300299` | SettingsMenuView.ButtonListScreen | Advanced | focus=16 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `4c463464` | SettingsMenuView.ButtonListScreen | Advanced | focus=2 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `ec31f47e` | SettingsMenuView.ButtonListScreen | Advanced | focus=5 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `528b601b` | SettingsMenuView.ButtonListScreen | Advanced | focus=6 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `725eb771` | SettingsMenuView.ButtonListScreen | Advanced | focus=7 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `e437b230` | SettingsMenuView.ButtonListScreen | Advanced | focus=8 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `819e69d6` | SettingsMenuView.ButtonListScreen | Advanced | focus=9 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `534f4196` | SettingsMenuView.ButtonListScreen | Hardware | focus=1 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 4 | `e750a00a` | SettingsMenuView.ButtonListScreen | Hardware | focus=top | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 4 | `85d5a4f7` | SettingsMenuView.ButtonListScreen | Settings | focus=3 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 4 | `46151e43` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=2 | Scan a seed, Scan wallet descriptor, Enter 12-word seed, Enter 24-word | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 4 | `0f340069` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 4 | `11d0de25` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 4 | `fbf4ce0b` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=1 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 4 | `349f3865` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=top | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 4 | `8438dc78` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 4 | `a9c606b3` | ToolsMenuView.ButtonListScreen | Tools | focus=3 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 5 | `ebd44235` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `774e2839` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `ec84d3e9` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `0f2832fd` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=top | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 5 | `a5c8098d` | PSBTMissingInputUtxoView.WarningSc | Transaction Problem | focus=0 | Discard transaction | PSBTMissingInputUtxoView.WarningScreen.list |
| 5 | `6484e8d5` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 5 | `16015a28` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 5 | `3b269931` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 5 | `dd34489a` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=1 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 5 | `81848aa5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `be7ce033` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `bc3bdbc0` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `6b044f43` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `d56d9b04` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `073a7c27` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `187fa783` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `6899d04a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `49016abd` | SeedBackupView.ButtonListScreen | Backup Seed | focus=1 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 5 | `482ea827` | SeedBackupView.ButtonListScreen | Backup Seed | focus=top | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 5 | `e6f68fa7` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 5 | `883988d3` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 5 | `31aefa38` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=1 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 5 | `00c47430` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=top | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 5 | `3267e0a7` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=0 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 5 | `aa80c45e` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=1 | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 5 | `c54ed45b` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=top | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 5 | `44d784ff` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `b8747b63` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `14ee2099` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `93e367d3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `1eac9792` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `6deed474` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `fd13d883` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `090a70cf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `6f95acac` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `ef3f6a45` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `9bcf3bb4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `1fac36a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `94d96ff6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `911c6d93` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `a481e588` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `de560164` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `33e741e7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `dda08953` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `8363c8f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `e217fea1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `412a517c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `0132c3cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `c4b5c3e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `aa55c968` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `c345b2c8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `91f08bf5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `23096c5a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `fc09dc3c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `5cf8130d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d8d4e188` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d3c3fa7e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `c609faf0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `49332cbe` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `12526ac9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `a1c91452` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `a5bf7e20` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `c4bd91c7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d19d3201` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `1ea13e73` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `2a5a464a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `b0dff050` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `cc65d278` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `e9cae07c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `516a2e71` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `39bff6c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d4b86515` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d787283e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `5fab1c88` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `94417e03` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `e69cd371` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `136a94ce` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `9a033bdb` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `783e537e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `303b33f8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `e75d9cbe` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `ac2ed016` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `c6ea007e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `51b4ba55` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `8a3cc68d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `165ce278` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `43be4da3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `292947ca` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `5682e900` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `b6cce74e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `91e90034` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `eb72ecf1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `80d77579` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `9a906494` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `f8aa9d0b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `d36df830` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `a85b273d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `994efe78` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `e73b8e79` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `0634ec4c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `5abcc603` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `7fb855a8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `795fe61f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `848936f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `7cd198dd` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `f6990b28` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `73a754ae` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `034c88e9` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=0 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 5 | `dc6908a9` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=0 | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 5 | `5c8a15e9` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `23dc144d` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `542ebbc9` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `d6f8ad6c` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `94cd5678` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `23d72884` | SettingsMenuView.ButtonListScreen | Advanced | focus=17 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `19bc7054` | SettingsMenuView.ButtonListScreen | Advanced | focus=3 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `0aba1624` | SettingsMenuView.ButtonListScreen | Advanced | focus=4 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `85ef09a4` | SettingsMenuView.ButtonListScreen | Settings | focus=4 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 5 | `66c5367f` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `a5f067b3` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `393fe68c` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `8c76e134` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `eeb06b98` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=3 | Scan a seed, Scan wallet descriptor, Enter 12-word seed, Enter 24-word | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 5 | `859c7974` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `c39bab39` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `14bbdee4` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `80d377d1` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `58a8eb44` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `2797e688` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `af687f46` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `06d0dd2b` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `1ea6645e` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `c6f37964` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `435ee888` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 5 | `56ebf4be` | ToolsMenuView.ButtonListScreen | Tools | focus=4 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 6 | `d8b665dc` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 6 | `f13faa11` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=top | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 6 | `70a6d338` | PSBTSeedCannotSignView.LargeIconSt | Seed Can't Sign | focus=0 | Select a different seed | PSBTSeedCannotSignView.LargeIconStatusScreen.list |
| 6 | `37a69c5e` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `4933ac73` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `0a37e2c6` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=0 | Continue | PSBTWarningView.WarningScreen.list |
| 6 | `72a1aec2` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=0 | Continue | PSBTWarningView.DireWarningScreen.list |
| 6 | `395b1b9d` | SeedAddPassphraseExitDialogView.Wa | Discard passphrase? | focus=0 | Edit passphrase, Discard passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 6 | `975a44e8` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `7dc94235` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `15be1034` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `07b98872` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `109fad01` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `f3bc734e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `6e13b77e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `9a705d39` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `72167347` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `8e7bc9d5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `80df1874` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `6b671336` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `15435df8` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `cd5f4032` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=0 | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 6 | `79743e64` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=2 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `2a344f08` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=1 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `a213bacc` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=top | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `bfab1108` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0bce4f28` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `61a58660` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `50c7a3f6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7b1fb19d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3289155f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ad2bdf6d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `742434a0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7cb555e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `99f9db3a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f4d193fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d1a007b4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f1fb9efd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `aa485eb0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `98143033` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `434afaa1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `da28f72d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b51eadfc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fa8bc7c6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6a5b7478` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b2eae829` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b50f1569` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `789171b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `dd59742d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3e0bee9b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3c247d7f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f058f52b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9bdc5c7b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a7b43ae2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `19f47ffa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f7ec9651` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `dfd5ed3b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7468fa96` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `998f0e01` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `16550afd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3e289cc3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `bbf6db0e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `398c7312` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f9220a76` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `abf24a38` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `17a6d8a5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `893b3343` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2284a658` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `487693fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `60d7c81d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `82825d37` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4f7049cf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `55e7e885` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8d1fc574` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0ace0ed3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `278fd449` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a390ae03` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6a9ce2a2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f84a510b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `5e233ed8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `72331259` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9b2b69ef` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c6d0ed6b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `261afa36` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8c513549` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8b176fb7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a7facac8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ea7b45bf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2496f860` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ad2faacf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d019489c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e6260f2b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `eadcfc1f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d6bdff09` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c52e88e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e26685c9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0d0d996a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4527d6c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f934f454` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7cbac993` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `bbf89d51` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e66c6e67` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `cbee4c20` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b9bf7178` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6ba736e2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c24d1572` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7cf3e8bb` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `36583064` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4305fa2d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9edce4d8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b538cb3e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f5eb0b90` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7efb5e82` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `febc9cd0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `007c6eb0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ba261f87` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `915cc176` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4ce23f16` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a4b6410b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3e3030b1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `91d6a65c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `cf62d80a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `00cc84a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c4825a17` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d22d3153` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `72bff6b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2a37987e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c989e534` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4526b59b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4099780a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fb26edc5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9c8c47d7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0006e797` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `be871235` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b060d313` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b176c51b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ec13f912` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c467fd88` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8f0241a1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8f6fd38c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ee2d9095` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8b8e4591` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `924bd9e9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8bbe95b1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `73cac20c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9b3dbce4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e7d54b18` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a10cb920` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `cf83f49a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `57dfdf56` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ad1ae6a3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2a8d875c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fbf65049` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `332663c9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `86e06cfc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fc404099` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `5a9c3f9c` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `54559154` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `4a40dc72` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `477c3687` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `029d710c` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `cdfc12b5` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `faa43424` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `1f3b02f3` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=1 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 6 | `0d39e8eb` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=top | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 6 | `453c202f` | SeedTranscribeSeedQRWarningView.Di | Caution | SeedQR is your private key | I understand | SeedTranscribeSeedQRWarningView.DireWarningScreen.list |
| 6 | `aa73ed91` | SeedWordsView.SeedWordsScreen | Seed Words: 1/3 | focus=0 | Next | SeedWordsView.SeedWordsScreen.list |
| 6 | `e71e949b` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=to | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 6 | `33834667` | SettingsMenuView.ButtonListScreen | Settings | focus=5 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 6 | `db6dd9d2` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `94fffb78` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `33e1dcc7` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1q...4nqap8, 1:bcrt1q...2xz3l0, 2:bcrt1q...4xaqj5, 3:bcrt1q...sr | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `0ec8bf05` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `ae89ca8b` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `4a0b3c0a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `dd2d2ee6` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1q...63qwap, 1:bcrt1q...r0p4xf, 2:bcrt1q...zrnfmv, 3:bcrt1q...aa | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `e327b6a8` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `96119723` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `635d5ebf` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `2f1fbffb` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `6cb77d03` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `a7f9c75e` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `2f7f0e2d` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `b2ad3308` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `be20fc37` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `61f39061` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor=DEL typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `ab37a1d2` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `105ef3df` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `46e7cb41` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `8abaabb0` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `feb46aff` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `eed67782` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `695dd13d` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `91fab049` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `ab1f6248` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `c55492fc` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor=DEL typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `59e50783` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `b4667065` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `50545d23` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `1265b264` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `851e12c7` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `77ba4fd0` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `cc4ca04e` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `9621b8fa` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `adad87f6` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 6 | `1490d3a8` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 7 | `cf0bc331` | PSBTMathView.PSBTMathScreen | Transaction Math | focus=0 | Review recipients | PSBTMathView.PSBTMathScreen.list |
| 7 | `7365c9d1` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 7 | `373b1453` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 7 | `d615a641` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=top | Continue | PSBTWarningView.WarningScreen.list |
| 7 | `85496400` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=top | Continue | PSBTWarningView.DireWarningScreen.list |
| 7 | `e69a8652` | SeedAddPassphraseExitDialogView.Wa | Discard passphrase? | focus=1 | Edit passphrase, Discard passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 7 | `03964b8c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@#;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `7f6ce89d` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[] | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `dd8c07b6` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[];foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `72ddb7af` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `4daa2ddd` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `2d3b0503` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `4200fde2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `ffcdf9c5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `25feaf79` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `2ea30a99` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `633d739a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `b58d9108` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `313ff86f` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `9b8a7794` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `5e7f6918` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `888cea50` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `dfbf3c00` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `855cddc7` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `99587e44` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `179d5748` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `75eb30f6` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=1 | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 7 | `1713b2a0` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=top | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 7 | `971b6674` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=2 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 7 | `6cf4b26b` | SeedExportXpubWarningView.WarningS | Caution | Privacy Leak!; focus=0 | I understand | SeedExportXpubWarningView.WarningScreen.list |
| 7 | `db4bcaad` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a328c73b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7d71d89b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `39c9ace9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9d11a2e4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9e920b0a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `527ce27e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7c96b8e3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `3f5f253f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1f6815e1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `57e266c1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `baa973ab` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `50f0f23d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `788ef3bc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `92dd357d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `176390d3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `476c8af2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e9d71429` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7722991d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ad75a736` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ef23bd67` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `697db862` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ae6baf3e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `80bf0b1a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7076215b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1f07cbc9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c2bd66ab` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6be11f12` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `506743ae` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `eb8d924a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `42dcc12c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c8b363da` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `897e841d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `30ec328d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `adc1f451` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2634414c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b66d360d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `eff8ec58` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f01c67b6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0370819b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `821ca36e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `599cfd40` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `47660416` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `8dff94d8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `61a314c6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `34d21b0a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9fe464c7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e49cff27` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `08adf3f0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0c8e8ef1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `676e1ea2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `905eba6a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e2d4e296` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1ee41b3e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `dd40505b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `062e394f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `42bc25f9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `585f4d80` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `fd288808` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9b31c454` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d45aa318` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5dceef19` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e9cabf0b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6a84245b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `3270fc03` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0932f121` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `56506300` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f127a281` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `10ebbc7f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `114b51b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a5796eff` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b41532c3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e1dcd732` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7eb7b85a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6517d547` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `53d9b87c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d5111a22` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5711e824` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a8b711c5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1c701873` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2284ef0d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ca5ad8bd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `8f096b6a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5b80529f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `4a42ed91` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `90d12762` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f491ce17` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `712c9fc0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `12f2d6b7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1986c884` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `4d85bd3f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `26729100` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `54a63bf9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `60cc6636` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `48feab05` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `91c4a554` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `95f0a8bf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d9f9d885` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e988f4a5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9ee52a5d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `328d9222` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e64dcaac` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `20d8404f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `356a3631` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f70a7855` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `36c57202` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `652dbe2b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `16489dc7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a7781825` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `56990028` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `844edae9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `64a852ba` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d11e774e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ae2e9e30` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f6040f9c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ca5502a7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `db952e3d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `be4d3fd9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5ebe90a5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5ed184cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a743b54e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `90677241` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e88626b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d21d5d46` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0f1f3151` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `dc468bdc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b61ee2c9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1cbd3fcf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `05fa1f80` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `4a0dfa6d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ea57055e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c6d9f978` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d36f5ec9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `444cef05` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `069d1873` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `96d519ec` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6aeb41d8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `627d47d3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `86bcd811` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0b268f0e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `15a7888f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `dfd4e069` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c2bc2095` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `294beb78` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a124b62a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2cc81750` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `db2ed718` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `950acb93` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0e95f724` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `cdf81c46` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b9f79d01` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1cc162df` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `502cf89e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ff855cf8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `eebd7b14` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `03a26e7a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `43373865` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `3448be01` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6269ef55` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `af75944d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `af8bb930` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `3c67721e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `97e26eb5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d61699d6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7b3797d9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `3c5598e5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `4fc359a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ed54a280` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `02d7634f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `548bc664` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d894d213` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c74a871b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d758eea1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `89e373de` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2917df91` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9144d89a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `bbfce27c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `77097633` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `654a70b9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f2afcdb8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a3c86376` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f467f575` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2c68f298` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `4a280ea1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `25e7e478` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `19f28cd5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `36093109` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ce8cb465` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ca20eab7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `33d8877a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ce45d7e0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `29ad0973` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `09829030` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `41cec37f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `28b3e59d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `72b45199` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1b722bff` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `40ae3d6a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e814307b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `da50ff74` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6238a8e7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `63e5867a` | SeedOptionsView.SeedOptionsScreen | 03ea5237 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `f5c2f545` | SeedOptionsView.SeedOptionsScreen | 244c267a | focus=4 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `f1935b52` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `27c1c879` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=4 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `cb5c2a14` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `7a877f9d` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `0ed119b4` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `dd237681` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `9b1a0841` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `4273981a` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `f52cbd28` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `039138b3` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `b2cb459a` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `e9b7ce1e` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `e4fd5ca8` | SeedTranscribeSeedQRWarningView.Di | Caution | SeedQR is your private key | I understand | SeedTranscribeSeedQRWarningView.DireWarningScreen.list |
| 7 | `0b2064e0` | SeedTranscribeSeedQRWholeQRView.Se | Transcribe SeedQR | focus=0 | Begin 25x25 | SeedTranscribeSeedQRWholeQRView.SeedTranscribeSeedQRWholeQRScreen.list |
| 7 | `e1b9671a` | SeedWordsView.SeedWordsScreen | Seed Words: 1/3 | focus=top | Next | SeedWordsView.SeedWordsScreen.list |
| 7 | `51bbbc6e` | SeedWordsView.SeedWordsScreen | Seed Words: 2/3 | focus=0 | Next | SeedWordsView.SeedWordsScreen.list |
| 7 | `06ac024c` | SettingsMenuView.ButtonListScreen | Settings | focus=6 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 7 | `a5a8b154` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `f0380f7b` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `4ef98cda` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `76db2371` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:bcrt1q...u4hnkz, 11:bcrt1q...406za4, 12:bcrt1q...ksnpln, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `586ea117` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `9a86b9f7` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `44d3d24c` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:bcrt1q...4nqap8, 1:bcrt1q...2xz3l0, 2:bcrt1q...4xaqj5, 3:bcrt1q...sr | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `39f7184f` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `698d9703` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `c3374f7c` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `447df7b1` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:bcrt1q...4nqap8, 1:bcrt1q...2xz3l0, 2:bcrt1q...4xaqj5, 3:bcrt1q...sr | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `29074550` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `92081944` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `20585106` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `97e6d449` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `77780d2d` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:bcrt1q...ene05q, 11:bcrt1q...lklwkl, 12:bcrt1q...9xlxc5, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `47836a0a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `f6fefb05` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `59a11b46` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:bcrt1q...63qwap, 1:bcrt1q...r0p4xf, 2:bcrt1q...zrnfmv, 3:bcrt1q...aa | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `a5cc2327` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `d59a0cef` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `29fe538c` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `728b4527` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:bcrt1q...63qwap, 1:bcrt1q...r0p4xf, 2:bcrt1q...zrnfmv, 3:bcrt1q...aa | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `f2ff5897` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `8f923163` | ToolsAddressExplorerAddressView.QR |  | any button: back; UP/DOWN: |  | ToolsAddressExplorerAddressView.QRDisplayScreen.qr |
| 7 | `b58f0087` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor=DEL typed=0;focus=t | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `85662720` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor=DEL typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `8a172e69` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `edbd745e` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `6f7ca188` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=2;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `70c86184` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=3 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `c611a785` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `e0aa72a4` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `c740d4df` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `494bfe30` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `2e5c255d` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `dfb5d25e` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor=DEL typed=0;focus=t | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `364a1a66` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor=DEL typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `b5c885d1` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `984a602c` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `620aa5fc` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=2;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `69e71f35` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=3 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `70ed2c32` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `8034d57a` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `d5d3ffd7` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `68be8467` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `dd174236` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=2 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `e967a98a` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 8 | `8f0e43ff` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `30a8494c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d7bca40d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7b5026d5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f226eaaa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `4b55467c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `785e205d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f0058d19` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d9d98ec9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `98e88d20` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9088fe5e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `df7254da` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7eb25538` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b578b22b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `273fcd9e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `c1db5045` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `555793b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d2b4b005` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `fd0996ce` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `82ce7a23` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `bc533838` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `dc10ad58` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `12b8545e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `5ed876e5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b84aeae0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e2186adc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `24571f62` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `71e78592` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a80fecaa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `cbe0a8c5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `03dd0488` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `922c33cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `18713ba8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f8ffe7c3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `78c0a217` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `493f972b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a3fbfda1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f9fcbd8b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `0305d2de` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9fb1dbe5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `07f69b8d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `254760d3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b4f175f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `6e1f9b8f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `93cada5e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9b9871d2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f34f0aa9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `5de08b57` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a3bb49a2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e1f6fd04` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `6cd580f8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d8b64b33` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b7b03c27` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `49ef5a64` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `50e22636` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `32624f15` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `38915264` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f3505acc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `09662ab3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b95c0118` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a5cf3666` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7bc7958e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `254846d6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f5481918` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `986c14c5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e64c5118` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b41fe970` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9581868c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `20f66096` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `6a5915e6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `c7d1a6c4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `db1d755f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `4704ad95` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `5e8dfbf3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `06d67677` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `53a7975e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e83daa31` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `0d2b5689` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9ec609fa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `40c12c9b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d5b9af46` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `20f63b24` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `083f9eb6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a42da7b5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `fced6f27` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `07726475` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `54174826` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `169a43ac` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `5e88f542` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `04ab4ec8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `116a95e6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9c12e030` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b614f93a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `2a9897bc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `8f7ce0b1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `daeecb87` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `1bbccba7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7fb41a65` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `6b49fab3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `07099816` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `10c2ec9a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `4eaf5d68` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7bd10566` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `cc60a5d1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f5a5f7b5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `63afe435` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d624cf1c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `82cf0b9a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `6e30b3b6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `920a1380` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e77bb960` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7d826a5d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `23a1f3de` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `db66b07f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `769286fa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f51f7a8e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7b515c3a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `dd98cdf4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `427d34a5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `41c91691` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7ac25bfa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9206405b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `32d21de5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d326c6ac` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `56618b78` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7e149a89` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `222b0081` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `b3e57d25` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d055f439` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `eef94b64` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `089adb92` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `e7fca935` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d3243ce3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `99da9ff0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #4 | 3 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `c49f3561` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #4 | 3 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |

## Edges that are not a transition (14)

| from | input | outcome | error |
|---|---|---|---|
| `48cc7efa` | click:Restart | ended |  |
| `48cc7efa` | click:Power off | ended |  |
| `48cc7efa` | button:PRESS | ended |  |
| `48cc7efa` | button:KEY1 | ended |  |
| `48cc7efa` | button:KEY2 | ended |  |
| `48cc7efa` | button:KEY3 | ended |  |
| `fd60b68f` | click:Restart | ended |  |
| `fd60b68f` | click:Power off | ended |  |
| `bdaed12d` | click:Restart | ended |  |
| `bdaed12d` | click:Power off | ended |  |
| `bdaed12d` | button:PRESS | ended |  |
| `bdaed12d` | button:KEY1 | ended |  |
| `bdaed12d` | button:KEY2 | ended |  |
| `bdaed12d` | button:KEY3 | ended |  |

## Hypothesis edges (70)

Frames: `` — sha256 `621470519ce5ef01` (frames.json beside this report).

| frame | tried | ok | refused | other | what the oracle answered (first two) |
|---|---|---|---|---|---|
| F1-wpkh | 9 | 9 | 0 | 0 |  |
| F2-other | 9 | 9 | 0 | 0 |  |
| F3-garbage | 10 | 10 | 0 | 0 |  |
| F4-highfee | 1 | 1 | 0 | 0 |  |
| F4-no-utxo | 1 | 1 | 0 | 0 |  |
| F5-truncated | 1 | 1 | 0 | 0 |  |
| F6-policy | 8 | 8 | 0 | 0 |  |
| F7-compact | 1 | 1 | 0 | 0 |  |
| F7-seedqr | 9 | 9 | 0 | 0 |  |
| F7-seedqr-other | 1 | 1 | 0 | 0 |  |
| F8-signmessage | 8 | 8 | 0 | 0 |  |
| F9-words | 6 | 6 | 0 | 0 |  |
| F9-words-other | 6 | 6 | 0 | 0 |  |
