*** Settings ***
Documentation     Generated from spec/stories/wallet_types_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
wallet_type.taproot_recommended
    [Documentation]    Wallet type menu: with a Taproot key (m/86h) Taproot is listed first, then Native Segwit, Nested Segwit, Legacy
    [Tags]    xpubs    wallet_type
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallet_type.taproot_recommended.json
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
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Single Taproot\nm/86h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    \uf067 Create wallet
    Device Should Show    screen=menu    title=Select wallet type to create    buttons_exact=["Taproot", "Native Segwit", "Nested Segwit", "Legacy", "Back"]

wallet_type.nested_segwit_recommended
    [Documentation]    Wallet type menu: with a Nested Segwit key (m/49h) Nested Segwit is listed first, then Native Segwit, Legacy, Taproot
    [Tags]    xpubs    wallet_type
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallet_type.nested_segwit_recommended.json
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
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Single Nested Segwit\nm/49h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    \uf067 Create wallet
    Device Should Show    screen=menu    title=Select wallet type to create    buttons_exact=["Nested Segwit", "Native Segwit", "Legacy", "Taproot", "Back"]

wallet_type.legacy_custom_derivation
    [Documentation]    Wallet type menu: with a Legacy key typed on the custom derivation screen (m/44h/1h/0h) Legacy is listed first, then Native Segwit, Nested Segwit, Taproot
    [Tags]    xpubs    wallet_type
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallet_type.legacy_custom_derivation.json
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
    Click Button    Enter custom derivation
    Device Should Show    screen=derivation_input    title=Enter derivation path
    Enter Digits    44h1h0h
    Device Should Show    screen=derivation_input    title=Enter derivation path
    Press Key    \uf00c
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", "Create wallet"]
    Click Button    \uf067 Create wallet
    Device Should Show    screen=menu    title=Select wallet type to create    buttons_exact=["Legacy", "Native Segwit", "Nested Segwit", "Taproot", "Back"]

wallet_type.multisig_no_recommendation
    [Documentation]    Wallet type menu: with a Multisig key (m/48h) no type is recommended and no section is shown, the four types follow in the order of the source
    [Tags]    xpubs    wallet_type
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/wallet_type.multisig_no_recommendation.json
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
    Click Button    Multisig
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    \uf067 Create wallet
    Device Should Show    screen=menu    title=Select wallet type to create    buttons_exact=["Native Segwit", "Nested Segwit", "Legacy", "Taproot", "Back"]
