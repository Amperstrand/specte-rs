*** Settings ***
Library    SpecterSim

*** Variables ***
${UNSIGNED}    cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA
${SIGNED}    cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAAiAgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pUcwRAIgDf80duROzcio5iPQ/RbThlXHzr2tmqFaIHR1SOMHHT8CIDGUwTINLkmIk6onOGtlFSQYibQfjhIkRxmx1LJa0NNGAQAAAA==
${DESC}    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba),after(100)))
${INV_DESC}    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs),after(100)))
@{ADDR1}    bitcoin:bcrt1qd7mtkvjmm7rlpgjjfv3902h6c749d7xuss0pr6garuq8q2qu9xas5qs39e?index=0
@{ADDR2}    bitcoin:bcrt1qyrmdmuy0ml7m7fw3834lek6anrx20nrlmh7yvhsulu0dhxvgvkds4n9dq5?index=2

*** Test Cases ***
test_sign_psbt
    # confirm signing
    ${res}=    Query    sign ${UNSIGNED}    ${True}
    ${expected}=    Evaluate    [inp.partial_sigs for inp in __import__('embit.psbt', fromlist=['PSBT']).PSBT.from_string('''${SIGNED}''').inputs]
    ${actual}=    Evaluate    [inp.partial_sigs for inp in __import__('embit.psbt', fromlist=['PSBT']).PSBT.from_string('''${res}''').inputs]
    Should Be Equal    ${actual}    ${expected}
    # cancel signing
    ${res}=    Query    sign ${UNSIGNED}    ${False}
    Should Be Equal    ${res}    error: User cancelled

test_get_xpub
    ${res}=    Query    fingerprint
    Should Be Equal    ${res}    73c5da0a
    ${res}=    Query    xpub m/44h/1h/0h
    Should Be Equal    ${res}    tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba

test_add_wallet
    # and(pk(A),after(100)) -> and_v(v:pk(A),after(100))
    # shouldn't find addresses before adding a wallet
    FOR    ${addr}    IN    @{ADDR1}    @{ADDR2}
        ${res}=    Query    ${addr}
        Should Contain    ${res}    error: Can't find wallet owning address
    END
    ${res}=    Query    addwallet timelocked&${INV_DESC})
    Should Contain    ${res}    error
    ${res}=    Query    addwallet timelocked&${DESC}    ${True}
    # should find addresses after adding a wallet
    FOR    ${addr}    IN    @{ADDR1}    @{ADDR2}
        ${res}=    Query    ${addr}    ${None}
        Should Not Contain    ${res}    error: Can't find wallet owning address
    END
