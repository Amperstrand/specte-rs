*** Settings ***
Documentation     Generated from spec/stories/divergences_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
divergence.bip85_bytes_refused
    [Documentation]    BIP-85 raw entropy: one byte is refused with the alert 'Application error'; OK returns to the main menu
    [Tags]    divergences    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.bip85_bytes_refused.json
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
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Number of bytes to generate
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Application error    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

divergence.bip85_wif_title
    [Documentation]    BIP-85 WIF key: the result screen is titled 'Derived private key'; Save to SD card shows the alert 'Success'
    [Tags]    divergences    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.bip85_wif_title.json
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
    Device Should Show    screen=qr_with_sd    title=Derived private key    note=index\: 1    buttons=["Close", "Save to SD card"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]

divergence.bip85_xprv_title
    [Documentation]    BIP-85 master private key: the result screen is titled 'Derived master private key'; Save to SD card shows the alert 'Success'
    [Tags]    divergences    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.bip85_xprv_title.json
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
    Device Should Show    screen=qr_with_sd    title=Derived master private key    note=index\: 1    buttons=["Close", "Save to SD card"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success    buttons=["Close"]

divergence.storage_delete_cancel
    [Documentation]    Storage menu: Delete key, then Cancel on the file list, returns to the storage menu
    [Tags]    divergences    storage
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.storage_delete_cancel.json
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
    Click Button    Flash & SD card storage
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", " Back"]
    Click Button    Delete key
    Device Should Show    screen=menu    title=Select a file    buttons=["Cancel"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", " Back"]

divergence.settings_usb_error_with_key
    [Documentation]    Device settings, Communication, USB communication, Confirm with a key loaded: OK leaves the error alert for the settings menu
    [Tags]    divergences    settings    usb
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.settings_usb_error_with_key.json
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
    Click Button    Switch network (Regtest)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]
    Click Button    Bitcoin Mainnet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    USB communication
    Device Should Show    screen=host_settings    title=USB communication    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]

divergence.wallet_address_after_info
    [Documentation]    Wallet: after Show detailed information the address screen is back at Receiving address #0
    [Tags]    divergences    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/divergence.wallet_address_after_info.json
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
    Click Button    Switch network (Regtest)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]
    Click Button    Bitcoin Mainnet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    message=Native Segwit, single key    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]
    Click Button    \uf054
    Device Should Show    screen=wallet_address    note=Receiving address \#1    message=Native Segwit, single key    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", " Change the name", " Delete wallet", " Back"]
    Click Button    Show detailed information
    Device Should Show    screen=wallet_info    title=Default    buttons=[" Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=wallet_address    note=Receiving address \#0    message=Native Segwit, single key    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]
