# The sizes of the firmware, before and after

Built with `rust/board/tools/build_image.py` in its box (the checkout at `/src`, one target
directory for the four, `--locked --offline`, toolchain `1.100.1`), from two commits: `5b336b4`
(`origin/main` at the start of the lane) and `5ae2bea` (the lane). The image of each commit is
one build apart from the sources: `differs` is empty in the four manifests (`image-*.json`
here). The sections are said by `arm-none-eabi-size -A` on the ELF.

| Commit | Features | Image (bytes) | `.text` | `.rodata` | `.data` | `.bss` |
|---|---|---|---|---|---|---|
| `5b336b4` | wallet | 1,470,268 | 1,047,584 | 422,156 | 84 | 10,520 |
| `5ae2bea` | wallet | 1,480,164 | 1,057,312 | 422,324 | 84 | 10,552 |
| `5b336b4` | none | 632,040 | 415,536 | 215,984 | 80 | 9,904 |
| `5ae2bea` | none | 641,840 | 425,160 | 216,160 | 80 | 9,936 |

The step costs 9,896 bytes of image with the wallet (0.67 %) and 9,800 without: 9,728 of code
and 168 of constants with the wallet, where the path in the seam of the card, the folder of
the port and the two hooks are. The static RAM (`.bss`) grows by 32 bytes: what the model
holds of what the card keeps (`Kept`: the list of the wallets of the key, the fingerprint,
one flag). `.data` does not move.

The images, by SHA-256:

- `5b336b4`, wallet: `e3fd4acba814b41c03fe9eed7b24aabe8941ebc730edc1e563efbee9478b61fc`
- `5ae2bea`, wallet: `36109f8a8fdd5a8ae849cb85965dd6ad7a30440dabd3234bff3fcb0ea43da368`
- `5b336b4`, none: `6aaa0756c9d95a327fa8b88d0ed129c9d4663ad1891c3a901e2297511d522dac`
- `5ae2bea`, none: `1b36559eee00fb3720245f5c2b0b2c334d61dab1569b892674e95b5a0c7dbd61`

Not measured: the heap and the stack at the load of the wallets of a card (the list is read
into `String`s; a wallet is two small files), and the time of a start on a real card. On the
loopback the start took 0.027 s before the cycle and 0.029 s after, with the wallet and the
name loaded (`journey-power-cycle.json`, `boot_seconds`).
