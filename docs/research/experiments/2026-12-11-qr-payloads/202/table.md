| moment | the port shows | the oracle shows | the expectation | the port | the oracle | the decoders (port; oracle) |
|---|---|---|---|---|---|---|
| `xpub.single` | `[73c5da0a/84h/1h/0h]…vZVnsc` (131) | `[73c5da0a/84h/1h/0h]…vZVnsc` (131) | `[73c5da0a/84h/1h…vZVnsc` (131) | equal | equal | agree; agree |
| `xpub.native` | `[73c5da0a/84h/1h/0h]…vZVnsc` (131) | `[73c5da0a/84h/1h/0h]…vZVnsc` (131) | `[73c5da0a/84h/1h…vZVnsc` (131) | equal | equal | agree; agree |
| `xpub.taproot` | `[73c5da0a/86h/1h/0h]…jfjZzX` (131) | `[73c5da0a/86h/1h/0h]…jfjZzX` (131) | `[73c5da0a/86h/1h…jfjZzX` (131) | equal | equal | agree; agree |
| `xpub.nested` | `[73c5da0a/49h/1h/0h]…FHYfgY` (131) | `[73c5da0a/49h/1h/0h]…FHYfgY` (131) | `[73c5da0a/49h/1h…FHYfgY` (131) | equal | equal | agree; agree |
| `xpub.multisig` | `[73c5da0a/48h/1h/0h/…GehGmq` (134) | `[73c5da0a/48h/1h/0h/…GehGmq` (134) | `[73c5da0a/48h/1h…GehGmq` (134) | equal | equal | agree; agree |
| `xpub.custom` | `[73c5da0a/84h/1h/5h/…Uks5CA` (134) | `[73c5da0a/84h/1h/5h/…Uks5CA` (134) | `[73c5da0a/84h/1h…Uks5CA` (134) | equal | equal | agree; agree |
| `xpub.words24` | `[5436d724/84h/1h/0h]…5H9kyV` (131) | `[5436d724/84h/1h/0h]…5H9kyV` (131) | `[5436d724/84h/1h…5H9kyV` (131) | equal | equal | agree; agree |
| `xpub.vector2` | `[b8688df1/84h/1h/0h]…eP5Kwt` (131) | `[b8688df1/84h/1h/0h]…eP5Kwt` (131) | `[b8688df1/84h/1h…eP5Kwt` (131) | equal | equal | agree; agree |
| `address.0` | `bitcoin:bcrt1q6rz28m…z3cppk` (52) | `bitcoin:bcrt1q6rz28m…z3cppk` (52) | `bitcoin:bcrt1q6r…z3cppk` (52) | equal | equal | agree; agree |
| `address.1` | `bitcoin:bcrt1qd7spv5…s707jh` (52) | `bitcoin:bcrt1qd7spv5…s707jh` (52) | `bitcoin:bcrt1qd7…s707jh` (52) | equal | equal | agree; agree |
| `address.2` | `bitcoin:bcrt1qxdyjf6…jkxz0z` (52) | `bitcoin:bcrt1qxdyjf6…jkxz0z` (52) | `bitcoin:bcrt1qxd…jkxz0z` (52) | equal | equal | agree; agree |
| `wallet.export` | `{"descriptor": "wpkh…ault"}` (188) | `{"descriptor": "wpkh…ault"}` (188) | `{"descriptor": "…ault"}` (188) | equal | equal | agree; agree |
| `mnemonic.plain` | `abandon abandon aban… about` (93) | `abandon abandon aban… about` (93) | `abandon abandon … about` (93) | equal | equal | agree; agree |
| `mnemonic.seedqr` | `00000000000000000000…000003` (48) | `00000000000000000000…000003` (48) | `0000000000000000…000003` (48) | equal | equal | agree; agree |
| `mnemonic.compact` | `················` (16) | `················` (16) | 16 bytes `0000000000000000…` | equal | equal | agree; agree |
| `mnemonic24.plain` | `abandon abandon aban…on art` (187) | `abandon abandon aban…on art` (187) | `abandon abandon …on art` (187) | equal | equal | agree; agree |
| `mnemonic24.seedqr` | `00000000000000000000…000102` (96) | `00000000000000000000…000102` (96) | `0000000000000000…000102` (96) | equal | equal | agree; agree |
| `mnemonic24.compact` | `····················…······` (32) | `····················…······` (32) | 32 bytes `0000000000000000…` | equal | equal | agree; agree |
| `bip85.mnemonic12` | `prosper short ramp p…e fold` (79) | `prosper short ramp p…e fold` (79) | `prosper short ra…e fold` (79) | equal | equal | agree; agree |
| `bip85.mnemonic24` | `stick exact spice so…jaguar` (154) | `stick exact spice so…jaguar` (154) | `stick exact spic…jaguar` (154) | equal | equal | agree; agree |
| `bip85.mnemonic18` | `winter brother stamp…ne fox` (113) | `winter brother stamp…ne fox` (113) | `winter brother s…ne fox` (113) | equal | equal | agree; agree |
| `bip85.wif` | `L5ZHSrU5auKHKJuK4Kny…jPNArr` (52) | `L5ZHSrU5auKHKJuK4Kny…jPNArr` (52) | `L5ZHSrU5auKHKJuK…jPNArr` (52) | equal | equal | agree; agree |
| `bip85.xprv` | `xprv9s21ZrQH143K378o…RfmmmG` (111) | `xprv9s21ZrQH143K378o…RfmmmG` (111) | `xprv9s21ZrQH143K…RfmmmG` (111) | equal | equal | agree; agree |
| `bip85.entropy32` | `e477d4694160a384b28e…8f8c45` (64) | `e477d4694160a384b28e…8f8c45` (64) | `e477d4694160a384…8f8c45` (64) | equal | equal | agree; agree |
| `tx.signed` | **no code** | not reachable | the signed PSBT the device answers (src/hosts/sd.py:114-142  | no code | not reachable | both read nothing; — |
| `sd.psbt.text` | not reachable | `cHNidP8BAHECAAAAAUf8…EAAAA=` (356) | the signed PSBT the device answers (src/hosts/sd.py:114-142  | not reachable | equal | —; agree |
| `sd.psbt.crypto` | not reachable | 10 frames, first `UR:CRYPTO-PS…BBGDCP` (323) | the signed PSBT the device answers (src/hosts/sd.py:114-142  | not reachable | not decoded | —; agree |
| `sd.psbt.bcur` | not reachable | `UR:BYTES/TYQS5URNVF6…YLPTTT` (446) | the signed PSBT the device answers (src/hosts/sd.py:114-142  | not reachable | not decoded | —; agree |
| `blinding.key` | not reachable | not reachable | — | not reachable | not reachable | —; — |
