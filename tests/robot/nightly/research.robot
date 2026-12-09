*** Settings ***
Documentation     Generated from spec/stories/research.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
edge.xpub-repeat
    [Documentation]    Edge: master public key screen can be reopened repeatedly in one session
    [Tags]    edge    legacy_sim    long-session
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.xpub-repeat.json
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
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Master public keys
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
