/**
 * specte in the browser: the device application of the board as a module, a panel of 480x800
 * pixels, a touch controller of mouse and finger events, a card and a flash the browser
 * keeps, and the stories replayed on the device. The device mode puts the device alone on the
 * screen in its frame (glass, board, case), asks the platform for its fullscreen, its
 * orientation lock and its wake lock, and keeps the mode in the settings.
 *
 * Bundled by esbuild (`npm run build:web`) into one IIFE with jsQR from npm, and inlined into
 * the page by `pack_emulator.py` after the glue of wasm-bindgen, which defines the global
 * `wasm_bindgen`. The device and the story runner are the typed ones of `../src`, shared with
 * the node harnesses; the device calls and the stories' expectations are the module's own.
 */
import { jsQR } from './jsqr.ts';
import { Device, keepsNothing, networkOf, type Frontend, type Persist, type Wallet } from '../src/device.ts';
import { isScreen, type Module, type QrCode, type WireEvent } from '../src/module.ts';
import { runStory, setupNetwork, setupVars, stepKind, type Story, type StoryFile, type StoryResult } from '../src/runner.ts';

const $ = <T extends HTMLElement = HTMLElement>(sel: string): T => {
  const el = document.querySelector<T>(sel);
  if (!el) throw new Error(`the page has no ${sel}`);
  return el;
};

/** The module of the board: the global the glue of wasm-bindgen defines, once initialized. */
const MOD: Module = wasm_bindgen;

/* ---------------------------------------------------------------- byte helpers */

function bytesToB64(bytes: Uint8Array): string {
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

function download(name: string, bytes: Uint8Array): void {
  const blob = new Blob([new Uint8Array(bytes)], { type: 'application/octet-stream' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* ------------------------------------------------------------------- storage */

interface Settings {
  network?: string;
  wallet?: string;
  /** Whether the side panel stood open at the last visit (a wide page keeps it as it was). */
  drawer?: boolean;
  /** Whether the page was left in the device mode: it comes up in it again. */
  device?: boolean;
}

function walletOf(name: string | undefined): Wallet {
  return name === 'recorded' ? 'recorded' : 'real';
}

function settingsOf(parsed: unknown): Settings {
  if (typeof parsed !== 'object' || parsed === null) return {};
  const o = parsed as Record<string, unknown>;
  return {
    network: typeof o['network'] === 'string' ? o['network'] : undefined,
    wallet: typeof o['wallet'] === 'string' ? o['wallet'] : undefined,
    drawer: typeof o['drawer'] === 'boolean' ? o['drawer'] : undefined,
    device: typeof o['device'] === 'boolean' ? o['device'] : undefined,
  };
}

/** The input element an event of a change or a key came from. */
function inputOf(e: Event): HTMLInputElement {
  if (!(e.target instanceof HTMLInputElement)) throw new Error('the event came from no input');
  return e.target;
}

let idb: IDBDatabase | null = null; // the database of the browser the card is kept in

/** The page's own place in the storage of its origin (#615). A project page shares its origin
 *  with every other project page of the account, and localStorage and IndexedDB know no page:
 *  every key is namespaced by the directory of the page's address, so a sibling page reads and
 *  writes nothing of this page's. `legacy` names what the page used before: read once at every
 *  boot, moved, and removed (`migrateLegacyKeys`, `takeLegacyCard`). */
const PAGE_DIR = location.pathname.replace(/[^/]*$/, ''); // the directory of the page, with its slash
const KEYS = {
  flash: `specte:${PAGE_DIR}flash`,
  settings: `specte:${PAGE_DIR}settings`,
  db: `specte-emu:${PAGE_DIR}`,
  legacyFlash: 'specte.flash',
  legacySettings: 'specte.settings',
  legacyDb: 'specte-emu',
};

const Store = {
  keys: KEYS,
  async open(): Promise<IDBDatabase> {
    if (idb) return idb;
    idb = await new Promise<IDBDatabase>((res, rej) => {
      const rq = indexedDB.open(KEYS.db, 1);
      rq.onupgradeneeded = () => rq.result.createObjectStore('blobs');
      rq.onsuccess = () => res(rq.result);
      rq.onerror = () => rej(rq.error);
    });
    return idb;
  },
  /** The flash and the settings as the page kept them before #615, without the namespace: what
   *  the page's own key lacks is taken from the old one, and the old key goes — the origin is
   *  shared, and the old place is not this page's. Said once on the console when it ran. */
  migrateLegacyKeys(): void {
    const pairs = [
      [KEYS.flash, KEYS.legacyFlash, 'the saved device image'],
      [KEYS.settings, KEYS.legacySettings, 'the settings'],
    ] as const;
    for (const [key, legacy, what] of pairs) {
      const old = localStorage.getItem(legacy);
      if (old === null) continue;
      if (localStorage.getItem(key) === null) localStorage.setItem(key, old);
      localStorage.removeItem(legacy);
      logEvent({ event: 'storage', said: what + ' moved to the keys of this page (' + key + ')' });
    }
  },
  /** The card as the page kept it before #615, in the database without the namespace: taken
   *  into the page's own database when it has none, and the old database deleted. Where another
   *  tab still holds the old database open the deletion waits for the next boot. */
  async takeLegacyCard(): Promise<void> {
    if (indexedDB.databases) {
      // where the browser can say: nothing to open where the old database is not (opening it
      // would make an empty one)
      const names = (await indexedDB.databases()).map((d) => d.name);
      if (!names.includes(KEYS.legacyDb)) return;
    }
    const legacy = await new Promise<IDBDatabase | null>((res) => {
      const rq = indexedDB.open(KEYS.legacyDb, 1);
      rq.onsuccess = () => res(rq.result);
      rq.onerror = () => res(null);
      rq.onblocked = () => res(null);
    });
    if (!legacy) return;
    let taken: Uint8Array | null = null;
    if (legacy.objectStoreNames.contains('blobs')) {
      taken = await new Promise<Uint8Array | null>((res) => {
        const rq = legacy.transaction('blobs', 'readonly').objectStore('blobs').get('card');
        rq.onsuccess = () => res(rq.result instanceof Uint8Array ? new Uint8Array(rq.result) : null);
        rq.onerror = () => res(null);
      });
    }
    legacy.close();
    if (taken && (await this.idbGet('card')) === null) {
      await this.idbPut('card', taken);
      logEvent({ event: 'storage', said: 'the saved card moved to the database of this page (' + KEYS.db + ')' });
    }
    await new Promise<void>((res) => {
      const rq = indexedDB.deleteDatabase(KEYS.legacyDb);
      rq.onsuccess = () => res();
      rq.onerror = () => res();
      rq.onblocked = () => {
        console.warn('the card image of the page before its keys were namespaced is still open in another tab: it is removed at the next boot');
        res();
      };
    });
  },
  async idbGet(key: string): Promise<Uint8Array | null> {
    const db = await this.open();
    return new Promise<Uint8Array | null>((res, rej) => {
      const tx = db.transaction('blobs', 'readonly');
      const rq = tx.objectStore('blobs').get(key);
      rq.onsuccess = () => res(rq.result instanceof Uint8Array ? new Uint8Array(rq.result) : null); // the copy is the device's to write
      rq.onerror = () => rej(rq.error);
    });
  },
  async idbPut(key: string, value: Uint8Array): Promise<void> {
    const db = await this.open();
    return new Promise<void>((res, rej) => {
      const tx = db.transaction('blobs', 'readwrite');
      tx.objectStore('blobs').put(value, key);
      tx.oncomplete = () => res();
      tx.onerror = () => rej(tx.error);
    });
  },
  settings(): Settings {
    try {
      const parsed: unknown = JSON.parse(localStorage.getItem(KEYS.settings) || '{}');
      return settingsOf(parsed);
    } catch {
      return {};
    }
  },
  saveSettings(s: Settings): void {
    localStorage.setItem(KEYS.settings, JSON.stringify(s));
  },
  flashB64(): string | null {
    return localStorage.getItem(KEYS.flash);
  },
  saveFlashB64(b64: string): boolean {
    try {
      localStorage.setItem(KEYS.flash, b64);
      return true;
    } catch (e) {
      logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'the flash image could not be saved in this browser (' + (e instanceof Error ? e.name : String(e)) + '): what the device writes now lives in its memory only' });
      return false;
    }
  },
  clearFlash(): void {
    localStorage.removeItem(KEYS.flash);
  },
};

/* -------------------------------------------------------------------- devices */

let device: Device | null = null; // the device of the page (the one the canvas shows)
let storyDevice: Device | null = null; // the device a story runs on, while a story runs
let mainDeviceKeep: Device | null = null;

/* -------------------------------------------------------------------- the handle */

/**
 * The page's one handle on `window`, for the console of a visitor and the page's deployment
 * test (`verify_live.py`): the bundle is one IIFE, so nothing of the page is global unless it
 * is put here. The classic page had `device` and `Store` as globals by the accident of a
 * classic script, and the driver reads them — the screen's widgets to tap by, the module freed
 * to induce its failure, the card as the browser keeps it. Here they are one named handle:
 * `device` is read live (the page replaces its device on a Reset), `store` is the flash, the
 * card and the settings as the browser keeps them. Nothing else of the page is reachable.
 */
interface SpecteHandle {
  readonly device: Device | null;
  readonly store: typeof Store;
}

declare global {
  interface Window {
    specte?: SpecteHandle;
  }
}

window.specte = {
  get device(): Device | null {
    return device;
  },
  store: Store,
};

/** A call into the module from a listener: a trap is said by the device, and the listener ends;
 *  the board's light goes out with it. */
function guard(fn: () => void): void {
  try {
    fn();
  } catch {
    // said already: the device stopped answering
    lightOut();
  }
}

/** The board's light goes out when the device stops answering: Reset brings it back. */
function lightOut(): void {
  document.getElementById('led')?.classList.remove('on');
}

function theDevice(): Device {
  if (!device) throw new Error('no device is shown');
  return device;
}

function showDevice(d: Device): void {
  const old = device;
  device = d;
  if (old && old !== d && old !== mainDeviceKeep) old.free();
  PanelView.bind($<HTMLCanvasElement>('#panel'));
  // the panel takes the frontend's shape: 480 by 800, or the SeedSigner frontend's 240 by 240
  document.body.classList.toggle('frontend-seedsigner', d.frontend === 'seedsigner');
  document.body.classList.toggle('frontend-krux', d.frontend === 'krux');
  applyFrontend(d.frontend);
  fitDevice(); // the frame of the device mode is the frontend's too
  d.ctx = PanelView.surface(d.width, d.height);
  d.onFrame = () => PanelView.blit();
  d.render();
  const led = document.getElementById('led');
  if (led) led.classList.add('on'); // the board's light: on while the device answers
}

/** What the page shows for the frontend that is up. The SeedSigner frontend has the joystick
 *  and the three buttons of its device beside the panel (the keyboard is the joystick too), no
 *  keystore and no card (the buttons of the Storage tab are the Specter device's, and off),
 *  and the stories of `spec/stories` are the Specter frontend's. */
function applyFrontend(frontend: Frontend): void {
  // the SeedSigner and Krux frontends: the same off-limits, and the same buttons serve the Krux
  // device (its three buttons are the press and two keys of the console)
  const seedsigner = keepsNothing(frontend);
  const joystick = document.getElementById('joystick');
  if (joystick) joystick.hidden = !seedsigner;
  const stories = $<HTMLButtonElement>('#btn-stories');
  stories.disabled = seedsigner;
  stories.title = seedsigner ? "the stories are the Specter-DIY frontend's: choose Specter-DIY to play them" : '';
  const note = document.getElementById('storage-note-seedsigner');
  if (note) note.hidden = !seedsigner;
  // the stories are the Specter frontend's: the list says so, and nothing in it plays
  const storiesOffNote = document.getElementById('stories-off-note');
  if (storiesOffNote) storiesOffNote.hidden = !seedsigner;
  $<HTMLButtonElement>('#btn-play-all').disabled = seedsigner;
  for (const play of document.querySelectorAll<HTMLButtonElement>('.story-row button.play')) play.disabled = seedsigner;
  for (const id of ['btn-card-in', 'btn-card-out', 'btn-card-save', 'btn-flash-save', 'btn-flash-wipe', 'file-flash', 'file-card']) {
    const el = document.getElementById(id);
    if (el) (el as HTMLButtonElement | HTMLInputElement).disabled = seedsigner;
  }
}

/** The frontend the page boots the device into: `seedsigner` where the address says so
 *  (`?frontend=seedsigner`, kept by the control of the header), else the Specter-DIY frontend,
 *  as the page always did. */
function pageFrontend(): Frontend {
  const said = new URLSearchParams(window.location.search).get('frontend');
  return said === 'seedsigner' || said === 'krux' ? said : 'specter';
}

/** A vibration, where the device the page runs on has an actuator (the browsers of Android;
 *  an iPhone has none for a page): the click of a tactile switch of the board. Short, and
 *  only on a press of a button of the device — the panel of the real device gives none. */
function click(): void {
  try {
    navigator.vibrate(8);
  } catch {
    // refused: nothing to feel
  }
}

/** A press of a button of the SeedSigner device — the joystick, the three buttons beside it —
 *  as the console's `{"cmd":"button","value":"UP"}` gives it. */
function pressButton(key: string): void {
  click();
  guard(() => theDevice().command(JSON.stringify({ cmd: 'button', value: key })));
}

/** A start-over of the device of the page by hand — the header's Reset and the RESET button
 *  of the board in the device mode: the device boots again, its storage stays. */
function rebootDevice(): void {
  click();
  if (storyRun) storyRun.stop = true;
  closeStoryDevice();
  startOver(makeMainDevice());
}

/** The button of the device a key of the keyboard presses, as the window's keyboard does
 *  (`specte_model::input` names the same codes): the arrows, Enter or Space as the press, 1, 2
 *  and 3 as KEY1, KEY2 and KEY3; `null` for any other key. */
function windowKey(k: string): string | null {
  switch (k) {
    case 'ArrowUp': return 'UP';
    case 'ArrowDown': return 'DOWN';
    case 'ArrowLeft': return 'LEFT';
    case 'ArrowRight': return 'RIGHT';
    case 'Enter': case ' ': return 'PRESS';
    case '1': return 'KEY1';
    case '2': return 'KEY2';
    case '3': return 'KEY3';
    default: return null;
  }
}

/** The key of the Amigo a key of the keyboard presses: Enter, Space, Up or Down are PRESS,
 *  Right or 1 is KEY1 (PAGE), Left or 2 is KEY2 (PAGE_PREV); `null` for any other key. The
 *  device has three keys and no joystick, and the first press of a key wakes them, as on the
 *  device (the panel has a touch). */
function kruxKey(k: string): string | null {
  switch (k) {
    case 'ArrowUp': case 'ArrowDown': case 'Enter': case ' ': return 'PRESS';
    case 'ArrowRight': case '1': return 'KEY1';
    case 'ArrowLeft': case '2': return 'KEY2';
    default: return null;
  }
}

/** The device of the page, as its first boot shows it: its events reach the console and the
 *  chip. Every start-over goes through here — Reset, a wipe, a reboot with other settings, a
 *  card image loaded, the way back from a story (#613). */
function showMain(d: Device, booted: boolean): void {
  d.onEvent = logEvent;
  showDevice(d);
  if (d.lastScreen) logEvent(d.lastScreen);
  if (booted) logEvent({ event: 'identity', board: 'browser', network: d.network, wallet: d.wallet, frontend: d.frontend, note: 'booted' });
}

/** A start-over of the device of the page. While a story runs, the story returns to the new
 *  device now, never to the one before the start-over: after a wipe, that one still held the
 *  keystore it was told to erase, and would have written it back (#613). */
function startOver(d: Device): void {
  if (storyDevice) {
    if (mainDeviceKeep && mainDeviceKeep !== d) mainDeviceKeep.free();
    mainDeviceKeep = d;
  }
  showMain(d, true);
}

/** The flash image the browser saved: `null` when none, its bytes when it is the board's, and
 * `'wrong'` when it is of another size — then it is neither booted from nor replaced: the
 * visitor is told, and wipe or load in the Storage tab decides. */
function storedFlash(): Uint8Array | null | 'wrong' {
  const b64 = Store.flashB64();
  if (!b64) return null;
  let bytes: Uint8Array;
  try {
    bytes = b64ToBytes(b64);
  } catch {
    bytes = new Uint8Array(0);
  }
  if (bytes.length === MOD.flash_size()) return bytes;
  logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'the saved flash image is ' + bytes.length + ' bytes, not the ' + MOD.flash_size() + ' of the board: the device does not use it and does not replace it — wipe it in the Storage tab, or load an image of the right size' });
  return 'wrong';
}

function emptyFlash(): Uint8Array {
  return new Uint8Array(MOD.flash_size()).fill(0xff);
}

function bytesOrNull(b64: string | null): Uint8Array | null {
  return b64 ? b64ToBytes(b64) : null;
}

/** The device of the page: the network and the wallet of the settings, the flash the browser
 * saved, and the card when it saved one. */
function makeMainDevice(card: Uint8Array | null = null): Device {
  const settings = Store.settings();
  // in the SeedSigner frontend (`?frontend=seedsigner`) the device has no keystore and no card
  // and nothing is kept: the browser's flash and card stay as they are, for the Specter device
  const frontend = pageFrontend();
  if (keepsNothing(frontend)) {
    return new Device(MOD, {
      name: 'my device',
      network: networkOf(settings.network),
      wallet: walletOf(settings.wallet),
      frontend,
      flash: null,
      card: null,
      persist: null,
    });
  }
  const flash = storedFlash();
  const persist: Persist = {
    saveFlash: (d) => {
      Store.saveFlashB64(bytesToB64(d.flashDump()));
    },
    saveCard: async (d) => {
      try {
        await Store.idbPut('card', d.cardDump());
      } catch (e) {
        console.warn('card save failed', e);
      }
    },
  };
  return new Device(MOD, {
    name: 'my device',
    network: networkOf(settings.network),
    wallet: walletOf(settings.wallet),
    flash: flash === 'wrong' ? null : (flash ?? emptyFlash()),
    card,
    persist: flash === 'wrong' ? null : persist, // nothing is saved over an image the page could not read
  });
}

/** Boots the main device with the card the browser saved, as the board would boot with it — the
 *  card the page saved before its keys were namespaced taken first (#615). */
async function bootFromStore(): Promise<Device> {
  await Store.takeLegacyCard();
  const card = await Store.idbGet('card');
  const whole = card !== null && card.length >= 512 && card.length % 512 === 0 && card.length <= MOD.card_max_bytes();
  return makeMainDevice(whole && card ? card : null);
}

/* --------------------------------------------------------------- the device mode */

/** The frame of each device in the pixels of its panel: what the device mode draws around the
 *  panel — the glass and the strip of the board under it, with the RESET button and the power
 *  light of an STM32F469I-DISCO; the case of a SeedSigner with the joystick and the three
 *  buttons of the Waveshare HAT under the screen — and the ratio the frame keeps. The page's
 *  style places the panel and the controls by the same numbers (`--disco-*`, `--pill-*`). */
const FRAMES: Record<Frontend, { w: number; h: number }> = {
  specter: { w: 532, h: 956 }, // 480x800 in a bezel of 26, over a strip of 104
  seedsigner: { w: 268, h: 408 }, // 240x240 in a bezel of 14, over the controls' 140
  krux: { w: 348, h: 648 }, // the Amigo's 320x480 in a bezel of 14, over the controls' 140
};

function deviceModeOn(): boolean {
  return document.body.classList.contains('device-mode');
}

/** Sizes the frame of the device mode to the stage: the largest the stage holds at the
 *  frame's ratio, so the device stands in the middle of the screen and nothing of it is cut.
 *  The panel, the board's strip and the controls are placed in it by percentages of its box. */
function fitDevice(): void {
  if (!deviceModeOn()) return;
  const frame = FRAMES[device?.frontend ?? pageFrontend()];
  const stage = $('#stage');
  const r = stage.getBoundingClientRect();
  const cs = getComputedStyle(stage);
  const availW = r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const availH = r.height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const s = Math.max(0, Math.min(availW / frame.w, availH / frame.h));
  const box = $('#device');
  box.style.width = Math.floor(frame.w * s) + 'px';
  box.style.height = Math.floor(frame.h * s) + 'px';
  // the few things of the frame sized in em (the board's RESET button, its label and its light,
  // the label on the glass) follow the scale of the device: a frame as short as a phone held
  // sideways keeps them inside its strip
  box.style.fontSize = (14 * s).toFixed(2) + 'px';
}

/** The page is a sheet's — the drawer comes from the bottom — on a narrow screen and at any
 *  width in the device mode. The body carries the class the style reads; this keeps it true
 *  as the window and the mode change. */
const NARROW = window.matchMedia('(max-width: 1000px)');
function syncSheet(): void {
  document.body.classList.toggle('sheet', deviceModeOn() || NARROW.matches);
}

/** The Fullscreen API of the browser, where it has one: the whole document, so that the sheet
 *  of the drawer still comes over the device. An iPhone's Safari has none for a page, and a
 *  browser may refuse the request — with a rejected promise, or with a throw of the call
 *  itself: the device mode fills the page's viewport there. */
async function goFullscreen(): Promise<void> {
  if (!document.documentElement.requestFullscreen || document.fullscreenElement) return;
  try {
    await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
  } catch {
    return; // not this browser's, or refused: the device mode stands in the page's viewport
  }
  await lockPortrait();
}

/** The device stands upright where the browser can lock the orientation — only in a fullscreen
 *  document, and only on Android's browsers; the rest turn with the phone, and the style's
 *  one line asks for it to be turned back. */
async function lockPortrait(): Promise<void> {
  try {
    await screen.orientation.lock('portrait');
  } catch {
    // not granted here: nothing to lock
  }
}

function leaveFullscreen(): void {
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
}

/** The Screen Wake Lock: while the device mode is up the screen is held awake, as a device's
 *  panel stays lit while it is used. A browser releases the lock when the page is hidden;
 *  it is asked for again when the page is seen. Where there is no API (an old browser) or the
 *  browser refuses, nothing is held. A request takes a moment to answer, and the mode may be
 *  left in it: every request carries the number of the hold it was asked for, and a sentinel
 *  that arrives for a hold that is over is released at once — nothing is held outside the mode,
 *  and two asks never hold two sentinels. */
let wakeLock: WakeLockSentinel | null = null;
let wakeHold = 0; // the number of the hold in course: a leave, or a new ask, moves it on
async function holdScreenAwake(hold: boolean): Promise<void> {
  const holdNo = ++wakeHold;
  const held = wakeLock;
  wakeLock = null;
  if (held) {
    try {
      await held.release();
    } catch {
      // released already (the page was hidden)
    }
    if (holdNo !== wakeHold) return; // asked again while this one was releasing: the newer ask owns the lock
  }
  if (!hold || !('wakeLock' in navigator)) return;
  try {
    const sentinel = await navigator.wakeLock.request('screen');
    if (holdNo !== wakeHold) {
      // the mode was left, or asked again, while the browser made up its mind
      await sentinel.release().catch(() => {});
      return;
    }
    wakeLock = sentinel;
    sentinel.addEventListener('release', () => {
      if (wakeLock === sentinel) wakeLock = null;
    });
  } catch {
    // refused or unsupported: the screen dims as the device's would
  }
}

/** Puts the device mode on or off. On, the header steps aside, the frame of the device takes
 *  the stage and the choice is kept — the page comes up in the mode it was left in. Entered by
 *  a gesture (the header's button), the browser's bars go too where the API is; entered at a
 *  load, nothing is asked of the browser — a request of fullscreen needs a gesture. Off, by
 *  the strip's button, by Esc or by the browser's own way out of fullscreen (below), the page
 *  is the page again. */
function setDeviceMode(on: boolean, byGesture: boolean): void {
  document.body.classList.toggle('device-mode', on);
  const settings = Store.settings();
  settings.device = on;
  Store.saveSettings(settings);
  $<HTMLButtonElement>('#btn-device').setAttribute('aria-pressed', String(on));
  syncSheet();
  syncDeviceControls();
  if (on) {
    fitDevice();
    if (byGesture) void goFullscreen();
    void holdScreenAwake(true);
  } else {
    leaveFullscreen();
    void holdScreenAwake(false);
    const box = $('#device');
    box.style.width = '';
    box.style.height = '';
    box.style.fontSize = '';
  }
  device?.render(); // the panel's backing store follows its new size
}

/** What the strip of the device mode offers: the way to the whole screen only where the
 *  browser has the Fullscreen API and the page is not in it already. */
function syncDeviceControls(): void {
  const can = !!document.documentElement.requestFullscreen && !document.fullscreenElement;
  $<HTMLButtonElement>('#btn-device-fullscreen').hidden = !can;
}

/* ----------------------------------------------------------- installing the page */

/** The event a browser that installs web apps fires when the page could be installed. The DOM
 *  has no type for it: `prompt()` shows the browser's own prompt, `userChoice` says what the
 *  visitor answered. Safari and Firefox fire none: their visitor adds the page from the menu
 *  of the browser, as the Help tab says. */
interface InstallPrompt extends Event {
  prompt(): Promise<void>;
  readonly userChoice: Promise<{ outcome: string }>;
}

let installPrompt: InstallPrompt | null = null;

function wireInstall(): void {
  const button = $<HTMLButtonElement>('#btn-install');
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault(); // the browser's own mini-infobar waits for the page's button
    installPrompt = e as InstallPrompt;
    button.hidden = false;
  });
  button.addEventListener('click', () => {
    const p = installPrompt;
    installPrompt = null;
    button.hidden = true;
    if (p) void p.prompt().catch(() => {});
  });
  window.addEventListener('appinstalled', () => {
    installPrompt = null;
    button.hidden = true;
    logEvent({ event: 'install', said: 'the page was installed as an app: it opens with no bar of the browser around it' });
  });
}

/* ----------------------------------------------------------------- console UI */

const MAX_LOG = 400;
let logRaw = false;

function describeEvent(ev: WireEvent): string {
  if (isScreen(ev)) {
    const parts = ['screen', ev.template || ev.screen || ''];
    if (ev.title) parts.push(JSON.stringify(ev.title));
    if (ev.popup) parts.push('(popup)');
    return parts.join(' ');
  }
  const text = (key: string): string => (typeof ev[key] === 'string' ? ev[key] : '');
  switch (ev.event) {
    case 'ack': {
      let s = `ack ${text('cmd')} ${ev['ok'] === true ? 'ok' : 'ERR'}`;
      if (ev['ok'] !== true && text('error')) s += ` — ${text('error')}`;
      if (typeof ev['part'] === 'number' && typeof ev['of'] === 'number') s += ` (${ev['part']}/${ev['of']})`;
      if (text('refused')) s += ` refused: ${text('refused')}`;
      return s;
    }
    case 'host':
      return `host answer: ${JSON.stringify(ev['result'])}`;
    case 'pointer':
      return `touch ${text('phase')} (${String(ev['x'])},${String(ev['y'])})${ev['tap'] ? ' tap' : ''}`;
    case 'identity':
      return 'identity: ' + JSON.stringify(ev);
    case 'status':
      return 'status: ' + JSON.stringify(ev);
    case 'card':
      return `card: ${text('hex') || text('error')}`;
    default:
      return `${ev.event}: ${JSON.stringify(ev).slice(0, 160)}`;
  }
}

function evClass(ev: WireEvent): string {
  switch (ev.event) {
    case 'screen':
      return 'log-screen';
    case 'ack':
      return ev['ok'] === true ? 'log-ack' : 'log-err';
    case 'host':
      return 'log-host';
    case 'pointer':
      return 'log-pointer';
    default:
      return 'log-other';
  }
}

function logEvent(ev: WireEvent): void {
  const box = document.querySelector<HTMLElement>('#console-log');
  if (!box) return;
  const text = logRaw ? JSON.stringify(ev) : describeEvent(ev);
  const last = box.lastElementChild;
  let line = last instanceof HTMLElement ? last : null;
  if (line && line.dataset['text'] === text) {
    // a line that repeats the last one is counted on it, not repeated: a code the camera keeps
    // in view is shown to the device again and again, and the device refuses it every time but
    // the first; one line with its count says all of them (#613)
    line.dataset['repeat'] = String((Number(line.dataset['repeat']) || 1) + 1);
    line.textContent = text + ' ×' + line.dataset['repeat'];
  } else {
    line = document.createElement('div');
    line.className = 'log-line ' + evClass(ev);
    line.textContent = text;
    line.dataset['text'] = text;
    line.title = JSON.stringify(ev).slice(0, 2000);
    box.appendChild(line);
    while (box.children.length > MAX_LOG) box.removeChild(box.firstChild as Node);
  }
  box.scrollTop = box.scrollHeight;
  const chip = document.querySelector<HTMLElement>('#chip-screen');
  if (chip && isScreen(ev)) {
    chip.textContent = (ev.template || ev.screen || '') + (ev.title ? ' · ' + ev.title : '');
  }
}

/* ------------------------------------------------------------------ the panel */

/** The panel canvas of the page (one canvas, whatever device it shows): the device draws its
 * 480×800 frame on an offscreen canvas, and the page puts that on the panel at the size the
 * page gives it, on a backing store as fine as the display is — a crisp panel on a hi-dpi
 * screen, and no pass over the pixels in JS: the module hands them as the canvas takes them. */
const PanelView: {
  canvas: HTMLCanvasElement | null;
  ctx: CanvasRenderingContext2D | null;
  off: HTMLCanvasElement | null;
  offCtx: CanvasRenderingContext2D | null;
  bind(canvas: HTMLCanvasElement): void;
  surface(width: number, height: number): CanvasRenderingContext2D;
  blit(): void;
} = {
  canvas: null,
  ctx: null,
  off: null,
  offCtx: null,
  bind(canvas: HTMLCanvasElement): void {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
  },
  /** The surface a device draws on, the size of its panel (480×800, or 240×240 for the
   *  SeedSigner frontend): one offscreen canvas, made again when the size changes. */
  surface(width: number, height: number): CanvasRenderingContext2D {
    if (!this.off || !this.offCtx) {
      this.off = document.createElement('canvas');
      this.off.width = width;
      this.off.height = height;
      const c = this.off.getContext('2d');
      if (!c) throw new Error('the page has no 2d context for the surface of the panel');
      this.offCtx = c;
    } else if (this.off.width !== width || this.off.height !== height) {
      this.off.width = width;
      this.off.height = height;
    }
    return this.offCtx;
  },
  blit(): void {
    if (!this.ctx || !this.canvas || !this.off) return;
    // the backing store as fine as the display, whenever the page moves the panel
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const r = this.canvas.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width * dpr));
    const h = Math.max(1, Math.round(r.height * dpr));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
    this.ctx.imageSmoothingEnabled = true;
    this.ctx.imageSmoothingQuality = 'high';
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.ctx.drawImage(this.off, 0, 0, this.canvas.width, this.canvas.height);
  },
};

function bindPointer(canvas: HTMLCanvasElement, getDevice: () => Device): void {
  let down = false;
  // a finger held on the glass is a press, not a menu: no callout, no context menu on the panel
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  const toPanel = (e: PointerEvent): [number, number] => {
    const r = canvas.getBoundingClientRect();
    const dev = getDevice();
    const x = Math.max(0, Math.min(dev.width - 1, Math.round(((e.clientX - r.left) * dev.width) / r.width)));
    const y = Math.max(0, Math.min(dev.height - 1, Math.round(((e.clientY - r.top) * dev.height) / r.height)));
    return [x, y];
  };
  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    down = true;
    try {
      canvas.setPointerCapture(e.pointerId);
    } catch {
      // no capture on this browser
    }
    // the panel read with no finger on it, as the loop of the firmware reads it after a draw: a
    // press counts only after that reading (#535). The page gave it only on a pointer-up, so on
    // every new screen the first tap was dropped, and on a screen that redraws at each key every
    // second one. The finger was up until this very press, so the reading is true (#612).
    guard(() => getDevice().touch(0, 0, false));
    const [x, y] = toPanel(e);
    guard(() => getDevice().touch(x, y, true));
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!down) return;
    const [x, y] = toPanel(e);
    guard(() => getDevice().touch(x, y, true));
  });
  const up = (): void => {
    if (!down) return;
    down = false;
    guard(() => getDevice().touch(0, 0, false));
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
}

/* ------------------------------------------------------------------- stories */

let STORY_DATA: Record<string, StoryFile> = {};

const SPEEDS: Record<string, number> = { slow: 850, normal: 320, fast: 60 };
let storyRun: { stop: boolean } | null = null;

/** Plays one story on a device of its own, at the pace the page is set to, and says how it
 * went: the suite's "play all" counts the outcomes. */
async function playStory(story: Story): Promise<StoryResult> {
  if (storiesOff()) throw new Error(STORIES_OFF);
  const dev = new Device(MOD, {
    name: 'story: ' + story.id,
    network: networkOf(setupNetwork(story)),
    wallet: 'real',
    flash: null, // a story begins as the board ships: no keystore at rest
    card: null,
    cardBlocks: 4096, // and a fresh, empty, formatted card in the slot
    vars: setupVars(story),
  });
  storyDevice = dev;
  showDevice(dev);
  const speed = SPEEDS[storyUI.speed()] ?? 320;
  storyRun = { stop: false };
  storyUI.begin(story);
  try {
    const r = await runStory(MOD, dev, story, {
      beforeStep: (i, step) => storyUI.step(i, step),
      settle: () => sleep(Math.min(speed, 250)),
      passed: (i) => storyUI.pass(i),
      failed: (i, step, errors) => storyUI.fail(i, step, errors),
      pace: () => sleep(speed),
      stopped: () => storyRun?.stop === true,
    });
    storyUI.done(r);
    return r;
  } finally {
    storyRun = null; // a story that broke gives the play buttons back
  }
}

/** The groups a visitor closed by hand stay closed while the filter re-types the list. */
const storyGroupsClosed = new Set<string>();

function buildStoryList(): void {
  const box = $('#story-list');
  box.innerHTML = '';
  const filter = ($<HTMLInputElement>('#story-filter').value || '').toLowerCase();
  for (const [file, data] of Object.entries(STORY_DATA)) {
    const rows: HTMLDivElement[] = [];
    for (const story of data.stories || []) {
      const hay = (story.id + ' ' + story.title + ' ' + (story.tags || []).join(' ')).toLowerCase();
      if (filter && !hay.includes(filter)) continue;
      const row = document.createElement('div');
      row.className = 'story-row';
      const meta = document.createElement('div');
      meta.className = 'story-meta';
      const b = document.createElement('button');
      b.className = 'play';
      b.disabled = storiesOff();
      b.textContent = '▶';
      b.title = 'play this story on the device';
      b.addEventListener('click', () => {
        if (storyRun || suiteRun) return;
        if (storiesOff()) {
          $('#story-status').textContent = STORIES_OFF;
          return;
        }
        // a story on the heels of another keeps the device the visitor had, not the story's
        if (!storyDevice || storyDevice.freed) mainDeviceKeep = device;
        void playStory(story).catch((err: unknown) => {
          $('#story-status').textContent = 'the story broke: ' + (err instanceof Error ? err.message : String(err));
        });
      });
      meta.appendChild(b);
      const txt = document.createElement('div');
      txt.className = 'story-text';
      const idline = document.createElement('div');
      idline.className = 'story-id';
      idline.textContent = story.id;
      const tline = document.createElement('div');
      tline.className = 'story-title';
      tline.textContent = story.title;
      txt.appendChild(idline);
      txt.appendChild(tline);
      meta.appendChild(txt);
      const tags = document.createElement('div');
      tags.className = 'story-tags';
      for (const t of story.tags || []) {
        const c = document.createElement('span');
        c.className = 'tag';
        c.textContent = t;
        tags.appendChild(c);
      }
      meta.appendChild(tags);
      row.appendChild(meta);
      rows.push(row);
    }
    if (!rows.length) continue;
    // one collapsible group a file: nine groups, not a wall of a hundred and seventy rows
    const group = document.createElement('details');
    group.className = 'story-group';
    group.dataset.file = file;
    const head = document.createElement('summary');
    const name = document.createElement('span');
    name.className = 'file-name';
    name.textContent = file + (data.description ? ' — ' + data.description : '');
    const count = document.createElement('span');
    count.className = 'count';
    count.textContent = String(rows.length);
    head.appendChild(name);
    head.appendChild(count);
    group.appendChild(head);
    for (const row of rows) group.appendChild(row);
    const closed = storyGroupsClosed.has(file) && !filter;
    group.open = !closed;
    group.addEventListener('toggle', () => {
      if (group.open) storyGroupsClosed.delete(file);
      else storyGroupsClosed.add(file);
    });
    box.appendChild(group);
  }
}

/** The stories the filter leaves, in the order the list shows them: what "play all" runs. */
function visibleStories(): Array<{ file: string; story: Story }> {
  const out: Array<{ file: string; story: Story }> = [];
  for (const [file, data] of Object.entries(STORY_DATA)) {
    const filter = ($<HTMLInputElement>('#story-filter').value || '').toLowerCase();
    for (const story of data.stories || []) {
      const hay = (story.id + ' ' + story.title + ' ' + (story.tags || []).join(' ')).toLowerCase();
      if (!filter || hay.includes(filter)) out.push({ file, story });
    }
  }
  return out;
}

let suiteRun: { stop: boolean } | null = null; // while "play all" walks the list

/** The stories of `spec/stories` are the Specter-DIY frontend's, and playing one boots a
 *  Specter-DIY device: on the SeedSigner page none is played, from the list or from "play all". */
const STORIES_OFF = "the stories are the Specter-DIY frontend's: choose Specter-DIY to play them";
function storiesOff(): boolean {
  return keepsNothing(pageFrontend());
}

/** Runs every story the filter leaves, one after another, on fresh devices of their own — the
 * page's own replay of the suite, with the module's own reading of every expectation and a
 * running count. */
async function playAllVisible(): Promise<void> {
  if (storiesOff()) {
    $('#story-status').textContent = STORIES_OFF;
    return;
  }
  const list = visibleStories();
  if (!list.length) return;
  mainDeviceKeep = device;
  suiteRun = { stop: false };
  $('#story-player').hidden = false;
  $('#story-picker').hidden = true;
  $('#btn-stop-suite').style.display = '';
  $<HTMLButtonElement>('#btn-play-all').disabled = true;
  $('#story-log').textContent = '';
  $('#story-result').textContent = '';
  hudShow('the suite', 0, '');
  showDrawer(false); // the panel is the point; the log is one click away
  let passed = 0;
  let failed = 0;
  let stopped = false;
  const failures: string[] = [];
  try {
    for (let i = 0; i < list.length; i++) {
      if (suiteRun.stop) {
        stopped = true;
        break;
      }
      const item = list[i];
      if (!item) break;
      const { story } = item;
      hudShow(story.id, (100 * i) / list.length, `suite ${i + 1}/${list.length}`);
      storyLogLine('sl-dim', `— ${story.id} (${i + 1} of ${list.length})`);
      let r: StoryResult;
      try {
        r = await playStory(story);
      } catch (err) {
        storyLogLine('sl-err', '  the story broke: ' + (err instanceof Error ? err.message : String(err)));
        r = { ok: false, at: 0, steps: story.steps.length, errors: [err instanceof Error ? err.message : String(err)], last: null };
      }
      if (!r.ok) {
        failed++;
        failures.push(story.id);
        storyLogLine('sl-err', `  ✗ ${story.id}: ${r.errors[0] ?? 'failed'}`);
      } else if (r.stopped) {
        stopped = true;
        break;
      } else {
        passed++;
        storyLogLine('sl-ok', `  ✓ ${story.id} ran whole`);
      }
    }
  } finally {
    suiteRun = null;
    $('#btn-stop-suite').style.display = 'none';
    $<HTMLButtonElement>('#btn-play-all').disabled = false;
  }
  const head = `suite: ${passed} passed${failed ? `, ${failed} failed` : ''}${stopped ? ', stopped' : ''} of ${list.length}`;
  $('#story-status').textContent = head;
  const box = $('#story-result');
  box.textContent = '';
  const line = document.createElement('div');
  line.className = 'suite-line';
  line.textContent = head + (failed ? ' — the failed ones:' : ' — every screen of every story as it says.');
  box.appendChild(line);
  for (const id of failures) {
    const f = document.createElement('div');
    f.className = 'fail-line';
    f.textContent = '· ' + id;
    box.appendChild(f);
  }
  hudShow('the suite', 100, head, failed ? 'err' : 'ok');
}

/** One line in the log of the player: what happened, as the suite walks. */
function storyLogLine(cls: string, text: string): void {
  const log = $('#story-log');
  const line = document.createElement('div');
  line.className = cls;
  line.textContent = text;
  log.appendChild(line);
  while (log.children.length > 800 && log.firstChild) log.removeChild(log.firstChild);
  log.scrollTop = log.scrollHeight;
}

/** The playback HUD under the panel: what plays, where it is, and how to stop it — with the
 * whole panel in view the whole time. */
function hudShow(id: string | null, pct?: number | string | null, status?: string, cls?: string): void {
  const hud = $('#hud');
  if (id === null) {
    hud.hidden = true;
    return;
  }
  hud.hidden = false;
  if (id !== undefined && id !== '') $('#hud-id').textContent = id;
  if (pct !== undefined && pct !== null) $('#hud-progress').style.width = typeof pct === 'number' ? pct + '%' : pct;
  const st = $('#hud-status');
  st.textContent = status || '';
  st.className = cls || '';
}

/* ----------------------------------------------------------------- the drawer */

/** The active tab of the drawer, as the tab buttons and the panes show it. */
function openTab(tab: string): void {
  for (const b of document.querySelectorAll<HTMLElement>('.tab-btn')) b.classList.toggle('active', b.dataset.tab === tab);
  for (const t of document.querySelectorAll('.tab')) t.classList.toggle('active', t.id === 'tab-' + tab);
}

/** Whether the drawer is a sheet from the bottom — on a narrow page, and at any width in the
 *  device mode — or a side panel. (`syncSheet` keeps the body's class after this.) */
function sheetMode(): boolean {
  return deviceModeOn() || NARROW.matches;
}

/** The sheet follows a finger on its handle, and a drag down of a fifth of its height closes
 *  it; a shorter one lets it snap back. */
function wireSheetDrag(): void {
  const drawer = $('#drawer');
  const handle = $('#drawer-handle');
  let startY = 0;
  let dy = 0;
  let dragging = false;
  handle.addEventListener('pointerdown', (e) => {
    if (!drawerVisible()) return;
    dragging = true;
    startY = e.clientY;
    dy = 0;
    drawer.style.transition = 'none';
    try {
      handle.setPointerCapture(e.pointerId);
    } catch {
      // no capture on this browser
    }
  });
  handle.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    dy = Math.max(0, e.clientY - startY);
    drawer.style.transform = `translateY(${dy}px)`;
  });
  const end = (): void => {
    if (!dragging) return;
    dragging = false;
    drawer.style.transition = '';
    drawer.style.transform = '';
    if (dy > drawer.getBoundingClientRect().height / 5) showDrawer(false);
  };
  handle.addEventListener('pointerup', end);
  handle.addEventListener('pointercancel', end);
}

/** Shows or hides the drawer: a side panel on a wide page (kept as the visitor left it), a
 * sheet from the bottom on a narrow one. A story that starts closes it either way, so the
 * panel is the whole stage while it plays. */
function showDrawer(show: boolean): void {
  const drawer = $('#drawer');
  const settings = Store.settings();
  if (sheetMode()) {
    drawer.classList.toggle('open', show);
    if (!show) drawer.style.transform = ''; // a drag that left it half-way lets go here
  } else {
    drawer.classList.toggle('closed', !show);
    settings.drawer = show;
    Store.saveSettings(settings);
  }
}

function drawerVisible(): boolean {
  const drawer = $('#drawer');
  return sheetMode() ? drawer.classList.contains('open') : !drawer.classList.contains('closed');
}

const storyUI = {
  speed: (): string => $<HTMLSelectElement>('#story-speed').value,
  begin(story: Story): void {
    $('#story-player').hidden = false;
    $('#story-picker').hidden = true;
    $('#story-status').textContent = 'playing ' + story.id + ' · ' + story.steps.length + ' steps';
    $('#story-progress').style.width = '0%';
    $('#story-step').textContent = '';
    $('#story-result').textContent = '';
    $('#btn-stop-story').style.display = '';
    $('#btn-close-story').style.display = 'none';
    hudShow(story.id, 0, story.steps.length + ' steps');
    // the story plays on the panel: the drawer steps aside, and the HUD carries the progress
    if (!suiteRun) showDrawer(false);
  },
  step(i: number, step: Story['steps'][number]): void {
    const what = step.action
      ? stepKind(step) + (step.label ? ' ' + JSON.stringify(step.label) : step.value ? ' ' + JSON.stringify(step.value) : step.request ? ' ' + JSON.stringify(step.request) : '')
      : '(check)';
    $('#story-step').textContent = `step ${i + 1}: ${what}`;
  },
  pass(i: number): void {
    storyLogLine('sl-ok', `  ✓ step ${i + 1} passed`);
  },
  fail(i: number, step: Story['steps'][number], errors: string[]): void {
    storyLogLine('sl-err', `  ✗ step ${i + 1} failed`);
    for (const e of errors) storyLogLine('sl-err', '      ' + e);
    const box = $('#story-result');
    box.innerHTML = '';
    const head = document.createElement('div');
    head.className = 'fail-head';
    head.textContent = `✗ step ${i + 1} (${stepKind(step)}) — the screen was not what the story says:`;
    box.appendChild(head);
    for (const e of errors) {
      const line = document.createElement('div');
      line.className = 'fail-line';
      line.textContent = '· ' + e;
      box.appendChild(line);
    }
    hudShow($('#hud-id').textContent, $<HTMLElement>('#story-progress').style.width, `failed at step ${i + 1}`, 'err');
  },
  done(r: StoryResult): void {
    $('#btn-stop-story').style.display = 'none';
    $('#btn-close-story').style.display = '';
    if (!r.ok) {
      $('#story-status').textContent = `failed at step ${r.at + 1} of ${r.steps}`;
      hudShow($('#hud-id').textContent, 100, `failed at step ${r.at + 1}`, 'err');
    } else if (r.stopped) {
      $('#story-status').textContent = `stopped after ${r.at} of ${r.steps} steps`;
      hudShow($('#hud-id').textContent, 100, 'stopped', '');
    } else {
      $('#story-status').textContent = `✓ the story ran whole: ${r.steps} steps, every expectation as it says`;
      $('#story-result').innerHTML = '<div class="ok-line">Every screen matched, every answer checked — by the firmware\'s own reader of the stories, in the module. This is the real wallet replaying the acceptance suite of the firmware.</div>';
      hudShow($('#hud-id').textContent, 100, 'ran whole', 'ok');
    }
    $('#story-progress').style.width = '100%';
  },
  note(t: string): void {
    $('#story-status').textContent = t;
  },
};

/* ------------------------------------------------------------------- webcam */

let camStream: MediaStream | null = null;
interface CamLoop {
  lastCode: string | null;
  raf: number;
  reset: ReturnType<typeof setTimeout> | undefined;
  busy: boolean;
}
let camLoop: CamLoop | null = null;

/** Decodes the code of an image of a frame: jsQR, from the bundle. */
function decodeFrame(data: Uint8ClampedArray, width: number, height: number): string | null {
  try {
    const code = jsQR(data, width, height, { inversionAttempts: 'dontInvert' });
    return code && code.data ? code.data : null;
  } catch {
    return null;
  }
}

/** The browser's own barcode reader, where the platform has one. */
interface BarcodeDetectorLike {
  detect(source: CanvasImageSource): Promise<Array<{ rawValue?: string }>>;
}

/** Reads a QR code off a canvas: the browser's own `BarcodeDetector` where it has one (the
 * platform's reader, in hardware where the device has one), and jsQR where it has not — the
 * same answer either way, or `null` when no code is in view. */
let qrDetector: BarcodeDetectorLike | null = null;
async function readQR(cv: HTMLCanvasElement): Promise<string | null> {
  const ctor = (window as unknown as { BarcodeDetector?: new (o?: { formats?: string[] }) => BarcodeDetectorLike }).BarcodeDetector;
  if (ctor) {
    try {
      qrDetector = qrDetector ?? new ctor({ formats: ['qr_code'] });
      const found = await qrDetector.detect(cv);
      if (found.length && found[0]?.rawValue) return found[0].rawValue;
    } catch {
      // a detector that refuses to build: jsQR below
    }
  }
  const cx = cv.getContext('2d', { willReadFrequently: true });
  if (!cx) return null;
  const img = cx.getImageData(0, 0, cv.width, cv.height);
  return decodeFrame(img.data, cv.width, cv.height);
}

/** A code the page read — the camera, a pasted line, an image — goes to the device, and the
 *  status says what became of it: taken (whole, or as a part of a code), or not, and why
 *  (#613). The camera passes the device it read for: an `await` of the frame's read sits
 *  between the read and the scan, and a story can swap the device in it. */
function scanFromPage(text: string, dev?: Device): void {
  const d = dev ?? device;
  if (!d) return;
  try {
    let taken = false;
    let said = '';
    for (const ev of d.scan(text)) {
      if (ev.event !== 'ack' || ev['cmd'] !== 'qr') continue;
      taken = ev['ok'] === true;
      if (taken) {
        if (ev['complete'] === true) said = ' (the code is whole)';
        else if (typeof ev['part'] === 'number') said = ` (part ${ev['part']} of ${ev['of']})`;
      } else {
        const why = typeof ev['refused'] === 'string' ? ev['refused'] : typeof ev['error'] === 'string' ? ev['error'] : 'refused';
        said = ': ' + why;
      }
    }
    $('#cam-status').textContent = (taken ? 'a frame went to the device' : 'the device took no frame') + said;
  } catch {
    lightOut();
    $('#cam-status').textContent = 'the device stopped answering — press Reset';
  }
}

async function camStart(): Promise<void> {
  try {
    camStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    const video = $<HTMLVideoElement>('#cam');
    video.srcObject = camStream;
    await video.play();
    $('#cam-status').textContent = 'camera on — hold a code in view';
    const tick = (): void => {
      if (!camStream) return;
      const v = $<HTMLVideoElement>('#cam');
      const cv = $<HTMLCanvasElement>('#cam-frame');
      if (v.videoWidth && cv && camLoop && !camLoop.busy) {
        const s = Math.min(640 / v.videoWidth, 480 / v.videoHeight, 1);
        cv.width = Math.round(v.videoWidth * s);
        cv.height = Math.round(v.videoHeight * s);
        const cx = cv.getContext('2d', { willReadFrequently: true });
        if (!cx) return;
        cx.drawImage(v, 0, 0, cv.width, cv.height);
        camLoop.busy = true; // one read at a time: a frame that arrives late is dropped
        void readQR(cv)
          .then((data) => {
            if (data && camLoop) {
              $('#cam-code').textContent = data.length > 200 ? data.slice(0, 200) + '…' : data;
              const target = device;
              if (target && data !== camLoop.lastCode) {
                camLoop.lastCode = data;
                scanFromPage(data, target); // the ack of the frame says the status, not the wish
                clearTimeout(camLoop.reset);
                camLoop.reset = setTimeout(() => {
                  if (camLoop) camLoop.lastCode = null;
                }, 1200);
              }
            }
          })
          .finally(() => {
            if (camLoop) camLoop.busy = false;
          });
      }
      if (camLoop) camLoop.raf = requestAnimationFrame(tick);
    };
    camLoop = { lastCode: null, raf: 0, reset: undefined, busy: false };
    tick();
  } catch (e) {
    $('#cam-status').textContent = 'camera unavailable here (' + (e instanceof Error ? e.message : String(e)) + ') — paste a code or use a file below';
  }
}

function camStop(): void {
  if (camLoop?.raf) cancelAnimationFrame(camLoop.raf);
  camLoop = null;
  camStream?.getTracks().forEach((t) => t.stop());
  camStream = null;
  $('#cam-status').textContent = 'camera off';
}

/* ------------------------------------------------------------------ the page */

function wireUI(): void {
  const canvas = $<HTMLCanvasElement>('#panel');
  bindPointer(canvas, theDevice);
  document.querySelector<HTMLElement>('.tab-btn[data-tab="console"]')?.classList.add('active');
  document.getElementById('tab-console')?.classList.add('active');

  $('#console-send').addEventListener('click', sendConsole);
  $('#console-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') sendConsole();
  });
  $('#console-raw').addEventListener('change', (e) => {
    logRaw = inputOf(e).checked;
  });

  $('#btn-reset').addEventListener('click', rebootDevice);

  // the device mode: the header's button enters it by a gesture (the browser's bars go where
  // the API is); the strip's button, and Esc, leave it; the browser's own way out of the
  // fullscreen leaves the mode too — the mode is the full screen, and its exit is a way back
  $('#btn-device').addEventListener('click', () => setDeviceMode(!deviceModeOn(), true));
  $('#btn-device-exit').addEventListener('click', () => setDeviceMode(false, false));
  $('#btn-device-fullscreen').addEventListener('click', () => void goFullscreen().then(syncDeviceControls));
  $('#btn-device-tools').addEventListener('click', () => {
    openTab('console');
    showDrawer(true);
  });
  $('#btn-board-reset').addEventListener('click', rebootDevice);
  document.addEventListener('fullscreenchange', () => {
    syncDeviceControls();
    if (!document.fullscreenElement && deviceModeOn()) setDeviceMode(false, false);
  });
  NARROW.addEventListener('change', syncSheet);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && deviceModeOn()) void holdScreenAwake(true); // the browser released the lock when the page was hidden
  });
  wireInstall();
  wireSheetDrag();

  // the frontend of the page: the control of the header, and the address that keeps the choice
  $<HTMLSelectElement>('#frontend').value = pageFrontend();
  $('#frontend').addEventListener('change', (e) => {
    const value = (e.target as HTMLSelectElement).value;
    const frontend: Frontend = value === 'seedsigner' || value === 'krux' ? value : 'specter';
    // the control gives up the focus with its choice, or the arrows that follow are its own
    // (a focused select takes them) and not the joystick's
    (e.target as HTMLSelectElement).blur();
    const url = new URL(window.location.href);
    if (keepsNothing(frontend)) url.searchParams.set('frontend', frontend);
    else url.searchParams.delete('frontend');
    history.replaceState(null, '', url);
    if (storyRun) storyRun.stop = true;
    closeStoryDevice();
    startOver(makeMainDevice());
  });
  // the joystick and the three buttons of the SeedSigner device, beside its panel in the page
  // and under it in the device mode. A finger or a pen presses on the touch-down — a tactile
  // switch acts the moment it is pressed, and a tap should not wait for the finger to lift —
  // and the click that follows that press is not a second one, however long the press was
  // held: the stamp is renewed on the touch-up, and the click within 700 ms of it is the
  // press's. A mouse and a keyboard press on the click; a press that ends off the button makes
  // no click, and its stamp goes by itself, so the next click is nobody's to swallow.
  for (const b of document.querySelectorAll<HTMLButtonElement>('#joystick button[data-key]')) {
    const stamp = (): void => {
      b.dataset['pressed'] = String(performance.now());
      setTimeout(() => {
        if (b.dataset['pressed'] !== undefined && performance.now() - Number(b.dataset['pressed']) >= 700) delete b.dataset['pressed'];
      }, 750);
    };
    b.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'mouse') return;
      stamp();
      pressButton(b.dataset['key'] ?? '');
    });
    b.addEventListener('pointerup', (e) => {
      // the stamp is renewed where the finger lifted on the button; a press that slid off it
      // makes no click, and takes no stamp with it
      const r = b.getBoundingClientRect();
      const onIt = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      if (e.pointerType !== 'mouse' && onIt) stamp();
      else delete b.dataset['pressed'];
    });
    b.addEventListener('pointercancel', () => {
      delete b.dataset['pressed']; // the browser took the gesture: no click will follow this press
    });
    b.addEventListener('click', () => {
      const pressed = Number(b.dataset['pressed']);
      delete b.dataset['pressed'];
      if (pressed && performance.now() - pressed < 700) return;
      pressButton(b.dataset['key'] ?? '');
    });
  }

  $('#btn-card-in').addEventListener('click', () => {
    try {
      theDevice().insertCard(4096);
    } catch (e) {
      logEvent({ event: 'ack', cmd: 'card', ok: false, error: String(e) });
    }
  });

  $('#btn-card-out').addEventListener('click', () => {
    if (!confirm('Take the card out? The card image saved in this browser is replaced by an empty one.')) return;
    theDevice().removeCard();
    Store.idbPut('card', new Uint8Array(0)).catch(() => {});
  });

  $('#btn-flash-save').addEventListener('click', () => download('specte-flash.bin', theDevice().flashDump()));
  $('#btn-card-save').addEventListener('click', () => download('specte-card.img', theDevice().cardDump()));
  $('#btn-flash-wipe').addEventListener('click', () => {
    if (!confirm('Erase the saved keystore — its PIN and every key at rest? This cannot be undone.')) return;
    Store.clearFlash();
    startOver(makeMainDevice());
  });

  for (const [id, kind] of [['file-flash', 'flash'], ['file-card', 'card']] as const) {
    $<HTMLInputElement>('#' + id).addEventListener('change', async (e) => {
      const input = inputOf(e);
      const file = input.files?.[0];
      if (!file) return;
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (kind === 'flash') {
        if (bytes.length !== MOD.flash_size()) {
          logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'not a flash image of the board: ' + bytes.length + ' bytes, not ' + MOD.flash_size() + ' — nothing was replaced' });
          input.value = '';
          return;
        }
        if (!confirm('Replace the saved keystore with this file? The one saved now is lost.')) {
          input.value = '';
          return;
        }
        Store.saveFlashB64(bytesToB64(bytes));
        startOver(makeMainDevice());
      } else {
        if (!(bytes.length >= 512 && bytes.length % 512 === 0 && bytes.length <= MOD.card_max_bytes())) {
          logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'not a card image: 512-byte blocks, 32 of them to 4 MiB — nothing was replaced' });
          input.value = '';
          return;
        }
        if (!confirm('Replace the saved card with this file? The one saved now is lost.')) {
          input.value = '';
          return;
        }
        const settings = Store.settings();
        const d = new Device(MOD, {
          name: 'my device',
          network: networkOf(settings.network),
          wallet: walletOf(settings.wallet),
          flash: bytesOrNull(Store.flashB64()),
          card: bytes,
          persist: {
            saveFlash: (x) => {
              Store.saveFlashB64(bytesToB64(x.flashDump()));
            },
            saveCard: async (x) => {
              try {
                await Store.idbPut('card', x.cardDump());
              } catch {
                // said on the console by the next save
              }
            },
          },
        });
        startOver(d);
        await Store.idbPut('card', bytes);
      }
      input.value = '';
    });
  }

  $('#btn-network-apply').addEventListener('click', () => {
    const s = Store.settings();
    s.network = $<HTMLSelectElement>('#network').value;
    s.wallet = $<HTMLSelectElement>('#wallet').value;
    Store.saveSettings(s);
    startOver(makeMainDevice());
  });

  // webcam
  $('#btn-cam-start').addEventListener('click', () => void camStart());
  $('#btn-cam-stop').addEventListener('click', camStop);
  $('#btn-paste-scan').addEventListener('click', () => {
    const text = $<HTMLTextAreaElement>('#paste-box').value.trim();
    if (!text) return;
    scanFromPage(text);
  });
  $('#file-qr').addEventListener('change', async (e) => {
    const input = inputOf(e);
    const file = input.files?.[0];
    if (!file) return;
    const img = new Image();
    img.src = URL.createObjectURL(file);
    await img.decode();
    const cv = document.createElement('canvas');
    const s = Math.min(900 / img.width, 900 / img.height, 1);
    cv.width = img.width * s;
    cv.height = img.height * s;
    const cx = cv.getContext('2d');
    if (!cx) return;
    cx.drawImage(img, 0, 0, cv.width, cv.height);
    const code = await readQR(cv);
    if (code) {
      $<HTMLTextAreaElement>('#paste-box').value = code;
      scanFromPage(code);
    } else {
      $('#cam-status').textContent = 'no code found in that image';
    }
    input.value = '';
  });

  // stories
  $('#btn-stop-story').addEventListener('click', () => {
    if (storyRun) storyRun.stop = true;
  });
  $('#btn-stop-suite').addEventListener('click', () => {
    if (storyRun) storyRun.stop = true;
    if (suiteRun) suiteRun.stop = true;
  });
  $('#btn-close-story').addEventListener('click', () => closeStoryDevice());
  $('#btn-back-list').addEventListener('click', () => {
    if (storyRun) return; // while a story runs, its log stays
    $('#story-player').hidden = true;
    $('#story-picker').hidden = false;
  });
  $('#btn-play-all').addEventListener('click', () => {
    if (storyRun || suiteRun) return;
    void playAllVisible();
  });

  // the HUD of a playing story
  $('#hud-stop').addEventListener('click', () => {
    if (storyRun) storyRun.stop = true;
    if (suiteRun) suiteRun.stop = true;
  });
  $('#hud-details').addEventListener('click', () => {
    openTab('stories');
    showDrawer(true);
  });

  // tabs
  for (const btn of document.querySelectorAll<HTMLElement>('.tab-btn')) {
    btn.addEventListener('click', () => {
      for (const b of document.querySelectorAll('.tab-btn')) b.classList.toggle('active', b === btn);
      const tab = btn.dataset.tab ?? '';
      for (const t of document.querySelectorAll('.tab')) t.classList.toggle('active', t.id === 'tab-' + tab);
    });
  }
  // drawer
  for (const id of ['btn-console', 'btn-stories', 'btn-scan', 'btn-storage', 'btn-help']) {
    $('#' + id).addEventListener('click', () => {
      openTab(id.replace('btn-', ''));
      showDrawer(true);
    });
  }
  $('#btn-drawer-close').addEventListener('click', () => showDrawer(false));
  $('#btn-drawer-toggle').addEventListener('click', () => showDrawer(!drawerVisible()));
  // Esc closes the drawer, / finds a story
  document.addEventListener('keydown', (e) => {
    // the keyboard is the joystick of the SeedSigner device and the keys of the Amigo in the
    // Krux one, as the window's is
    if (device && keepsNothing(device.frontend) && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const el = document.activeElement;
      const typing = el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT');
      const key = typing ? null : device.frontend === 'krux' ? kruxKey(e.key) : windowKey(e.key);
      if (key) {
        pressButton(key);
        e.preventDefault();
        return;
      }
    }
    if (e.key === 'Escape' && drawerVisible()) showDrawer(false);
    // Esc leaves the device mode once the sheet of its tools is closed — the browser's own Esc
    // out of its fullscreen comes as the event below it listens to; where there is no fullscreen
    // (an iPhone's Safari, a refusal) the key is the page's
    else if (e.key === 'Escape' && deviceModeOn()) {
      setDeviceMode(false, false);
      e.preventDefault();
      return;
    }
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const el = document.activeElement;
      const typing = el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT');
      if (typing) return;
      openTab('stories');
      showDrawer(true);
      $<HTMLInputElement>('#story-filter').focus();
      e.preventDefault();
    }
  });
  $('#btn-copy-qr').addEventListener('click', () => {
    const codes: QrCode[] = theDevice().qrPayloads();
    if (codes.length) navigator.clipboard.writeText(codes.map((c) => c.text || c.hex).join('\n')).catch(() => {});
  });
}

function sendConsole(): void {
  const input = $<HTMLInputElement>('#console-input');
  const line = input.value.trim();
  if (!line) return;
  input.value = '';
  theDevice().command(line);
}

function closeStoryDevice(): void {
  storyDevice?.free();
  storyDevice = null;
  hudShow(null);
  $('#story-player').hidden = true;
  $('#story-picker').hidden = false;
  bootMainAgain();
}

function bootMainAgain(): void {
  const kept = mainDeviceKeep;
  const d = kept ?? makeMainDevice();
  mainDeviceKeep = null; // from here on the page holds it as `device`
  showMain(d, !kept);
}

/* ------------------------------------------------------ another tab of this page */

/** Another tab of this page changed the stored device image (#615): every tab saves the whole
 *  image whenever its own device's flash is dirty, so two tabs of one page write the same image
 *  and the last to save won without a word — a wipe made in one tab was undone by the other.
 *  Here nothing is replaced under the visitor: this tab keeps the device it shows, the console
 *  says what happened, and a notice stays until the visitor decides — reload (the other tab's
 *  image), or keep this tab (whose next save replaces that image, knowingly). */
function wireStoredImageChanged(): void {
  let shown = false;
  const show = (): void => {
    if (shown) return;
    shown = true;
    $('#stored-changed').classList.remove('hidden');
  };
  window.addEventListener('storage', (e) => {
    if (e.storageArea !== localStorage) return;
    if (e.key !== KEYS.flash && e.key !== null) return; // null: the storage was cleared
    logEvent({ event: 'storage', said: 'the saved device image was changed by another tab of this page: this tab keeps the device it shows, and its next save would replace that image — reload to take it, or keep this tab' });
    show();
  });
  $('#stored-changed-reload').addEventListener('click', () => location.reload());
  $('#stored-changed-keep').addEventListener('click', () => {
    shown = false;
    $('#stored-changed').classList.add('hidden');
  });
}

/* ---------------------------------------------------------------------- boot */

// The warning of the research build: the modal is on every load, only its button puts it away,
// and until then the page behind it is inert — no key, no click, no Reset reaches the device.
// Without the modal the page does not run at all.
function wireWarning(): Promise<void> {
  const modal = document.getElementById('warn-modal');
  const accept = document.getElementById('warn-accept');
  if (!modal || !accept) throw new Error('the warning of the research build is missing from the page: the page does not run');
  return new Promise((resolve) => {
    accept.addEventListener(
      'click',
      () => {
        modal.classList.add('hidden');
        modal.setAttribute('aria-hidden', 'true');
        for (const id of ['page-header', 'page-main', 'research-banner']) {
          const el = document.getElementById(id);
          if (el) el.removeAttribute('inert');
        }
        logEvent({ event: 'warning', said: 'the research build was acknowledged', at: new Date().toISOString() });
        resolve();
      },
      { once: true },
    );
  });
}

async function main(): Promise<void> {
  syncSheet(); // the drawer is a sheet on a narrow page from the first script: before the warning, before the boot
  const accepted = wireWarning();
  if (!window.crypto || typeof window.crypto.getRandomValues !== 'function') {
    throw new Error('this browser has no crypto.getRandomValues: the device cannot draw entropy, and does not boot');
  }
  Store.migrateLegacyKeys(); // before anything reads the settings or the image (#615)
  $('#storage-keys').textContent = KEYS.flash.replace(/flash$/, '') + '*, ' + KEYS.db;
  const wasmB64 = (document.getElementById('specte-wasm-b64')?.textContent ?? '').trim();
  await wasm_bindgen({ module_or_path: b64ToBytes(wasmB64) });
  const storiesText = document.getElementById('specte-stories')?.textContent ?? '{}';
  STORY_DATA = JSON.parse(storiesText) as Record<string, StoryFile>; // the packer wrote it from spec/stories
  const settings = Store.settings();
  $<HTMLSelectElement>('#network').value = settings.network || 'regtest';
  $<HTMLSelectElement>('#wallet').value = settings.wallet || 'real';
  wireUI();
  wireStoredImageChanged();
  await accepted; // nothing of the device runs before the warning is acknowledged
  // the SeedSigner frontend has no keystore and no card: its boot opens no database of the
  // browser and reads no saved device image (the card's database stays as the Specter device
  // left it, closed); the page's own settings are read as on any load
  const d = keepsNothing(pageFrontend()) ? makeMainDevice() : await bootFromStore();
  showMain(d, true);
  buildStoryList();
  $('#story-filter').addEventListener('input', buildStoryList);
  // the drawer where the visitor left it (the sheet of a narrow page starts closed)
  if (!sheetMode() && settings.drawer === false) $('#drawer').classList.add('closed');
  // the panel re-draws its backing store whenever the page moves it — a rotation, a drawer
  // that opens, a window that grows — not only when the window as a whole is resized; and the
  // frame of the device mode follows the stage the same way
  const stage = $('#stage');
  if (typeof ResizeObserver !== 'undefined') {
    new ResizeObserver(() => {
      fitDevice();
      device?.render();
    }).observe($<HTMLCanvasElement>('#panel'));
    new ResizeObserver(() => {
      fitDevice();
      device?.render();
    }).observe(stage);
  } else {
    window.addEventListener('resize', () => {
      fitDevice();
      device?.render();
    });
  }
  // the mode the page was left in: the device comes up alone on the screen, as it was
  syncDeviceControls();
  if (settings.device === true) setDeviceMode(true, false);
  setInterval(() => {
    if (device && !document.hidden) {
      try {
        device.poll();
      } catch {
        lightOut(); // the device is gone; Reset brings it back
      }
    }
  }, 300);
}

main().catch((err: unknown) => {
  console.error('specte failed to boot:', err);
  const chip = document.getElementById('chip-screen');
  if (chip) chip.textContent = 'boot failed: ' + (err instanceof Error ? err.message : String(err));
});
window.addEventListener('unhandledrejection', (e) => {
  console.error('specte rejection:', e.reason);
});
