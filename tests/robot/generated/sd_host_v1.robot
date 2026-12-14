*** Settings ***
Documentation     Generated from spec/stories/sd_host_v1.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
sd_host.list_after_save
    [Documentation]    SD card host: after the descriptor of the wallet is saved to the card, Open SD card file lists it under its kind and Cancel returns to the main menu
    [Tags]    recorded    legacy_sim    sd
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/sd_host.list_after_save.json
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
    Click Button    Export wallet descriptor
    Device Should Show    screen=menu    title=Export wallet Default    buttons=["Show QR code", "Save to SD card", " Back"]
    Click Button    Save to SD card
    Device Should Show    screen=alert    title=Success!    buttons=[" Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=Export wallet Default    buttons=["Show QR code", "Save to SD card", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=wallet_address    note=Receiving address \#0    title_prefix=Default\ \ \#    buttons=["", "", " Settings", "Close"]
    Click Button    Close
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Default", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
    Click Button    Open SD card file
    Device Should Show    screen=menu    title=Select a file    buttons=["Default.json", "Cancel"]
    Click Button    Cancel
    Device Should Show    screen=menu    title=What do you want to do?    buttons=["Wallets", "Master public keys", "Scan QR code", "Open SD card file", "Lock device", "Settings"]
