"""Two implementations of one story, screen by screen: what was measured and what class it is.

A side is an executor and a run of it (`legacy_sim@r1`). For every step of a story that both
sides reached, the image of the one is paired with the image of the other: the screen at rest
(`stable`), the screens a request of the host opened (`host`), the first screen after an action
when it is not the one at rest (`transition`). Each pair is measured (metrics.py), asked what
the screens say (semantics.py) and classified (classify.py) under a policy (policy.py). A
record is written for every pair, and one image to look at: the two screens and, under them,
what was found different.

What moves between two captures of one implementation is left out first. The run named by
`repeat` (the second capture of each side) says, per screen, whether the screen repeats
itself: when it does not, the screen is NONDETERMINISTIC_CAPTURE and nothing on it is judged;
when only pixels move (a keypad shuffled, a word drawn at random), they are painted over with
the background on both sides before anything is measured, and how much was painted over is in
the record."""

from __future__ import annotations

import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

from visual import metrics as M  # noqa: E402
from visual.cache import FactsCache, thresholds  # noqa: E402
from visual.classify import PRIORITIES, classify, findings as findings_of  # noqa: E402
from visual.policy import Policy, load_accepted, load_policy  # noqa: E402
from visual.tree import diff as tree_diff, shows_ink, unsaid  # noqa: E402
from visual.semantics import (button_texts, critical, field_diff, field_unreported, moved_between,  # noqa: E402
                              qr_disagrees, semantic_diff)

RESULT_SCHEMA = "specte-visual-result/1"
BUILD = ROOT / "build" / "visual"


def parse_side(side: str) -> tuple[str, str]:
    executor, _, run = side.partition("@")
    return executor, run or "r1"


def manifest_path(out: Path, side: str, story: str) -> Path:
    executor, run = parse_side(side)
    return out / "captures" / executor / run / story / "manifest.json"


def load_manifest(out: Path, side: str, story: str) -> dict | None:
    path = manifest_path(out, side, story)
    if not path.is_file():
        return None
    return json.loads(path.read_text())


def image_ref(manifest: dict | None, step: dict | None, phase: str, k: int = 0) -> Path | None:
    if not manifest or not step:
        return None
    if phase == "stable":
        ref = step.get("stable")
    elif phase == "transition":
        ref = step.get("transition")
    else:
        screens = step.get("host_screens") or []
        ref = screens[k] if k < len(screens) else None
    return (Path(manifest["_dir"]) / ref["png"]) if ref else None


def image_summary(ref: dict | None) -> dict | None:
    if not ref:
        return None
    return {key: ref.get(key) for key in ("png", "sha256_file", "pixels_sha256", "colors", "frame_sha256", "screen")}


def slim(snapshot: dict | None) -> dict | None:
    """The snapshot as the atlas shows it: the texts and the buttons' texts, not their values."""
    if not snapshot:
        return snapshot
    out = {k: snapshot.get(k) for k in ("template", "screen", "title", "note", "message", "labels", "popup")}
    out["buttons"] = [{"text": b.get("text"), **({"g": b["g"]} if b.get("g") else {})} for b in snapshot.get("buttons") or []]
    return out


def phases(sa: dict | None, sb: dict | None) -> list[tuple[str, int]]:
    out = [("stable", 0)]
    n = max(len((sa or {}).get("host_screens") or []), len((sb or {}).get("host_screens") or []))
    out.extend(("host", k) for k in range(n))
    if (sa or {}).get("transition") and (sb or {}).get("transition"):
        out.append(("transition", 0))      # what one side kept and the other did not is no screen missing
    return out


# A popup the host asked for is a screen of its own kind; the capture of before 2026-12-26 kept
# only what the device calls that kind of screen, not its template
POPUP_TEMPLATES = {"TransactionScreen": "transaction", "Prompt": "prompt", "ConfirmWalletScreen": "wallet_confirm"}


def template_of(step: dict | None, ref: dict | None = None) -> str | None:
    """The template of the screen at rest, or of the image `ref` names when it is a popup the host
    asked for: its own template where the capture kept it, else the kind of screen the device
    calls it. A popup is judged as the screen it is: a transaction to sign is a screen where a
    difference is security-critical, whatever the screen underneath it is."""
    if ref is not None and ref.get("template"):
        return ref["template"]
    if ref is not None and ref.get("screen"):
        kind = POPUP_TEMPLATES.get(str(ref["screen"]).split(" ", 1)[0])
        if kind:
            return kind
    if not step:
        return None
    if step.get("screen"):
        return step["screen"]
    expect = step.get("expect") or {}
    return expect.get("screen")


class Comparer:
    """Everything a worker needs, set once."""

    def __init__(self, out: Path, a: str, b: str, repeat: str | None, policy: Policy, kind: str,
                 triplets: bool, steps_of: dict | None = None, cache: bool = True):
        self.out, self.a, self.b, self.repeat, self.policy, self.kind, self.triplets_on = \
            out, a, b, repeat, policy, kind, triplets
        self.steps_of = steps_of
        self.accepted = load_accepted()
        self.cache = FactsCache(out / "cache" / "facts")     # written always: a run that read nothing refreshes what it holds
        self.cache.reads = cache                               # `--no-cache`: nothing is read, everything is computed again
        (out / "triplets").mkdir(parents=True, exist_ok=True)

    def facts_key(self, sa, sb, phase, k, ref_a, ref_b, rsa, rsb, ra, rb, ma, mb, aborted) -> str:
        """What the facts of the screen are computed from: the content of the four images, what the
        devices said of the screens, the kinds of comparison, the policy's thresholds."""
        def side(step, ref, run):
            if step is None:
                return None
            snap = step.get("snapshot")
            if phase != "stable" and (ref or {}).get("snapshot") is not None:
                snap = ref["snapshot"]
            return {"png": (ref or {}).get("sha256_file"), "pixels": (ref or {}).get("pixels_sha256"),
                    "snapshot": snap, "screen": step.get("screen"), "expect_ok": step.get("expect_ok"),
                    "expect_errors": step.get("expect_errors"), "transition": step.get("transition") is not None,
                    "probe_changed": (ref or {}).get("probe_changed")}

        def again(step, run):
            if step is None or run is None:
                return None
            ref = _ref(step, phase, k) or {}
            return {"png": ref.get("sha256_file"), "snapshot": step.get("snapshot")}

        return self.cache.key(self.kind, self.a, self.b, thresholds(self.policy.doc), phase, k,
                              side(sa, ref_a, ma), side(sb, ref_b, mb), again(rsa, ra), again(rsb, rb),
                              [ma.get("panel"), mb.get("panel")], aborted)

    def _manifest(self, side: str, story: str) -> dict | None:
        m = load_manifest(self.out, side, story)
        if m is not None:
            m["_dir"] = str(manifest_path(self.out, side, story).parent)
        return m

    def story(self, meta: dict) -> list[dict]:
        sid = meta["id"]
        ma, mb = self._manifest(self.a, sid), self._manifest(self.b, sid)
        if ma is None or mb is None:
            return []
        steps_a = {s["i"]: s for s in ma["steps"]}
        steps_b = {s["i"]: s for s in mb["steps"]}
        ea_, eb_ = parse_side(self.a)[0], parse_side(self.b)[0]
        ra = self._manifest(f"{ea_}@{self.repeat}", sid) if self.repeat else None
        rb = self._manifest(f"{eb_}@{self.repeat}", sid) if self.repeat else None
        rep_a = {s["i"]: s for s in (ra or {}).get("steps", [])}
        rep_b = {s["i"]: s for s in (rb or {}).get("steps", [])}
        records = []
        for i in sorted(set(steps_a) | set(steps_b)):
            if self.steps_of and sid in self.steps_of and i not in self.steps_of[sid]:
                continue
            sa, sb = steps_a.get(i), steps_b.get(i)
            aborted = {"a": ma.get("error") if sa is None else None, "b": mb.get("error") if sb is None else None}
            for phase, k in phases(sa, sb):
                rec = self.one(meta, i, sa, sb, phase, k, ma, mb, rep_a.get(i), rep_b.get(i), ra, rb, aborted)
                if rec is not None:
                    records.append(rec)
        return records

    def one(self, meta, i, sa, sb, phase, k, ma, mb, rsa, rsb, ra, rb, aborted) -> dict | None:
        ref_a, ref_b = _ref(sa, phase, k), _ref(sb, phase, k)
        if ref_a is None and ref_b is None:
            return None
        pa, pb = image_ref(ma, sa, phase, k), image_ref(mb, sb, phase, k)
        template_a, template_b = template_of(sa, ref_a), template_of(sb, ref_b)
        facts = {"story": meta["id"], "template": template_a or template_b,
                 "template_a": template_a if sa else None, "template_b": template_b if sb else None,
                 "capture_problems": {}, "missing": "a" if pa is None else "b" if pb is None else None,
                 "action_error": {"a": (sa or {}).get("error"), "b": (sb or {}).get("error")},
                 "repeat": {"available": False}}
        img_a = img_b = None
        noise = None
        if pa is not None:
            img_a = M.load(pa)
            facts["capture_problems"]["a"] = M.capture_problems(img_a, tuple(ma.get("panel") or M.PANEL))
        if pb is not None:
            img_b = M.load(pb)
            facts["capture_problems"]["b"] = M.capture_problems(img_b, tuple(mb.get("panel") or M.PANEL))
        if facts["missing"] and not any(facts["action_error"].values()):
            side = facts["missing"]
            if aborted.get(side):
                facts["aborted"] = f"the story stopped on {side} earlier: {aborted[side]}"
        if img_a is None or img_b is None or facts["capture_problems"]["a"] or facts["capture_problems"]["b"]:
            facts["pixel"] = {"changed_ratio": 0.0, "changed": 0, "ssim": 1.0, "max_channel_diff": 0, "excluded_ratio": 0.0}
            verdict = classify(facts, self.policy, self.kind, self.accepted)
            return self.record(meta, i, sa, sb, phase, k, ref_a, ref_b, facts, verdict, None)
        key = self.facts_key(sa, sb, phase, k, ref_a, ref_b, rsa, rsb, ra, rb, ma, mb, aborted)
        kept = self.cache.get(key)
        if kept is not None and (not self.triplets_on or (kept["_triplet"] and (self.out / kept["_triplet"]).is_file())):
            self.cache.hits += 1
            facts = {k_: v for k_, v in kept.items() if not k_.startswith("_")}
            if facts.get("repeat"):
                facts["repeat"]["runs"] = [ra.get("run") if ra else None, rb.get("run") if rb else None]
            facts["tree"] = self.tree_fact(sa, sb, phase, k, facts, (lambda: M.load(pa)) if pa else None)
            verdict = classify(facts, self.policy, self.kind, self.accepted)
            rec = self.record(meta, i, sa, sb, phase, k, ref_a, ref_b, facts, verdict,
                              self.triplet_file(meta, i, phase, k, kept["_triplet"]) if self.triplets_on else None)
            rec["_cache"] = key
            return rec
        self.cache.misses += 1
        pol = self.policy
        # what moves between two captures of one implementation
        ignore: set[str] = set()
        random = {"a": [], "b": []}
        order_matters = True
        if ra is not None and rb is not None and self.kind != "same_implementation":
            masks, moved, shuffle = [], {"a": 0.0, "b": 0.0}, {"a": False, "b": False}
            for side, img, rstep, step, run in (("a", img_a, rsa, sa, ra), ("b", img_b, rsb, sb, rb)):
                rpath = image_ref(run, rstep, phase, k)
                if rpath is None:
                    continue
                other = M.load(rpath)
                if other.shape != img.shape:
                    continue
                mask = M.changed_mask(img, other, pol.get("repeatability.changed_channel_threshold", 1))
                masks.append(mask)
                moved[side] = M.mask_fraction(mask)
                if phase == "stable" and rstep is not None:
                    random[side] = sorted(moved_between(step.get("snapshot"), rstep.get("snapshot")))
                    shuffle[side] = button_texts(step.get("snapshot")) != button_texts(rstep.get("snapshot"))
            noise = M.union_mask(masks, pol.get("repeatability.dilate_px", 3)) if masks else None
            ignore = set(random["a"]) | set(random["b"])
            order_matters = not (shuffle["a"] or shuffle["b"])
            facts["repeat"] = {"available": bool(masks), "a_changed": moved["a"], "b_changed": moved["b"],
                               "random_texts_a": random["a"], "random_texts_b": random["b"],
                               "runs": [ra.get("run"), rb.get("run")]}
            self_moving = [(ref or {}).get("probe_changed") or 0 for ref in (ref_a, ref_b)]
            facts["repeat"]["probe_changed"] = {"a": self_moving[0], "b": self_moving[1]}
        elif self.kind == "same_implementation" and phase == "stable":
            # here the two runs are the two sides: what differs between them is what does not repeat
            mask = M.changed_mask(img_a, img_b, pol.get("repeatability.changed_channel_threshold", 1))
            moved_content = sorted(moved_between(sa.get("snapshot"), sb.get("snapshot")))
            ignore = set(moved_content)                     # what the two runs draw at random is nobody's difference here either
            order_matters = button_texts(sa.get("snapshot")) == button_texts(sb.get("snapshot"))
            frac = M.mask_fraction(mask)
            facts["repeat"] = {"available": True, "a_changed": frac, "b_changed": frac,
                               "a_content_differs": bool(moved_content), "b_content_differs": bool(moved_content),
                               "random_texts_a": moved_content, "random_texts_b": moved_content,
                               "runs": [ma.get("run"), mb.get("run")]}
        if noise is not None and noise.any():
            img_a = img_a.copy()
            img_b = img_b.copy()
            img_a[noise] = M.background(img_a)
            img_b[noise] = M.background(img_b)
        decoded = None
        if self.kind == "optical":        # what rectifying left: found and undone, and said
            dx, dy = M.shift_between(img_a, img_b)
            img_b = M.shifted(img_b, dy, dx)
            facts["alignment"] = {"dx": dx, "dy": dy}
            # what the codes say is read here, before their pixels are left out
            decoded = (M.qr_payloads(img_a), M.qr_payloads(img_b))
            # both as through the lens (the render has sharp edges the photograph cannot have),
            # and the codes left out: their pixels are not what is judged
            blur = float(pol.get("capture.match_blur_px", 0) or 0)
            img_a, img_b = M.soften(img_a, blur), M.soften(img_b, blur)
            codes = [m for m in (M.qr_mask(img_a), M.qr_mask(img_b)) if m is not None]
            if codes:
                mask = M.union_mask(codes, 2)
                img_a, img_b = img_a.copy(), img_b.copy()
                img_a[mask] = M.background(img_a)
                img_b[mask] = M.background(img_b)
                if noise is None:
                    noise = np.zeros(mask.shape, dtype=bool)
                noise = noise | mask
            img_a, img_b = M.flatten(img_a), M.flatten(img_b)
            facts["optical"] = {"match_blur_px": blur, "codes_left_out": len(codes)}
        # the measures
        thr = pol.get("pixel.perceptual_threshold")
        changed, count, drawn = M.perceptual_diff(img_a, img_b, thr, pol.get("pixel.include_anti_aliasing", True))
        aa = (drawn[..., 0] == 255) & (drawn[..., 1] == 255)
        score, _ = M.ssim(img_a, img_b)
        pixels = img_a.shape[0] * img_a.shape[1]
        facts["pixel"] = {"changed_ratio": count / pixels, "changed": int(count), "ssim": round(score, 4),
                          "max_channel_diff": M.max_channel_diff(img_a, img_b),
                          "excluded_ratio": round(M.mask_fraction(noise), 4)}
        bg_a, bg_b = M.background(img_a), M.background(img_b)
        ink, gap = pol.get("layout.ink_distance", M.INK_DISTANCE), pol.get("layout.word_gap", 24)
        ea, eb = (M.elements(img_a, bg_a, distance=ink, word_gap=gap), M.elements(img_b, bg_b, distance=ink, word_gap=gap))
        matched = M.match_elements(ea, eb, pol.get("layout.position_px"), pol.get("layout.dimension"),
                                   pol.get("layout.font_size"), judge_text_width=self.kind != "legacy_vs_port")
        from collections import Counter
        counts = dict(Counter(p["status"] for p in matched["pairs"]))
        facts["layout"] = {"a": len(ea), "b": len(eb), "counts": counts,
                          "items": _items(matched["pairs"], ea, eb)}
        # both ways round: a colour of one side with the nearest of the other, so that a colour
        # that is new on b is seen too (a button of another colour where the others are as before)
        pal_a, pal_b = M.palette(img_a, 0.0, 200), M.palette(img_b, 0.0, 200)
        compared = [{**c, "side": "a"} for c in M.palette_compare(pal_a, pal_b)] + \
                   [{**c, "side": "b"} for c in M.palette_compare(pal_b, pal_a)]
        significant = pol.get("color.palette_min_fraction")
        facts["color"] = {"max_de": round(max((c["de"] for c in compared if c["fraction"] >= significant), default=0.0), 2),
                          "over": [c for c in compared if c["de"] > pol.get("color.delta_e_2000")
                                   and (c["fraction"] >= significant or c["pixels"] >= 1500)]}
        min_h = pol.get("legibility.line_height_min_px", 9)
        facts["legibility"] = {"a": M.legibility(img_a, bg_a, ea, min_h), "b": M.legibility(img_b, bg_b, eb, min_h)}
        snap_a, snap_b = sa.get("snapshot"), sb.get("snapshot")
        if phase != "stable":
            # a popup the host asked for: asked of what the device said of it where the capture kept
            # it (since 2026-12-26); of what the device calls it only, before
            snap_a, snap_b = (ref_a or {}).get("snapshot"), (ref_b or {}).get("snapshot")
        fields = pol.get("security_critical_fields")
        if snap_a is not None and snap_b is not None:
            diff = semantic_diff(snap_a, snap_b, ignore, order_matters)
            facts["wording"] = [d for d in diff if d["field"] == "wording"]
            facts["semantic"] = [d for d in diff if d["field"] != "wording"]
            facts["field_diff"] = field_diff(snap_a, snap_b, ignore, fields)
            facts["field_diff_raw"] = field_diff(snap_a, snap_b, ignore, fields)
            facts["critical"] = critical(snap_a, snap_b, ignore, order_matters,
                                          any_text=pol.security_text(template_a or template_b))
            if phase == "stable":
                facts["expect_errors"] = {"a": sa.get("expect_errors") or [], "b": sb.get("expect_errors") or []}
        else:
            summary_a, summary_b = (ref_a or {}).get("screen"), (ref_b or {}).get("screen")
            facts["semantic"] = [] if summary_a == summary_b else [{"field": "screen", "a": summary_a, "b": summary_b}]
        facts["left_out"] = sorted(ignore)
        qa, qb = decoded if decoded is not None else (M.qr_payloads(img_a), M.qr_payloads(img_b))
        same_qr = [q["text"] for q in qa] == [q["text"] for q in qb]
        facts["qr"] = {"a": [q["text"][:160] for q in qa], "b": [q["text"][:160] for q in qb], "same": same_qr}
        if snap_a is not None and snap_b is not None:
            facts["qr_disagrees"] = {"a": qr_disagrees(snap_a, qa), "b": qr_disagrees(snap_b, qb)}
            facts["unreported"] = field_unreported(snap_a, snap_b)
        if phase == "stable" and ((sa.get("transition") is None) != (sb.get("transition") is None)):
            facts["transition_only"] = "a" if sa.get("transition") is not None else "b"
        facts["tree"] = self.tree_fact(sa, sb, phase, k, facts, (lambda: M.load(pa)) if pa else None)
        verdict = classify(facts, self.policy, self.kind, self.accepted)
        triplet = None
        if self.triplets_on:
            marks = facts["layout"]["items"]
            rel = self.triplet_rel(meta, i, phase, k)
            path = self.out / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            labels = (f"{parse_side(self.a)[0]} {parse_side(self.a)[1]}", f"{parse_side(self.b)[0]} {parse_side(self.b)[1]}")
            M.triplet(img_a, img_b, changed if verdict["class"] not in ("EXACT_MATCH",) else None,
                      aa if changed.any() else None, excluded=noise, marks=marks, labels=labels).save(path)
            triplet = str(rel)
        facts.pop("codes", None)
        self.cache.put(key, {**facts, "_triplet": triplet})
        rec = self.record(meta, i, sa, sb, phase, k, ref_a, ref_b, facts, verdict, triplet)
        rec["_cache"] = key
        rec["_computed"] = True
        return rec

    def triplet_rel(self, meta, i: int, phase: str, k: int) -> Path:
        name = f"{phase}{i:03d}" + (f"_{k}" if phase == "host" else "")
        if not (self.kind == "legacy_vs_port" and self.repeat):
            # another comparison than the one of the two implementations is another image: it does
            # not take the place of the one the comparison of the run names
            name += f"__{self.kind}__{self.a.replace('@', '_')}-{self.b.replace('@', '_')}"
        return Path("triplets") / meta["id"] / f"{name}.png"

    def triplet_file(self, meta, i: int, phase: str, k: int, kept: str) -> str:
        """The image of the facts as they were measured: under the name of this screen (the same
        screen at two steps has one image; each step names its own copy of it)."""
        rel = self.triplet_rel(meta, i, phase, k)
        if kept != str(rel):
            path = self.out / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.out / kept, path)
        return str(rel)

    def tree_fact(self, sa, sb, phase: str, k: int, facts: dict, load_a=None) -> dict | None:
        """The elements of the screen on both sides matched (tree.py), with the texts drawn that
        no element draws on the other side. Computed from the captures' words, never cached
        with the measures: it costs nothing, and the code that says it changes apart. The
        legacy's image is looked at (`load_a`) to see whether a text its elements hold is on
        the screen: the image as captured, not the one measured, where what moves between two
        captures is painted over."""
        ra, rb = _ref(sa, phase, k) or {}, _ref(sb, phase, k) or {}
        fact = tree_diff(ra.get("tree"), rb.get("tree"), facts.get("template"))
        if fact is None:
            return None
        # said of a screen at rest only: of a transition the elements are those of a frame between two
        # screens, and of a popup the port's are read once the popup is gone
        if phase != "stable":
            fact.update({"unsaid": [], "twice_a": [], "twice_b": []})
            return fact
        # said of the legacy's elements only what its screen shows: instantiated is not drawn
        if any(n.get("text") is not None for n in fact["only_a"]):
            img = load_a() if load_a else None
            kept = [n for n in fact["only_a"] if n.get("text") is None or shows_ink(img, n["box"])]
            fact["not_shown_a"] = len(fact["only_a"]) - len(kept)
            fact["only_a"] = kept
        fact["unsaid"] = unsaid(fact, facts.get("semantic"))
        return fact

    def record(self, meta, i, sa, sb, phase, k, ref_a, ref_b, facts, verdict, triplet) -> dict:
        step = sa or sb or {}
        facts["codes"] = verdict.get("codes", [])
        rec = {"schema": RESULT_SCHEMA, "kind": self.kind, "policy": self.policy.id,
               "story": meta["id"], "title": meta.get("title", ""), "tags": meta.get("tags", []),
               "step": i, "action": step.get("action"), "arg": str(step.get("arg") or "")[:80], "phase": phase, "k": k,
               "template": facts.get("template"),
               "a": {"side": self.a, "image": image_summary(ref_a),
                     "snapshot": slim(sa.get("snapshot")) if (sa and phase == "stable")
                     else (slim(ref_a["snapshot"]) if ref_a and ref_a.get("snapshot") else None)},
               "b": {"side": self.b, "image": image_summary(ref_b),
                     "snapshot": slim(sb.get("snapshot")) if (sb and phase == "stable")
                     else (slim(ref_b["snapshot"]) if ref_b and ref_b.get("snapshot") else None)},
               "expect_ok": {"a": (sa or {}).get("expect_ok"), "b": (sb or {}).get("expect_ok")},
               "repeat": facts.get("repeat"),
               "semantic": facts.get("semantic"), "field_diff": facts.get("field_diff"), "qr": facts.get("qr"),
               "left_out": facts.get("left_out", []), "unreported": facts.get("unreported"),
               "alignment": facts.get("alignment"),
               "qr_disagrees": facts.get("qr_disagrees"),
               "pixel": facts.get("pixel"), "color": facts.get("color"), "legibility": facts.get("legibility"),
               "tree": facts.get("tree")}
        layout = facts.get("layout")
        rec["layout"] = ({"a": layout["a"], "b": layout["b"], "counts": layout["counts"],
                          "items": layout["items"]} if layout else None)
        if phase == "stable" and step.get("action") == "host":
            rec["host_response"] = {"a": ((sa or {}).get("response") or "")[:400], "b": ((sb or {}).get("response") or "")[:400],
                                    "same": (sa or {}).get("response") == (sb or {}).get("response")}
        if facts.get("aborted"):
            verdict["reasons"].insert(0, facts["aborted"])
        if facts.get("transition_only"):
            rec["transition_only"] = (f"only side {facts['transition_only']} kept an image of the frame between two screens "
                                      "(not compared)")
        rec.update(verdict)
        rec["findings"] = findings_of(facts, self.policy, self.kind) if facts.get("template") else []
        rec["priority"] = PRIORITIES[verdict["class"]]
        rec["triplet"] = triplet
        return rec


def _ref(step: dict | None, phase: str, k: int) -> dict | None:
    """The capture's own account of one image (its path, its digests, what the device said of the screen)."""
    if not step:
        return None
    if phase == "stable":
        return step.get("stable")
    if phase == "transition":
        return step.get("transition")
    screens = step.get("host_screens") or []
    return screens[k] if k < len(screens) else None


def _items(pairs: list[dict], ea: list[dict], eb: list[dict]) -> list[dict]:
    """The elements that are not the same thing drawn twice, with their boxes: what the atlas
    marks and a cluster is made of."""
    out = []
    for p in pairs:
        if p["status"] == "same":
            continue
        item = {"status": p["status"]}
        for side, elements in (("a", ea), ("b", eb)):
            if p[side] is not None:
                e = elements[p[side]]
                item[side] = {"bbox": e["bbox"], "kind": e["kind"], "h": e["h"]}
        item.update({key: p[key] for key in ("dx", "dy", "dh_rel") if p.get(key) is not None})
        out.append(item)
    return out


_C: Comparer | None = None


def _init(out, a, b, repeat, policy_doc, policy_path, kind, triplets, steps_of, cache):
    global _C
    from visual.policy import Policy
    _C = Comparer(Path(out), a, b, repeat, Policy(policy_doc, Path(policy_path)), kind, triplets, steps_of, cache)


def _job(meta: dict) -> list[dict]:
    try:
        return _C.story(meta)
    except Exception as e:  # a worker's failure is reported, not lost
        import traceback
        return [{"schema": RESULT_SCHEMA, "kind": _C.kind, "story": meta["id"], "title": meta.get("title", ""),
                 "step": -1, "phase": "error", "class": "INVALID_CAPTURE", "reasons": [f"{type(e).__name__}: {e}", traceback.format_exc()[-800:]],
                 "codes": ["worker_error"], "priority": 1, "accepted": None, "triplet": None}]


def compare(out: Path, a: str, b: str, stories: list[dict], repeat: str | None = "r2", policy: Policy | None = None,
            kind: str = "legacy_vs_port", workers: int = 6, triplets: bool = True, log=print,
            steps_of: dict | None = None, name_suffix: str = "", cache: bool = True) -> list[dict]:
    policy = policy or load_policy()
    out.mkdir(parents=True, exist_ok=True)
    todo = []
    for meta in stories:
        if manifest_path(out, a, meta["id"]).is_file() and manifest_path(out, b, meta["id"]).is_file():
            todo.append(meta)
        else:
            log(f"visual: {meta['id']}: no captures on both sides, not compared")
    began = time.time()
    records: list[dict] = []
    workers = max(1, min(workers, len(todo) or 1))
    with ProcessPoolExecutor(max_workers=workers, initializer=_init,
                             initargs=(str(out), a, b, repeat, policy.doc, str(policy.path), kind, triplets,
                                       steps_of, cache)) as pool:
        for recs in pool.map(_job, todo, chunksize=4):
            records.extend(recs)
    records.sort(key=lambda r: (r["story"], r["step"], r["phase"], r.get("k", 0)))
    keys = [key for key in (r.pop("_cache", None) for r in records) if key]
    cached = len(keys) - sum(1 for r in records if r.pop("_computed", False))     # what was read, not what is in the cache after
    seconds = round(time.time() - began, 1)
    name = f"results-{kind}-{a.replace('@', '_')}-{b.replace('@', '_')}{name_suffix}.jsonl"
    path = out / name
    with path.open("w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    run = {"schema": "specte-visual-run/1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "seconds": seconds, "screens": len(records), "stories": len(todo), "workers": workers, "kind": kind,
           "a": a, "b": b, "repeat": repeat, "policy": policy.id, "triplets": triplets, "cache": cache,
           "cached": cached, "computed": len(records) - cached, "partial": bool(name_suffix)}
    (out / "runs").mkdir(exist_ok=True)
    (out / "runs" / f"{path.name[:-6]}.json").write_text(json.dumps(run, indent=1) + "\n")
    (out / "runs" / f"{path.name[:-6]}.keys").write_text("".join(k + "\n" for k in keys))
    log(f"visual: compared {len(records)} screens of {len(todo)} stories in {seconds:.0f}s with {workers} workers; {path}")
    return records


def latest_results(out: Path = BUILD) -> Path | None:
    files = sorted(out.glob("results-*.jsonl"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def load_results(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
