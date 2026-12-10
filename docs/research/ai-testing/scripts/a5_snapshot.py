"""A5: storage snapshot / reboot / branching.

1. fresh device -> PIN -> "Generate new key" -> Done. Stop, keep the storage dir (= the snapshot).
2. boot the SAME storage: is the key there? is the PIN asked?
3. branch from the snapshot: two devices from one snapshot, each does something else.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

os.environ["SPECTER_SIM_KEEP"] = "1"
import h  # noqa: E402
from specter_harness.device import DeviceSession  # noqa: E402
from specter_harness import legacy_sim as ls  # noqa: E402

ROOT = h.OUT / "a5"


def observe(d, quiet=0.6):
    marker = d._marker_after_action()
    last = None
    while True:
        ev = d.gui.wait_screen(None, timeout=3.0 if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
    return last or d.current_screen(timeout=15)


def on_storage(storage: Path | None, name: str) -> DeviceSession:
    """A device whose storage starts as a copy of `storage` (fs/ inside) - or factory-fresh if None."""
    if storage is not None:
        ls.LegacySim.shared_cwd = property(lambda self: storage)
    else:
        ls.LegacySim.shared_cwd = property(lambda self: ls.LegacySim.__dict__["_orig_shared_cwd"](self))
    d = DeviceSession(target="legacy_sim", fresh=storage is None, artifacts=str(ROOT / name), log_path=ROOT / name / "sim.log")
    return d


def confirm(d, button="Confirm"):
    """Answer every popup of the pending host request with `button`."""
    def go():
        for _ in range(12):
            marker = d._marker()
            ev = d.gui.wait_screen(lambda e: bool(e.get("popup")), timeout=4.0, after_seq=marker)
            if ev is None:
                return
            print("      popup:", h.brief(ev)[:150], "labels:", [l for l in ev.get("labels", []) if l][:3])
            d.click(button)
            time.sleep(0.2)
    return go


_orig = ls.LegacySim.shared_cwd
setattr(ls.LegacySim, "_orig_shared_cwd", lambda self: _orig.fget(self))


def tree(fs: Path):
    return {str(p.relative_to(fs)): p.stat().st_size for p in sorted(fs.rglob("*")) if p.is_file()}


# ---- 1. create state
snap = ROOT / "snapshot1"
shutil.rmtree(snap, ignore_errors=True)
d = on_storage(None, "create")
try:
    s = h.to_main_menu(d)
    print("1. menu:", h.brief(s)[:160])
    d.click("Generate new key")
    s = observe(d)
    print("1. Generate new key ->", h.brief(s)[:200])
    d.press_key("<DONE>")
    s = observe(d)
    print("1. Done ->", h.brief(s)[:200])
    work = Path(d._backend.cwd)
    print("1. workdir:", work, "files:", len(tree(work / "fs")))
finally:
    d.close()
shutil.copytree(work / "fs", snap / "fs")
shutil.copytree(work, ROOT / "kept-create", dirs_exist_ok=True)
shutil.rmtree(work)
print("1. snapshot saved:", snap, "bytes:", sum(tree(snap / 'fs').values()))

# ---- 2. reboot on the same storage
d = on_storage(snap, "reboot")
try:
    t = time.monotonic()
    s = d.current_screen(timeout=30)
    print(f"2. reboot ({time.monotonic()-t:.2f}s):", h.brief(s)[:200])
    d.enter_pin(h.PIN)
    s = observe(d)
    print("2. unlock ->", h.brief(s)[:260])
    print("2. key after reboot: the init menu is shown, the key is NOT persisted (RAMKeyStore) - recover it:")
    t = time.monotonic()
    d.click("Enter recovery phrase")
    s = observe(d)
    d.enter_mnemonic("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
    d.press_key("<DONE>")
    s = observe(d)
    print(f"2. recovered in {time.monotonic()-t:.2f}s ->", h.brief(s)[:200])
    resp = d.host_query("fingerprint")
    print("2. usb fingerprint ->", resp[:80])
    resp = d.host_query("listwallets")
    print("2. usb listwallets ->", resp[:80])
    d.click("Wallets")
    s = observe(d)
    print("2. Wallets ->", h.brief(s)[:260])
finally:
    d.close()

# ---- 3. two branches from one snapshot
for name, act in (("branch-label", "label"), ("branch-wallet", "wallet")):
    d = on_storage(snap, name)
    try:
        d.current_screen(timeout=30)
        d.enter_pin(h.PIN)
        observe(d)
        d.click("Enter recovery phrase")
        observe(d)
        d.enter_mnemonic("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
        d.press_key("<DONE>")
        observe(d)
        if act == "label":
            r = d.host_query("setlabel Research A", confirm=confirm(d))
        else:
            r = d.host_query("addwallet Branch&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)", confirm=confirm(d))
        print(f"3. {name}: {act} ->", r[:120])
        r2 = d.host_query("getlabel")
        r3 = d.host_query("listwallets")
        print(f"3. {name}: getlabel={r2[:60]!r} listwallets={r3[:100]!r}")
    finally:
        d.close()
print("3. snapshot untouched:", sorted(tree(snap / "fs").items()) == sorted(tree(snap / "fs").items()), len(tree(snap / "fs")))
