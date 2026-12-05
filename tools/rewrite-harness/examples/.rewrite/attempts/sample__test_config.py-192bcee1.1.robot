*** Settings ***
Library    utils.py
Library    Collections

*** Test Cases ***
Defaults
    [Tags]    smoke
    ${cfg}=    Load Config    ${EMPTY}
    ${retries}=    Get From Dictionary    ${cfg}    retries
    Should Be Equal    ${retries}    ${3}
    ${name}=    Get From Dictionary    ${cfg}    name
    Should Be Equal    ${name}    default

Remote
    [Tags]    robot:skip
    ${cfg}=    Load Config    http://example.invalid
    ${name}=    Get From Dictionary    ${cfg}    name
    Should Be Equal    ${name}    remote
