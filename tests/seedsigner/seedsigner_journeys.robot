*** Settings ***
Documentation     The journeys of the SeedSigner frontend over the loopback, with the keys of
...               the device. The numbers and the divergences are in docs/seedsigner.md; the
...               comparison with the upstream is made by the tools named there. This suite is
...               the journey as a person makes it, read from what the console hears.
Library           SeedSignerLoopback.py    artifacts=${ARTIFIRS}
Suite Setup       Start SeedSigner Device
Suite Teardown    Stop SeedSigner Device

*** Variables ***
${TWELVE}         abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
${FINGERPRINT}    73c5da0a
${ARTIFIRS}       ${OUTPUT DIR}${/}screens

*** Test Cases ***
The Device Boots Into The Home Screen Of The SeedSigner Frontend
    Frontend Should Be    seedsigner
    Device Should Show Screen    MainMenuView    title=Home    note=focus=0
    ...    buttons=['Scan', 'Seeds', 'Tools', 'Settings']

The Joystick Moves The Focus Over The Grid Of Home
    Press Button    DOWN
    Device Should Show Screen    MainMenuView    title=Home    note=focus=2
    Press Button    RIGHT
    Device Should Show Screen    MainMenuView    title=Home    note=focus=3
    Press Button    UP
    Device Should Show Screen    MainMenuView    title=Home    note=focus=1
    Press Button    UP
    Device Should Show Screen    MainMenuView    title=Home    note=focus=top
    Press Button    DOWN
    Device Should Show Screen    MainMenuView    title=Home    note=focus=1
    Press Button    LEFT
    Device Should Show Screen    MainMenuView    title=Home    note=focus=0

The Settings Menu Lists What The Upstream Lists
    Press Button    DOWN
    Press Button    RIGHT
    Press Button    PRESS
    Device Should Show Screen    SettingsMenuView    title=Settings    note=focus=0
    ...    buttons=['Language', 'Persistent settings', 'Denomination display', 'Advanced', 'I/O test', 'Donate', 'Version']
    Press Button    LEFT
    Device Should Show Screen    SettingsMenuView    title=Settings    note=focus=top
    Press Button    PRESS
    Device Should Show Screen    MainMenuView    title=Home    note=focus=0

A Seed Is Entered, Finalized And Listed
    Press Button    RIGHT
    Press Button    PRESS
    Device Should Show Screen    LoadSeedView    title=Load a Seed
    ...    buttons=['Scan a SeedQR', 'Enter 12-word seed', 'Enter 24-word seed', 'Create a seed']
    Press Button    DOWN
    Press Button    PRESS
    Device Should Show Screen    SeedMnemonicEntryView    title=Seed Word #1    note=0 of 12 words; 1 letters; 0 matches
    Load Mnemonic    ${TWELVE}
    Device Should Show Screen    SeedFinalizeView    title=Finalize Seed    buttons=['Done', 'BIP-39 Passphrase']
    Press Button    PRESS
    Device Should Show Screen    SeedOptionsView    title=${FINGERPRINT}
    ...    buttons=['Scan transaction', 'Export xpub', 'Address explorer', 'Backup seed', 'Discard seed']

The Xpub Is Reached Through The Screens The Upstream Passes
    Press Button    DOWN
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubSigTypeView    title=Export Xpub    buttons=['Single Sig', 'Multisig']
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubScriptTypeView    title=Export Xpub
    ...    buttons=['Native Segwit', 'Nested Segwit', 'Taproot']
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubQRFormatView    title=Xpub QR Format
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubWarningView    title=Caution    buttons=['I understand']
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubDetailsView    title=Xpub Details    buttons=['Export xpub']
    # back from the details is the format of the QR (the warning is not kept on the way back),
    # then the script type, the sig type, the seed's menu
    Press Button    LEFT
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubQRFormatView    title=Xpub QR Format
    Press Button    LEFT
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubScriptTypeView    title=Export Xpub
    Press Button    LEFT
    Press Button    PRESS
    Device Should Show Screen    SeedExportXpubSigTypeView    title=Export Xpub
    Press Button    LEFT
    Press Button    PRESS
    Device Should Show Screen    SeedOptionsView    title=${FINGERPRINT}

Discard Seed Asks And Keep Seed Keeps
    Start SeedSigner Device
    Load Mnemonic    ${TWELVE}
    Press Button    PRESS
    Device Should Show Screen    SeedOptionsView    title=${FINGERPRINT}
    Press Button    DOWN
    Press Button    DOWN
    Press Button    DOWN
    Press Button    DOWN
    Press Button    PRESS
    Device Should Show Screen    SeedDiscardView    title=Discard Seed?    buttons=['Keep seed', 'Discard']
    Press Button    PRESS
    Device Should Show Screen    SeedOptionsView    title=${FINGERPRINT}

The Passphrase Is Asked For And Can Be Skipped
    Start SeedSigner Device
    Load Mnemonic    ${TWELVE}
    Device Should Show Screen    SeedFinalizeView    title=Finalize Seed    buttons=['Done', 'BIP-39 Passphrase']
    Press Button    DOWN
    Press Button    PRESS
An Invalid Mnemonic Is Refused And The Entry Stays
    Start SeedSigner Device
    Press Button    RIGHT
    Press Button    PRESS
    Press Button    DOWN
    Press Button    PRESS
    Run Keyword And Expect Error    *Checksum failure*    Load Mnemonic
    ...    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo
    Device Should Show Screen    SeedMnemonicEntryView    title=Seed Word #1

The Specter Lines Are Refused, Never Answered
    Press Button    UP
    Press Button    PRESS
    Device Should Show Screen    LoadSeedView    title=Load a Seed
    Run Keyword And Expect Error    *refused*    Scan Frame    ur:crypto-psbt/1-2/lbbox
