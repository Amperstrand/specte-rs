| firmware, release | text | data | bss | image | left of the 2,097,152 | crc32 |
|---|---|---|---|---|---|---|
| the recorded answers (default), `opt-level = 3` | 854,424 | 80 | 7,760 | 854,544 | 1,242,608 | `0xe4b6ae96` |
| the recorded answers (default), `opt-level = "s"` | 730,364 | 80 | 7,768 | 730,448 | 1,366,704 | `0x0d360ad4` |
| the real wallet, small tables (`wallet`), `opt-level = "z"` | 1,341,384 | 84 | 8,224 | 1,341,476 | 755,676 | `0xa00e2008` |
| the same, `opt-level = "s"` | 1,585,832 | 84 | 8,232 | 1,585,924 | 511,228 | `0x67608587` |
| the same, `"s"` and the five crypto crates at `3` | 1,691,704 | 84 | 8,232 | 1,691,796 | 405,356 | `0x4d4a0d6b` |
| the same, `opt-level = 2` | 1,962,388 | 84 | 8,232 | 1,962,516 | 134,636 | `0xb34af61f` |
| the same, `opt-level = 3` | does not link | | | | 5,900 over | |
