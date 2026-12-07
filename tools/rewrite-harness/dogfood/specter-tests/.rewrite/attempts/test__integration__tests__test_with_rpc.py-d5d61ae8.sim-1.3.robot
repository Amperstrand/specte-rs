*** Settings ***
Library    util.controller
Library    Collections
Suite Setup    Prepare Environment

*** Variables ***

*** Test Cases ***
test_wpkh
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wpkh m/${path}/0/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wpkh
    ${path}=    Set Variable    49h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/0/*))
    ${d2}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/1/*))
    ${d3}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/{0,1}/*))
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wpkh
    Sim Query    addwallet shwpkh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr sh-wpkh m/${path}/0/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_strange_derivation
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/44/8/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/55/8/*)
    ${d3}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/{44,55}/8/*)
    Sim Query    addwallet weird&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wpkh m/${path}/44/8/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_weird
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    Sim Query    addwallet wsh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${sc}=    Get Witness Script Hex    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wsh m/${path}/0/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*)))
    ${d2}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*)))
    ${d3}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*)))
    Sim Query    addwallet shwsh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${sc}=    Get Witness Script Hex    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr sh-wsh m/${path}/0/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_weird_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/5/*,${cosigner}/2/5/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/8/*,${cosigner}/3/5/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{5,8}/*,${cosigner}/{2,3}/5/*))
    Sim Query    addwallet wshmeh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${sc}=    Get Witness Script Hex    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wsh m/${path}/5/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshmeh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_miniscript
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${desc}=    Set Variable    wsh(and_v(v:pk([${fgp}/${path}]${xpub}/{0,1}/*),after(10)))
    Sim Query    addwallet mini&${desc}    ${{[True]}}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_mini
    ${d}=    Evaluate    Descriptor.from_string($desc)    embit.descriptor
    ${d5}=    Call Method    ${d}    derive    ${5}
    ${addr}=    Call Method    ${d5}    address    ${NETWORKS}
    ${ws}=    Call Method    ${d5}    witness_script
    ${sc}=    Evaluate    $ws.data.hex()
    ${res}=    Query And Decode    showaddr wsh m/${path}/0/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${d1}=    Call Method    ${d}    derive    ${2}    branch_index=${0}
    ${d2}=    Call Method    ${d}    derive    ${3}    branch_index=${1}
    ${o1}=    Call Method    ${d1}    address    ${NETWORKS}
    ${addr1}=    Set Variable    ${o1}
    ${o2}=    Call Method    ${d2}    address    ${NETWORKS}
    ${addr2}=    Set Variable    ${o2}
    ${res}=    Sim Query    bitcoin:${addr1}?index=2    ${{[True]}}
    Should Not Be True    b"Can't find wallet" in $res
    ${help}=    Call Method    ${RPC}    help    createwallet
    ${has_descriptor_support}=    Evaluate    "6. descriptors" in $help
    IF    ${has_descriptor_support}
        Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}    ${EMPTY}    ${False}    ${False}
    ELSE
        Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}
    END
    ${w}=    Call Method    ${RPC}    wallet    ${wname}
    ${items}=    Evaluate    [{"scriptPubKey": {"address": $addr1}, "internal": False, "timestamp": "now", "watchonly": True}, {"scriptPubKey": {"address": $addr2}, "internal": True, "timestamp": "now", "watchonly": True}]
    ${res}=    Call Method    ${w}    importmulti    ${items}    ${{{'rescan': False}}}
    Should Be True    all(k["success"] for k in $res)
    Call Method    ${WDEFAULT}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${RPC}    mine
    ${unspent}=    Call Method    ${w}    listunspent
    Should Be True    len($unspent) > 0
    ${u}=    Get From List    ${unspent}    ${0}
    ${txid}=    Get From Dictionary    ${u}    txid
    ${vout}=    Get From Dictionary    ${u}    vout
    ${inp}=    Create Dictionary    txid    ${txid}    vout    ${vout}
    ${unspent_in}=    Create List    ${inp}
    ${dest}=    Call Method    ${WDEFAULT}    getnewaddress
    ${txraw}=    Call Method    ${w}    createrawtransaction    ${unspent_in}    ${{{$dest: 0.002, $addr2: 0.09799}}}
    ${psbt_b64}=    Call Method    ${w}    converttopsbt    ${txraw}
    ${psbt}=    Evaluate    PSBT.from_base64($psbt_b64)    embit.psbt
    Evaluate    setattr($psbt, "locktime", 11)
    Evaluate    setattr($psbt.inputs[0], "sequence", 10)
    ${ws1}=    Call Method    ${d1}    witness_script
    Evaluate    setattr($psbt.inputs[0], "witness_script", $ws1)
    ${keys1}=    Evaluate    $d1.keys
    ${k1}=    Get From List    ${keys1}    ${0}
    ${sec1}=    Call Method    ${k1}    sec
    ${pub}=    Evaluate    ec.PublicKey.parse($sec1)    embit.ec
    ${dp}=    Evaluate    DerivationPath(bytes.fromhex($fgp), bip32.parse_path("m/" + $path) + [0, 2])    embit.psbt, embit.bip32
    ${derivs}=    Evaluate    $psbt.inputs[0].bip32_derivations
    Set To Dictionary    ${derivs}    ${pub}    ${dp}
    ${txinfo}=    Call Method    ${w}    gettransaction    ${txid}
    ${txhex}=    Get From Dictionary    ${txinfo}    hex
    ${t}=    Evaluate    Transaction.from_string($txhex)    embit.transaction
    ${wu}=    Evaluate    $t.vout[$vout]
    Evaluate    setattr($psbt.inputs[0], "witness_utxo", $wu)
    ${ws2}=    Call Method    ${d2}    witness_script
    Evaluate    setattr($psbt.outputs[1], "witness_script", $ws2)
    ${keys2}=    Evaluate    $d2.keys
    ${k2}=    Get From List    ${keys2}    ${0}
    ${sec2}=    Call Method    ${k2}    sec
    ${pub2}=    Evaluate    ec.PublicKey.parse($sec2)    embit.ec
    ${dp2}=    Evaluate    DerivationPath(bytes.fromhex($fgp), bip32.parse_path("m/" + $path) + [1, 3])    embit.psbt, embit.bip32
    ${derivs2}=    Evaluate    $psbt.outputs[1].bip32_derivations
    Set To Dictionary    ${derivs2}    ${pub2}    ${dp2}
    ${unsigned}=    Call Method    ${psbt}    to_base64
    ${signmsg}=    Catenate    SEPARATOR=    sign     ${unsigned}
    ${signed}=    Sim Query    ${signmsg}    ${{[True]}}
    ${stx}=    Evaluate    PSBT.from_base64($signed.decode())    embit.psbt
    ${t}=    Evaluate    $psbt.tx
    ${partsig}=    Evaluate    $stx.inputs[0].partial_sigs[$pub]
    ${wsdata}=    Evaluate    $ws1.data
    ${wit}=    Evaluate    Witness([$partsig, $wsdata])    embit.script
    ${vin}=    Evaluate    $t.vin[0]
    Evaluate    setattr($vin, "witness", $wit)
    ${ser}=    Call Method    ${t}    serialize
    ${serhex}=    Evaluate    $ser.hex()
    Run Keyword And Expect Error    Exception*    Call Method    ${RPC}    sendrawtransaction    ${serhex}
    Call Method    ${RPC}    mine    ${11}
    ${res}=    Call Method    ${RPC}    sendrawtransaction    ${serhex}
    Call Method    ${RPC}    mine
    ${reslen}=    Evaluate    len(bytes.fromhex($res))
    Should Be Equal As Integers    ${reslen}    ${32}

test_legacy
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub})
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkh
    Sim Query    addwallet pkh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr pkh m/${path}/0/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_legacy_sh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    Sim Query    addwallet legsh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${sc}=    Get Redeem Script Hex    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr sh m/${path}/0/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_legsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sighashes
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkhsighash
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wpkh m/${path}/0/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    all_sighashes=${True}

test_sighashes_legacy
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub}/{0,1}/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkhsighash
    Sim Query    addwallet pkhsighsh&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr pkh m/${path}/0/5    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    all_sighashes=${True}

test_with_private
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tprv8ffduPBLPgcNBZcXgCPo91WbmhXdpLKq8gtq7C6KnXbcqMPrj2NhSWp8WCjFarhBDi2TnPf7AcndKJZeF6Eq3uXXEbsbQZpk94cmrtopNH4
    ${cosigner_public}=    Set Variable    [12345678/41h/2h/0h]tpubDCMg3oDaY4J352eKZr4PYRAiLj3ZyfWjhzVcPi8dCoQ1fqedMRCHd1RzgLHXN7fbqMFCquaby2ETYKoVmjGLU7rdadZ2MeprqeHrJWHLKYn
    ${cosigner2}=    Set Variable    cUHFVwhcD4jJnVQkuDw5MdhZQVf2t6qSF6miA7UDnDSyiBNSZ4st
    ${cosigner2_public}=    Set Variable    0307208358ae8ccce81c81ea7a89683ee854e1002e05be8df39cb0ca5ed44eac29
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query And Decode    fingerprint
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/0/*,${cosigner_public}/0/*,${cosigner2_public}))
    ${d2}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/1/*,${cosigner_public}/1/*,${cosigner2_public}))
    ${d3}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*,${cosigner2}))
    Sim Query    addwallet wshpriv&${d3}    ${{[True]}}
    ${addr}=    Get Address    ${d1}    ${5}
    ${sc}=    Get Witness Script Hex    ${d1}    ${5}
    ${res}=    Query And Decode    showaddr wsh m/${path}/0/5 ${sc}    ${{[True]}}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshprv
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_no_derivation
    ${path}=    Set Variable    84h/1h/0h
    ${xpub}=    Query And Decode    xpub m/${path}
    ${d1}=    Set Variable    wpkh(${xpub}/0/*)
    ${d2}=    Set Variable    wpkh(${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh_noder
    ${addr}=    Get Address    ${d1}    ${5}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

*** Keywords ***
Prepare Environment
    ${rpcmod}=    Evaluate    importlib.import_module("util.rpc")    modules=importlib
    ${rpc}=    Call Method    ${rpcmod}    prepare_rpc
    Set Suite Variable    ${RPC}    ${rpc}
    ${wdefault}=    Call Method    ${rpc}    wallet    ${EMPTY}
    Set Suite Variable    ${WDEFAULT}    ${wdefault}
    ${prefix}=    Evaluate    "test/" + random.randint(0, 0xFFFFFFFF).to_bytes(4, "big").hex()    random
    Set Suite Variable    ${WALLET_PREFIX}    ${prefix}
    ${networks}=    Evaluate    NETWORKS    embit.networks
    Set Suite Variable    ${NETWORKS}    ${networks}

Sim Query
    [Arguments]    ${msg}    @{extra}
    ${lib}=    Get Library Instance    util.controller
    ${res}=    Call Method    ${lib.sim}    query    ${msg}    @{extra}
    Return From Keyword    ${res}

Query And Decode
    [Arguments]    ${msg}    ${confirms}=${None}
    IF    $confirms is None
        ${raw}=    Sim Query    ${msg}
    ELSE
        ${raw}=    Sim Query    ${msg}    ${confirms}
    END
    ${res}=    Evaluate    $raw.decode()
    Return From Keyword    ${res}

Get Address
    [Arguments]    ${d}    ${n}
    ${addr}=    Evaluate    Descriptor.from_string($d).derive($n).address(NETWORKS['regtest'])    embit.descriptor, embit.networks
    Return From Keyword    ${addr}

Get Witness Script Hex
    [Arguments]    ${d}    ${n}
    ${sc}=    Evaluate    Descriptor.from_string($d).derive($n).witness_script().data.hex()    embit.descriptor
    Return From Keyword    ${sc}

Get Redeem Script Hex
    [Arguments]    ${d}    ${n}
    ${sc}=    Evaluate    Descriptor.from_string($d).derive($n).redeem_script().data.hex()    embit.descriptor
    Return From Keyword    ${sc}

Sign With Descriptor
    [Arguments]    ${wname}    ${d1}    ${d2}    ${all_sighashes}=${False}
    ${desc1}=    Evaluate    Descriptor.from_string($d1)    embit.descriptor
    ${desc2}=    Evaluate    Descriptor.from_string($d2)    embit.descriptor
    ${o1}=    Call Method    ${desc1}    derive    ${2}
    ${addr1}=    Call Method    ${o1}    address    ${NETWORKS}
    ${o2}=    Call Method    ${desc2}    derive    ${3}
    ${addr2}=    Call Method    ${o2}    address    ${NETWORKS}
    ${res}=    Sim Query    bitcoin:${addr1}?index=2    ${{[True]}}
    Should Not Be True    b"Can't find wallet" in $res
    ${info1}=    Call Method    ${RPC}    getdescriptorinfo    ${d1}
    ${cd1}=    Get From Dictionary    ${info1}    descriptor
    ${info2}=    Call Method    ${RPC}    getdescriptorinfo    ${d2}
    ${cd2}=    Get From Dictionary    ${info2}    descriptor
    Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}
    ${w}=    Call Method    ${RPC}    wallet    ${wname}
    ${info}=    Call Method    ${w}    getwalletinfo
    ${use_descriptors}=    Evaluate    $info.get("descriptors", False)
    IF    ${use_descriptors}
        ${items}=    Evaluate    [{"desc": $cd1, "internal": False, "timestamp": "now", "watchonly": True, "active": True}, {"desc": $cd2, "internal": True, "timestamp": "now", "watchonly": True, "active": True}]
        ${res}=    Call Method    ${w}    importdescriptors    ${items}
    ELSE
        ${items}=    Evaluate    [{"desc": $cd1, "internal": False, "timestamp": "now", "watchonly": True, "range": 10}, {"desc": $cd2, "internal": True, "timestamp": "now", "watchonly": True, "range": 10}]
        ${res}=    Call Method    ${w}    importmulti    ${items}    ${{{'rescan': False}}}
    END
    Should Be True    all(k["success"] for k in $res)
    Call Method    ${WDEFAULT}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${RPC}    mine
    ${dest}=    Call Method    ${WDEFAULT}    getnewaddress
    ${psbt}=    Call Method    ${WDEFAULT}    walletcreatefundedpsbt    ${{[]}}    ${{{$dest: 0.002}}}    ${0}    ${{{'includeWatching': True, 'changeAddress': $addr2}}}    ${True}
    ${unsigned}=    Get From Dictionary    ${psbt}    psbt
    ${sighashes}=    Evaluate    [None] + ([SIGHASH.ALL, SIGHASH.NONE, SIGHASH.SINGLE] + [s | SIGHASH.ANYONECANPAY for s in [SIGHASH.ALL, SIGHASH.NONE, SIGHASH.SINGLE]] if $all_sighashes else [])    embit.transaction
    ${tx}=    Evaluate    PSBT.from_base64($unsigned)    embit.psbt
    FOR    ${sh}    IN    @{sighashes}
        FOR    ${inp}    IN    @{tx.inputs}
            Evaluate    setattr($inp, "sighash_type", $sh)
        END
        ${unsigned}=    Evaluate    $tx.to_base64().encode()
        ${plain}=    Evaluate    $sh in [SIGHASH.ALL, None]    embit.transaction
        IF    ${plain}
            ${signmsg}=    Evaluate    b"sign " + $unsigned
            ${signed}=    Sim Query    ${signmsg}    ${{[True]}}
        ELSE
            ${signmsg}=    Evaluate    b"sign " + $unsigned
            ${signed}=    Sim Query    ${signmsg}    ${{[True, True]}}
        END
        Should Be True    $signed.startswith(b"cHNi")
        ${combined}=    Call Method    ${RPC}    combinepsbt    ${{[$unsigned.decode(), $signed.decode()]}}
        ${final}=    Call Method    ${RPC}    finalizepsbt    ${combined}
        ${complete}=    Get From Dictionary    ${final}    complete
        Should Be True    ${complete}
        ${hex}=    Get From Dictionary    ${final}    hex
        ${accept}=    Call Method    ${RPC}    testmempoolaccept    ${{[$hex]}}
        ${r0}=    Get From List    ${accept}    ${0}
        ${allowed}=    Get From Dictionary    ${r0}    allowed
        Should Be True    ${allowed}
    END
