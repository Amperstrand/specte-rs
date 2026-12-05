*** Settings ***
Library    util.py
Suite Setup    Evaluate    __import__("sys").path.insert(0, ".") if False else None

*** Variables ***
${unsigned}    ${{b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA"}}
${signed}      ${{b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAAiAgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pUcwRAIgDf80duROzcio5iPQ/RbThlXHzr2tmqFaIHR1SOMHHT8CIDGUwTINLkmIk6onOGtlFSQYibQfjhIkRxmx1LJa0NNGAQAAAA=="}}
${desc}        wsh(and_v(v:pk([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba),after(100)))
${inv_desc}    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs),after(100)))
${addresses}    ${{[b"bitcoin:bcrt1qd7mtkvjmm7rlpgjjfv3902h6c749d7xuss0pr6garuq8q2qu9xas5qs39e?index=0", b"bitcoin:bcrt1qyrmdmuy0ml7m7fw3834lek6anrx20nrlmh7yvhsulu0dhxvgvkds4n9dq5?index=2"]}}

*** Test Cases ***
test_sign_psbt
    ${msg}=    Evaluate    b"sign " + $unsigned
    ${res}=    Sim Query With Buttons    ${msg}    ${{[True]}}
    ${actual}=    Evaluate    [i.partial_sigs for i in __import__("embit.psbt", fromlist=["x"]).PSBT.from_string($res.decode()).inputs]
    ${expected}=    Evaluate    [i.partial_sigs for i in __import__("embit.psbt", fromlist=["x"]).PSBT.from_string($signed.decode()).inputs]
    Should Be True    $actual == $expected
    ${msg}=    Evaluate    b"sign " + $unsigned
    ${res}=    Sim Query With Buttons    ${msg}    ${{[False]}}
    Should Be Equal    ${res}    ${{b"error: User cancelled"}}

test_get_xpub
    ${res}=    Sim Query    ${{b"fingerprint"}}
    Should Be Equal    ${res}    ${{b"73c5da0a"}}
    ${res}=    Sim Query    ${{b"xpub m/44h/1h/0h"}}
    Should Be Equal    ${res}    ${{b"tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"}}

test_add_wallet
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Sim Query    ${addr}
        Should Be True    b"error: Can't find wallet owning address" in $res
    END
    ${msg}=    Evaluate    ("addwallet timelocked&" + $inv_desc + ")").encode()
    ${res}=    Sim Query    ${msg}
    Should Be True    b"error" in $res
    ${msg}=    Evaluate    ("addwallet timelocked&" + $desc).encode()
    ${res}=    Sim Query With Buttons    ${msg}    ${{[True]}}
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Sim Query With Buttons    ${addr}    ${{[None]}}
        Should Be True    not b"error: Can't find wallet owning address" in $res
    END

*** Keywords ***
Sim Query
    [Arguments]    ${data}
    ${res}=    Evaluate    __import__("util.controller", fromlist=["x"]).sim.query($data)
    Return From Keyword    ${res}

Sim Query With Buttons
    [Arguments]    ${data}    ${buttons}
    ${res}=    Evaluate    __import__("util.controller", fromlist=["x"]).sim.query($data, $buttons)
    Return From Keyword    ${res}
