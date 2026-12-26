"""The class of one comparison of two images of one screen, and the reasons for it.

`classify` is a function of what was measured and of the policy: the same facts and the same
policy always give the same class. The order of the questions is the order of what matters
most: an image that cannot be compared, a screen that is not there, a screen that is not the
same state, a screen that does not repeat itself, a difference in what is security-critical, a
difference in what is said or can be done, and then where things are, of what colour they are,
whether they can be read, and only then the pixels.

What the class is not: a score. There is no adding up of measures and no threshold on a sum.
Each question is answered yes or no by one measure against one number of the policy."""

from __future__ import annotations

from collections import Counter

from visual.policy import Policy, accepted_for

DIFFERENCE_CLASSES = ("COSMETIC_DIFFERENCE", "LAYOUT_DIFFERENCE", "SEMANTIC_DIFFERENCE",
                      "FUNCTIONAL_DIFFERENCE", "SECURITY_CRITICAL_DIFFERENCE")
PRIORITIES = {"SECURITY_CRITICAL_DIFFERENCE": 0, "FUNCTIONAL_DIFFERENCE": 1, "UNMATCHED_STATE": 1,
              "MISSING_SCREEN": 1, "INVALID_CAPTURE": 1, "NONDETERMINISTIC_CAPTURE": 1,
              "SEMANTIC_DIFFERENCE": 2, "LAYOUT_DIFFERENCE": 2, "NEEDS_REVIEW": 2,
              "COSMETIC_DIFFERENCE": 3, "ACCEPTED_DIVERGENCE": 4, "WITHIN_TOLERANCE": 5,
              "EXACT_MATCH": 6}
LAYOUT_REASONS = ("a_only", "b_only", "moved", "resized", "font_size")


def describe(d: dict) -> str:
    """A difference of what is said, as a person reads it."""
    field = d.get("field")
    if field == "texts":
        parts = []
        if d.get("missing_on_b"):
            parts.append(f"shown on a and not on b: {d['missing_on_b']}")
        if d.get("extra_on_b"):
            parts.append(f"shown on b and not on a: {d['extra_on_b']}")
        return "; ".join(parts)
    if field == "buttons":
        parts = []
        if d.get("missing_on_b"):
            parts.append(f"controls on a and not on b: {d['missing_on_b']}")
        if d.get("extra_on_b"):
            parts.append(f"controls on b and not on a: {d['extra_on_b']}")
        return "; ".join(parts)
    if field == "button_order":
        return f"the controls in another order: {d['a']} on a, {d['b']} on b"
    return f"{field}: {d.get('a')!r} on a, {d.get('b')!r} on b"


def _layout_reasons(layout: dict) -> tuple[list[str], list[str]]:
    counts = Counter(p["status"] for p in layout.get("items", []))
    reasons, codes = [], []
    for status in LAYOUT_REASONS:
        if counts.get(status):
            reasons.append(f"{status}: {counts[status]}")
            codes.append(status)
    return reasons, codes


def classify(facts: dict, policy: Policy, kind: str, accepted: list[dict] | None = None) -> dict:
    """The class of the comparison in `facts` (see compare.py for what is measured), the
    reasons for it as a person reads them, and the reason codes a cluster is made of."""
    reasons: list[str] = []
    codes: list[str] = []
    template = facts.get("template")
    story = facts.get("story", "")

    def result(cls: str) -> dict:
        entry = None
        if cls in DIFFERENCE_CLASSES and accepted:
            entry = accepted_for(accepted, cls, codes, kind, template, story)
        if entry:
            reasons.append(f"accepted: {entry['id']} ({entry['reference']})")
        return {"class": "ACCEPTED_DIVERGENCE" if entry else cls, "reasons": reasons, "codes": codes,
                "accepted": ({"id": entry["id"], "reference": entry["reference"], "decided_by": entry["decided_by"],
                              "date": entry["date"]} if entry else None),
                "was": cls if entry else None}

    # 1. Can the images be compared at all?
    problems = {side: p for side, p in (facts.get("capture_problems") or {}).items() if p}
    if problems:
        for side, p in problems.items():
            reasons.append(f"{side}: " + "; ".join(p))
        codes.append("capture")
        return result("INVALID_CAPTURE")

    # 2. Did the step happen on both sides?
    errors = facts.get("action_error") or {}
    if errors.get("a") or errors.get("b"):
        for side in ("a", "b"):
            if errors.get(side):
                reasons.append(f"{side}: the step failed: {errors[side]}")
        codes.append("action_failed")
        return result("FUNCTIONAL_DIFFERENCE")
    if facts.get("missing"):
        reasons.append(f"no image on side {facts['missing']}")
        codes.append("missing")
        return result("MISSING_SCREEN")

    # 3. Is it the same screen?
    ta, tb = facts.get("template_a"), facts.get("template_b")
    if ta and tb and ta != tb:
        reasons.append(f"not the same screen: {ta} on a, {tb} on b")
        codes.append("template")
        return result("UNMATCHED_STATE")

    # 4. Does the screen repeat itself?
    repeat = facts.get("repeat") or {}
    if kind == "same_implementation":
        if facts["pixel"]["max_channel_diff"] <= policy.get("pixel.max_channel_diff_exact", 0) and not facts.get("semantic"):
            reasons.append("two captures of one implementation, the same to the pixel")
            return result("EXACT_MATCH")
        moved = [s for s in ("a", "b") if repeat.get(f"{s}_content_differs")]
        reasons.append("two captures of one implementation that differ: "
                       + ("the content moved between runs" if moved else "pixels moved between runs")
                       + f" (a changed {repeat.get('a_changed', 0):.2%}, b {repeat.get('b_changed', 0):.2%})")
        codes.append("does_not_repeat")
        return result("NONDETERMINISTIC_CAPTURE")
    probe = repeat.get("probe_changed") or {}
    most = max((probe.get(s) or 0) for s in ("a", "b"))
    if most > 0:
        what = ", ".join(f"{s}: {probe[s]} px" for s in ("a", "b") if probe.get(s))
        if most > float(policy.get("repeatability.self_moving_max_px", 0) or 0):
            reasons.append(f"the screen moves by itself between two captures a moment apart ({what}): "
                           "an animation, a clock, a fountain of codes")
            codes.append("self_moving")
            return result("NONDETERMINISTIC_CAPTURE")
        reasons.append(f"a small part of the screen moves by itself ({what}): a caret; it is within the "
                       "budget of changed pixels, and the rest of the screen is judged")
        codes.append("self_moving_small")
    if facts.get("field_diff_raw") and not facts.get("field_diff"):
        reasons.append("a security-critical figure is drawn at random on this screen ("
                       + "; ".join(f"{f['field']}" for f in facts["field_diff_raw"])
                       + "): that it differs says nothing, and that it is right cannot be seen here")
        codes.append("random_security_content")
        return result("NONDETERMINISTIC_CAPTURE")

    pixel, layout, color = facts["pixel"], facts.get("layout") or {}, facts.get("color") or {}
    legibility = facts.get("legibility") or {}
    pixel_within = (pixel["changed_ratio"] <= policy.get("pixel.changed_ratio_budget")
                    and pixel["ssim"] >= policy.get("pixel.ssim_min"))

    # 5. Is a security-critical thing different?
    security = policy.security_template(template)
    field_diff = facts.get("field_diff") or []
    qr = facts.get("qr") or {}
    # where the pixels decide, a security-critical screen has no budget: the render is one thing
    # every time, what is drawn at random is left out first, and a pixel changed is a difference
    security_budget = policy.get("pixel.security_changed_ratio_budget", policy.get("pixel.changed_ratio_budget"))
    if security and policy.decides("pixel", kind) and (not pixel_within or pixel["changed_ratio"] > security_budget):
        reasons.append(f"pixels differ on {template}, a screen where a difference is security-critical: "
                        f"{pixel['changed_ratio']:.3%} changed (budget {security_budget:.0%}), SSIM {pixel['ssim']:.3f}")
        codes.append("pixels")
        return result("SECURITY_CRITICAL_DIFFERENCE")
    if field_diff:
        for f in field_diff:
            reasons.append(f"{f['field']} differs: {f['a']} on a, {f['b']} on b")
        codes.extend(f"field:{f['field']}" for f in field_diff)
        return result("SECURITY_CRITICAL_DIFFERENCE")
    if qr and not qr.get("same", True):
        reasons.append(f"the code on the screen does not say the same: {qr.get('a')} on a, {qr.get('b')} on b")
        codes.append("qr")
        return result("SECURITY_CRITICAL_DIFFERENCE")
    for side in ("a", "b"):
        wrong = (facts.get("qr_disagrees") or {}).get(side) or []
        if wrong:
            reasons.append(f"{side}: the address written on the screen is not the address of its code: {wrong}")
            codes.append("qr_disagrees")
    if "qr_disagrees" in codes:
        return result("SECURITY_CRITICAL_DIFFERENCE")
    critical = facts.get("critical") or []
    if security and critical:
        for d in critical:
            reasons.append(describe(d))
        codes.extend(d["field"] for d in critical)
        reasons.append(f"on {template}, a screen where a difference is security-critical")
        return result("SECURITY_CRITICAL_DIFFERENCE")
    # a line of text not there, not where it was, not as wide: security-critical where the fonts
    # are not free to differ (a candidate of the port against the port, two captures of one
    # implementation, a photograph); between the legacy and the port a line is another line
    # of another size of font, and that is said under the layout
    def _line(it: dict) -> tuple[str, list, bool]:
        side, box = ("a", it["a"]) if it.get("a") else ("b", it["b"])
        x0, y0, x1, y1 = box["bbox"]
        return side, box["bbox"], (y1 - y0 <= 7 and x1 - x0 >= 200)      # the bar of state is not a line

    text_changed = [it for it in layout.get("items", []) if it["status"] in ("a_only", "b_only", "moved", "resized")
                    and (it.get("a") or it.get("b") or {}).get("kind") == "ink" and not _line(it)[2]]
    if security and kind != "legacy_vs_port" and text_changed and policy.decides("layout", kind):
        said = [f"a line of text {it['status']} {_line(it)[1]} on {_line(it)[0]}" for it in text_changed[:3]]
        reasons.append(f"on {template}, a screen where a difference is security-critical: " + "; ".join(said))
        codes.append("security_layout")
        return result("SECURITY_CRITICAL_DIFFERENCE")

    # 5b. Does an element of the legacy draw a text that no element of the port draws, or does
    # the port draw a control at two places? The model said the same; the elements do not
    # (tree.py). Said of the legacy's side and of the port's doubles only: the legacy's trace
    # tells what its simulator registered, not all that it draws (2026-12-26: the captions of
    # two switches, drawn and not told), so what the port draws and the legacy did not tell is
    # reported for a look, and decides nothing.
    tree = facts.get("tree") or {}
    unsaid = [u for u in tree.get("unsaid") or [] if u["side"] == "a"]
    if unsaid:
        for u in unsaid:
            reasons.append(f"{u['side']}: a {u['type']} ({u['role'] or 'no role of the spec'}) draws a text the device "
                           f"does not say of its screen: {u['text'][:70]!r} at {u['box']}")
            codes.append(f"text_only_on_{u['side']}")          # the finding's own code: what decides a class is a cluster's priority
        fields = sorted({u["field"] for u in unsaid if u.get("field")})
        if security or fields:
            reasons.append((f"on {template}, a screen where a difference is security-critical") if security
                           else "a security-critical figure: " + ", ".join(fields))
            return result("SECURITY_CRITICAL_DIFFERENCE")
        return result("SEMANTIC_DIFFERENCE")
    twice = [dict(t, side="b") for t in tree.get("twice_b") or []]
    if twice:
        for t in twice:
            reasons.append(f"{t['side']}: {t['type']} {t['text']!r} drawn at {t['boxes'][0]} and again at {t['boxes'][1]}: "
                           "one of the two hides something")
            codes.append("drawn_twice")
        return result("FUNCTIONAL_DIFFERENCE")

    # 6. Did one side fail the story's own expectation of this screen?
    expect = facts.get("expect_errors") or {}
    if bool(expect.get("a")) != bool(expect.get("b")):
        side = "a" if expect.get("a") else "b"
        reasons.append(f"{side} does not show what the story expects: " + "; ".join(expect[side])[:300])
        codes.append("expectation")
        return result("SEMANTIC_DIFFERENCE")

    # 7. Is something else said, or can something else be done?
    if facts.get("semantic"):
        for d in facts["semantic"]:
            reasons.append(describe(d))
        codes.extend(d["field"] for d in facts["semantic"])
        if security:
            reasons.append(f"on {template}, a screen where a difference is security-critical")
            codes.append("security_template")
        return result("SEMANTIC_DIFFERENCE")

    # 8. The pixels, each measure against the policy.
    layout_reasons, layout_codes = _layout_reasons(layout)
    exact = pixel["max_channel_diff"] <= policy.get("pixel.max_channel_diff_exact", 0) and not pixel.get("excluded_ratio")
    if policy.decides("layout", kind) and layout_codes:
        reasons.extend(layout_reasons)
        codes.extend(layout_codes)
        return result("LAYOUT_DIFFERENCE")
    if policy.decides("color", kind) and color.get("over"):
        reasons.append("colours without a counterpart on the other side: "
                       + ", ".join(f"{c['rgb']} on {c.get('side', 'a')} ({c['fraction']:.1%} of the panel, dE {c['de']})"
                                   for c in color["over"]))
        codes.append("color")
        return result("COSMETIC_DIFFERENCE")
    if policy.decides("legibility", kind):
        floor = policy.get("legibility.contrast_min")
        low = [s for s in ("a", "b") if (legibility.get(s) or {}).get("text_contrast") is not None
               and legibility[s]["text_contrast"] < floor]
        if len(low) == 1 or (len(low) == 2 and abs(legibility["a"]["text_contrast"] - legibility["b"]["text_contrast"])
                             > policy.get("legibility.contrast_tolerance", 0.15) * max(legibility["a"]["text_contrast"],
                                                                     legibility["b"]["text_contrast"])):
            reasons.append("text that does not stand out from its background on "
                           + ", ".join(f"{s} ({legibility[s]['text_contrast']}:1, at least {floor}:1)" for s in low))
            codes.append("legibility")
            return result("LAYOUT_DIFFERENCE")
        if len(low) == 2:
            reasons.append(f"text at {legibility['a']['text_contrast']}:1 on both, below {floor}:1: the same in both")
            codes.append("legibility_both")
    if policy.decides("pixel", kind) and not pixel_within and pixel["changed_ratio"] > 0:
        reasons.append(f"pixels differ beyond the budget: {pixel['changed_ratio']:.2%} changed "
                       f"(budget {policy.get('pixel.changed_ratio_budget'):.0%}), SSIM {pixel['ssim']:.3f} "
                       f"(at least {policy.get('pixel.ssim_min')})")
        codes.append("pixels")
        return result("NEEDS_REVIEW")
    if exact:
        reasons.append("the same to the pixel")
        return result("EXACT_MATCH")
    reasons.append("the same where things are, what they say and of what colour they are")
    if facts.get("left_out"):
        reasons.append(f"; drawn at random and left out: {', '.join(facts['left_out'])[:160]}")
    if pixel["max_channel_diff"]:
        reasons.append(f"; {pixel['changed_ratio']:.2%} of the pixels differ in the drawing, SSIM {pixel['ssim']:.3f}")
    return result("WITHIN_TOLERANCE")


def findings(facts: dict, policy: Policy, kind: str) -> list[dict]:
    """Everything that was found different on this screen, by measure, whatever the class came
    to: a screen has one class (the most that matters) and may have findings of several
    measures, and a cluster is made of findings, not of classes."""
    out = []
    crit = facts.get("critical") or []
    semantic = facts.get("semantic") or []
    def texts_of(d: dict) -> dict:
        return {k: d[k] for k in ("missing_on_b", "extra_on_b", "a", "b") if d.get(k)} if d["field"] in ("texts", "buttons", "button_order", "snapshot", "screen") else {}

    for d in crit:
        out.append({"measure": "security", "code": d["field"], "detail": describe(d), **texts_of(d)})
    for d in semantic:
        if d not in crit:
            out.append({"measure": "semantic", "code": d["field"], "detail": describe(d), **texts_of(d)})
    for f in facts.get("field_diff") or []:
        out.append({"measure": "security", "code": f"field:{f['field']}",
                    "detail": f"{f['field']} differs: {f['a']} on a, {f['b']} on b"})
    for side in ("a", "b"):
        for address in (facts.get("qr_disagrees") or {}).get(side) or []:
            out.append({"measure": "security", "code": "qr_disagrees",
                        "detail": f"{side}: the address written on the screen is not the address of its code"})
    for d in facts.get("wording") or []:
        out.append({"measure": "semantic", "code": "wording", "decides": False,
                    "detail": f"the same words, said another way: {d['a']} on a, {d['b']} on b"})
    for u in facts.get("unreported") or []:
        out.append({"measure": "capture", "code": "unreported",
                    "detail": f"{u['side']} says of its screen a {u['field']} that the other does not say of its own "
                              f"({u['values']}): seen in the pixels and the code only"})
    qr = facts.get("qr") or {}
    if qr and not qr.get("same", True):
        out.append({"measure": "security", "code": "qr", "detail": "the code on the screen does not say the same"})
    for u in (facts.get("tree") or {}).get("unsaid") or []:
        who = "which no element of the port draws" if u["side"] == "a" else "which the legacy did not tell of its own (a look, not a finding)"
        out.append({"measure": "tree", "code": f"text_only_on_{u['side']}", "role": u.get("role"), "text": u["text"][:80],
                    "decides": u["side"] == "a",
                    "detail": f"{u['side']}: a {u['type']} ({u['role'] or 'no role of the spec'}) draws {u['text'][:60]!r}, {who}"})
    for side in ("a", "b"):
        for t in (facts.get("tree") or {}).get(f"twice_{side}") or []:
            out.append({"measure": "tree", "code": "drawn_twice", "decides": side == "b",
                        "detail": f"{side}: {t['type']} {t['text']!r} drawn at two places"})
    if "security_layout" in (facts.get("codes") or []):
        out.append({"measure": "security", "code": "security_layout",
                    "detail": "a line of text changed on a screen where a difference is security-critical"})
    if policy.security_template(facts.get("template")) and semantic and not crit and not facts.get("field_diff"):
        out.append({"measure": "security", "code": "security_template",
                    "detail": f"on {facts.get('template')}, a screen where a difference is security-critical: "
                              + "; ".join(describe(d) for d in semantic)[:200], **texts_of(semantic[0])})
    for item in (facts.get("layout") or {}).get("items", []):
        detail = item["status"]
        if item["status"] in ("moved", "font_size", "resized") and "a" in item and "b" in item:
            detail += f": {item['a']['bbox']} on a, {item['b']['bbox']} on b"
        elif item["status"] == "a_only":
            detail += f": {item['a']['bbox']} on a"
        elif item["status"] == "b_only":
            detail += f": {item['b']['bbox']} on b"
        out.append({"measure": "layout", "code": item["status"], "detail": detail})
    for c in (facts.get("color") or {}).get("over", []):
        other = "b" if c.get("side", "a") == "a" else "a"
        out.append({"measure": "color", "code": "color", "rgb": c["rgb"], "de": c["de"], "side": c.get("side", "a"),
                    "detail": f"{c['rgb']} on {c.get('side', 'a')} ({c['fraction']:.1%} of the panel) has no counterpart "
                              f"on {other} nearer than dE {c['de']}"})
    floor = policy.get("legibility.contrast_min")
    leg = facts.get("legibility") or {}
    low = [x for x in ("a", "b") if (leg.get(x) or {}).get("text_contrast") is not None and leg[x]["text_contrast"] < floor]
    if len(low) == 1:
        out.append({"measure": "legibility", "code": "legibility", "side": low[0],
                    "detail": f"text at {leg[low[0]]['text_contrast']}:1 on {low[0]} (at least {floor}:1)"})
    elif len(low) == 2:
        out.append({"measure": "legibility", "code": "legibility_both",
                    "detail": f"text at {leg['a']['text_contrast']}:1 on both, below {floor}:1"})
    pixel = facts.get("pixel") or {}
    if pixel.get("changed_ratio"):
        out.append({"measure": "pixels", "code": "changed", "changed_ratio": round(pixel["changed_ratio"], 5),
                    "ssim": pixel.get("ssim"), "decides": policy.decides("pixel", kind),
                    "detail": f"{pixel['changed_ratio']:.2%} of the pixels differ, SSIM {pixel.get('ssim')}"})
    if facts.get("left_out"):
        out.append({"measure": "capture", "code": "random_content", "detail": "drawn at random and left out: "
                    + ", ".join(facts["left_out"])[:200]})
    return out
