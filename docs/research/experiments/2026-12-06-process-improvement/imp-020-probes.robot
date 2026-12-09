*** Settings ***
Documentation     Generated from spec/stories/zz_probe.json by tools/gen_robot.py - do not edit.
Library           specter_harness.keywords.SpecterLibrary
Suite Teardown    Stop Device

*** Variables ***
${SPECTER_TARGET}       spec
${SPECTER_NETWORK}      regtest

*** Test Cases ***
probe.storage_save_back
    [Documentation]    save a key, then Back: the settings menu with one press
    [Tags]    probe
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/probe.storage_save_back.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    buttons=["Generate new key"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new
    Click Button    \uf00c Done
    Device Should Show    screen=menu    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings"]
    Click Button    Flash & SD card storage
    Device Should Show    screen=menu    buttons=["Save key", "Load key", "Delete key", " Back"]
    Click Button    Save key
    Device Should Show    screen=menu    title=Where to save?
    Click Button    Internal flash
    Device Should Show    screen=input    title=Enter a name for this seed
    Type Text    probe
    Click Button    \uf00c Done
    Device Should Show    screen=alert    title=Success!
    Click Button    OK
    Device Should Show    screen=menu    buttons=["Save key", "Load key", "Delete key", " Back"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings"]
    Click Button    \uf053 Back
    Device Should Show    screen=menu    buttons=["Wallets", "Master public keys", "Settings"]

probe.storage_save_load_cancel
    [Documentation]    save a key, Load key, Cancel: the settings menu with one press
    [Tags]    probe
    [Setup]    Start Device    target=${SPECTER_TARGET}    network=${SPECTER_NETWORK}
    [Teardown]    Run Keywords    Save Story Trace    ${OUTPUT DIR}/traces/${SPECTER_TARGET}/probe.storage_save_load_cancel.json
    ...    AND    Stop Device
    Enter PIN    1234
    Device Should Show    screen=pin    title=Confirm your PIN code
    Enter PIN    1234
    Device Should Show    screen=menu    buttons=["Generate new key"]
    Click Button    Generate new key
    Device Should Show    screen=mnemonic_new
    Click Button    \uf00c Done
    Device Should Show    screen=menu    buttons=["Wallets", "Master public keys", "Settings"]
    Click Button    Settings
    Device Should Show    screen=menu    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings"]
    Click Button    Flash & SD card storage
    Device Should Show    screen=menu    buttons=["Save key", "Load key", "Delete key", " Back"]
    Click Button    Save key
    Device Should Show    screen=menu    title=Where to save?
    Click Button    Internal flash
    Device Should Show    screen=input    title=Enter a name for this seed
    Type Text    probe
    Click Button    \uf00c Done
    Device Should Show    screen=alert    title=Success!
    Click Button    OK
    Device Should Show    screen=menu    buttons=["Save key", "Load key", "Delete key", " Back"]
    Click Button    Load key
    Device Should Show    screen=menu    title=Select a file    buttons=["probe"]
    Click Button    Cancel
    Device Should Show    screen=menu    buttons=["Flash & SD card storage", "Enter passphrase", "Show recovery phrase", "Device settings"]
