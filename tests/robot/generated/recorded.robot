*** Settings ***
Documentation     Generated from spec/stories/recorded.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
crawl.001
    [Documentation]    Recorded: Default
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.001.json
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
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    Show detailed information
    Device Should Show    screen=wallet_info    title=Default    buttons=[" Back"]

crawl.002
    [Documentation]    Recorded: Name your wallet
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.002.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    \uf067 Create wallet
    Device Should Show    screen=menu    title=Select wallet type to create    buttons=["Native Segwit", "Nested Segwit", "Legacy", "Taproot", " Back"]
    Click Button    Native Segwit
    Device Should Show    screen=input    title=Name your wallet

crawl.004
    [Documentation]    Recorded: Derived 12-word mnemonic
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.004.json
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
    Device Should Show    screen=bip85_mnemonic    title_prefix=Derived    buttons=["OK", "Use now (load to device)", "Show QR code", "Save to SD card", "Show QR code", "Save to SD card"]

crawl.007
    [Documentation]    Recorded:     Default  #708092 
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.007.json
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
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]
    Click Button    \uf054
    Device Should Show    screen=wallet_address    note=Receiving address \#1    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]

crawl.008
    [Documentation]    Recorded: Saved!
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.008.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    \uf0c7 Save to SD
    Device Should Show    screen=alert    title=Saved!    buttons=["Close"]

crawl.011
    [Documentation]    Recorded: SD card
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.011.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    SD card
    Device Should Show    screen=host_settings    title=SD card    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]

crawl.012
    [Documentation]    Recorded: About this device
    [Tags]    recorded    legacy_sim
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/crawl.012.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    About this device
    Device Should Show    screen=alert    title=About this device    buttons=["Close"]
