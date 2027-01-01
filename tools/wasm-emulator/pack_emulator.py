#!/usr/bin/env python3
"""Packs the emulator into one self-contained HTML file: the wasm as base64, the
wasm-bindgen glue without modules, the page's bundle (the app and jsQR from npm, which
`tools/wasm-emulator/build.sh --web` made with esbuild) and every story of the suite
(`spec/stories/*.json`), in one file that opens from `file://` with no server and no
network. What it packs is what the build made.

    tools/wasm-emulator/pack_emulator.py
        -> build/wasm-emulator/specte-emulator.html (the tree ignores `build/`)

    --glue DIR     the glue of the page, with the bundle beside it (default:
                   build/wasm-emulator/web)
    --out FILE     where to write (default: build/wasm-emulator/specte-emulator.html)

Beside the page it writes what lets the page be installed as an app (`<link rel="manifest">`
in the template): `manifest.webmanifest` — standalone, upright, named for what it is, a
research build never for real funds — and the icons the manifest names (192 and 512 pixels, and a 512
that bleeds to its edges for a launcher that masks its icons) and the `apple-touch-icon.png`
an iPhone's home screen takes. The
icons are drawn here, from the geometry of the page's favicon, in pure Python (zlib and
struct: no imaging dependency), at the sizes named; `--check` re-draws them and says whether
the files beside the page are these.

The page says where it is from: `built from <repository>@<commit> on <time>`, the commit and the
run of the workflow that packed it as links, in the fine print of the warning and in the Help
tab — read from the environment of the run (`GITHUB_SHA`, `GITHUB_REPOSITORY`,
`GITHUB_SERVER_URL`, `GITHUB_RUN_ID`: the default environment of every step of a workflow);
where no commit is named (a build on a workstation), `built from an unknown commit`.

The file is a deliverable, not a source: it is rebuilt from the tree, and is not committed.
"""
from __future__ import annotations

import argparse
import base64
from collections.abc import Mapping
from datetime import datetime, timezone
import html
import io
import json
import os
import pathlib
import re
import struct
import sys
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / 'build' / 'wasm-emulator'

MANIFEST = 'manifest.webmanifest'
APPLE_ICON = 'apple-touch-icon.png'
# the launcher icons: their file, their size in pixels, and whether the drawing bleeds to the
# edges (a maskable icon: the launcher cuts it to its own shape, so nothing may be transparent)
ICONS = {'icon-192.png': (192, False), 'icon-512.png': (512, False), 'icon-512-maskable.png': (512, True)}
WARNING = 'never for real funds'

manifest = {
    'name': f'specte-rs — RESEARCH BUILD, {WARNING}',
    'short_name': 'specte-rs',
    'description': 'The specte-rs firmware (a Rust port of the Specter-DIY wallet for the '
                   'STM32F469I-DISCO board) as a research emulator in the browser. Research '
                   f'build, not a wallet, {WARNING}.',
    'start_url': './',
    'scope': './',
    'display': 'standalone',
    'orientation': 'portrait',
    'background_color': '#0e1116',
    'theme_color': '#0e1116',
    'icons': [
        {'src': 'icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
        {'src': 'icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
        {'src': 'icon-512-maskable.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
    ],
}


def inline(text: str) -> str:
    """Inside a script tag, no `</script` closes the tag early."""
    return re.sub(r'</script', r'<\\/script', text, flags=re.I)


# ---------------------------------------------------------------- the source of the page

# A visitor could not tell which commit a page was packed from: it is rebuilt from `main` by
# .github/workflows/pages.yml, and said nothing of it. The packer writes it into the page,
# from the environment of the run that packed it — GITHUB_SHA, GITHUB_REPOSITORY,
# GITHUB_SERVER_URL and GITHUB_RUN_ID are the default environment of every step of a workflow,
# so the workflow hands them over as it is — the commit and the run as links, and the time of
# the packing in UTC. Where no commit is named (a build on a workstation), the line says so.
COMMIT = re.compile(r'[0-9a-f]{40}')
RUN_ID = re.compile(r'[0-9]+')
SOURCE_MARKERS = ('__SOURCE_LINE__', '__SOURCE_LINE_HELP__')  # the fine print of the warning, the Help tab


def source_line(env: Mapping[str, str], now: datetime | None = None) -> str:
    """`built from <repository>@<commit> on <time>` as the page says it: the commit a link to
    itself where the run names its repository and an http(s) server (the whole sha in the
    link, seven characters in the text), the run of the workflow a link beside it, the time of
    the packing in UTC. A sha that is not forty hex digits is not a commit: the line says
    `an unknown commit` rather than repeat what it was given."""
    when = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    sha = env.get('GITHUB_SHA', '')
    if not COMMIT.fullmatch(sha):
        return f'built from an unknown commit on {when}'
    repo = env.get('GITHUB_REPOSITORY', '')
    server = env.get('GITHUB_SERVER_URL', '')
    run = env.get('GITHUB_RUN_ID', '')
    said = html.escape(f'{repo}@{sha[:7]}' if repo else sha[:7])
    if not (repo and server.startswith(('https://', 'http://'))):
        return f'built from {said} on {when}'

    def link(path: str, text: str) -> str:
        return f'<a href="{html.escape(server + "/" + repo + "/" + path, quote=True)}" target="_blank" rel="noopener">{text}</a>'

    line = f'built from {link("commit/" + sha, said)} on {when}'
    if RUN_ID.fullmatch(run):
        line += f' ({link("actions/runs/" + run, "run " + html.escape(run))})'
    return line


# ---------------------------------------------------------------- the icon, drawn here

# The page's favicon, in units of its 32 by 32 view box: a dark rounded square, a panel with a
# border, and the light under it. The launcher icons draw the same thing at 192 and 512.
COLOURS = [(0, 0, 0, 0), (14, 17, 22, 255), (77, 163, 255, 255), (8, 16, 27, 255)]
TRANSPARENT, BG, EDGE, FACE = range(4)
PANEL = (8, 5, 24, 27, 3)          # x0, y0, x1, y1, r: the panel's outer edge
DOT = (16, 24, 1.6)                # cx, cy, r


def _spans(y: float, bleed: bool = False) -> list[tuple[float, float, int]]:
    """The runs of one line of the drawing, left to right, as (x0, x1, colour index) in the
    units of the view box: a line cuts each rounded rectangle in one interval, and the dot
    in one where it reaches it. The page's icon is read from the top down: the face of the
    panel over its border, the border over the board, the board over nothing."""

    def inside(x0: float, y0: float, x1: float, y1: float, r: float) -> tuple[float, float] | None:
        if not y0 <= y <= y1:
            return None
        if y0 + r <= y <= y1 - r:
            return x0, x1
        cy = y0 + r if y < y0 + r else y1 - r
        dx = (r * r - (cy - y) ** 2) ** 0.5
        return x0 + r - dx, x1 - r + dx

    px0, py0, px1, py1, pr = PANEL
    runs: list[tuple[float, float, int]] = []
    if bleed:
        runs.append((0.0, 32.0, BG))
    elif (bg := inside(0, 0, 32, 32, 6)):
        runs.append((*bg, BG))
    if (outer := inside(px0, py0, px1, py1, pr)):
        runs.append((*outer, EDGE))
    if (inner := inside(px0 + 2, py0 + 2, px1 - 2, py1 - 2, pr - 2)):
        runs.append((*inner, FACE))
    if (dot := inside(DOT[0] - DOT[2], DOT[1] - DOT[2], DOT[0] + DOT[2], DOT[1] + DOT[2], DOT[2])) and inner and inner[0] <= dot[0] and dot[1] <= inner[1]:
        runs.append((*dot, EDGE))
    return runs


def _line(size: int, y: float, bleed: bool = False) -> list[int]:
    """One sample line of the icon at SIZE: a colour index a pixel."""
    line = [TRANSPARENT] * size
    for x0, x1, colour in _spans(y, bleed):
        a = max(0, min(size, round(x0 * size / 32)))
        b = max(a, min(size, round(x1 * size / 32)))
        line[a:b] = [colour] * (b - a)
    return line


def png_icon(size: int, bleed: bool = False) -> bytes:
    """A PNG of the icon at SIZE by SIZE: each pixel read on two lines of the drawing (the
    mean of the two where they differ, so an edge is smooth), filter 0 per scanline, zlib,
    the four chunks a PNG needs. The corners outside the rounded square are transparent —
    unless the drawing bleeds (BLEED: the square fills the file, for a maskable icon)."""
    rows = []
    blend: dict[tuple[int, int], bytes] = {}
    for py in range(size):
        top = _line(size, (py + 0.25) * 32 / size, bleed)
        bottom = _line(size, (py + 0.75) * 32 / size, bleed)
        row = bytearray(b'\0')
        for a, b in zip(top, bottom):
            if a == b:
                row += bytes(COLOURS[a])  # index 0 is the transparent colour
                continue
            if (a, b) not in blend:
                ca, cb = COLOURS[a], COLOURS[b]
                if not ca[3] or not cb[3]:
                    # an edge of the rounded square: the colour there, half covered
                    c = ca if ca[3] else cb
                    blend[a, b] = bytes(c[:3]) + bytes([128])
                else:
                    blend[a, b] = bytes(((ca[0] + cb[0]) // 2, (ca[1] + cb[1]) // 2, (ca[2] + cb[2]) // 2, 255))
            row += blend[a, b]
        rows.append(bytes(row))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff)

    out = io.BytesIO()
    out.write(b'\x89PNG\r\n\x1a\n')
    out.write(chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)))
    out.write(chunk(b'IDAT', zlib.compress(b''.join(rows), 9)))
    out.write(chunk(b'IEND', b''))
    return out.getvalue()


def the_icons() -> dict[str, bytes]:
    """The files the page's manifest and its Apple meta tag name."""
    return {name: png_icon(size, bleed) for name, (size, bleed) in ICONS.items()} | {APPLE_ICON: png_icon(180)}


def write_beside(out: pathlib.Path) -> list[str]:
    """The manifest and the icons beside the page; says what it wrote."""
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    for name, data in the_icons().items():
        (out.parent / name).write_bytes(data)
    return [MANIFEST, *ICONS, APPLE_ICON]


def check_beside(out: pathlib.Path) -> int:
    """Whether the manifest and the icons beside the page are what this packer writes."""
    bad = []
    want = json.dumps(manifest, indent=2) + '\n'
    if (out.parent / MANIFEST).read_text(encoding='utf-8') != want:
        bad.append(MANIFEST)
    for name, data in the_icons().items():
        if (out.parent / name).read_bytes() != data:
            bad.append(name)
    if bad:
        print(f'DIFFERENT beside {out}: {", ".join(bad)} — pack again')
        return 1
    print(f'the manifest and the icons beside {out} are the packer\'s')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--glue', type=pathlib.Path, default=BUILD / 'web')
    ap.add_argument('--out', type=pathlib.Path, default=BUILD / 'specte-emulator.html')
    ap.add_argument('--check', action='store_true', help='say whether the manifest and the icons beside OUT are these, and exit')
    ap.add_argument('--icon', type=pathlib.Path, help='write only the icons here (for a look at them), and exit')
    args = ap.parse_args()
    if args.icon:
        args.icon.mkdir(parents=True, exist_ok=True)
        for name, data in the_icons().items():
            (args.icon / name).write_bytes(data)
        print(f'the icons in {args.icon}')
        return 0
    if args.check:
        return check_beside(args.out)

    made = {name: args.glue / name for name in ('specte_wasm_bg.wasm', 'specte_wasm.js', 'app.bundle.js')}
    for path in made.values():
        if not path.exists():
            sys.exit(f'no {path}: tools/wasm-emulator/build.sh --web makes it')
    line = source_line(os.environ)
    parts = {
        marker: line for marker in SOURCE_MARKERS
    } | {
        '__WASM_B64__': base64.b64encode(made['specte_wasm_bg.wasm'].read_bytes()).decode('ascii'),
        '__GLUE_JS__': inline(made['specte_wasm.js'].read_text(encoding='utf-8')),
        '__APP_JS__': inline(made['app.bundle.js'].read_text(encoding='utf-8')),
    }

    stories = {}
    for p in sorted((ROOT / 'spec' / 'stories').glob('*.json')):
        stories[p.name] = json.loads(p.read_text(encoding='utf-8'))
    count = sum(len(d.get('stories', [])) for d in stories.values())
    # a script tag of type application/json ends at the first </script; escape it safely
    parts['__STORIES_JSON__'] = json.dumps(stories, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

    html = (ROOT / 'tools' / 'wasm-emulator' / 'web' / 'template.html').read_text(encoding='utf-8')
    for marker, text in parts.items():
        if html.count(marker) != 1:
            sys.exit(f'the template has {html.count(marker)} times {marker}, not once')
        html = html.replace(marker, text)
    # the page links the manifest by its name: what it names is written beside the page
    if f'href="{MANIFEST}"' not in html:
        sys.exit(f'the template does not link {MANIFEST}')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding='utf-8')
    written = write_beside(args.out)
    print(f'wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB, {count} stories of {len(stories)} files)')
    print(f'beside it, to install the page as an app: {", ".join(written)}')
    print(f'the page says it was {re.sub("<[^>]+>", "", line)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
