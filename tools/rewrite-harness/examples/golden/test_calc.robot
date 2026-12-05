*** Settings ***
Library    calc.py

*** Test Cases ***
Add Two Numbers
    [Tags]    smoke
    ${sum}=    Add    ${2}    ${3}
    Should Be Equal    ${sum}    ${5}

Divide By Zero
    Run Keyword And Expect Error    ValueError: *zero*    Divide    ${1}    ${0}

Subtract
    [Tags]    robot:skip
    ${diff}=    Add    ${2}    ${-3}
    Should Be Equal    ${diff}    ${-1}
