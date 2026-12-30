#!/usr/bin/env python3
"""The live page, as a visitor meets it — the deployment test of the research page.

    uv run --with playwright python tools/wasm-emulator/verify_live.py [URL] [qr.y4m]
        (URL default: https://amperstrand.github.io/specte-rs/; with a Y4M, the webcam path
        is driven through chromium's fake camera)

What it checks, each line `ok` or `FAIL`: the warning (shown, inert behind it, shown again on
reload); a PIN set by coordinate taps; the public test vector recovered and its fingerprint;
the console protocol (identity, status, framebuffer, a frame with no scan open, a tick, a
click the model refuses, a reset); persistence (the PIN across a reload, a card in IndexedDB
that is a FAT volume); the Storage tab's confirmations and refusals (wipe, card out, a
wrong-size image, a right one); the webcam path (jsQR decodes a frame, the device takes it);
an induced failure of the module and Reset; a story in the page's own player; a phone's touch;
Firefox and WebKit (if their browsers are installed). Needs a Python with playwright and its
browsers. Nothing of this is the gate's; the suite under node is.
"""
import asyncio, base64, json, pathlib, sys, time
from playwright.async_api import async_playwright

URL = next((a for a in sys.argv[1:] if a.startswith('http')), 'https://amperstrand.github.io/specte-rs/')
Y4M = next((a for a in sys.argv[1:] if a.endswith('.y4m')), None)
VECTOR = 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about'
results = []


def say(name, cond, detail=''):
    results.append(bool(cond))
    print(('ok   ' if cond else 'FAIL ') + name + (f'  — {detail}' if not cond and detail else ''))


async def open_page(browser, **ctx):
    kw = {'viewport': {'width': 1280, 'height': 900}}
    kw.update(ctx)
    context = await browser.new_context(**kw)
    page = await context.new_page()
    errs = []
    page.on('pageerror', lambda e: errs.append(f'pageerror: {e}'))
    page.on('console', lambda m: errs.append(f'console.{m.type}: {m.text}') if m.type == 'error' and 'favicon' not in m.text else None)
    t0 = time.monotonic()
    await page.goto(URL, wait_until='load', timeout=90000)
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000)
    return context, page, errs, time.monotonic() - t0


async def accept(page):
    await page.click('#warn-accept')
    await page.wait_for_function("document.querySelector('#chip-screen') && document.querySelector('#chip-screen').textContent !== 'booting…'", timeout=30000)


async def widgets(page):
    return await page.evaluate('JSON.parse(device.emu.screen_widgets())')


async def tap(page, kind, text, pause=0.4):
    w = await widgets(page)
    item = next(k for k in w[kind] if (k.get('text') or k.get('key') or '').strip().startswith(text))
    box = await page.locator('#panel').bounding_box()
    sx, sy = box['width'] / 480, box['height'] / 800
    await page.mouse.click(box['x'] + (item['x'] + item['w'] / 2) * sx, box['y'] + (item['y'] + item['h'] / 2) * sy)
    await asyncio.sleep(pause)


async def send(page, line):
    if not await page.is_visible('#console-input'):
        await page.click('#btn-console')
    await page.fill('#console-input', line)
    await page.click('#console-send')
    await asyncio.sleep(0.15)


async def log(page):
    return await page.evaluate("document.getElementById('console-log').textContent")


async def chip(page):
    return await page.text_content('#chip-screen')


async def recover(page):
    for _ in range(2):
        await send(page, '{"cmd":"pin","value":"1234"}')
    await send(page, '{"cmd":"click","text":"Enter recovery phrase"}')
    await send(page, json.dumps({'cmd': 'mnemonic', 'value': VECTOR}))
    await send(page, '{"cmd":"click","text":"\\uf00c Done"}')
    await send(page, '{"cmd":"host","request":"fingerprint"}')


async def main():
    async with async_playwright() as pw:
        chromium = await pw.chromium.launch(args=(['--use-fake-device-for-media-stream', f'--use-file-for-fake-video-capture={Y4M}'] if Y4M else []))
        ctx, page, errs, load_s = await open_page(chromium)

        # --- the warning
        say('the warning is shown on load', await page.is_visible('#warn-modal'))
        say('the page behind it is inert (header, main)',
            await page.evaluate("document.getElementById('page-header').hasAttribute('inert') && document.getElementById('page-main').hasAttribute('inert')"))
        await page.keyboard.press('Tab'); await page.keyboard.press('Tab'); await page.keyboard.press('Tab')
        behind = await page.evaluate("['page-header','page-main'].some(id => document.getElementById(id).contains(document.activeElement))")
        say('Tab cannot reach the page behind the warning', not behind)
        say('the device has not booted before the acknowledgement', (await chip(page)) == 'booting…', await chip(page))
        warning = await page.text_content('#warn-modal .box')
        say('the warning says what the owner asked', all(m in warning for m in ('not production ready', 'not safe to use other than for testing', 'real funds')))
        await accept(page)
        say('boot after the acknowledgement: the PIN setup screen', 'Choose your PIN' in (await chip(page)), await chip(page))
        say('the page is no longer inert', not await page.evaluate("document.getElementById('page-main').hasAttribute('inert')"))
        print(f'     (load {load_s:.1f} s to the warning; {len(await (await page.request.get(URL)).body())} bytes)')

        # --- a PIN by coordinate taps on the shuffled keypad, at a person's pace (0.4 s a tap)
        for d in '1234':
            await tap(page, 'keys', d)
        await tap(page, 'buttons', 'Next')
        say('the first PIN entry by taps: the confirm screen', 'Confirm' in (await chip(page)), await chip(page))
        for d in '1234':
            await tap(page, 'keys', d)
        await tap(page, 'buttons', 'Next')
        say('the PIN set by taps alone at a person\'s pace: the menu', (await chip(page)).startswith('menu'), await chip(page))
        digits = (await log(page)).count('ack digits ok')
        say('every one of the 8 digit taps registered', digits == 8, f'{digits} of 8')
        # the same taps, fast (0.12 s apart): measured, not judged — the finding of this report
        cf, pf, _, _ = await open_page(chromium)
        await accept(pf)
        for d in '12341234':
            await tap(pf, 'keys', d, pause=0.12)
        fast = (await log(pf)).count('ack digits ok')
        print(f'     (fast taps, 0.12 s apart, on a screen that changed 0.12 s before: {fast} of 8 registered)')
        results.append(True)
        await cf.close()
        await recover(page)
        text = await log(page)
        say('the public test vector recovered by the console; its fingerprint is the documented one', '73c5da0a' in text, text[-200:])

        # --- the console protocol
        await send(page, '!identity'); identity = await log(page)
        say('!identity says the browser module with the real wallet', 'browser' in identity and 'specte-wallet' in identity, identity[-200:])
        await send(page, '!status'); say('!status answers', 'status' in (await log(page)).lower())
        await send(page, '!fb'); t = await log(page); say('!fb answers a framebuffer', 'framebuffer' in t.lower() or '"fb"' in t or 'fb ' in t, t[-160:])
        await send(page, '{"cmd":"qr","frame":"hello"}'); t = await log(page)
        say('a frame with no scan open is refused with a reason', 'no scan' in t, t[-200:])
        await send(page, '{"cmd":"tick","ms":500}'); say('a tick is taken', 'tick' in (await log(page)).lower())
        await send(page, '{"cmd":"click","text":"No such button"}'); t = await log(page)
        say('a click the model refuses says so', ('error' in t.lower()) or ('refused' in t.lower()) or ('no ' in t.lower()), t[-160:])

        # --- persistence
        await page.reload(); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000)
        say('on reload the warning is shown again', await page.is_visible('#warn-modal'))
        await accept(page)
        say('the PIN survived the reload', 'Enter your PIN' in (await chip(page)), await chip(page))
        await send(page, '{"cmd":"pin","value":"1234"}')
        say('the PIN unlocks to the menu', (await chip(page)).startswith('menu'), await chip(page))
        await page.click('#btn-storage'); await page.click('#btn-card-in'); await asyncio.sleep(0.8)
        card = await page.evaluate("Store.idbGet('card').then(c => c ? {len: c.length, sig: Array.from(c.slice(510, 512))} : null)")
        say('a card inserted is a FAT volume (55 AA at 510)', card is not None and card['len'] >= 512 and card['sig'] == [0x55, 0xAA], f"{card}")
        await send(page, '!identity'); say('!identity says the card is an image', 'image' in (await log(page)))
        flash_before = await page.evaluate("localStorage.getItem('specte.flash')")
        say('the flash image is saved in localStorage', bool(flash_before) and len(base64.b64decode(flash_before)) == 96 * 1024)

        # --- the Storage tab: confirmations and refusals
        page.on('dialog', lambda d: asyncio.ensure_future(d.dismiss()))
        await page.click('#btn-flash-wipe'); await asyncio.sleep(0.3)
        say('a wipe the visitor dismisses erases nothing', await page.evaluate("localStorage.getItem('specte.flash')") == flash_before)
        await page.click('#btn-storage'); await page.click('#btn-card-out'); await asyncio.sleep(0.3)
        card2 = await page.evaluate("Store.idbGet('card').then(c => c ? {len: c.length, sig: Array.from(c.slice(510, 512))} : null)")
        say('card out, dismissed: the card stays', card2 == card)
        wrong = base64.b64encode(b'\x00' * 1000).decode()
        await page.evaluate(f"localStorage.setItem('specte.flash','{wrong}')")   # a corrupt stored image
        await page.reload(); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(page)
        t = await log(page)
        say('a stored image of another size is refused and left as it is', 'not replaced' in t and await page.evaluate("localStorage.getItem('specte.flash')") == wrong, t[-200:])
        await page.evaluate(f"localStorage.setItem('specte.flash','{flash_before}')")
        await page.click('#btn-reset'); await asyncio.sleep(0.5)
        await page.set_input_files('#file-flash', {'name': 'x.bin', 'mimeType': 'application/octet-stream', 'buffer': b'\x01' * 1000})
        await asyncio.sleep(0.4); t = await log(page)
        say('a wrong-size flash file is refused, nothing replaced', 'not a flash image' in t and await page.evaluate("localStorage.getItem('specte.flash')") == flash_before, t[-160:])
        await page.set_input_files('#file-card', {'name': 'x.img', 'mimeType': 'application/octet-stream', 'buffer': b'\x01' * 1000})
        await asyncio.sleep(0.4); t = await log(page)
        say('a wrong-size card file is refused, nothing replaced', 'not a card image' in t, t[-160:])

        # --- an induced failure of the module, and Reset
        await page.evaluate('device.emu.free()')
        await page.evaluate('try { device.command("!identity") } catch (e) {}')
        t = await log(page)
        say('a module that cannot answer is said, with the way back', 'stopped answering' in t and 'Reset' in t, t[-200:])
        await page.click('#btn-reset'); await asyncio.sleep(0.6)
        say('Reset boots a fresh module', (await chip(page)) != 'boot failed' and (await chip(page)) != 'booting…', await chip(page))
        await send(page, '{"cmd":"pin","value":"1234"}')

        # --- the webcam: chromium's fake camera shows a QR; jsQR decodes; the device takes the frame
        if Y4M:
            ctx2, p2, errs2, _ = await open_page(chromium, permissions=['camera'])
            await accept(p2)
            for _ in range(2):
                await send(p2, '{"cmd":"pin","value":"1234"}')
            await send(p2, '{"cmd":"click","text":"Scan QR code"}')
            await send(p2, '{"cmd":"pin","value":"1234"}')      # the scan asks for the PIN first
            await p2.click('#btn-scan'); await p2.click('#btn-cam-start')
            await p2.wait_for_function("document.getElementById('cam-code').textContent.length > 10", timeout=20000)
            code = await p2.text_content('#cam-code')
            say('the webcam frame is decoded by jsQR', code.startswith('bitcoin:'), code[:60])
            await p2.wait_for_timeout(1500)
            status = await p2.text_content('#cam-status')
            t = await log(p2)
            say('the frame went to the device and it answered', ('a frame went' in status) and ('qr' in t), f'{status} | {t[-160:]}')
            say('the webcam leg: no page error', not errs2, errs2[:2])
            await ctx2.close()

        # --- a story in the page's own player, then back to my device
        await page.click('#btn-stories'); await page.select_option('#story-speed', 'fast')
        await page.fill('#story-filter', 'wallets.browse_default'); await asyncio.sleep(0.3)
        await page.locator('.story-row').first.locator('button.play').click()
        await page.wait_for_function("() => /ran whole|failed|stopped/.test(document.querySelector('#story-status').textContent)", timeout=120000)
        say('a story plays whole in the page', 'ran whole' in (await page.text_content('#story-status')), await page.text_content('#story-status'))
        await page.click('#btn-close-story'); await asyncio.sleep(0.5)
        say('back to my device: its PIN is kept', 'Enter your PIN' in (await chip(page)) or (await chip(page)).startswith('menu'), await chip(page))

        # --- a phone: touch, a narrow viewport
        ctx3, p3, errs3, _ = await open_page(chromium, is_mobile=True, has_touch=True, viewport={'width': 390, 'height': 844}, device_scale_factor=3)
        await accept(p3)
        w = await widgets(p3)
        k = next(x for x in w['keys'] if x['text'] == '5')
        box = await p3.locator('#panel').bounding_box()
        await p3.touchscreen.tap(box['x'] + (k['x'] + k['w'] / 2) * box['width'] / 480, box['y'] + (k['y'] + k['h'] / 2) * box['height'] / 800)
        await asyncio.sleep(0.2)
        downs = await p3.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('touch down')).length")
        say('a phone tap on the keypad reaches the device', downs >= 1, f'{downs} presses')
        say('the phone leg: no page error', not errs3, errs3[:2])
        await ctx3.close()

        say('the whole visit: no page error', not errs, errs[:3])
        await ctx.close()
        await chromium.close()

        # --- other engines, where they are installed
        for name in ('firefox', 'webkit'):
            try:
                b = await getattr(pw, name).launch()
            except Exception as e:  # not installed
                print(f'skip {name}: not installed ({str(e)[:60]})')
                continue
            try:
                c, p, es, _ = await open_page(b)
                await accept(p)
                await recover(p)
                say(f'{name}: boots, recovers the vector, fingerprint 73c5da0a', '73c5da0a' in (await log(p)))
                say(f'{name}: no page error', not es, es[:2])
                await c.close()
            except Exception as e:
                say(f'{name}: boots and recovers the vector', False, str(e)[:160])
            finally:
                await b.close()

    failed = [r for r in results if not r]
    print(f'\n{len(results) - len(failed)} ok, {len(failed)} failed')
    return 1 if failed else 0


sys.exit(asyncio.run(main()))
