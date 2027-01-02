*** Settings ***
Documentation     The journeys of the Krux frontend over the loopback, with the keys of the
...               device. The numbers and the divergences are in docs/krux.md; the
...               comparison with the upstream is made by the tools named there. This suite is
...               the journey as a person makes it, read from what the console hears. The account
...               key and the addresses on mainnet are those of the test vector of BIP-84; on
...               the testnet, those embit derives (the library of the upstream), the same
...               words at m/84h/1h/0h.
Library           KruxLoopback.py    artifacts=${ARTIFACTS}
Suite Setup       Start Krux Device
Suite Teardown    Stop Krux Device

*** Variables ***
${TWELVE}         abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about
${TWENTYFOUR}    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art
${XPUB}           xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V
${ZPUB}           zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs
${FIRST}          0. bc1qcr8te4kr
${FIRST_CHANGE}   0. bc1q8c6fshw2
${TPUB}           tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M
${VPUB}           vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc
${TFIRST}         0. tb1q6rz28mcf
${TFIRST_CHANGE}  0. tb1q9u62588s
${ARTIFACTS}       ${OUTPUT DIR}${/}screens

*** Test Cases ***
The Device Boots Into The Disclaimer Of The Krux Frontend
    Frontend Should Be    krux
    Device Should Show Screen    Disclaimer.show    message=Krux is a research and development project

The First Press Wakes The Buttons And The Second Acknowledges The Disclaimer
    Press Button    PRESS
    Device Should Show Screen    Disclaimer._acknowledge    note=focus=0
    ...    buttons=['I understand', 'Shutdown']
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    note=focus=0
    ...    buttons=['Load Mnemonic', 'New Mnemonic', 'Settings', 'Tools', 'About']

PAGE And PAGE_PREV Move The Focus Of The Login Menu
    Start Krux Device
    Press Button    PRESS
    Press Button    PRESS
    Press Button    KEY1
    Device Should Show Screen    Menu.run_loop    note=focus=1
    Press Button    KEY1
    Press Button    KEY1
    Device Should Show Screen    Menu.run_loop    note=focus=3
    Press Button    KEY2
    Device Should Show Screen    Menu.run_loop    note=focus=2

The Settings Menu Lists What The Upstream Lists And Its Back Ends At The Login Menu
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    buttons=['Default Wallet', 'Encryption', 'Hardware', 'Language', 'Persist', 'Security', 'Appearance', 'Factory Settings', '< Back']
    Press Button    KEY2
    Press Button    PRESS
    # the message of the card stays for its two and a half seconds, then any button ends it
    Device Should Show Screen    Page.flash_text    message=SD card not detected.
    Sleep    3s
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    buttons=['Load Mnemonic', 'New Mnemonic', 'Settings', 'Tools', 'About']

The Default Wallet Settings Turn And The Script Type Follows The Policy
    Start Krux Device
    Press Button    PRESS
    Press Button    PRESS
    Press Button    KEY1
    Press Button    KEY1
    Press Button    PRESS
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    buttons=['Network', 'Policy Type', 'Script Type', '< Back']
    Press Button    PRESS
    # the device was started on the testnet of the library: that is the setting's value
    Device Should Show Screen    SettingsPage.category_setting    title=Network    message=test
    Press Button    KEY1
    Device Should Show Screen    SettingsPage.category_setting    title=Network    message=main
    Press Button    KEY1
    Device Should Show Screen    SettingsPage.category_setting    title=Network    message=test
    Press Button    PRESS
    Press Button    KEY1
    Press Button    PRESS
    Device Should Show Screen    SettingsPage.category_setting    title=Policy Type    message=Single-sig
    Press Button    KEY1
    Device Should Show Screen    SettingsPage.category_setting    title=Policy Type    message=Multisig
    Press Button    PRESS
    Press Button    KEY1
    Press Button    PRESS
    # the policy links the script types: Multisig takes the 48s
    Device Should Show Screen    SettingsPage.category_setting    title=Script Type    message=Native Segwit - 48
    Press Button    KEY2
    Device Should Show Screen    SettingsPage.category_setting    title=Script Type    message=Nested Segwit - 48
    Press Button    PRESS
    Press Button    KEY2
    Press Button    PRESS
    Device Should Show Screen    SettingsPage.category_setting    title=Policy Type    message=Multisig
    Press Button    KEY2
    Press Button    PRESS
    Press Button    KEY1
    Press Button    PRESS
    # the multisig type kept is not one of the single-sig: the default is shown
    Device Should Show Screen    SettingsPage.category_setting    title=Script Type    message=Native Segwit - 84

A Wallet Is Loaded And The Home Menu Lists What The Upstream Lists
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Device Should Show Screen    Menu.run_loop    buttons=['Backup Mnemonic', 'Extended Public Key', 'Wallet', 'Address', 'Sign', 'Reboot']
    Run Keyword And Expect Error    *Checksum failure*    Load Mnemonic
    ...    abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo
    Device Should Show Screen    Menu.run_loop    buttons=['Backup Mnemonic', 'Extended Public Key', 'Wallet', 'Address', 'Sign', 'Reboot']

The Account Key Is Shown As Text With The Path Of The Test Vector Of BIP-84
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Extended Public Key
    Device Should Show Screen    Menu.run_loop    buttons=['XPUB - Text', 'XPUB - QR Code', 'ZPUB - Text', 'ZPUB - QR Code', '< Back']
    Tap Button    XPUB - Text
    ${xpub_line1}=    Set Variable    xpub6CatWdiZiodmUeTDp8LT5
    Device Should Show Screen    PubkeyView._pub_key_text    message=${xpub_line1}
    Device Should Show Screen    PubkeyView._pub_key_text    message=↳ m/84h/0h/0h
    ...    buttons=['Save to SD card', '< Back']
    Tap Button    < Back
    Tap Button    ZPUB - Text
    ${zpub_line1}=    Set Variable    zpub6rFR7y4Q2AijBEqTUquh
    Device Should Show Screen    PubkeyView._pub_key_text    message=${zpub_line1}

On The Testnet The Account Key And The Addresses Are Those embit Derives
    Start Krux Device
    Load Mnemonic    ${TWELVE}
    Device Should Show Screen    Menu.run_loop    buttons=['Backup Mnemonic', 'Extended Public Key', 'Wallet', 'Address', 'Sign', 'Reboot']
    Tap Button    Extended Public Key
    Tap Button    ZPUB - Text
    ${vpub_line1}=    Set Variable    vpub5Y6cjg78GGuNLsaPhmYsi
    Device Should Show Screen    PubkeyView._pub_key_text    message=${vpub_line1}
    Device Should Show Screen    PubkeyView._pub_key_text    message=↳ m/84h/1h/0h
    Tap Button    < Back
    Tap Button    < Back
    Tap Button    Address
    Tap Button    List Addresses
    Tap Button    Change
    Device Should Show Screen    Addresses.list_address_type    note=focus=0 first=0 branch=1
    Button Label Should Start With    0    ${TFIRST_CHANGE}

The QR Of The Account Key Ends In Its Menu
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Extended Public Key
    Tap Button    XPUB - QR Code
    Device Should Show Screen    SeedQRView.display_qr    message=XPUB
    Press Button    KEY1
    Device Should Show Screen    SeedQRView.display_qr    message=XPUB    note=ENTER: the menu of the QR
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop
    ...    buttons=['Return to QR Viewer', 'Toggle Brightness', 'Save QR Image to SD Card', 'Print as QR', '< Back to Menu']
    Press Button    KEY1
    Press Button    PRESS
    Device Should Show Screen    SeedQRView.display_qr    message=XPUB
    # the menu opens on its first item each time: Back to Menu ends the code's screen
    Press Button    PRESS
    Press Button    KEY2
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    buttons=['XPUB - Text', 'XPUB - QR Code', 'ZPUB - Text', 'ZPUB - QR Code', '< Back']

The Receiving Addresses Are Those Of The Test Vector Of BIP-84
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Address
    Device Should Show Screen    Menu.run_loop    buttons=['Scan Address', 'List Addresses', 'Export Addresses', '< Back']
    Tap Button    List Addresses
    Device Should Show Screen    Menu.run_loop    buttons=['Receive', 'Change', '< Back']
    Tap Button    Receive
    Device Should Show Screen    Addresses.list_address_type    note=focus=0
    Button Label Should Start With    0    ${FIRST}
    Press Button    PRESS
    Press Button    PRESS
    Device Should Show Screen    SeedQRView.display_qr    message=0. bc1q cr8t e4kr 609g cawu tmrz a0j4 xv80 jy8z 306f yu

An Address Is Shown As A QR Code With Its Number
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Address
    Tap Button    List Addresses
    Tap Button    Receive
    Device Should Show Screen    Addresses.list_address_type    note=focus=0
    Button Label Should Start With    0    ${FIRST}

A Passphrase Is Asked For Before The Wallet Takes One
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Wallet
    Device Should Show Screen    Menu.run_loop    buttons=['Wallet Descriptor', 'Passphrase', 'Customize', 'BIP85', 'Mnemonic XOR', '< Back']
    Tap Button    Passphrase
    Device Should Show Screen    Page.prompt    message=Add or change wallet    buttons=['No', 'Yes']
    # No: the Wallet menu again, the wallet as it was
    Tap Button    No
    Device Should Show Screen    Menu.run_loop    buttons=['Wallet Descriptor', 'Passphrase', 'Customize', 'BIP85', 'Mnemonic XOR', '< Back']

A Way That Is Not Built Says So
    Start Krux Device    network=main
    Load Mnemonic    ${TWELVE}
    Tap Button    Sign
    Tap Button    PSBT
    Device Should Show Screen    specte-krux: not built    message=not built in this frontend
    Press Button    PRESS
    Device Should Show Screen    Menu.run_loop    buttons=['PSBT', 'Message', '< Back']

The Lines Of Other Frontends Are Refused, Never Answered
    Start Krux Device
    Press Button    PRESS
    Press Button    PRESS
    Line Should Be Refused    {"cmd":"pin","value":"1234"}    takes no typed text
    Line Should Be Refused    {"cmd":"qr","frame":"ur:crypto-psbt/1-2/lbbox"}    no scan is open
    Line Should Be Refused    {"cmd":"mnemonic","value":"abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo"}    Checksum failure

A Plaintext Mnemonic QR Is Read Into The Editor, Twelve Words And Twenty-Four That Verify
    Start Krux Device    network=main
    # a fresh boot: the disclaimer; the first press wakes the buttons, the second acknowledges
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Device Should Show Screen    QRCodeCapture.qr_capture_loop    title=Press PAGE to toggle mode
    Scan Frame    ${TWELVE}
    Device Should Show Screen    MnemonicEditor.edit    note=focus=25 checksum=true
    Tap Button    Go
    Device Should Show Screen    Login._wallet_info_menu    buttons=['Load Wallet', 'Passphrase', 'Customize', '< Back']
    Tap Button    Load Wallet
    Device Should Show Screen    Menu.run_loop    buttons=['Backup Mnemonic', 'Extended Public Key', 'Wallet', 'Address', 'Sign', 'Reboot']
    # twenty-four words, the entropy of all zeros in 32 bytes
    Start Krux Device    network=main
    # a fresh boot: the disclaimer; the first press wakes the buttons, the second acknowledges
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Scan Frame    ${TWENTYFOUR}
    Device Should Show Screen    MnemonicEditor.edit    note=focus=25 checksum=true
    Tap Button    Go
    Device Should Show Screen    Login._wallet_info_menu    buttons=['Load Wallet', 'Passphrase', 'Customize', '< Back']
    Tap Button    Load Wallet
    Device Should Show Screen    Menu.run_loop    buttons=['Backup Mnemonic', 'Extended Public Key', 'Wallet', 'Address', 'Sign', 'Reboot']
    # a frame that is no mnemonic says so, and no frame is taken where no scan is open
    Start Krux Device    network=main
    # a fresh boot: the disclaimer; the first press wakes the buttons, the second acknowledges
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Press Button    PRESS
    Line Should Be Refused    {"cmd":"mnemonic","value":"abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo"}    Checksum failure
    Scan Frame    hello world, not a mnemonic
    Device Should Show Screen    specte-krux: not built    message=not built in this frontend
    Line Should Be Refused    {"cmd":"qr","frame":"${TWELVE}"}    no scan is open
