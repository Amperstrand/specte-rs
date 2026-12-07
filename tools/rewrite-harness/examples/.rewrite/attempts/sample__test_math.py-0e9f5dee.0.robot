*** Settings ***
Library    utils.py

*** Variables ***
${SERIES}    ${{[1, 2, 3, 4]}}

*** Test Cases ***
Window Two
    ${result}=    Moving Average    ${SERIES}    ${2}
    Should Be Equal    ${result}    ${{[1.5, 2.5, 3.5]}}

Window Larger Than Series
    [Tags]    slow
    Run Keyword And Expect Error    ValueError: *    Moving Average    ${SERIES}    ${10}
