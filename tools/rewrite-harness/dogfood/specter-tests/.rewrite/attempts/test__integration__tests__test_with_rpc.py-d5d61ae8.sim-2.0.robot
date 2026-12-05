*** Settings ***
Library    test_with_rpc.RPCTest

*** Test Cases ***
test_wpkh
    Run Keyword    test_wpkh

test_sh_wpkh
    Run Keyword    test_sh_wpkh

test_strange_derivation
    Run Keyword    test_strange_derivation

test_wsh
    Run Keyword    test_wsh

test_sh_wsh
    Run Keyword    test_sh_wsh

test_weird_wsh
    Run Keyword    test_weird_wsh

test_miniscript
    Run Keyword    test_miniscript

test_legacy
    Run Keyword    test_legacy

test_legacy_sh
    Run Keyword    test_legacy_sh

test_sighashes
    Run Keyword    test_sighashes

test_sighashes_legacy
    Run Keyword    test_sighashes_legacy

test_with_private
    Run Keyword    test_with_private

test_no_derivation
    Run Keyword    test_no_derivation
