/**
 * Replay one story of the acceptance suite on the device, as the Python harness drives it.
 *
 * The runner speaks: it maps a step to the line the device takes (`lineFor`, as `line_for` of
 * the story test of the device crate speaks it), keeps the screen a request of the host opened
 * on, and reads the screen once more where an expectation failed. It judges nothing: what a
 * screen and an answer must be is read by the module (`check_expectation`, the twelve keys of
 * `specte-expect`), so neither this file nor the page holds a rule of a story.
 */
import { isHost, isScreen, type Module, type ScreenEvent } from './module.ts';
import type { Device } from './device.ts';

/** What a step of a story expects; the values are the story's, read by the module. */
export interface Expectation {
  screen?: string;
  title?: string;
  title_contains?: string;
  title_prefix?: string;
  note?: string;
  note_prefix?: string;
  message?: string;
  buttons?: string[];
  buttons_exact?: string[];
  response?: string;
  response_regex?: string;
  response_psbt_sigs_like?: string;
  [key: string]: unknown;
}

export interface Step {
  /** A step with no action only looks at the screen. */
  action?: 'pin' | 'click' | 'text' | 'mnemonic' | 'digits' | 'key' | 'host';
  label?: string;
  value?: string;
  request?: string;
  confirm?: string;
  expect?: Expectation;
  in_place?: boolean;
}

export interface Story {
  id: string;
  title: string;
  tags?: string[];
  description?: string;
  setup?: { state?: string; vars?: Record<string, unknown> };
  steps: Step[];
}

export interface StoryFile {
  description?: string;
  symbol_aliases?: Record<string, string>;
  stories: Story[];
}

export interface StoryResult {
  ok: boolean;
  /** The step the run stopped at: the count of steps when the story ran whole. */
  at: number;
  steps: number;
  stopped?: boolean;
  step?: Step;
  errors: string[];
  last: ScreenEvent | null;
}

/** What a page adds around a run: the node harnesses add nothing. */
export interface RunnerHooks {
  beforeStep?(i: number, step: Step): void;
  /** After the action, before the judgement: the page lets the panel settle. */
  settle?(i: number): Promise<void> | void;
  passed?(i: number): void;
  failed?(i: number, step: Step, errors: string[]): void;
  /** After a step passed: the page's pace. */
  pace?(i: number): Promise<void> | void;
  /** Whether the stop was asked: the run ends before the next step, as a story stopped. */
  stopped?(): boolean;
}

/** The model's variables of the setup of a story, as the module takes them: the network is
 * the module's own argument. */
export function setupVars(story: Story): Record<string, unknown> {
  const vars: Record<string, unknown> = { ...(story.setup?.vars ?? {}) };
  delete vars['network'];
  return vars;
}

export function setupNetwork(story: Story): string {
  return typeof story.setup?.vars?.['network'] === 'string' ? story.setup.vars['network'] : 'regtest';
}

/** The line the device takes for one step that acts; `null` for a step that only looks.
 * As `line_for` of `rust/board/device/tests/stories.rs` speaks it: a click by the label of
 * the story (the model resolves the caption), a key by the first character of its value. */
export function lineFor(step: Step): string | null {
  const text = (v: unknown): string => (typeof v === 'string' ? v : '');
  switch (step.action) {
    case undefined:
      return null;
    case 'pin':
    case 'mnemonic':
    case 'digits':
      return JSON.stringify({ cmd: step.action, value: text(step.value) });
    case 'click':
      return JSON.stringify({ cmd: 'click', text: text(step.label) });
    case 'text':
      return JSON.stringify({ cmd: 'type', value: text(step.value) });
    case 'key': {
      const first = [...text(step.value)][0] ?? '';
      return JSON.stringify({ cmd: 'key', value: first });
    }
    case 'host': {
      const cmd: { cmd: 'host'; request: string; confirm?: string } = { cmd: 'host', request: text(step.request) };
      if (typeof step.confirm === 'string') cmd.confirm = step.confirm;
      return JSON.stringify(cmd);
    }
  }
}

export function stepKind(step: Step): string {
  return step.action ?? '(check)';
}

/** What the step's screen and answer fail of its expectation: the module reads them. */
function judge(mod: Module, story: string, i: number, shown: ScreenEvent | null, expect: Expectation, response: string | null): string[] {
  return mod.check_expectation(story, i, JSON.stringify(shown), JSON.stringify(expect), response);
}

/** Replays `story` on `device` from the screen it shows. */
export async function runStory(mod: Module, device: Device, story: Story, hooks: RunnerHooks = {}): Promise<StoryResult> {
  const steps = story.steps;
  const start = (i: number, step: Step, errors: string[], stopped = false): StoryResult => {
    if (errors.length) hooks.failed?.(i, step, errors);
    return { ok: errors.length === 0, at: i, steps: steps.length, stopped, step, errors, last: device.lastScreen };
  };
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i] ?? { action: undefined };
    if (hooks.stopped?.()) return { ok: true, at: i, steps: steps.length, stopped: true, errors: [], last: device.lastScreen };
    hooks.beforeStep?.(i, step);
    const line = lineFor(step);
    let response: string | null = null;
    if (step.action === 'host') {
      // the harness judges a driven request by the screen it opened on, not the one it left
      let first: ScreenEvent | null = null;
      for (const ev of device.command(line ?? '')) {
        if (isHost(ev)) response = ev.result;
        if (isScreen(ev) && first === null) first = ev;
      }
      if (step.expect && 'screen' in step.expect && first) device.lastScreen = first;
    } else if (step.action !== undefined) {
      if (line === null) return start(i, step, [`unknown action ${JSON.stringify(step.action)}`]);
      device.command(line);
    }
    await hooks.settle?.(i);
    if (!step.expect) continue;
    let errors = judge(mod, story.id, i, device.lastScreen, step.expect, response);
    if (errors.length) {
      // the harness re-reads the active screen where an update happened in place
      for (const ev of device.command(JSON.stringify({ cmd: 'screen' }))) {
        if (isScreen(ev)) device.lastScreen = ev;
      }
      errors = judge(mod, story.id, i, device.lastScreen, step.expect, response);
    }
    if (errors.length) return start(i, step, errors);
    hooks.passed?.(i);
    await hooks.pace?.(i);
  }
  return { ok: true, at: steps.length, steps: steps.length, errors: [], last: device.lastScreen };
}
