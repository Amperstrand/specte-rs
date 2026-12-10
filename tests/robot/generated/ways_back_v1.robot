*** Settings ***
Documentation     Generated from spec/stories/ways_back_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
ways_back.bip85_mnemonic_saved
    [Documentation]    BIP-85 mnemonic: Close on the alert of the save shows the menu of derivation once; Back reaches the main menu
    [Tags]    ways_back    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.bip85_mnemonic_saved.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    12-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=bip85_mnemonic    title_prefix=Derived    buttons=["Use now (load to device)", "Show QR code", "Save to SD card", "OK"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.bip85_wif_saved
    [Documentation]    BIP-85 WIF key: Close on the alert of the save shows the menu of derivation once; Back reaches the main menu
    [Tags]    ways_back    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.bip85_wif_saved.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    WIF key (single private key)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    title=Derived private key    note=index\: 1    buttons=["Save to SD card", "Close"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.bip85_xprv_saved
    [Documentation]    BIP-85 master private key: Close on the alert of the save shows the menu of derivation once; Back reaches the main menu
    [Tags]    ways_back    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.bip85_xprv_saved.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    Master private key (xprv)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    title=Derived master private key    note=index\: 1    buttons=["Save to SD card", "Close"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.bip85_entropy_saved
    [Documentation]    BIP-85 raw entropy: Close on the alert of the save shows the menu of derivation once; Back reaches the main menu
    [Tags]    ways_back    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.bip85_entropy_saved.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    Raw entropy (16-64 bytes)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Number of bytes to generate
    Enter Digits    32
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    note=index\: 0    title_prefix=Derived    buttons=["Save to SD card", "Close"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.mnemonic_saved
    [Documentation]    Settings: Back on the alert of the save in plaintext shows the recovery phrase once; OK reaches the settings
    [Tags]    ways_back    settings    mnemonic
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.mnemonic_saved.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Show recovery phrase
    Device Should Show    screen=prompt    title=Warning    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Enter your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code", "Save to SD card (plaintext)", "OK"]
    Click Button    Save to SD card (plaintext)
    Device Should Show    screen=prompt    title=Are you sure?    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=alert    title=Mnemonic is saved!    buttons=[" Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code", "Save to SD card (plaintext)", "OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.rename_back
    [Documentation]    Wallets: Back on the name screen of a wallet shows the wallets list once; Back reaches the main menu
    [Tags]    ways_back    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.rename_back.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["", "", " Settings", "Close"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    \uf040 Change the name
    Device Should Show    screen=input    title=Enter new wallet name
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.rename_done
    [Documentation]    Wallets: Done on the name screen of a wallet shows the list with the new name once; Back reaches the main menu
    [Tags]    ways_back    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.rename_done.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["", "", " Settings", "Close"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    \uf040 Change the name
    Device Should Show    screen=input    title=Enter new wallet name
    Type Text    Renamed
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Renamed", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.delete_cancel
    [Documentation]    Wallets: Cancel on the prompt of the delete shows the wallets list once; Back reaches the main menu
    [Tags]    ways_back    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.delete_cancel.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["", "", " Settings", "Close"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    \uf014 Delete wallet
    Device Should Show    screen=prompt    title=Delete wallet?    buttons=["Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

ways_back.delete_confirm
    [Documentation]    Wallets: Confirm on the prompt of the delete shows the list without the wallet once; Back reaches the main menu
    [Tags]    ways_back    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/ways_back.delete_confirm.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["", "", " Settings", "Close"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    \uf014 Delete wallet
    Device Should Show    screen=prompt    title=Delete wallet?    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=menu    title=What do you want to do?    buttons=[" Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
