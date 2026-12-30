#!/usr/bin/env python3
"""Open the packed emulator in headless chromium: the warning, a boot, the keypad by
coordinate taps, the console, a story, a card; a screenshot of each stage.

    tools/wasm-emulator/verify_browser.py [the-packed.html]
        (default: build/wasm-emulator/specte-emulator.html; the screenshots go beside it)

Needs a Python with playwright and its chromium (`uv run --with playwright python ...`,
then `python -m playwright install chromium` once). Nothing of this is the gate's.
"""
import asyncio, pathlib, sys
from playwright.async_api import async_playwright

BUILD = pathlib.Path(__file__).resolve().parents[2] / 'build' / 'wasm-emulator'
HTML = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else BUILD / 'specte-emulator.html').resolve().as_uri()
SHOTS = BUILD / 'shots'

async def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    errors = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={'width': 1280, 'height': 900})
        page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
        page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
        await page.goto(HTML)
        # the warning of the research build is on every load: it is there, and only its button puts it away
        await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
        await page.screenshot(path=str(SHOTS / 'emu-00-warning.png'))
        warning = await page.text_content('#warn-modal .box')
        assert 'not production ready' in warning and 'real funds' in warning, warning
        assert await page.is_visible('#research-banner')
        await page.click('#warn-accept')
        assert not await page.is_visible('#warn-modal'), 'the modal is still up after its button'
        # the module is ~5 MB of wasm: give the boot a moment
        await page.wait_for_function("document.querySelector('#chip-screen') && document.querySelector('#chip-screen').textContent !== 'booting…'", timeout=30000)
        assert not await page.evaluate("document.getElementById('page-header').hasAttribute('inert')"), 'the page is still inert after the warning'
        chip = await page.text_content('#chip-screen')
        print('boot chip:', chip)
        await page.screenshot(path=str(SHOTS / 'emu-01-boot.png'))

        # the first screen is the PIN setup: tap digits 1 2 3 4 on the keypad, then the arrow
        canvas = page.locator('#panel')
        box = await canvas.bounding_box()
        async def tap(fx, fy):
            await page.mouse.move(box['x'] + box['width'] * fx, box['y'] + box['height'] * fy)
            await page.mouse.down()
            await page.mouse.up()
            await asyncio.sleep(0.15)
        # keypad rows on the pin screen: keys 1..9, 0, back, ok — tap 1,2,3,4 by grid position
        for fx, fy in [(0.25, 0.535), (0.5, 0.535), (0.75, 0.535), (0.25, 0.635)]:
            await tap(fx, fy)
        await page.screenshot(path=str(SHOTS / 'emu-02-pin-typed.png'))
        downs = await page.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('touch down')).length")
        assert downs >= 4, f'the keypad took {downs} presses by coordinates'
        # a press is one thing, a digit the device took is another: the firmware counts a press only
        # after the panel was read with no finger on it (#535), and the page must give it that reading
        typed = await page.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('ack digits ok')).length")
        assert typed == 4, f'of 4 taps on the keypad the device took {typed}'
        # confirm with the OK key (right column, third row down is usually OK)
        await tap(0.75, 0.835)
        await asyncio.sleep(0.4)
        await page.screenshot(path=str(SHOTS / 'emu-03-after-ok.png'))
        chip2 = await page.text_content('#chip-screen')
        print('after keypad chip:', chip2)

        # drive by console instead (exact): set + confirm the pin
        await page.click('#btn-console')
        await page.fill('#console-input', '{"cmd":"pin","value":"1234"}')
        await page.click('#console-send')
        await asyncio.sleep(0.3)
        await page.fill('#console-input', '{"cmd":"pin","value":"1234"}')
        await page.click('#console-send')
        await asyncio.sleep(0.4)
        await page.screenshot(path=str(SHOTS / 'emu-04-menu.png'))
        chip3 = await page.text_content('#chip-screen')
        print('after console pin chip:', chip3)

        # play a story end to end at fast speed
        await page.click('#btn-stories')
        await page.fill('#story-filter', 'onboarding.recover')
        await asyncio.sleep(0.2)
        rows = page.locator('.story-row')
        count = await rows.count()
        print('story rows found:', count)
        if count:
            await rows.first.locator('button.play').click()
            await page.wait_for_function(
                "() => /ran whole|failed|stopped/.test(document.querySelector('#story-status').textContent)",
                timeout=120000)
            status = await page.text_content('#story-status')
            print('story status:', status)
            await page.screenshot(path=str(SHOTS / 'emu-05-story.png'))

        # insert a card from the storage tab and check the device takes it
        await page.click('#btn-storage')
        await page.click('#btn-card-in')
        await asyncio.sleep(0.6)
        await page.screenshot(path=str(SHOTS / 'emu-06-card.png'))

        await browser.close()
    print('page errors:', len(errors))
    for e in errors[:10]:
        print('  ', e)
    bad = [e for e in errors if 'favicon' not in e]
    return 1 if bad else 0

sys.exit(asyncio.run(main()))
