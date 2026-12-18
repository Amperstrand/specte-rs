# The addresses of a wallet with a policy, case by case (2026-12-18)

Until now the two address commands of the host were asked to succeed with the `Default`
wallet only, a single signature; a redeem script of several keys was hex that no wallet
owned (the limit of `../2026-12-18-differential-addresses/README.md`). The differential tool
makes a wallet with a policy of m-of-n whose keys are the device's own now, has the host add
it, and asks `showaddr` with the redeem script of the wallet and `verify_address` with its
address: 800 generated cases, 648 at parity, 57 on one family known and accepted, 95
unreachable on both sides, none unexplained. Nothing of the product was changed: the port
derives and finds the addresses of a wallet with a policy as the device does, on what was
asked. The tool gained two kinds, the derivation of an extended key (`xpub_of`), and three
corrections of its own. Lane `parity/differential-fuzz`, worktree `specte-rs-fuzz-diff`, from
`59c0fd4e`.

## The question

What the port answers where the legacy firmware answers otherwise when a host that added a
wallet with a policy of m-of-n asks `showaddr <script type> <path> <redeem script>` for the
address of the wallet at an index, and `bitcoin:<address>?index=<n>` to verify one: the
lookup of `find_wallet_from_address` (src/apps/wallets/manager.py:801-824), which no story
sends for a wallet of several keys.

## The method

As on 2026-12-18 (`../2026-12-18-differential-addresses/README.md`), with two kinds more
(`tools/differential/README.md`):

- `host_showaddr_multi`: `RealCrypto::show_address("showaddr")` with the redeem script of
  the wallet, against `DERIVE_ADDRESS` (manager.py:275-286, `showaddr` :683-724);
- `host_verify_address_multi`: `RealCrypto::show_address("verify_address")`, against
  `VERIFY_ADDRESS` (manager.py:260-273).

The wallet (`multisig_of`): two or three keys, the device's own, one account for each
(`48h/<coin>/<n>h`, or the `84h` of BIP-84), `multi` or `sortedmulti`, under `wsh`, `sh-wsh`
or `sh`, on one branch or on the two; the descriptor carries its keys as `xpub` on main and
`tpub` elsewhere (the wallets app refuses a key of another network, manager.py:777). The host
adds it as `Multi` before the request (`add`).

The tool derives a third way, asked of neither side: `xpub_of` (BIP-39, BIP-32 and the bytes
of an extended key), the redeem script of the wallet at an index (`m`, the keys pushed one
after the other, `n CHECKMULTISIG`, sorted where the wallet sorts), and the address of that
script under its wrapper (`_script_address`: Bech32 of P2WSH, Base58 of P2SH and of P2SH over
P2WSH) — kept in the case as `expected`.

`showaddr` carries a path that places the script: `m/<account>/<branch>/<index>`,
`<fingerprint of the mnemonic>/<account>/<branch>/<index>`, or the short one behind the
fingerprint of the key (`descriptor/arguments.py:291`). A verification carries the address
at the index the request names, on the first branch (the wallets app verifies the first
only). Near the cases that succeed stand: a path that places one index more than the script;
the keys of the script in another order where the wallet does not sort; another wrapper in
the request; the origin of the keys under another fingerprint (a key is still placed by the
fingerprint of the key itself); in a verification, the address of the second branch, of
another index, or an index written as a host writes it wrong. A case is marked to succeed
exactly where the device answers the address or `success`.

## The result

**The run** (seed `multi-full-2`, 25 kinds, 400 cases each, 10,000 cases, 61 s,
[summary-run.json](summary-run.json)): 8,687 at parity, 931 known on 12 families (all
accepted), 382 unreachable on both sides (no key of these words), no process died, nothing
unexplained. The two new kinds:

| kind | parity | known | unreachable |
|---|---|---|---|
| `host_showaddr_multi` | 356 | 0 | 44 |
| `host_verify_address_multi` | 292 | 57 | 51 |

**What agrees.** `showaddr`: the wallet was added on 356 cases; on the 252 that were to
succeed, the port and the device answered the address the tool derives itself, all of them —
under `wsh` (88), `sh` (82) and `sh-wsh` (82); on main (22), test (30), regtest (169) and
signet (31); from 1-of-2 to 3-of-3, the keys sorted (114) and unsorted (138); the
derivation of BIP-48 (181) and of BIP-84 (71); on wallets of one branch (182) and of two
(70); placed by `m` (126), by the fingerprint of the mnemonic (72) and by the fingerprint of
the key (54), ten of those with the origin of the keys under another fingerprint. On the 104
other cases whose wallet was added, the two sides refused alike, `Can't find wallet owning
address <address>`.

`verify_address`: the wallet was added on 349 cases; the 99 that were to succeed were
`success` on the device, 85 of them on the port too (the 14 others: the family below). On
the 250 that were not to succeed, neither side answered `success`: 78 `Can't find wallet
owning address <address>` (the second branch, another index), 129 an index the two sides
refuse alike (`1h`, `1.0`, `-1`, `2147483648`).

**The family.** 57 cases of `host_verify_address_multi` are the entry `verify-index-radix`
of the ledger (accepted, #467): on 14 that were to succeed with `0x0`, `0x1` or `0x5` as
their index, the device reads the number and answers `success`, the port `error: Unknown
error`; on 43 that were not to succeed, with `0x10`, `1_0` and the like, the device answers
`Can't find wallet owning address <address>`, the port `error: Unknown error`. The same on
the `Default` wallet (`host_verify_address`, 64 cases in this run).

**Three things of the tool, found on the way** (nothing of the port): a constant of `KEYS`
failed its checksum and is the key of the test mnemonic now; `_mp_int`, the model of `int()`
of MicroPython, read four forms otherwise than its simulator does (measured; the test says
what was measured); the cases marked to succeed are marked by what the device answers, not
by how the request looks (a vertical tab ahead of a `1` reads 1 on the two sides).

## Limits

- The keys of every wallet are the device's own: a wallet with a key of another device is
  generated only as the same keys under another fingerprint in the origin.
- `sortedmulti` is asked with the keys of the script in the order of their bytes; `multi`
  with the keys in the order of the descriptor, and once in ten with the first two changed.
- The indices are 0, 1, 2 and 5: the gap limit of the wallets app (20) is not exercised.
- The driver asks the `Crypto` seam; how the model assembles the line once the screen
  closes (`rust/model/src/host.rs:314-340`) is not exercised.
