# Exploration of python

Command: `/home/runner/work/work/ss-venv/bin/python /home/runner/work/tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner /home/runner/work/work/upstreams/seedsigner`

- states: **451** (depth reached 6, unexpanded 115, terminal 2)
- screens (a state symbol and its title, once): **60**
- edges tried: **2528** in 3072 boots, 721.3 s
- by outcome: ok 2514, ended 14
- two recordings: 451 states verified, 0 drift
- stopped by: budget

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `2516e9a1` | ScanPSBTView.ScanScreen | Scan Transaction |  |  | ScanPSBTView.ScanScreen.screen |
| 1 | `e020c972` | MainMenuView.MainMenuScreen | Home | focus=0 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 1 | `a5c8098d` | PSBTMissingInputUtxoView.WarningSc | Transaction Problem | focus=0 | Discard transaction | PSBTMissingInputUtxoView.WarningScreen.list |
| 1 | `6484e8d5` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 1 | `16015a28` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 1 | `3b269931` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 1 | `f1317395` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=0 | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 2 | `0c211c9e` | MainMenuView.MainMenuScreen | Home | focus=1 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 2 | `78648d12` | MainMenuView.MainMenuScreen | Home | focus=2 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 2 | `ddb76955` | MainMenuView.MainMenuScreen | Home | focus=top | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 2 | `d8b665dc` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 2 | `f13faa11` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=top | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 2 | `70a6d338` | PSBTSeedCannotSignView.LargeIconSt | Seed Can't Sign | focus=0 | Select a different seed | PSBTSeedCannotSignView.LargeIconStatusScreen.list |
| 2 | `37a69c5e` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 2 | `4933ac73` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 2 | `0a37e2c6` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=0 | Continue | PSBTWarningView.WarningScreen.list |
| 2 | `72a1aec2` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=0 | Continue | PSBTWarningView.DireWarningScreen.list |
| 2 | `9a5f0f20` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=top | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 2 | `87aaed6c` | ScanSeedQRView.ScanScreen | Scan SeedQR |  |  | ScanSeedQRView.ScanScreen.screen |
| 2 | `5ea4fb19` | ScanView.ScanScreen | Scan a QR code |  |  | ScanView.ScanScreen.screen |
| 2 | `a2aa57cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 2 | `30549dea` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 2 | `87ff2c28` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=0 | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 2 | `43dfd023` | SettingsMenuView.ButtonListScreen | Settings | focus=0 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 2 | `eb6e2190` | ToolsMenuView.ButtonListScreen | Tools | focus=0 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 3 | `09c39670` | DonateView.DonateScreen | Donate |  |  | DonateView.DonateScreen.plain |
| 3 | `9f0c2739` | IOTestView.IOTestScreen | I/O Test |  |  | IOTestView.IOTestScreen.plain |
| 3 | `fee08f69` | LoadSeedView.ButtonListScreen | Load a Seed | focus=0 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 3 | `9a980545` | LocaleSelectionView.SettingsEntryU | Settings | focus=0 | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `e3cdd022` | MainMenuView.MainMenuScreen | Home | focus=3 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 3 | `cf0bc331` | PSBTMathView.PSBTMathScreen | Transaction Math | focus=0 | Review recipients | PSBTMathView.PSBTMathScreen.list |
| 3 | `7365c9d1` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 3 | `373b1453` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 3 | `d615a641` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=top | Continue | PSBTWarningView.WarningScreen.list |
| 3 | `85496400` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=top | Continue | PSBTWarningView.DireWarningScreen.list |
| 3 | `48cc7efa` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=0 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 3 | `7be9e31a` | ScanAddressView.ScanScreen | Scan address QR |  |  | ScanAddressView.ScanScreen.screen |
| 3 | `628fd7d5` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 3 | `8e127fc3` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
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
| 3 | `d7dc086e` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 3 | `e8f3a542` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=1 | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 3 | `8b72047a` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=top | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 3 | `3c271865` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `c814d6b3` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 3 | `841f54be` | SettingsMenuView.ButtonListScreen | Advanced | focus=0 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 3 | `02ab0387` | SettingsMenuView.ButtonListScreen | Settings | focus=1 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 3 | `81b1dfd1` | SettingsMenuView.ButtonListScreen | Settings | focus=top | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 3 | `8d4b80ca` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=0 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 3 | `9a1b0667` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=0 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 3 | `e402c55f` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 3 | `9df91d58` | ToolsMenuView.ButtonListScreen | Tools | focus=1 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 3 | `17feec55` | ToolsMenuView.ButtonListScreen | Tools | focus=top | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 3 | `d4bda91b` | VersionView.VersionScreen | Version |  |  | VersionView.VersionScreen.plain |
| 4 | `04771b9c` | DonateView.DonateScreen | Donate | focus=top |  | DonateView.DonateScreen.plain |
| 4 | `6f377ffc` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `f2ae426e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `a9a14535` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `a9558aec` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 4 | `93b65d89` | LoadSeedView.ButtonListScreen | Load a Seed | focus=1 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 4 | `78ef46ee` | LoadSeedView.ButtonListScreen | Load a Seed | focus=top | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 4 | `3951aed9` | LocaleSelectionView.SettingsEntryU | Settings | focus=top | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `e5e9711d` | PSBTAddressDetailsView.PSBTAddress | Will Send | focus=0 | Next | PSBTAddressDetailsView.PSBTAddressDetailsScreen.list |
| 4 | `c0a6bc98` | PSBTMathView.PSBTMathScreen | Transaction Math | focus=top | Review recipients | PSBTMathView.PSBTMathScreen.list |
| 4 | `c39d6862` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 4 | `6ae0b585` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `008d12d3` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=3 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `2e1adacd` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `d1f4ed17` | PowerOffView.PowerOffNotRequiredSc | Just Unplug It |  |  | PowerOffView.PowerOffNotRequiredScreen.plain |
| 4 | `bdaed12d` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=1 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 4 | `fd60b68f` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=top | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 4 | `7c81ed35` | RestartView.ResetScreen | Restarting |  |  | RestartView.ResetScreen.plain |
| 4 | `7dbc3304` | ScanWalletDescriptorView.ScanScree | Scan descriptor |  |  | ScanWalletDescriptorView.ScanScreen.screen |
| 4 | `51e3e1c9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `fa63885b` | SeedBackupView.ButtonListScreen | Backup Seed | focus=0 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 4 | `8d64c960` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 4 | `7e1ec179` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=0 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 4 | `e62d6ba0` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=0 | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 4 | `bd7e977d` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 4 | `0cfec5de` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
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
| 4 | `fcb5823c` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `1ca5e68b` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `f2ddf48d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `b4611d80` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `14c4b05c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `92119144` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `0dd7c748` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `dd18dffd` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `bad7402f` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `7bf3a23e` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `b67a6305` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `cdd5c9bb` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `d9181243` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `944a535c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `737e5b18` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `160e099e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `863ee419` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `0c4d10ac` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `a9874c5e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `eaddfa26` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `174bd408` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `cb352d98` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `0eb2524a` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `85f9bf2c` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `99b43c44` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 4 | `1d0db5f8` | SettingsMenuView.ButtonListScreen | Advanced | focus=1 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `ba8db9ad` | SettingsMenuView.ButtonListScreen | Advanced | focus=top | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 4 | `f8c75a9d` | SettingsMenuView.ButtonListScreen | Hardware | focus=0 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 4 | `e0679dd3` | SettingsMenuView.ButtonListScreen | Settings | focus=2 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 4 | `a50d52a6` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=1 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 4 | `28f39cb1` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=top | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 4 | `a7651be9` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=1 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 4 | `85ba2619` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=top | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 4 | `176eb919` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=0 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 4 | `1b45eab7` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 4 | `adb2395c` | ToolsMenuView.ButtonListScreen | Tools | focus=2 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 4 | `f050a6d7` | VersionView.VersionScreen | Version | focus=top |  | VersionView.VersionScreen.plain |
| 5 | `d00a36b3` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 5 | `d282849c` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 5 | `74852445` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 5 | `d0651f3e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `eb997ddd` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `28d5e5e0` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `1f834e19` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 5 | `12a0687c` | LoadSeedView.ButtonListScreen | Load a Seed | focus=2 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 5 | `4e914d92` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=0 | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 5 | `b2349809` | PSBTAddressDetailsView.PSBTAddress | Will Send | focus=top | Next | PSBTAddressDetailsView.PSBTAddressDetailsScreen.list |
| 5 | `d881b496` | PSBTFinalizeView.PSBTFinalizeScree | Sign Transaction | focus=0 | Approve transaction | PSBTFinalizeView.PSBTFinalizeScreen.list |
| 5 | `d02a7478` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 5 | `62a4343e` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=0 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 5 | `854b879c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `b21a6398` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `95441d24` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `0de876f2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `49016abd` | SeedBackupView.ButtonListScreen | Backup Seed | focus=1 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 5 | `482ea827` | SeedBackupView.ButtonListScreen | Backup Seed | focus=top | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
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
| 5 | `f6990b28` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `034c88e9` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=0 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 5 | `dc6908a9` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=0 | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 5 | `33356b95` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `be3c77a5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `a8e7f2b5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `ea392da6` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `b811400b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `dfd60f0d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `b6b7804b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `9ec37951` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `e3d9ce8e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `5078aeb1` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `32714bb3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `bd1729e8` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `6804ad4b` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `c08fdda6` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `c1988800` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `d7299358` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `2ce18dfe` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `3af0ebea` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `a1b859c3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `26b07baf` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `45c1c21f` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `78f8738a` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `11a810bf` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `ffd1cd16` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `1b2a0358` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `f14138a2` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `2a6c18e4` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `64a8612e` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `f71bd75d` | SettingsEntryUpdateSelectionView.S | Settings | focus=4 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `c5c2b3de` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `7c8fe848` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `b54a897b` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `848ed687` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `81fd8589` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `98c372d2` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `d2bb2d20` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `55a87a17` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `4cd80171` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `226b618e` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `e3a2fe98` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `2027dc74` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `18cdf3ec` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `c301cb0f` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `2ef6cdd5` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `386042b0` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `68a201d1` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `f28e8d03` | SettingsMenuView.ButtonListScreen | Advanced | focus=10 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `70ffe43e` | SettingsMenuView.ButtonListScreen | Advanced | focus=11 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `29af2a9d` | SettingsMenuView.ButtonListScreen | Advanced | focus=12 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `850d251d` | SettingsMenuView.ButtonListScreen | Advanced | focus=13 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `4c33eeba` | SettingsMenuView.ButtonListScreen | Advanced | focus=14 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `56dfc8ef` | SettingsMenuView.ButtonListScreen | Advanced | focus=15 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `1d300299` | SettingsMenuView.ButtonListScreen | Advanced | focus=16 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `4c463464` | SettingsMenuView.ButtonListScreen | Advanced | focus=2 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `ec31f47e` | SettingsMenuView.ButtonListScreen | Advanced | focus=5 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `528b601b` | SettingsMenuView.ButtonListScreen | Advanced | focus=6 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `725eb771` | SettingsMenuView.ButtonListScreen | Advanced | focus=7 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `e437b230` | SettingsMenuView.ButtonListScreen | Advanced | focus=8 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `819e69d6` | SettingsMenuView.ButtonListScreen | Advanced | focus=9 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `534f4196` | SettingsMenuView.ButtonListScreen | Hardware | focus=1 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 5 | `e750a00a` | SettingsMenuView.ButtonListScreen | Hardware | focus=top | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 5 | `85d5a4f7` | SettingsMenuView.ButtonListScreen | Settings | focus=3 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 5 | `66c5367f` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `a5f067b3` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `393fe68c` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 5 | `94761363` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=2 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 5 | `0f340069` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `11d0de25` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 5 | `fbf4ce0b` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=1 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 5 | `349f3865` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=top | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 5 | `8438dc78` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 5 | `a9c606b3` | ToolsMenuView.ButtonListScreen | Tools | focus=3 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 6 | `ebd44235` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 6 | `774e2839` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 6 | `ec84d3e9` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 6 | `44a36edc` | LoadSeedView.ButtonListScreen | Load a Seed | focus=3 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 6 | `0f2832fd` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=top | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 6 | `771f7255` | PSBTFinalizeView.PSBTFinalizeScree | Sign Transaction | focus=top | Approve transaction | PSBTFinalizeView.PSBTFinalizeScreen.list |
| 6 | `cda1c079` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=3 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `fc8468f1` | PSBTSignedQRDisplayView.QRDisplayS |  | any button: back; UP/DOWN: |  | PSBTSignedQRDisplayView.QRDisplayScreen.qr |
| 6 | `dd34489a` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=1 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 6 | `81848aa5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `be7ce033` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `bc3bdbc0` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `6b044f43` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `d56d9b04` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `073a7c27` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `187fa783` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `6899d04a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `cd5f4032` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=0 | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 6 | `79743e64` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=2 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `2a344f08` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=1 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `a213bacc` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=top | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 6 | `bfab1108` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0bce4f28` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `61a58660` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `50c7a3f6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3289155f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ad2bdf6d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `742434a0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7cb555e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f4d193fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d1a007b4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `aa485eb0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `98143033` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `434afaa1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fa8bc7c6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `dd59742d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3e0bee9b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f058f52b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9bdc5c7b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a7b43ae2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `19f47ffa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f7ec9651` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `dfd5ed3b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7468fa96` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `998f0e01` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `3e289cc3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0ace0ed3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `278fd449` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a390ae03` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6a9ce2a2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `5e233ed8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `72331259` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9b2b69ef` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c6d0ed6b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8c513549` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8b176fb7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ea7b45bf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2496f860` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ad2faacf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `eadcfc1f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4527d6c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `f934f454` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `bbf89d51` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e66c6e67` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `cbee4c20` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b9bf7178` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6ba736e2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c24d1572` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `7cf3e8bb` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `36583064` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9edce4d8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d22d3153` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `72bff6b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2a37987e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c989e534` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4526b59b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `4099780a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `fb26edc5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0006e797` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `be871235` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b060d313` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b176c51b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ec13f912` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c467fd88` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8f0241a1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ee2d9095` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8b8e4591` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `cf83f49a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `57dfdf56` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `86e06cfc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #3 | 2 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `54559154` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `73a754ae` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `1f3b02f3` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=1 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 6 | `0d39e8eb` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=top | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 6 | `453c202f` | SeedTranscribeSeedQRWarningView.Di | Caution | SeedQR is your private key | I understand | SeedTranscribeSeedQRWarningView.DireWarningScreen.list |
| 6 | `aa73ed91` | SeedWordsView.SeedWordsScreen | Seed Words: 1/3 | focus=0 | Next | SeedWordsView.SeedWordsScreen.list |
| 6 | `e71e949b` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=to | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 6 | `19bc7054` | SettingsMenuView.ButtonListScreen | Advanced | focus=3 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 6 | `0aba1624` | SettingsMenuView.ButtonListScreen | Advanced | focus=4 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 6 | `85ef09a4` | SettingsMenuView.ButtonListScreen | Settings | focus=4 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 6 | `db6dd9d2` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `94fffb78` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `0ec8bf05` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `ae89ca8b` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `4a0b3c0a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `e327b6a8` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `8c76e134` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `96119723` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `635d5ebf` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `2f1fbffb` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `a7f9c75e` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `2f7f0e2d` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `b2ad3308` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 6 | `66554777` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=3 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 6 | `435ee888` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |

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

## Hypothesis edges (56)

Frames: `` — sha256 `621470519ce5ef01` (frames.json beside this report).

| frame | tried | ok | refused | other | what the oracle answered (first two) |
|---|---|---|---|---|---|
| F1-wpkh | 7 | 7 | 0 | 0 |  |
| F2-other | 7 | 7 | 0 | 0 |  |
| F3-garbage | 8 | 8 | 0 | 0 |  |
| F4-highfee | 5 | 5 | 0 | 0 |  |
| F4-no-utxo | 5 | 5 | 0 | 0 |  |
| F5-truncated | 5 | 5 | 0 | 0 |  |
| F6-policy | 2 | 2 | 0 | 0 |  |
| F7-compact | 1 | 1 | 0 | 0 |  |
| F7-seedqr | 3 | 3 | 0 | 0 |  |
| F7-seedqr-other | 1 | 1 | 0 | 0 |  |
| F8-signmessage | 2 | 2 | 0 | 0 |  |
| F9-words | 5 | 5 | 0 | 0 |  |
| F9-words-other | 5 | 5 | 0 | 0 |  |
