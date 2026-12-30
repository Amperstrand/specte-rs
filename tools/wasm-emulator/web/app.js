'use strict';
/* specte in the browser: the device application of the board as a module,
   a panel of 480x800 pixels, a touch controller of mouse and finger events,
   a card and a flash the browser keeps, and the stories replayed on the device. */

const $ = (sel) => document.querySelector(sel);
const W = 480, H = 800;

/* ---------------------------------------------------------------- byte helpers */

function bytesToB64(bytes) {
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function hexBytes(bytes) {
  let out = '';
  for (const b of bytes) out += b.toString(16).padStart(2, '0');
  return out;
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function download(name, bytes) {
  const blob = new Blob([bytes], { type: 'application/octet-stream' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* ------------------------------------------------------------------- storage */

const Store = {
  db: null,
  async open() {
    if (this.db) return this.db;
    this.db = await new Promise((res, rej) => {
      const rq = indexedDB.open('specte-emu', 1);
      rq.onupgradeneeded = () => rq.result.createObjectStore('blobs');
      rq.onsuccess = () => res(rq.result);
      rq.onerror = () => rej(rq.error);
    });
    return this.db;
  },
  async idbGet(key) {
    const db = await this.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('blobs', 'readonly');
      const rq = tx.objectStore('blobs').get(key);
      rq.onsuccess = () => res(rq.result || null);
      rq.onerror = () => rej(rq.error);
    });
  },
  async idbPut(key, value) {
    const db = await this.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('blobs', 'readwrite');
      tx.objectStore('blobs').put(value, key);
      tx.oncomplete = () => res();
      tx.onerror = () => rej(tx.error);
    });
  },
  settings() {
    try { return JSON.parse(localStorage.getItem('specte.settings') || '{}'); } catch { return {}; }
  },
  saveSettings(s) { localStorage.setItem('specte.settings', JSON.stringify(s)); },
  flashB64() { return localStorage.getItem('specte.flash'); },
  saveFlashB64(b64) {
    try { localStorage.setItem('specte.flash', b64); return true; }
    catch (e) {
      logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'the flash image could not be saved in this browser (' + (e && e.name ? e.name : e) + '): what the device writes now lives in its memory only' });
      return false;
    }
  },
  clearFlash() { localStorage.removeItem('specte.flash'); },
};

/* -------------------------------------------------------------------- device */

class Device {
  constructor(opts) {
    this.name = opts.name || 'device';
    this.network = opts.network || 'regtest';
    this.wallet = opts.wallet || 'real';
    this.emu = new wasm_bindgen.Emulator(this.network, this.wallet, opts.flash || null, opts.card || null, opts.varsJson || '');
    this.lastScreen = null;
    this.seq = 0;
    this.img = null;
    this.onEvent = null;      // (ev, initial) for the console and the chip
    this.persist = opts.persist || null;
    const opening = this.emu.opening();
    this._consume([opening]);
    if (this.ctx) this.render();
    if (opts.cardBlocks) {
      this.emu.insert_card(opts.cardBlocks);
      this._consume([this.emu.opening()]);
      if (this.ctx) this.render();
    }
  }

  handleOp(make) {
    let res = null;
    try {
      res = make();                       // the trap of a module is thrown here, before any line is read
      const lines = res.lines().split('\n').filter(l => l.trim());
      this._consume(lines);
      if (res.redraw()) this.render();
      this.maybePersist();
      return lines;
    } catch (e) {
      // a trapped module cannot answer again: the device crashed as a chip would
      console.error('the device stopped answering:', e);
      if (this.onEvent) this.onEvent({ event: 'ack', cmd: 'device', ok: false,
        error: 'the device stopped answering (a crash of the module) — press Reset' });
      throw e;
    } finally {
      if (res) res.free();                // the handle of the answer is the page's to return
    }
  }

  /** Lets the module go: a device the page no longer shows returns its memory. */
  free() {
    if (this.freed || !this.emu) return;
    this.freed = true;
    try { this.emu.free(); } catch { }
  }

  _consume(lines) {
    for (const line of lines) {
      let ev = null;
      try { ev = JSON.parse(line); } catch { continue; }
      if (!ev || typeof ev !== 'object') continue;
      if (ev.event === 'screen') {
        this.lastScreen = ev;
        this.seq = ev.seq || this.seq;
      }
      if (this.onEvent) this.onEvent(ev);
    }
  }

  command(line) { return this.handleOp(() => this.emu.command(line)); }
  touch(x, y, down) { return this.handleOp(() => this.emu.touch(x, y, down)); }
  tapText(label) { return this.handleOp(() => this.emu.tap_text(label)); }
  scan(frame) { return this.handleOp(() => this.emu.scan(frame)); }
  poll() { return this.handleOp(() => this.emu.poll()); }

  qrPayloads() {
    try { return JSON.parse(this.emu.qr_payloads()).codes; } catch { return []; }
  }

  render() {
    const frame = this.emu.render(); // RGBA bytes of the panel, 480 by 800
    const img = this.img || (this.img = this.ctx.createImageData(W, H));
    const src = new Uint32Array(frame.buffer, frame.byteOffset, W * H);
    const dst = new Uint32Array(img.data.buffer);
    // the panel holds BGRA, the canvas wants RGBA: R and B trade places
    for (let i = 0; i < src.length; i++) {
      const v = src[i];
      dst[i] = (v & 0xFF00FF00) | ((v >>> 16) & 0xFF) | ((v & 0xFF) << 16);
    }
    this.ctx.putImageData(img, 0, 0);
  }

  maybePersist() {
    if (!this.persist) return;
    if (this.emu.flash_dirty()) this.persist.saveFlash(this);
    if (this.emu.card_dirty()) this.persist.saveCard(this);
  }
}

/* ------------------------------------------------------------ the main device */

let device = null;        // the device of the page (the one the canvas shows)
let storyDevice = null;   // the device a story runs on, while a story runs

/** A call into the module from a listener: a trap is said by handleOp, and the listener ends. */
function guard(fn) {
  try { fn(); } catch { /* said already: the device stopped answering */ }
}

function showDevice(d) {
  const old = device;
  device = d;
  if (old && old !== d && old !== mainDeviceKeep) old.free();
  const canvas = $('#panel');
  d.ctx = canvas.getContext('2d');
  d.render();
}

/** The device of the page, as its first boot shows it: its events reach the console and the
 *  chip. Every start-over goes through here — Reset, a wipe, a reboot with other settings, a
 *  card image loaded, the way back from a story. Until 2026-12-30 each of those made a device
 *  that answered nothing to the console, and the chip stayed on the screen before it: the
 *  live test of the page found it after a Reset (the console silent for the rest of the visit). */
function showMain(d, booted) {
  d.onEvent = logEvent;
  showDevice(d);
  if (d.lastScreen) logEvent(d.lastScreen);
  if (booted) logEvent({ event: 'identity', board: 'browser', network: d.network, wallet: d.wallet, note: 'booted' });
}

/** A start-over of the device of the page. While a story runs, the story returns to the new
 *  device now, never to the one before the start-over: after a wipe, that one still held the
 *  keystore it was told to erase, and would have written it back. */
function startOver(d) {
  if (storyDevice) {
    if (mainDeviceKeep && mainDeviceKeep !== d) mainDeviceKeep.free();
    mainDeviceKeep = d;
  }
  showMain(d, true);
}

/** The flash image the browser saved: `null` when none, its bytes when it is the board's, and
 * `'wrong'` when it is of another size — then it is neither booted from nor replaced: the
 * visitor is told, and wipe or load in the Storage tab decides. */
function storedFlash() {
  const b64 = Store.flashB64();
  if (!b64) return null;
  let bytes;
  try { bytes = b64ToBytes(b64); } catch { bytes = new Uint8Array(0); }
  if (bytes.length === wasm_bindgen.flash_size()) return bytes;
  logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'the saved flash image is ' + bytes.length + ' bytes, not the ' + wasm_bindgen.flash_size() + ' of the board: the device does not use it and does not replace it — wipe it in the Storage tab, or load an image of the right size' });
  return 'wrong';
}

function makeMainDevice() {
  const settings = Store.settings();
  const flash = storedFlash();
  return new Device({
    name: 'my device',
    network: settings.network || 'regtest',
    wallet: settings.wallet || 'real',
    flash: flash === 'wrong' ? null : (flash || new Uint8Array(wasm_bindgen.flash_size()).fill(0xFF)),
    card: null, // filled in by bootFromStore
    persist: flash === 'wrong' ? null : {   // nothing is saved over an image the page could not read
      saveFlash: (d) => Store.saveFlashB64(bytesToB64(d.emu.flash_dump())),
      saveCard: async (d) => { try { await Store.idbPut('card', d.emu.card_dump()); } catch (e) { console.warn('card save failed', e); } },
    },
  });
}

async function bootFromStore() {
  const card = await Store.idbGet('card');
  const d = makeMainDevice();
  if (card && card.length >= 512 && card.length % 512 === 0 && card.length <= wasm_bindgen.card_max_bytes()) {
    // put the saved card back in, and boot again with it, as the board would
    const flash = storedFlash();
    if (flash !== 'wrong') {
      const first = d.emu;
      d.emu = new wasm_bindgen.Emulator(d.network, d.wallet, flash || new Uint8Array(wasm_bindgen.flash_size()).fill(0xFF), card, '');
      first.free();
      d._consume([d.emu.opening()]);
      if (d.ctx) d.render();
    }
  }
  return d;
}

/* ----------------------------------------------------------------- console UI */

const MAX_LOG = 400;
let logRaw = false;

function describeEvent(ev) {
  if (ev.event === 'screen') {
    const parts = ['screen', ev.template || ev.screen];
    if (ev.title) parts.push(JSON.stringify(ev.title));
    if (ev.popup) parts.push('(popup)');
    return parts.join(' ');
  }
  if (ev.event === 'ack') {
    let s = `ack ${ev.cmd} ${ev.ok ? 'ok' : 'ERR'}`;
    if (!ev.ok && ev.error) s += ` — ${ev.error}`;
    if (ev.part !== undefined) s += ` (${ev.part}/${ev.of})`;
    if (ev.refused) s += ` refused: ${ev.refused}`;
    return s;
  }
  if (ev.event === 'host') return `host answer: ${JSON.stringify(ev.result)}`;
  if (ev.event === 'pointer') return `touch ${ev.phase} (${ev.x},${ev.y})${ev.tap ? ' tap' : ''}`;
  if (ev.event === 'identity') return 'identity: ' + JSON.stringify(ev);
  if (ev.event === 'status') return 'status: ' + JSON.stringify(ev);
  if (ev.event === 'card') return `card: ${ev.hex ? ev.hex : (ev.error || '')}`;
  return `${ev.event}: ${JSON.stringify(ev).slice(0, 160)}`;
}

function evClass(ev) {
  if (ev.event === 'screen') return 'log-screen';
  if (ev.event === 'ack') return ev.ok ? 'log-ack' : 'log-err';
  if (ev.event === 'host') return 'log-host';
  if (ev.event === 'pointer') return 'log-pointer';
  return 'log-other';
}

function logEvent(ev) {
  const box = $('#console-log');
  if (!box) return;
  const text = logRaw ? JSON.stringify(ev) : describeEvent(ev);
  let line = box.lastElementChild;
  if (line && line.dataset.text === text) {
    // a line that repeats the last one is counted on it, not repeated: a code the camera keeps
    // in view is shown to the device again and again, and the device refuses it every time but
    // the first; one line with its count says all of them
    line.dataset.repeat = String((Number(line.dataset.repeat) || 1) + 1);
    line.textContent = text + ' ×' + line.dataset.repeat;
  } else {
    line = document.createElement('div');
    line.className = 'log-line ' + evClass(ev);
    line.textContent = text;
    line.dataset.text = text;
    line.title = JSON.stringify(ev).slice(0, 2000);
    box.appendChild(line);
    while (box.children.length > MAX_LOG) box.removeChild(box.firstChild);
  }
  box.scrollTop = box.scrollHeight;
  const chip = $('#chip-screen');
  if (chip && ev.event === 'screen') {
    chip.textContent = (ev.template || ev.screen) + (ev.title ? ' · ' + ev.title : '');
  }
}

/* ------------------------------------------------------------------ the panel */

function bindPointer(canvas, getDevice) {
  let down = false;
  const toPanel = (e) => {
    const r = canvas.getBoundingClientRect();
    const x = Math.max(0, Math.min(W - 1, Math.round((e.clientX - r.left) * W / r.width)));
    const y = Math.max(0, Math.min(H - 1, Math.round((e.clientY - r.top) * H / r.height)));
    return [x, y];
  };
  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    down = true;
    try { canvas.setPointerCapture(e.pointerId); } catch { }
    const [x, y] = toPanel(e);
    // the panel read with no finger on it, as the loop of the firmware reads it after a draw: a
    // press counts only after that reading (#535). The page gave it only on a pointer-up, so on
    // every new screen the first tap was dropped, and on a screen that redraws at each key every
    // second one. The finger was up until this very press, so the reading is true.
    guard(() => getDevice().touch(0, 0, false));
    guard(() => getDevice().touch(x, y, true));
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!down) return;
    const [x, y] = toPanel(e);
    guard(() => getDevice().touch(x, y, true));
  });
  const up = (e) => {
    if (!down) return;
    down = false;
    guard(() => getDevice().touch(0, 0, false));
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
}

/* ------------------------------------------------------------------- stories */

const KEYS = {
  '<OK>': '\uf00c',
  '<CLOSE>': '\uf00d',
  '<LEFT>': '\uf053',
  '<RIGHT>': '\uf054',
  '<UP>': '\uf077',
  '<DOWN>': '\uf078',
  '<BACK>': '\uf053 Back',
  '<DONE>': '\uf00c Done',
  '<SPACE>': '[    space    ]',
};
let SYMBOL_ALIASES = {};
let STORY_DATA = {};

function normalizeLabel(label) {
  if (label == null) return '';
  const stripped = label.replace(/[\uF000-\uF0FF]+|\s+/g, '');
  return stripped || label;
}

function snapshotButtons(snap) { return (snap.buttons || []).map(b => b.text); }

function snapshotTexts(snap) {
  const out = [];
  for (const k of ('title note message').split(' ')) if (snap[k]) out.push(snap[k]);
  for (const t of (snap.labels || [])) if (typeof t === 'string') out.push(t);
  return out;
}

/** The expectation keys the harnesses read, and the one they do not yet: a story step that
 * carries `response_psbt_sigs_like` is counted as not read, and the story says so — never
 * "ran whole" in silence. The comparison of the partial signatures of a signed PSBT waits for
 * the typed runner on @scure/btc-signer (the owner's direction of 2026-12-30). */
const READ_KEYS = ['screen', 'title', 'title_prefix', 'title_contains', 'buttons', 'buttons_exact', 'note', 'note_prefix', 'message', 'response', 'response_regex'];
const UNREAD_KEYS = ['response_psbt_sigs_like'];
function unreadExpectations(expect) {
  let n = 0;
  for (const k of UNREAD_KEYS) if (k in expect) n++;
  for (const k of Object.keys(expect)) if (!READ_KEYS.includes(k) && !UNREAD_KEYS.includes(k)) throw new Error('a key of an expectation no runner knows: ' + k);
  return n;
}

function checkExpectation(snap, expect, response) {
  const errors = [];
  if (!snap) return ['the device showed no screen'];
  const tpl = snap.template || snap.screen;
  if ('screen' in expect && tpl !== expect.screen)
    errors.push(`screen: expected ${JSON.stringify(expect.screen)}, device shows ${tpl}`);
  if ('title' in expect && (snap.title || '') !== expect.title)
    errors.push(`title: expected ${JSON.stringify(expect.title)}, device shows ${JSON.stringify(snap.title)}`);
  if ('title_contains' in expect && !(snap.title || '').includes(expect.title_contains))
    errors.push(`title should contain ${JSON.stringify(expect.title_contains)}`);
  if ('title_prefix' in expect && !(snap.title || '').trimStart().startsWith(expect.title_prefix))
    errors.push(`title should start with ${JSON.stringify(expect.title_prefix)}, device shows ${JSON.stringify(snap.title)}`);
  if ('note' in expect && (snap.note || '') !== expect.note && !(snap.labels || []).includes(expect.note))
    errors.push(`note: expected ${JSON.stringify(expect.note)}, device shows ${JSON.stringify(snap.note)}`);
  if ('note_prefix' in expect && !(snap.note || '').trimStart().startsWith(expect.note_prefix) && !(snap.labels || []).some(l => (l || '').trimStart().startsWith(expect.note_prefix)))
    errors.push(`note should start with ${JSON.stringify(expect.note_prefix)}, device shows ${JSON.stringify(snap.note)}`);
  if ('message' in expect && !snapshotTexts(snap).includes(expect.message))
    errors.push(`message ${JSON.stringify(expect.message)} not found on screen`);
  if ('buttons' in expect || 'buttons_exact' in expect) {
    const have = snapshotButtons(snap).map(normalizeLabel);
    if ('buttons' in expect) {
      for (const b of expect.buttons) {
        const want = normalizeLabel(SYMBOL_ALIASES[b] !== undefined ? SYMBOL_ALIASES[b] : b);
        if (!have.includes(want)) errors.push(`button ${JSON.stringify(b)} missing; device buttons: ${JSON.stringify(snapshotButtons(snap))}`);
      }
    }
    if ('buttons_exact' in expect) {
      const want = expect.buttons_exact.map(b => normalizeLabel(SYMBOL_ALIASES[b] !== undefined ? SYMBOL_ALIASES[b] : b));
      if (JSON.stringify(want) !== JSON.stringify(have))
        errors.push(`buttons: expected ${JSON.stringify(expect.buttons_exact)}, device shows ${JSON.stringify(snapshotButtons(snap))}`);
    }
  }
  if ('response' in expect) {
    if (response !== expect.response) errors.push(`response: expected ${JSON.stringify(expect.response)}, got ${JSON.stringify(response)}`);
  }
  if ('response_regex' in expect) {
    let ok = false;
    try { ok = new RegExp('^(?:' + expect.response_regex + ')$').test(response || ''); } catch { }
    if (!ok) errors.push(`response ${JSON.stringify(response)} does not match ${expect.response_regex}`);
  }
  return errors;
}

const SPEEDS = { slow: 850, normal: 320, fast: 60 };
let storyRun = null; // { stop: bool }

async function runStory(file, story, ui) {
  const setup = story.setup || {};
  const network = (setup.vars && setup.vars.network) || Store.settings().network || 'regtest';
  const vars = Object.assign({}, (setup.vars || {}));
  delete vars.network;
  const dev = new Device({
    name: 'story: ' + story.id,
    network,
    wallet: 'real',
    flash: null,          // a story begins as the board ships: no keystore at rest
    card: null,
    cardBlocks: 4096,     // and a fresh, empty, formatted card in the slot
    varsJson: JSON.stringify(vars),
  });
  storyDevice = dev;
  showDevice(dev);
  const speed = SPEEDS[ui.speed()] ?? 320;
  storyRun = { stop: false };
  const steps = story.steps || [];
  ui.begin(story, steps.length);
  let pass = 0, fail = null, notRead = 0, stopped = false;
  try {
  for (let i = 0; i < steps.length; i++) {
    if (storyRun.stop) { stopped = true; ui.note('stopped'); break; }
    const step = steps[i];
    ui.step(i, step);
    let response = null;
    const action = step.action;
    if (action === 'click') {
      // the harness clicks by name, and the model resolves the caption; the tap of a
      // coordinate is what a finger does, not what a recorded story says
      const label = SYMBOL_ALIASES[step.label] !== undefined ? SYMBOL_ALIASES[step.label] : step.label;
      dev.command(JSON.stringify({ cmd: 'click', text: label }));
    } else if (action === 'pin') {
      dev.command(JSON.stringify({ cmd: 'pin', value: step.value }));
    } else if (action === 'mnemonic') {
      dev.command(JSON.stringify({ cmd: 'mnemonic', value: step.value }));
    } else if (action === 'digits') {
      dev.command(JSON.stringify({ cmd: 'digits', value: step.value }));
    } else if (action === 'text') {
      dev.command(JSON.stringify({ cmd: 'type', value: step.value }));
    } else if (action === 'key') {
      dev.command(JSON.stringify({ cmd: 'key', value: KEYS[step.value] !== undefined ? KEYS[step.value] : step.value }));
    } else if (action === 'host') {
      const cmd = { cmd: 'host', request: step.request };
      if (step.confirm) cmd.confirm = step.confirm;
      let firstScreen = null;
      for (const l of dev.command(JSON.stringify(cmd))) {
        try {
          const ev = JSON.parse(l);
          if (ev.event === 'host') response = ev.result;
          if (ev.event === 'screen' && firstScreen === null) firstScreen = ev;
        } catch { }
      }
      // the harness judges a driven request by the screen it opened on, not the one it left
      if (step.expect && ('screen' in step.expect) && firstScreen) dev.lastScreen = firstScreen;
    } else if (action === 'scan') {
      dev.scan(step.frame || '');
    } else if (action != null) {            // a step with no action only looks
      fail = { i, step, errors: ['unknown action ' + JSON.stringify(action)] }; ui.fail(i, step, fail.errors); break;
    }
    await sleep(Math.min(speed, 250));
    if (step.expect) {
      let errors = checkExpectation(dev.lastScreen, step.expect, response);
      if (errors.length) {
        // the harness re-reads the active screen where an update happened in place
        for (const l of dev.command(JSON.stringify({ cmd: 'screen' }))) {
          try { const ev = JSON.parse(l); if (ev.event === 'screen') dev.lastScreen = ev; } catch { }
        }
        errors = checkExpectation(dev.lastScreen, step.expect, response);
      }
      if (errors.length) { fail = { i, step, errors }; ui.fail(i, step, errors); break; }
      notRead += unreadExpectations(step.expect);
      ui.pass(i);
    }
    pass++;
    await sleep(speed);
  }
  } finally {
    storyRun = null;                     // a story that broke gives the play buttons back
  }
  ui.done(pass, steps.length, fail, stopped, notRead);
}

/* ------------------------------------------------------------------- webcam */

let camStream = null;
let camLoop = 0;

/** A code the page read — the camera, a pasted line, an image — goes to the device, and the
 *  status says what became of it: taken (whole, or as a part of a code), or not, and why.
 *  Until 2026-12-30 the status said "a frame went to the device" of every frame, the refused
 *  ones too: with the code still in view after the scan was over, the page said it of a frame
 *  the device had just refused. */
function scanFromPage(text) {
  if (!device) return;
  try {
    let taken = false, said = '';
    for (const l of device.scan(text)) {
      try {
        const ev = JSON.parse(l);
        if (ev.event === 'ack' && ev.cmd === 'qr') {
          taken = !!ev.ok;
          said = taken ? (ev.complete ? ' (the code is whole)' : ev.part !== undefined ? ` (part ${ev.part} of ${ev.of})` : '')
                       : ': ' + (ev.refused || ev.error || 'refused');
        }
      } catch { }
    }
    $('#cam-status').textContent = (taken ? 'a frame went to the device' : 'the device took no frame') + said;
  } catch {
    $('#cam-status').textContent = 'the device stopped answering — press Reset';
  }
}

async function camStart() {
  try {
    camStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    const video = $('#cam');
    video.srcObject = camStream;
    await video.play();
    $('#cam-status').textContent = 'camera on — hold a code in view';
    const tick = () => {
      if (!camStream) return;
      const video = $('#cam');
      const cv = $('#cam-frame');
      if (video.videoWidth && cv) {
        const s = Math.min(640 / video.videoWidth, 480 / video.videoHeight, 1);
        cv.width = Math.round(video.videoWidth * s);
        cv.height = Math.round(video.videoHeight * s);
        const cx = cv.getContext('2d', { willReadFrequently: true });
        cx.drawImage(video, 0, 0, cv.width, cv.height);
        const img = cx.getImageData(0, 0, cv.width, cv.height);
        let code = null;
        try { code = window.jsQR(img.data, cv.width, cv.height, { inversionAttempts: 'dontInvert' }); } catch { }
        if (code && code.data) {
          $('#cam-code').textContent = code.data.length > 200 ? code.data.slice(0, 200) + '…' : code.data;
          if (device && code.data !== camLoop.lastCode) {
            camLoop.lastCode = code.data;
            scanFromPage(code.data);
            clearTimeout(camLoop.reset);
            camLoop.reset = setTimeout(() => { if (camLoop) camLoop.lastCode = null; }, 1200);
          }
        }
      }
      camLoop.raf = requestAnimationFrame(tick);
    };
    camLoop = { lastCode: null, raf: 0 };
    tick();
  } catch (e) {
    $('#cam-status').textContent = 'camera unavailable here (' + (e.message || e) + ') — paste a code or use a file below';
  }
}

function camStop() {
  if (camLoop && camLoop.raf) cancelAnimationFrame(camLoop.raf);
  camLoop = null;
  if (camStream) { camStream.getTracks().forEach(t => t.stop()); camStream = null; }
  $('#cam-status').textContent = 'camera off';
}

/* ------------------------------------------------------------------ the page */

function activeDevice() { return device; }

function wireUI() {
  const canvas = $('#panel');
  bindPointer(canvas, activeDevice);
  document.querySelector('.tab-btn[data-tab="console"]').classList.add('active');
  document.getElementById('tab-console').classList.add('active');

  $('#console-send').addEventListener('click', sendConsole);
  $('#console-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') sendConsole(); });
  $('#console-raw').addEventListener('change', (e) => { logRaw = e.target.checked; });

  $('#btn-reset').addEventListener('click', () => {
    if (storyRun) { storyRun.stop = true; }
    closeStoryDevice();
    startOver(makeMainDevice());
  });

  $('#btn-card-in').addEventListener('click', () => {
    try {
      device.emu.insert_card(4096);
      device._consume([device.emu.opening()]);
      device.render();
    } catch (e) { logEvent({ event: 'ack', cmd: 'card', ok: false, error: String(e) }); }
  });

  $('#btn-card-out').addEventListener('click', () => {
    if (!confirm('Take the card out? The card image saved in this browser is replaced by an empty one.')) return;
    device.emu.remove_card();
    device._consume([device.emu.opening()]);
    device.render();
    Store.idbPut('card', new Uint8Array(0)).catch(() => { });
  });

  $('#btn-flash-save').addEventListener('click', () => download('specte-flash.bin', device.emu.flash_dump()));
  $('#btn-card-save').addEventListener('click', () => download('specte-card.img', device.emu.card_dump()));
  $('#btn-flash-wipe').addEventListener('click', () => {
    if (!confirm('Erase the saved keystore — its PIN and every key at rest? This cannot be undone.')) return;
    Store.clearFlash();
    startOver(makeMainDevice());
  });

  for (const [id, kind] of [['file-flash', 'flash'], ['file-card', 'card']]) {
    $('#' + id).addEventListener('change', async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (kind === 'flash') {
        if (bytes.length !== wasm_bindgen.flash_size()) {
          logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'not a flash image of the board: ' + bytes.length + ' bytes, not ' + wasm_bindgen.flash_size() + ' — nothing was replaced' });
          e.target.value = '';
          return;
        }
        if (!confirm('Replace the saved keystore with this file? The one saved now is lost.')) { e.target.value = ''; return; }
        Store.saveFlashB64(bytesToB64(bytes));
        startOver(makeMainDevice());
      } else {
        if (!(bytes.length >= 512 && bytes.length % 512 === 0 && bytes.length <= wasm_bindgen.card_max_bytes())) {
          logEvent({ event: 'ack', cmd: 'storage', ok: false, error: 'not a card image: 512-byte blocks, 32 of them to 4 MiB — nothing was replaced' });
          e.target.value = '';
          return;
        }
        if (!confirm('Replace the saved card with this file? The one saved now is lost.')) { e.target.value = ''; return; }
        const settings = Store.settings();
        const d = new Device({
          name: 'my device',
          network: settings.network || 'regtest',
          wallet: settings.wallet || 'real',
          flash: (Store.flashB64() ? b64ToBytes(Store.flashB64()) : null),
          card: bytes,
          persist: {
            saveFlash: (x) => Store.saveFlashB64(bytesToB64(x.emu.flash_dump())),
            saveCard: async (x) => { try { await Store.idbPut('card', x.emu.card_dump()); } catch { } },
          },
        });
        startOver(d);
        await Store.idbPut('card', bytes);
      }
      e.target.value = '';
    });
  }

  $('#btn-network-apply').addEventListener('click', () => {
    const s = Store.settings();
    s.network = $('#network').value;
    s.wallet = $('#wallet').value;
    Store.saveSettings(s);
    startOver(makeMainDevice());
  });

  // webcam
  $('#btn-cam-start').addEventListener('click', camStart);
  $('#btn-cam-stop').addEventListener('click', camStop);
  $('#btn-paste-scan').addEventListener('click', () => {
    const text = $('#paste-box').value.trim();
    if (!text || !device) return;
    scanFromPage(text);
  });
  $('#file-qr').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const img = new Image();
    img.src = URL.createObjectURL(file);
    await img.decode();
    const cv = document.createElement('canvas');
    const s = Math.min(900 / img.width, 900 / img.height, 1);
    cv.width = img.width * s; cv.height = img.height * s;
    cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
    const id = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height);
    let code = null;
    try { code = window.jsQR(id.data, cv.width, cv.height); } catch { }
    if (code && code.data) {
      $('#paste-box').value = code.data;
      scanFromPage(code.data);
    } else {
      $('#cam-status').textContent = 'no code found in that image';
    }
    e.target.value = '';
  });

  // stories
  $('#btn-stop-story').addEventListener('click', () => { if (storyRun) storyRun.stop = true; });
  $('#btn-close-story').addEventListener('click', () => { closeStoryDevice(); });

  // tabs
  for (const btn of document.querySelectorAll('.tab-btn')) {
    btn.addEventListener('click', () => {
      for (const b of document.querySelectorAll('.tab-btn')) b.classList.toggle('active', b === btn);
      const tab = btn.dataset.tab;
      for (const t of document.querySelectorAll('.tab')) t.classList.toggle('active', t.id === 'tab-' + tab);
    });
  }
  // drawer
  const drawer = $('#drawer');
  for (const id of ['btn-console', 'btn-stories', 'btn-scan', 'btn-storage', 'btn-help']) {
    $('#' + id).addEventListener('click', () => {
      drawer.classList.add('open');
      const tab = id.replace('btn-', '');
      for (const b of document.querySelectorAll('.tab-btn')) b.classList.toggle('active', b.dataset.tab === tab);
      for (const t of document.querySelectorAll('.tab')) t.classList.toggle('active', t.id === 'tab-' + tab);
      document.body.classList.toggle('drawer-forced', window.innerWidth <= 1000);
    });
  }
  $('#btn-drawer-close').addEventListener('click', () => drawer.classList.remove('open'));
  $('#btn-copy-qr').addEventListener('click', () => {
    const codes = device.qrPayloads();
    if (codes.length) navigator.clipboard.writeText(codes.map(c => c.text || c.hex).join('\n')).catch(() => { });
  });
}

function sendConsole() {
  const input = $('#console-input');
  const line = input.value.trim();
  if (!line || !device) return;
  input.value = '';
  device.command(line);
}

function closeStoryDevice() {
  if (storyDevice) storyDevice.free();
  storyDevice = null;
  bootMainAgain();
}

let mainDeviceKeep = null;   // the device the visitor had, while a story runs on one of its own

function bootMainAgain() {
  const kept = mainDeviceKeep;
  const d = kept || makeMainDevice();
  mainDeviceKeep = null;      // from here on the page holds it as `device`
  showMain(d, !kept);
}

/* ------------------------------------------------------------------ stories UI */

function buildStoryList() {
  const box = $('#story-list');
  box.innerHTML = '';
  const filter = ($('#story-filter').value || '').toLowerCase();
  for (const [file, data] of Object.entries(STORY_DATA)) {
    const group = document.createElement('div');
    group.className = 'story-group';
    const head = document.createElement('div');
    head.className = 'story-file';
    head.textContent = file + ' — ' + (data.description || '');
    group.appendChild(head);
    for (const story of data.stories || []) {
      const hay = (story.id + ' ' + story.title + ' ' + (story.tags || []).join(' ')).toLowerCase();
      if (filter && !hay.includes(filter)) continue;
      const row = document.createElement('div');
      row.className = 'story-row';
      const meta = document.createElement('div');
      meta.className = 'story-meta';
      const b = document.createElement('button');
      b.className = 'play';
      b.textContent = '▶';
      b.title = 'play this story on the device';
      b.addEventListener('click', () => {
        if (storyRun) return;
        // a story on the heels of another keeps the device the visitor had, not the story's
        if (!storyDevice || storyDevice.freed) mainDeviceKeep = device;
        runStory(file, story, storyUI).catch(err => {
          $('#story-status').textContent = 'the story broke: ' + (err && err.message ? err.message : err);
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
      (story.tags || []).forEach(t => {
        const c = document.createElement('span');
        c.className = 'tag';
        c.textContent = t;
        tags.appendChild(c);
      });
      meta.appendChild(tags);
      row.appendChild(meta);
      group.appendChild(row);
    }
    if (group.children.length > 1) box.appendChild(group);
  }
}

const storyUI = {
  speed: () => $('#story-speed').value,
  begin(story, n) {
    $('#story-status').textContent = 'playing ' + story.id + ' · ' + n + ' steps';
    $('#story-progress').style.width = '0%';
    $('#story-step').textContent = '';
    $('#story-result').textContent = '';
    $('#btn-stop-story').style.display = '';
    $('#btn-close-story').style.display = 'none';
  },
  step(i, step) {
    const what = step.action
      ? step.action + (step.label ? ' ' + JSON.stringify(step.label) : (step.value ? ' ' + JSON.stringify(step.value) : (step.request ? ' ' + JSON.stringify(step.request) : '')))
      : '(check)';
    $('#story-step').textContent = `step ${i + 1}: ${what}`;
  },
  pass() { },
  fail(i, step, errors) {
    $('#story-result').innerHTML = '';
    const box = $('#story-result');
    const head = document.createElement('div');
    head.className = 'fail-head';
    head.textContent = `✗ step ${i + 1} (${step.action || 'check'}) — the screen was not what the story says:`;
    box.appendChild(head);
    for (const e of errors) {
      const line = document.createElement('div');
      line.className = 'fail-line';
      line.textContent = '· ' + e;
      box.appendChild(line);
    }
  },
  done(pass, total, fail, stopped, notRead) {
    $('#btn-stop-story').style.display = 'none';
    $('#btn-close-story').style.display = '';
    if (fail) {
      $('#story-status').textContent = `failed at step ${fail.i + 1} of ${total}`;
    } else if (stopped) {
      $('#story-status').textContent = `stopped after ${pass} of ${total} steps`;
    } else {
      $('#story-status').textContent = `✓ the story ran whole: ${total} steps, every screen as it says` + (notRead ? ` — ${notRead} expectation${notRead > 1 ? 's' : ''} not read (signatures of a PSBT: not compared in this runner yet)` : '');
      $('#story-result').innerHTML = '<div class="ok-line">Every screen matched. This is the real wallet replaying the acceptance suite of the firmware.</div>';
    }
    $('#story-progress').style.width = '100%';
  },
  note(t) { $('#story-status').textContent = t; },
};

/* ---------------------------------------------------------------------- boot */

// The warning of the research build: the modal is on every load, only its button puts it away,
// and until then the page behind it is inert — no key, no click, no Reset reaches the device.
// Without the modal the page does not run at all.
function wireWarning() {
  const modal = document.getElementById('warn-modal');
  const accept = document.getElementById('warn-accept');
  if (!modal || !accept) throw new Error('the warning of the research build is missing from the page: the page does not run');
  return new Promise((resolve) => {
    accept.addEventListener('click', () => {
      modal.classList.add('hidden');
      modal.setAttribute('aria-hidden', 'true');
      for (const id of ['page-header', 'page-main']) { const el = document.getElementById(id); if (el) el.removeAttribute('inert'); }
      logEvent({ event: 'warning', said: 'the research build was acknowledged', at: new Date().toISOString() });
      resolve();
    }, { once: true });
  });
}

async function main() {
  const accepted = wireWarning();
  if (!window.crypto || typeof window.crypto.getRandomValues !== 'function') {
    throw new Error('this browser has no crypto.getRandomValues: the device cannot draw entropy, and does not boot');
  }
  const wasmB64 = document.getElementById('specte-wasm-b64').textContent.trim();
  await wasm_bindgen({ module_or_path: b64ToBytes(wasmB64) });   // the one form the glue asks for: no warning in the console
  STORY_DATA = JSON.parse(document.getElementById('specte-stories').textContent);
  const settings = Store.settings();
  $('#network').value = settings.network || 'regtest';
  $('#wallet').value = settings.wallet || 'real';
  SYMBOL_ALIASES = (STORY_DATA['legacy_v1.json'] && STORY_DATA['legacy_v1.json'].symbol_aliases) || {};
  wireUI();
  await accepted;                        // nothing of the device runs before the warning is acknowledged
  const d = await bootFromStore();
  showMain(d, true);
  buildStoryList();
  $('#story-filter').addEventListener('input', buildStoryList);
  setInterval(() => {
    if (device && !document.hidden) { try { device.poll(); } catch { /* the device is gone; Reset brings it back */ } }
  }, 300);
  window.addEventListener('resize', () => { if (device) device.render(); });
}

main().catch(err => {
  console.error('specte failed to boot:', err);
  const chip = document.getElementById('chip-screen');
  if (chip) chip.textContent = 'boot failed: ' + (err && err.message ? err.message : err);
});
window.addEventListener('unhandledrejection', (e) => {
  console.error('specte rejection:', e.reason);
});
