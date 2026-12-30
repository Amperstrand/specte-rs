#!/usr/bin/env python3
"""Play the first N stories of the suite in the real browser UI at fast speed.

    tools/wasm-emulator/verify_stories_browser.py [N] [the-packed.html]
        (N default 24; the page default build/wasm-emulator/specte-emulator.html)

Needs a Python with playwright and its chromium. Nothing of this is the gate's; the node
harness (harness/stories.ts) replays the whole suite without a browser.
"""
import asyncio, pathlib, sys
from playwright.async_api import async_playwright

BUILD = pathlib.Path(__file__).resolve().parents[2] / 'build' / 'wasm-emulator'
_args = [a for a in sys.argv[1:] if not a.isdigit()]
HTML = pathlib.Path(_args[0] if _args else BUILD / 'specte-emulator.html').resolve().as_uri()
N = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 24

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={'width': 1280, 'height': 900})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        await page.goto(HTML)
        # the warning of the research build is on every load, and the device boots only once it
        # is acknowledged: the button first, then the boot
        await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
        await page.click('#warn-accept')
        await page.wait_for_function("document.querySelector('#chip-screen').textContent !== 'booting…'", timeout=30000)
        await page.click('#btn-stories')
        await page.select_option('#story-speed', 'fast')
        # collect the play buttons of every story row
        rows = page.locator('.story-row')
        count = await rows.count()
        print('stories listed:', count)
        n = min(N, count)
        passed = failed = 0
        names = []
        for i in range(n):
            # a story that starts closes the side panel so the panel is the whole stage, and
            # the player view takes the place of the list: the driver opens both again, the
            # way a visitor does, before the next story's play button
            if i > 0:
                await page.click('#btn-stories')
                await page.click('#btn-back-list')
            row = rows.nth(i)
            sid = await row.locator('.story-id').text_content()
            names.append(sid)
            await row.locator('button.play').click()
            try:
                await page.wait_for_function(
                    "() => /ran whole|failed|stopped/.test(document.querySelector('#story-status').textContent)",
                    timeout=180000)
            except Exception:
                await page.click('#btn-stop-story')
                try:
                    await page.wait_for_function(
                        "() => /ran whole|failed|stopped/.test(document.querySelector('#story-status').textContent)",
                        timeout=30000)
                except Exception:
                    pass
                failed += 1
                print(f'  TIMEOUT {sid}')
                continue
            status = await page.text_content('#story-status')
            if 'ran whole' in status:
                passed += 1
            else:
                failed += 1
                print(f'  FAIL {sid}: {status}')
        print(f'\nbrowser replay: {passed} passed, {failed} failed of {n}')
        print('page errors:', len(errs))
        await browser.close()
        return 1 if failed or errs else 0

sys.exit(asyncio.run(main()))
