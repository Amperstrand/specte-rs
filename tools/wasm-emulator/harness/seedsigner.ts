// The SeedSigner frontend on the module: the stories of spec/seedsigner/stories/p0.json and the
// export of the xpub of p2.json, pressed through the console ({"cmd":"button","value":"UP"}, as
// the joystick and the buttons of the page give them), every step judged on the screen the
// module reports — the upstream's View class (`screen`), the title, the buttons (the keys of a
// keyboard after them, as the wire lists them), the labels, the note, the message — against the
// recording of the device application on the host
// (spec/seedsigner/recorded/*.json: what `cargo host-test -p specte-device --features
// seedsigner --test seedsigner_stories` writes with SPECTE_STORY_OUT; docs/development.md,
// "The SeedSigner frontend on the module"). A module made without the feature `seedsigner`
// refuses the frontend; this harness needs one made with it (tools/wasm-emulator/build.sh).
//
//   node tools/wasm-emulator/harness/seedsigner.ts   -> N passed, M failed
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { Device } from '../src/device.ts';
import { isScreen, type AckEvent, type Module, type WireEvent } from '../src/module.ts';
import { loadModule, root } from '../src/node.ts';

/** The stories the harness replays, and the file that holds their recording. */
const SUITES: readonly [storyFile: string, names: RegExp, recording: string][] = [
  ['p0.json', /.*/, 'p0.json'],
  ['p2.json', /^p2_xpub_export$/, 'p2_xpub_export.json'],
];

/** A story file of the SeedSigner frontend (spec/seedsigner/stories): the keys a person presses. */
interface SeedSignerStories {
  stories: { name: string; keys: string[] }[];
}

interface Recorded {
  name: string;
  keys_played: number;
  steps: { key: string | null; screen: string; title: string; buttons: string[]; keys: string[]; labels: string[]; note: string; message: string }[];
}

function recorded(recording: string): Map<string, Recorded> {
  const parsed: unknown = JSON.parse(readFileSync(join(root(), 'spec/seedsigner/recorded', recording), 'utf8'));
  const out = new Map<string, Recorded>();
  for (const [name, value] of Object.entries(parsed as Record<string, Recorded>)) {
    // the wire lists the keys of a keyboard after the buttons of the screen: the recording keeps
    // them apart, the comparison is on what the wire says
    for (const step of value.steps) step.buttons = [...step.buttons, ...(step.keys ?? [])];
    out.set(name, value);
  }
  return out;
}

/** What a screen event says of the screen, as the recording says it. */
function said(evs: WireEvent[]): Recorded['steps'][number] | null {
  const s = evs.filter(isScreen).at(-1);
  if (!s) return null;
  return {
    key: null,
    screen: s.screen ?? '',
    title: s.title ?? '',
    buttons: (s.buttons ?? []).map((b) => String(b['text'] ?? '')),
    keys: [],
    labels: s.labels ?? [],
    note: s.note ?? '',
    message: s.message ?? '',
  };
}

function same(a: Recorded['steps'][number] | null, b: Recorded['steps'][number], at: number): string | null {
  if (!a) return `step ${at}: no screen event`;
  for (const field of ['screen', 'title', 'buttons', 'labels', 'note', 'message'] as const) {
    const x = JSON.stringify(a[field]);
    const y = JSON.stringify(b[field]);
    if (x !== y) return `step ${at} (${b.key ?? 'the start'}): ${field} is ${x}, the recording says ${y}`;
  }
  return null;
}

function play(mod: Module, name: string, keys: readonly string[], want: Recorded): string | null {
  // the recording was made on the device application on the host, mainnet as the frontend names it
  const dev = new Device(mod, { name, frontend: 'seedsigner', network: 'main', wallet: 'real' });
  try {
    let at = 0;
    const diff = same(said(dev.opening()), want.steps[0]!, at);
    if (diff) return diff;
    for (const key of keys) {
      at += 1;
      const evs = dev.command(JSON.stringify({ cmd: 'button', value: key }));
      const ack = evs.find((e): e is AckEvent => e.event === 'ack');
      if (!ack || ack.ok !== true) return `step ${at}: the key ${key} was not taken (${JSON.stringify(ack)})`;
      const step = want.steps[at];
      if (!step) return `step ${at}: the recording has no step for the key ${key}`;
      // the recording is of these keys, in this order: a story edited since it was made is not replayed
      if (step.key !== key) return `step ${at}: the recording is of the key ${step.key}, the story presses ${key}`;
      const d = same(said(evs), step, at);
      if (d) return d;
    }
    if (at !== want.steps.length - 1 || at !== keys.length) return `${at} steps played, the recording has ${want.steps.length}, the story ${keys.length} keys`;
    return null;
  } finally {
    dev.free();
  }
}

function main(): void {
  const mod = loadModule();
  // the frontend the module was made with: a module without the feature refuses it
  try {
    const probe = new Device(mod, { frontend: 'seedsigner' });
    const id = probe.command('!identity')[0];
    if (id?.['frontend'] !== 'seedsigner') {
      console.log(`0 passed, 1 failed\nthe module does not say which frontend is up: ${JSON.stringify(id)}`);
      process.exit(1);
    }
    probe.free();
  } catch (e) {
    console.log(`0 passed, 1 failed\nthe module did not boot the SeedSigner frontend (${String(e)}): a module made without the feature \`seedsigner\` refuses it, and tools/wasm-emulator/build.sh makes one with it`);
    process.exit(1);
  }
  let pass = 0;
  const failed: string[] = [];
  let total = 0;
  for (const [storyFile, names, recording] of SUITES) {
    const stories = JSON.parse(readFileSync(join(root(), 'spec/seedsigner/stories', storyFile), 'utf8')) as SeedSignerStories;
    const rec = recorded(recording);
    for (const story of stories.stories) {
      if (!names.test(story.name)) continue;
      total += 1;
      const want = rec.get(story.name);
      const diff = want ? play(mod, story.name, story.keys, want) : 'no recording of this story';
      if (diff) {
        failed.push(`${story.name}: ${diff}`);
        console.log(`  FAIL ${story.name}: ${diff}`);
      } else {
        pass += 1;
        console.log(`  ok   ${story.name} (${story.keys.length} keys)`);
      }
    }
  }
  if (!total) {
    console.log('\n0 passed, 0 failed\nno story to replay: the story files of spec/seedsigner/stories give none of the suites');
    process.exit(1);
  }
  console.log(`\n${pass} passed, ${failed.length} failed`);
  if (failed.length) process.exit(1);
}

main();
