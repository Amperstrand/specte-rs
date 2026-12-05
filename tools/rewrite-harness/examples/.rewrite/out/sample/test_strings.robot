*** Settings ***
Library    utils.py

*** Test Cases ***
Normalize Lowercases And Strips
    ${result}=    Normalize    ${SPACE}${SPACE}Hello World${SPACE}
    Should Be Equal    ${result}    hello world

Count Vowels Ignores Case
    [Tags]    fast
    ${count}=    Count Vowels    AEIOU
    Should Be Equal    ${count}    ${5}
    ${count}=    Count Vowels    xyz
    Should Be Equal    ${count}    ${0}

Normalize Empty
    Run Keyword And Expect Error    ValueError: *empty*    Normalize    ${EMPTY}
