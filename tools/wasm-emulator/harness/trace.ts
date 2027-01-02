// Trace one story step by step on the wasm device: every screen and acknowledgement printed.
//
//   node tools/wasm-emulator/harness/trace.ts legacy_v1.json#onboarding.recover [upto]
import { isAck, isHost, isScreen, type WireEvent } from '../src/module.ts';
import { loadModule, root, storyDevice, storyFiles } from '../src/node.ts';
import { lineFor, stepKind } from '../src/runner.ts';

function show(evs: WireEvent[]): void {
  for (const ev of evs) {
    if (isScreen(ev)) {
      console.log('  screen:', ev.template, '|', String(ev.title ?? '').replace(/\n/g, '⏎').slice(0, 70), '| btns:', JSON.stringify((ev.buttons ?? []).map((b) => b.text)));
    } else if (isAck(ev)) {
      if (!ev.ok) console.log('  ACK-ERR:', ev.cmd, String(ev.error ?? '').slice(0, 120));
    } else if (isHost(ev)) {
      console.log('  HOST:', String(ev.result ?? '').slice(0, 100));
    }
  }
}

async function main(): Promise<void> {
  const [file, id] = (process.argv[2] ?? '').split('#');
  const mod = loadModule();
  const data = storyFiles(root()).find(([name]) => name === file)?.[1];
  const story = data?.stories.find((s: { id: string }) => s.id === id);
  if (!story) {
    console.log('story not found');
    process.exit(2);
  }
  const device = storyDevice(mod, story);
  const upto = process.argv[3] ? Number.parseInt(process.argv[3], 10) : story.steps.length;
  console.log('story:', story.id, '| vars:', JSON.stringify(story.setup?.vars ?? {}));
  show(device.opening());
  for (const [i, step] of story.steps.slice(0, upto).entries()) {
    console.log('-- step', i, stepKind(step), JSON.stringify(step.label ?? step.value ?? step.request ?? '').slice(0, 90));
    const line = lineFor(step);
    if (line === null) continue;
    if (step.action === 'click') {
      // a finger's tap in the middle of the button; the line of a click where it did not land
      const evs = device.tapText(step.label ?? '');
      show(evs);
      if (evs.some((e) => isAck(e) && (e.error ?? '').includes('no button'))) {
        console.log('  (fallback cmd click)');
        show(device.command(line));
      }
    } else {
      show(device.command(line));
    }
  }
  device.free();
}

main().catch((e: unknown) => {
  console.error('crash:', e);
  process.exit(2);
});
