# Exploration of python

Command: `/home/runner/work/work/ss-venv/bin/python /home/runner/work/tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner /home/runner/work/work/upstreams/seedsigner`

- states: **750** (depth reached 8, unexpanded 132, terminal 2)
- screens (a state symbol and its title, once): **87**
- edges tried: **6458** in 7297 boots, 1690.0 s
- by outcome: ok 6444, ended 14
- two recordings: 750 states verified, 0 drift
- stopped by: budget

## States

| depth | state | upstream state | title | note | controls | symbol |
|---|---|---|---|---|---|---|
| 0 | `8e127fc3` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 1 | `51e3e1c9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 1 | `0cfec5de` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 1 | `d7dc086e` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 2 | `2516e9a1` | ScanPSBTView.ScanScreen | Scan Transaction |  |  | ScanPSBTView.ScanScreen.screen |
| 2 | `62a4343e` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=0 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 2 | `854b879c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 2 | `b21a6398` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 2 | `95441d24` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 2 | `0de876f2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 2 | `fa63885b` | SeedBackupView.ButtonListScreen | Backup Seed | focus=0 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 2 | `8d64c960` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 2 | `7e1ec179` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=0 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 2 | `e62d6ba0` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=0 | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 2 | `fcb5823c` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 2 | `1ca5e68b` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 3 | `e020c972` | MainMenuView.MainMenuScreen | Home | focus=0 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 3 | `a5c8098d` | PSBTMissingInputUtxoView.WarningSc | Transaction Problem | focus=0 | Discard transaction | PSBTMissingInputUtxoView.WarningScreen.list |
| 3 | `6484e8d5` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 3 | `16015a28` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 3 | `3b269931` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 3 | `f1317395` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=0 | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 3 | `dd34489a` | SeedAddPassphraseExitDialogView.Wa | Skip passphrase? | focus=1 | Edit passphrase, Skip passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 3 | `81848aa5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `be7ce033` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `bc3bdbc0` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `6b044f43` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `d56d9b04` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `073a7c27` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `187fa783` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `6899d04a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 3 | `49016abd` | SeedBackupView.ButtonListScreen | Backup Seed | focus=1 | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 3 | `482ea827` | SeedBackupView.ButtonListScreen | Backup Seed | focus=top | View seed words, Export as SeedQR | SeedBackupView.ButtonListScreen.list |
| 3 | `883988d3` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 3 | `31aefa38` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=1 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 3 | `00c47430` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=top | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 3 | `3267e0a7` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=0 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 3 | `aa80c45e` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=1 | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 3 | `c54ed45b` | SeedExportXpubSigTypeView.ButtonLi | Export Xpub | focus=top | Single Sig, Multisig | SeedExportXpubSigTypeView.ButtonListScreen.list |
| 3 | `f6990b28` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 3 | `73a754ae` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 3 | `034c88e9` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=0 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 3 | `dc6908a9` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=0 | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 3 | `66c5367f` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 3 | `a5f067b3` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 3 | `393fe68c` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `0c211c9e` | MainMenuView.MainMenuScreen | Home | focus=1 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 4 | `78648d12` | MainMenuView.MainMenuScreen | Home | focus=2 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 4 | `ddb76955` | MainMenuView.MainMenuScreen | Home | focus=top | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 4 | `d8b665dc` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 4 | `f13faa11` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=top | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 4 | `70a6d338` | PSBTSeedCannotSignView.LargeIconSt | Seed Can't Sign | focus=0 | Select a different seed | PSBTSeedCannotSignView.LargeIconStatusScreen.list |
| 4 | `37a69c5e` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `4933ac73` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 4 | `0a37e2c6` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=0 | Continue | PSBTWarningView.WarningScreen.list |
| 4 | `72a1aec2` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=0 | Continue | PSBTWarningView.DireWarningScreen.list |
| 4 | `9a5f0f20` | ScanInvalidQRTypeView.WarningScree | Error | Unknown QR Type; focus=top | Back to Main Menu | ScanInvalidQRTypeView.WarningScreen.list |
| 4 | `87aaed6c` | ScanSeedQRView.ScanScreen | Scan SeedQR |  |  | ScanSeedQRView.ScanScreen.screen |
| 4 | `5ea4fb19` | ScanView.ScanScreen | Scan a QR code |  |  | ScanView.ScanScreen.screen |
| 4 | `395b1b9d` | SeedAddPassphraseExitDialogView.Wa | Discard passphrase? | focus=0 | Edit passphrase, Discard passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 4 | `975a44e8` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `7dc94235` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `15be1034` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `07b98872` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `109fad01` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `f3bc734e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `6e13b77e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `9a705d39` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `72167347` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `8e7bc9d5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `80df1874` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `6b671336` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `15435df8` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 4 | `cd5f4032` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=0 | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 4 | `79743e64` | SeedExportXpubScriptTypeView.Butto | Address Explorer | focus=2 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 4 | `2a344f08` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=1 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 4 | `a213bacc` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=top | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 4 | `a2aa57cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `30549dea` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 4 | `54559154` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `4a40dc72` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 4 | `477c3687` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 4 | `029d710c` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 4 | `cdfc12b5` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 4 | `faa43424` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 4 | `1f3b02f3` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=1 | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 4 | `0d39e8eb` | SeedTranscribeSeedQRFormatView.See | SeedQR Format | focus=top | Standard: 25x25, Compact: 21x21 | SeedTranscribeSeedQRFormatView.SeedTranscribeSeedQRFormatScreen.list |
| 4 | `453c202f` | SeedTranscribeSeedQRWarningView.Di | Caution | SeedQR is your private key | I understand | SeedTranscribeSeedQRWarningView.DireWarningScreen.list |
| 4 | `aa73ed91` | SeedWordsView.SeedWordsScreen | Seed Words: 1/3 | focus=0 | Next | SeedWordsView.SeedWordsScreen.list |
| 4 | `e71e949b` | SeedWordsWarningView.DireWarningSc | Caution | Classified Info!; focus=to | I understand | SeedWordsWarningView.DireWarningScreen.list |
| 4 | `87ff2c28` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=0 | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 4 | `43dfd023` | SettingsMenuView.ButtonListScreen | Settings | focus=0 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 4 | `db6dd9d2` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `94fffb78` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `0ec8bf05` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `ae89ca8b` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `4a0b3c0a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `e327b6a8` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 4 | `96119723` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `635d5ebf` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `2f1fbffb` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=1 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `a7f9c75e` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `2f7f0e2d` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `b2ad3308` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=top | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 4 | `eb6e2190` | ToolsMenuView.ButtonListScreen | Tools | focus=0 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 5 | `09c39670` | DonateView.DonateScreen | Donate |  |  | DonateView.DonateScreen.plain |
| 5 | `9f0c2739` | IOTestView.IOTestScreen | I/O Test |  |  | IOTestView.IOTestScreen.plain |
| 5 | `fee08f69` | LoadSeedView.ButtonListScreen | Load a Seed | focus=0 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 5 | `9a980545` | LocaleSelectionView.SettingsEntryU | Settings | focus=0 | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `e3cdd022` | MainMenuView.MainMenuScreen | Home | focus=3 | Scan, Seeds, Tools, Settings | MainMenuView.MainMenuScreen.grid |
| 5 | `cf0bc331` | PSBTMathView.PSBTMathScreen | Transaction Math | focus=0 | Review recipients | PSBTMathView.PSBTMathScreen.list |
| 5 | `7365c9d1` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=0 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 5 | `373b1453` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 5 | `d615a641` | PSBTWarningView.WarningScreen | Caution | Full Spend!; focus=top | Continue | PSBTWarningView.WarningScreen.list |
| 5 | `85496400` | PSBTWarningView.DireWarningScreen | Caution | High Fee!; focus=top | Continue | PSBTWarningView.DireWarningScreen.list |
| 5 | `48cc7efa` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=0 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 5 | `7be9e31a` | ScanAddressView.ScanScreen | Scan address QR |  |  | ScanAddressView.ScanScreen.screen |
| 5 | `e69a8652` | SeedAddPassphraseExitDialogView.Wa | Discard passphrase? | focus=1 | Edit passphrase, Discard passphrase | SeedAddPassphraseExitDialogView.WarningScreen.list |
| 5 | `03964b8c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=!@#;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `7f6ce89d` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[] | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `dd8c07b6` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[];foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `72ddb7af` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `4daa2ddd` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `2d3b0503` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `4200fde2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `ffcdf9c5` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `25feaf79` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `2ea30a99` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `633d739a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `b58d9108` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `313ff86f` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `9b8a7794` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `5e7f6918` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `888cea50` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `dfbf3c00` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `855cddc7` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `99587e44` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 5 | `179d5748` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 5 | `75eb30f6` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=1 | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 5 | `1713b2a0` | SeedExportXpubQRFormatView.ButtonL | Xpub QR Format | focus=top | Animated (default), Static | SeedExportXpubQRFormatView.ButtonListScreen.list |
| 5 | `971b6674` | SeedExportXpubScriptTypeView.Butto | Export Xpub | focus=2 | Native Segwit, Nested Segwit, Taproot | SeedExportXpubScriptTypeView.ButtonListScreen.list |
| 5 | `6cf4b26b` | SeedExportXpubWarningView.WarningS | Caution | Privacy Leak!; focus=0 | I understand | SeedExportXpubWarningView.WarningScreen.list |
| 5 | `628fd7d5` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=0 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 5 | `0d6b24f4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `46fd6cbd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `88be7e6c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `5a8da0c4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `3b2ce71f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `7e895f35` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `a6a3ed0a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `8596b3c9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `fff4f4e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `029afb7b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 5 | `63e5867a` | SeedOptionsView.SeedOptionsScreen | 03ea5237 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `f1935b52` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `27c1c879` | SeedOptionsView.SeedOptionsScreen | 73c5da0a | focus=4 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `cb5c2a14` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `7a877f9d` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `0ed119b4` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 5 | `dd237681` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `9b1a0841` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `4273981a` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `f52cbd28` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `039138b3` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `b2cb459a` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `e9b7ce1e` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 5 | `e4fd5ca8` | SeedTranscribeSeedQRWarningView.Di | Caution | SeedQR is your private key | I understand | SeedTranscribeSeedQRWarningView.DireWarningScreen.list |
| 5 | `0b2064e0` | SeedTranscribeSeedQRWholeQRView.Se | Transcribe SeedQR | focus=0 | Begin 25x25 | SeedTranscribeSeedQRWholeQRView.SeedTranscribeSeedQRWholeQRScreen.list |
| 5 | `e1b9671a` | SeedWordsView.SeedWordsScreen | Seed Words: 1/3 | focus=top | Next | SeedWordsView.SeedWordsScreen.list |
| 5 | `51bbbc6e` | SeedWordsView.SeedWordsScreen | Seed Words: 2/3 | focus=0 | Next | SeedWordsView.SeedWordsScreen.list |
| 5 | `e8f3a542` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=1 | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 5 | `8b72047a` | SeedsMenuView.ButtonListScreen | In-Memory Seeds | focus=top | 73c5da0a, Load a seed | SeedsMenuView.ButtonListScreen.list |
| 5 | `3c271865` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `c814d6b3` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 5 | `841f54be` | SettingsMenuView.ButtonListScreen | Advanced | focus=0 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 5 | `02ab0387` | SettingsMenuView.ButtonListScreen | Settings | focus=1 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 5 | `81b1dfd1` | SettingsMenuView.ButtonListScreen | Settings | focus=top | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 5 | `a5a8b154` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `f0380f7b` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `4ef98cda` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `586ea117` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `9a86b9f7` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `39f7184f` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `698d9703` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `c3374f7c` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `29074550` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `92081944` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `20585106` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `97e6d449` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `47836a0a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `f6fefb05` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `a5cc2327` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `d59a0cef` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `29fe538c` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `f2ff5897` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 5 | `8f923163` | ToolsAddressExplorerAddressView.QR |  | any button: back; UP/DOWN: |  | ToolsAddressExplorerAddressView.QRDisplayScreen.qr |
| 5 | `8d4b80ca` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=0 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 5 | `9a1b0667` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=0 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 5 | `e402c55f` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 5 | `9df91d58` | ToolsMenuView.ButtonListScreen | Tools | focus=1 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 5 | `17feec55` | ToolsMenuView.ButtonListScreen | Tools | focus=top | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 5 | `d4bda91b` | VersionView.VersionScreen | Version |  |  | VersionView.VersionScreen.plain |
| 6 | `04771b9c` | DonateView.DonateScreen | Donate | focus=top |  | DonateView.DonateScreen.plain |
| 6 | `6f377ffc` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 6 | `f2ae426e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 6 | `a9a14535` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 6 | `a9558aec` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 6 | `93b65d89` | LoadSeedView.ButtonListScreen | Load a Seed | focus=1 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 6 | `78ef46ee` | LoadSeedView.ButtonListScreen | Load a Seed | focus=top | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 6 | `3951aed9` | LocaleSelectionView.SettingsEntryU | Settings | focus=top | English | LocaleSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `e5e9711d` | PSBTAddressDetailsView.PSBTAddress | Will Send | focus=0 | Next | PSBTAddressDetailsView.PSBTAddressDetailsScreen.list |
| 6 | `c0a6bc98` | PSBTMathView.PSBTMathScreen | Transaction Math | focus=top | Review recipients | PSBTMathView.PSBTMathScreen.list |
| 6 | `c39d6862` | PSBTOverviewView.PSBTOverviewScree | Review Transaction | focus=0 | Review details | PSBTOverviewView.PSBTOverviewScreen.list |
| 6 | `6ae0b585` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=1 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `008d12d3` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=3 | 73c5da0a (?), Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `2e1adacd` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=top | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 6 | `d1f4ed17` | PowerOffView.PowerOffNotRequiredSc | Just Unplug It |  |  | PowerOffView.PowerOffNotRequiredScreen.plain |
| 6 | `bdaed12d` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=1 | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 6 | `fd60b68f` | PowerOptionsView.LargeButtonScreen | Reset / Power | focus=top | Restart, Power off | PowerOptionsView.LargeButtonScreen.grid |
| 6 | `7c81ed35` | RestartView.ResetScreen | Restarting |  |  | RestartView.ResetScreen.plain |
| 6 | `7dbc3304` | ScanWalletDescriptorView.ScanScree | Scan descriptor |  |  | ScanWalletDescriptorView.ScanScreen.screen |
| 6 | `ecc45070` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=*[];foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `66d6817e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `ebfc6072` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `5df712fd` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=abc;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `b6d66fbb` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=!@#;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `a6d15f94` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=*[] | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `dc062364` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=*[];foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `ffcffeab` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `7b0a32e6` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `bcec56c9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `3a9845ee` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `7deec8d7` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `526f9b53` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `d85b2c92` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `4b90ca35` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `a25675d8` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `f2103777` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `37e51f0b` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `beb3d182` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `c2a8666d` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `3901179e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `3731c59e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `6faf1d4b` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 6 | `770d365f` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 6 | `b5dbb8fe` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 6 | `a4cce1d2` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 6 | `2a282c1d` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 6 | `0c52c463` | SeedExportXpubDetailsView.SeedExpo | Xpub Details | focus=0 | Export xpub | SeedExportXpubDetailsView.SeedExportXpubDetailsScreen.list |
| 6 | `0bf0ec98` | SeedExportXpubWarningView.WarningS | Caution | Privacy Leak!; focus=top | I understand | SeedExportXpubWarningView.WarningScreen.list |
| 6 | `bd7e977d` | SeedFinalizeView.SeedFinalizeScree | Finalize Seed | focus=1 | Done, BIP-39 Passphrase | SeedFinalizeView.SeedFinalizeScreen.list |
| 6 | `272e9aae` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `c6cc59e7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `305717fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `1dcff0b7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b853fef7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `6348dd0e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8f9de3d5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b095d221` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b98c9853` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `ec7ccd69` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d83cf610` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `8a0956e9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `d96441ad` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `26cf24f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `075814a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `5e6ae11e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `e3846162` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `659b590c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9f4b53bc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b3b918c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `2d747a71` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `0ac10063` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `00a313f3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `a0ef1c22` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `bb8b2e82` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `b0944107` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `77ee2a6a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `19b7066e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `9f7d5702` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `72d5f818` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `27eccb2a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `94aafaca` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 6 | `bcdcee79` | SeedOptionsView.SeedOptionsScreen | 030abc50 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `6ef0e64f` | SeedOptionsView.SeedOptionsScreen | 03ea5237 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `9680d987` | SeedOptionsView.SeedOptionsScreen | 03ea5237 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `1797d482` | SeedOptionsView.SeedOptionsScreen | 382af2cb | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `1f38abcc` | SeedOptionsView.SeedOptionsScreen | 41b891e9 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `ee6d7665` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `3e19b817` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `a597b6e3` | SeedOptionsView.SeedOptionsScreen | a1ab5c73 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `4c023f94` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `ee86981b` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `1b85f3fc` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 6 | `dd68ca3b` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `3fac346f` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `f2965486` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `b4138927` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `717bc062` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `06803038` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `37caeac6` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `87807a49` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `ccd0a4db` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 6 | `f78ea423` | SeedTranscribeSeedQRWholeQRView.Se | Transcribe SeedQR | focus=top | Begin 25x25 | SeedTranscribeSeedQRWholeQRView.SeedTranscribeSeedQRWholeQRScreen.list |
| 6 | `bf39cb5e` | SeedTranscribeSeedQRZoomedInView.S |  |  |  | SeedTranscribeSeedQRZoomedInView.SeedTranscribeSeedQRZoomedInScreen.screen |
| 6 | `b949e153` | SeedWordsView.SeedWordsScreen | Seed Words: 2/3 | focus=top | Next | SeedWordsView.SeedWordsScreen.list |
| 6 | `100e27a9` | SeedWordsView.SeedWordsScreen | Seed Words: 3/3 | focus=0 | Done | SeedWordsView.SeedWordsScreen.list |
| 6 | `f2ddf48d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `b4611d80` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `14c4b05c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `92119144` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `0dd7c748` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `dd18dffd` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `bad7402f` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `7bf3a23e` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `b67a6305` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `cdd5c9bb` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `d9181243` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `944a535c` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `737e5b18` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `160e099e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `863ee419` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `0c4d10ac` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `a9874c5e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `eaddfa26` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `174bd408` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `cb352d98` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `0eb2524a` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `85f9bf2c` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | BTC, sats, Threshold at 0.01, BTC | sats hybrid | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `99b43c44` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 6 | `1d0db5f8` | SettingsMenuView.ButtonListScreen | Advanced | focus=1 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 6 | `ba8db9ad` | SettingsMenuView.ButtonListScreen | Advanced | focus=top | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 6 | `f8c75a9d` | SettingsMenuView.ButtonListScreen | Hardware | focus=0 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 6 | `e0679dd3` | SettingsMenuView.ButtonListScreen | Settings | focus=2 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 6 | `9912c5a2` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 20:2N5sNK...zfyquW, 21:2MyEpb...gihKk6, 22:2NDNP6...5eBo82, 23:2NDxvL. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `a4045a43` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 20:bcrt1p...9vdw0c, 21:bcrt1p...qy2jjn, 22:bcrt1p...kd2lqj, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `dad3e38a` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 20:bcrt1q...u7z7y8, 21:bcrt1q...df5s3t, 22:bcrt1q...e0j5zp, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `0cd6d3d7` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `310249fe` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `2f0b65d4` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `10d8f7f4` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `d40b65fc` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `8c0d1d19` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `50800307` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `69a7c81a` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `8342f50e` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `32d1be04` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 20:2N64na...jUCrj2, 21:2Mx9KK...xPCgcV, 22:2NEY8a...r2KadA, 23:2NCxJ6. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `07894db6` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 20:bcrt1p...fgdtmq, 21:bcrt1p...zt2j2d, 22:bcrt1p...g9wesf, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `82aab054` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 20:bcrt1q...dghrwd, 21:bcrt1q...v9cwyg, 22:bcrt1q...u7thvx, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `432a85bd` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `a47cc46c` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `8c81c4db` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `68d594e1` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `5afe7697` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `e38baaad` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `7f67cfbb` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `5da76da9` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `f11409aa` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 6 | `a50d52a6` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=1 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 6 | `28f39cb1` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=top | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 6 | `a7651be9` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=1 | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 6 | `85ba2619` | ToolsCalcFinalWordNumWordsView.But | Mnemonic Length | focus=top | 12 words, 24 words | ToolsCalcFinalWordNumWordsView.ButtonListScreen.list |
| 6 | `176eb919` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=0 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 6 | `1b45eab7` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 6 | `adb2395c` | ToolsMenuView.ButtonListScreen | Tools | focus=2 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 6 | `f050a6d7` | VersionView.VersionScreen | Version | focus=top |  | VersionView.VersionScreen.plain |
| 7 | `d00a36b3` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 7 | `d282849c` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 7 | `74852445` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=0 | Back | ErrorView.ErrorScreen.error |
| 7 | `d0651f3e` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 7 | `eb997ddd` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 7 | `28d5e5e0` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 7 | `1f834e19` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 7 | `12a0687c` | LoadSeedView.ButtonListScreen | Load a Seed | focus=2 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 7 | `4e914d92` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=0 | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 7 | `b2349809` | PSBTAddressDetailsView.PSBTAddress | Will Send | focus=top | Next | PSBTAddressDetailsView.PSBTAddressDetailsScreen.list |
| 7 | `d881b496` | PSBTFinalizeView.PSBTFinalizeScree | Sign Transaction | focus=0 | Approve transaction | PSBTFinalizeView.PSBTFinalizeScreen.list |
| 7 | `d02a7478` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=2 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 7 | `aa99be1b` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 0 characters; page=ABC;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `18bd5e4e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=*[];foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `6a7af3bc` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `954976e4` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `08ae0ae0` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=abc;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `bbf43839` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=!@#;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `26fdb134` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=*[] | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `b765331b` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=*[];foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `6c79b59d` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `32eb0288` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `ee7f76e9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `b74ccd5c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `5a256cdc` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `ce5ed63e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `9bbde57a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `208cde68` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `9c1a8d34` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `9e696023` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `67529306` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=123;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `bcaba54c` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=ABC;foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `b48e105a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=123 | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `0962ab41` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=ABC | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `dfd2d6f0` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=abc;foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `4d0b39cc` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 6 characters; page=abc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 7 | `b067f1e7` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `83732c98` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `453b7a37` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `8a5c3b0a` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `f5beefaf` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `31177994` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `167e16b5` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 7 | `b07b7631` | SeedExportXpubDetailsView.SeedExpo | Xpub Details | focus=top | Export xpub | SeedExportXpubDetailsView.SeedExportXpubDetailsScreen.list |
| 7 | `5b053242` | SeedExportXpubQRDisplayView.QRDisp |  | any button: back; UP/DOWN: |  | SeedExportXpubQRDisplayView.QRDisplayScreen.qr |
| 7 | `44d784ff` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b8747b63` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `14ee2099` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `93e367d3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1eac9792` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6deed474` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `fd13d883` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `090a70cf` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `6f95acac` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ef3f6a45` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9bcf3bb4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1fac36a4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `94d96ff6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `911c6d93` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a481e588` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `de560164` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `33e741e7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `dda08953` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `8363c8f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e217fea1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `412a517c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0132c3cc` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c4b5c3e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `aa55c968` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c345b2c8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `91f08bf5` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `23096c5a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `fc09dc3c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5cf8130d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d8d4e188` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d3c3fa7e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c609faf0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `49332cbe` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `12526ac9` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a1c91452` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a5bf7e20` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c4bd91c7` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d19d3201` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `1ea13e73` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `2a5a464a` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b0dff050` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `cc65d278` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e9cae07c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `516a2e71` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `39bff6c0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d4b86515` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d787283e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5fab1c88` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `94417e03` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e69cd371` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `136a94ce` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9a033bdb` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `783e537e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `303b33f8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e75d9cbe` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `ac2ed016` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `c6ea007e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `51b4ba55` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `8a3cc68d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `165ce278` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `43be4da3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `292947ca` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5682e900` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `b6cce74e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `91e90034` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `eb72ecf1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `80d77579` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 2 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `9a906494` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 24 words; 6 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `f8aa9d0b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `d36df830` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `a85b273d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `994efe78` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `e73b8e79` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `0634ec4c` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `5abcc603` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `7fb855a8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `795fe61f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `848936f2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 24 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 7 | `deb7d9b9` | SeedOptionsView.SeedOptionsScreen | 030abc50 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `3c8a9e6c` | SeedOptionsView.SeedOptionsScreen | 030abc50 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `e43545b7` | SeedOptionsView.SeedOptionsScreen | 03ea5237 | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `56e148e6` | SeedOptionsView.SeedOptionsScreen | 0418abe7 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `2f164368` | SeedOptionsView.SeedOptionsScreen | 1441aa8d | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `e0e8960d` | SeedOptionsView.SeedOptionsScreen | 382af2cb | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `fcf6209f` | SeedOptionsView.SeedOptionsScreen | 382af2cb | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `b9b39757` | SeedOptionsView.SeedOptionsScreen | 38bec0c0 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `6c7b6bd3` | SeedOptionsView.SeedOptionsScreen | 41b891e9 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `e9284491` | SeedOptionsView.SeedOptionsScreen | 41b891e9 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `13d980f0` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `9108646f` | SeedOptionsView.SeedOptionsScreen | a1ab5c73 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `8178350a` | SeedOptionsView.SeedOptionsScreen | a1ab5c73 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `a7cb17aa` | SeedOptionsView.SeedOptionsScreen | a63dbf9c | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `be56b2ab` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `75c6a999` | SeedOptionsView.SeedOptionsScreen | d745071f | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `79714400` | SeedOptionsView.SeedOptionsScreen | feed2cda | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 7 | `6ecc6a6e` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `0afe1ff8` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `617ba062` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `fefe8276` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `78cce126` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `7aa3b63e` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `bcd92329` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `5775597e` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `ebe4cd78` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `5f737f52` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 7 | `58f5c80b` | SeedTranscribeSeedQRConfirmQRPromp | Confirm SeedQR? | focus=0 | Confirm SeedQR, Done | SeedTranscribeSeedQRConfirmQRPromptView.SeedTranscribeSeedQRConfirmQRPromptScreen.list |
| 7 | `068be1d9` | SeedWordsBackupTestPromptView.Seed | Verify Backup? | focus=0 | Verify, Skip | SeedWordsBackupTestPromptView.SeedWordsBackupTestPromptScreen.list |
| 7 | `12f999a3` | SeedWordsView.SeedWordsScreen | Seed Words: 3/3 | focus=top | Done | SeedWordsView.SeedWordsScreen.list |
| 7 | `33356b95` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `be3c77a5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `a8e7f2b5` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `ea392da6` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `b811400b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `dfd60f0d` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `b6b7804b` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `9ec37951` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `e3d9ce8e` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `5078aeb1` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `32714bb3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `bd1729e8` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `6804ad4b` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `c08fdda6` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `c1988800` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `d7299358` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `2ce18dfe` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `3af0ebea` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `a1b859c3` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `26b07baf` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `45c1c21f` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `78f8738a` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `11a810bf` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `ffd1cd16` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `1b2a0358` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `f14138a2` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `2a6c18e4` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `64a8612e` | SettingsEntryUpdateSelectionView.S | Settings | focus=3 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `f71bd75d` | SettingsEntryUpdateSelectionView.S | Settings | focus=4 | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `c5c2b3de` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled, Required | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `7c8fe848` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `b54a897b` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Mainnet, Testnet, Regtest | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `848ed687` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | 0°, 90°, 180°, 270° | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `81fd8589` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `98c372d2` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `d2bb2d20` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `55a87a17` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Disabled, 5 seconds, Until SD removed | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `4cd80171` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Low, Medium, High | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `226b618e` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Native Segwit, Nested Segwit, Legacy, Taproot, Custom Derivation | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `e3a2fe98` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `2027dc74` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `18cdf3ec` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `c301cb0f` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `2ef6cdd5` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `386042b0` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Single Sig, Multisig | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `68a201d1` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Animated (default), Static, Specter legacy | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 7 | `f28e8d03` | SettingsMenuView.ButtonListScreen | Advanced | focus=10 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `70ffe43e` | SettingsMenuView.ButtonListScreen | Advanced | focus=11 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `29af2a9d` | SettingsMenuView.ButtonListScreen | Advanced | focus=12 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `850d251d` | SettingsMenuView.ButtonListScreen | Advanced | focus=13 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `4c33eeba` | SettingsMenuView.ButtonListScreen | Advanced | focus=14 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `56dfc8ef` | SettingsMenuView.ButtonListScreen | Advanced | focus=15 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `1d300299` | SettingsMenuView.ButtonListScreen | Advanced | focus=16 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `4c463464` | SettingsMenuView.ButtonListScreen | Advanced | focus=2 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `ec31f47e` | SettingsMenuView.ButtonListScreen | Advanced | focus=5 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `528b601b` | SettingsMenuView.ButtonListScreen | Advanced | focus=6 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `725eb771` | SettingsMenuView.ButtonListScreen | Advanced | focus=7 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `e437b230` | SettingsMenuView.ButtonListScreen | Advanced | focus=8 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `819e69d6` | SettingsMenuView.ButtonListScreen | Advanced | focus=9 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 7 | `534f4196` | SettingsMenuView.ButtonListScreen | Hardware | focus=1 | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 7 | `e750a00a` | SettingsMenuView.ButtonListScreen | Hardware | focus=top | Display type, Invert colors | SettingsMenuView.ButtonListScreen.list |
| 7 | `85d5a4f7` | SettingsMenuView.ButtonListScreen | Settings | focus=3 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 7 | `5a34d54b` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 30:2N1Ffu...DvjATn, 31:2NF9ej...fZpT3P, 32:2N3KDE...FcAByz, 33:2N4Ytj. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `79f8dae9` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 30:bcrt1p...0llzeg, 31:bcrt1p...u25jkv, 32:bcrt1p...c65c9m, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `d4c64d8a` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 30:bcrt1q...ynlel8, 31:bcrt1q...xmeyl2, 32:bcrt1q...pyqu3p, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `acd9c851` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 20:2N5sNK...zfyquW, 21:2MyEpb...gihKk6, 22:2NDNP6...5eBo82, 23:2NDxvL. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `1d5d2e00` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 20:bcrt1p...9vdw0c, 21:bcrt1p...qy2jjn, 22:bcrt1p...kd2lqj, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `edd259d5` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 20:bcrt1q...u7z7y8, 21:bcrt1q...df5s3t, 22:bcrt1q...e0j5zp, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `be0518a8` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `d702e3b0` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `5510f46f` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `e491b441` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `93afaf3c` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `ddc8b356` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `507300fb` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 20:2N5sNK...zfyquW, 21:2MyEpb...gihKk6, 22:2NDNP6...5eBo82, 23:2NDxvL. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `da0f3fde` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 20:bcrt1p...9vdw0c, 21:bcrt1p...qy2jjn, 22:bcrt1p...kd2lqj, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `08839d00` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 20:bcrt1q...u7z7y8, 21:bcrt1q...df5s3t, 22:bcrt1q...e0j5zp, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `08f386e9` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 30:2N5g7p...EzooHm, 31:2Mw3Dx...jNUMfh, 32:2N4ehm...B1jggb, 33:2Mvv5r. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `72e9c51a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 30:bcrt1p...9lnyre, 31:bcrt1p...m93atq, 32:bcrt1p...qxk9rz, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `1f9cb932` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 30:bcrt1q...mkxaq6, 31:bcrt1q...kfw944, 32:bcrt1q...ypjarg, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `526f71af` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 20:2N64na...jUCrj2, 21:2Mx9KK...xPCgcV, 22:2NEY8a...r2KadA, 23:2NCxJ6. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `4ec53628` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 20:bcrt1p...fgdtmq, 21:bcrt1p...zt2j2d, 22:bcrt1p...g9wesf, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `fb586bd6` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 20:bcrt1q...dghrwd, 21:bcrt1q...v9cwyg, 22:bcrt1q...u7thvx, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `4859aa22` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `95f98bd5` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `ca4e88df` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `10f34c76` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `8150af4f` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `8b754cb6` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `8ecb9145` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 20:2N64na...jUCrj2, 21:2Mx9KK...xPCgcV, 22:2NEY8a...r2KadA, 23:2NCxJ6. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `51bee1be` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 20:bcrt1p...fgdtmq, 21:bcrt1p...zt2j2d, 22:bcrt1p...g9wesf, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `abe1d7b3` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 20:bcrt1q...dghrwd, 21:bcrt1q...v9cwyg, 22:bcrt1q...u7thvx, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 7 | `94761363` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=2 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 7 | `0f340069` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `11d0de25` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 7 | `fbf4ce0b` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=1 | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 7 | `349f3865` | ToolsDiceEntropyMnemonicLengthView | Mnemonic Length | focus=top | 12 words (50 rolls), 24 words (99 rolls) | ToolsDiceEntropyMnemonicLengthView.ButtonListScreen.list |
| 7 | `8438dc78` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 7 | `a9c606b3` | ToolsMenuView.ButtonListScreen | Tools | focus=3 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |
| 8 | `ebd44235` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 8 | `774e2839` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 8 | `ec84d3e9` | ErrorView.ErrorScreen | Error | Wrong QR Type; focus=top | Back | ErrorView.ErrorScreen.error |
| 8 | `44a36edc` | LoadSeedView.ButtonListScreen | Load a Seed | focus=3 | Scan a SeedQR, Enter 12-word seed, Enter 24-word seed, Create a seed | LoadSeedView.ButtonListScreen.list |
| 8 | `0f2832fd` | MultisigWalletDescriptorView.Multi | Descriptor Loaded | focus=top | Address explorer | MultisigWalletDescriptorView.MultisigWalletDescriptorScreen.list |
| 8 | `771f7255` | PSBTFinalizeView.PSBTFinalizeScree | Sign Transaction | focus=top | Approve transaction | PSBTFinalizeView.PSBTFinalizeScreen.list |
| 8 | `cda1c079` | PSBTSelectSeedView.ButtonListScree | Select Signer | focus=3 | 73c5da0a, Scan a seed, Enter 12-word seed, Enter 24-word seed | PSBTSelectSeedView.ButtonListScreen.list |
| 8 | `fc8468f1` | PSBTSignedQRDisplayView.QRDisplayS |  | any button: back; UP/DOWN: |  | PSBTSignedQRDisplayView.QRDisplayScreen.qr |
| 8 | `61a95a65` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 1 characters; page=ABC;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `446b53d9` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=*[];foc | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `1160c518` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `8769d8e1` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=ABC;foc | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `96e65015` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 2 characters; page=abc;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `fe4001bd` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=!@#;foc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `31484083` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=*[] | ABC, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `41379ffc` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=*[];foc | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `38ca21e2` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=ABC | abc, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `ebabd796` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `04e794db` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 3 characters; page=abc;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `be76c224` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=!@# | ABC, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `87db457a` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=!@#;foc | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `2e98ab7b` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=*[] | abc, 123, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `195e14c1` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=123;foc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `a1de01e3` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 4 characters; page=abc | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `adbebe37` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=!@# | abc, *[], Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `02f8331e` | SeedAddPassphraseView.SeedAddPassp | BIP-39 Passphrase | 5 characters; page=123 | ABC, !@#, Save | SeedAddPassphraseView.SeedAddPassphraseScreen.passphrase |
| 8 | `a52e608e` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 8 | `e6eeff26` | SeedDiscardView.WarningScreen | Discard Seed? | focus=0 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 8 | `96b99dd8` | SeedDiscardView.WarningScreen | Discard Seed? | focus=1 | Keep seed, Discard | SeedDiscardView.WarningScreen.list |
| 8 | `bfab1108` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `0bce4f28` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `61a58660` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `50c7a3f6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `3289155f` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `ad2bdf6d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `742434a0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 0 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7cb555e8` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f4d193fd` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `d1a007b4` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `aa485eb0` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `98143033` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `434afaa1` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `fa8bc7c6` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `dd59742d` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `3e0bee9b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `f058f52b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `9bdc5c7b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `a7b43ae2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `19f47ffa` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `dfd5ed3b` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `7468fa96` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `3e289cc3` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #1 | 0 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `72bff6b2` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `2a37987e` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `be871235` | SeedMnemonicEntryView.SeedMnemonic | Seed Word #2 | 1 of 12 words; 1 letters;  | <top> | SeedMnemonicEntryView.SeedMnemonicEntryScreen.mnemonic |
| 8 | `37356548` | SeedOptionsView.SeedOptionsScreen | 1519a82e | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `8ac113f4` | SeedOptionsView.SeedOptionsScreen | 38bec0c0 | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `d23dbfcf` | SeedOptionsView.SeedOptionsScreen | 38bec0c0 | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `33b4ae75` | SeedOptionsView.SeedOptionsScreen | 4d9cb38e | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `f64e2fd5` | SeedOptionsView.SeedOptionsScreen | a1ab5c73 | focus=2 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `6d6026c1` | SeedOptionsView.SeedOptionsScreen | cd426500 | focus=0 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `2962cfa4` | SeedOptionsView.SeedOptionsScreen | ce6b9d00 | focus=3 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `4c8897ae` | SeedOptionsView.SeedOptionsScreen | feed2cda | focus=1 | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `4cf47be6` | SeedOptionsView.SeedOptionsScreen | feed2cda | focus=top | Scan transaction, Export xpub, Address explorer, Backup seed, Discard  | SeedOptionsView.SeedOptionsScreen.list |
| 8 | `bee1c1a8` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 8 | `38d96052` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=0 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 8 | `8a61cb25` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 8 | `b831fdf3` | SeedReviewPassphraseView.SeedRevie | Verify Passphrase | focus=1 | Edit passphrase, Done | SeedReviewPassphraseView.SeedReviewPassphraseScreen.list |
| 8 | `61cddf95` | SeedTranscribeSeedQRConfirmQRPromp | Confirm SeedQR? | focus=1 | Confirm SeedQR, Done | SeedTranscribeSeedQRConfirmQRPromptView.SeedTranscribeSeedQRConfirmQRPromptScreen.list |
| 8 | `5ce2b753` | SeedTranscribeSeedQRConfirmQRPromp | Confirm SeedQR? | focus=top | Confirm SeedQR, Done | SeedTranscribeSeedQRConfirmQRPromptView.SeedTranscribeSeedQRConfirmQRPromptScreen.list |
| 8 | `65abba88` | SeedTranscribeSeedQRConfirmScanVie | Scan your SeedQR |  |  | SeedTranscribeSeedQRConfirmScanView.ScanScreen.screen |
| 8 | `2327f66a` | SeedWordsBackupTestPromptView.Seed | Verify Backup? | focus=1 | Verify, Skip | SeedWordsBackupTestPromptView.SeedWordsBackupTestPromptScreen.list |
| 8 | `d06668d2` | SeedWordsBackupTestView.ButtonList | Verify Word #11 | focus=0 | abandon, peasant, chair, flush | SeedWordsBackupTestView.ButtonListScreen.list |
| 8 | `5c8a15e9` | SettingsEntryUpdateSelectionView.S | Settings | focus=0 | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 8 | `23dc144d` | SettingsEntryUpdateSelectionView.S | Settings | focus=1 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 8 | `542ebbc9` | SettingsEntryUpdateSelectionView.S | Settings | focus=2 | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 8 | `d6f8ad6c` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | st7789 240x240, st7789 320x240, ili9341 320x240 (beta) | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 8 | `94cd5678` | SettingsEntryUpdateSelectionView.S | Settings | focus=top | Enabled, Disabled | SettingsEntryUpdateSelectionView.SettingsEntryUpdateSelectionScreen.list |
| 8 | `23d72884` | SettingsMenuView.ButtonListScreen | Advanced | focus=17 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 8 | `19bc7054` | SettingsMenuView.ButtonListScreen | Advanced | focus=3 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 8 | `0aba1624` | SettingsMenuView.ButtonListScreen | Advanced | focus=4 | Bitcoin network, QR code density, Sig types, Script types, Xpub QR for | SettingsMenuView.ButtonListScreen.list |
| 8 | `85ef09a4` | SettingsMenuView.ButtonListScreen | Settings | focus=4 | Language, Persistent settings, Denomination display, Advanced, I/O tes | SettingsMenuView.ButtonListScreen.list |
| 8 | `19a39993` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 40:2NGNtN...JnbKWE, 41:2NFwp7...JdixM1, 42:2MzNkd...4p3D7W, 43:2NDGzP. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `0a8e6c97` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 40:bcrt1p...rxnnht, 41:bcrt1p...ykdw24, 42:bcrt1p...yqg20w, 43:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `e6f69760` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=0 | 40:bcrt1q...mhwrk3, 41:bcrt1q...s8l26h, 42:bcrt1q...tfdtu9, 43:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `54fa3d8d` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 30:2N1Ffu...DvjATn, 31:2NF9ej...fZpT3P, 32:2N3KDE...FcAByz, 33:2N4Ytj. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `e2dce7d1` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 30:bcrt1p...0llzeg, 31:bcrt1p...u25jkv, 32:bcrt1p...c65c9m, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `9ceb3eff` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=1 | 30:bcrt1q...ynlel8, 31:bcrt1q...xmeyl2, 32:bcrt1q...pyqu3p, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `0456f42c` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 20:2N5sNK...zfyquW, 21:2MyEpb...gihKk6, 22:2NDNP6...5eBo82, 23:2NDxvL. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7301a6a0` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 20:bcrt1p...9vdw0c, 21:bcrt1p...qy2jjn, 22:bcrt1p...kd2lqj, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `d742926f` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=2 | 20:bcrt1q...u7z7y8, 21:bcrt1q...df5s3t, 22:bcrt1q...e0j5zp, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `40f61c37` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 10:2MxL98...PiLMX3, 11:2NAK9S...qGDWnv, 12:2N9M66...cpbkuq, 13:2N3WXo. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `76e4dac5` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 10:bcrt1p...lltncn, 11:bcrt1p...99ws2t, 12:bcrt1p...jyxz04, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7495da10` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=3 | 10:bcrt1q...9thhfg, 11:bcrt1q...mmt42q, 12:bcrt1q...uyd670, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `3e418009` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=4 | 0:2MvdUi...tkPJC8, 1:2NCtHH...uPUzqu, 2:2N9vVC...KXXGXe, 3:2N5bic...23 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `d72d3260` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=4 | 0:bcrt1p...nc7l22, 1:bcrt1p...6mfcm3, 2:bcrt1p...6pnz6t, 3:bcrt1p...22 | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `8459aebb` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=4 | 0:bcrt1q...kgnhsw, 1:bcrt1q...984qvy, 2:bcrt1q...3q2e44, 3:bcrt1q...3r | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `d31197fe` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 30:2N1Ffu...DvjATn, 31:2NF9ej...fZpT3P, 32:2N3KDE...FcAByz, 33:2N4Ytj. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `98391ee5` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 30:bcrt1p...0llzeg, 31:bcrt1p...u25jkv, 32:bcrt1p...c65c9m, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `3cd1f4e7` | ToolsAddressExplorerAddressListVie | Change Addrs | focus=top | 30:bcrt1q...ynlel8, 31:bcrt1q...xmeyl2, 32:bcrt1q...pyqu3p, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7fc5a441` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 40:2N7W1v...CdJm3j, 41:2N8Pfb...vnWLXw, 42:2N6YmY...ShwXhH, 43:2NA6SD. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7e9d854a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 40:bcrt1p...rnmwnp, 41:bcrt1p...hgdx40, 42:bcrt1p...2eg0wy, 43:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `c9c5c0c5` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=0 | 40:bcrt1q...6kcdwp, 41:bcrt1q...c4mflh, 42:bcrt1q...v2upea, 43:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `fe9eade4` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 30:2N5g7p...EzooHm, 31:2Mw3Dx...jNUMfh, 32:2N4ehm...B1jggb, 33:2Mvv5r. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `db4842ed` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 30:bcrt1p...9lnyre, 31:bcrt1p...m93atq, 32:bcrt1p...qxk9rz, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `37d624f2` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=1 | 30:bcrt1q...mkxaq6, 31:bcrt1q...kfw944, 32:bcrt1q...ypjarg, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `61c7074d` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 20:2N64na...jUCrj2, 21:2Mx9KK...xPCgcV, 22:2NEY8a...r2KadA, 23:2NCxJ6. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `337fd47f` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 20:bcrt1p...fgdtmq, 21:bcrt1p...zt2j2d, 22:bcrt1p...g9wesf, 23:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `e11916c7` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=2 | 20:bcrt1q...dghrwd, 21:bcrt1q...v9cwyg, 22:bcrt1q...u7thvx, 23:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `b97d9a3a` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 10:2N4aDX...pT4EzS, 11:2MzGcn...Vg6A9a, 12:2N1yy8...pZBFZu, 13:2N7AZi. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `6f7003b6` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 10:bcrt1p...pppszm, 11:bcrt1p...ada0l8, 12:bcrt1p...zw32w4, 13:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7f6e8f14` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=3 | 10:bcrt1q...0w3j4s, 11:bcrt1q...z6q5yu, 12:bcrt1q...ut46qs, 13:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `c7bef5a0` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=4 | 0:2Mww8d...CoaiD2, 1:2N55m5...qG2GxK, 2:2N9LKp...ASYnGX, 3:2MyVXD...1f | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `4c93f7b7` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=4 | 0:bcrt1p...jeprhg, 1:bcrt1p...kcyx0f, 2:bcrt1p...gtw98j, 3:bcrt1p...4p | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `6c8dc320` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=4 | 0:bcrt1q...z3cppk, 1:bcrt1q...s707jh, 2:bcrt1q...jkxz0z, 3:bcrt1q...9t | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `7f96b4b1` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 30:2N5g7p...EzooHm, 31:2Mw3Dx...jNUMfh, 32:2N4ehm...B1jggb, 33:2Mvv5r. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `ab98e223` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 30:bcrt1p...9lnyre, 31:bcrt1p...m93atq, 32:bcrt1p...qxk9rz, 33:bcrt1p. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `bd739bce` | ToolsAddressExplorerAddressListVie | Receive Addrs | focus=top | 30:bcrt1q...mkxaq6, 31:bcrt1q...kfw944, 32:bcrt1q...ypjarg, 33:bcrt1q. | ToolsAddressExplorerAddressListView.ToolsAddressExplorerAddressListScreen.list |
| 8 | `8c76e134` | ToolsAddressExplorerAddressTypeVie | Address Explorer | focus=0 | Receive addresses, Change addresses | ToolsAddressExplorerAddressTypeView.ToolsAddressExplorerAddressTypeScreen.list |
| 8 | `66554777` | ToolsAddressExplorerSelectSourceVi | Address Explorer | focus=3 | 73c5da0a, Scan a seed, Scan wallet descriptor, Enter 12-word seed, Ent | ToolsAddressExplorerSelectSourceView.ButtonListScreen.list |
| 8 | `859c7974` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `c39bab39` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `14bbdee4` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `80d377d1` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `58a8eb44` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/50 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `2797e688` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `af687f46` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0;focus=top | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `06d0dd2b` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=1 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `1ea6645e` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `c6f37964` | ToolsDiceEntropyEntryView.ToolsDic | Dice Roll 1/99 | cursor= typed=0 | <top> | ToolsDiceEntropyEntryView.ToolsDiceEntropyEntryScreen.keyboard |
| 8 | `435ee888` | ToolsImageEntropyLivePreviewView.T |  |  |  | ToolsImageEntropyLivePreviewView.ToolsImageEntropyLivePreviewScreen.screen |
| 8 | `56ebf4be` | ToolsMenuView.ButtonListScreen | Tools | focus=4 | New seed, Calc 12th/24th word, Address explorer, Verify address | ToolsMenuView.ButtonListScreen.list |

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
