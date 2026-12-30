// Headless smoke test of the wasm device: the same calls the browser makes, through the
// typed device wrapper.
//
//   node tools/wasm-emulator/harness/smoke.ts      -> ALL OK, or the list of what failed
import { Device, HEIGHT, WIDTH } from '../src/device.ts';
import { isScreen, type AckEvent, type HostEvent, type Module, type WireEvent } from '../src/module.ts';
import { entropy, loadModule } from '../src/node.ts';

const MNEMONIC = 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about';

let failures = 0;
function check(name: string, cond: boolean, extra?: string): void {
  if (cond) console.log(`  ok   ${name}`);
  else {
    failures++;
    console.log(`  FAIL ${name}${extra ? ' — ' + extra : ''}`);
  }
}
const screens = (evs: WireEvent[]) => evs.filter(isScreen);
const acks = (evs: WireEvent[]) => evs.filter((e): e is AckEvent => e.event === 'ack');
const hosts = (evs: WireEvent[]) => evs.filter((e): e is HostEvent => e.event === 'host');
const template = (evs: WireEvent[]): string | undefined => screens(evs).at(-1)?.template;

/** The module reads the expectations itself: the twelfth key included. */
function checkTheReader(mod: Module, shown: WireEvent | null): void {
  const event = JSON.stringify(shown);
  const pass = mod.check_expectation('smoke', 0, event, JSON.stringify({ screen: 'menu', buttons: ['Wallets'] }), null);
  check('the module reads an expectation the story passes', pass.length === 0, JSON.stringify(pass));
  const fail = mod.check_expectation('smoke', 0, event, JSON.stringify({ screen: 'pin', response_psbt_sigs_like: 'x' }), 'y');
  check('the module reads an expectation the story fails', fail.length === 2 && fail[0]?.includes('response_psbt_sigs_like: cannot compare') === true && fail[1]?.includes('screen: expected "pin"') === true, JSON.stringify(fail));
  const vector = mod.check_expectation('smoke', 0, event, JSON.stringify({ response_psbt_sigs_like: 'cHNidP8B' }), 'cHNidP8B');
  check('a PSBT that is the vector itself passes', vector.length === 0, JSON.stringify(vector));
}

async function main(): Promise<void> {
  const mod = loadModule();

  console.log('== boot (regtest, real wallet, no flash, no card)');
  const dev = new Device(mod);
  const opening = screens(dev.opening());
  check('opening screen event', opening.length === 1, JSON.stringify(opening[0]).slice(0, 120));

  const id = dev.command('!identity')[0];
  check('board is browser', id?.['board'] === 'browser', JSON.stringify(id));
  check('crypto is the real wallet', id?.['crypto'] === 'specte-wallet', JSON.stringify(id?.['crypto']));

  console.log('== PIN setup');
  dev.command(JSON.stringify({ cmd: 'pin', value: '1234' }));
  let evs = dev.command(JSON.stringify({ cmd: 'pin', value: '1234' }));
  check('menu after pin set', template(evs) === 'menu', JSON.stringify(screens(evs).at(-1)));

  console.log('== recover the test mnemonic, then Done (as the stories do)');
  dev.command(JSON.stringify({ cmd: 'click', text: 'Enter recovery phrase' }));
  evs = dev.command(JSON.stringify({ cmd: 'mnemonic', value: MNEMONIC }));
  check('mnemonic screen before Done', template(evs) === 'mnemonic_recover', JSON.stringify(screens(evs).at(-1)));
  evs = dev.tapText('\uf00c Done');
  if (template(evs) !== 'menu') {
    console.log('   tap_text failed; screens:', JSON.stringify(screens(evs)), 'acks:', JSON.stringify(acks(evs)));
    evs = dev.command(JSON.stringify({ cmd: 'click', text: '\uf00c Done' }));
    console.log('   after cmd click:', template(evs) ?? 'none');
  }
  check('menu after Done', template(evs) === 'menu', JSON.stringify(screens(evs).at(-1)));
  checkTheReader(mod, dev.lastScreen);

  console.log('== host: fingerprint of the BIP-39 vector');
  evs = dev.command(JSON.stringify({ cmd: 'host', request: 'fingerprint' }));
  const hostEv = hosts(evs)[0];
  check('fingerprint is 73c5da0a', hostEv?.result === '73c5da0a', JSON.stringify(hostEv));

  console.log('== wallets → Default address screen with a QR');
  evs = dev.command(JSON.stringify({ cmd: 'click', text: 'Wallets' }));
  check('wallets menu', template(evs) === 'menu', JSON.stringify(screens(evs).at(-1)));
  evs = dev.tapText('Default');
  check('address screen', template(evs) === 'wallet_address', JSON.stringify(screens(evs).at(-1)));
  const codes = dev.qrPayloads();
  check('address screen shows a code', codes.length >= 1, JSON.stringify(codes).slice(0, 200));
  if (codes.length) console.log('   code text starts:', codes[0]?.text.slice(0, 42));

  console.log('== scan a frame with no scan open → refused with a reason');
  evs = dev.scan('hello');
  console.log('   scan ack:', JSON.stringify(acks(evs)));
  check('the frame is refused with a reason', acks(evs)[0]?.ok === false && typeof acks(evs)[0]?.error === 'string');

  console.log('== quit → the device starts over');
  evs = dev.command('quit');
  check('over flag set', dev.over === true);
  check('fresh boot screen', screens(dev.opening()).length === 1);
  dev.free();

  console.log('== flash keystore at rest (a host harness seeds the entropy first)');
  const seed = entropy(987654321);
  const flash = new Uint8Array(mod.flash_size()).fill(0xff);
  const dev3 = new Device(mod, { flash });
  dev3.emu.seed_entropy(seed);
  dev3.reboot(); // the keystore draws its device secret on this boot, from the seeded pool
  const id3 = dev3.command('!identity')[0];
  check('identity says keystore flash', id3?.['keystore'] === 'flash', JSON.stringify(id3));
  const scr3 = screens(dev3.opening()).at(-1);
  check('first boot offers PIN setup', scr3?.template === 'pin' && /Choose/.test(scr3.title ?? ''), JSON.stringify(scr3));
  dev3.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  dev3.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  dev3.command(JSON.stringify({ cmd: 'click', text: 'Enter recovery phrase' }));
  dev3.command(JSON.stringify({ cmd: 'mnemonic', value: MNEMONIC }));
  dev3.tapText('\uf00c Done');
  const flashAfter = dev3.flashDump();
  check('flash has content', flashAfter.some((b) => b !== 0xff));
  dev3.free();

  const dev4 = new Device(mod, { flash: flashAfter });
  dev4.emu.seed_entropy(seed);
  dev4.reboot();
  const boot4 = screens(dev4.opening()).at(-1);
  check('boot on saved flash asks for the PIN', boot4?.template === 'pin' && /Enter your PIN/.test(boot4.title ?? ''), JSON.stringify(boot4));
  evs = dev4.command(JSON.stringify({ cmd: 'pin', value: '9999' }));
  const unlockAck = acks(evs)[0];
  check('the right PIN unlocks: the no-key home menu (parity with the loopback)', template(evs) === 'menu' && unlockAck?.ok === true, JSON.stringify(screens(evs).at(-1)) + ' / ' + JSON.stringify(unlockAck));
  const fp4 = hosts(dev4.command(JSON.stringify({ cmd: 'host', request: 'fingerprint' })))[0];
  check('wallet locked again after reboot (words live in RAM, as on the board)', fp4?.result === 'error: Device is locked', JSON.stringify(fp4));
  dev4.free();

  console.log('== card (fresh 2 MiB, formatted, mounted)');
  const dev5 = new Device(mod, { flash: flashAfter, cardBlocks: 4096 });
  const id5 = dev5.command('!identity')[0];
  check('identity says card image', id5?.['storage'] === 'image', JSON.stringify(id5));
  const cardDump = dev5.cardDump();
  check('card image holds a FAT volume', cardDump[510] === 0x55 && cardDump[511] === 0xaa, `510=${cardDump[510]} 511=${cardDump[511]}`);

  console.log('== render');
  const frame = dev5.frame();
  check('frame is 480*800*4 bytes', frame.length === WIDTH * HEIGHT * 4, String(frame.length));
  check('frame has content', frame.some((b) => b !== 0));
  check('poll works', Array.isArray(dev5.poll()));
  dev5.free();

  console.log(failures ? `\n${failures} FAILURES` : '\nALL OK');
  process.exit(failures ? 1 : 0);
}

main().catch((e: unknown) => {
  console.error('crash:', e);
  process.exit(2);
});
