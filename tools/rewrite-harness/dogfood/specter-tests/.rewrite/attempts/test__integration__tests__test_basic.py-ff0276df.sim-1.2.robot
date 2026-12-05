*** Settings ***
Library    Collections
Library    util.controller

*** Test Cases ***
test_sign_psbt
    ${unsigned}=    Evaluate    b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA"
    ${signed}=    Evaluate    b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAAiAgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pUcwRAIgDf80duROzcio5iPQ/RbThlXHzr2tmqFaIHR1SOMHHT8CIDGUwTINLkmIk6onOGtlFSQYibQfjhIkRxmx1LJa0NNGAQAAAA=="
    ${msg}=    Evaluate    b"sign " + $unsigned
    ${res}=    Evaluate    util.controller.sim.query($msg, [True])    modules=util.controller
    ${got}=    Evaluate    [i.partial_sigs for i in embit.psbt.PSBT.from_string($res.decode()).inputs]    embit.psbt
    ${expected}=    Evaluate    [i.partial_sigs for i in embit.psbt.PSBT.from_string($signed.decode()).inputs]    embit.psbt
    Should Be Equal    ${got}    ${expected}
    ${msg}=    Evaluate    b"sign " + $unsigned
    ${res}=    Evaluate    util.controller.sim.query($msg, [False])    modules=util.controller
    Should Be Equal    ${res}    ${{b"error: User cancelled"}}

test_get_xpub
    ${res}=    Evaluate    util.controller.sim.query(b"fingerprint")    modules=util.controller
    Should Be Equal    ${res}    ${{b"73c5da0a"}}
    ${res}=    Evaluate    util.controller.sim.query(b"xpub m/44h/1h/0h")    modules=util.controller
    Should Be Equal    ${res}    ${{b"tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"}}

test_add_wallet
    ${desc}=    Set Variable    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba),after(100)))
    ${inv_desc}=    Set Variable    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs),after(100)))
    ${addresses}=    Create List
    ${a1}=    Evaluate    b"bitcoin:bcrt1qd7mtkvjmm7rlpgjjfv3902h6c749d7xuss0pr6garuq8q2qu9xas5qs39e?index=0"
    ${a2}=    Evaluate    b"bitcoin:bcrt1qyrmdmuy0ml7m7fw3834lek6anrx20nrlmh7yvhsulu0dhxvgvkds4n9dq5?index=2"
    Append To List    ${addresses}    ${a1}
    Append To List    ${addresses}    ${a2}
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Evaluate    util.controller.sim.query($addr)    modules=util.controller
        Should Contain    ${res}    ${{b"error: Can't find wallet owning address"}}
    END
    ${msg}=    Evaluate    ("addwallet timelocked&" + $inv_desc + ")").encode()
    ${res}=    Evaluate    util.controller.sim.query($msg)    modules=util.controller
    Should Contain    ${res}    ${{b"error"}}
    ${msg}=    Evaluate    ("addwallet timelocked&" + $desc).encode()
    ${res}=    Evaluate    util.controller.sim.query($msg, [True])    modules=util.controller
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Evaluate    util.controller.sim.query($addr, [None])    modules=util.controller
        Should Not Contain    ${res}    ${{b"error: Can't find wallet owning address"}}
    END
