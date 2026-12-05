*** Settings ***
Library    test_with_rpc.py
Library    util.py
Suite Setup    Set Wallet Prefix

*** Variables ***

*** Test Cases ***
test_wpkh
    [Documentation]    Native segwit single-sig
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wpkh m/${path}/0/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_wpkh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_sh_wpkh
    [Documentation]    Native segwit single-sig
    ${path}=    Set Variable    49h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/0/*))
    ${d2}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/1/*))
    ${d3}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/{0,1}/*))
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wpkh
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet shwpkh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr sh-wpkh m/${path}/0/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_sh_wpkh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_strange_derivation
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/44/8/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/55/8/*)
    ${d3}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/{44,55}/8/*)
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet weird&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wpkh m/${path}/44/8/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_weird
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_strange_derivation")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet wsh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${sc}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wsh m/${path}/0/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wsh
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_wsh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_sh_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*)))
    ${d2}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*)))
    ${d3}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*)))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet shwsh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${sc}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr sh-wsh m/${path}/0/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_sh_wsh
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_sh_wsh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_weird_wsh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/5/*,${cosigner}/2/5/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/8/*,${cosigner}/3/5/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{5,8}/*,${cosigner}/{2,3}/5/*))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet wshmeh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${sc}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wsh m/${path}/5/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshmeh
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_weird_wsh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_miniscript
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${desc}=    Set Variable    wsh(and_v(v:pk([${fgp}/${path}]${xpub}/{0,1}/*),after(10)))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet mini&${desc}", [True])    test_with_rpc
    ${wname}=    Set Variable    ${WALLET_PREFIX}_mini
    ${d}=    Evaluate    test_with_rpc.Descriptor.from_string('''${desc}''')    test_with_rpc
    ${addr}=    Evaluate    d.derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc    d=${d}
    ${sc}=    Evaluate    d.derive(5).witness_script().data.hex()    test_with_rpc    d=${d}
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wsh m/${path}/0/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${d1}=    Evaluate    d.derive(2, branch_index=0)    test_with_rpc    d=${d}
    ${d2}=    Evaluate    d.derive(3, branch_index=1)    test_with_rpc    d=${d}
    ${addr1}=    Evaluate    d1.address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc    d1=${d1}
    ${addr2}=    Evaluate    d2.address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc    d2=${d2}
    ${res}=    Evaluate    test_with_rpc.sim.query("bitcoin:${addr1}?index=2", [True])    test_with_rpc
    ${found}=    Evaluate    b"Can't find wallet" in res    res=${res}
    Should Not Be True    ${found}
    ${help}=    Evaluate    test_with_rpc.rpc.help("createwallet")    test_with_rpc
    ${has_descriptor_support}=    Evaluate    "6. descriptors" in help    help=${help}
    ${created}=    Evaluate    test_with_rpc.rpc.createwallet('''${wname}''', True, True, "", False, False) if has_descriptor_support else test_with_rpc.rpc.createwallet('''${wname}''', True, True)    test_with_rpc    has_descriptor_support=${has_descriptor_support}
    ${w}=    Evaluate    test_with_rpc.rpc.wallet('''${wname}''')    test_with_rpc
    ${ok}=    Evaluate    all([k["success"] for k in w.importmulti([{"scriptPubKey": {"address": addr1},"internal": False,"timestamp": "now","watchonly": True},{"scriptPubKey": {"address": addr2},"internal": True,"timestamp": "now","watchonly": True}],{"rescan": False})])    test_with_rpc    w=${w}    addr1=${addr1}    addr2=${addr2}
    Should Be True    ${ok}
    ${sent}=    Evaluate    test_with_rpc.wdefault.sendtoaddress(addr1, 0.1)    test_with_rpc    addr1=${addr1}
    Evaluate    test_with_rpc.rpc.mine()    test_with_rpc
    ${unspent}=    Evaluate    w.listunspent()    test_with_rpc    w=${w}
    ${n}=    Get Length    ${unspent}
    Should Be True    ${n} > 0
    ${unspent}=    Evaluate    [{"txid": u["txid"], "vout": u["vout"]} for u in unspent[:1]]    unspent=${unspent}
    ${tx}=    Evaluate    w.createrawtransaction(unspent, [{test_with_rpc.wdefault.getnewaddress(): 0.002},{addr2: 0.09799}])    test_with_rpc    w=${w}    unspent=${unspent}    addr2=${addr2}
    ${psbt}=    Evaluate    test_with_rpc.PSBT.from_base64(w.converttopsbt(tx))    test_with_rpc    w=${w}    tx=${tx}
    ${ns}=    Evaluate    {'psbt': psbt, 'd1': d1, 'd2': d2, 'fgp': fgp, 'ec': test_with_rpc.ec, 'bip32': test_with_rpc.bip32, 'DerivationPath': test_with_rpc.DerivationPath, 'Witness': test_with_rpc.Witness}    test_with_rpc    psbt=${psbt}    d1=${d1}    d2=${d2}    fgp=${fgp}
    Evaluate    exec("psbt.locktime = 11; psbt.inputs[0].sequence = 10", ns)    ns=${ns}
    Evaluate    exec("psbt.inputs[0].witness_script = d1.witness_script(); pub = ec.PublicKey.parse(d1.keys[0].sec()); psbt.inputs[0].bip32_derivations[pub] = DerivationPath(bytes.fromhex(fgp), bip32.parse_path('m/${path}')+[0,2])", ns)    ns=${ns}
    ${txres}=    Evaluate    w.gettransaction(unspent[0]["txid"])    test_with_rpc    w=${w}    unspent=${unspent}
    ${t}=    Evaluate    test_with_rpc.Transaction.from_string(tx["hex"])    test_with_rpc    tx=${txres}
    Set To Dictionary    ${ns}    t=${t}    unspent=${unspent}
    Evaluate    exec("psbt.inputs[0].witness_utxo = t.vout[unspent[0]['vout']]", ns)    ns=${ns}
    Evaluate    exec("psbt.outputs[1].witness_script = d2.witness_script(); pub2 = ec.PublicKey.parse(d2.keys[0].sec()); psbt.outputs[1].bip32_derivations[pub2] = DerivationPath(bytes.fromhex(fgp), bip32.parse_path('m/${path}')+[1,3])", ns)    ns=${ns}
    ${unsigned}=    Evaluate    psbt.to_base64()    psbt=${psbt}
    ${signed}=    Evaluate    test_with_rpc.sim.query("sign "+unsigned, [True])    test_with_rpc    unsigned=${unsigned}
    ${stx}=    Evaluate    test_with_rpc.PSBT.from_base64(signed.decode())    test_with_rpc    signed=${signed}
    ${txobj}=    Evaluate    psbt.tx    psbt=${psbt}
    Set To Dictionary    ${ns}    t=${txobj}    stx=${stx}
    Evaluate    exec("t.vin[0].witness = Witness([stx.inputs[0].partial_sigs[pub], psbt.inputs[0].witness_script.data])", ns)    ns=${ns}
    Run Keyword And Expect Error    *Exception*    Evaluate    test_with_rpc.rpc.sendrawtransaction(t.serialize().hex())    test_with_rpc    t=${txobj}
    Evaluate    test_with_rpc.rpc.mine(11)    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.rpc.sendrawtransaction(t.serialize().hex())    test_with_rpc    t=${txobj}
    Evaluate    test_with_rpc.rpc.mine()    test_with_rpc
    ${rlen}=    Evaluate    len(bytes.fromhex(res))    res=${res}
    Should Be Equal As Integers    ${rlen}    ${32}

test_legacy
    [Documentation]    Native segwit single-sig
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub})
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkh
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet pkh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr pkh m/${path}/0/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_legacy")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_legacy_sh
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet legsh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${sc}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).redeem_script().data.hex()    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr sh m/${path}/0/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_legsh
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_legacy_sh")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_sighashes
    [Documentation]    Native segwit single-sig
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkhsighash
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wpkh m/${path}/0/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_sighashes")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}    ${True}

test_sighashes_legacy
    [Documentation]    Native segwit single-sig
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub}/{0,1}/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_pkhsighash
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet pkhsighsh&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr pkh m/${path}/0/5", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_sighashes_legacy")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}    ${True}

test_with_private
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tprv8ffduPBLPgcNBZcXgCPo91WbmhXdpLKq8gtq7C6KnXbcqMPrj2NhSWp8WCjFarhBDi2TnPf7AcndKJZeF6Eq3uXXEbsbQZpk94cmrtopNH4
    ${cosigner_public}=    Set Variable    [12345678/41h/2h/0h]tpubDCMg3oDaY4J352eKZr4PYRAiLj3ZyfWjhzVcPi8dCoQ1fqedMRCHd1RzgLHXN7fbqMFCquaby2ETYKoVmjGLU7rdadZ2MeprqeHrJWHLKYn
    ${cosigner2}=    Set Variable    cUHFVwhcD4jJnVQkuDw5MdhZQVf2t6qSF6miA7UDnDSyiBNSZ4st
    ${cosigner2_public}=    Set Variable    0307208358ae8ccce81c81ea7a89683ee854e1002e05be8df39cb0ca5ed44eac29
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    test_with_rpc.sim.query("fingerprint").decode()    test_with_rpc
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/0/*,${cosigner_public}/0/*,${cosigner2_public}))
    ${d2}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/1/*,${cosigner_public}/1/*,${cosigner2_public}))
    ${d3}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*,${cosigner2}))
    ${res}=    Evaluate    test_with_rpc.sim.query("addwallet wshpriv&${d3}", [True])    test_with_rpc
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${sc}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    test_with_rpc
    ${res}=    Evaluate    test_with_rpc.sim.query("showaddr wsh m/${path}/0/5 ${sc}", [True]).decode()    test_with_rpc
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wshprv
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_with_private")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

test_no_derivation
    [Documentation]    Default wallet without derivation path
    ${path}=    Set Variable    84h/1h/0h
    ${xpub}=    Evaluate    test_with_rpc.sim.query("xpub m/${path}").decode()    test_with_rpc
    ${d1}=    Set Variable    wpkh(${xpub}/0/*)
    ${d2}=    Set Variable    wpkh(${xpub}/1/*)
    ${wname}=    Set Variable    ${WALLET_PREFIX}_wpkh_noder
    ${addr}=    Evaluate    test_with_rpc.Descriptor.from_string('''${d1}''').derive(5).address(test_with_rpc.NETWORKS['regtest'])    test_with_rpc
    ${t}=    Evaluate    test_with_rpc.RPCTest("test_no_derivation")    test_with_rpc
    Call Method    ${t}    sign_with_descriptor    ${wname}    ${d1}    ${d2}

*** Keywords ***
Set Wallet Prefix
    ${prefix}=    Evaluate    test_with_rpc.wallet_prefix    test_with_rpc
    Set Suite Variable    ${WALLET_PREFIX}    ${prefix}
