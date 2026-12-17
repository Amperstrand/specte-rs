*** Settings ***
Documentation     The trusted reader on a Satochip: the device of specte-rs (one wallet, one
...               renderer) shows a transaction, nobody's signature leaves the card before it is
...               approved on the device, and a private Bitcoin Core on regtest takes what the
...               card signed.
...
...               Simulator, factory-fresh (default; the test vector is written through the
...               device, as the first use of a card is):
...               robot --pythonpath rust/board/tools tests/robot/trusted_reader
...               A card in a reader of the bench (non-mutating journeys only; the lease of the
...               place is held by the caller):
...               robot --variable CARD_SOCKET:/path/of/the/relay.sock ...
...               The desktop window instead of the console (needs a DISPLAY):
...               ... --variable SURFACE:window
...               The card behind a pcscd of the run too, as a reader of pcscd (the path of the card
...               of the bench; needs docker):
...               ... --variable CARD_VIA:pcsc
...               The card taken out and put back while the device is up is a story of that card
...               only (its bridge plays the hands of the user); it is skipped elsewhere.
Library           trusted_reader.TrustedReaderLibrary    out=${OUTPUT DIR}/run
Suite Setup       Take The Card
Suite Teardown    Stop Everything

*** Variables ***
${CARD SOCKET}    ${EMPTY}          # a relay served already (a real card); empty: the simulator
${CARD VERSION}   0.14-0.2          # the applet of the simulator
${SURFACE}        loopback          # loopback | window
${CARD VIA}       sim               # sim: the applet on a TCP port | pcsc: behind a pcscd of the run, a reader "SatochipSim"
${CARD PIN}       1234              # test material (journey.PIN), the PIN of the test card

*** Test Cases ***
The device boots on the card and keeps its key behind the PIN
    Start Trusted Reader    surface=${SURFACE}
    Device Identity Should Name The Card
    Locked Device Should Refuse The Key
    ${picture}=    Capture Panel    boot-pin
    [Teardown]    Log    ${picture}

The card's key is the test vector
    ${provision}=    Evaluate    '${CARD SOCKET}' == '${EMPTY}'
    Unlock Card    pin=${CARD PIN}    provision=${provision}
    Card Key Should Be The Test Vector
    Capture Panel    main-menu

A transaction is shown, approved on the device, signed by the card and mined by Core
    Start Isolated Regtest
    Fund Card Account
    Request Transaction Signature
    ${review}=    Capture Panel    review
    ${said}=    Transaction Review Should Be Shown    picture=${review}
    Log    ${said}
    ${signed}=    Approve Transaction
    ${txid}=    Signature Should Be Judged By Regtest    ${signed}
    Log    the card signed; Core mined ${txid}
    Capture Panel    signed

The card leaves while a transaction is on screen: nothing is signed, and it comes back
    Skip If    '${CARD VIA}' != 'pcsc'    the hands of the user need the bridge of a virtual card
    Start Isolated Regtest
    Fund Card Account
    Request Transaction Signature
    ${review}=    Capture Panel    review-card-in-hand
    Take The Card Out
    ${said}=    Tap Should Be Refused By The Card
    Log    ${said}
    Capture Panel    nothing-signed
    Tap    OK
    The Panel Should Ask For The Pin
    Capture Panel    pin-after-the-card-left
    Locked Device Should Refuse The Key
    Put The Card Back
    Unlock Card    pin=${CARD PIN}
    Card Key Should Be The Test Vector
    Request Transaction Signature
    ${signed}=    Approve Transaction
    ${txid}=    Signature Should Be Judged By Regtest    ${signed}
    Log    the card is back; it signed; Core mined ${txid}
    Capture Panel    signed-after-the-card-came-back

Nothing of the card was changed
    Stop Trusted Reader
    Run Keyword If    '${CARD SOCKET}' != '${EMPTY}'    Card Status Should Be As It Was
    ${status}=    Card Status
    Should Contain    ${status}    set up

*** Keywords ***
Take The Card
    ${on simulator}=    Evaluate    '${CARD SOCKET}' == '${EMPTY}'
    Run Keyword If    '${CARD VIA}' == 'sim' and ${on simulator}    Start Simulator Card    version=${CARD VERSION}
    Run Keyword If    '${CARD VIA}' == 'pcsc' and ${on simulator}    Start Virtual Card    version=${CARD VERSION}
    Run Keyword If    '${CARD SOCKET}' != '${EMPTY}'    Use Served Card    socket_=${CARD SOCKET}
    ${status}=    Card Status
    Log    ${status}
