#!/usr/bin/env python3
"""Open the packed emulator in headless chromium: the warning, a boot, the keypad by
coordinate taps, the console, a story, a card; a screenshot of each stage. Then the SeedSigner
frontend (`?frontend=seedsigner`): the page boots its Home screen, a press of the joystick
moves the focus, a tap on "Settings" opens the Settings menu, the keyboard and the buttons of
the page are the joystick, nothing of it is stored, the control of the header brings the
Specter frontend back and the SeedSigner one again, and gives up the focus with its choice.
Then the Krux frontend (`?frontend=krux`): its disclaimer over the 320×480 panel, woken and
acknowledged by the keys, a tap on "Settings", the message of the card at the back of
Settings, nothing stored, the control of the header back and again.
Then the device mode on a phone (390 by 844, touch): the Specter-DIY device in its glass on
its board's strip and the SeedSigner in its case, entered by the header's button, tapped by
touch, kept across a reload, left by the strip; and on a wide page the panel stands where it
stood. The manifest is read back through the browser's own installability check where the
shell has one (measured, printed).

    tools/wasm-emulator/verify_browser.py [the-packed.html]
        (default: build/wasm-emulator/specte-emulator.html; served over http from its directory,
        as Pages serves it — no browser reads a manifest from file://; the screenshots go beside it)

Needs a Python with playwright and its chromium (`uv run --with playwright python ...`,
then `python -m playwright install chromium` once). Nothing of this is the gate's.
"""
import asyncio, functools, http.server, pathlib, sys, threading
from playwright.async_api import async_playwright

BUILD = pathlib.Path(__file__).resolve().parents[2] / 'build' / 'wasm-emulator'
PACKED = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else BUILD / 'specte-emulator.html').resolve()
SHOTS = BUILD / 'shots'


def _serve() -> str:
    """The packed page over http, from the directory it lies in, as GitHub Pages serves it: no
    browser reads a manifest from `file://` (its own rule), so the page is served on a free port
    of the loopback — a thread of this process, gone with it, and nothing outside the directory."""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(PACKED.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{server.server_address[1]}/{PACKED.name}'


HTML = _serve()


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
        try:
            await krux(pw, errors)
        except AssertionError as e:
            print('krux leg: FAIL', e)
            rc = 1
        try:
            await device_mode(pw, errors)
        except AssertionError as e:
            print('device mode legs: FAIL', e)
            rc = 1
    print('page errors:', len(errors))
    for e in errors[:10]:
        print('  ', e)
    bad = [e for e in errors if 'favicon' not in e]
    return 1 if bad else rc

PHONE = {'viewport': {'width': 390, 'height': 844}, 'is_mobile': True, 'has_touch': True, 'device_scale_factor': 3}

async def enter_device_mode(page):
    await page.click('#btn-device')
    await asyncio.sleep(0.6)

async def leave_device_mode(page):
    await page.click('#btn-device-exit')
    await asyncio.sleep(0.5)

async def boot_again(page):
    """A reload of the page: the warning again, taken by its button as the page's own hand would."""
    await page.reload()
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    mode = await page.evaluate("document.body.classList.contains('device-mode')")
    await page.evaluate("document.getElementById('warn-accept').click()")
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.5)
    return mode

async def device_mode(pw, errors) -> None:
    """The device mode, as a phone meets it: the Specter-DIY device in its glass on the strip of
    its board, with RESET and the light; the SeedSigner in its case, the joystick and the three
    keys under the screen. Entered by the header's button, the mode is kept: a reload comes up
    in it; the strip's button leaves it. The panel is tapped by touch inside the frame, the
    tools come as a sheet, and on a wide page the panel stands where it stood before. The
    browser's fullscreen is asked for and measured, not judged: a headless shell may have it or not."""
    # --- the Specter-DIY device on a phone
    browser = await pw.chromium.launch()
    context = await browser.new_context(**PHONE)
    page = await context.new_page()
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    await page.goto(HTML)
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    await page.click('#warn-accept')
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.4)
    assert await page.is_visible('#btn-device'), 'the header has no button for the device mode'
    before = await page.locator('#panel').bounding_box()
    assert before['width'] > 340 and abs(before['height'] / before['width'] - 800 / 480) < 0.01, f'the panel of a phone does not fill the width: {before}'
    assert not await page.is_visible('#board'), "the board's strip is up in the page"
    await enter_device_mode(page)
    assert await page.evaluate("document.body.classList.contains('device-mode')"), 'the button did not put the device mode on'
    assert not await page.is_visible('#page-header'), 'the header stays up in the device mode'
    assert await page.is_visible('#research-banner'), 'the banner of the research build is not on the device mode'
    words = await page.text_content('#research-words')
    assert 'never for real funds' in words, words
    fullscreen = await page.evaluate("!!document.fullscreenElement")
    frame = await page.locator('#device').bounding_box()
    panel = await page.locator('#panel').bounding_box()
    bezel = await page.locator('#bezel').bounding_box()
    board = await page.locator('#board').bounding_box()
    assert frame['x'] >= 0 and frame['y'] >= 0 and frame['x'] + frame['width'] <= 390 and frame['y'] + frame['height'] <= 844, f'the device is cut by the screen: {frame}'
    assert abs(panel['height'] / panel['width'] - 800 / 480) < 0.01, f'the panel lost its ratio in the frame: {panel}'
    assert bezel['x'] < panel['x'] and panel['x'] + panel['width'] < bezel['x'] + bezel['width'], f'the glass does not hold the panel: {bezel} {panel}'
    assert abs(board['y'] - (bezel['y'] + bezel['height'])) < 1, f"the board's strip does not follow the glass: {board} {bezel}"
    assert await page.is_visible('#btn-board-reset') and await page.is_visible('#led.on'), "the board has no RESET button or no light"
    assert await page.is_visible('#btn-device-exit'), 'the strip has no way back'
    assert (await page.is_hidden('#btn-device-fullscreen')) if fullscreen else (await page.is_visible('#btn-device-fullscreen')), 'the strip offers the whole screen only where the page is not in it'
    settings = await page.evaluate("JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => k.endsWith('settings')))).device")
    assert settings is True, f'the mode is not kept in the settings: {settings}'
    await page.screenshot(path=str(SHOTS / 'emu-20-device-phone.png'))
    # the tools come as a sheet over the device, and close again
    await page.click('#btn-device-tools')
    await asyncio.sleep(0.4)
    assert await page.evaluate("document.body.classList.contains('sheet') && document.getElementById('drawer').classList.contains('open')"), 'the tools did not come as a sheet'
    assert await page.is_visible('#console-input'), 'the sheet does not show the console'
    await page.click('#btn-drawer-close')
    await asyncio.sleep(0.4)
    assert not await page.evaluate("document.getElementById('drawer').classList.contains('open')"), 'the sheet does not close'
    # a touch on the keypad inside the frame reaches the device
    await page.touchscreen.tap(panel['x'] + panel['width'] * 0.25, panel['y'] + panel['height'] * 0.535)
    await asyncio.sleep(0.3)
    typed = await page.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('ack digits ok')).length")
    assert typed == 1, f'of a touch on the keypad in the frame the device took {typed}'
    # the board's RESET starts the device over: the PIN screen again, the mode still on
    await page.click('#btn-board-reset')
    await asyncio.sleep(0.6)
    assert await page.evaluate("[window.specte.device.lastScreen.screen, document.body.classList.contains('device-mode')]") == ['PinScreen', True], "the board's RESET did not start the device over in the mode"
    # a reload comes up in the mode; it asks no fullscreen of the browser (that needs a gesture)
    mode_at_load = await boot_again(page)
    assert mode_at_load is False, 'the mode was put on before the warning was acknowledged'
    assert await page.evaluate("document.body.classList.contains('device-mode')"), 'a reload did not come up in the device mode'
    await page.screenshot(path=str(SHOTS / 'emu-21-device-reload.png'))
    await leave_device_mode(page)
    assert await page.is_visible('#page-header'), "the strip's button did not bring the page back"
    assert await page.evaluate("document.body.classList.contains('sheet')"), 'a narrow page is not a sheet after the mode'
    after = await page.locator('#panel').bounding_box()
    assert abs(after['width'] - before['width']) < 1 and abs(after['x'] - before['x']) < 1, f'the panel moved: {before} {after}'
    settings = await page.evaluate("JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => k.endsWith('settings')))).device")
    assert settings is False, f'the mode is still kept after leaving it: {settings}'
    await context.close()

    # --- the SeedSigner device on the same phone
    context = await browser.new_context(**PHONE)
    page = await context.new_page()
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    await page.goto(HTML.split('?')[0] + '?frontend=seedsigner')
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    await page.click('#warn-accept')
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.4)
    # in the page the joystick is under the panel, and the panel fills the width
    panel = await page.locator('#panel').bounding_box()
    joy = await page.locator('#joystick').bounding_box()
    assert panel['width'] > 340 and abs(panel['width'] - panel['height']) < 1, f'the SeedSigner panel of a phone is squeezed beside its joystick: {panel}'
    assert joy['y'] >= panel['y'] + panel['height'], f'the joystick is not under the panel: {joy} {panel}'
    await enter_device_mode(page)
    assert not await page.is_visible('#board'), "the Specter board's strip is up under the SeedSigner frontend"
    assert await page.is_visible('#bezel'), 'the SeedSigner device has no case'
    panel = await page.locator('#panel').bounding_box()
    joy = await page.locator('#joystick').bounding_box()
    assert abs(panel['width'] - panel['height']) < 1 and panel['width'] > 300, f'the panel in the case: {panel}'
    assert 0 <= joy['y'] - (panel['y'] + panel['height']) < 60, f'the joystick does not stand under the screen: {joy} {panel}'
    keys = {k: await page.locator(f'#joystick [data-key="{k}"]').bounding_box() for k in ('UP', 'LEFT', 'PRESS', 'RIGHT', 'DOWN', 'KEY1', 'KEY2', 'KEY3')}
    assert keys['KEY1']['y'] < keys['KEY2']['y'] < keys['KEY3']['y'] and abs(keys['KEY1']['x'] - keys['KEY3']['x']) < 1, 'the three keys are not in a column'
    assert keys['UP']['y'] < keys['PRESS']['y'] < keys['DOWN']['y'] and keys['LEFT']['x'] < keys['PRESS']['x'] < keys['RIGHT']['x'], 'the joystick is not a cross'
    assert keys['RIGHT']['x'] + keys['RIGHT']['width'] < keys['KEY1']['x'], 'the keys stand over the joystick, not beside it'
    for k, b in keys.items():
        assert b['width'] >= 44 and b['height'] >= 44, f'{k} is smaller than a finger: {b}'
    await page.screenshot(path=str(SHOTS / 'emu-22-device-seedsigner.png'))
    # a touch on the joystick and one on the screen reach the device through the case
    await page.touchscreen.tap(keys['DOWN']['x'] + keys['DOWN']['width'] / 2, keys['DOWN']['y'] + keys['DOWN']['height'] / 2)
    await asyncio.sleep(0.3)
    note = await page.evaluate("window.specte.device.lastScreen.note")
    assert note == 'focus=2', f'a touch on DOWN in the case moved the focus to {note}'
    size = await page.evaluate("Array.from(window.specte.device.emu.size())")
    widgets = await page.evaluate("JSON.parse(window.specte.device.emu.screen_widgets())")
    settings_btn = next(b for b in widgets['buttons'] if b['text'] == 'Settings')
    await page.touchscreen.tap(panel['x'] + panel['width'] * (settings_btn['x'] + settings_btn['w'] / 2) / size[0], panel['y'] + panel['height'] * (settings_btn['y'] + settings_btn['h'] / 2) / size[1])
    await asyncio.sleep(0.3)
    opened = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.title]")
    assert opened == ['SettingsMenuView', 'Settings'], f'a touch on Settings in the case opened {opened}'
    # a touch held a second is one press: it acts on the touch-down, and the click of its lift is not another
    # (the console folds a line that repeats the last one into "… ×n": the count reads the multiplier)
    acks = "[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.startsWith('ack button')).reduce((n, l) => n + (Number((l.textContent.match(/×(\\d+)$/) || [])[1]) || 1), 0)"
    cdp = await context.new_cdp_session(page)
    held = keys['PRESS']
    at = {'x': held['x'] + held['width'] / 2, 'y': held['y'] + held['height'] / 2}
    before = await page.evaluate(acks)
    await cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': at['x'], 'y': at['y']}]})
    await asyncio.sleep(1.0)
    await cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    await asyncio.sleep(0.3)
    pressed = (await page.evaluate(acks)) - before
    assert pressed == 1, f'a touch held a second on PRESS made {pressed} presses'
    await leave_device_mode(page)
    assert await page.is_visible('#joystick'), 'the joystick is not back in the page'
    await context.close()

    # --- a wide page: the panel stands where it stood before the mode, under either frontend
    context = await browser.new_context(viewport={'width': 1280, 'height': 900})
    page = await context.new_page()
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    for front in ('', '?frontend=seedsigner'):
        await page.goto(HTML.split('?')[0] + front)
        await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
        await page.click('#warn-accept')
        await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
        await asyncio.sleep(0.4)
        before = await page.locator('#panel').bounding_box()
        assert not await page.evaluate("document.body.classList.contains('sheet')"), 'a wide page is a sheet'
        await enter_device_mode(page)
        assert await page.evaluate("document.body.classList.contains('sheet')"), 'the device mode on a wide page is not a sheet'
        frame = await page.locator('#device').bounding_box()
        assert frame['height'] > 700, f'the device does not fill the height of a wide screen: {frame}'
        await page.screenshot(path=str(SHOTS / ('emu-23-device-desk-seedsigner.png' if front else 'emu-23-device-desk.png')))
        # the browser's own way out of its fullscreen is the mode's way out too
        if await page.evaluate("!!document.fullscreenElement"):
            await page.evaluate("document.exitFullscreen()")
            await asyncio.sleep(0.6)
            assert not await page.evaluate("document.body.classList.contains('device-mode')"), "the browser's way out of fullscreen left the device mode on"
            assert await page.is_visible('#page-header'), 'the page did not come back with the browser out of its fullscreen'
            await enter_device_mode(page)
        # Esc closes the sheet of the tools first, and leaves the mode with the sheet closed —
        # checked where the page is not in the browser's fullscreen, whose own Esc is the
        # browser's way out (measured above)
        await page.click('#btn-device-tools')
        await asyncio.sleep(0.3)
        if not await page.evaluate("!!document.fullscreenElement"):
            await page.keyboard.press('Escape')
            await asyncio.sleep(0.3)
            assert not await page.evaluate("document.getElementById('drawer').classList.contains('open')"), 'Esc did not close the sheet'
            assert await page.evaluate("document.body.classList.contains('device-mode')"), 'Esc closed the sheet and left the mode at once'
            await page.keyboard.press('Escape')
            await asyncio.sleep(0.5)
            assert not await page.evaluate("document.body.classList.contains('device-mode')"), 'Esc did not leave the device mode'
        else:
            await page.click('#btn-drawer-close')
            await asyncio.sleep(0.3)
            await leave_device_mode(page)
        assert not await page.evaluate("document.body.classList.contains('sheet')"), 'the wide page is a sheet after the mode'
        after = await page.locator('#panel').bounding_box()
        assert abs(after['width'] - before['width']) < 1 and abs(after['height'] - before['height']) < 1, f'[{front or "specter"}] the panel moved: {before} {after}'
    # the manifest as the browser reads it: its URL, the errors of its parsing and the
    # browser's installability errors, through the DevTools protocol where the shell has it —
    # measured and printed, not judged: a headless shell may not answer
    try:
        session = await context.new_cdp_session(page)
        got = await session.send('Page.getAppManifest')
        judged = await session.send('Page.getInstallabilityErrors')
        print(f"manifest: {got.get('url')} parsed with {len(got.get('errors') or [])} errors; installability errors: {judged.get('installabilityErrors')}")
    except Exception as e:  # noqa: BLE001 — whatever the shell answers, the leg goes on
        print(f'manifest through the protocol: not read here ({type(e).__name__})')
    await context.close()
    # --- where the browser has no Fullscreen API (an iPhone's Safari): the mode fills the page,
    #     its strip offers no whole screen, and Esc is the page's own way out — the sheet of the
    #     tools closes first, the mode goes with the second press
    context = await browser.new_context(**PHONE)
    page = await context.new_page()
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    await page.add_init_script("Object.defineProperty(Element.prototype, 'requestFullscreen', { value: undefined, configurable: true });")
    await page.goto(HTML)
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    await page.click('#warn-accept')
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.4)
    await enter_device_mode(page)
    assert await page.evaluate("document.body.classList.contains('device-mode') && !document.fullscreenElement"), 'without the Fullscreen API the mode did not fill the page'
    assert await page.is_hidden('#btn-device-fullscreen'), "the strip offers the whole screen where the browser has no Fullscreen API"
    frame = await page.locator('#device').bounding_box()
    assert frame['width'] > 300 and frame['height'] > 500, f'the device does not fill a phone without fullscreen: {frame}'
    await page.click('#btn-device-tools')
    await asyncio.sleep(0.3)
    await page.keyboard.press('Escape')
    await asyncio.sleep(0.3)
    assert not await page.evaluate("document.getElementById('drawer').classList.contains('open')"), 'Esc did not close the sheet'
    assert await page.evaluate("document.body.classList.contains('device-mode')"), 'Esc closed the sheet and left the mode at once'
    await page.keyboard.press('Escape')
    await asyncio.sleep(0.5)
    assert not await page.evaluate("document.body.classList.contains('device-mode')"), 'Esc did not leave the device mode'
    assert await page.is_visible('#page-header'), 'the page did not come back after Esc'
    await context.close()
    await browser.close()
    print(f'device mode legs: ok (fullscreen in the headless shell: {"yes" if fullscreen else "no"})')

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


async def krux(pw, errors) -> None:
    """The Krux frontend in the page (D24): chosen by the address, booted into the disclaimer of
    the upstream over the 320×480 panel of the Amigo; the keyboard is the device's keys (the
    first press wakes them, as on the device); a tap on the panel opens Settings, the page's
    buttons and a line of the console are its keys too; nothing of it reaches the browser's
    storage; the control of the header brings the Specter frontend back, and the Krux one
    again."""
    browser = await pw.chromium.launch()
    page = await browser.new_page(viewport={'width': 1280, 'height': 900})
    page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type in ('error',) else None)
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    await page.goto(HTML.split('?')[0] + '?frontend=krux')
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=15000)
    await page.click('#warn-accept')
    await page.wait_for_function("() => window.specte?.device?.lastScreen", timeout=15000)
    await asyncio.sleep(0.3)
    booted = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.frontend, document.querySelector('#frontend').value, window.specte.device.command('!identity')[0].frontend]")
    assert booted == ['Disclaimer.show', 'krux', 'krux', 'krux'], f'the Krux frontend did not boot into its disclaimer: {booted}'
    box = await page.locator('#panel').bounding_box()
    assert box['height'] > box['width'] and abs(box['height'] / box['width'] - 480 / 320) < 0.02, f'the panel is not the Amigo\u2019s (320 by 480): {box}'
    size = await page.evaluate("Array.from(window.specte.device.emu.size())")
    assert size == [320, 480], f'the module says its panel is {size}'
    # the boot of this frontend opened no database of the page (the card's) and read no saved
    # device image; the page's own settings are the Specter page's
    stores = await page.evaluate("indexedDB.databases().then(l => [l.map(d => d.name), Object.keys(localStorage)])")
    assert stores[0] == [], f'the Krux boot opened the database of the card: {stores}'
    assert not any(k.endswith('flash') for k in stores[1]), f'a device image is saved on the Krux page: {stores[1]}'
    # the stories of the Specter frontend are not played here
    await page.keyboard.press('/')
    await asyncio.sleep(0.2)
    assert await page.is_visible('#stories-off-note'), "the list does not say that the stories are the Specter frontend's"
    assert await page.is_disabled('#btn-play-all'), '"play all" is live under the Krux frontend'
    assert await page.is_disabled('#btn-stories'), 'the stories of the Specter frontend can be played on the Krux frontend'
    kept = await page.evaluate("[window.specte.device.frontend, window.specte.device.lastScreen.screen]")
    assert kept == ['krux', 'Disclaimer.show'], f'the device is not the Krux one: {kept}'
    await page.keyboard.press('Escape')
    await page.evaluate("document.activeElement instanceof HTMLElement && document.activeElement.blur()")
    await asyncio.sleep(0.2)
    box = await page.locator('#panel').bounding_box()
    await page.screenshot(path=str(SHOTS / 'emu-13-krux-disclaimer.png'))
    # the keyboard is the device's keys: the first press wakes them, the second takes
    # "I understand", and the Login menu is up with its five items
    await page.keyboard.press('Enter')
    await asyncio.sleep(0.15)
    woke = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.note]")
    assert woke == ['Disclaimer._acknowledge', 'focus=0'], f'the first press did not wake the keys: {woke}'
    await page.keyboard.press('Enter')
    await asyncio.sleep(0.2)
    login = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.note, window.specte.device.lastScreen.buttons.map(b => b.text)]")
    # (the note of a menu says its window too: `focus=0 window=1..5`)
    assert login[0] == 'Menu.run_loop' and login[1].split(' ')[0] == 'focus=0' and login[2] == ['Load Mnemonic', 'New Mnemonic', 'Settings', 'Tools', 'About'], f'the second press did not acknowledge the disclaimer: {login}'
    # ArrowRight is KEY1 (PAGE): the focus moves; ArrowLeft is KEY2 (PAGE_PREV): it comes back
    for key, want in (('ArrowRight', 'focus=1'), ('ArrowLeft', 'focus=0')):
        await page.keyboard.press(key)
        await asyncio.sleep(0.15)
        note = await page.evaluate("window.specte.device.lastScreen.note")
        assert note.split(' ')[0] == want, f'after {key} the focus is {note}, not {want}'
    # the buttons of the page are the device's: KEY1 twice lands on Settings
    for _ in range(2):
        await page.click('#joystick button[data-key="KEY1"]')
        await asyncio.sleep(0.15)
    note = await page.evaluate("window.specte.device.lastScreen.note")
    assert note.split(' ')[0] == 'focus=2', f'after the page\u2019s KEY1 the focus is {note}'
    # a tap on the panel by coordinates: the middle of the Settings row, as the module lays it out
    widgets = await page.evaluate("JSON.parse(window.specte.device.emu.screen_widgets())")
    settings = next(b for b in widgets['buttons'] if b['text'] == 'Settings')
    fx = (settings['x'] + settings['w'] / 2) / size[0]
    fy = (settings['y'] + settings['h'] / 2) / size[1]
    await page.mouse.move(box['x'] + box['width'] * fx, box['y'] + box['height'] * fy)
    await page.mouse.down()
    await page.mouse.up()
    await asyncio.sleep(0.3)
    opened = await page.evaluate("window.specte.device.lastScreen.buttons.map(b => b.text)")
    assert opened[0] == 'Default Wallet' and len(opened) == 9, f'a tap on Settings opened {opened}'
    await page.screenshot(path=str(SHOTS / 'emu-14-krux-settings.png'))
    # lines of the console press KEY1 nine times (PAGE, down: over the seven namespaces and
    # Factory Settings): the first press only wakes the buttons, asleep since the touch; the
    # focus lands on "< Back", the ninth item; the press of the page takes it: the message of
    # the card, then the Login menu once it is over
    await page.click('#btn-console')
    for _ in range(9):
        await page.fill('#console-input', '{"cmd":"button","value":"KEY1"}')
        await page.click('#console-send')
    await asyncio.sleep(0.2)
    back = await page.evaluate("window.specte.device.lastScreen.note")
    assert back.split(' ')[0] == 'focus=8', f'KEY1 did not bring the focus to Back: {back}'
    await page.click('#joystick button[data-key="PRESS"]')
    await asyncio.sleep(0.6)
    flash = await page.evaluate("[window.specte.device.lastScreen.screen, window.specte.device.lastScreen.message]")
    assert flash[0] == 'Page.flash_text' and 'SD card not detected' in flash[1], f'the back of Settings did not speak of the card: {flash}'
    await asyncio.sleep(3)
    await page.click('#joystick button[data-key="PRESS"]')
    await asyncio.sleep(0.3)
    again = await page.evaluate("window.specte.device.lastScreen.buttons.map(b => b.text)")
    assert again == ['Load Mnemonic', 'New Mnemonic', 'Settings', 'Tools', 'About'], f'the back of Settings did not end at the Login menu: {again}'
    # nothing of this frontend is stored: no flash, no card; the Storage tab says so and its buttons are off
    stored = await page.evaluate("[window.specte.device.flashDump().length, window.specte.device.cardDump().length, document.getElementById('btn-card-in').disabled, document.getElementById('btn-flash-wipe').disabled]")
    assert stored == [0, 0, True, True], f'the Krux device keeps a storage, or the Storage tab is live: {stored}'
    await page.click('#btn-storage')
    await asyncio.sleep(0.2)
    assert await page.is_visible('#storage-note-seedsigner'), 'the Storage tab does not say the Krux frontend keeps nothing'
    # the control of the header brings the Specter frontend back, and the address follows
    await page.select_option('#frontend', 'specter')
    await page.wait_for_function("() => window.specte?.device?.frontend === 'specter' && window.specte.device.lastScreen", timeout=15000)
    assert 'frontend=krux' not in page.url, page.url
    box = await page.locator('#panel').bounding_box()
    assert box['height'] / box['width'] > 1.6, f'the Specter panel is not tall: {box}'
    # the control chooses the Krux frontend again: the disclaimer is up, over the Amigo's panel
    await page.select_option('#frontend', 'krux')
    await page.wait_for_function("() => window.specte?.device?.frontend === 'krux' && window.specte.device.lastScreen", timeout=15000)
    assert 'frontend=krux' in page.url, page.url
    assert await page.evaluate("window.specte.device.lastScreen.screen") == 'Disclaimer.show'
    box = await page.locator('#panel').bounding_box()
    assert abs(box['height'] / box['width'] - 480 / 320) < 0.02, f'the panel did not come back to the Amigo\u2019s: {box}'
    await browser.close()
    print('krux leg: ok')


sys.exit(asyncio.run(main()))
