// Replay real stories of the acceptance suite against the wasm device.
'use strict';
const fs = require('fs');
const path = require('path');
// The glue of the node target, where tools/wasm-emulator/build.sh puts it, unless the
// environment names another (SPECTE_WASM_GLUE).
const wasm = require(process.env.SPECTE_WASM_GLUE || path.resolve(__dirname, '../../../build/wasm-emulator/nodejs/specte_wasm.js'));

const KEYS = {
  '<OK>': '\uf00c', '<CLOSE>': '\uf00d', '<LEFT>': '\uf053', '<RIGHT>': '\uf054',
  '<UP>': '\uf077', '<DOWN>': '\uf078', '<BACK>': '\uf053 Back', '<DONE>': '\uf00c Done',
  '<SPACE>': '[    space    ]',
};

function evs(op) {
  return (typeof op.lines === 'function' ? op.lines() : (op.lines || '')).split('\n').filter(l => l.trim())
    .map(l => { try { return JSON.parse(l); } catch { return null; } })
    .filter(ev => ev && typeof ev === 'object');
}

function normalizeLabel(label) {
  if (label == null) return '';
  const stripped = label.replace(/[\uF000-\uF0FF]+|\s+/g, '');
  return stripped || label;
}

function checkExpectation(snap, expect, response, aliases) {
  const errors = [];
  if (!snap) return ['no screen'];
  const tpl = snap.template || snap.screen;
  if ('screen' in expect && tpl !== expect.screen) errors.push(`screen: want ${expect.screen}, got ${tpl}`);
  if ('title' in expect && (snap.title || '') !== expect.title) errors.push(`title: want ${JSON.stringify(expect.title)}, got ${JSON.stringify(snap.title)}`);
  if ('title_contains' in expect && !(snap.title || '').includes(expect.title_contains)) errors.push(`title_contains ${JSON.stringify(expect.title_contains)}`);
  if ('title_prefix' in expect && !(snap.title || '').trimStart().startsWith(expect.title_prefix)) errors.push(`title_prefix ${JSON.stringify(expect.title_prefix)} got ${JSON.stringify(snap.title)}`);
  if ('note' in expect && (snap.note || '') !== expect.note && !(snap.labels || []).includes(expect.note)) errors.push(`note: want ${JSON.stringify(expect.note)} got ${JSON.stringify(snap.note)}`);
  if ('note_prefix' in expect && !(snap.note || '').trimStart().startsWith(expect.note_prefix) && !(snap.labels || []).some(l => (l || '').trimStart().startsWith(expect.note_prefix))) errors.push(`note should start with ${JSON.stringify(expect.note_prefix)}, got ${JSON.stringify(snap.note)}`);
  if ('message' in expect) {
    const texts = [snap.title, snap.note, snap.message].filter(Boolean).concat(snap.labels || []);
    if (!texts.includes(expect.message)) errors.push(`message ${JSON.stringify(expect.message)} not on screen`);
  }
  if ('buttons' in expect || 'buttons_exact' in expect) {
    const have = (snap.buttons || []).map(b => normalizeLabel(b.text));
    const exp = b => normalizeLabel(aliases[b] !== undefined ? aliases[b] : b);
    if ('buttons' in expect) for (const b of expect.buttons) {
      if (!have.includes(exp(b))) errors.push(`button ${JSON.stringify(b)} missing; have ${JSON.stringify(snap.buttons.map(b => b.text))}`);
    }
    if ('buttons_exact' in expect) {
      const want = expect.buttons_exact.map(exp);
      if (JSON.stringify(want) !== JSON.stringify(have)) errors.push(`buttons_exact: want ${JSON.stringify(expect.buttons_exact)} got ${JSON.stringify(snap.buttons.map(b => b.text))}`);
    }
  }
  if ('response' in expect && response !== expect.response) errors.push(`response: want ${JSON.stringify(expect.response)} got ${JSON.stringify(response)}`);
  if ('response_regex' in expect) {
    let ok = false;
    try { ok = new RegExp('^(?:' + expect.response_regex + ')$').test(response || ''); } catch { }
    if (!ok) errors.push(`response_regex ${expect.response_regex} vs ${JSON.stringify(response)}`);
  }
  return errors;
}

// The one expectation key this runner does not read yet: counted per story, never passed in
// silence (the comparison of the partial signatures of a signed PSBT waits for the typed runner).
const UNREAD_KEYS = ['response_psbt_sigs_like'];
const READ_KEYS = ['screen', 'title', 'title_prefix', 'title_contains', 'buttons', 'buttons_exact', 'note', 'note_prefix', 'message', 'response', 'response_regex'];
function unreadExpectations(expect) {
  let n = 0;
  for (const k of UNREAD_KEYS) if (k in expect) n++;
  for (const k of Object.keys(expect)) if (!READ_KEYS.includes(k) && !UNREAD_KEYS.includes(k)) throw new Error('a key of an expectation no runner knows: ' + k);
  return n;
}

function setupVarsJson(story) {
  const v = (story && story.setup && story.setup.vars) || {};
  const out = {};
  for (const [k, val] of Object.entries(v)) { if (k !== 'network') out[k] = val; }
  return JSON.stringify(out);
}

async function runStory(emu, story, aliases) {
  const steps = story.steps || [];
  let last = null, unread = 0;
  for (const ev of evs({ lines: emu.opening() })) if (ev.event === 'screen') last = ev;
  let response = null;
  const track = (op) => { for (const ev of evs(op)) if (ev.event === 'screen') last = ev; return op; };
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    response = null;
    const action = step.action;
    if (action === 'click') {
      // the harness clicks by name, and the model resolves the caption; the tap of a
      // coordinate is what a finger does, not what a recorded story says
      const label = aliases[step.label] !== undefined ? aliases[step.label] : step.label;
      track(emu.command(JSON.stringify({ cmd: 'click', text: label })));
    } else if (action === 'pin') {
      track(emu.command(JSON.stringify({ cmd: 'pin', value: step.value })));
    } else if (action === 'mnemonic') {
      track(emu.command(JSON.stringify({ cmd: 'mnemonic', value: step.value })));
    } else if (action === 'digits') {
      track(emu.command(JSON.stringify({ cmd: 'digits', value: step.value })));
    } else if (action === 'text') {
      track(emu.command(JSON.stringify({ cmd: 'type', value: step.value })));
    } else if (action === 'key') {
      track(emu.command(JSON.stringify({ cmd: 'key', value: KEYS[step.value] !== undefined ? KEYS[step.value] : step.value })));
    } else if (action === 'host') {
      const cmd = { cmd: 'host', request: step.request };
      if (step.confirm) cmd.confirm = step.confirm;
      let firstScreen = null;
      for (const ev of evs(track(emu.command(JSON.stringify(cmd))))) {
        if (ev.event === 'host') response = ev.result;
        if (ev.event === 'screen' && firstScreen === null) firstScreen = ev;
      }
      // the harness judges a driven request by the screen it opened on, not the one it left
      if (step.expect && ('screen' in step.expect) && firstScreen) last = firstScreen;
    } else if (action != null) return { ok: false, at: i, step, errors: ['unknown action ' + JSON.stringify(action)], last };   // a step with no action only looks
    if (step.expect) {
      let errors = checkExpectation(last, step.expect, response, aliases);
      if (errors.length) {
        // the harness re-reads the active screen where an update happened in place
        for (const ev of evs(emu.command(JSON.stringify({ cmd: 'screen' })))) {
          if (ev.event === 'screen') last = ev;
        }
        errors = checkExpectation(last, step.expect, response, aliases);
      }
      if (errors.length) return { ok: false, at: i, step, errors, last };
      unread += unreadExpectations(step.expect);
    }
  }
  return { ok: true, at: steps.length, unread };
}

async function main() {
  await wasm;
  // the root of the tree: the stories are read from spec/stories there
  const root = process.env.SPECTE_ROOT || path.resolve(__dirname, '../../..');
  const legacy = JSON.parse(fs.readFileSync(root + '/spec/stories/legacy_v1.json', 'utf8'));
  const qrData = JSON.parse(fs.readFileSync(root + '/spec/stories/qr_payloads_v1.json', 'utf8'));
  const aliases = legacy.symbol_aliases || {};

  // every story of the suite
  const picks = [];
  const files = { 'legacy_v1.json': legacy };
  for (const f of ['qr_payloads_v1.json', 'divergences_v1.json', 'ways_back_v1.json', 'wallet_types_v1.json', 'sd_host_v1.json', 'recorded.json', 'recorded_edges.json', 'research.json']) {
    try { files[f] = JSON.parse(fs.readFileSync(root + '/spec/stories/' + f, 'utf8')); } catch (e) { console.log('  (skip', f, ')'); }
  }
  const limit = process.argv[2] ? parseInt(process.argv[2]) : Infinity;
  outer: for (const [file, data] of Object.entries(files)) {
    for (const st of data.stories || []) {
      picks.push([file, st]);
      if (picks.length >= limit) break outer;
    }
  }

  let pass = 0, fail = 0, notRead = 0;
  for (const [file, story] of picks) {
    const setup = story.setup || {};
    const network = (setup.vars && setup.vars.network) || 'regtest';
    const emu = new wasm.Emulator(network, 'real', null, null, setupVarsJson(story));
    emu.insert_card(4096);
    const seed = new Uint8Array(64 * 1024);
    let x = 0x12345678;
    for (let i = 0; i < seed.length; i++) { x = (x * 1103515245 + 12345) >>> 0; seed[i] = (x >>> 16) & 0xFF; }
    emu.seed_entropy(seed);
    emu.opening();
    const r = await runStory(emu, story, aliases);
    if (r.ok) { pass++; notRead += r.unread || 0; console.log(`  ok   ${story.id} (${r.at} steps${r.unread ? `, ${r.unread} expectation${r.unread > 1 ? 's' : ''} not read` : ''})`); }
    else {
      fail++;
      console.log(`  FAIL ${story.id} at step ${r.at + 1} (${r.step.action})`);
      for (const e of r.errors) console.log('       · ' + e);
      console.log('       screen was: ' + JSON.stringify({ template: (r.last || {}).template, title: (r.last || {}).title, buttons: ((r.last || {}).buttons || []).map(b => b.text) }));
    }
    try { emu.free(); } catch { }
  }
  if (notRead) console.log(`\n${notRead} expectation${notRead > 1 ? 's' : ''} not read (response_psbt_sigs_like: the partial signatures of a signed PSBT are not compared in this runner yet)`);
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
}

main().catch(e => { console.error('crash:', e); process.exit(2); });
