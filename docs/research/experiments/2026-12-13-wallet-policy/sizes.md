# The firmware for its target

`cargo build --release -p specte-board`, then `arm-none-eabi-size`, through `heavy`.
The tree of `main` was taken with `git archive HEAD rust` into the scratch of the lane and
built from there.

| Tree | Wallet | text | data | bss |
| --- | --- | --- | --- | --- |
| `main` 17fbdea | without | 632944 | 80 | 9904 |

The other three lines are on the pull request if they were read before the lane ended.
