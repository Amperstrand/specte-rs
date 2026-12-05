#!/usr/bin/env python3
"""Render wireframes from the spec: one SVG per screen state (480x800), an HTML
gallery and a Mermaid state diagram of the navigation.

  python3 tools/render_wireframes.py [--out wireframes]

The wireframes are generated from spec/screens.json (layout templates),
spec/theme.json (colors, fonts, metrics) and spec/flows/*.json (the concrete
states with their titles, notes and buttons). They are mockups of what the
Rust UI has to draw, not pixel copies of the legacy renderer: geometry comes
from the legacy code constants and was checked against live widget snapshots
of the simulator.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from specter_harness.spec import SYMBOL_ALIASES, load_spec, menu_items, template  # noqa: E402

W, H = 480, 800


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def sym(text: str) -> str:
    """Replace LVGL symbols by readable glyphs for the mockups."""
    return (text.replace("\uf053", "\u25c0").replace("\uf054", "\u25b6").replace("\uf00c", "\u2713")
            .replace("\uf00d", "\u2715").replace("\uf077", "\u21c7").replace("\uf078", "\u21c9")
            .replace("\uf071", "\u26a0").replace("\uf040", "\u270e").replace("\uf014", "\u2672")
            .replace("\uf013", "\u2699").replace("\uf0c7", "\u2b07").replace("\uf067", "\u2795")
            .replace("\uf021", "\u21bb").replace("\uf240", "\u2588").replace("\uf244", "\u2591"))


def strip_symbols(text: str) -> str:
    return re.sub(r"[\uf000-\uf0ff]", "", text).strip()


def font_for(theme: dict, style: str | None) -> tuple[str, int, str]:
    styles = theme["styles"]
    st = styles.get(style or "body", styles["body"])
    f = theme["fonts"][st["font"]]
    family = "Roboto Mono, monospace" if "mono" in st["font"] else "Roboto, Arial, sans-serif"
    return family, f["px"], st.get("color", theme["colors"]["text"])


def wrap(text: str, px: int, width: int, family: str = "Roboto") -> list[str]:
    """Approximate LVGL's line breaking for Roboto / Roboto Mono at `px`."""
    if text is None:
        return []
    per_char = px * (0.46 if "Mono" in family else 0.52)
    max_chars = max(4, int(width / per_char))
    lines = []
    for para in str(text).split("\n"):
        para = sym(para)
        words = para.split(" ")
        cur = ""
        for w_ in words:
            if len(cur) + len(w_) + 1 <= max_chars or not cur:
                cur = (cur + " " + w_).strip()
            else:
                lines.append(cur)
                cur = w_
        lines.append(cur)
    return lines


class Svg:
    def __init__(self, theme: dict):
        self.theme = theme
        self.parts: list[str] = []
        self.parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
        bg = theme["colors"]["background"]
        self.parts.append(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
        self.parts.append('<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                          '<line x1="0" y1="0" x2="0" y2="6" stroke="#ffffff22" stroke-width="2"/></pattern></defs>')

    def text(self, x, y, s, px=22, color="#FFFFFF", anchor="middle", family="Roboto, Arial, sans-serif", bold=False, opacity=1.0):
        s = sym(str(s if s is not None else ""))
        weight = "600" if bold else "400"
        self.parts.append(f'<text x="{x:.0f}" y="{y:.0f}" font-family="{family}" font-size="{px}" fill="{color}" '
                          f'text-anchor="{anchor}" font-weight="{weight}" opacity="{opacity}">{esc(s)}</text>')

    def block(self, x, y, w, text, px=22, color="#FFFFFF", anchor="middle", family="Roboto, Arial, sans-serif", lh=None,
              max_lines=None, bold=False):
        lh = lh or int(px * 1.3)
        lines = wrap(text, px, w, family)
        if max_lines:
            lines = lines[:max_lines]
        for i, line in enumerate(lines):
            tx = x + w / 2 if anchor == "middle" else x
            self.text(tx, y + lh * (i + 1) - (lh - px) // 2, line, px, color, anchor, family, bold=bold)
        return y + lh * len(lines)

    def button(self, x, y, w, h, label, color=None, disabled=False, radius=10):
        c = color or self.theme["colors"]["button"]
        if disabled:
            c = "#2a3646"
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{c}" opacity="{0.45 if disabled else 1}"/>')
        fam, px, col = font_for(self.theme, "body")
        label = sym(label if label is not None else "")
        lines = wrap(label, px, w - 10)
        lh = int(px * 1.3)
        y0 = y + h / 2 - (lh * len(lines)) / 2 + lh - (lh - px) // 2
        for i, line in enumerate(lines):
            self.text(x + w / 2, y0 + lh * i, line, px, self.theme["colors"]["text_button"])

    def switch(self, x, y, w=60, h=30, on=False):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h // 2}" fill="{"#00CAF1" if on else "#506072"}"/>')
        kx = x + w - h + 2 if on else x + 2
        self.parts.append(f'<circle cx="{kx + h / 2 - 2}" cy="{y + h / 2}" r="{h / 2 - 3}" fill="#eeeeee"/>')

    def qr(self, x, y, size, text):
        """A deterministic QR-like pattern standing in for the real code."""
        n = 25
        cell = size / n
        seed = hashlib.sha256(str(text or "qr").encode()).digest()
        self.parts.append(f'<rect x="{x - 6}" y="{y - 6}" width="{size + 12}" height="{size + 12}" fill="#ffffff"/>')
        for r in range(n):
            for c in range(n):
                finder = (r < 7 and c < 7) or (r < 7 and c >= n - 7) or (r >= n - 7 and c < 7)
                if finder:
                    on = (r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)
                          or (r in (0, 6) or c in (n - 1, n - 7) or (2 <= r <= 4 and n - 5 <= c <= n - 3))
                          or (c in (0, 6) or r in (n - 1, n - 7) or (2 <= c <= 4 and n - 5 <= r <= n - 3)))
                else:
                    on = seed[(r * n + c) % len(seed)] & 1
                if on:
                    self.parts.append(f'<rect x="{x + c * cell:.1f}" y="{y + r * cell:.1f}" width="{cell + 0.3:.1f}" height="{cell + 0.3:.1f}" fill="#000"/>')

    def keypad(self, x, y, w, h, keys, cols=3, px=28, dim_rows=()):
        """btnm: equal cells over `cols` columns; a list of lists gives explicit rows."""
        if keys and isinstance(keys[0], list):
            rows = keys
        else:
            keys = [k for k in keys if k != ""]
            rows = [keys[i:i + cols] for i in range(0, len(keys), cols)]
        ch = h / len(rows)
        for ri, row in enumerate(rows):
            cw = w / len(row)
            for ci, k in enumerate(row):
                label = sym(k)
                inactive = ri in dim_rows and ci in dim_rows[ri]
                self.text(x + cw * (ci + 0.5), y + ch * (ri + 0.5) + px * 0.35, label, px,
                          self.theme["colors"]["text"] if not inactive else "#55606e")
                self.parts.append(f'<line x1="{x}" y1="{y + ch * (ri + 1):.0f}" x2="{x + w}" y2="{y + ch * (ri + 1):.0f}" stroke="#ffffff18"/>')

    def table(self, x, y, words, cols=(40, 180, 40, 180), row_h=26, highlight=None):
        w = sum(cols)
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{row_h * 12}" fill="none" stroke="#ffffff22"/>')
        for i in range(24):
            r, c = i % 12, i % 24 // 12
            cx = x + (0 if c == 0 else cols[0] + cols[1])
            self.text(cx + cols[0] / 2, y + r * row_h + 18, str(i + 1), 22, "#ffffff66")
            word = words[i] if i < len(words) else ""
            self.text(cx + cols[0] + cols[1] / 2, y + r * row_h + 18, word, 22,
                      "#FF9A00" if highlight == i else "#ffffff", family="Roboto, Arial, sans-serif")

    def finish(self) -> str:
        self.parts.append("</svg>")
        return "\n".join(self.parts)


def render_state(state_id: str, st: dict, spec: dict, variables: dict) -> str:
    theme = spec["theme"]
    colors = theme["colors"]
    lay = theme["layout"]
    tpl = st.get("screen")
    svg = Svg(theme)
    menu = spec["menus"]["menus"].get(st.get("menu")) if st.get("menu") else None
    title = template(st.get("title") or (menu or {}).get("title") or "", variables)
    note = template(st.get("note") if st.get("note") is not None else (menu or {}).get("note") or "", variables)
    net_color = theme["network_colors"].get(variables.get("network", "main"), "#FF9A00")
    if tpl not in ("pin", "exit_dialog", None):
        svg.parts.append(f'<rect x="0" y="0" width="480" height="5" fill="{net_color}" opacity="0.8"/>')
    if tpl in ("pin", "exit_dialog"):
        pass
    # battery
    svg.text(445, 24, "\u2588", 18, "#00D100")

    if tpl == "menu":
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        y = 56
        if note:
            y = svg.block(20, y, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace") + 4
        y = max(y, 60)
        for it in menu_items(menu, variables):
            if "section" in it:
                svg.text(20 + 8, y + 28, template(it["section"], variables).upper(), 16, colors["section_header"], anchor="start",
                         family="Roboto Mono, monospace")
                y += lay["section_title_pitch"]
            else:
                enabled = True
                if it.get("enabled_when"):
                    enabled = "true" in it["enabled_when"].lower() or "card_inserted" not in it["enabled_when"]
                svg.button(20, y, 440, 70, template(it["label"], variables), it.get("color"), disabled=not enabled)
                y += lay["button_row_pitch"]
        if menu.get("back") is not None:
            svg.button(20, 700, 440, 70, "\uf053 Back")
        else:
            svg.text(240, 735, "(no back button: the home menus loop)", 16, "#55606e")
    elif tpl in ("alert", "prompt", "qr_alert", "progress", "host_settings", "mnemonic_prompt", "wallet_info", "wallet_confirm", "transaction"):
        if "{{inputs summary}}" in title:  # concrete example for the mockup
            title = 'Inputs:\n0.01000000 tBTC\nfrom "Default"'
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True, max_lines=3)
        y = 20 + 31 * len(wrap(title, 28, 440)) + 5
        if note:
            y = svg.block(20, y, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace") + 4
        if tpl == "qr_alert":
            svg.qr(65, max(y + 20, 80), 350, st.get("message", title))
            y = max(y + 20, 80) + 370
        if tpl == "progress":
            svg.parts.append('<circle cx="240" cy="250" r="100" fill="none" stroke="#313E50" stroke-width="12"/>')
            svg.parts.append('<path d="M 240 150 A 100 100 100 0 1 326 200" fill="none" stroke="#506072" stroke-width="12" stroke-linecap="round"/>')
            y = 400
        msg = template(st.get("message", ""), variables)
        if tpl == "host_settings":
            for c in st.get("controls", []):
                svg.block(20, y, 440, template(c["label"], variables), 22, colors["text"])
                y = svg.block(20, y, 440, template(c.get("hint", ""), variables), 16, colors["text_secondary"],
                              family="Roboto Mono, monospace") + 10
                svg.switch(190, y)
                svg.text(240, y + 20, "OFF", 16, "#eeeeee")
                svg.text(300, y + 20, "ON", 16, "#eeeeee")
                y += 60
            if st.get("extra_button"):
                svg.button(20, min(y + 20, 600), 440, 70, st["extra_button"])
        elif tpl == "wallet_confirm" or tpl == "wallet_info":
            svg.block(20, y + 40, 440, "Policy: " + template(st.get("policy", "Native Segwit, 1 of 1 multisig"), variables), 22, colors["text"])
            svg.block(20, y + 100, 440, "#7ED321 My key (A): #\ntpubDC5FSnBiZDMm...\n\n#F5A623 External key (B):\ntpub79Nm...AX", 22, colors["text"])
        elif tpl == "transaction":
            svg.text(45, y + 35, "Show detailed information", 22, colors["text"], anchor="start")
            svg.switch(355, y + 15, on=True)
            svg.block(20, y + 70, 440, "0.00200000 tBTC to\n\nbcrt1q xy2 kvd...\n\nFee: 2000 satoshi (1.00%)", 28, colors["text"], family="Roboto Mono, monospace")
        elif tpl == "progress":
            svg.block(20, y, 440, msg, 22, colors["text"])
            svg.text(240, 555, "37%", 28, colors["text"])
        else:
            y = svg.block(20, y + 10, 440, msg, 22, colors["text"])
        if st.get("warning"):
            svg.text(240, 650, "\u26a0 " + template(st["warning"], variables), 22, colors["warning"])
        buttons = [b for b in (st.get("buttons") or ["Cancel", "Confirm"])]
        if len(buttons) == 2:
            svg.button(20, 700, 210, 70, buttons[0])
            svg.button(250, 700, 210, 70, buttons[1])
        elif buttons:
            svg.button(20, 700, 440, 70, buttons[0])
        if tpl == "qr_alert" and "Toggle transcribe" in buttons:
            svg.button(20, 610, 440, 70, "Toggle transcribe")
    elif tpl == "input":
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        y = 20 + 31 * len(wrap(title, 28, 440)) + 5
        if note:
            svg.block(20, y, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.parts.append('<rect x="20" y="170" width="440" height="34" fill="none" stroke="#ffffff33"/>')
        svg.text(240, 195, template(st.get("suggestion", "suggestion text"), variables) or "|", 28, colors["text"])
        keys = [["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
                ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
                ["#@", "a", "s", "d", "f", "g", "h", "j", "k", "l"],
                ["\uf077", "z", "x", "c", "v", "b", "n", "m", "\uf053"],
                ["\uf053 Back", "[    space    ]", "\uf00c Done"]]
        svg.keypad(0, 480, 480, 320, keys, px=22)
    elif tpl in ("numeric_input", "derivation_input"):
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        if note:
            svg.block(20, 56, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace")
        prefix = "m/" if tpl == "derivation_input" else ""
        svg.text(40, 195, prefix, 28, colors["text"])
        svg.parts.append(f'<rect x="{60 if prefix else 20}" y="170" width="{400 if prefix else 440}" height="34" fill="none" stroke="#ffffff33"/>')
        svg.text(240, 195, "0", 28, colors["text"])
        keys = (["1", "2", "3", "\uf053", "4", "5", "6", "h", "7", "8", "9", "/", "Back", "0", "\uf00d", "\uf00c"]
                if tpl == "derivation_input" else ["1", "2", "3", "4", "5", "6", "7", "8", "9", "\uf053", "0", "\uf00c"])
        svg.keypad(0, 400, 480, 400, keys, cols=4 if tpl == "derivation_input" else 3, px=28)
    elif tpl == "pin":
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        sub = template(st.get("subtitle", "using #FF9A00 internal storage #"), variables).replace("#FF9A00 ", "").replace(" #", "")
        svg.text(240, 80, sub, 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.parts.append('<rect x="20" y="109" width="440" height="31" fill="none" stroke="#ffffff22"/>')
        svg.text(240, 133, "\u2022 \u2022 \u2022 \u2022", 28, colors["text"])
        svg.text(240, 160, "injury mask", 22, colors["text"])
        if note:
            svg.block(20, 141, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.keypad(0, 220, 480, 480, ["3", "7", "1", "9", "0", "5", "2", "8", "6", "\uf00d", "4", " "], cols=3, px=28)
        if st.get("with_cancel"):
            svg.button(20, 700, 210, 70, "\uf053 Cancel")
            svg.button(250, 700, 210, 70, "Next \uf054")
        else:
            svg.button(20, 700, 440, 70, "Next \uf054")
    elif tpl in ("mnemonic", "mnemonic_new", "mnemonic_recover", "mnemonic_export", "bip85_mnemonic"):
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        words = ["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse", "access", "accident"]
        top = 101 if tpl == "mnemonic_new" else 61 if tpl == "mnemonic_recover" else 81
        if note and tpl != "mnemonic_recover":
            svg.block(20, 56, 440, note, 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.table(20, top, words, highlight=0 if tpl == "mnemonic_new" else None)
        if tpl == "mnemonic_new":
            svg.text(120, 470, "Use 24 words", 22, colors["text"], anchor="start")
            svg.switch(300, 450)
            svg.button(20, 700, 210, 70, "\uf053 Back")
            svg.button(250, 700, 210, 70, "\uf00c Done")
            svg.block(20, 620, 440, "Hint: click on any word above to edit it.", 16, colors["text_secondary"], family="Roboto Mono, monospace")
        if tpl == "mnemonic_recover":
            svg.parts.append('<rect x="0" y="490" width="480" height="50" fill="#313E50"/>')
            for i, cand in enumerate(["abandon", "ability", "able", "about"]):
                svg.text(60 + i * 120, 521, cand, 22, colors["text"])
            svg.keypad(0, 540, 480, 260, [["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"],
                                          ["A", "S", "D", "F", "G", "H", "J", "K", "L"],
                                          ["Z", "X", "C", "V", "B", "N", "M", "\uf053"],
                                          ["\uf053 Back", "Next word", "\uf00c Done"]], px=22)
        if tpl == "mnemonic_export":
            svg.button(20, 401, 440, 70, "Show as QR code")
            svg.button(20, 481, 440, 70, "Save to SD card (plaintext)")
            svg.button(20, 700, 440, 70, "OK")
        if tpl == "bip85_mnemonic":
            svg.button(20, 403, 440, 70, "Use now (load to device)")
            svg.button(20, 483, 210, 70, "Show QR code")
            svg.button(250, 483, 210, 70, "Save to SD card")
            svg.button(20, 700, 440, 70, "OK")
        if tpl == "mnemonic":
            svg.button(20, 700, 440, 70, "OK")
    elif tpl == "wallet_address":
        wa_title = re.sub(r"#[0-9A-Fa-f]{6} ", "", template(st.get("title", ""), variables))
        svg.text(240, 45, wa_title, 28, colors["text"])
        svg.text(240, 72, "Native Segwit, 1 of 1 multisig", 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.text(240, 97, template(st.get("note", "Receiving address #0"), variables), 16, colors["text_secondary"], family="Roboto Mono, monospace")
        svg.qr(65, 113, 350, "bitcoin:bcrt1q...")
        svg.button(0, 253, 70, 70, "\uf053", disabled=True)
        svg.button(410, 253, 70, 70, "\uf054")
        svg.block(20, 478, 440, "bcrt1q xy2kv dp8p9 nxl3y\nyh6c7 49d7x uss0p r6gaq", 22, colors["text"], family="Roboto Mono, monospace")
        svg.button(20, 610, 440, 70, "\uf013 Settings")
        svg.button(20, 700, 440, 70, "Close")
    elif tpl == "xpub":
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        svg.qr(80, 80, 320, "xpub")
        svg.block(20, 420, 440, "[73c5da0a/84h/1h/0h]tpubDC5F...\nBiZDMmhiuCmWAYsLwgLYrrT9r...", 16, colors["text"], family="Roboto Mono, monospace")
        svg.text(40, 520, "Show derivation path", 22, colors["text"], anchor="start")
        svg.switch(370, 497, on=True)
        svg.text(40, 580, "Use SLIP-132", 22, colors["text"], anchor="start")
        svg.switch(370, 557, on=True)
        svg.button(20, 610, 210, 70, "\uf0c7 Save to SD")
        svg.button(250, 610, 210, 70, "\uf067 Create wallet")
        svg.button(20, 700, 440, 70, "Close")
    elif tpl == "qr_with_sd":
        svg.block(20, 20, 440, title, 28, colors["text"], bold=True)
        svg.qr(65, 80, 350, st.get("title"))
        svg.block(20, 450, 440, template(st.get("message", st.get("title", "")), variables), 22, colors["text"])
        svg.button(20, 610, 440, 70, "Save to SD card")
        svg.button(20, 700, 440, 70, "Close")
    elif tpl == "exit_dialog":
        svg.parts.append('<rect width="480" height="800" fill="#000" opacity="0.5"/>')
        svg.parts.append('<rect x="40" y="300" width="400" height="200" rx="8" fill="#192432" stroke="#506072"/>')
        svg.block(60, 320, 360, st.get("text", "\nAre you sure you want to exit?"), 22, colors["text"])
        svg.button(50, 430, 180, 60, "No, stay here")
        svg.button(250, 430, 180, 60, "Yes, leave")
    else:
        svg.text(240, 400, f"state {state_id} (template {tpl})", 22, colors["text"])
    # caption strip (not part of the device screen): state id + legacy source
    svg.parts.insert(1, f'<rect x="0" y="800" width="480" height="28" fill="#0b121a"/>')
    svg.text(8, 819, state_id, 13, "#8B9AA5", anchor="start", family="Roboto Mono, monospace")
    svg.text(472, 819, (st.get("source") or "")[-60:], 11, "#55606e", anchor="end", family="Roboto Mono, monospace")
    svg.parts[0] = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H + 28}" viewBox="0 0 {W} {H + 28}">'
    return svg.finish()


def mermaid(spec: dict) -> str:
    lines = ["# Navigation of specter-diy as extracted from the legacy code (tools/render_wireframes.py)",
             "stateDiagram-v2", "    direction LR", '    [*] --> boot']
    grouped: dict[str, list[str]] = {}
    for t in spec["transitions"]:
        frm, to = t["from"], t.get("to", "")
        if to in ("$pop", "$self", "$pipeline", "$next", "error") or not to:
            continue
        label = t.get("arg") or t.get("do") or ""
        if isinstance(label, str):
            label = label.replace('"', "'").replace("\n", " ")
            label = SYMBOL_ALIASES.get(label, label)
            label = strip_symbols(label)[:40]
        guard = f" [{t['when']}]" if t.get("when") else ""
        lines.append(f'    {frm} --> {to}: {label}{guard}')
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "wireframes"))
    args = ap.parse_args()
    spec = load_spec()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    variables = {"network": "regtest", "wallet.name": "Default", "account": 0, "firmware_note": "Firmware version 1.10.5",
                 "keystore.load_button": "Load key", "keystore.storage_button": "Flash & SD card storage",
                 "keystore.name": "internal storage", "keystore.color": "FF9A00",
                 "wallets": ["Default"], "index": 0, "n": 12, "branch": "Receiving", "attempts_left": 9, "attempts_max": 10,
                 "has_lock": True, "has_show_mnemonic": True, "has_storage_button": True, "sd_present": False}
    groups: dict[str, list[tuple[str, str]]] = {}
    for sid, st in spec["states"].items():
        if sid == "boot":
            continue
        svg = render_state(sid, st, spec, variables)
        fname = re.sub(r"[^A-Za-z0-9_.-]", "_", sid) + ".svg"
        (out / fname).write_text(svg)
        groups.setdefault(st.get("file", "core.json"), []).append((sid, fname))
    (out / "flow.mmd").write_text(mermaid(spec))
    # gallery
    cards = []
    for g in sorted(groups):
        cards.append(f'<h2>{esc(g)}</h2><div class="grid">')
        for sid, fname in groups[g]:
            title = esc(spec["states"][sid].get("title") or sid)
            cards.append(f'<figure><a href="{fname}"><img src="{fname}" loading="lazy"></a>'
                         f'<figcaption><b>{esc(sid)}</b><br>{title}</figcaption></figure>')
        cards.append("</div>")
    (out / "index.html").write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>specte-rs wireframes</title>"
        "<style>body{background:#0b121a;color:#dbe4ee;font-family:Roboto,Arial,sans-serif;margin:20px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,240px);gap:16px)}"
        "figure{margin:0;background:#111a24;border-radius:8px;padding:8px}img{width:100%;border-radius:4px}"
        "figcaption{font-size:12px;color:#8B9AA5;margin-top:6px}h2{margin-top:32px;border-bottom:1px solid #223}</style>"
        "</head><body><h1>specte-rs wireframes (spec/screens.json + spec/flows)</h1>"
        "<p>Generated by tools/render_wireframes.py. One mockup per screen state at 480x800 (legacy panel).</p>"
        + "\n".join(cards) + "</body></html>\n")
    print(f"{len(spec['states']) - 1} wireframes -> {out} (index.html, flow.mmd)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
