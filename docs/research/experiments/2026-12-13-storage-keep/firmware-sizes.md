# The sizes of the firmware, before and after

Built with `rust/board/tools/build_image.py` in its box (the checkout at `/src`, one target
directory for the four, `--locked --offline`, toolchain `1.100.1`), from two commits:
`fcfcf32` (`origin/main` when the pull request was made) and `4e29182` (the sources of the
head of the pull request; the commits after it are documents). Each image is one build from
its commit: `differs` is empty in the four manifests (`image-*.json` here). The sections are
said by `arm-none-eabi-size -A` on the ELF.

| Commit | Features | Image (bytes) | `.text` | `.rodata` | `.data` | `.bss` |
|---|---|---|---|---|---|---|
| `fcfcf32` | wallet | 1,471,860 | 1,047,616 | 423,716 | 84 | 10,520 |
| `4e29182` | wallet | 1,481,756 | 1,057,344 | 423,884 | 84 | 10,552 |
| `fcfcf32` | none | 633,640 | 415,576 | 217,544 | 80 | 9,904 |
| `4e29182` | none | 643,432 | 425,192 | 217,720 | 80 | 9,936 |

The step costs 9,896 bytes of image with the wallet (0.67 %) and 9,792 without: with the
wallet, 9,728 of code and 168 of constants. That is the path in the seam of the card, the
folder of the port and the hooks in the model; the wallet and the card crates do not change.
The static RAM (`.bss`) grows by 32 bytes: what the model holds of what the card keeps
(`Kept`: the list of the wallets of the key, the fingerprint, one flag). `.data` does not
move.

The same two builds were taken before `fcfcf32` was merged (`5b336b4` against `5ae2bea`):
1,470,268 → 1,480,164 with the wallet and 632,040 → 641,840 without, the same differences.

The images, by SHA-256:

- `fcfcf32`, wallet: `7b0edd447cb98ed5bc5b15245e93c1af46587bd06ecc047907a9eb27da20d12f`
- `4e29182`, wallet: `f35198204cea8d332a770de56611d702e1579ec85b8e79b5ebb2c01540a8857a`
- `fcfcf32`, none: `41453393f5375452368b9b541913844e691441bbb3173728ae0df9dd4c1253de`
- `4e29182`, none: `882bb0f0bd9586e228e6f5369f3a758adc608889770c02a5029754256d852fbf`

Not measured: the heap and the stack at the load of the wallets of a card (the list is read
into `String`s; a wallet is two small files), and the time of a start on a real card. On the
loopback the start took 0.026 s before the cycle and 0.028 s after, with the wallet and the
name loaded (`journey-power-cycle.json`, `boot_seconds`).
