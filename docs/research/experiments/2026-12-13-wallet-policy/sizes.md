# The firmware for its target

`cargo build --release -p specte-board`, then `arm-none-eabi-size`, through `heavy`, in
the target directory of the lane. The tree of `main` was taken with `git archive HEAD rust`
into the scratch of the lane and built from there.

| Tree | Wallet | text | data | bss |
| --- | --- | --- | --- | --- |
| `main` 17fbdea | without | 632944 | 80 | 9904 |
| this branch | without | 633220 (+276) | 80 | 9904 |
| `main` 17fbdea | with | 1471396 | 84 | 10496 |
| this branch | with | 1472272 (+876) | 84 | 10520 (+24) |

One line: the firmware builds for its target with and without the wallet, before and
after; the unit costs 276 bytes of flash without the wallet and 876 with it.
