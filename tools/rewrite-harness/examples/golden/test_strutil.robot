*** Settings ***
Library    strutil.py

*** Variables ***
${SEP}    -

*** Test Cases ***
Basic
    ${text}=    Slugify    Hello World    ${SEP}
    Should Be Equal    ${text}    hello-world

Empty Raises
    Run Keyword And Expect Error    ValueError: *empty*    Slugify    ${EMPTY}    ${SEP}
