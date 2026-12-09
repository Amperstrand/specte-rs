DRAFT, not posted. A pull request to cryptoadvance/specter-diy is an external post: it needs the
owner's approval of this text, in a message, before anything is filed. The patch it carries is
`fix-wallet-type-order.patch` in this directory; it is committed as `d860c7f` on `fix/wallet-type-order`,
a branch off Amperstrand `master` and one commit on top of upstream `master`, which the patch applies
to unchanged (`fix-wallet-type-order.check.txt`). Nothing is pushed.

---

**xpubs: build the wallet-type OrderedDict from a list of pairs, so that the menu order does not depend on the compiler**

`create_wallet()` in `src/apps/xpubs/xpubs.py` fills an `OrderedDict` from a dict literal, pops the
type that is recommended for the key, and lists what is left under "Other". The order of that list
depends on how the file was compiled:

- The unix simulator compiles the application at run time. With `MICROPY_PY_COLLECTIONS_ORDEREDDICT`
  the compiler has a special case for `OrderedDict({...})` (`py/compile.c`, `MICROPY_COMP_CONST_LITERAL`):
  the entries are stored one by one, in the order of the source.
- The firmware image is frozen by `mpy-cross`, which is built without that option (`mpy-cross/mpconfigport.h`
  leaves the default of `py/mpconfig.h`). The literal is compiled as a plain dict, and
  `collections.OrderedDict` then copies its entries in the order of the hash table.

So the menu reads differently on the two: with a Native Segwit key, the simulator shows

    Native Segwit
    Other
      Nested Segwit
      Legacy
      Taproot

and a device with a frozen image shows `Legacy, Taproot, Nested Segwit` under "Other". `make test`
(`test/run_tests.py`, run from source in the unix interpreter) and every run of the simulator see
the first order; a release image shows the second. The same file, the same project, two menus.

The change builds the `OrderedDict` from a list of pairs, which has one order on every compiler:

```python
descriptors = OrderedDict([
    ("zpub", (...)),
    ("ypub", (...)),
    ("legacy", (...)),
    ("taproot", (...)),
])
```

What it changes for a user: on a device the three types under "Other" appear in the order of the
source, which is the order the simulator has always shown. Descriptors, titles and the recommended
entry are the same; nothing else in the file moves.

Tested:

- What CI runs: `make test` (19 tests), `test/run_native_tests.py` under CPython (80 tests) and
  `compileall`: OK before and after.
- `test/integration` with Bitcoin Core v27.1.0 on regtest, run by hand: 16 tests, OK before and after.
- Simulator (unix build): the menu has the source order when the application is compiled at run time
  and when it is loaded from bytecode that `mpy-cross` made; before, the two differed.
- STM32F469I-DISCO, image built from the patched tree: the menu has the source order with a Native
  Segwit, a Taproot and a Nested Segwit key; 97 stories that walk the device have the same traces
  there as in the simulator (before, one step of one story differed: this menu).

The evidence (traces of both targets before and after, the probe through both compilers, the test logs)
is in the Amperstrand research record of 2026-12-08 and can be attached here on request.
