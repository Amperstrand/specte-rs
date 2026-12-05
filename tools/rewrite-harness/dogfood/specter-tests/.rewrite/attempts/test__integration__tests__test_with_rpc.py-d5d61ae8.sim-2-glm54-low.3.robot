*** Settings ***
Library    util.controller
Library    util.rpc
Library    Collections
Suite Setup    Prepare Suite

*** Variables ***
${PATH_WPKH}    84h/1h/0h
${PATH_SH}    49h/1h/0h
${PATH_MULTI}    49h/1h/0h/2h
${PATH_LEG}    44h/1h/0h
${COSIGNER}    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3

*** Test Cases ***
test_wpkh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_WPKH}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr wpkh m/${PATH_WPKH}/0/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wpkh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_SH}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    sh(wpkh([${fgp}/${PATH_SH}]${xpub}/0/*))
    ${d2}=    Set Variable    sh(wpkh([${fgp}/${PATH_SH}]${xpub}/1/*))
    ${d3}=    Set Variable    sh(wpkh([${fgp}/${PATH_SH}]${xpub}/{0,1}/*))
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wpkh
    ${res}=    Sim Query    addwallet shwpkh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr sh-wpkh m/${PATH_SH}/0/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_strange_derivation
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_WPKH}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/44/8/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/55/8/*)
    ${d3}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/{44,55}/8/*)
    ${res}=    Sim Query    addwallet weird&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr wpkh m/${PATH_WPKH}/44/8/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_weird
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_wsh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/0/*,${COSIGNER}/0/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/1/*,${COSIGNER}/1/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/{0,1}/*,${COSIGNER}/{0,1}/*))
    ${res}=    Sim Query    addwallet wsh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${sc}=    Get Witness Script Hex    ${d1}
    ${res}=    Sim Query    showaddr wsh m/${PATH_MULTI}/0/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wsh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    sh(wsh(multi(1,[${fgp}/${PATH_MULTI}]${xpub}/0/*,${COSIGNER}/0/*)))
    ${d2}=    Set Variable    sh(wsh(multi(1,[${fgp}/${PATH_MULTI}]${xpub}/1/*,${COSIGNER}/1/*)))
    ${d3}=    Set Variable    sh(wsh(multi(1,[${fgp}/${PATH_MULTI}]${xpub}/{0,1}/*,${COSIGNER}/{0,1}/*)))
    ${res}=    Sim Query    addwallet shwsh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${sc}=    Get Witness Script Hex    ${d1}
    ${res}=    Sim Query    showaddr sh-wsh m/${PATH_MULTI}/0/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_weird_wsh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/5/*,${COSIGNER}/2/5/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/8/*,${COSIGNER}/3/5/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/{5,8}/*,${COSIGNER}/{2,3}/5/*))
    ${res}=    Sim Query    addwallet wshmeh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${sc}=    Get Witness Script Hex    ${d1}
    ${res}=    Sim Query    showaddr wsh m/${PATH_MULTI}/5/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshmeh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_miniscript
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${desc}=    Set Variable    wsh(and_v(v:pk([${fgp}/${PATH_MULTI}]${xpub}/{0,1}/*),after(10)))
    ${res}=    Sim Query    addwallet mini&${desc}    ${True}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_mini
    ${addr}=    Get Descriptor Address    ${desc}
    ${sc}=    Get Witness Script Hex    ${desc}
    ${res}=    Sim Query    showaddr wsh m/${PATH_MULTI}/0/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${addr1}=    Evaluate    embit.descriptor.Descriptor.from_string($desc).derive(2, branch_index=0).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor, embit.networks
    ${addr2}=    Evaluate    embit.descriptor.Descriptor.from_string($desc).derive(3, branch_index=1).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor, embit.networks
    ${res}=    Sim Query    bitcoin:${addr1}?index=2    ${True}
    Should Not Contain    ${res}    Can't find wallet
    ${help}=    Call Method    ${RPC}    help    createwallet
    ${has_desc}=    Evaluate    "6. descriptors" in $help
    IF    ${has_desc}
        Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}    ${EMPTY}    ${False}    ${False}
    ELSE
        Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}
    END
    ${w}=    Call Method    ${RPC}    wallet    ${wname}
    ${imports}=    Evaluate    [{"scriptPubKey": {"address": $addr1}, "internal": False, "timestamp": "now", "watchonly": True}, {"scriptPubKey": {"address": $addr2}, "internal": True, "timestamp": "now", "watchonly": True}]
    ${opts}=    Evaluate    {"rescan": False}
    ${res}=    Call Method    ${w}    importmulti    ${imports}    ${opts}
    ${ok}=    Evaluate    all([k["success"] for k in $res])
    Should Be True    ${ok}
    Call Method    ${WDEFAULT}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${RPC}    mine
    ${unspent}=    Call Method    ${w}    listunspent
    Should Be True    len(${unspent}) > 0
    ${unspent1}=    Evaluate    [{"txid": u["txid"], "vout": u["vout"]} for u in ${unspent}[:1]]
    ${dest}=    Call Method    ${WDEFAULT}    getnewaddress
    ${outs}=    Evaluate    {str($dest): 0.002, str($addr2): 0.09799}
    ${tx}=    Call Method    ${w}    createrawtransaction    ${unspent1}    ${outs}
    ${txhex}=    Call Method    ${w}    converttopsbt    ${tx}
    ${psbt}=    Evaluate    embit.psbt.PSBT.from_base64($txhex)    modules=embit.psbt
    ${set}=    Evaluate    setattr(${psbt}, 'locktime', 11) and None
    ${set}=    Evaluate    setattr(${psbt}.inputs[0], 'sequence', 10) and None
    ${d1}=    Evaluate    embit.descriptor.Descriptor.from_string($desc).derive(2, branch_index=0)    modules=embit.descriptor
    ${d2}=    Evaluate    embit.descriptor.Descriptor.from_string($desc).derive(3, branch_index=1)    modules=embit.descriptor
    ${ws1}=    Call Method    ${d1}    witness_script
    ${set}=    Evaluate    setattr(${psbt}.inputs[0], 'witness_script', $ws1) and None
    ${sec}=    Evaluate    $d1.keys[0].sec()
    ${pub}=    Evaluate    embit.ec.PublicKey.parse($sec)    modules=embit.ec
    ${fingerprint}=    Evaluate    bytes.fromhex($fgp)
    ${deriv}=    Evaluate    embit.psbt.DerivationPath($fingerprint, embit.bip32.parse_path(f"m/${PATH_MULTI}")+[0,2])    modules=embit.psbt, embit.bip32
    ${set}=    Evaluate    ${psbt}.inputs[0].bip32_derivations.__setitem__($pub, $deriv) and None
    ${txd}=    Call Method    ${w}    gettransaction    ${unspent1}[0][txid]
    ${t}=    Evaluate    embit.transaction.Transaction.from_string(${txd}["hex"])    modules=embit.transaction
    ${set}=    Evaluate    setattr(${psbt}.inputs[0], 'witness_utxo', $t.vout[${unspent1}[0]["vout"]]) and None
    ${ws2}=    Call Method    ${d2}    witness_script
    ${set}=    Evaluate    setattr(${psbt}.outputs[1], 'witness_script', $ws2) and None
    ${sec2}=    Evaluate    $d2.keys[0].sec()
    ${pub2}=    Evaluate    embit.ec.PublicKey.parse($sec2)    modules=embit.ec
    ${deriv2}=    Evaluate    embit.psbt.DerivationPath($fingerprint, embit.bip32.parse_path(f"m/${PATH_MULTI}")+[1,3])    modules=embit.psbt, embit.bip32
    ${set}=    Evaluate    ${psbt}.outputs[1].bip32_derivations.__setitem__($pub2, $deriv2) and None
    ${unsigned}=    Call Method    ${psbt}    to_base64
    ${signed}=    Sim Query    sign ${unsigned}    ${True}
    ${stx}=    Evaluate    embit.psbt.PSBT.from_base64($signed.decode())    modules=embit.psbt
    ${t2}=    Set Variable    ${psbt.tx}
    ${wit}=    Evaluate    embit.script.Witness([$stx.inputs[0].partial_sigs[$pub], $psbt.inputs[0].witness_script.data])    modules=embit.script
    ${set}=    Evaluate    setattr($t2.vin[0], 'witness', $wit) and None
    ${ser}=    Call Method    ${t2}    serialize
    ${hex}=    Evaluate    $ser.hex()
    Run Keyword And Expect Error    *Exception*    Call Method    ${RPC}    sendrawtransaction    ${hex}
    Call Method    ${RPC}    mine    ${11}
    ${res}=    Call Method    ${RPC}    sendrawtransaction    ${hex}
    Call Method    ${RPC}    mine
    ${reslen}=    Evaluate    len(bytes.fromhex($res))
    Should Be Equal    ${reslen}    ${32}

test_legacy
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_LEG}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub})
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkh
    ${res}=    Sim Query    addwallet pkh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr pkh m/${PATH_LEG}/0/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_legacy_sh
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    sh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/0/*,${COSIGNER}/0/*))
    ${d2}=    Set Variable    sh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/1/*,${COSIGNER}/1/*))
    ${d3}=    Set Variable    sh(sortedmulti(1,[${fgp}/${PATH_MULTI}]${xpub}/{0,1}/*,${COSIGNER}/{0,1}/*))
    ${res}=    Sim Query    addwallet legsh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string($d1).derive(5).redeem_script().data.hex()    modules=embit.descriptor
    ${res}=    Sim Query    showaddr sh m/${PATH_MULTI}/0/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_legsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sighashes
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_WPKH}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${PATH_WPKH}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkhsighash
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr wpkh m/${PATH_WPKH}/0/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    all_sighashes=${True}

test_sighashes_legacy
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_LEG}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${PATH_LEG}]${xpub}/{0,1}/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkhsighash
    ${res}=    Sim Query    addwallet pkhsighsh&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${res}=    Sim Query    showaddr pkh m/${PATH_LEG}/0/5    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    all_sighashes=${True}

test_with_private
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tprv8ffduPBLPgcNBZcXgCPo91WbmhXdpLKq8gtq7C6KnXbcqMPrj2NhSWp8WCjFarhBDi2TnPf7AcndKJZeF6Eq3uXXEbsbQZpk94cmrtopNH4
    ${cosigner_public}=    Set Variable    [12345678/41h/2h/0h]tpubDCMg3oDaY4J352eKZr4PYRAiLj3ZyfWjhzVcPi8dCoQ1fqedMRCHd1RzgLHXN7fbqMFCquaby2ETYKoVmjGLU7rdadZ2MeprqeHrJWHLKYn
    ${cosigner2}=    Set Variable    cUHFVwhcD4jJnVQkuDw5MdhZQVf2t6qSF6miA7UDnDSyiBNSZ4st
    ${cosigner2_public}=    Set Variable    0307208358ae8ccce81c81ea7a89683ee854e1002e05be8df39cb0ca5ed44eac29
    ${fgp}=    Sim Query    fingerprint
    ${fgp}=    Evaluate    $fgp.decode()
    ${xpub}=    Sim Query    xpub m/${PATH_MULTI}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${PATH_MULTI}]${xpub}/0/*,${cosigner_public}/0/*,${cosigner2_public}))
    ${d2}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${PATH_MULTI}]${xpub}/1/*,${cosigner_public}/1/*,${cosigner2_public}))
    ${d3}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${PATH_MULTI}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*,${cosigner2}))
    ${res}=    Sim Query    addwallet wshpriv&${d3}    ${True}
    ${addr}=    Get Descriptor Address    ${d1}
    ${sc}=    Get Witness Script Hex    ${d1}
    ${res}=    Sim Query    showaddr wsh m/${PATH_MULTI}/0/5 ${sc}    ${True}
    ${res}=    Evaluate    $res.decode()
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshprv
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_no_derivation
    ${xpub}=    Sim Query    xpub m/${PATH_WPKH}
    ${xpub}=    Evaluate    $xpub.decode()
    ${d1}=    Set Variable    wpkh(${xpub}/0/*)
    ${d2}=    Set Variable    wpkh(${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh_noder
    ${addr}=    Get Descriptor Address    ${d1}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

*** Keywords ***
Prepare Suite
    ${ctl}=    Get Library Instance    util.controller
    ${rpclib}=    Get Library Instance    util.rpc
    ${RPC}=    Call Method    ${rpclib}    prepare_rpc
    Set Suite Variable    ${RPC}    ${RPC}
    ${WDEFAULT}=    Call Method    ${RPC}    wallet    ${EMPTY}
    Set Suite Variable    ${WDEFAULT}    ${WDEFAULT}
    ${suffix}=    Evaluate    random.randint(0,0xFFFFFFFF).to_bytes(4,'big').hex()    modules=random
    ${WALLET_PREFIX}=    Set Variable    test/${suffix}
    Set Suite Variable    ${WALLET_PREFIX}    ${WALLET_PREFIX}
    Set Suite Variable    ${SIM}    ${ctl.sim}

Sim Query
    [Arguments]    ${cmd}    @{args}
    ${res}=    Call Method    ${SIM}    query    ${cmd}    ${args}
    RETURN    ${res}

Get Descriptor Address
    [Arguments]    ${d}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string($d).derive(5).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor, embit.networks
    RETURN    ${addr}

Get Witness Script Hex
    [Arguments]    ${d}
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string($d).derive(5).witness_script().data.hex()    modules=embit.descriptor
    RETURN    ${sc}

Sign With Descriptor
    [Arguments]    ${wname}    ${d1}    ${d2}    ${all_sighashes}=${False}
    ${addr1}=    Evaluate    embit.descriptor.Descriptor.from_string($d1).derive(2).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor, embit.networks
    ${addr2}=    Evaluate    embit.descriptor.Descriptor.from_string($d2).derive(3).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor, embit.networks
    ${res}=    Sim Query    bitcoin:${addr1}?index=2    ${True}
    Should Not Contain    ${res}    Can't find wallet
    ${info1}=    Call Method    ${RPC}    getdescriptorinfo    ${d1}
    ${d1}=    Set Variable    ${info1}[descriptor]
    ${info2}=    Call Method    ${RPC}    getdescriptorinfo    ${d2}
    ${d2}=    Set Variable    ${info2}[descriptor]
    Call Method    ${RPC}    createwallet    ${wname}    ${True}    ${True}
    ${w}=    Call Method    ${RPC}    wallet    ${wname}
    ${info}=    Call Method    ${w}    getwalletinfo
    ${use_descriptors}=    Evaluate    $info.get("descriptors", False)
    IF    not ${use_descriptors}
        ${imports}=    Evaluate    [{"desc": $d1, "internal": False, "timestamp": "now", "watchonly": True, "range": 10}, {"desc": $d2, "internal": True, "timestamp": "now", "watchonly": True, "range": 10}]
        ${opts}=    Evaluate    {"rescan": False}
        ${res}=    Call Method    ${w}    importmulti    ${imports}    ${opts}
    ELSE
        ${imports}=    Evaluate    [{"desc": $d1, "internal": False, "timestamp": "now", "watchonly": True, "active": True}, {"desc": $d2, "internal": True, "timestamp": "now", "watchonly": True, "active": True}]
        ${res}=    Call Method    ${w}    importdescriptors    ${imports}
    END
    ${ok}=    Evaluate    all([k["success"] for k in $res])
    Should Be True    ${ok}
    Call Method    ${WDEFAULT}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${RPC}    mine
    ${newaddr}=    Call Method    ${WDEFAULT}    getnewaddress
    ${outs}=    Evaluate    {str($newaddr): 0.002}
    ${opts}=    Evaluate    {"includeWatching": True, "changeAddress": $addr2}
    ${psbt}=    Call Method    ${w}    walletcreatefundedpsbt    ${EMPTY LIST}    ${outs}    ${0}    ${opts}    ${True}
    ${unsigned}=    Set Variable    ${psbt}[psbt]
    ${sighashes}=    Create List    ${None}
    IF    ${all_sighashes}
        ${sh}=    Evaluate    [embit.transaction.SIGHASH.ALL, embit.transaction.SIGHASH.NONE, embit.transaction.SIGHASH.SINGLE]    modules=embit.transaction
        ${acp}=    Evaluate    [s | embit.transaction.SIGHASH.ANYONECANPAY for s in $sh]    modules=embit.transaction
        ${sighashes}=    Combine Lists    ${sighashes}    ${sh}    ${acp}
    END
    ${tx}=    Evaluate    embit.psbt.PSBT.from_base64($unsigned)    modules=embit.psbt
    FOR    ${sh}    IN    @{sighashes}
        FOR    ${inp}    IN    @{tx.inputs}
            Evaluate    setattr($inp, 'sighash_type', $sh) and None
        END
        ${unsigned_b}=    Evaluate    $tx.to_base64().encode()
        ${is_all}=    Evaluate    $sh is None or int($sh) == int(embit.transaction.SIGHASH.ALL)    modules=embit.transaction
        IF    ${is_all}
            ${signed}=    Sim Query    sign ${unsigned_b}    ${True}
        ELSE
            ${signed}=    Sim Query    sign ${unsigned_b}    ${True}    ${True}
        END
        Should Start With    ${signed}    cHNi
        ${psbts}=    Evaluate    [$unsigned_b.decode(), $signed.decode()]
        ${combined}=    Call Method    ${RPC}    combinepsbt    ${psbts}
        ${final}=    Call Method    ${RPC}    finalizepsbt    ${combined}
        Should Be True    ${final}[complete]
        ${hexes}=    Evaluate    [$final["hex"]]
        ${res}=    Call Method    ${RPC}    testmempoolaccept    ${hexes}
        Should Be True    ${res}[0][allowed]
    END
