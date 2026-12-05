*** Settings ***
Library    SpecterSim
Library    util.rpc
Library    Collections
Suite Setup    Compute Wallet Prefix

*** Test Cases ***
test_wpkh
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /0/*)
    ${d2}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /1/*)
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wpkh
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr wpkh m/${path}/0/5    ${True}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wpkh
    ${path}=    Set Variable    49h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    sh(wpkh([    ${fgp}    /${path}]    ${xpub}    /0/*))
    ${d2}=    Catenate    SEPARATOR=    sh(wpkh([    ${fgp}    /${path}]    ${xpub}    /1/*))
    ${d3}=    Catenate    SEPARATOR=    sh(wpkh([    ${fgp}    /${path}]    ${xpub}    /{0,1}/*))
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _sh_wpkh
    ${res}=    Query    addwallet shwpkh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr sh-wpkh m/${path}/0/5    ${True}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_strange_derivation
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /44/8/*)
    ${d2}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /55/8/*)
    ${d3}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /{44,55}/8/*)
    ${res}=    Query    addwallet weird&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr wpkh m/${path}/44/8/5    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _weird
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /0/*,    ${cosigner}    /0/*))
    ${d2}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /1/*,    ${cosigner}    /1/*))
    ${d3}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /{0,1}/*,    ${cosigner}    /{0,1}/*))
    ${res}=    Query    addwallet wsh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).witness_script().data.hex()    modules=embit.descriptor
    ${res}=    Query    showaddr wsh m/${path}/0/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sh_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    sh(wsh(multi(1,[    ${fgp}    /${path}]    ${xpub}    /0/*,    ${cosigner}    /0/*)))
    ${d2}=    Catenate    SEPARATOR=    sh(wsh(multi(1,[    ${fgp}    /${path}]    ${xpub}    /1/*,    ${cosigner}    /1/*)))
    ${d3}=    Catenate    SEPARATOR=    sh(wsh(multi(1,[    ${fgp}    /${path}]    ${xpub}    /{0,1}/*,    ${cosigner}    /{0,1}/*)))
    ${res}=    Query    addwallet shwsh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).witness_script().data.hex()    modules=embit.descriptor
    ${res}=    Query    showaddr sh-wsh m/${path}/0/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _sh_wsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_weird_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /5/*,    ${cosigner}    /2/5/*))
    ${d2}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /8/*,    ${cosigner}    /3/5/*))
    ${d3}=    Catenate    SEPARATOR=    wsh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /{5,8}/*,    ${cosigner}    /{2,3}/5/*))
    ${res}=    Query    addwallet wshmeh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).witness_script().data.hex()    modules=embit.descriptor
    ${res}=    Query    showaddr wsh m/${path}/5/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wshmeh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_miniscript
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${desc}=    Catenate    SEPARATOR=    wsh(and_v(v:pk([    ${fgp}    /${path}]    ${xpub}    /{0,1}/*),after(10)))
    ${res}=    Query    addwallet mini&${desc}    ${True}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _mini
    ${d}=    Evaluate    embit.descriptor.Descriptor.from_string('''${desc}''')    modules=embit.descriptor
    ${regtest}=    Evaluate    embit.networks.NETWORKS['regtest']    modules=embit.networks
    ${dscr5}=    Call Method    ${d}    derive    ${5}
    ${addr}=    Call Method    ${dscr5}    address    ${regtest}
    ${ws}=    Call Method    ${dscr5}    witness_script
    ${ws_data}=    Call Method    ${ws}    __getattribute__    data
    ${sc}=    Call Method    ${ws_data}    hex
    ${res}=    Query    showaddr wsh m/${path}/0/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${d1}=    Evaluate    embit.descriptor.Descriptor.from_string('''${desc}''').derive(${2}, branch_index=${0})    modules=embit.descriptor
    ${d2}=    Evaluate    embit.descriptor.Descriptor.from_string('''${desc}''').derive(${3}, branch_index=${1})    modules=embit.descriptor
    ${addr1}=    Call Method    ${d1}    address    ${regtest}
    ${addr2}=    Call Method    ${d2}    address    ${regtest}
    ${res}=    Query    bitcoin:${addr1}?index=2    ${True}
    Should Not Contain    ${res}    Can't find wallet
    ${rpc}=    Prepare Rpc
    ${wdefault}=    Call Method    ${rpc}    wallet    ${EMPTY}
    ${help_text}=    Call Method    ${rpc}    help    createwallet
    ${has_descriptor_support}=    Run Keyword And Return Status    Should Contain    ${help_text}    6. descriptors
    IF    ${has_descriptor_support}
        Call Method    ${rpc}    createwallet    ${wname}    ${True}    ${True}    ${EMPTY}    ${False}    ${False}
    ELSE
        Call Method    ${rpc}    createwallet    ${wname}    ${True}    ${True}
    END
    ${w}=    Call Method    ${rpc}    wallet    ${wname}
    ${spk1}=    Create Dictionary    address=${addr1}
    ${spk2}=    Create Dictionary    address=${addr2}
    ${item1}=    Create Dictionary    scriptPubKey=${spk1}    internal=${False}    timestamp=now    watchonly=${True}
    ${item2}=    Create Dictionary    scriptPubKey=${spk2}    internal=${True}    timestamp=now    watchonly=${True}
    ${items}=    Create List    ${item1}    ${item2}
    ${opts}=    Create Dictionary    rescan=${False}
    ${res}=    Call Method    ${w}    importmulti    ${items}    ${opts}
    FOR    ${k}    IN    @{res}
        Should Be True    ${k}[success]
    END
    Call Method    ${wdefault}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${rpc}    mine
    ${unspent}=    Call Method    ${w}    listunspent
    ${n}=    Get Length    ${unspent}
    Should Be True    ${n} > 0
    ${u}=    Get From List    ${unspent}    ${0}
    ${txid}=    Get From Dictionary    ${u}    txid
    ${vout}=    Get From Dictionary    ${u}    vout
    ${inp}=    Create Dictionary    txid=${txid}    vout=${vout}
    ${inputs}=    Create List    ${inp}
    ${newaddr}=    Call Method    ${wdefault}    getnewaddress
    ${out1}=    Create Dictionary    ${newaddr}=${0.002}
    ${out2}=    Create Dictionary    ${addr2}=${0.09799}
    ${outputs}=    Create List    ${out1}    ${out2}
    ${rawtx}=    Call Method    ${w}    createrawtransaction    ${inputs}    ${outputs}
    ${b64}=    Call Method    ${w}    converttopsbt    ${rawtx}
    ${psbt}=    Evaluate    embit.psbt.PSBT.from_base64('''${b64}''')    modules=embit.psbt
    Call Method    ${psbt}    __setattr__    locktime    ${11}
    ${psbt_inputs}=    Call Method    ${psbt}    __getattribute__    inputs
    ${inp0}=    Get From List    ${psbt_inputs}    ${0}
    Call Method    ${inp0}    __setattr__    sequence    ${10}
    ${ws1}=    Call Method    ${d1}    witness_script
    Call Method    ${inp0}    __setattr__    witness_script    ${ws1}
    ${d1_keys}=    Call Method    ${d1}    __getattribute__    keys
    ${k0}=    Get From List    ${d1_keys}    ${0}
    ${sec}=    Call Method    ${k0}    sec
    ${sechex}=    Call Method    ${sec}    hex
    ${pub}=    Evaluate    embit.ec.PublicKey.parse(bytes.fromhex('''${sechex}'''))    modules=embit.ec
    ${dp}=    Evaluate    embit.psbt.DerivationPath(bytes.fromhex('''${fgp}'''), embit.bip32.parse_path('''m/${path}''')+[0,2])    modules=embit.psbt,embit.bip32
    ${bip32_derivations}=    Call Method    ${inp0}    __getattribute__    bip32_derivations
    Set To Dictionary    ${bip32_derivations}    ${pub}    ${dp}
    ${tx}=    Call Method    ${w}    gettransaction    ${txid}
    ${txhex}=    Get From Dictionary    ${tx}    hex
    ${t}=    Evaluate    embit.transaction.Transaction.from_string('''${txhex}''')    modules=embit.transaction
    ${t_vouts}=    Call Method    ${t}    __getattribute__    vout
    ${wuo}=    Get From List    ${t_vouts}    ${vout}
    Call Method    ${inp0}    __setattr__    witness_utxo    ${wuo}
    ${psbt_outputs}=    Call Method    ${psbt}    __getattribute__    outputs
    ${out1obj}=    Get From List    ${psbt_outputs}    ${1}
    ${ws2}=    Call Method    ${d2}    witness_script
    Call Method    ${out1obj}    __setattr__    witness_script    ${ws2}
    ${d2_keys}=    Call Method    ${d2}    __getattribute__    keys
    ${k20}=    Get From List    ${d2_keys}    ${0}
    ${sec2}=    Call Method    ${k20}    sec
    ${sec2hex}=    Call Method    ${sec2}    hex
    ${pub2}=    Evaluate    embit.ec.PublicKey.parse(bytes.fromhex('''${sec2hex}'''))    modules=embit.ec
    ${dp2}=    Evaluate    embit.psbt.DerivationPath(bytes.fromhex('''${fgp}'''), embit.bip32.parse_path('''m/${path}''')+[1,3])    modules=embit.psbt,embit.bip32
    ${bip32_derivations2}=    Call Method    ${out1obj}    __getattribute__    bip32_derivations
    Set To Dictionary    ${bip32_derivations2}    ${pub2}    ${dp2}
    ${unsigned}=    Call Method    ${psbt}    to_base64
    ${signed}=    Query    sign ${unsigned}    ${True}
    ${stx}=    Evaluate    embit.psbt.PSBT.from_base64('''${signed}''')    modules=embit.psbt
    ${txobj}=    Call Method    ${psbt}    __getattribute__    tx
    ${vins}=    Call Method    ${txobj}    __getattribute__    vin
    ${vin0}=    Get From List    ${vins}    ${0}
    ${stx_inputs}=    Call Method    ${stx}    __getattribute__    inputs
    ${stxin0}=    Get From List    ${stx_inputs}    ${0}
    ${partial_sigs}=    Call Method    ${stxin0}    __getattribute__    partial_sigs
    ${sig}=    Get From Dictionary    ${partial_sigs}    ${pub}
    ${sigdata}=    Call Method    ${sig}    __getattribute__    data
    ${sighex}=    Call Method    ${sigdata}    hex
    ${ws1_data}=    Call Method    ${ws1}    __getattribute__    data
    ${wshex}=    Call Method    ${ws1_data}    hex
    ${witness}=    Evaluate    embit.script.Witness([bytes.fromhex('''${sighex}'''), bytes.fromhex('''${wshex}''')])    modules=embit.script
    Call Method    ${vin0}    __setattr__    witness    ${witness}
    ${finalhex}=    Call Method    ${t}    serialize
    ${finalhex}=    Call Method    ${finalhex}    hex
    Run Keyword And Expect Error    *Exception*    Call Method    ${rpc}    sendrawtransaction    ${finalhex}
    Call Method    ${rpc}    mine    ${11}
    ${res}=    Call Method    ${rpc}    sendrawtransaction    ${finalhex}
    Call Method    ${rpc}    mine
    ${resbytes}=    Evaluate    bytes.fromhex('''${res}''')
    Length Should Be    ${resbytes}    ${32}

test_legacy
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    /0/*)
    ${d2}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    /1/*)
    ${d3}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    )
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _pkh
    ${res}=    Query    addwallet pkh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr pkh m/${path}/0/5    ${True}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_legacy_sh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    sh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /0/*,    ${cosigner}    /0/*))
    ${d2}=    Catenate    SEPARATOR=    sh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /1/*,    ${cosigner}    /1/*))
    ${d3}=    Catenate    SEPARATOR=    sh(sortedmulti(1,[    ${fgp}    /${path}]    ${xpub}    /{0,1}/*,    ${cosigner}    /{0,1}/*))
    ${res}=    Query    addwallet legsh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).redeem_script().data.hex()    modules=embit.descriptor
    ${res}=    Query    showaddr sh m/${path}/0/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _legsh
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_sighashes
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /0/*)
    ${d2}=    Catenate    SEPARATOR=    wpkh([    ${fgp}    /${path}]    ${xpub}    /1/*)
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wpkhsighash
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr wpkh m/${path}/0/5    ${True}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    ${True}

test_sighashes_legacy
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    /0/*)
    ${d2}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    /1/*)
    ${d3}=    Catenate    SEPARATOR=    pkh([    ${fgp}    /${path}]    ${xpub}    /{0,1}/*)
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _pkhsighash
    ${res}=    Query    addwallet pkhsighsh&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${res}=    Query    showaddr pkh m/${path}/0/5    ${True}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${wname}    ${d1}    ${d2}    ${True}

test_with_private
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tprv8ffduPBLPgcNBZcXgCPo91WbmhXdpLKq8gtq7C6KnXbcqMPrj2NhSWp8WCjFarhBDi2TnPf7AcndKJZeF6Eq3uXXEbsbQZpk94cmrtopNH4
    ${cosigner_public}=    Set Variable    [12345678/41h/2h/0h]tpubDCMg3oDaY4J352eKZr4PYRAiLj3ZyfWjhzVcPi8dCoQ1fqedMRCHd1RzgLHXN7fbqMFCquaby2ETYKoVmjGLU7rdadZ2MeprqeHrJWHLKYn
    ${cosigner2}=    Set Variable    cUHFVwhcD4jJnVQkuDw5MdhZQVf2t6qSF6miA7UDnDSyiBNSZ4st
    ${cosigner2_public}=    Set Variable    0307208358ae8ccce81c81ea7a89683ee854e1002e05be8df39cb0ca5ed44eac29
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Query    fingerprint
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wsh(sortedmulti(3,[    ${fgp}    /${path}]    ${xpub}    /0/*,    ${cosigner_public}    /0/*,    ${cosigner2_public}    ))
    ${d2}=    Catenate    SEPARATOR=    wsh(sortedmulti(3,[    ${fgp}    /${path}]    ${xpub}    /1/*,    ${cosigner_public}    /1/*,    ${cosigner2_public}    ))
    ${d3}=    Catenate    SEPARATOR=    wsh(sortedmulti(3,[    ${fgp}    /${path}]    ${xpub}    /{0,1}/*,    ${cosigner}    /{0,1}/*,    ${cosigner2}    ))
    ${res}=    Query    addwallet wshpriv&${d3}    ${True}
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    ${sc}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).witness_script().data.hex()    modules=embit.descriptor
    ${res}=    Query    showaddr wsh m/${path}/0/5 ${sc}    ${True}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wshprv
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

test_no_derivation
    ${path}=    Set Variable    84h/1h/0h
    ${xpub}=    Query    xpub m/${path}
    ${d1}=    Catenate    SEPARATOR=    wpkh(    ${xpub}    /0/*)
    ${d2}=    Catenate    SEPARATOR=    wpkh(    ${xpub}    /1/*)
    ${wname}=    Catenate    SEPARATOR=    ${WALLET_PREFIX}    _wpkh_noder
    ${addr}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''').derive(${5}).address(embit.networks.NETWORKS['regtest'])    modules=embit.descriptor,embit.networks
    Sign With Descriptor    ${wname}    ${d1}    ${d2}

*** Keywords ***
Compute Wallet Prefix
    ${rand}=    Evaluate    random.randint(0, 0xFFFFFFFF)    modules=random
    ${hex}=    Convert To Hex    ${rand}    prefix=${EMPTY}    length=${8}    lowercase=${True}
    ${WALLET_PREFIX}=    Catenate    SEPARATOR=    test/    ${hex}
    Set Suite Variable    ${WALLET_PREFIX}

Sign With Descriptor
    [Arguments]    ${wname}    ${d1}    ${d2}    ${all_sighashes}=${False}
    ${d1obj}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d1}''')    modules=embit.descriptor
    ${d2obj}=    Evaluate    embit.descriptor.Descriptor.from_string('''${d2}''')    modules=embit.descriptor
    ${regtest}=    Evaluate    embit.networks.NETWORKS['regtest']    modules=embit.networks
    ${d1d}=    Call Method    ${d1obj}    derive    ${2}
    ${addr1}=    Call Method    ${d1d}    address    ${regtest}
    ${d2d}=    Call Method    ${d2obj}    derive    ${3}
    ${addr2}=    Call Method    ${d2d}    address    ${regtest}
    ${res}=    Query    bitcoin:${addr1}?index=2    ${True}
    Should Not Contain    ${res}    Can't find wallet
    ${rpc}=    Prepare Rpc
    ${info1}=    Call Method    ${rpc}    getdescriptorinfo    ${d1}
    ${d1c}=    Get From Dictionary    ${info1}    descriptor
    ${info2}=    Call Method    ${rpc}    getdescriptorinfo    ${d2}
    ${d2c}=    Get From Dictionary    ${info2}    descriptor
    Call Method    ${rpc}    createwallet    ${wname}    ${True}    ${True}
    ${w}=    Call Method    ${rpc}    wallet    ${wname}
    ${winfo}=    Call Method    ${w}    getwalletinfo
    ${use_descriptors}=    Evaluate    ${winfo}.get("descriptors", False)
    ${item1}=    Create Dictionary    desc=${d1c}    internal=${False}    timestamp=now    watchonly=${True}
    ${item2}=    Create Dictionary    desc=${d2c}    internal=${True}    timestamp=now    watchonly=${True}
    ${items}=    Create List    ${item1}    ${item2}
    ${opts}=    Create Dictionary    rescan=${False}
    IF    ${use_descriptors}
        Set To Dictionary    ${item1}    active=${True}
        Set To Dictionary    ${item2}    active=${True}
        ${res}=    Call Method    ${w}    importdescriptors    ${items}
    ELSE
        Set To Dictionary    ${item1}    range=${10}
        Set To Dictionary    ${item2}    range=${10}
        ${res}=    Call Method    ${w}    importmulti    ${items}    ${opts}
    END
    FOR    ${k}    IN    @{res}
        Should Be True    ${k}[success]
    END
    ${wdefault}=    Call Method    ${rpc}    wallet    ${EMPTY}
    Call Method    ${wdefault}    sendtoaddress    ${addr1}    ${0.1}
    Call Method    ${rpc}    mine
    ${empty_list}=    Create List
    ${newaddr}=    Call Method    ${wdefault}    getnewaddress
    ${outs}=    Create Dictionary    ${newaddr}=${0.002}
    ${options}=    Create Dictionary    includeWatching=${True}    changeAddress=${addr2}
    ${psbtdict}=    Call Method    ${w}    walletcreatefundedpsbt    ${empty_list}    ${outs}    ${0}    ${options}    ${True}
    ${unsigned}=    Get From Dictionary    ${psbtdict}    psbt
    ${sighashes}=    Evaluate    [None] if not ${all_sighashes} else [embit.transaction.SIGHASH.ALL, embit.transaction.SIGHASH.NONE, embit.transaction.SIGHASH.SINGLE] + [s | embit.transaction.SIGHASH.ANYONECANPAY for s in [embit.transaction.SIGHASH.ALL, embit.transaction.SIGHASH.NONE, embit.transaction.SIGHASH.SINGLE]]    modules=embit.transaction
    ${tx}=    Evaluate    embit.psbt.PSBT.from_base64('''${unsigned}''')    modules=embit.psbt
    FOR    ${sh}    IN    @{sighashes}
        ${tx_inputs}=    Call Method    ${tx}    __getattribute__    inputs
        FOR    ${inp}    IN    @{tx_inputs}
            Call Method    ${inp}    __setattr__    sighash_type    ${sh}
        END
        ${unsigned_b64}=    Call Method    ${tx}    to_base64
        ${confirm}=    Evaluate    ${sh} in [embit.transaction.SIGHASH.ALL, None]    modules=embit.transaction
        IF    ${confirm}
            ${signed}=    Query    sign ${unsigned_b64}    ${True}
        ELSE
            ${signed}=    Query    sign ${unsigned_b64}    ${True}    ${True}
        END
        ${ok}=    Run Keyword And Return Status    Should Start With    ${signed}    cHNi
        IF    not ${ok}    Fail    Signing failed for wallet ${wname}
        ${tosign}=    Create List    ${unsigned_b64}    ${signed}
        ${combined}=    Call Method    ${rpc}    combinepsbt    ${tosign}
        ${final}=    Call Method    ${rpc}    finalizepsbt    ${combined}
        ${complete}=    Get From Dictionary    ${final}    complete
        Should Be True    ${complete}
        ${fhex}=    Get From Dictionary    ${final}    hex
        ${fhexlist}=    Create List    ${fhex}
        ${accept}=    Call Method    ${rpc}    testmempoolaccept    ${fhexlist}
        ${res0}=    Get From List    ${accept}    ${0}
        ${allowed}=    Get From Dictionary    ${res0}    allowed
        Should Be True    ${allowed}
    END
