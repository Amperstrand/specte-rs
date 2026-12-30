// The reader of the expectations, end to end on the module: the one story that checks signing
// passes by its signatures (the answer is not the vector byte for byte), and fails on another
// signature, on a placeholder, and on a key nothing reads.
//
//   node tools/wasm-emulator/harness/expectations.ts     -> ALL OK, or what the module let pass
import { isHost, isModule, type Module } from '../src/module.ts';
import { loadModule, root, storyDevice, storyFiles } from '../src/node.ts';
import { lineFor, runStory, type Expectation, type Story } from '../src/runner.ts';

const SIGNING = 'host.sign_confirm';

/** The module under test, loaded once. */
const MOD: Module = loadModule();

/** The story that checks signing, as the suite has it, with the expectation of its vector step
 * changed as `change` says; the step too. */
function signingStory(change: (expect: Expectation, vector: string) => void = () => {}): { story: Story; step: Story['steps'][number] } {
  const legacy = storyFiles(root()).find(([name]) => name === 'legacy_v1.json')?.[1];
  const original = legacy?.stories.find((s) => s.id === SIGNING);
  if (!original) throw new Error(`no story ${SIGNING} in spec/stories`);
  const story: Story = JSON.parse(JSON.stringify(original)) as Story;
  const step = story.steps.find((s) => typeof s.expect?.response_psbt_sigs_like === 'string');
  if (!step?.expect) throw new Error(`no step with response_psbt_sigs_like in ${SIGNING}`);
  change(step.expect, step.expect.response_psbt_sigs_like as string);
  return { story, step };
}

async function verdict(name: string, story: Story, mustPass: boolean): Promise<boolean> {
  const r = await runStory(MOD, storyDevice(MOD, story), story);
  const right = r.ok === mustPass;
  console.log(`  ${right ? 'ok  ' : 'FAIL'} ${name}: ${r.ok ? 'passes' : 'fails'}${r.ok ? '' : ' — ' + (r.errors[0] ?? '').replace(/^.*?step \d+: /, '').slice(0, 110)}`);
  return right;
}

/** One byte of the `r` of the vector's signature, changed. */
function otherSignature(vector: string): string {
  const bytes = Buffer.from(vector, 'base64');
  const at = bytes.lastIndexOf(Buffer.from('30440220', 'hex'));
  if (at < 0) throw new Error('no DER signature in the vector');
  bytes[at + 8] = (bytes[at + 8] ?? 0) ^ 1;
  return bytes.toString('base64');
}

async function main(): Promise<void> {
  let failures = 0;
  if (!isModule(MOD)) throw new Error('the module does not export check_expectation');
  const { story: asItIs, step } = signingStory();
  const vector = step.expect!.response_psbt_sigs_like as string;
  const answer = await answerOf(asItIs);
  console.log(`the answer is ${answer === vector ? '' : 'NOT '}the vector byte for byte (${answer?.length ?? 0} against ${vector.length} characters)`);
  if (answer === vector) {
    // then this proof proves less: said, and the byte comparison of the old runner would pass too
    console.log('  (the two PSBTs are equal today: the story is held by its signatures all the same)');
  }
  failures += Number(!(await verdict('the story as it is', asItIs, true)));
  failures += Number(!(await verdict('a vector with another signature', signingStory((e, v) => { e.response_psbt_sigs_like = otherSignature(v); }).story, false)));
  failures += Number(!(await verdict('a vector that is a placeholder', signingStory((e) => { e.response_psbt_sigs_like = 'SIGNED-PSBT-PLACEHOLDER'; }).story, false)));
  const unknown = signingStory().story;
  unknown.steps[0]!.expect = { duration: 5 };
  failures += Number(!(await verdict('a key nothing reads', unknown, false)));
  console.log(failures ? `\n${failures} FAILURES` : '\nALL OK');
  process.exit(failures ? 1 : 0);
}

/** What the device answers the vector step, for the line that says what the proof proves. */
async function answerOf(story: Story): Promise<string | null> {
  const device = storyDevice(MOD, story);
  let answer: string | null = null;
  const step = story.steps.find((s) => s.expect?.response_psbt_sigs_like !== undefined);
  if (!step) return null;
  for (const before of story.steps.slice(0, story.steps.indexOf(step))) {
    const before_line = lineFor(before);
    if (before_line !== null) device.command(before_line);
  }
  for (const ev of device.command(lineFor(step) ?? '')) if (isHost(ev)) answer = ev.result;
  device.free();
  return answer;
}

main().catch((e: unknown) => {
  console.error('crash:', e);
  process.exit(2);
});
