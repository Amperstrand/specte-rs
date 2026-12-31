# 2026-12-31 — the real wallet behind `boot.wallet = "real"` of touch_seq (SPECTER-DIFF-FUZZ)

A dated snapshot. Branch `qual/specter-diff-fuzz-wallet-20261231`. `wallet-1` (16:48Z, image `494e2374…`, 0 egress decisions)
is the first compile of the change, in a disposable VM on hp-tg01: **6 errors**, all in
`rust/board/device/examples/touch_seq.rs` — the `bitcoin::hashes` HMAC API (`HmacSha256` import,
`HmacEngine::new` bounds), an `Arc<Mutex<Seen>>` called as a function (:458), and two borrow
conflicts (:271, :331). Console: `wallet-1.console.log`. The receipt is empty: nothing was built.
Not yet written on this branch: the Rust tests, `tools/differential/real_wallet.py`, the docs.
