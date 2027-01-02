"""The stories of the spec as the visual tools read them, and the representative few.

The story catalogue is `spec/stories/*.json` (generated for the recorded ones, never edited by
hand): the visual tools keep no list of workflows of their own. Every capture, comparison and
page of the atlas names a story by its id and a step by its index among the steps that act.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORIES = ROOT / "spec" / "stories"

# The first pass of the atlas: about ten stories that touch what a user does with a wallet, one
# or two per kind of screen. Categories are those of the mission of 2026-12-26.
REPRESENTATIVES: dict[str, str] = {
    "onboarding.pin_mismatch": "boot-and-pin",
    "onboarding.recover_wrong_pin": "boot-and-pin",
    "onboarding.new_key": "wallet-creation",
    "onboarding.recover": "mnemonic-restoration",
    "host.addwallet": "wallet-registration",
    "host.addwallet_foreign": "wallet-registration",
    "wallets.browse_default": "wallet-overview",
    "divergence.wallet_address_after_info": "address-verification",
    "host.sign_cancel": "transaction-review",
    "host.sign_confirm": "signing-and-cancellation",
    "host.backup": "backup-and-recovery",
    "crawl.003": "backup-and-recovery",
    "settings.navigate": "settings-and-network",
    "settings.network_label": "settings-and-network",
    "home.menus_exact": "wallet-overview",
}


EXTRA = ROOT / "build" / "visual" / "stories"       # candidates of a session: a repro, an exploration; not of the spec yet


def all_stories() -> list[dict]:
    """Every story of every file, each with the file it is in and the digest of its fixture;
    and what a session left under build/visual/stories (candidates, `file` says `extra`)."""
    out = []
    files = [(p, p.name) for p in sorted(STORIES.glob("*.json"))]
    files += [(p, f"extra:{p.name}") for p in sorted(EXTRA.glob("*.json"))] if EXTRA.is_dir() else []
    for path, name in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        for story in data.get("stories", []):
            fixture = {k: story[k] for k in ("id", "setup", "steps") if k in story}
            out.append({**story, "file": name,
                        "fixture_sha256": hashlib.sha256(
                            json.dumps(fixture, sort_keys=True, ensure_ascii=False).encode()).hexdigest()})
    return out


def by_id() -> dict[str, dict]:
    return {s["id"]: s for s in all_stories()}


def select(ids: list[str] | None, files: list[str] | None, every: bool, representatives: bool) -> list[dict]:
    stories = all_stories()
    chosen: list[dict] = []
    if every:
        chosen += stories
    if representatives:
        chosen += [s for s in stories if s["id"] in REPRESENTATIVES]
    for name in files or []:
        chosen += [s for s in stories if s["file"] == name]
    for sid in ids or []:
        hit = [s for s in stories if s["id"] == sid]
        if not hit:
            raise SystemExit(f"visual: no story {sid!r} in {STORIES}")
        chosen += hit
    seen: set[str] = set()
    unique = []
    for s in chosen:
        if s["id"] not in seen:
            seen.add(s["id"])
            unique.append(s)
    if not unique:
        raise SystemExit("visual: no story selected (give ids, --file, --all or --representatives)")
    return unique
