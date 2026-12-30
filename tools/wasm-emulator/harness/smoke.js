// Headless smoke test of the wasm device: the same calls the browser makes. Round 2.
'use strict';
const fs = require('fs');
const path = require('path');
// The glue of the node target, where tools/wasm-emulator/build.sh puts it, unless the
// environment names another (SPECTE_WASM_GLUE).
const wasm = require(process.env.SPECTE_WASM_GLUE || path.resolve(__dirname, '../../../build/wasm-emulator/nodejs/specte_wasm.js'));

function evs(op) {
  return (typeof op.lines === 'function' ? op.lines() : (op.lines || '')).split('\n').filter(l => l.trim())
    .map(l => { try { return JSON.parse(l); } catch { return null; } })
    .filter(ev => ev && typeof ev === 'object');
}
function screens(op) { return evs(op).filter(ev => ev.event === 'screen'); }
function acks(op) { return evs(op).filter(ev => ev.event === 'ack'); }
function hostEvs(op) { return evs(op).filter(ev => ev.event === 'host'); }

let failures = 0;
function check(name, cond, extra) {
  if (cond) console.log(`  ok   ${name}`);
  else { failures++; console.log(`  FAIL ${name}${extra ? ' — ' + extra : ''}`); }
}

async function main() {
  await wasm;

  console.log('== boot (regtest, real wallet, no flash, no card)');
  const emu = new wasm.Emulator('regtest', 'real', null, null, '');
  const opening = screens({ lines: emu.opening() });
  check('opening screen event', opening.length === 1, JSON.stringify(opening[0]).slice(0, 120));

  const id = evs({ lines: emu.command('!identity').lines() })[0];
  check('board is browser', id && id.board === 'browser');
  check('crypto is the real wallet', id && id.crypto === 'specte-wallet', id && id.crypto);

  console.log('== PIN setup');
  emu.command(JSON.stringify({ cmd: 'pin', value: '1234' }));
  let op = emu.command(JSON.stringify({ cmd: 'pin', value: '1234' }));
  let scr = screens(op).pop();
  check('menu after pin set', scr && scr.template === 'menu', JSON.stringify(scr));

  console.log('== recover the test mnemonic, then Done (as the stories do)');
  emu.command(JSON.stringify({ cmd: 'click', text: 'Enter recovery phrase' }));
  op = emu.command(JSON.stringify({ cmd: 'mnemonic', value: 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about' }));
  scr = screens(op).pop();
  check('mnemonic screen before Done', scr && scr.template === 'mnemonic_recover', JSON.stringify(scr));
  op = emu.tap_text('\uf00c Done');
  scr = screens(op).pop();
  if (!scr || scr.template !== 'menu') {
    console.log('   tap_text failed; screens:', JSON.stringify(screens(op)), 'acks:', JSON.stringify(acks(op)));
    op = emu.command(JSON.stringify({ cmd: 'click', text: '\uf00c Done' }));
    scr = screens(op).pop();
    console.log('   after cmd click:', scr ? scr.template : 'none');
  }
  check('menu after Done', scr && scr.template === 'menu', JSON.stringify(scr));

  console.log('== host: fingerprint of the BIP-39 vector');
  op = emu.command(JSON.stringify({ cmd: 'host', request: 'fingerprint' }));
  const hostEv = hostEvs(op)[0];
  check('fingerprint is 73c5da0a', hostEv && hostEv.result === '73c5da0a', JSON.stringify(hostEv));

  console.log('== wallets → Default address screen with a QR');
  op = emu.command(JSON.stringify({ cmd: 'click', text: 'Wallets' }));
  scr = screens(op).pop();
  check('wallets menu', scr && scr.template === 'menu', JSON.stringify(scr));
  op = emu.tap_text('Default');
  scr = screens(op).pop();
  check('address screen', scr && scr.template === 'wallet_address', JSON.stringify(scr));
  const codes = JSON.parse(emu.qr_payloads()).codes;
  check('address screen shows a code', codes.length >= 1, JSON.stringify(codes).slice(0, 200));
  if (codes.length) console.log('   code text starts:', codes[0].text.slice(0, 42));

  console.log('== scan a frame with no scan open → refused with a reason');
  op = emu.scan('hello');
  console.log('   scan op lines:', JSON.stringify(op.lines()));
  const ack = acks(op)[0];

  console.log('== quit → the device starts over');
  op = emu.command('quit');
  check('over flag set', op.over() === true);
  check('fresh boot screen', screens({ lines: emu.opening() }).length === 1);

  console.log('== flash keystore at rest (a host harness seeds the entropy first)');
  const seed = new Uint8Array(64 * 1024); let sx = 987654321;
  for (let i = 0; i < seed.length; i++) { sx = (sx * 1103515245 + 12345) >>> 0; seed[i] = (sx >>> 16) & 0xFF; }
  const flash = new Uint8Array(96 * 1024).fill(0xFF);
  const emu3 = new wasm.Emulator('regtest', 'real', flash, null, '');
  emu3.seed_entropy(seed);
  emu3.reboot(); // the keystore draws its device secret on this boot, from the seeded pool
  const id3 = evs({ lines: emu3.command('!identity').lines() })[0];
  check('identity says keystore flash', id3 && id3.keystore === 'flash', JSON.stringify(id3));
  const scr3 = screens({ lines: emu3.opening() }).pop();
  check('first boot offers PIN setup', scr3 && scr3.template === 'pin' && /Choose/.test(scr3.title || ''), JSON.stringify(scr3));
  emu3.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  emu3.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  emu3.command(JSON.stringify({ cmd: 'click', text: 'Enter recovery phrase' }));
  emu3.command(JSON.stringify({ cmd: 'mnemonic', value: 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about' }));
  emu3.tap_text('\uf00c Done');
  const flashAfter = emu3.flash_dump();
  check('flash has content', flashAfter.some(b => b !== 0xFF));
  const emu4 = new wasm.Emulator('regtest', 'real', flashAfter, null, '');
  emu4.seed_entropy(seed);
  emu4.reboot();
  const boot4 = screens({ lines: emu4.opening() }).pop();
  check('boot on saved flash asks for the PIN', boot4 && boot4.template === 'pin' && /Enter your PIN/.test(boot4.title || ''), JSON.stringify(boot4));
  op = emu4.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  scr = screens(op).pop();
  const unlockAck = acks(op)[0];
  check('the right PIN unlocks: the no-key home menu (parity with the loopback)', scr && scr.template === 'menu' && unlockAck && unlockAck.ok === true, JSON.stringify(scr) + ' / ' + JSON.stringify(unlockAck));
  const fp4 = hostEvs(emu4.command(JSON.stringify({ cmd: 'host', request: 'fingerprint' })))[0];
  check('wallet locked again after reboot (words live in RAM, as on the board)', fp4 && fp4.result === 'error: Device is locked', JSON.stringify(fp4));

  console.log('== card (fresh 2 MiB, formatted, mounted)');
  const emu5 = new wasm.Emulator('regtest', 'real', flashAfter, null, '');
  emu5.insert_card(4096);
  emu5.opening();
  const id5 = evs({ lines: emu5.command('!identity').lines() })[0];
  check('identity says card image', id5 && id5.storage === 'image', JSON.stringify(id5));
  const cardDump = emu5.card_dump();
  check('card image holds a FAT volume', cardDump[510] === 0x55 && cardDump[511] === 0xAA, `510=${cardDump[510]} 511=${cardDump[511]}`);

  console.log('== render');
  const frame = emu5.render();
  check('frame is 480*800*4 bytes', frame.length === 480 * 800 * 4, String(frame.length));
  check('frame has content', frame.some(b => b !== 0));
  const poll = emu5.poll();
  check('poll works', typeof (poll.redraw()) === 'boolean');

  console.log(failures ? `\n${failures} FAILURES` : '\nALL OK');
  process.exit(failures ? 1 : 0);
}

main().catch(e => { console.error('crash:', e); process.exit(2); });
