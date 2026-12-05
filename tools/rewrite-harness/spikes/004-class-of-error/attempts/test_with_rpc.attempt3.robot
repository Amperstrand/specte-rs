*** Settings ***
Library    Collections

*** Test Cases ***
test_wpkh
    [Documentation]    Native segwit single-sig
    ${ns}=    New Ns
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Evaluate    wallet_prefix+"_wpkh"    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wpkh m/${path}/0/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_sh_wpkh
    [Documentation]    Native segwit single-sig
    ${ns}=    New Ns
    ${path}=    Set Variable    49h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/0/*))
    ${d2}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/1/*))
    ${d3}=    Set Variable    sh(wpkh([${fgp}/${path}]${xpub}/{0,1}/*))
    ${wname}=    Evaluate    wallet_prefix+"_sh_wpkh"    namespace=${ns}
    ${res}=    Evaluate    sim.query("addwallet shwpkh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr sh-wpkh m/${path}/0/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_strange_derivation
    ${ns}=    New Ns
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/44/8/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/55/8/*)
    ${d3}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/{44,55}/8/*)
    ${res}=    Evaluate    sim.query("addwallet weird&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wpkh m/${path}/44/8/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_weird"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_wsh
    ${ns}=    New Ns
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    ${res}=    Evaluate    sim.query("addwallet wsh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wsh m/${path}/0/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_wsh"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_sh_wsh
    ${ns}=    New Ns
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*)))
    ${d2}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*)))
    ${d3}=    Set Variable    sh(wsh(multi(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*)))
    ${res}=    Evaluate    sim.query("addwallet shwsh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr sh-wsh m/${path}/0/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_sh_wsh"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_weird_wsh
    ${ns}=    New Ns
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/5/*,${cosigner}/2/5/*))
    ${d2}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/8/*,${cosigner}/3/5/*))
    ${d3}=    Set Variable    wsh(sortedmulti(1,[${fgp}/${path}]${xpub}/{5,8}/*,${cosigner}/{2,3}/5/*))
    ${res}=    Evaluate    sim.query("addwallet wshmeh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wsh m/${path}/5/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_wshmeh"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_miniscript
    ${ns}=    New Ns
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    Set To Dictionary    ${ns}    fgp=${fgp}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${desc}=    Set Variable    wsh(and_v(v:pk([${fgp}/${path}]${xpub}/{0,1}/*),after(10)))
    ${res}=    Evaluate    sim.query("addwallet mini&${desc}"\, [True])    namespace=${ns}
    ${wname}=    Evaluate    wallet_prefix+"_mini"    namespace=${ns}
    Set To Dictionary    ${ns}    wname=${wname}
    ${d}=    Evaluate    Descriptor.from_string(r'''${desc}''')    namespace=${ns}
    Set To Dictionary    ${ns}    d=${d}
    ${addr}=    Evaluate    d.derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    d.derive(5).witness_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wsh m/${path}/0/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${d1}=    Evaluate    d.derive(2\, branch_index=0)    namespace=${ns}
    ${d2}=    Evaluate    d.derive(3\, branch_index=1)    namespace=${ns}
    Set To Dictionary    ${ns}    d1=${d1}    d2=${d2}
    ${addr1}=    Evaluate    d1.address(NETWORKS['regtest'])    namespace=${ns}
    ${addr2}=    Evaluate    d2.address(NETWORKS['regtest'])    namespace=${ns}
    Set To Dictionary    ${ns}    addr1=${addr1}    addr2=${addr2}
    ${res}=    Evaluate    sim.query("bitcoin:"+addr1+"?index=2"\, [True])    namespace=${ns}
    Set To Dictionary    ${ns}    res=${res}
    ${found}=    Evaluate    b"Can't find wallet" in res    namespace=${ns}
    Should Not Be True    ${found}
    ${help}=    Evaluate    rpc.help("createwallet")    namespace=${ns}
    Set To Dictionary    ${ns}    help=${help}
    ${hasdesc}=    Evaluate    "6. descriptors" in help    namespace=${ns}
    ${created}=    Run Keyword If    ${hasdesc}    Evaluate    rpc.createwallet(wname\, True\, True\, ""\, False\, False)    namespace=${ns}
    ...    ELSE    Evaluate    rpc.createwallet(wname\, True\, True)    namespace=${ns}
    ${w}=    Evaluate    rpc.wallet(wname)    namespace=${ns}
    Set To Dictionary    ${ns}    w=${w}
    ${res}=    Evaluate    w.importmulti([{"scriptPubKey": {"address": addr1}\, "internal": False\, "timestamp": "now"\, "watchonly": True}\, {"scriptPubKey": {"address": addr2}\, "internal": True\, "timestamp": "now"\, "watchonly": True}]\, {"rescan": False})    namespace=${ns}
    Set To Dictionary    ${ns}    res=${res}
    ${ok}=    Evaluate    all([k["success"] for k in res])    namespace=${ns}
    Should Be True    ${ok}
    Evaluate    wdefault.sendtoaddress(addr1\, 0.1)    namespace=${ns}
    Evaluate    rpc.mine()    namespace=${ns}
    ${unspent}=    Evaluate    w.listunspent()    namespace=${ns}
    Set To Dictionary    ${ns}    unspent=${unspent}
    ${n}=    Get Length    ${unspent}
    Should Be True    ${n} > 0
    ${usel}=    Evaluate    [{"txid": u["txid"]\, "vout": u["vout"]} for u in unspent[:1]]    namespace=${ns}
    Set To Dictionary    ${ns}    usel=${usel}
    ${tx}=    Evaluate    w.createrawtransaction(usel\, [{wdefault.getnewaddress(): 0.002}\, {addr2: 0.09799}])    namespace=${ns}
    ${psbt}=    Evaluate    PSBT.from_base64(w.converttopsbt(tx))    namespace=${ns}
    Set To Dictionary    ${ns}    psbt=${psbt}
    Evaluate    setattr(psbt\, "locktime"\, 11)    namespace=${ns}
    Evaluate    setattr(psbt.inputs[0]\, "sequence"\, 10)    namespace=${ns}
    Evaluate    setattr(psbt.inputs[0]\, "witness_script"\, d1.witness_script())    namespace=${ns}
    ${pub}=    Evaluate    ec.PublicKey.parse(d1.keys[0].sec())    namespace=${ns}
    Set To Dictionary    ${ns}    pub=${pub}
    Evaluate    psbt.inputs[0].bip32_derivations.update({pub: DerivationPath(bytes.fromhex(fgp)\, bip32.parse_path("m/${path}")+[0\, 2])})    namespace=${ns}
    ${txd}=    Evaluate    w.gettransaction(usel[0]["txid"])    namespace=${ns}
    Set To Dictionary    ${ns}    txd=${txd}
    ${t}=    Evaluate    Transaction.from_string(txd["hex"])    namespace=${ns}
    Set To Dictionary    ${ns}    t=${t}
    Evaluate    setattr(psbt.inputs[0]\, "witness_utxo"\, t.vout[usel[0]["vout"]])    namespace=${ns}
    Evaluate    setattr(psbt.outputs[1]\, "witness_script"\, d2.witness_script())    namespace=${ns}
    ${pub2}=    Evaluate    ec.PublicKey.parse(d2.keys[0].sec())    namespace=${ns}
    Set To Dictionary    ${ns}    pub2=${pub2}
    Evaluate    psbt.outputs[1].bip32_derivations.update({pub2: DerivationPath(bytes.fromhex(fgp)\, bip32.parse_path("m/${path}")+[1\, 3])})    namespace=${ns}
    ${unsigned}=    Evaluate    psbt.to_base64()    namespace=${ns}
    Set To Dictionary    ${ns}    unsigned=${unsigned}
    ${signed}=    Evaluate    sim.query("sign "+unsigned\, [True])    namespace=${ns}
    Set To Dictionary    ${ns}    signed=${signed}
    ${stx}=    Evaluate    PSBT.from_base64(signed.decode())    namespace=${ns}
    ${txobj}=    Evaluate    psbt.tx    namespace=${ns}
    Set To Dictionary    ${ns}    stx=${stx}    t=${txobj}
    Evaluate    setattr(t.vin[0]\, "witness"\, Witness([stx.inputs[0].partial_sigs[pub]\, psbt.inputs[0].witness_script.data]))    namespace=${ns}
    Run Keyword And Expect Error    *Exception*    Evaluate    rpc.sendrawtransaction(t.serialize().hex())    namespace=${ns}
    Evaluate    rpc.mine(11)    namespace=${ns}
    ${res}=    Evaluate    rpc.sendrawtransaction(t.serialize().hex())    namespace=${ns}
    Evaluate    rpc.mine()    namespace=${ns}
    Set To Dictionary    ${ns}    res=${res}
    ${rlen}=    Evaluate    len(bytes.fromhex(res))    namespace=${ns}
    Should Be Equal As Integers    ${rlen}    ${32}

test_legacy
    [Documentation]    Native segwit single-sig
    ${ns}=    New Ns
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub})
    ${wname}=    Evaluate    wallet_prefix+"_pkh"    namespace=${ns}
    ${res}=    Evaluate    sim.query("addwallet pkh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr pkh m/${path}/0/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_legacy_sh
    ${ns}=    New Ns
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tpubDCUwbXdGiV5qFWMyaHBfdtDv1AZtUJmENrLMGEooEdyYka1Gk5FrBdoTp54EFWxopWi9H7udD4d8CxMNa2GUECRCodbBkd4eZfiQzbMXWU3
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/0/*,${cosigner}/0/*))
    ${d2}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/1/*,${cosigner}/1/*))
    ${d3}=    Set Variable    sh(sortedmulti(1,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*))
    ${res}=    Evaluate    sim.query("addwallet legsh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).redeem_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr sh m/${path}/0/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_legsh"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_sighashes
    [Documentation]    Native segwit single-sig
    ${ns}=    New Ns
    ${path}=    Set Variable    84h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    wpkh([${fgp}/${path}]${xpub}/1/*)
    ${wname}=    Evaluate    wallet_prefix+"_wpkhsighash"    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wpkh m/${path}/0/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${True}

test_sighashes_legacy
    [Documentation]    Native segwit single-sig
    ${ns}=    New Ns
    ${path}=    Set Variable    44h/1h/0h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    pkh([${fgp}/${path}]${xpub}/0/*)
    ${d2}=    Set Variable    pkh([${fgp}/${path}]${xpub}/1/*)
    ${d3}=    Set Variable    pkh([${fgp}/${path}]${xpub}/{0,1}/*)
    ${wname}=    Evaluate    wallet_prefix+"_pkhsighash"    namespace=${ns}
    ${res}=    Evaluate    sim.query("addwallet pkhsighsh&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr pkh m/${path}/0/5"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${True}

test_with_private
    ${ns}=    New Ns
    ${cosigner}=    Set Variable    [12345678/41h/2h/0h]tprv8ffduPBLPgcNBZcXgCPo91WbmhXdpLKq8gtq7C6KnXbcqMPrj2NhSWp8WCjFarhBDi2TnPf7AcndKJZeF6Eq3uXXEbsbQZpk94cmrtopNH4
    ${cosigner_public}=    Set Variable    [12345678/41h/2h/0h]tpubDCMg3oDaY4J352eKZr4PYRAiLj3ZyfWjhzVcPi8dCoQ1fqedMRCHd1RzgLHXN7fbqMFCquaby2ETYKoVmjGLU7rdadZ2MeprqeHrJWHLKYn
    ${cosigner2}=    Set Variable    cUHFVwhcD4jJnVQkuDw5MdhZQVf2t6qSF6miA7UDnDSyiBNSZ4st
    ${cosigner2_public}=    Set Variable    0307208358ae8ccce81c81ea7a89683ee854e1002e05be8df39cb0ca5ed44eac29
    ${path}=    Set Variable    49h/1h/0h/2h
    ${fgp}=    Evaluate    sim.query("fingerprint").decode()    namespace=${ns}
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/0/*,${cosigner_public}/0/*,${cosigner2_public}))
    ${d2}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/1/*,${cosigner_public}/1/*,${cosigner2_public}))
    ${d3}=    Set Variable    wsh(sortedmulti(3,[${fgp}/${path}]${xpub}/{0,1}/*,${cosigner}/{0,1}/*,${cosigner2}))
    ${res}=    Evaluate    sim.query("addwallet wshpriv&${d3}"\, [True])    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    ${sc}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).witness_script().data.hex()    namespace=${ns}
    ${res}=    Evaluate    sim.query("showaddr wsh m/${path}/0/5 ${sc}"\, [True]).decode()    namespace=${ns}
    Should Be Equal    ${res}    ${addr}
    ${wname}=    Evaluate    wallet_prefix+"_wshprv"    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

test_no_derivation
    [Documentation]    Default wallet without derivation path
    ${ns}=    New Ns
    ${path}=    Set Variable    84h/1h/0h
    ${xpub}=    Evaluate    sim.query("xpub m/${path}").decode()    namespace=${ns}
    ${d1}=    Set Variable    wpkh(${xpub}/0/*)
    ${d2}=    Set Variable    wpkh(${xpub}/1/*)
    ${wname}=    Evaluate    wallet_prefix+"_wpkh_noder"    namespace=${ns}
    ${addr}=    Evaluate    Descriptor.from_string('''${d1}''').derive(5).address(NETWORKS['regtest'])    namespace=${ns}
    Sign With Descriptor    ${ns}    ${wname}    ${d1}    ${d2}    ${False}

*** Keywords ***
New Ns
    ${ns}=    Evaluate    {'rpc': __import__('util.rpc'\, fromlist=['x']).prepare_rpc()\, 'sim': __import__('util.controller'\, fromlist=['x']).sim\, 'Descriptor': __import__('embit.descriptor'\, fromlist=['x']).Descriptor\, 'NETWORKS': __import__('embit.networks'\, fromlist=['x']).NETWORKS\, 'PSBT': __import__('embit.psbt'\, fromlist=['x']).PSBT\, 'DerivationPath': __import__('embit.psbt'\, fromlist=['x']).DerivationPath\, 'Transaction': __import__('embit.transaction'\, fromlist=['x']).Transaction\, 'SIGHASH': __import__('embit.transaction'\, fromlist=['x']).SIGHASH\, 'ec': __import__('embit.ec'\, fromlist=['x'])\, 'bip32': __import__('embit.bip32'\, fromlist=['x'])\, 'Witness': __import__('embit.script'\, fromlist=['x']).Witness\, 'wallet_prefix': "test/"+__import__('random').randint(0\, 0xFFFFFFFF).to_bytes(4\, 'big').hex()}
    ${wd}=    Evaluate    rpc.wallet("")    namespace=${ns}
    Set To Dictionary    ${ns}    wdefault=${wd}
    Return From Keyword    ${ns}

Sign With Descriptor
    [Arguments]    ${ns}    ${wname}    ${d1}    ${d2}    ${all_sighashes}=${False}
    Set To Dictionary    ${ns}    d1=${d1}    d2=${d2}    wname=${wname}
    ${desc1}=    Evaluate    Descriptor.from_string(d1)    namespace=${ns}
    ${desc2}=    Evaluate    Descriptor.from_string(d2)    namespace=${ns}
    Set To Dictionary    ${ns}    desc1=${desc1}    desc2=${desc2}
    ${addr1}=    Evaluate    desc1.derive(2).address(NETWORKS['regtest'])    namespace=${ns}
    ${addr2}=    Evaluate    desc2.derive(3).address(NETWORKS['regtest'])    namespace=${ns}
    Set To Dictionary    ${ns}    addr1=${addr1}    addr2=${addr2}
    ${res}=    Evaluate    sim.query("bitcoin:"+addr1+"?index=2"\, [True])    namespace=${ns}
    Set To Dictionary    ${ns}    res=${res}
    ${found}=    Evaluate    b"Can't find wallet" in res    namespace=${ns}
    Should Not Be True    ${found}
    ${d1c}=    Evaluate    rpc.getdescriptorinfo(d1)["descriptor"]    namespace=${ns}
    ${d2c}=    Evaluate    rpc.getdescriptorinfo(d2)["descriptor"]    namespace=${ns}
    Set To Dictionary    ${ns}    d1c=${d1c}    d2c=${d2c}
    Evaluate    rpc.createwallet(wname\, True\, True)    namespace=${ns}
    ${w}=    Evaluate    rpc.wallet(wname)    namespace=${ns}
    Set To Dictionary    ${ns}    w=${w}
    ${info}=    Evaluate    w.getwalletinfo()    namespace=${ns}
    Set To Dictionary    ${ns}    info=${info}
    ${usedesc}=    Evaluate    info.get("descriptors"\, False)    namespace=${ns}
    ${res}=    Run Keyword If    ${usedesc}    Evaluate    w.importdescriptors([{"desc": d1c\, "internal": False\, "timestamp": "now"\, "watchonly": True\, "active": True}\, {"desc": d2c\, "internal": True\, "timestamp": "now"\, "watchonly": True\, "active": True}])    namespace=${ns}
    ...    ELSE    Evaluate    w.importmulti([{"desc": d1c\, "internal": False\, "timestamp": "now"\, "watchonly": True\, "range": 10}\, {"desc": d2c\, "internal": True\, "timestamp": "now"\, "watchonly": True\, "range": 10}]\, {"rescan": False})    namespace=${ns}
    Set To Dictionary    ${ns}    res=${res}
    ${ok}=    Evaluate    all([k["success"] for k in res])    namespace=${ns}
    Should Be True    ${ok}
    Evaluate    wdefault.sendtoaddress(addr1\, 0.1)    namespace=${ns}
    Evaluate    rpc.mine()    namespace=${ns}
    ${psbtd}=    Evaluate    w.walletcreatefundedpsbt([]\, [{wdefault.getnewaddress(): 0.002}]\, 0\, {"includeWatching": True\, "changeAddress": addr2}\, True)    namespace=${ns}
    Set To Dictionary    ${ns}    psbtd=${psbtd}
    ${unsigned}=    Evaluate    psbtd["psbt"]    namespace=${ns}
    Set To Dictionary    ${ns}    unsigned=${unsigned}
    ${L}=    Run Keyword If    ${all_sighashes}    Evaluate    [None] + [SIGHASH.ALL\, SIGHASH.NONE\, SIGHASH.SINGLE] + [s | SIGHASH.ANYONECANPAY for s in [SIGHASH.ALL\, SIGHASH.NONE\, SIGHASH.SINGLE]]    namespace=${ns}
    ...    ELSE    Evaluate    [None]    namespace=${ns}
    Set To Dictionary    ${ns}    L=${L}
    ${tx}=    Evaluate    PSBT.from_base64(unsigned)    namespace=${ns}
    Set To Dictionary    ${ns}    tx=${tx}
    FOR    ${idx}    IN    0    1    2    3    4    5    6    7
        ${go}=    Evaluate    ${idx} < len(L)    namespace=${ns}
        Continue For Loop If    not ${go}
        ${sh}=    Evaluate    L[${idx}]    namespace=${ns}
        Set To Dictionary    ${ns}    sh=${sh}
        Evaluate    [setattr(inp\, "sighash_type"\, sh) for inp in tx.inputs]    namespace=${ns}
        ${unsigned}=    Evaluate    tx.to_base64().encode()    namespace=${ns}
        Set To Dictionary    ${ns}    unsigned=${unsigned}
        ${plain}=    Evaluate    sh in [SIGHASH.ALL\, None]    namespace=${ns}
        ${signed}=    Run Keyword If    ${plain}    Evaluate    sim.query(b"sign "+unsigned\, [True])    namespace=${ns}
        ...    ELSE    Evaluate    sim.query(b"sign "+unsigned\, [True\, True])    namespace=${ns}
        Set To Dictionary    ${ns}    signed=${signed}
        ${starts}=    Evaluate    signed.startswith(b"cHNi")    namespace=${ns}
        Should Be True    ${starts}
        ${combined}=    Evaluate    rpc.combinepsbt([unsigned.decode()\, signed.decode()])    namespace=${ns}
        Set To Dictionary    ${ns}    combined=${combined}
        ${final}=    Evaluate    rpc.finalizepsbt(combined)    namespace=${ns}
        Set To Dictionary    ${ns}    final=${final}
        ${complete}=    Evaluate    final["complete"]    namespace=${ns}
        Should Be True    ${complete}
        ${allowed}=    Evaluate    rpc.testmempoolaccept([final["hex"]])[0]["allowed"]    namespace=${ns}
        Should Be True    ${allowed}
    END
