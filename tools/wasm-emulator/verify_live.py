#!/usr/bin/env python3
"""The live page, as a visitor meets it — the deployment test of the research page.

    uv run --with playwright python tools/wasm-emulator/verify_live.py [URL] [qr.y4m] [--engine=NAME]
        (URL default: https://amperstrand.github.io/specte-rs/, or a packed .html of a branch, opened
        from file://; with a Y4M, the webcam path
        is driven through chromium's fake camera — the full chromium, not the headless
        shell, which has no camera: `channel="chromium"`. `--engine=firefox` or `--engine=webkit`
        runs that engine's leg alone, with no chromium: the leg a host has that engine for and
        nothing else — a job VM with WebKit's libraries and WebKit (#627); an engine named so is
        judged, and one that is not installed is a FAIL, where the sweep below skips it)

What it checks, each line `ok` or `FAIL`: the warning (shown, the page inert behind it,
shown again on reload) and the banner; a PIN set by coordinate taps at a person's pace, and
the same taps fast (measured); the public test vector recovered and its fingerprint; the
console protocol (identity, status, framebuffer, the screen, a frame with no scan open, a
tick, a click the model refuses, an unknown command); persistence (the PIN across a reload,
a card in IndexedDB that is a FAT volume); the Storage tab's confirmations and refusals
(wipe, card out, a wrong-size image, a corrupt stored image); an induced failure of the
module and Reset (the device boots again and still reports to the console); the webcam path
(jsQR decodes a frame, the scan takes it, the wallet verifies the address); the page's own
player (a story, two in a row, and back to the device the visitor had); a phone's touch, and the
device mode on it (the device alone on the screen in its frame, a touch inside the frame, the
tools as a sheet, the mode kept, the way back); the manifest and its icons served beside the
page (not from `file://`, where no browser reads a manifest);
Firefox and WebKit (if their browsers are installed); the storage of the page namespaced to its
address (#615: the keys the page had before are moved once, another tab's change of the stored
image is said visibly, and nothing is replaced under the visitor until they decide). Lines in
parentheses are measured, not judged. Needs a Python with playwright and its browsers. Nothing of this is the gate's;
the suite under node is.
"""
import asyncio, base64, json, pathlib, sys, time
from playwright.async_api import async_playwright

URL = next((a for a in sys.argv[1:] if a.startswith('http')), None) or next(
    (pathlib.Path(a).resolve().as_uri() for a in sys.argv[1:] if a.endswith('.html')),
    'https://amperstrand.github.io/specte-rs/')
LOCAL = URL.startswith('file:')     # a packed page of a branch, before it is deployed; its manifest cannot be read from file:// (the browser's rule), so that one error line is not the page's
Y4M = next((a for a in sys.argv[1:] if a.endswith('.y4m')), None)
VECTOR = 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about'
# one engine's leg alone (`--engine=firefox`, `--engine=webkit`), or the whole visit with the sweep
ENGINE = next((a.partition('=')[2] for a in sys.argv[1:] if a.startswith('--engine=')), None)
OTHER_ENGINES = ('firefox', 'webkit')
if ENGINE is not None and ENGINE not in OTHER_ENGINES:
    sys.exit(f'--engine takes one of {OTHER_ENGINES}, not {ENGINE!r}')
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
    # (a packed page opened from file:// cannot have its manifest read — the browser's own rule for the file scheme; its two lines, the CORS refusal and the failed fetch of that file, are not the page's error: any other line about a manifest is)
    page.on('console', lambda m: errs.append(f'console.{m.type}: {m.text}') if m.type == 'error' and 'favicon' not in (m.location or {}).get('url', '') and not (LOCAL and ('manifest.webmanifest' in (m.location or {}).get('url', '') or "Access to manifest at '" in m.text)) else None)
    t0 = time.monotonic()
    await page.goto(URL, wait_until='load', timeout=90000)
    await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000)
    return context, page, errs, time.monotonic() - t0


async def accept(page):
    t0 = time.monotonic()
    await page.click('#warn-accept')
    await page.wait_for_function("document.querySelector('#chip-screen') && document.querySelector('#chip-screen').textContent !== 'booting…'", timeout=30000)
    return time.monotonic() - t0


async def widgets(page):
    return await page.evaluate('JSON.parse(specte.device.emu.screen_widgets())')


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


FLASH_KEY = "specte.store.keys.flash"          # the page's own key (#615): read from the page, never written here


async def flash_get(page):
    return await page.evaluate(f"localStorage.getItem({FLASH_KEY})")


async def flash_set(page, b64):
    await page.evaluate("([k, v]) => localStorage.setItem(k, v)", [await page.evaluate(FLASH_KEY), b64])


async def b64_of(page, expr):
    """A Uint8Array the page holds (EXPR answers a promise of it), as base64; chunked: the card is MiB."""
    return await page.evaluate(
        "(e) => eval(e).then(c => { if (!c) return null; let s = ''; for (let i = 0; i < c.length; i += 0x8000)"
        " s += String.fromCharCode(...c.subarray(i, i + 0x8000)); return btoa(s); })", expr)


async def unlock(page, pin='1234'):
    await send(page, json.dumps({'cmd': 'pin', 'value': pin}))


async def counted(page, needle):
    """How many console lines carry the text; one the page counted as repeated, by its count."""
    return await page.evaluate(
        "(n) => [...document.querySelectorAll('#console-log .log-line')].filter(l => (l.dataset.text || l.textContent).includes(n))"
        ".reduce((a, l) => a + (Number(l.dataset.repeat) || 1), 0)", needle)


async def recover(page):
    for _ in range(2):
        await send(page, '{"cmd":"pin","value":"1234"}')
    await send(page, '{"cmd":"click","text":"Enter recovery phrase"}')
    await send(page, json.dumps({'cmd': 'mnemonic', 'value': VECTOR}))
    await send(page, '{"cmd":"click","text":"\\uf00c Done"}')
    await send(page, '{"cmd":"host","request":"fingerprint"}')


async def play_story(page, story_id):
    """One story in the page's own player at fast speed: how it ended and how long it took. Since
    #630 the player hides the list while a story's log is up: back to the list first (the story's
    device is not closed by it)."""
    before = await page.text_content('#story-status')
    if not await page.is_visible('#story-filter'):
        if not await page.is_visible('#btn-back-list'):
            await page.click('#hud-details'); await asyncio.sleep(0.3)   # the drawer stepped aside while the story played
        await page.click('#btn-back-list'); await asyncio.sleep(0.2)
    await page.fill('#story-filter', story_id); await asyncio.sleep(0.3)
    await page.locator('.story-row').first.locator('button.play').click()
    t0 = time.monotonic()
    await page.wait_for_function("(prev) => document.querySelector('#story-status').textContent !== prev", arg=before, timeout=30000)
    await page.wait_for_function("() => /ran whole|failed|stopped|broke/.test(document.querySelector('#story-status').textContent)", timeout=240000)
    return await page.text_content('#story-status'), time.monotonic() - t0


async def put_card_legacy(page, b64):
    """A card where the page kept it before #615: the database without the namespace, store blobs, key card."""
    await page.evaluate("""async (b64) => {
        const bin = atob(b64); const bytes = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        await new Promise((res, rej) => { const rq = indexedDB.open('specte-emu', 1);
          rq.onupgradeneeded = () => rq.result.createObjectStore('blobs');
          rq.onsuccess = () => { const db = rq.result; const tx = db.transaction('blobs', 'readwrite'); tx.objectStore('blobs').put(bytes, 'card');
            tx.oncomplete = () => { db.close(); res(); }; tx.onerror = () => rej(tx.error); };
          rq.onerror = () => rej(rq.error); }); }""", b64)


async def other_engine(pw, name):
    """The leg of an engine other than chromium: the page loads, boots, recovers the public vector and
    answers the fingerprint, with no page error; the load, the boot and the recovery timed. In the
    sweep (no `--engine`) an engine that is not installed is skipped; named by `--engine`, it is
    judged: a FAIL says so (#627)."""
    try:
        b = await getattr(pw, name).launch()
    except Exception as e:  # not installed
        if ENGINE:
            say(f'{name}: installed and launched', False, str(e)[:200])
        else:
            print(f'skip {name}: not installed ({str(e)[:60]})')
        return
    try:
        t0 = time.monotonic()
        c, p, es, loadx = await open_page(b)
        bootx = await accept(p)
        await recover(p)
        say(f'{name}: boots, recovers the vector, fingerprint 73c5da0a', '73c5da0a' in (await log(p)))
        say(f'{name}: no page error', not es, [e[:120] for e in es[:2]])
        print(f'     ({name}: load {loadx:.1f} s, boot {bootx:.1f} s, recovered in {time.monotonic() - t0:.1f} s)')
        await c.close()
    except Exception as e:
        say(f'{name}: boots and recovers the vector', False, str(e)[:160])
    finally:
        await b.close()


def verdict():
    failed = [r for r in results if not r]
    print(f'\n{len(results) - len(failed)} ok, {len(failed)} failed')
    return 1 if failed else 0


async def main():
    async with async_playwright() as pw:
        if ENGINE:
            await other_engine(pw, ENGINE)
            return verdict()
        channel = None
        if Y4M:
            try:
                chromium = await pw.chromium.launch(channel='chromium', args=['--use-fake-device-for-media-stream', f'--use-file-for-fake-video-capture={pathlib.Path(Y4M).resolve()}'])
                channel = 'chromium'
            except Exception as e:
                print(f'the full chromium is not installed ({str(e)[:80]}): the webcam path is skipped')
                chromium = await pw.chromium.launch()
        else:
            chromium = await pw.chromium.launch()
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
        say('the banner of the research build is on the page', await page.is_visible('#research-banner'))
        boot_s = await accept(page)
        say('boot after the acknowledgement: the PIN setup screen', 'Choose your PIN' in (await chip(page)), await chip(page))
        say('the page is no longer inert', not await page.evaluate("document.getElementById('page-main').hasAttribute('inert')"))
        size = pathlib.Path(URL[len('file:'):]).stat().st_size if LOCAL else len(await (await page.request.get(URL)).body())
        print(f'     (load {load_s:.1f} s to the warning; the page {size} bytes; boot {boot_s:.1f} s from the button to the first screen)')

        # --- a PIN by coordinate taps on the shuffled keypad, at a person's pace (0.4 s a tap)
        for d in '1234':
            await tap(page, 'keys', d)
        await tap(page, 'buttons', 'Next')
        say('the first PIN entry by taps: the confirm screen', 'Confirm' in (await chip(page)), await chip(page))
        for d in '1234':
            await tap(page, 'keys', d)
        await tap(page, 'buttons', 'Next')
        say('the PIN set by taps alone at a person\'s pace: the menu', (await chip(page)).startswith('menu'), await chip(page))
        digits = await counted(page, 'ack digits ok')
        say('every one of the 8 digit taps registered', digits == 8, f'{digits} of 8')
        # the same taps, fast (0.12 s apart): measured, not judged — the finding of #611
        cf, pf, _, _ = await open_page(chromium)
        await accept(pf)
        for d in '12341234':
            await tap(pf, 'keys', d, pause=0.12)
        fast = await counted(pf, 'ack digits ok')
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
        await send(page, '{"cmd":"screen"}'); say('{"cmd":"screen"} answers the screen', 'screen menu' in (await log(page))[-400:] or 'screen' in (await log(page))[-120:])
        await send(page, '{"cmd":"qr","frame":"hello"}'); t = await log(page)
        say('a frame with no scan open is refused with a reason', 'no scan' in t, t[-200:])
        await send(page, '{"cmd":"tick","ms":500}'); t = await log(page)
        say('a tick is answered: on this board the clock is the wall\'s, so a line does not step it', 'ack tick ERR' in t and 'clock' in t, t[-160:])
        await send(page, '{"cmd":"click","text":"No such button"}'); t = await log(page)
        say('a click the model refuses says so', 'ack click ERR' in t, t[-160:])
        await send(page, '{"cmd":"nosuchcmd"}'); say('an unknown command is refused by name', 'ack nosuchcmd ERR' in (await log(page)), (await log(page))[-160:])

        # --- persistence
        await page.reload(); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000)
        say('on reload the warning is shown again', await page.is_visible('#warn-modal'))
        await accept(page)
        say('the PIN survived the reload', 'Enter your PIN' in (await chip(page)), await chip(page))
        await send(page, '{"cmd":"pin","value":"1234"}')
        say('the PIN unlocks to the menu', (await chip(page)).startswith('menu'), await chip(page))
        await page.click('#btn-storage'); await page.click('#btn-card-in'); await asyncio.sleep(0.8)
        card = await page.evaluate("specte.store.idbGet('card').then(c => c ? {len: c.length, sig: Array.from(c.slice(510, 512))} : null)")
        say('a card inserted is a FAT volume (55 AA at 510)', card is not None and card['len'] >= 512 and card['sig'] == [0x55, 0xAA], f"{card}")
        await send(page, '!identity'); say('!identity says the card is an image', 'image' in (await log(page)))
        flash_before = await flash_get(page)
        say('the flash image is saved in localStorage under the key of this page', bool(flash_before) and len(base64.b64decode(flash_before)) == 96 * 1024)
        keys = await page.evaluate("[specte.store.keys.flash, specte.store.keys.settings, specte.store.keys.db]")
        page_dir = await page.evaluate("location.pathname.replace(/[^/]*$/, '')")   # as the page names its directory
        say('the keys are namespaced to the address of this page, and the key of the page before #615 holds nothing',
            keys[0] == 'specte:' + page_dir + 'flash' and keys[2] == 'specte-emu:' + page_dir
            and await page.evaluate("localStorage.getItem('specte.flash')") is None, f'{keys} for {page_dir}')
        say('the Storage tab names the keys of this page', 'specte:' + page_dir in (await page.text_content('#storage-keys')), await page.text_content('#storage-keys'))

        # --- the keys of the page before #615 (no namespace), moved once; the card taken (#615)
        cm, pm, _, _ = await open_page(chromium)
        card_b64 = await b64_of(page, "specte.store.idbGet('card')")
        await pm.add_init_script(f"localStorage.setItem('specte.flash', {json.dumps(flash_before)});"
                                 " localStorage.setItem('specte.settings', JSON.stringify({network: 'regtest', wallet: 'real'}));")
        await pm.reload(); await pm.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(pm)
        t = await log(pm)
        say('the image the page saved before #615 boots the device from the key of this page, and the old key is gone',
            'Enter your PIN' in (await chip(pm)) and await flash_get(pm) == flash_before
            and await pm.evaluate("localStorage.getItem('specte.flash')") is None and 'moved to the keys of this page' in t, f'{await chip(pm)} | {t[-200:]}')
        # the card: put where the page kept it before #615 (a database without the namespace) while this page is open, then reload
        await put_card_legacy(pm, card_b64)
        await pm.reload(); await pm.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(pm); await asyncio.sleep(0.5)
        moved = await b64_of(pm, "specte.store.idbGet('card')")
        dbs = await pm.evaluate("indexedDB.databases().then(l => l.map(d => d.name))")
        say('the card the page saved before #615 is taken into the database of this page, and the old database is gone',
            moved == card_b64 and dbs is not None and 'specte-emu' not in dbs and keys[2] in dbs, f'{None if moved is None else len(base64.b64decode(moved))} bytes; databases {dbs}')
        await cm.close()

        # --- another tab of this page changes the stored image (#615): said, and nothing replaced under the visitor
        await unlock(page)                   # the card above booted the device again: it asks for its PIN
        pb = await ctx.new_page()
        await pb.goto(URL, wait_until='load', timeout=90000); await pb.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(pb)
        await unlock(pb)
        say('a second tab of this page boots from the same stored image', (await chip(pb)).startswith('menu'), await chip(pb))
        pb.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        await pb.click('#btn-storage'); await pb.click('#btn-flash-wipe'); await asyncio.sleep(0.6)
        await page.wait_for_selector('#stored-changed:not(.hidden)', timeout=10000)
        say('a wipe in the other tab: this tab shows the notice, and its device is not replaced', await page.is_visible('#stored-changed')
            and (await chip(page)).startswith('menu'), f'{await chip(page)}')
        await send(page, '!status'); t = await log(page)
        say('the console says the stored image was changed by another tab, and the device here still answers', 'changed by another tab' in t and 'status' in t[-800:], f'{t.count("changed by another tab")} lines; tail {t[-160:]}')
        notice = await page.text_content('#stored-changed')
        say('the notice says what this tab keeps and what a reload takes', all(m in notice for m in ('keeps the device', 'Reload', 'other tab')), notice)
        await page.click('#stored-changed-keep'); await asyncio.sleep(0.2)
        say('Keep this tab: the notice goes, the device stays', not await page.is_visible('#stored-changed') and (await chip(page)).startswith('menu'))
        for _ in range(2):
            await send(pb, '{"cmd":"pin","value":"9999"}')
        await page.wait_for_selector('#stored-changed:not(.hidden)', timeout=10000)
        say('a PIN set in the other tab: the notice comes back here', await page.is_visible('#stored-changed'))
        await page.click('#stored-changed-reload'); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(page)
        await unlock(page, '9999')
        say("Reload takes the other tab's image: its PIN opens the menu here", (await chip(page)).startswith('menu'), await chip(page))
        await pb.close(); await asyncio.sleep(0.6)   # the device of this tab has saved what its unlock wrote
        await flash_set(page, flash_before)           # the image of this visit, under the page's key, with no device of this tab live over it
        await page.reload(); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(page); await unlock(page)
        say('back to the image of this visit: a reload boots it, its PIN opens the menu', (await chip(page)).startswith('menu'), await chip(page))
        errs.clear()                        # the reload ended the device of this tab: nothing of it is a page error
        await asyncio.sleep(0.6); flash_before = await flash_get(page)   # the image as it is now, its unlock written and saved

        # --- the Storage tab: confirmations and refusals
        page.on('dialog', lambda d: asyncio.ensure_future(d.dismiss()))
        await page.click('#btn-storage')     # the console line above put the Console tab in front
        await page.click('#btn-flash-wipe'); await asyncio.sleep(0.3)
        say('a wipe the visitor dismisses erases nothing', await flash_get(page) == flash_before)
        await page.click('#btn-storage'); await page.click('#btn-card-out'); await asyncio.sleep(0.3)
        card2 = await page.evaluate("specte.store.idbGet('card').then(c => c ? {len: c.length, sig: Array.from(c.slice(510, 512))} : null)")
        say('card out, dismissed: the card stays', card2 == card)
        wrong = base64.b64encode(b'\x00' * 1000).decode()
        await flash_set(page, wrong)        # a corrupt stored image
        await page.reload(); await page.wait_for_selector('#warn-modal:not(.hidden)', timeout=30000); await accept(page)
        t = await log(page)
        say('a stored image of another size is refused and left as it is', 'does not replace it' in t and await flash_get(page) == wrong, t[-200:])
        await flash_set(page, flash_before)
        await page.click('#btn-reset'); await asyncio.sleep(0.5)
        say('Reset boots the saved device again: the chip says its PIN screen', 'Enter your PIN' in (await chip(page)), await chip(page))
        await page.click('#btn-storage')
        await page.set_input_files('#file-flash', {'name': 'x.bin', 'mimeType': 'application/octet-stream', 'buffer': b'\x01' * 1000})
        await asyncio.sleep(0.4); t = await log(page)
        say('a wrong-size flash file is refused, nothing replaced', 'not a flash image' in t and await flash_get(page) == flash_before, t[-160:])
        await page.set_input_files('#file-card', {'name': 'x.img', 'mimeType': 'application/octet-stream', 'buffer': b'\x01' * 1000})
        await asyncio.sleep(0.4); t = await log(page)
        say('a wrong-size card file is refused, nothing replaced', 'not a card image' in t, t[-160:])

        # --- an induced failure of the module, and Reset
        await page.evaluate('specte.device.emu.free()')
        await page.evaluate('try { specte.device.command("!identity") } catch (e) {}')
        t = await log(page)
        say('a module that cannot answer is said, with the way back', 'stopped answering' in t and 'Reset' in t, t[-200:])
        await page.click('#btn-reset'); await asyncio.sleep(0.6)
        say('Reset boots a fresh module: the chip says its PIN screen, and the console says it booted', 'Enter your PIN' in (await chip(page)) and 'booted' in (await log(page)), f'{await chip(page)} | {(await log(page))[-120:]}')
        errs.clear()                        # the console error of the induced crash is the point of this section
        await send(page, '{"cmd":"pin","value":"1234"}')
        say('after the Reset the device answers the console again', 'ack pin ok' in (await log(page)), (await log(page))[-160:])

        # --- the webcam: chromium's fake camera shows a QR; jsQR decodes it; the scan takes it; the wallet answers
        if Y4M and channel:
            ctx2, p2, errs2, _ = await open_page(chromium, permissions=['camera'])
            await accept(p2)
            await recover(p2)
            await send(p2, '{"cmd":"click","text":"Scan QR code"}')
            say('the device opens its scan from the main menu', 'Scanning' in (await chip(p2)), await chip(p2))
            # every status the camera tab says from here on is kept by the page itself: which status
            # it shows when a driver looks is a matter of milliseconds (#613), and a host that carries
            # other builds looks late
            await p2.evaluate("window.__camStatusSeen = []; new MutationObserver(() => window.__camStatusSeen.push(document.getElementById('cam-status').textContent))"
                              ".observe(document.getElementById('cam-status'), {childList: true})")
            await p2.click('#btn-scan'); await p2.click('#btn-cam-start')
            await p2.wait_for_function("document.getElementById('cam-code').textContent.length > 10", timeout=20000)
            code = await p2.text_content('#cam-code')
            say('the webcam frame is decoded by jsQR', code.startswith('bitcoin:'), code[:60])
            await p2.wait_for_function("/ack qr ok/.test(document.getElementById('console-log').textContent)", timeout=15000)
            t = await log(p2); c2 = await chip(p2)
            say('the scan took the frame, and the wallet shows the address it verified', c2.startswith('wallet_address') and 'Default' in c2, f'{c2} | {t[-160:]}')
            # the code is still in view: 1.2 s after the scan took it, the page shows it again and the scan is over
            await asyncio.sleep(1.5)
            seen = set(await p2.evaluate('window.__camStatusSeen'))
            say('the camera status says the frame went and the code is whole, then of the next one that the device took none',
                'a frame went to the device (the code is whole)' in seen and 'the device took no frame: no scan' in seen, ' | '.join(sorted(seen)))
            say('the webcam leg: no page error', not errs2, [e[:120] for e in errs2[:2]])
            await ctx2.close()

        # --- the page's own player: a story, two in a row, and back to the device the visitor had
        mine = await chip(page)
        await page.click('#btn-stories'); await page.select_option('#story-speed', 'fast')
        status, story_s = await play_story(page, 'wallets.browse_default')
        say('a story plays whole in the page', 'ran whole' in status, status)
        print(f'     (wallets.browse_default, 27 steps, at fast: {story_s:.1f} s in the page)')
        status, _ = await play_story(page, 'crawl.038')
        say('a second story, the first one\'s device never closed in between, plays whole', 'ran whole' in status, status)
        if not await page.is_visible('#btn-close-story'):
            await page.click('#hud-details'); await asyncio.sleep(0.3)
        await page.click('#btn-close-story'); await asyncio.sleep(0.5)
        say('back to my device after two stories in a row: it is the device the visitor had', (await chip(page)) == mine, f'{await chip(page)} | was {mine}')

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
        # --- the device mode on the phone: the device alone on the screen, in its frame; a touch inside
        #     the frame reaches the device; the strip gives the tools and the way back; the mode is kept
        box0 = await p3.locator('#panel').bounding_box()
        say('the panel of a phone fills the width of the page', box0['width'] > 340, str(box0))
        await p3.click('#btn-device'); await asyncio.sleep(0.6)
        on = await p3.evaluate("document.body.classList.contains('device-mode') && document.getElementById('page-header').offsetParent === null")
        frame = await p3.locator('#device').bounding_box()
        panel = await p3.locator('#panel').bounding_box()
        say('the header\'s button puts the device mode on: no header, the device on the screen', bool(on) and frame['width'] > 300 and frame['x'] >= 0 and frame['y'] >= 0, f'{frame}')
        say('the panel keeps its ratio inside the frame of the device', abs(panel['height'] / panel['width'] - 800 / 480) < 0.01, str(panel))
        words = await p3.text_content('#research-banner')
        say('the warning of the research build stays on the strip of the device mode', 'never for real funds' in words, words[:80])
        typed = await p3.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('ack digits ok')).length")
        await p3.touchscreen.tap(panel['x'] + panel['width'] * 0.25, panel['y'] + panel['height'] * 0.535)
        await asyncio.sleep(0.3)
        typed2 = await p3.evaluate("[...document.querySelectorAll('#console-log .log-line')].filter(l => l.textContent.includes('ack digits ok')).length")
        say('a touch on the panel inside the frame reaches the device', typed2 == typed + 1, f'{typed} then {typed2}')
        await p3.click('#btn-device-tools'); await asyncio.sleep(0.4)
        say('the tools come as a sheet over the device', await p3.is_visible('#console-input') and await p3.evaluate("document.getElementById('drawer').classList.contains('open')"))
        await p3.click('#btn-drawer-close'); await asyncio.sleep(0.4)
        kept = await p3.evaluate("JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => k.endsWith('settings')))).device")
        say('the device mode is kept in the settings of the page', kept is True, str(kept))
        await p3.click('#btn-device-exit'); await asyncio.sleep(0.5)
        box1 = await p3.locator('#panel').bounding_box()
        say('the strip\'s button brings the page back, the panel where it stood', await p3.is_visible('#page-header') and abs(box1['width'] - box0['width']) < 1, f'{box0} {box1}')
        # --- the manifest and its icons, served beside the page: an app that stands alone, upright, saying what it is
        if not LOCAL:
            base = await p3.evaluate("location.pathname.replace(/[^/]*$/, '')")
            manifest = await p3.evaluate("(base) => fetch(base + 'manifest.webmanifest').then(r => r.ok ? r.json() : null)", base)
            icons = await p3.evaluate("(urls) => Promise.all(urls.map(u => fetch(u).then(r => [r.status, r.headers.get('content-type')])))", [base + n for n in ('icon-192.png', 'icon-512.png', 'apple-touch-icon.png')])
            say('the manifest is served beside the page: standalone, upright, a research build never for real funds', bool(manifest) and manifest['display'] == 'standalone' and manifest['orientation'] == 'portrait' and 'never for real funds' in manifest['name'], json.dumps(manifest)[:160] if manifest else 'no manifest')
            say('the icons of the manifest are served as PNGs', all(s == 200 and 'image/png' in (t or '') for s, t in icons), str(icons))
        say('the phone leg: no page error', not errs3, [e[:120] for e in errs3[:2]])
        await ctx3.close()

        say('the whole visit: no page error', not errs, [e[:120] for e in errs[:3]])
        await ctx.close()
        await chromium.close()

        # --- other engines, where they are installed
        for name in OTHER_ENGINES:
            await other_engine(pw, name)

    return verdict()


sys.exit(asyncio.run(main()))
