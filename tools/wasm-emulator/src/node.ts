/**
 * The module under node, and what every harness needs to drive a story on it.
 *
 * Paths are the tree's: the glue and the root are resolved from this file's own place, and
 * the environment names another (`SPECTE_WASM_GLUE`, `SPECTE_ROOT`). Node runs TypeScript
 * itself here (22.18 or later: no build for the harnesses); the page alone is bundled.
 */
import { readdirSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { Device, networkOf } from './device.ts';
import { isModule, type Module } from './module.ts';
import { setupNetwork, setupVars, type Story, type StoryFile } from './runner.ts';

/** The root of the tree, unless `SPECTE_ROOT` names another. */
export function root(): string {
  return process.env.SPECTE_ROOT || path.resolve(import.meta.dirname, '../../..');
}

/** The module of the board: the glue of the node target where `tools/wasm-emulator/build.sh`
 * puts it, unless `SPECTE_WASM_GLUE` names another. */
export function loadModule(): Module {
  const glue = process.env.SPECTE_WASM_GLUE || path.resolve(import.meta.dirname, '../../../build/wasm-emulator/nodejs/specte_wasm.js');
  const mod: unknown = createRequire(import.meta.url)(glue);
  if (!isModule(mod)) {
    throw new Error(`${glue} is not the module of the board: tools/wasm-emulator/build.sh makes specte_wasm.js`);
  }
  return mod;
}

/** Every story file of the suite, the legacy's first (the order the harnesses always ran). */
export function storyFiles(at: string): [string, StoryFile][] {
  const dir = path.join(at, 'spec', 'stories');
  const names = readdirSync(dir).filter((n) => n.endsWith('.json')).sort();
  const first = names.filter((n) => n === 'legacy_v1.json');
  return [...first, ...names.filter((n) => n !== 'legacy_v1.json')].map((name) => {
    const data: unknown = JSON.parse(readFileSync(path.join(dir, name), 'utf8'));
    return [name, data as StoryFile];
  });
}

/** The entropy pool of a harness under node (`crypto.getRandomValues` does not exist there):
 * 64 KiB of a linear congruential generator from its seed, so a run is the same run always. */
export function entropy(seed: number): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(64 * 1024);
  let x = seed;
  for (let i = 0; i < out.length; i++) {
    x = (Math.imul(x, 1103515245) + 12345) >>> 0;
    out[i] = (x >>> 16) & 0xff;
  }
  return out;
}

/** A device for one story: the board as it ships (no keystore at rest), a fresh empty card
 * in the slot, the entropy pool seeded, and booted again from there. */
export function storyDevice(mod: Module, story: Story): Device {
  const device = new Device(mod, {
    name: 'story: ' + story.id,
    network: networkOf(setupNetwork(story)),
    wallet: 'real',
    flash: null,
    card: null,
    cardBlocks: 4096,
    vars: setupVars(story),
  });
  device.emu.seed_entropy(entropy(0x12345678));
  device.reboot();
  return device;
}
