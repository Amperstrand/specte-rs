#!/usr/bin/env python3
"""Packs the emulator into one self-contained HTML file: the wasm as base64, the
wasm-bindgen glue without modules, the page's app, jsQR and every story of the suite
(`spec/stories/*.json`), in one file that opens from `file://` with no server and no
network. What it packs is what `tools/wasm-emulator/build.sh --web` made.

    tools/wasm-emulator/pack_emulator.py
        -> build/wasm-emulator/specte-emulator.html (the tree ignores `build/`)

    --glue DIR     the glue of the page (default: build/wasm-emulator/web)
    --jsqr PATH    jsQR 1.4.0 (default: build/wasm-emulator/jsQR-1.4.0.js; fetched from
                   cdn.jsdelivr.net when missing, and refused unless its sha256 is the pin)
    --out FILE     where to write (default: build/wasm-emulator/specte-emulator.html)

The file is a deliverable, not a source: it is rebuilt from the tree, and is not committed.
"""
import argparse
import base64
import hashlib
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / 'build' / 'wasm-emulator'
JSQR_URL = 'https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js'
JSQR_SHA256 = 'bc40c8a15196236b2314db0856f72ca0b49980cd5413b8c852a7349f5fee0859'


def jsqr_at(path: pathlib.Path) -> str:
    """The text of jsQR 1.4.0 at `path`, fetched when missing; refused when it is not the pin."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f'fetching {JSQR_URL}')
        with urllib.request.urlopen(JSQR_URL, timeout=60) as r:
            path.write_bytes(r.read())
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != JSQR_SHA256:
        sys.exit(f'{path} is not jsQR 1.4.0 (sha256 {digest}, expected {JSQR_SHA256})')
    return data.decode('utf-8')


def inline(text: str) -> str:
    """Inside a script tag, no `</script` closes the tag early."""
    return re.sub(r'</script', r'<\\/script', text, flags=re.I)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--glue', type=pathlib.Path, default=BUILD / 'web')
    ap.add_argument('--jsqr', type=pathlib.Path, default=BUILD / 'jsQR-1.4.0.js')
    ap.add_argument('--out', type=pathlib.Path, default=BUILD / 'specte-emulator.html')
    args = ap.parse_args()

    wasm = args.glue / 'specte_wasm_bg.wasm'
    glue = args.glue / 'specte_wasm.js'
    for f in (wasm, glue):
        if not f.exists():
            sys.exit(f'no {f}: tools/wasm-emulator/build.sh --web makes it')

    stories = {}
    for p in sorted((ROOT / 'spec' / 'stories').glob('*.json')):
        stories[p.name] = json.loads(p.read_text(encoding='utf-8'))
    if 'legacy_v1.json' not in stories:
        sys.exit('spec/stories/legacy_v1.json is missing: the page reads the symbol aliases from it')
    count = sum(len(d.get('stories', [])) for d in stories.values())
    # a script tag of type application/json ends at the first </script; escape it safely
    stories_json = json.dumps(stories, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

    html = (ROOT / 'tools' / 'wasm-emulator' / 'web' / 'template.html').read_text(encoding='utf-8')
    for marker, text in (
        ('__WASM_B64__', base64.b64encode(wasm.read_bytes()).decode('ascii')),
        ('__STORIES_JSON__', stories_json),
        ('__JSQR_JS__', inline(jsqr_at(args.jsqr))),
        ('__GLUE_JS__', inline(glue.read_text(encoding='utf-8'))),
        ('__APP_JS__', inline((ROOT / 'tools' / 'wasm-emulator' / 'web' / 'app.js').read_text(encoding='utf-8'))),
    ):
        if marker not in html:
            sys.exit(f'the template has no {marker}')
        html = html.replace(marker, text)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding='utf-8')
    print(f'wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB, {count} stories of {len(stories)} files)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
