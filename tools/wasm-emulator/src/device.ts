/**
 * The device of the board behind the browser module, typed: one instance is one board.
 *
 * Every call that drives the device goes through `handleOp`: the answer of the module (an
 * `OpResult` the page has to return) is read and freed, the lines are parsed and passed on
 * (`onEvent`), the last screen is kept for a story to be judged on, and a trap of the module
 * — the panic of the firmware is an abort — is said before it is thrown to the caller, which
 * decides what a listener does with it. The page, the harnesses and the smoke test use this
 * one class; nothing else speaks to the module directly but for what is typed on it.
 */
import { isScreen, parseLines, type Emulator, type Module, type OpResult, type QrCode, type ScreenEvent, type WireEvent } from './module.ts';

export const WIDTH = 480;
export const HEIGHT = 800;

export type Network = 'main' | 'test' | 'signet' | 'regtest';
export type Wallet = 'real' | 'recorded';

/** The network a device boots on: one the module knows, else regtest (a setting or a story
 * setup of another name, or none). */
export function networkOf(name: string | undefined): Network {
  return name === 'main' || name === 'test' || name === 'signet' || name === 'regtest' ? name : 'regtest';
}

/** What the page keeps of a device between loads: the flash image and the card. */
export interface Persist {
  saveFlash(device: Device): void;
  saveCard(device: Device): void | Promise<void>;
}

export interface DeviceOptions {
  name?: string;
  network?: Network;
  wallet?: Wallet;
  /** The bytes of the keystore at rest the browser keeps; `null` is a chip never written. */
  flash?: Uint8Array | null;
  /** The bytes of the card; `null` is an empty slot. */
  card?: Uint8Array | null;
  /** A fresh, empty, formatted card of that many 512-byte blocks in the slot instead. */
  cardBlocks?: number;
  /** The model's variables over the defaults, as the setup of a story brings them. */
  vars?: Record<string, unknown>;
  persist?: Persist | null;
}

export class Device {
  readonly mod: Module;
  readonly name: string;
  readonly network: Network;
  readonly wallet: Wallet;
  readonly emu: Emulator;
  /** The screen the device showed last, as a story is judged on. */
  lastScreen: ScreenEvent | null = null;
  seq = 0;
  /** Whether the device started over on its last call (a `quit`, a `!reset`, a `!wipe`): the
   * emulator booted it afresh, with what the browser keeps. */
  over = false;
  /** `(ev) => void` for every line the device says: the console of the page. */
  onEvent: ((ev: WireEvent) => void) | null = null;
  /** The panel the page draws on; `null` under node, where nothing is drawn. */
  /** The drawing surface the page gave the device: the offscreen 480×800 canvas the page
   * composites onto the panel (`null` under node, where nothing is drawn). */
  ctx: CanvasRenderingContext2D | null = null;
  /** After every draw: the page blits the surface onto the canvas it shows. */
  onFrame: (() => void) | null = null;
  private readonly persist: Persist | null;
  private img: ImageData | null = null;
  private gone = false;

  /** Whether `free()` was called: a page keeps a device for a story's return, not a freed one. */
  get freed(): boolean {
    return this.gone;
  }

  constructor(mod: Module, opts: DeviceOptions = {}) {
    this.mod = mod;
    this.name = opts.name ?? 'device';
    this.network = opts.network ?? 'regtest';
    this.wallet = opts.wallet ?? 'real';
    this.persist = opts.persist ?? null;
    this.emu = new mod.Emulator(this.network, this.wallet, opts.flash ?? null, opts.card ?? null, JSON.stringify(opts.vars ?? {}));
    this.consume(this.opening());
    if (opts.cardBlocks !== undefined) this.insertCard(opts.cardBlocks);
  }

  /** Boots the device again with what the browser keeps: the reboot of the board. A harness
   * under node seeds the entropy first (`emu.seed_entropy`) and calls this. */
  reboot(): void {
    this.emu.reboot();
    this.consume(this.opening());
  }

  /** The first screen the console comes up on. */
  opening(): WireEvent[] {
    return parseLines(this.emu.opening());
  }

  /** One line from the console, as the harness speaks it. */
  command(line: string): WireEvent[] {
    return this.handleOp(() => this.emu.command(line));
  }

  /** One reading of the touch controller: where the finger is, and whether it is down. */
  touch(x: number, y: number, down: boolean): WireEvent[] {
    return this.handleOp(() => this.emu.touch(x, y, down));
  }

  /** A tap in the middle of the button of that text. */
  tapText(label: string): WireEvent[] {
    return this.handleOp(() => this.emu.tap_text(label));
  }

  /** A frame the scanner read. */
  scan(frame: string): WireEvent[] {
    return this.handleOp(() => this.emu.scan(frame));
  }

  /** The turn of the loop of the firmware between events. */
  poll(): WireEvent[] {
    return this.handleOp(() => this.emu.poll());
  }

  /** The codes on the screen that is up. */
  qrPayloads(): QrCode[] {
    try {
      const parsed: unknown = JSON.parse(this.emu.qr_payloads());
      const codes = (parsed as { codes?: unknown }).codes;
      return Array.isArray(codes) ? (codes as QrCode[]) : [];
    } catch {
      return [];
    }
  }

  /** Puts a fresh, formatted card in the slot: the device boots again with it. */
  insertCard(sizeBlocks: number): void {
    this.emu.insert_card(sizeBlocks);
    this.consume(this.opening());
    if (this.ctx) this.render();
  }

  /** Takes the card out of the slot: the device boots again without one. */
  removeCard(): void {
    this.emu.remove_card();
    this.consume(this.opening());
    if (this.ctx) this.render();
  }

  flashDump(): Uint8Array {
    return this.emu.flash_dump();
  }

  cardDump(): Uint8Array {
    return this.emu.card_dump();
  }

  /** The panel as the module draws it: RGBA, one byte a channel, 480 by 800. */
  frame(): Uint8Array {
    return this.emu.render();
  }

  /** Draws the screen the device holds on the panel of the page. */
  render(): void {
    if (!this.ctx) return;
    const ctx: CanvasRenderingContext2D = this.ctx;
    const frame = this.frame();
    const img = this.img ?? (this.img = ctx.createImageData(WIDTH, HEIGHT));
    // the module hands the pixels as the canvas takes them: RGBA, one byte a channel, ready
    // for an `ImageData` with no pass over them here (the framebuffer the `!fb` line reads
    // keeps the ARGB8888 of the board, on the module's side of the seam)
    img.data.set(frame);
    ctx.putImageData(img, 0, 0);
    if (this.onFrame) this.onFrame();
  }

  /** Saves what the device wrote since the last save, where the page keeps it. */
  maybePersist(): void {
    if (!this.persist) return;
    if (this.emu.flash_dirty()) this.persist.saveFlash(this);
    if (this.emu.card_dirty()) void this.persist.saveCard(this);
  }

  /** Lets the module go: a device the page no longer shows returns its memory. */
  free(): void {
    if (this.gone) return;
    this.gone = true;
    try {
      this.emu.free();
    } catch {
      // already gone
    }
  }

  private consume(lines: WireEvent[]): void {
    for (const ev of lines) {
      if (isScreen(ev)) {
        this.lastScreen = ev;
        if (typeof ev.seq === 'number') this.seq = ev.seq;
      }
      this.onEvent?.(ev);
    }
  }

  private handleOp(make: () => OpResult): WireEvent[] {
    let res: OpResult | null = null;
    try {
      res = make(); // the trap of a module is thrown here, before any line is read
      this.over = res.over();
      const lines = parseLines(res.lines());
      this.consume(lines);
      if (res.redraw() && this.ctx) this.render();
      this.maybePersist();
      return lines;
    } catch (e) {
      // a trapped module cannot answer again: the device crashed as a chip would
      console.error('the device stopped answering:', e);
      this.onEvent?.({
        event: 'ack',
        cmd: 'device',
        ok: false,
        error: 'the device stopped answering (a crash of the module) — press Reset',
      });
      throw e;
    } finally {
      res?.free(); // the handle of the answer is the page's to return
    }
  }
}
