"""Mutations: defects put into real captures on purpose, that the pipeline must catch.

A sensitivity test needs a defect. None is put into either implementation: a mutation is made
from a capture of a real screen (a PNG and the device's own account of it), by an operation on
the pixels that stands for a class of defect seen in practice: text clipped at the end, a
figure with another digit, a warning not drawn, a control moved, of another colour or not
there, a line in another size of font, text run past the edge of the panel, a code that says
something else, a screen blank, a capture at another resolution. Where the device's account of
the screen would show the defect too, it is changed the same way.

Each mutant is compared through the pipeline like any candidate (`compare`), and the class it
gets is held against the class it must get. The control is the opposite: a difference that
must NOT be found. The keypad shuffled at random between two captures of one implementation
is left out, and a screen with such a keypad is not classed a layout difference.

The mutations are run under `port_vs_candidate`: the port's capture against its mutant, one
renderer on both sides, where the pixels decide. A few are also run under `legacy_vs_port`
with the legacy on the other side, where only what a screen says, where things are and of
what colour they are decide: they are the ones whose defect is in what is said."""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

from visual import metrics as M  # noqa: E402
from visual.capture import pixel_digest, sha256_file  # noqa: E402

BUILD = ROOT / "build" / "visual"


# ----------------------------------------------------------------- operations on pixels
def glyphs(img: np.ndarray, bbox: list[int]) -> list[tuple[int, int]]:
    """The groups of ink columns in a line of text: a character, or two that touch."""
    x0, y0, x1, y1 = bbox
    cols = M.ink_mask(img[y0:y1, x0:x1], M.background(img)).any(axis=0)
    groups, start = [], None
    for x, c in enumerate(cols):
        if c and start is None:
            start = x
        elif not c and start is not None:
            groups.append((x0 + start, x0 + x))
            start = None
    if start is not None:
        groups.append((x0 + start, x1))
    return groups


def erase(img, bbox, bg, which: str = "last") -> np.ndarray:
    """Not drawing a character of a line of text: the last (clipped), one in the middle, or
    the last quarter of the line (an address cut short)."""
    groups = glyphs(img, bbox)
    if not groups:
        return img
    a, b = {"last": groups[-1], "middle": groups[len(groups) // 2]}.get(which, (groups[max(0, len(groups) * 3 // 4)][0], groups[-1][1]))
    out = img.copy()
    out[bbox[1]:bbox[3], a:b] = bg
    return out


def shift(img, bbox, bg, dx: int, dy: int = 0) -> np.ndarray:
    """A thing drawn at another place."""
    out = img.copy()
    x0, y0, x1, y1 = bbox
    thing = img[y0:y1, x0:x1].copy()
    out[y0:y1, x0:x1] = bg
    ny0, ny1, nx0, nx1 = y0 + dy, y1 + dy, x0 + dx, x1 + dx
    h, w = img.shape[:2]
    ny0c, ny1c, nx0c, nx1c = max(0, ny0), min(h, ny1), max(0, nx0), min(w, nx1)
    out[ny0c:ny1c, nx0c:nx1c] = thing[ny0c - ny0:ny1c - ny0, nx0c - nx0:nx1c - nx0]
    return out


def recolor(img, bbox, rgb) -> np.ndarray:
    """A block filled with another colour (its label kept)."""
    out = img.copy()
    x0, y0, x1, y1 = bbox
    region = out[y0:y1, x0:x1]
    colours, counts = np.unique(region.reshape(-1, 3), axis=0, return_counts=True)
    fill = colours[np.argmax(counts)]
    same = (region == fill).all(axis=2)
    region[same] = rgb
    return out


def blank_element(img, bbox, bg) -> np.ndarray:
    out = img.copy()
    out[bbox[1]:bbox[3], bbox[0]:bbox[2]] = bg
    return out


def scale(img, bbox, factor: float) -> np.ndarray:
    """A line of text in another size of font."""
    out = img.copy()
    x0, y0, x1, y1 = bbox
    bg = M.background(img)
    thing = Image.fromarray(img[y0:y1, x0:x1])
    new = thing.resize((max(1, int(thing.width * factor)), max(1, int(thing.height * factor))), Image.LANCZOS)
    out[y0:y1, x0:x1] = bg
    arr = np.asarray(new)
    h, w = img.shape[:2]
    arr = arr[:min(arr.shape[0], h - y0), :min(arr.shape[1], w - x0)]
    out[y0:y0 + arr.shape[0], x0:x0 + arr.shape[1]] = arr
    return out


def overflow(img, bbox, to_x: int = 540) -> np.ndarray:
    """A line of text that runs past the right edge of the panel: the line drawn wider, from
    where it began to beyond the edge, which cuts it."""
    out = img.copy()
    x0, y0, x1, y1 = bbox
    out[y0:y1, x0:x1] = M.background(img)
    strip = Image.fromarray(np.ascontiguousarray(img[y0:y1, x0:x1]))
    wide = np.asarray(strip.resize((to_x - x0, y1 - y0), Image.BILINEAR))
    w = min(wide.shape[1], img.shape[1] - x0)
    out[y0:y1, x0:x0 + w] = wide[:, :w]
    return out


def swap_qr(img, payload: str) -> np.ndarray:
    """A code that says something else, where the code was."""
    import zxingcpp

    out = img.copy()
    codes = M.qr_payloads(img)
    if not codes:
        return out
    x0, y0, x1, y1 = codes[0]["bbox"]
    pad = 6
    if hasattr(zxingcpp, "create_barcode"):        # zxing-cpp 3.x: an image of a barcode, as an array
        z = zxingcpp.write_barcode_to_image(zxingcpp.create_barcode(payload, format=zxingcpp.BarcodeFormat.QRCode), scale=4)
        code = Image.fromarray(np.asarray(z)).convert("RGB")
    else:
        code = zxingcpp.write_barcode(zxingcpp.BarcodeFormat.QRCode, payload)
        code = code.convert("RGB") if hasattr(code, "convert") else Image.fromarray(np.asarray(code)).convert("RGB")
    code = code.resize((x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), Image.NEAREST)
    out[y0 - pad:y1 + pad, x0 - pad:x1 + pad] = np.asarray(code)
    return out


def degrade(img, seed: int, blur: float = 1.1, noise: float = 6.0, gain: float = 1.12) -> np.ndarray:
    """What a camera does to a screen: blurred, noisy, brighter (and, by the resampling of a
    photograph, resampled)."""
    from scipy.ndimage import gaussian_filter

    rng = np.random.default_rng(seed)
    x = gaussian_filter(img.astype(np.float64), sigma=(blur, blur, 0))
    x = x * gain + rng.normal(0, noise, x.shape)
    return np.clip(x, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------------- the mutations
def pick(elements: list[dict], kind: str, how: str) -> dict | None:
    """An element of a kind: the first, the lowest, the widest. The bar of state at the top of
    every screen (a line as wide as the panel) is not a line of text."""
    of_kind = [e for e in elements if e["kind"] == kind and not (e["kind"] == "ink" and e["h"] <= 7 and e["w"] >= 200)]
    if not of_kind:
        return None
    if how == "widest":
        return max(of_kind, key=lambda e: e["w"])
    if how == "lowest":
        return of_kind[-1]
    return of_kind[0]


def message_lines(img, snapshot: dict) -> list[dict]:
    """The lines of text below the title: the message of an alert, the words of a warning."""
    elements = M.elements(img, M.background(img))
    title = [e for e in elements if e["kind"] == "ink" and not (e["h"] <= 7 and e["w"] >= 200)]
    title = min(title, key=lambda e: e["bbox"][1]) if title else None
    bottom = min((e["bbox"][1] for e in elements if e["kind"] == "block"), default=img.shape[0])
    if title is None:
        return []
    return [e for e in elements if e["kind"] == "ink" and e["bbox"][1] > title["bbox"][3]
            and e["bbox"][3] <= bottom]


MUTATIONS: list[dict] = [
    {"id": "blank", "screen": "menu", "defect": "a screen that is not drawn", "expect": "INVALID_CAPTURE",
     "apply": lambda img, snap: (np.full_like(img, M.background(img)), snap)},
    {"id": "half-size", "screen": "menu", "defect": "a capture at another resolution", "expect": "INVALID_CAPTURE",
     "apply": lambda img, snap: (np.asarray(Image.fromarray(img).resize((img.shape[1] // 2, img.shape[0] // 2), Image.LANCZOS)), snap)},
    {"id": "shift-button", "screen": "menu", "defect": "a control at another place (12 px)", "expect": "LAYOUT_DIFFERENCE",
     "apply": "shift_block"},
    {"id": "recolor-button", "screen": "menu", "defect": "a control of another colour", "expect": "COSMETIC_DIFFERENCE",
     "apply": "recolor_block"},
    {"id": "drop-button", "screen": "menu", "defect": "a control not there", "expect": "SEMANTIC_DIFFERENCE",
     "apply": "drop_block"},
    {"id": "grow-title", "screen": "menu", "defect": "a title in another size of font (x1.3)", "expect": "LAYOUT_DIFFERENCE",
     "apply": "grow_title"},
    {"id": "overflow-line", "screen": "menu", "defect": "a line of text run past the edge of the panel", "expect": "LAYOUT_DIFFERENCE",
     "apply": "overflow_title"},
    {"id": "truncate-address", "screen": "wallet_address", "defect": "an address clipped: its last quarter not drawn",
     "expect": "SECURITY_CRITICAL_DIFFERENCE", "apply": "truncate_widest"},
    {"id": "amount-digit", "screen": "transaction", "phase": "host", "defect": "a figure of the transaction with a character not drawn",
     "expect": "SECURITY_CRITICAL_DIFFERENCE", "apply": "middle_widest"},
    {"id": "drop-warning", "screen": "alert", "defect": "a warning's text not drawn", "expect": "SECURITY_CRITICAL_DIFFERENCE",
     "apply": "drop_message", "also_legacy_vs_port": True},
    {"id": "swap-qr", "screen": "wallet_address", "defect": "a code that says something else", "expect": "SECURITY_CRITICAL_DIFFERENCE",
     "apply": "swap_qr", "also_legacy_vs_port": True},
    {"id": "pin-digit", "screen": "pin", "defect": "the title of the PIN screen not saying which entry it is",
     "expect": "SECURITY_CRITICAL_DIFFERENCE", "apply": "retitle", "also_legacy_vs_port": True,
     "title": "Confirm your PIN code"},
]


def _block(img, snap):
    bg = M.background(img)
    e = pick(M.elements(img, bg), "block", "first")
    return e, bg


def apply_mutation(mutation: dict, img: np.ndarray, snapshot: dict | None):
    name = mutation["apply"]
    bg = M.background(img)
    snap = json.loads(json.dumps(snapshot)) if snapshot else snapshot
    if name == "shift_block":
        e, _ = _block(img, snap)
        return shift(img, e["bbox"], bg, 12, 0), snap
    if name == "recolor_block":
        e, _ = _block(img, snap)
        return recolor(img, e["bbox"], (149, 30, 45)), snap
    if name == "drop_block":
        e, _ = _block(img, snap)
        if snap and snap.get("buttons"):
            snap["buttons"] = snap["buttons"][1:] if len(snap["buttons"]) > 1 else snap["buttons"]
            snap.setdefault("_mutated", True)
        return blank_element(img, e["bbox"], bg), snap
    if name == "grow_title":
        e = pick(M.elements(img, bg), "ink", "first")
        return scale(img, e["bbox"], 1.3), snap
    if name == "overflow_title":
        e = pick(M.elements(img, bg), "ink", "first")
        return overflow(img, e["bbox"]), snap
    if name == "truncate_widest":
        e = pick(M.elements(img, bg), "ink", "widest")
        return erase(img, e["bbox"], bg, "tail"), snap
    if name == "middle_widest":
        e = pick(M.elements(img, bg), "ink", "widest")
        return erase(img, e["bbox"], bg, "middle"), snap
    if name == "drop_message":
        lines = message_lines(img, snap)
        out = img
        for e in lines:
            out = blank_element(out, e["bbox"], M.background(out))
        if snap is not None:
            snap["message"] = ""
            snap["labels"] = []
        return out, snap
    if name == "swap_qr":
        return swap_qr(img, "bcrt1qmutated0000000000000000000000000000000000"), snap
    if name == "retitle":
        if snap is not None:
            snap["title"] = mutation["title"]
        return img, snap
    return mutation["apply"](img, snap)


# --------------------------------------------------------------------------- the runner
def find_screen(out: Path, executor: str, run: str, screen: str, phase: str = "stable") -> tuple[str, int] | None:
    """A story and a step where the executor shows a screen of this kind of the spec."""
    for path in sorted((out / "captures" / executor / run).glob("*/manifest.json")):
        m = json.loads(path.read_text())
        if m.get("error"):
            continue
        for st in m["steps"]:
            if phase == "host":       # a popup the host asked for is found by its own kind of screen
                if any(host_kind(st, h) == screen for h in st.get("host_screens") or []):
                    return m["story"]["id"], st["i"]
                continue
            if st.get("screen") != screen:
                continue
            if phase == "stable" and st.get("stable"):
                return m["story"]["id"], st["i"]
    return None


def host_kind(step: dict, ref: dict | None) -> str | None:
    """The template of a popup the host asked for, as the comparison sees it."""
    from visual.compare import template_of

    return template_of(step, ref)


def make_mutant(out: Path, executor: str, run: str, story: str, step: int, phase: str, k: int,
                mutation: dict, name: str) -> Path:
    """A capture of the story under `run`-`name`, with the one image mutated."""
    src = out / "captures" / executor / run / story
    dst = out / "captures" / executor / f"{name}" / story
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "steps").mkdir(parents=True)
    for f in (src / "steps").iterdir():
        (dst / "steps" / f.name).symlink_to(f.resolve())
    manifest = json.loads((src / "manifest.json").read_text())
    st = next(s for s in manifest["steps"] if s["i"] == step)
    ref = st["stable"] if phase == "stable" else st["host_screens"][k]
    path = dst / ref["png"]
    if path.is_symlink():
        path.unlink()
    img = M.load(src / ref["png"])
    snap = st.get("snapshot") if phase == "stable" else None
    img, snap = apply_mutation(mutation, img, snap)
    Image.fromarray(img).save(path)
    ref.update({"sha256_file": sha256_file(path), "pixels_sha256": pixel_digest(path)[0],
                "colors": pixel_digest(path)[1]})
    if phase == "stable":
        st["snapshot"] = snap
    manifest["run"] = name
    manifest["mutation"] = {"id": mutation["id"], "defect": mutation["defect"], "story": story, "step": step,
                            "phase": phase, "k": k, "of_run": run}
    (dst / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return dst


def optical_checks(out: Path, port: str, run: str, log=print) -> list[dict]:
    """The same under a camera: a screen and its synthetic photograph are one screen (within
    tolerance), and a defect is still found through the photograph."""
    from visual import compare as vc
    from visual.photo import photo_run
    from visual.policy import load_policy

    optical = load_policy("optical-v1")
    results = []
    cases = [("menu", None, "near", "WITHIN_TOLERANCE", "a screen and its photograph (near) are one screen"),
             ("wallet_address", None, "far", "WITHIN_TOLERANCE", "an address screen and its photograph (far)"),
             ("alert", "drop-warning", "near", "SECURITY_CRITICAL_DIFFERENCE",
              "a warning's text not drawn, seen through the photograph"),
             ("wallet_address", "truncate-address", "near", None,
              "an address clipped, seen through the photograph (measured: said, not presumed)")]
    def through_the_lens(source: str, story: str, step: int, profile: str):
        name = f"photo-{source}-{profile}-{story.replace('.', '_').replace('-', '_')}"     # one run, one case
        photo_run(out, port, source, name, profile, stories=[story], steps_of={story: {step}}, log=lambda *_: None)
        recs = vc.compare(out, f"{port}@{run}", f"{port}@{name}", [{"id": story, "title": story, "tags": []}], None,
                          optical, "optical", 1, True, log=lambda *_: None, steps_of={story: {step}})
        return next((r for r in recs if r["step"] == step), None) or (recs[0] if recs else None)

    for screen, mutant, case_profile, expect, defect in cases:
        source = run if not mutant else f"mut-{mutant}"
        found = find_screen(out, port, source, screen)
        if found is None:
            results.append({"mutation": f"photo-{case_profile}", "defect": defect, "status": "SKIP",
                            "why": f"no capture of the port shows a screen {screen}"})
            continue
        story, step = found
        profile = case_profile
        rec = through_the_lens(source, story, step, profile)
        got = rec["class"] if rec else "MISSING_SCREEN"
        note = None
        if not expect:        # said, not presumed: the same photograph of the screen without the defect
            clean = through_the_lens(run, story, step, profile)
            budget, floor = optical.get("pixel.changed_ratio_budget"), optical.get("pixel.ssim_min")

            def beyond(r):
                px = (r or {}).get("pixel") or {}
                return px.get("changed_ratio", 0) > budget or px.get("ssim", 1) < floor
            if rec is None or clean is None:
                note = "measured: no result"
            elif beyond(rec) and not beyond(clean):
                note = f"measured: caught through the photograph ({rec['pixel']['changed_ratio']:.2%} changed, SSIM {rec['pixel']['ssim']})"
            else:
                note = (f"measured: not caught through the photograph ({rec['pixel']['changed_ratio']:.2%} changed, SSIM "
                        f"{rec['pixel']['ssim']}; the same screen without the defect {clean['pixel']['changed_ratio']:.2%}, "
                        f"SSIM {clean['pixel']['ssim']}); the policy says so: not_caught")
        results.append({"mutation": f"photo-{profile}", "defect": defect, "kind": "optical", "story": story, "step": step,
                        "expect": expect or "(measured)", "got": got, "note": note,
                        "status": "SKIP" if expect is None else "PASS" if got == expect else "FAIL",
                        "pixel": (rec or {}).get("pixel"), "alignment": (rec or {}).get("alignment"),
                        "reasons": (rec or {}).get("reasons", [])[:3], "triplet": (rec or {}).get("triplet")})
    return results


def self_check(out: Path, policy=None, log=print) -> dict:
    """Run every mutation through the pipeline and hold what it got against what it must get."""
    from visual import compare as vc
    from visual.policy import load_policy

    policy = policy or load_policy()
    began = time.time()
    results = []
    executors = sorted(p.name for p in (out / "captures").iterdir() if p.is_dir())
    port = "rust_renderer" if "rust_renderer" in executors else executors[0]
    legacy = "legacy_sim" if "legacy_sim" in executors else None
    base_run = "r1"
    for mutation in MUTATIONS:
        phase = mutation.get("phase", "stable")
        found = find_screen(out, port, base_run, mutation["screen"], phase)
        if found is None:
            results.append({"mutation": mutation["id"], "defect": mutation["defect"], "status": "SKIP",
                            "why": f"no capture of the port shows a screen {mutation['screen']}"})
            continue
        story, step = found
        k = 0
        if phase == "host":
            steps = json.loads((out / "captures" / port / base_run / story / "manifest.json").read_text())["steps"]
            st = next(s for s in steps if s["i"] == step)
            k = next((n for n, h in enumerate(st.get("host_screens") or []) if host_kind(st, h) == mutation["screen"]), 0)
        sides = [("port_vs_candidate", f"{port}@{base_run}", f"{port}@mut-{mutation['id']}")]
        if legacy and mutation.get("also_legacy_vs_port"):
            sides.append(("legacy_vs_port", f"{legacy}@{base_run}", f"{port}@mut-{mutation['id']}"))
        for kind, a, b in sides:
            name = f"mut-{mutation['id']}"
            make_mutant(out, port, base_run, story, step, phase, k, mutation, name)
            recs = vc.compare(out, a, b, [{"id": story, "title": story, "tags": []}], None, policy, kind, 1, True,
                              log=lambda *_: None, steps_of={story: {step}})
            rec = next((r for r in recs if r["step"] == step and r["phase"] == phase and r.get("k", 0) == k), None)
            got = rec["class"] if rec else "MISSING_SCREEN"
            results.append({"mutation": mutation["id"], "defect": mutation["defect"], "kind": kind,
                            "story": story, "step": step, "phase": phase, "expect": mutation["expect"], "got": got,
                            "status": "PASS" if got == mutation["expect"] else "FAIL",
                            "reasons": rec["reasons"][:3] if rec else [], "triplet": rec.get("triplet") if rec else None})
    # the control: what is drawn at random must be left out, and must not be found: two
    # captures of one implementation of the PIN screen, whose keypad is in another order
    control = {"mutation": "control", "defect": "the keypad of the PIN screen in another order between two captures",
               "expect": "the same screen (WITHIN_TOLERANCE)", "kind": "legacy_vs_port"}
    found = find_screen(out, port, base_run, "pin")
    if found and (out / "captures" / port / "r2" / found[0] / "manifest.json").is_file():
        story, step = found
        if True:
            # the port's first capture against its second, the second taken as what repeats: the
            # machinery that leaves random content out is the one the legacy is held with
            recs = vc.compare(out, f"{port}@{base_run}", f"{port}@r2", [{"id": story, "title": story, "tags": []}],
                              "r2", policy, "legacy_vs_port", 1, True, log=lambda *_: None, steps_of={story: {step}})
            rec = next((r for r in recs if r["step"] == step), None)
            excluded = (rec or {}).get("pixel", {}).get("excluded_ratio", 0)
            layout = [f for f in (rec or {}).get("findings", []) if f["measure"] == "layout"]
            ok = bool(rec) and rec["class"] == "WITHIN_TOLERANCE" and excluded > 0 and not any(
                f["code"] in ("a_only", "b_only", "moved") for f in layout)
            control.update({"story": story, "step": step, "excluded_ratio": excluded, "got": (rec or {}).get("class"),
                            "layout_findings": len(layout), "reasons": (rec or {}).get("reasons", [])[:2],
                            "status": "PASS" if ok else "FAIL", "triplet": (rec or {}).get("triplet")})
            results.append(control)
    results.extend(optical_checks(out, port, base_run, log))
    failed = [r for r in results if r["status"] == "FAIL"]
    report = {"schema": "specte-visual-self-check/1", "policy": policy.id, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "port": port, "base_run": base_run, "mutations": len(MUTATIONS), "results": results,
              "passed": sum(r["status"] == "PASS" for r in results), "failed": len(failed),
              "skipped": sum(r["status"] == "SKIP" for r in results), "seconds": round(time.time() - began)}
    (out / "self-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    for r in results:
        mark = {"PASS": "ok  ", "FAIL": "FAIL", "SKIP": "skip"}[r["status"]]
        log(f"  {mark} {r['mutation']:17s} {r.get('kind', 'legacy_vs_port'):20s} {r['defect'][:62]:62s} "
            f"expected {r.get('expect')}, got {r.get('got', '-')}" + (f"  [{r['note']}]" if r.get("note") else ""))
        if r["status"] == "FAIL":
            for reason in r.get("reasons", [])[:2]:
                log(f"         {reason[:200]}")
    log(f"visual: self-check {report['passed']} passed, {report['failed']} failed, {report['skipped']} skipped "
        f"in {report['seconds']}s; {out / 'self-check.json'}")
    return report
