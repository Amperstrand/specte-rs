*** Settings ***
Library    util.controller
Library    Collections

*** Variables ***
${unsigned}    ${{ b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA" }}
${signed}    ${{ b"cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAAiAgNdSezNVNAJnkNnYnfHptRiXWEdqIpd9Jv5UXp3kad3pUcwRAIgDf80duROzcio5iPQ/RbThlXHzr2tmqFaIHR1SOMHHT8CIDGUwTINLkmIk6onOGtlFSQYibQfjhIkRxmx1LJa0NNGAQAAAA==" }}
${desc}    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba),after(100)))
${inv_desc}    wsh(and_v(v:pk([73c5da0a/44h/1h/0h]xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs),after(100)))
@{addresses}    ${{ b"bitcoin:bcrt1qd7mtkvjmm7rlpgjjfv3902h6c749d7xuss0pr6garuq8q2qu9xas5qs39e?index=0" }}    ${{ b"bitcoin:bcrt1qyrmdmuy0ml7m7fw3834lek6anrx20nrlmh7yvhsulu0dhxvgvkds4n9dq5?index=2" }}

*** Test Cases ***
test_sign_psbt
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(b"sign "+$unsigned, [True])
    ${actual}=    Evaluate    [inp.partial_sigs for inp in __import__('embit.psbt', fromlist=['PSBT']).PSBT.from_string($res.decode()).inputs]
    ${expected}=    Evaluate    [inp.partial_sigs for inp in __import__('embit.psbt', fromlist=['PSBT']).PSBT.from_string($signed.decode()).inputs]
    Lists Should Be Equal    ${actual}    ${expected}
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(b"sign "+$unsigned, [False])
    Should Be Equal    ${res}    ${{ b"error: User cancelled" }}

test_get_xpub
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(b"fingerprint")
    Should Be Equal    ${res}    ${{ b"73c5da0a" }}
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(b"xpub m/44h/1h/0h")
    Should Be Equal    ${res}    ${{ b"tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba" }}

test_add_wallet
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query($addr)
        Should Contain    ${res}    ${{ b"error: Can't find wallet owning address" }}
    END
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(("addwallet timelocked&"+$inv_desc+")").encode())
    Should Contain    ${res}    ${{ b"error" }}
    ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(("addwallet timelocked&"+$desc).encode(), [True])
    FOR    ${addr}    IN    @{addresses}
        ${res}=    Evaluate    __import__('util.controller', fromlist=['sim']).sim.query($addr, [None])
        Should Not Contain    ${res}    ${{ b"error: Can't find wallet owning address" }}
    END
