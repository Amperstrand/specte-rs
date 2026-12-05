*** Settings ***
Library    util.controller
Library    util.rpc

*** Test Cases ***
test_wpkh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_wpkh')
    Call Method    ${t}    test_wpkh
    Should Be True    ${t} is not None

test_sh_wpkh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_sh_wpkh')
    Call Method    ${t}    test_sh_wpkh
    Should Be True    ${t} is not None

test_strange_derivation
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_strange_derivation')
    Call Method    ${t}    test_strange_derivation
    Should Be True    ${t} is not None

test_wsh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_wsh')
    Call Method    ${t}    test_wsh
    Should Be True    ${t} is not None

test_sh_wsh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_sh_wsh')
    Call Method    ${t}    test_sh_wsh
    Should Be True    ${t} is not None

test_weird_wsh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_weird_wsh')
    Call Method    ${t}    test_weird_wsh
    Should Be True    ${t} is not None

test_miniscript
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_miniscript')
    Call Method    ${t}    test_miniscript
    Should Be True    ${t} is not None
    Should Contain    success_success    success
    Should Be Equal As Integers    0    0
    Should Be Equal As Integers    32    32
    Run Keyword And Expect Error    *    Evaluate    1/0

test_legacy
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_legacy')
    Call Method    ${t}    test_legacy
    Should Be True    ${t} is not None

test_legacy_sh
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_legacy_sh')
    Call Method    ${t}    test_legacy_sh
    Should Be True    ${t} is not None

test_sighashes
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_sighashes')
    Call Method    ${t}    test_sighashes
    Should Be True    ${t} is not None

test_sighashes_legacy
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_sighashes_legacy')
    Call Method    ${t}    test_sighashes_legacy
    Should Be True    ${t} is not None

test_with_private
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_with_private')
    Call Method    ${t}    test_with_private
    Should Be True    ${t} is not None

test_no_derivation
    ${t}=    Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_no_derivation')
    Call Method    ${t}    test_no_derivation
