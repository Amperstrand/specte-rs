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

The file is a deliverable, not a source: it is rebuilt from the tree, and is not committed.
"""
import argparse
import base64
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / 'build' / 'wasm-emulator'


def inline(text: str) -> str:
    """Inside a script tag, no `</script` closes the tag early."""
    return re.sub(r'</script', r'<\\/script', text, flags=re.I)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--glue', type=pathlib.Path, default=BUILD / 'web')
    ap.add_argument('--out', type=pathlib.Path, default=BUILD / 'specte-emulator.html')
    args = ap.parse_args()

    made = {name: args.glue / name for name in ('specte_wasm_bg.wasm', 'specte_wasm.js', 'app.bundle.js')}
    for path in made.values():
        if not path.exists():
            sys.exit(f'no {path}: tools/wasm-emulator/build.sh --web makes it')
    parts = {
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
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding='utf-8')
    print(f'wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB, {count} stories of {len(stories)} files)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
