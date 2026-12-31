

### plants-4 — the closing run (2026-12-31 18:58Z, image `494e2374…`, 0 egress decisions)

The stage at `ee97a1b`: the executor fix (`e5b5be6`) and the generator's attribution fix together.

| | result |
|---|---|
| control (unmodified) | 118 cases, `control_silent: true`, fired `{}` |
| digit-routed-as-key | **killed** — fired `{"digit-routed-as-key": 77}`, expected `['digit-routed-as-key']` |
| stale-release-is-a-tap | **killed** — fired `{"tap-across-screen-change": 2}`, expected `['tap-across-screen-change']` |
| delete-adds | **killed** — fired `{"delete-grows": 5}`, expected `['delete-grows']` |
| pin-drawn-unmasked | **killed** — fired `{"masked-area-leaks-content": 29}`, expected `['masked-area-leaks-content']` |
| reset-keeps-entry | **unbuildable** (by design) |

Every buildable plant is killed by its own invariant and the control is silent. Before the
day's fix the control fired three times under the old invariant; under the fixed invariant alone
(plants-1b) three plants survived; with taps landing but before the attribution fix (plants-2)
the control fired twice. The receipt is `plants-4.receipt.json`, the console `plants-4.console.log`.
