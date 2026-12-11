*** Settings ***
Documentation     Generated from spec/stories/qr_payloads_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
qr.wallet_export
    [Documentation]    The code of the export of the Default wallet says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.wallet_export.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Wallets
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default"]
    Click Button    Default
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=[" Settings", "Close"]
    Click Button    \uf013 Settings
    Device Should Show    screen=menu    title=Default    note=What do you want to do?    buttons=["Export wallet descriptor"]
    Click Button    Export wallet descriptor
    Device Should Show    screen=menu    title=Export wallet Default    buttons=["Show QR code"]
    Click Button    Show QR code
    Device Should Show    screen=qr_alert    title=Export wallet Default    message=Scan this QR code with compatible software wallet    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Export wallet Default

qr.mnemonic_plaintext
    [Documentation]    The code of the recovery phrase as Plaintext says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.mnemonic_plaintext.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Show recovery phrase"]
    Click Button    Show recovery phrase
    Device Should Show    screen=prompt    title=Warning    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    1234
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code"]
    Click Button    Show as QR code
    Device Should Show    screen=menu    title=Select encoding format    buttons=["SeedQR (digits)", "Compact SeedQR (binary)", "Plaintext"]
    Click Button    Plaintext
    Device Should Show    screen=qr_alert    title=Your mnemonic as QR code    message=abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about    buttons=["Toggle transcribe", "Close"]
    Click Button    Close
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code", "OK"]

qr.mnemonic_seedqr
    [Documentation]    The code of the recovery phrase as SeedQR (digits) says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.mnemonic_seedqr.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Show recovery phrase"]
    Click Button    Show recovery phrase
    Device Should Show    screen=prompt    title=Warning    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    1234
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code"]
    Click Button    Show as QR code
    Device Should Show    screen=menu    title=Select encoding format    buttons=["SeedQR (digits)", "Compact SeedQR (binary)", "Plaintext"]
    Click Button    SeedQR (digits)
    Device Should Show    screen=qr_alert    title=Your mnemonic as QR code    message=000000000000000000000000000000000000000000000003    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=000000000000000000000000000000000000000000000003    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=000000000000000000000000000000000000000000000003    buttons=["Toggle transcribe", "Close"]
    Click Button    Close
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code", "OK"]

qr.mnemonic_compact
    [Documentation]    The code of the recovery phrase as Compact SeedQR (binary) says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.mnemonic_compact.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Show recovery phrase"]
    Click Button    Show recovery phrase
    Device Should Show    screen=prompt    title=Warning    buttons=["Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Enter your PIN code
    Enter PIN    1234
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code"]
    Click Button    Show as QR code
    Device Should Show    screen=menu    title=Select encoding format    buttons=["SeedQR (digits)", "Compact SeedQR (binary)", "Plaintext"]
    Click Button    Compact SeedQR (binary)
    Device Should Show    screen=qr_alert    title=Your mnemonic as QR code    message=00000000000000000000000000000000    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=00000000000000000000000000000000    buttons=["Toggle transcribe", "Close"]
    Click Button    Toggle transcribe
    Current Screen Should Be    screen=qr_alert    title=Your mnemonic as QR code    message=00000000000000000000000000000000    buttons=["Toggle transcribe", "Close"]
    Click Button    Close
    Device Should Show    screen=mnemonic_export    title=Your recovery phrase\:    buttons=["Show as QR code", "OK"]

qr.bip85_mnemonic12
    [Documentation]    The code of the derived 12-word mnemonic says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_mnemonic12.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    12-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=bip85_mnemonic    title=Derived 12-word mnemonic    note=index\: 0    buttons=["Use now (load to device)", "Show QR code", "Save to SD card", "OK"]
    Click Button    Show QR code
    Device Should Show    screen=qr_alert    title=Derived 12-word mnemonic    note=index\: 0    message=prosper short ramp prepare exchange stove life snack client enough purpose fold    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.bip85_mnemonic18
    [Documentation]    The code of the derived 18-word mnemonic says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_mnemonic18.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    18-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=bip85_mnemonic    title=Derived 18-word mnemonic    note=index\: 0    buttons=["Use now (load to device)", "Show QR code", "Save to SD card", "OK"]
    Click Button    Show QR code
    Device Should Show    screen=qr_alert    title=Derived 18-word mnemonic    note=index\: 0    message=winter brother stamp provide uniform useful doctor prevent venue upper peasant auto view club next clerk tone fox    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.bip85_mnemonic24
    [Documentation]    The code of the derived 24-word mnemonic says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_mnemonic24.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    24-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=bip85_mnemonic    title=Derived 24-word mnemonic    note=index\: 0    buttons=["Use now (load to device)", "Show QR code", "Save to SD card", "OK"]
    Click Button    Show QR code
    Device Should Show    screen=qr_alert    title=Derived 24-word mnemonic    note=index\: 0    message=stick exact spice sock filter ginger museum horse kit multiply manual wear grief demand derive alert quiz fault december lava picture immune decade jaguar    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.bip85_wif
    [Documentation]    The code of the derived WIF key says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_wif.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    WIF key (single private key)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    title=Derived private key    note=index\: 0    message=L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr    buttons=["Save to SD card", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.bip85_xprv
    [Documentation]    The code of the derived master private key says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_xprv.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    Master private key (xprv)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    title=Derived master private key    note=index\: 0    message=xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG    buttons=["Save to SD card", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.bip85_entropy32
    [Documentation]    The code of the derived entropy of 32 bytes says what the legacy's says
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.bip85_entropy32.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Deterministic derivation (BIP-85)
    Device Should Show    screen=menu    title=What do you want to derive?
    Click Button    Raw entropy (16-64 bytes)
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Number of bytes to generate    note=16 <\= N <\= 64. Default\: 32
    Press Key    \uf00c
    Device Should Show    screen=qr_with_sd    title=Derived 32-byte entropy    note=index\: 0    message=e477d4694160a384b28ee2f72b54edcf0822fd6e1ee1780447455cdbed8f8c45    buttons=["Save to SD card", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to derive?

qr.xpub_single_key
    [Documentation]    The code of the master public key of Single key carries the origin and the SLIP-132 form, as the legacy's does, and its two switches give four positions
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_single_key.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_native_segwit
    [Documentation]    The code of the master public key of Single Native Segwit carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_native_segwit.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Single Native Segwit\nm/84h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_multisig_native
    [Documentation]    The code of the master public key of Multisig Native Segwit carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_multisig_native.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Multisig Native Segwit\nm/48h/1h/0h/2h
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZrDHj6SeBgJ1oz4Fae2N2eJNuWK3VTKDb2dzGpMFLUHLmtyDfen7AaQxwQ5mZnMyXdVrkEaoMLVTH8FmVBRVWPGFYWhmtDUGehGmq    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_taproot
    [Documentation]    The code of the master public key of Single Taproot carries the origin, and the screen has no switch of SLIP-132
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_taproot.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Single Taproot\nm/86h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/86h/1h/0h]tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_nested_segwit
    [Documentation]    The code of the master public key of Single Nested Segwit carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_nested_segwit.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Single Nested Segwit\nm/49h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/49h/1h/0h]upub5EFU65HtV5TeiSHmZZm7FUffBGy8UKeqp7vw43jYbvZPpoVsgU93oac7Wk3u6moKegAEWtGNF8DehrnHtv21XXEMYRUocHqguyjknFHYfgY    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_multisig_nested
    [Documentation]    The code of the master public key of Multisig Nested Segwit carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_multisig_nested.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=[" Back"]
    Click Button    Multisig Nested Segwit\nm/48h/1h/0h/1h
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/48h/1h/0h/1h]Upub5TJpKgtw4cBcaAom7tyqG1yU3gSsjTVPkwWuR97vgrChHsT4S6M9d3BJ3jRmUgCUJZ58GUZhkWt6eGUVM7sdizaeuZqvC61TGRSP43VHvGm    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_multisig
    [Documentation]    The code of the master public key of Multisig carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_multisig.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Multisig
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZrDHj6SeBgJ1oz4Fae2N2eJNuWK3VTKDb2dzGpMFLUHLmtyDfen7AaQxwQ5mZnMyXdVrkEaoMLVTH8FmVBRVWPGFYWhmtDUGehGmq    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_custom
    [Documentation]    The code of the master public key of a derivation typed on the keypad carries the origin and the SLIP-132 form
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_custom.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Enter custom derivation
    Device Should Show    screen=derivation_input    title=Enter derivation path
    Enter Digits    84h1h5h7h
    Press Key    \uf00c
    Device Should Show    screen=xpub    title=Your master public key    message=[73c5da0a/84h/1h/5h/7h]vpub5aWVWDwtCcMDbXxb3daLLcLuu1Wr6YcPmSLFPJ5oifFNYJdYZqYK6F8tCPNHRWByxULMw7ypnPU9yjYf5YXH8UP8C1avqMZKjv577Uks5CA    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]

qr.xpub_account1
    [Documentation]    The screen of a master public key on another account opens from the entry the tables hold no forms for
    [Tags]    qr    recorded
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/qr.xpub_account1.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Enter recovery phrase"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=[" Back", "Next word", " Done"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Change account number
    Device Should Show    screen=numeric_input    title=Enter account number    note=Current account number\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 1    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    Show more keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 1    buttons=[" Back"]
    Click Button    Single Native Segwit\nm/84h/1h/1h
    Device Should Show    screen=xpub    title=Your master public key    buttons=[" Save to SD", " Create wallet", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 1    buttons=["Single key", "Multisig", "Show more keys", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Settings"]
