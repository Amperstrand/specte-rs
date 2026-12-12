*** Settings ***
Documentation     Generated from spec/stories/legacy_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
onboarding.new_key
    [Documentation]    First boot: choose a PIN, generate a new key, land on the main menu
    [Tags]    onboarding    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/onboarding.new_key.json
    ...    AND    Stop Device
    Current Screen Should Be    screen=pin    title=Choose your PIN code    note=Remember these words,they will stay the same on this device.
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    note=Write it down and never show it to anybody.    buttons=["<BACK>", "<DONE>"]
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Deterministic derivation (BIP-85)", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

onboarding.pin_mismatch
    [Documentation]    PIN confirmation that does not match restarts the PIN choice
    [Tags]    onboarding    pin
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/onboarding.pin_mismatch.json
    ...    AND    Stop Device
    Current Screen Should Be    screen=pin    title=Choose your PIN code
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    4321
    Device Should Show    screen=alert    title=Error!    buttons=["<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=pin    title=Choose your PIN code
    Enter PIN    1234
    Enter PIN    1234
    Device Should Show    screen=menu    buttons=["Generate new key"]

onboarding.recover
    [Documentation]    First boot: recover the test mnemonic, host sees fingerprint 73c5da0a
    [Tags]    onboarding    usb    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/onboarding.recover.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Device Should Show    screen=menu    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=["<BACK>", "Next word", "<DONE>"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]
    Host Request Should Return    fingerprint    73c5da0a
    Host Request Should Return    xpub m/44h/1h/0h    tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba
    Host Request Should Return    listwallets    ["Default"]

onboarding.recover_wrong_pin
    [Documentation]    After locking, a wrong PIN costs one attempt and a right one unlocks
    [Tags]    onboarding    pin
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/onboarding.recover_wrong_pin.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Device Should Show    screen=menu    buttons=["Lock device"]
    Click Button    Lock device
    Device Should Show    screen=pin    title=Enter your PIN code    note=Do you recognize these words?
    Enter PIN    0000
    Device Should Show    screen=alert    title=PIN error    message=Invalid PIN!\n9 of 10 attempts left...    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    buttons=["Lock device", "Settings"]

settings.navigate
    [Documentation]    Settings, network picker, device settings and About are reachable and Back returns to the caller
    [Tags]    settings    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/settings.navigate.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", "<BACK>"]
    Click Button    About this device
    Device Should Show    screen=alert    title=About this device    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Generate new key", "Device settings"]
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Switch network (Regtest)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    Switch network (Regtest)
    Device Should Show    screen=menu    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Switch network (Regtest)"]
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]

settings.change_pin
    [Documentation]    Change PIN code asks for the old PIN, then a new one twice
    [Tags]    settings    pin
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/settings.change_pin.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Device settings
    Click Button    Change PIN code
    Device Should Show    screen=pin    title=First enter your old PIN code    buttons=["<CANCEL>", "<NEXT>"]
    Enter PIN    1234
    Device Should Show    screen=pin    title=Choose your PIN code
    Enter PIN    4321
    Enter PIN    4321
    Device Should Show    screen=alert    title=Success!    message=PIN code is successfully changed!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Device settings"]
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Lock device
    Enter PIN    4321
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]

wallets.browse_default
    [Documentation]    The Default wallet shows receiving addresses, browses with arrows and offers its menu
    [Tags]    wallets    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallets.browse_default.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Wallets
    Device Should Show    screen=menu    buttons=["Default", "<BACK>"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    message=Native Segwit, single key    title_contains=Default    buttons=["<LEFT>", "<RIGHT>", "<SETTINGS>", "Close"]
    Click Button    <RIGHT>
    Current Screen Should Be    screen=wallet_address    note=Receiving address \#1    message=Native Segwit, single key
    Click Button    <LEFT>
    Current Screen Should Be    screen=wallet_address    note=Receiving address \#0    message=Native Segwit, single key
    Click Button    <SETTINGS>
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Show detailed information", "Export wallet descriptor", "<EDIT>", "<TRASH>", "<BACK>"]
    Click Button    Show detailed information
    Device Should Show    screen=wallet_info    title=Default
    Click Button    <BACK>
    Device Should Show    screen=wallet_address    message=Native Segwit, single key
    Click Button    <SETTINGS>
    Click Button    Export wallet descriptor
    Device Should Show    screen=menu    title=Export wallet Default    buttons=["Show QR code", "Save to SD card", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=wallet_address    message=Native Segwit, single key
    Click Button    Close
    Device Should Show    screen=menu    buttons=["Default", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]

wallets.rename
    [Documentation]    Rename a wallet from its menu and see the new name in the list
    [Tags]    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallets.rename.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Wallets
    Click Button    Default
    Device Should Show    screen=wallet_address    message=Native Segwit, single key    title_contains=Default
    Click Button    <SETTINGS>
    Click Button    <EDIT>
    Device Should Show    screen=input    title=Enter new wallet name
    Type Text    Savings
    Click Button    <DONE>
    Device Should Show    screen=menu    buttons=["Savings", "<BACK>"]
    Click Button    Savings
    Device Should Show    screen=wallet_address    message=Native Segwit, single key    title_contains=Savings
    Click Button    Close
    Click Button    <BACK>
    Host Request Should Return    listwallets    ["Savings"]

xpubs.single_key
    [Documentation]    Master public keys: recommended single-key xpub screen, Close returns to the key menu
    [Tags]    xpubs    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/xpubs.single_key.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export all keys for this account", "Export multiple accounts", "<BACK>"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["<SAVE>", "<PLUS>", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key
    Click Button    Change account number
    Device Should Show    screen=numeric_input    title=Enter account number    note=Current account number\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 1
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]

xpubs.wallet_confirm
    [Documentation]    Master public keys: a wallet from the screen of a key: Done on the name screen with a name typed shows the confirmation of the wallet
    [Tags]    xpubs    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/xpubs.wallet_confirm.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["<NEXT>"]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=["<BACK>", "<DONE>"]
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", "<BACK>"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["<SAVE>", "<PLUS>", "Close"]
    Click Button    <PLUS>
    Device Should Show    screen=menu    title=Select wallet type to create    buttons=["Native Segwit", "Nested Segwit", "Legacy", "Taproot", "<BACK>"]
    Click Button    Legacy
    Device Should Show    screen=input    title=Name your wallet
    Type Text    My wallet
    Click Button    <DONE>
    Device Should Show    screen=wallet_confirm    title=Add wallet "My wallet"?    buttons=["Cancel", "Confirm"]

bip85.derive_mnemonic
    [Documentation]    BIP-85: derive a 12-word mnemonic at index 0, show it, close back to the derivation menu
    [Tags]    bip85    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/bip85.derive_mnemonic.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["12-word mnemonic", "18-word mnemonic", "24-word mnemonic", "WIF key (single private key)", "Master private key (xprv)", "Raw entropy (16-64 bytes)", "<BACK>"]
    Click Button    12-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=bip85_mnemonic    title=Derived 12-word mnemonic    note=index\: 0    buttons=["Use now (load to device)", "Show QR code", "Save to SD card", "OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Wallets", "Settings"]

host.setlabel
    [Documentation]    setlabel with no label is refused before any screen; setlabel asks for confirmation on the device, getlabel returns the new label
    [Tags]    host    usb
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.setlabel.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Host Request Should Return    setlabel    error\: Device label cannot be empty
    Host Request Should Return    getlabel    Specter-DIY
    Host Request And Confirm    setlabel Foo    Confirm    screen=prompt    title=\n\nSet device label to\: Foo\n    message=Current device label\: Specter-DIY    response=Foo
    Host Request Should Return    getlabel    Foo
    Host Request And Confirm    setlabel Bar    Cancel    response=error\: User cancelled
    Host Request Should Return    getlabel    Foo

host.backup
    [Documentation]    bip39: words that make no key are refused before any screen; a prompt lists the words; Cancel answers the cancellation, Confirm loads them
    [Tags]    host    usb
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.backup.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Host Request Should Return    bip39\: zebra    error\: Invalid mnemonic!
    Host Request And Confirm    bip39\: abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about    Cancel    screen=prompt    title=Load this mnemonic to memory?    message=Mnemonic\:    response=error\: User cancelled
    Host Request And Confirm    bip39\: abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about    Confirm    screen=prompt    title=Load this mnemonic to memory?    message=Mnemonic\:    response=success

host.signmessage
    [Documentation]    signmessage with another fingerprint or an unknown message encoding is refused before any screen; signmessage shows the text and path, confirm returns a base64 signature, cancel returns an error
    [Tags]    host    usb
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.signmessage.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Host Request Should Return    signmessage 00000000/84h/1h/0h/0/0 ascii\:hello specter    error\: Not my fingerprint
    Host Request Should Return    signmessage m/84h/1h/0h/0/0 hello specter    error\: Invalid message encoding!
    Host Request And Confirm    signmessage m/84h/1h/0h/0/0 ascii\:hello specter    Confirm    screen=prompt    title=Sign message with private key at m/84h/1h/0h/0/0?    response_regex=^[A-Za-z0-9+/\=]{88}\$
    Host Request And Confirm    signmessage m/84h/1h/0h/0/0 ascii\:hello specter    Cancel    response=error\: User cancelled

host.getrandom
    [Documentation]    getrandom with a negative count, or one over a thousand, is refused before any screen; the line of a negative count carries the count
    [Tags]    host    usb
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.getrandom.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Host Request Should Return    getrandom -1    error\: Seriously? -1 bytes? No...
    Host Request Should Return    getrandom 1001    error\: Sorry, 1k bytes max.

host.addwallet
    [Documentation]    addwallet asks for confirmation; decline is 'error: User cancelled', accept lists the wallet
    [Tags]    host    usb    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.addwallet.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Host Request And Confirm    addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/\*)    Cancel    screen=wallet_confirm    title=Add wallet "Legacy"?    response=error\: User cancelled
    Host Request Should Return    listwallets    ["Default"]
    Host Request And Confirm    addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/\*)    Confirm    response=success
    Host Request Should Return    listwallets    ["Default", "Legacy"]
    Click Button    Wallets
    Device Should Show    screen=menu    buttons=["Default", "Legacy", "<BACK>"]
    Click Button    <BACK>

host.sign_cancel
    [Documentation]    sign: the transaction confirmation appears; Cancel answers 'error: User cancelled' and signs nothing
    [Tags]    host    usb    signing    smoke
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.sign_cancel.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Host Request And Confirm    sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA    Cancel    screen=transaction    title_prefix=Inputs\:    response=error\: User cancelled

host.sign_confirm
    [Documentation]    sign: Confirm returns a PSBT carrying the same partial signatures as the legacy vector
    [Tags]    host    usb    signing
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.sign_confirm.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Host Request And Confirm    sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA    Confirm    screen=transaction    response_psbt_sigs_like=cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAAiAgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pUcwRAIgDf80duROzcio5iPQ/RbThlXHzr2tmqFaIHR1SOMHHT8CIDGUwTINLkmIk6onOGtlFSQYibQfjhIkRxmx1LJa0NNGAQAAAA\=\=

host.addwallet_foreign
    [Documentation]    addwallet with a key that is not ours asks 'None of the keys belong to the device' before the confirmation
    [Tags]    host    usb    wallets
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/host.addwallet_foreign.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Host Request And Confirm    addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/\*)    Cancel    screen=prompt    title=Warning!    message=None of the keys belong to the device.\n\nAre you sure you still want to add the wallet?    response=error\: User cancelled
    Host Request Should Return    listwallets    ["Default"]

settings.network_label
    [Documentation]    Settings names the network by its short name: Mainnet and Liquid after the picker, Regtest restored
    [Tags]    legacy_v1    settings
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/settings.network_label.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", "<BACK>"]
    Click Button    About this device
    Device Should Show    screen=alert    title=About this device    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons=["Generate new key", "Device settings"]
    Click Button    Generate new key
    Click Button    <DONE>
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Switch network (Regtest)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    Switch network (Regtest)
    Device Should Show    screen=menu    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", "<BACK>"]
    Click Button    Bitcoin Mainnet
    Device Should Show    screen=menu    buttons=["Switch network (Mainnet)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    Switch network (Mainnet)
    Click Button    Liquid Mainnet
    Device Should Show    screen=menu    buttons=["Switch network (Liquid)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    Switch network (Liquid)
    Click Button    Regtest
    Device Should Show    screen=menu    buttons=["Switch network (Regtest)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]

wipe.cancel
    [Documentation]    Wipe the device: Cancel returns to the Settings menu and keeps the key
    [Tags]    settings    wipe    test-quality
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wipe.cancel.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Click Button    Settings
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons_exact=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", "<BACK>"]
    Click Button    Wipe the device
    Device Should Show    screen=prompt    title=Wiping the device will erase everything in the internal storage!    message=This includes multisig wallet files, keys, apps data etc.\n\nBut it doesn't include files stored on SD card or smartcard.\n\nAre you sure?    buttons=["Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    buttons_exact=["Switch network (Regtest)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Host Request Should Return    fingerprint    73c5da0a
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons_exact=["Wallets", "Master public keys", "Deterministic derivation (BIP-85)", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

wipe.cancel_no_key
    [Documentation]    Wipe the device from the first-boot menu: Cancel returns to that menu
    [Tags]    settings    wipe    test-quality
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wipe.cancel_no_key.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons_exact=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", "<BACK>"]
    Click Button    Wipe the device
    Device Should Show    screen=prompt    title=Wiping the device will erase everything in the internal storage!    message=This includes multisig wallet files, keys, apps data etc.\n\nBut it doesn't include files stored on SD card or smartcard.\n\nAre you sure?    buttons=["Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    buttons_exact=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

home.menus_exact
    [Documentation]    Main menu and Settings menu on regtest: exactly these entries, no Blinding key and nothing else
    [Tags]    settings    smoke    test-quality
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/home.menus_exact.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons_exact=["Wallets", "Master public keys", "Deterministic derivation (BIP-85)", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons_exact=["Switch network (Regtest)", "Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=menu    buttons_exact=["Wallets", "Master public keys", "Deterministic derivation (BIP-85)", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

wipe.confirm
    [Documentation]    Wipe the device: Confirm erases the storage; the device boots into the PIN setup and has no key
    [Tags]    settings    wipe    test-quality
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wipe.confirm.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Click Button    Settings
    Click Button    Device settings
    Click Button    Wipe the device
    Device Should Show    screen=prompt    title=Wiping the device will erase everything in the internal storage!    message=This includes multisig wallet files, keys, apps data etc.\n\nBut it doesn't include files stored on SD card or smartcard.\n\nAre you sure?    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Choose your PIN code    note=Remember these words,they will stay the same on this device.
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    buttons_exact=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

pin.wrong_until_wipe
    [Documentation]    Ten wrong PINs wipe the device: the alerts count down from 9, the tenth wipes and reboots into the PIN setup
    [Tags]    pin    wipe    test-quality
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/pin.wrong_until_wipe.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Enter recovery phrase
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    <DONE>
    Click Button    Lock device
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    0000
    Device Should Show    screen=alert    title=PIN error    message=Invalid PIN!\n9 of 10 attempts left...    buttons_exact=["OK"]
    Click Button    OK
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Click Button    OK
    Enter PIN    0000
    Device Should Show    screen=alert    title=PIN error    message=Invalid PIN!\n1 of 10 attempts left...
    Click Button    OK
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    0000
    Device Should Show    screen=alert    title=Error!    message=Critical error, the device will be wiped.\n\nNo more PIN attempts!\nWipe!    buttons_exact=["OK"]
    Click Button    OK
    Device Should Show    screen=pin    title=Choose your PIN code    note=Remember these words,they will stay the same on this device.
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    buttons_exact=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

storage.flash_key_deleted
    [Documentation]    Flash storage: a key saved as My key is the one file Delete key lists; choosing it deletes the key, and OK shows the storage menu once
    [Tags]    storage
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/storage.flash_key_deleted.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["<NEXT>"]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=["<BACK>", "<DONE>"]
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    Flash & SD card storage
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", "<BACK>"]
    Click Button    Save key
    Device Should Show    screen=menu    title=Where to save?    note=Select media    buttons=["Internal flash", "SD card", "<BACK>"]
    Click Button    Internal flash
    Device Should Show    screen=input    title=Enter a name for this seed    note=Naming your seeds allows you to store multiple.\nGive each seed a unique name!
    Type Text    My key
    Click Button    <DONE>
    Device Should Show    screen=alert    title=Success!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", "<BACK>"]
    Click Button    Delete key
    Device Should Show    screen=menu    title=Select a file    buttons=["My key", "Cancel"]
    Click Button    My key
    Device Should Show    screen=alert    title=Success!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", "<BACK>"]
    Click Button    <BACK>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

xpubs.account_too_large
    [Documentation]    Master public keys: an account from 2^31 on is refused with the alert 'Application error' right after Done; OK returns to the main menu and the account is the one it was
    [Tags]    xpubs
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/xpubs.account_too_large.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["<NEXT>"]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=["<BACK>", "<DONE>"]
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Change account number", "Export multiple accounts"]
    Click Button    Change account number
    Device Should Show    screen=numeric_input    title=Enter account number    note=Current account number\: 0
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Application error    message=Account number too large    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Change account number", "Export multiple accounts"]
    Click Button    <BACK>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Settings"]

xpubs.range_too_large
    [Documentation]    Master public keys: a range whose last account is from 2^31 on is refused on 'Select a format' by either format and by Back, with the alert 'Application error', and nothing is written
    [Tags]    xpubs
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/xpubs.range_too_large.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key
    Click Button    Export multiple accounts
    Device Should Show    screen=numeric_input    title=Enter START account number    note=Current account number\: 0
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Enter END account number    note=Current account number\: 0
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select a format    buttons=["Specter-DIY (plaintext)", "Cold Card (json)", "<BACK>"]
    Click Button    Cold Card (json)
    Device Should Show    screen=alert    title=Application error    message=Account number too large    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key
    Click Button    Export multiple accounts
    Device Should Show    screen=numeric_input    title=Enter START account number
    Press Key    \uf00c
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select a format
    Click Button    <BACK>
    Device Should Show    screen=alert    title=Application error    message=Account number too large    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key
    Click Button    Export multiple accounts
    Device Should Show    screen=numeric_input    title=Enter START account number
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Enter END account number
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select a format
    Click Button    Specter-DIY (plaintext)
    Device Should Show    screen=alert    title=Application error    message=Account number too large    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

bip85.index_too_large
    [Documentation]    BIP-85: an index from 2^31 on is refused for every entry with the alert 'Error!' and nothing is derived or saved; OK returns to the main menu
    [Tags]    bip85
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/bip85.index_too_large.json
    ...    AND    Stop Device
    Enter PIN    1234
    Enter PIN    1234
    Click Button    Generate new key
    Click Button    <DONE>
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Deterministic derivation (BIP-85)", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["12-word mnemonic", "18-word mnemonic", "24-word mnemonic", "WIF key (single private key)", "Master private key (xprv)", "Raw entropy (16-64 bytes)", "<BACK>"]
    Click Button    12-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Deterministic derivation (BIP-85)", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    WIF key (single private key)
    Device Should Show    screen=numeric_input    title=Enter derivation index
    Enter Digits    99999999999999999999
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    Master private key (xprv)
    Device Should Show    screen=numeric_input    title=Enter derivation index
    Enter Digits    4294967297
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    Raw entropy (16-64 bytes)
    Device Should Show    screen=numeric_input    title=Enter derivation index
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Number of bytes to generate    note=16 <\= N <\= 64. Default\: 32
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    Raw entropy (16-64 bytes)
    Device Should Show    screen=numeric_input    title=Enter derivation index
    Enter Digits    2147483648
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Number of bytes to generate
    Enter Digits    15
    Press Key    \uf00c
    Device Should Show    screen=alert    title=Application error    message=Only 16-64 bytes can be generated with BIP-85    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Settings"]
