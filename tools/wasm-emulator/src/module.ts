/**
 * The surface of the browser module (`specte-wasm`) for everything that drives it: the page,
 * the node harnesses and the smoke test.
 *
 * The types are wasm-bindgen's: `specte_wasm.d.ts` is written beside the glue of the page by
 * `tools/wasm-emulator/build.sh --web`, and `Module` below is picked off its global
 * `wasm_bindgen`. Nothing here re-declares an export of the module by hand, and without the
 * build (no `specte_wasm.d.ts`) nothing in this directory type-checks.
 */

/** The device and the answer of one call, as the module's classes: the generated types. */
export type Emulator = wasm_bindgen.Emulator;
export type OpResult = wasm_bindgen.OpResult;

/** What the drivers use of the module: the device, the answer of one call, the two sizes the
 * page writes no number of its own for, and the reader of the expectations of a story step. */
export type Module = Pick<
  typeof wasm_bindgen,
  'Emulator' | 'OpResult' | 'flash_size' | 'card_max_bytes' | 'check_expectation'
>;

/** Whether `value` is a module of this surface: what the glue of the page is after its
 * initialization, and what the glue of node exports. A file at `SPECTE_WASM_GLUE` that is
 * not the module is refused here, never called. */
export function isModule(value: unknown): value is Module {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v['Emulator'] === 'function' &&
    typeof v['OpResult'] === 'function' &&
    typeof v['flash_size'] === 'function' &&
    typeof v['card_max_bytes'] === 'function' &&
    typeof v['check_expectation'] === 'function'
  );
}

/** The codes on the screen that is up: what every `qrcode` row says, as text and as bytes. */
export interface QrCode {
  text: string;
  hex: string;
}

/** A button of the screen that is up, as the screen event names it. */
export interface ScreenButton {
  text: string;
  [key: string]: unknown;
}

/** A screen the device showed, as it says it on the wire: the event the expectations of a
 * story step are held to (read by the module, `check_expectation`). */
export interface ScreenEvent {
  event: 'screen';
  seq?: number;
  template: string;
  screen?: string;
  title?: string;
  note?: string;
  message?: string;
  labels?: string[];
  buttons?: ScreenButton[];
  popup?: boolean;
  [key: string]: unknown;
}

/** The answer of the device to a request of the host (`{"cmd":"host"}`). */
export interface HostEvent {
  event: 'host';
  seq?: number;
  result: string;
  [key: string]: unknown;
}

/** An acknowledgement of a command: `ok` false with the reason it was refused. */
export interface AckEvent {
  event: 'ack';
  cmd: string;
  ok: boolean;
  error?: string;
  seq?: number;
  part?: number;
  of?: number;
  refused?: string;
  [key: string]: unknown;
}

/** One line the device said, parsed: the three kinds above are typed, the rest (a pointer
 * event, a status, a card, an identity) is read by name where a page shows it. */
export type WireEvent = ScreenEvent | HostEvent | AckEvent | { event: string; [key: string]: unknown };

export function isScreen(ev: WireEvent): ev is ScreenEvent {
  return ev.event === 'screen';
}

export function isHost(ev: WireEvent): ev is HostEvent {
  return ev.event === 'host';
}

export function isAck(ev: WireEvent): ev is AckEvent {
  return ev.event === 'ack';
}

/** The lines of one answer of the device, parsed: what is not JSON, or not an object, is not
 * an event (the device says none such; a line that is not one is dropped). */
export function parseLines(text: string): WireEvent[] {
  const out: WireEvent[] = [];
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    try {
      const ev: unknown = JSON.parse(line);
      if (typeof ev === 'object' && ev !== null && typeof (ev as { event?: unknown }).event === 'string') {
        out.push(ev as WireEvent);
      }
    } catch {
      // not a line of the wire
    }
  }
  return out;
}
