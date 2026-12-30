// Trace a story step by step against the wasm device.
'use strict';
const fs = require('fs');
const path = require('path');
// The glue of the node target, where tools/wasm-emulator/build.sh puts it, unless the
// environment names another (SPECTE_WASM_GLUE).
const wasm = require(process.env.SPECTE_WASM_GLUE || path.resolve(__dirname, '../../../build/wasm-emulator/nodejs/specte_wasm.js'));

// the root of the tree: the stories are read from spec/stories there
const ROOT = process.env.SPECTE_ROOT || path.resolve(__dirname, '../../..');

function evs(x) {
  const lines = typeof x === 'string' ? x : (typeof x.lines === 'function' ? x.lines() : String(x));
  return lines.split('\n').filter(l => l.trim())
    .map(l => { try { return JSON.parse(l); } catch { return null; } })
    .filter(ev => ev && typeof ev === 'object');
}

function show(x) {
  for (const ev of evs(x)) {
    if (ev.event === 'screen') console.log('  screen:', ev.template, '|', String(ev.title || '').replace(/\n/g, '⏎').slice(0, 70), '| btns:', JSON.stringify((ev.buttons || []).map(b => b.text)));
    else if (ev.event === 'ack' && !ev.ok) console.log('  ACK-ERR:', ev.cmd, String(ev.error || '').slice(0, 120));
    else if (ev.event === 'host') console.log('  HOST:', String(ev.result || '').slice(0, 100));
  }
}

async function main() {
  await wasm;
  const [file, id] = process.argv[2].split('#');
  const data = JSON.parse(fs.readFileSync(`${ROOT}/spec/stories/${file}`, 'utf8'));
  const story = data.stories.find(s => s.id === id);
  if (!story) { console.log('story not found'); process.exit(2); }
  const vars = JSON.stringify(Object.fromEntries(Object.entries((story.setup || {}).vars || {}).filter(([k]) => k !== 'network')));
  const network = (story.setup.vars && story.setup.vars.network) || 'regtest';
  const emu = new wasm.Emulator(network, 'real', null, null, vars);
  emu.insert_card(4096);
  const seed = new Uint8Array(64 * 1024); let x = 12345678;
  for (let i = 0; i < seed.length; i++) { x = (x * 1103515245 + 12345) >>> 0; seed[i] = (x >>> 16) & 0xFF; }
  emu.seed_entropy(seed);
  console.log('story:', story.id, '| vars:', vars || '(none)');
  show(emu.opening());
  const KEYS = { '<OK>': '\uf00c', '<CLOSE>': '\uf00d', '<LEFT>': '\uf053', '<RIGHT>': '\uf054', '<UP>': '\uf077', '<DOWN>': '\uf078', '<BACK>': '\uf053 Back', '<DONE>': '\uf00c Done', '<SPACE>': '[    space    ]' };
  const upto = process.argv[3] ? parseInt(process.argv[3]) : story.steps.length;
  for (const [i, step] of story.steps.slice(0, upto).entries()) {
    const a = step.action;
    console.log('-- step', i, a || '(expect)', JSON.stringify(step.label || step.value || step.request || '').slice(0, 90));
    if (!a) continue;
    if (a === 'click') {
      const label = (data.symbol_aliases || {})[step.label] !== undefined ? (data.symbol_aliases || {})[step.label] : step.label;
      const op = emu.tap_text(label);
      show(op);
      if (op.lines().includes('no button')) { console.log('  (fallback cmd click)'); show(emu.command(JSON.stringify({ cmd: 'click', text: label }))); }
    }
    else if (a === 'pin') show(emu.command(JSON.stringify({ cmd: 'pin', value: step.value })));
    else if (a === 'mnemonic') show(emu.command(JSON.stringify({ cmd: 'mnemonic', value: step.value })));
    else if (a === 'digits') show(emu.command(JSON.stringify({ cmd: 'digits', value: step.value })));
    else if (a === 'text') show(emu.command(JSON.stringify({ cmd: 'type', value: step.value })));
    else if (a === 'key') show(emu.command(JSON.stringify({ cmd: 'key', value: KEYS[step.value] !== undefined ? KEYS[step.value] : step.value })));
    else if (a === 'host') { const cmd = { cmd: 'host', request: step.request }; if (step.confirm) cmd.confirm = step.confirm; show(emu.command(JSON.stringify(cmd))); }
  }
}

main().catch(e => { console.error('crash:', e); process.exit(2); });
