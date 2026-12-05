#!/usr/bin/env python3
"""Pixel spike: render a label with the legacy LVGL 6 glyph bitmaps (4 bpp,
kerning pairs) and compare with a real screenshot of the legacy simulator.

Tells us whether a Rust text renderer that uses the SAME bitmaps can be
pixel-exact, i.e. whether "re-implement" is viable versus "link LVGL 6".
Usage: font_probe.py <lvgl font .c> <screenshot.png> "<text>" <font_px> <crop y> <crop h>
"""
import re, sys
import numpy as np
from PIL import Image

def parse(path):
    src = open(path).read()
    bm = re.search(r"gylph_bitmap\[\] = \{(.*?)\};", src, re.S).group(1)
    # values are not zero padded (0x0, 0x9): match any width
    bitmap = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)", bm))
    gd = re.search(r"glyph_dsc\[\] = \{(.*?)\n\};", src, re.S).group(1)
    glyphs = [tuple(int(v) for v in g) for g in re.findall(r"\.bitmap_index = (\d+), \.adv_w = (\d+), \.box_h = (\d+), \.box_w = (\d+), \.ofs_x = (-?\d+), \.ofs_y = (-?\d+)", gd)]
    cmaps = []
    for m in re.finditer(r"\.range_start = (\d+), \.range_length = (\d+), \.type = LV_FONT_FMT_TXT_CMAP_(\w+),\s*\.glyph_id_start = (\d+), \.unicode_list = (\w+), .*?\.list_length = (\d+)", src, re.S):
        cmaps.append(dict(start=int(m[1]), length=int(m[2]), type=m[3], gid0=int(m[4]), ulist=m[5], list_length=int(m[6])))
    ulists = {name: [int(x) for x in re.findall(r"(\d+)", body)] for name, body in re.findall(r"unicode_list_\d+\[\] = \{(.*?)\};", src, re.S)} if False else {}
    for name, body in re.findall(r"(unicode_list_\d+)\[\] = \{(.*?)\};", src, re.S):
        ulists[name] = [int(x) for x in re.findall(r"(\d+)", body)]
    kern = {}
    kid = re.search(r"kern_pair_glyph_ids\[\] = \{(.*?)\};", src, re.S)
    kval = re.search(r"kern_pair_values\[\] = \{(.*?)\};", src, re.S)
    if kid and kval:
        ids = [int(x) for x in re.findall(r"(\d+)", kid[1])]
        vals = [int(x) for x in re.findall(r"(-?\d+)", kval[1])]
        for i in range(0, len(ids), 2):
            kern[(ids[i], ids[i + 1])] = vals[i // 2]
    dsc = re.search(r"\.bpp = (\d+).*?\.kern_scale = (\d+)", src, re.S)
    lh = re.search(r"\.line_height = (\d+),\s*/\*.*?\*/\s*\.base_line = (\d+)", src, re.S)
    return dict(bitmap=bitmap, glyphs=glyphs, cmaps=cmaps, ulists=ulists, kern=kern,
                bpp=int(dsc[1]), kern_scale=int(dsc[2]), line_height=int(lh[1]), base_line=int(lh[2]))

def gid(f, cp):
    for c in f["cmaps"]:
        if c["start"] <= cp < c["start"] + c["length"]:
            if c["type"].startswith("FORMAT0"):
                return c["gid0"] + (cp - c["start"])
            try:
                return c["gid0"] + f["ulists"][c["ulist"]].index(cp)
            except ValueError:
                return 0
    return 0

def adv(f, g_cur, g_next):
    bi, a, h, w, ox, oy = f["glyphs"][g_cur]
    k = f["kern"].get((g_cur, g_next), 0)
    aw = a + ((k * f["kern_scale"]) >> 4)
    return (aw + 8) >> 4

OPA4 = [0, 17, 34, 51, 68, 85, 102, 119, 136, 153, 170, 187, 204, 221, 238, 255]  # lv_draw_basic.c bpp4_opa_table

def render(f, text, fg, bg, mode_nibble="hi", mode_rows="top", mode_blend="stream"):
    """Decode candidates for the legacy fmt_txt layout:
    mode_blend: "stream" = lv_draw_letter bit stream (box_w*bpp bits per row),
                "byterow" = rows padded to bytes, 2 px per byte
    mode_nibble: "hi" = high nibble first, "lo" = low nibble first
    mode_rows: "top" = first row is the top, "bottom" = stored bottom-up"""
    bpp = f["bpp"]; lh = f["line_height"]
    gids = [gid(f, ord(c)) for c in text] + [0]
    advs = [adv(f, gids[i], gids[i + 1]) for i in range(len(text))]
    width = sum(advs)
    img = np.zeros((lh, width, 3), dtype=np.int32) + np.array(bg, dtype=np.int32)
    def px(data, w, row, col):
        if mode_blend == "stream":
            bit = row * w * bpp + col * bpp
            return (data[bit >> 3] >> (8 - (bit & 7) - bpp)) & 0xF
        b = data[row * ((w + 1) >> 1) + (col >> 1)]
        return (b >> 4) & 0xF if (col % 2 == 0) == (mode_nibble == "hi") else b & 0xF
    x = 0
    for i, g in enumerate(gids[:-1]):
        bi, a, h, w, ox, oy = f["glyphs"][g]
        if h and w:
            pos_x = x + ox
            pos_y = (lh - f["base_line"]) - h - oy
            data = f["bitmap"][bi:]
            for row in range(h):
                for col in range(w):
                    nib = px(data, w, row if mode_rows == "top" else h - 1 - row, col)
                    if nib:
                        py, pxx = pos_y + row, pos_x + col
                        if 0 <= py < lh and 0 <= pxx < width:
                            opa = OPA4[nib]
                            if opa > 254:            # LV_OPA_MAX: solid color, no blend
                                img[py, pxx] = fg
                            else:
                                img[py, pxx] = (np.array(fg, dtype=np.int32) * opa + np.array(bg, dtype=np.int32) * (255 - opa)) >> 8
        x += advs[i]
    return img.astype(np.uint8), width

def main():
    fpath, shot, text, font_px, crop_y, crop_h = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
    f = parse(fpath)
    im = np.array(Image.open(shot).convert("RGB"))
    # background sample: "y" (column 2) or "x,y"
    bgs = (sys.argv[7] if len(sys.argv) > 7 else "400").split(",")
    bg = tuple(int(v) for v in im[int(bgs[-1]), int(bgs[0]) if len(bgs) > 1 else 2])
    # foreground: explicit "r,g,b" or "auto" = brightest pixel of the crop region (stroke interiors are solid)
    fg = (255, 255, 255)
    if len(sys.argv) > 8 and sys.argv[8] != "auto":
        fg = tuple(int(v) for v in sys.argv[8].split(","))
    elif len(sys.argv) > 8:
        region0 = im[max(0, crop_y - 6):crop_y + crop_h + 6]
        fg = tuple(int(v) for v in region0.reshape(-1, 3)[region0.reshape(-1, 3).sum(axis=1).argmax()])
    best = None
    for nib, rows, blend in (("hi", "top", "stream"), ("lo", "top", "byterow"), ("hi", "bottom", "stream")):
        if True:
                img, w = render(f, text, fg, bg, nib, rows, blend)
                region = im[max(0, crop_y - 6):crop_y + crop_h + 6, :, :]
                for dy in range(region.shape[0] - img.shape[0]):
                    row = region[dy:dy + img.shape[0]]
                    for dx in range(0, 480 - w, 1):
                        cand = row[:, dx:dx + w]
                        d = np.abs(cand.astype(np.int32) - img.astype(np.int32)).max(axis=2)
                        exact = int((d > 0).sum()); loose = int((d > 16).sum())
                        if best is None or (loose, exact) < (best[0], best[1]):
                            best = (loose, exact, nib, rows, blend, dx, dy + crop_y - 6, w, img)
    loose, exact, nib, rows, blend, dx, y, w, img = best
    diff = np.abs(im[y:y + img.shape[0], dx:dx + w].astype(np.int32) - img.astype(np.int32)).max(axis=2)
    Image.fromarray(np.where(diff[..., None] > 16, (255, 0, 0), im[y:y + img.shape[0], dx:dx + w]).astype(np.uint8)).save("/tmp/legacy-shots/probe_diff.png")
    total = img.shape[0] * w
    print(f"best match: nibble={nib} rows={rows} blend={blend} at x={dx} y={y} width={w} bg={bg} fg={fg}")
    print(f"pixels differing >16: {loose} ({100*loose/total:.3f}%), any difference: {exact} ({100*exact/total:.3f}%)")
    Image.fromarray(img).save("/tmp/legacy-shots/probe_render.png")
    return loose

if __name__ == "__main__":
    sys.exit(0 if main() == 0 else 1)
