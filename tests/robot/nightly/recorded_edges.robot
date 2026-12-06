*** Settings ***
Documentation     Generated from spec/stories/recorded_edges.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
edge.001
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.001.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Load key
    Device Should Show    screen=menu    title=Select a file    buttons=["Cancel"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.002
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.002.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    USB communication
    Device Should Show    screen=host_settings    title=USB communication    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.003
    [Documentation]    Recorded:     Default  #708092 
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.003.json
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
    Click Button    \uf053
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]

edge.004
    [Documentation]    Recorded:     Default  #708092 
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.004.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["Close", "", "", " Settings"]

edge.005
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.005.json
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
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]

edge.006
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.006.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.007
    [Documentation]    Recorded: Select the key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.007.json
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
    Click Button    Close
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 0    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]

edge.008
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.008.json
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

edge.009
    [Documentation]    Recorded: Enter your recovery phrase
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.009.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Enter recovery phrase
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=["fix"]
    Enter Mnemonic    abandon abandon abandon abandon abandon abandon abandon abandon abandon about abandon about
    Device Should Show    screen=mnemonic_recover    title=Enter your recovery phrase    buttons=["fix"]

edge.010
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.010.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Import recovery phrase
    Device Should Show    screen=menu    title=What to use for import?    note=\n    buttons=["Scan QR code", "Open SD card file", " Back"]
    Click Button    Scan QR code
    Device Should Show    screen=progress    title=Scanning...    buttons=["Cancel"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.011
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.011.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    About this device
    Device Should Show    screen=alert    title=About this device    buttons=["Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.012
    [Documentation]    Recorded: First enter your old PIN code
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.012.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Change PIN code
    Device Should Show    screen=pin    title=First enter your old PIN code    buttons=["Next ", " Cancel"]
    Enter Digits    1
    Device Should Show    screen=pin    title=First enter your old PIN code    buttons=["Next ", " Cancel"]

edge.013
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.013.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.014
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.014.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Import recovery phrase
    Device Should Show    screen=menu    title=What to use for import?    note=\n    buttons=["Scan QR code", "Open SD card file", " Back"]
    Click Button    Open SD card file
    Device Should Show    screen=alert    title=Host error    buttons=["OK"]
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.015
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.015.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Import recovery phrase
    Device Should Show    screen=menu    title=What to use for import?    note=\n    buttons=["Scan QR code", "Open SD card file", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.016
    [Documentation]    Recorded: Error!
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.016.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    QR scanner
    Device Should Show    screen=host_settings    title=QR scanner    note=No Scanner Detected    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]

edge.017
    [Documentation]    Recorded: Error!
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.017.json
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
    Click Button    Confirm
    Device Should Show    screen=alert    title=Error!    buttons=["OK"]

edge.018
    [Documentation]    Recorded: Device settings
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.018.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]

edge.019
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.019.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Reboot
    Device Should Show    screen=prompt    title=Reboot the device?    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.020
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.020.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Wipe the device
    Device Should Show    screen=prompt    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]

edge.021
    [Documentation]    Recorded: What do you want to derive?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.021.json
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
    Click Button    OK
    Device Should Show    screen=menu    title=What do you want to derive?    buttons=["WIF key (single private key)", "Master private key (xprv)", " Back"]

edge.022
    [Documentation]    Recorded: Enter derivation index
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.022.json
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
    Click Button    18-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0

edge.023
    [Documentation]    Recorded: Scanning...
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.023.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Scan QR code
    Device Should Show    screen=progress    title=Scanning...    buttons=["Cancel"]

edge.024
    [Documentation]    Recorded: Host error
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.024.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Open SD card file
    Device Should Show    screen=alert    title=Host error    buttons=["OK"]

edge.025
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.025.json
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
    Click Button    Switch network (Mainnet)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.026
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.026.json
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
    Click Button    Liquid Mainnet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Switch network (Liquid)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.027
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.027.json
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
    Click Button    Testnet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Switch network (Testnet)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.028
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.028.json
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
    Click Button    Signet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Switch network (Signet)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.029
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.029.json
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
    Click Button    Regtest
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]

edge.030
    [Documentation]    Recorded: Enter your PIN code
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.030.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new    title=Your recovery phrase\:    buttons=[" Back", " Done"]
    Click Button    \uf00c Done
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Lock device
    Device Should Show    screen=pin    title=Enter your PIN code    buttons=["Next "]
    Enter Digits    1
    Device Should Show    screen=pin    title=Enter your PIN code    buttons=["Next "]

edge.031
    [Documentation]    Recorded: Communication settings
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.031.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    USB communication
    Device Should Show    screen=host_settings    title=USB communication    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]

edge.032
    [Documentation]    Recorded: Communication settings
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.032.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code    buttons=["Next "]
    Enter PIN    1234
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Generate new key", "Enter recovery phrase", "Import recovery phrase", "Load key", "Device settings"]
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]
    Click Button    Communication
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]
    Click Button    QR scanner
    Device Should Show    screen=host_settings    title=QR scanner    note=No Scanner Detected    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]

edge.033
    [Documentation]    Recorded: Communication settings
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.033.json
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
    Click Button    Cancel
    Device Should Show    screen=menu    title=Communication settings    buttons=["USB communication", "QR scanner", "SD card", " Back"]

edge.034
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.034.json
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
    Click Button    Single Native Segwit\nm/84h/1h/0h
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]

edge.035
    [Documentation]    Recorded: Select the key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.035.json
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

edge.036
    [Documentation]    Recorded: Saved!
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.036.json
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
    Click Button    Export all keys for this account
    Device Should Show    screen=menu    title=Select a format    buttons=["Specter-DIY (plaintext)", "Cold Card (json)", " Back"]
    Click Button    Specter-DIY (plaintext)
    Device Should Show    screen=alert    title=Saved!    buttons=["Close"]

edge.037
    [Documentation]    Recorded: Select a format
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.037.json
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
    Click Button    Export multiple accounts
    Device Should Show    screen=numeric_input    title=Enter START account number    note=Current account number\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=numeric_input    title=Enter END account number    note=Current account number\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select a format    buttons=["Specter-DIY (plaintext)", "Cold Card (json)", " Back"]

edge.039
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.039.json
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
    Click Button    Change account number
    Device Should Show    screen=numeric_input    title=Enter account number    note=Current account number\: 0
    Enter Digits    1
    Press Key    \uf00c
    Device Should Show    screen=menu    title=Select the key    note=Current account number\: 1    buttons=["Single key", "Multisig", "Show more keys", "Change account number", "Enter custom derivation", "Export multiple accounts", " Back"]
    Click Button    Single key
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]

edge.040
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.040.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.041
    [Documentation]    Recorded: Enter derivation index
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.041.json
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
    Click Button    24-word mnemonic
    Device Should Show    screen=numeric_input    title=Enter derivation index    note=Default\: 0

edge.042
    [Documentation]    Recorded: Enter derivation index
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.042.json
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

edge.043
    [Documentation]    Recorded: Enter derivation index
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.043.json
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

edge.044
    [Documentation]    Recorded: Enter derivation index
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.044.json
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

edge.045
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.045.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.046
    [Documentation]    Recorded: Device settings
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.046.json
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
    Click Button    Device settings
    Device Should Show    screen=menu    title=Device settings    buttons=["Communication", "About this device", "Change PIN code", "Reboot", "Wipe the device", " Back"]

edge.047
    [Documentation]    Recorded: About this device
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.047.json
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
    Click Button    About this device
    Device Should Show    screen=alert    title=About this device    buttons=["Close"]

edge.048
    [Documentation]    Recorded: Enter your PIN code
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.048.json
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
    Device Should Show    screen=prompt    title=Warning    buttons=["Cancel", "Confirm", "Cancel", "Confirm"]
    Click Button    Confirm
    Device Should Show    screen=pin    title=Enter your PIN code    buttons=["Next "]

edge.049
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.049.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.050
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.050.json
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
    Click Button    Multisig Native Segwit\nm/48h/1h/0h/2h
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]

edge.051
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.051.json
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

edge.052
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.052.json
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

edge.053
    [Documentation]    Recorded: Your master public key
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.053.json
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
    Click Button    Multisig Nested Segwit\nm/48h/1h/0h/1h
    Device Should Show    screen=xpub    title=Your master public key    buttons=["Close", " Save to SD", " Create wallet", " Save to SD", " Create wallet"]

edge.054
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.054.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.055
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.055.json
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
    Click Button    Export all keys for this account
    Device Should Show    screen=menu    title=Select a format    buttons=["Specter-DIY (plaintext)", "Cold Card (json)", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]

edge.056
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.056.json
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
    Click Button    Liquid Testnet
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Switch network (Liquid Testnet)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.057
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.057.json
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
    Click Button    Liquid Regtest
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Switch network (Liquid Regtest)
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Bitcoin Mainnet", "Liquid Mainnet", "Testnet", "Signet", "Regtest", "Liquid Testnet", "Liquid Regtest", " Back"]

edge.058
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.058.json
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
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]

edge.059
    [Documentation]    Recorded: What do you want to do?
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.059.json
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
    Click Button    Liquid Regtest
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings", "About this device", " Back"]
    Click Button    Flash & SD card storage
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Save key", "Load key", "Delete key", " Back"]

edge.060
    [Documentation]    Recorded: Select a file
    [Tags]    recorded    legacy_sim    edge
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/edge.060.json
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
    Click Button    Load key
    Device Should Show    screen=menu    title=Select a file    buttons=["Cancel"]
