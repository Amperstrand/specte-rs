/**
 * jsQR 1.4.0 is a UMD module whose types (`dist/index.d.ts`) are written as an ES module: under
 * the resolution of Node the default import reads as the whole namespace, so the one function
 * of the library is taken off it by a cast — the only one of the page — and esbuild's interop
 * does the same in the bundle. Nothing else of jsQR is used: the page decodes a frame with it.
 */
import * as jsqr from 'jsqr';

type Decode = (data: Uint8ClampedArray, width: number, height: number, options?: jsqr.Options) => jsqr.QRCode | null;

export const jsQR: Decode = (jsqr as unknown as { default: Decode }).default;
