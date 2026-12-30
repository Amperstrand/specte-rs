// Replay every story of the acceptance suite on the wasm device, as the Python harness
// drives a board: one device per story, every expectation read by the module itself.
//
//   node tools/wasm-emulator/harness/stories.ts [N]    (the first N stories)
import { loadModule, root, storyDevice, storyFiles } from '../src/node.ts';
import { runStory } from '../src/runner.ts';

async function main(): Promise<void> {
  const mod = loadModule();
  const limit = process.argv[2] ? Number.parseInt(process.argv[2], 10) : Infinity;
  let pass = 0;
  let fail = 0;
  let n = 0;
  outer: for (const [, data] of storyFiles(root())) {
    for (const story of data.stories ?? []) {
      if (n++ >= limit) break outer;
      const device = storyDevice(mod, story);
      const r = await runStory(mod, device, story);
      if (r.ok) {
        pass++;
        console.log(`  ok   ${story.id} (${r.at} steps)`);
      } else {
        fail++;
        console.log(`  FAIL ${story.id} at step ${r.at + 1} (${r.step?.action})`);
        for (const e of r.errors) console.log('       · ' + e);
        console.log('       screen was: ' + JSON.stringify({ template: r.last?.template, title: r.last?.title, buttons: (r.last?.buttons ?? []).map((b) => b.text) }));
      }
      device.free();
    }
  }
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
}

main().catch((e: unknown) => {
  console.error('crash:', e);
  process.exit(2);
});
