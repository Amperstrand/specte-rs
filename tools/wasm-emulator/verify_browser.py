#!/usr/bin/env python3
"""Open the packed emulator in headless chromium: the warning, a boot, the keypad by
coordinate taps, the console, a story, a card; a screenshot of each stage. Then the SeedSigner
frontend (`?frontend=seedsigner`): the page boots its Home screen, a press of the joystick
moves the focus, a tap on "Settings" opens the Settings menu, the keyboard and the buttons of
the page are the joystick, nothing of it is stored, the control of the header brings the
Specter frontend back and the SeedSigner one again, and gives up the focus with its choice.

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
    rc = 0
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
        try:
            await seedsigner(pw, errors)
        except AssertionError as e:
            print('seedsigner leg: FAIL', e)
            rc = 1
    print('page errors:', len(errors))
    for e in errors[:10]:
        print('  ', e)
    bad = [e for e in errors if 'favicon' not in e]
    return 1 if bad else rc

async def seedsigner(pw, errors) -> None:
    """The SeedSigner frontend in the page: chosen by the address, booted into Home, driven by
    the keyboard, by the buttons of the page, by a tap on the panel and by a line of the
    console; nothing of it reaches the browser's storage; the control of the header chooses
    the Specter frontend again, then the SeedSigner one, and gives up the focus with its
    choice (the arrow that follows is the joystick's)."""
    browser = await pw.chromium.launch()
    page = await browser.new_page(viewport={'width': 1280, 'height': 900})
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    await page.goto(HTML.split('?')[0] + '?frontend=seedsigner')
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    # a key while the warning is up is no device's: not an error of the page
    errs = len(errors)
    await page.keyboard.press('ArrowDown')
    await asyncio.sleep(0.1)
    assert len(errors) == errs, f'a key before the boot made an error of the page: {errors[errs:]}'
    await page.click('#warn-accept')
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.3)
    booted = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.title, window.specte.device.lastScreen.note, window.specte.device.frontend, document.querySelector('#frontend').value, window.specte.device.command('!identity')[0].frontend]")
    assert booted[:3] == ['MainMenuView', 'Home', 'focus=0'], f'the SeedSigner frontend did not boot into Home: {booted}'
    assert booted[3:] == ['seedsigner', 'seedsigner', 'seedsigner'], f'the page, the device and the !identity do not say seedsigner: {booted}'
    assert await page.is_visible('#joystick'), 'the joystick is not beside the panel'
    box = await page.locator('#panel').bounding_box()
    assert abs(box['width'] - box['height']) < 2, f'the panel is not square: {box}'
    size = await page.evaluate("Array.from(window.specte.device.emu.size())")
    assert size == [240, 240], f'the module says its panel is {size}'
    # the boot of this frontend opened no database of the page (the card's) and read no saved
    # device image; the page's own settings are the Specter page's
    stores = await page.evaluate("indexedDB.databases().then(l => [l.map(d => d.name), Object.keys(localStorage)])")
    assert stores[0] == [], f'the SeedSigner boot opened the database of the card: {stores}'
    assert not any(k.endswith('flash') for k in stores[1]), f'a device image is saved on the SeedSigner page: {stores[1]}'
    # the stories of the Specter frontend are not played here: the list says why where the
    # visitor reads it, its play button and "play all" are off, and the device stays the SeedSigner one
    await page.keyboard.press('/')
    await asyncio.sleep(0.2)
    assert await page.is_visible('#stories-off-note'), "the list does not say that the stories are the Specter frontend's"
    assert await page.is_disabled('#btn-play-all'), '"play all" is live under the SeedSigner frontend'
    await page.fill('#story-filter', 'onboarding.recover')
    await asyncio.sleep(0.2)
    rows = page.locator('.story-row')
    assert await rows.count() >= 1, 'the story list is empty under the SeedSigner frontend'
    assert await rows.first.locator('button.play').is_disabled(), "a story's play is live under the SeedSigner frontend"
    kept = await page.evaluate("[window.specte.device.frontend, window.specte.device.lastScreen.screen]")
    assert kept == ['seedsigner', 'MainMenuView'], f'the device is not the SeedSigner one: {kept}'
    await page.keyboard.press('Escape')
    await page.evaluate("document.activeElement instanceof HTMLElement && document.activeElement.blur()")
    await asyncio.sleep(0.2)
    # the drawer was open and is closed again: the panel is where the tap below finds it
    box = await page.locator('#panel').bounding_box()
    await page.screenshot(path=str(SHOTS / 'emu-10-seedsigner-home.png'))
    # the keyboard is the joystick: Down moves the focus from Scan to Tools (the grid does not
    # wrap: Down on its last row stays), Right to Settings
    for key, want in (('ArrowDown', 'focus=2'), ('ArrowRight', 'focus=3')):
        await page.keyboard.press(key)
        await asyncio.sleep(0.15)
        note = await page.evaluate("window.specte.device.lastScreen.note")
        assert note == want, f'after {key} the focus is {note}, not {want}'
    # the buttons of the page are the joystick: Left, then Right, lands on Settings again
    for id_, want in (('#joystick button[data-key="LEFT"]', 'focus=2'), ('#joystick button[data-key="RIGHT"]', 'focus=3')):
        await page.click(id_)
        await asyncio.sleep(0.15)
        note = await page.evaluate("window.specte.device.lastScreen.note")
        assert note == want, f'after the page\'s {id_} the focus is {note}, not {want}'
    # a tap on the panel by coordinates: the middle of the Settings button, as the module lays it out
    widgets = await page.evaluate("JSON.parse(window.specte.device.emu.screen_widgets())")
    settings = next(b for b in widgets['buttons'] if b['text'] == 'Settings')
    fx = (settings['x'] + settings['w'] / 2) / size[0]
    fy = (settings['y'] + settings['h'] / 2) / size[1]
    await page.mouse.move(box['x'] + box['width'] * fx, box['y'] + box['height'] * fy)
    await page.mouse.down()
    await page.mouse.up()
    await asyncio.sleep(0.3)
    opened = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.title]")
    assert opened == ['SettingsMenuView', 'Settings'], f'a tap on Settings opened {opened}'
    await page.screenshot(path=str(SHOTS / 'emu-11-seedsigner-settings.png'))
    # a line of the console presses the joystick, and a button of the page presses it: on a screen
    # with the top bar, Left brings the focus to the back arrow and Press takes it (the upstream's
    # BaseTopNavScreen), and the Home screen comes back
    await page.click('#btn-console')
    await page.fill('#console-input', '{"cmd":"button","value":"LEFT"}')
    await page.click('#console-send')
    await asyncio.sleep(0.3)
    arrow = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.note]")
    assert arrow == ['SettingsMenuView', 'focus=top'], f'Left did not bring the focus to the back arrow: {arrow}'
    await page.click('#joystick button[data-key="PRESS"]')
    await asyncio.sleep(0.3)
    back = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.note]")
    # a View the back arrow returns to starts over, as the upstream's new instance does: the Home
    # screen comes back with its focus on the first button
    assert back == ['MainMenuView', 'focus=0'], f'Press on the back arrow did not bring the Home screen back anew: {back}'
    # nothing of this frontend is stored: no flash, no card; the Storage tab says so and its buttons are off
    stored = await page.evaluate("[window.specte.device.flashDump().length, window.specte.device.cardDump().length, document.getElementById('btn-card-in').disabled, document.getElementById('btn-flash-wipe').disabled]")
    assert stored == [0, 0, True, True], f'the SeedSigner device keeps a storage, or the Storage tab is live: {stored}'
    await page.click('#btn-storage')
    await asyncio.sleep(0.2)
    assert await page.is_visible('#storage-note-seedsigner'), 'the Storage tab does not say the SeedSigner frontend keeps nothing'
    assert await page.is_disabled('#btn-stories'), 'the stories of the Specter frontend can be played on the SeedSigner frontend'
    # the control of the header brings the Specter frontend back, and the address follows
    await page.select_option('#frontend', 'specter')
    await page.wait_for_function("() => window.specte?.device?.frontend === 'specter' && window.specte.device.lastScreen", timeout=15000)
    assert 'frontend=seedsigner' not in page.url, page.url
    assert not await page.is_visible('#joystick'), 'the joystick stays up under the Specter frontend'
    box = await page.locator('#panel').bounding_box()
    assert box['height'] > box['width'], f'the Specter panel is not tall: {box}'
    await page.screenshot(path=str(SHOTS / 'emu-12-specter-again.png'))
    # the control chooses the SeedSigner frontend too, and gives up the focus with its choice
    # (the control has the focus while a person chooses in it): the arrow that follows is the
    # joystick's, not the select's
    await page.focus('#frontend')
    assert await page.evaluate("document.activeElement === document.querySelector('#frontend')"), 'the control did not take the focus'
    await page.select_option('#frontend', 'seedsigner')
    await page.wait_for_function("() => window.specte?.device?.frontend === 'seedsigner' && window.specte.device.lastScreen", timeout=15000)
    assert 'frontend=seedsigner' in page.url, page.url
    await asyncio.sleep(0.3)
    await page.keyboard.press('ArrowDown')
    await asyncio.sleep(0.15)
    after = await page.evaluate("[window.specte.device.frontend, window.specte.device.lastScreen.screen, window.specte.device.lastScreen.note, document.querySelector('#frontend').value]")
    assert after == ['seedsigner', 'MainMenuView', 'focus=2', 'seedsigner'], f'after the control chose the SeedSigner frontend, the arrow was not the joystick\'s: {after}'
    await browser.close()
    print('seedsigner leg: ok')


sys.exit(asyncio.run(main()))
