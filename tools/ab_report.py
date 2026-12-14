#!/usr/bin/env python3
"""A/B visual report of a user story across executors.

  .venv/bin/python tools/ab_report.py wallets.browse_default crawl.009     # one report per story
  .venv/bin/python tools/ab_report.py --suite spec/stories/legacy_v1.json  # every story of a file

For each story the tool replays the same actions on two executors (default A =
the legacy firmware in its simulator, B = `serial`: the Rust port of the
firmware on its loopback), captures the screen after every step on both, and
writes build/ab/<story>/index.html:

- a filmstrip of the whole story (A above, B below, one frame per step), which
  shows the transitions;
- per step: the two screens with an A/B slider and a blink toggle, a diff
  image (differing pixels in magenta, BackstopJS style) with the percentage of
  pixels that differ, and the snapshot each executor reported;
- screen recordings: A is a real capture of the simulator display (ffmpeg
  x11grab), B is built from its step frames; a side-by-side video retimes both
  so every step starts at the same moment.

Pixel identity is not a goal of the project (docs/parity.md): the diff is a
review aid for look and feel, not a gate. `--max-diff P` turns it into one.

The tool re-executes itself inside a network namespace (tools/netns-exec)
because the legacy simulator uses fixed ports.

`serial` is a firmware over the console of its serial line
(python/specter_harness/serial_board.py), found through SPECTER_BOARD_CONSOLE.
Left unset, the tool serves the Rust port itself in that namespace: the loopback
of rust/board behind rust/board/tools/loopback_console.py, a fresh card in it
and the real wallet. That takes the example built for the host (the one
SPECTER_LOOPBACK names, else where cargo put it). A board is outside the
namespace: to compare with one, give its console in SPECTER_BOARD_CONSOLE and
run with SPECTER_AB_NETNS=1, which stays out of the namespace (the simulator
then takes the ports of the host). The spec model has no screen to capture: it
is no executor of this tool.
"""
from __future__ import annotations

import argparse
import atexit
import html
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and os.environ.get("SPECTER_AB_NETNS") != "1":
    os.execve(str(ROOT / "tools/netns-exec"),
              [str(ROOT / "tools/netns-exec"), "env", "SPECTER_AB_NETNS=1", sys.executable, __file__, *sys.argv[1:]],
              os.environ)

sys.path.insert(0, str(ROOT / "python"))

from PIL import Image, ImageChops, ImageDraw  # noqa: E402

from specter_harness.device import DeviceSession, screen_summary  # noqa: E402
from specter_harness.spec import SYMBOL_ALIASES, load_spec  # noqa: E402

OUT = ROOT / "build" / "ab"
BOARD_TOOLS = ROOT / "rust" / "board" / "tools"
LOOPBACK_BIN = Path("x86_64-unknown-linux-gnu") / "debug" / "examples" / "loopback"
SETTLE = 0.6      # seconds between an action and its capture


# ------------------------------------------------------------------ capture
def perform(d: DeviceSession, step: dict) -> None:
    a = step.get("action")
    if a == "pin":
        d.enter_pin(step["value"])
    elif a == "click":
        d.click(SYMBOL_ALIASES.get(step["label"], step["label"]))
    elif a == "key":
        d.press_key(step["value"])
    elif a == "text":
        d.type_text(step["value"])
    elif a == "digits":
        d.enter_digits(step["value"])
    elif a == "mnemonic":
        d.enter_mnemonic(step["value"])
    elif a == "host":
        button = step.get("confirm")

        def confirm() -> None:
            d.click(SYMBOL_ALIASES.get(button or "Confirm", button or "Confirm"))
        d.host_query(step["request"], confirm=confirm if button else None)
    else:
        raise ValueError(f"unsupported action {a!r}")


class Recorder:
    """Screen recording of one executor. The legacy simulator is captured live
    (ffmpeg x11grab on its private X server); a console target has no continuous
    video, so its step frames are held for the measured duration of each step."""

    def __init__(self, target: str, workdir: Path, display: str | None, enabled: bool):
        self.target = target
        self.workdir = workdir
        self.enabled = enabled
        self.proc: subprocess.Popen | None = None
        self.ffmpeg = enabled and target == "legacy_sim" and display is not None
        if self.ffmpeg:
            self.path = workdir / "raw-a.mp4"
            self.proc = subprocess.Popen(
                ["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "480x800",
                 "-framerate", "8", "-i", display, "-pix_fmt", "yuv420p", str(self.path)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.t0 = time.monotonic()

    def mark(self) -> float:
        return time.monotonic() - self.t0

    def stop(self) -> Path | None:
        if self.proc is not None:
            try:
                self.proc.stdin.write(b"q")
                self.proc.stdin.flush()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.send_signal(signal.SIGINT)
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            return self.path if self.path.exists() else None
        return None


def record(target: str, story: dict, workdir: Path, video: bool) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    shots = workdir / "steps"
    shots.mkdir(exist_ok=True)
    d = DeviceSession(target=target, fresh=True, screenshots=True, artifacts=str(workdir / "artifacts"))
    display = getattr(getattr(d._backend, "xvfb", None), "display", None)
    rec = Recorder(target, workdir, display, video)
    steps: list[dict] = []
    result = {"target": target, "steps": steps, "error": None}
    try:
        snap = d.current_screen(timeout=60)
        time.sleep(SETTLE)
        d.capture(str(shots / "s000"))
        steps.append({"i": 0, "action": "boot", "t": round(rec.mark(), 2), "png": "steps/s000.png",
                      "screen": screen_summary(snap), "buttons": [b.get("text") for b in snap.get("buttons", [])]})
        for i, st in enumerate(story["steps"], 1):
            if "action" not in st:
                continue
            try:
                perform(d, st)
                snap = d.current_screen(timeout=15)
            except AssertionError as e:
                result["error"] = f"step {i}: {e}"
                break
            time.sleep(SETTLE)
            d.capture(str(shots / f"s{i:03d}"))
            label = st.get("label") or st.get("value") or st.get("request") or ""
            steps.append({"i": i, "action": st["action"], "label": str(label)[:60], "t": round(rec.mark(), 2),
                          "png": f"steps/s{i:03d}.png", "screen": screen_summary(snap),
                          "buttons": [b.get("text") for b in snap.get("buttons", [])], "expect": st.get("expect")})
    finally:
        raw = rec.stop()
        d.close()
    result["raw_video"] = str(raw.relative_to(workdir)) if raw else None
    return result


def loopback_program() -> Path:
    """The example of the loopback built for the host: the one SPECTER_LOOPBACK names, else where
    cargo put it (tools/supervisor.py looks the same way)."""
    named = os.environ.get("SPECTER_LOOPBACK")
    candidates: list[Path] = [Path(named)] if named else []
    try:
        said = subprocess.run(["cargo", "metadata", "--format-version", "1", "--no-deps"], cwd=BOARD_TOOLS.parent,
                              capture_output=True, text=True, timeout=20, check=False).stdout
        target = json.loads(said).get("target_directory")
        if target:
            candidates.append(Path(target) / LOOPBACK_BIN)
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        pass
    candidates.append(BOARD_TOOLS.parent / "target" / LOOPBACK_BIN)
    program = next((c for c in candidates if c.is_file()), None)
    if program is None:
        raise SystemExit("no loopback built for the host: build it in rust/board (cargo build -p specte-device "
                         "--example loopback --target x86_64-unknown-linux-gnu) or name one in SPECTER_LOOPBACK")
    return program


def serve_loopback() -> str:
    """The Rust port of the firmware as the console of target `serial`, ended with this process: its
    loopback behind rust/board/tools/loopback_console.py, a fresh card in it, the real wallet.
    The URL of the console."""
    sys.path.append(str(BOARD_TOOLS))
    import loopback_shard
    import sdcard

    OUT.mkdir(parents=True, exist_ok=True)
    try:
        card: Path | None = sdcard.make(OUT / "sd.img", 8)
    except OSError as e:
        print(f"no card in the loopback: {e}", file=sys.stderr, flush=True)
        card = None
    console, url = loopback_shard.start_console(loopback_program(), loopback_shard.free_port(7100), True, card)
    atexit.register(loopback_shard.stop_console, console)
    return url


# ------------------------------------------------------------------- images
def diff_images(a_path: Path, b_path: Path, diff_path: Path, threshold: int) -> dict:
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size)
    delta = ImageChops.difference(a, b)
    r, g, bl = delta.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), bl).point(lambda v: 255 if v > threshold else 0)
    differing = sum(mask.histogram()[255:])
    total = a.size[0] * a.size[1]
    base = ImageChops.multiply(b, Image.new("RGB", b.size, (70, 70, 70)))
    overlay = Image.new("RGB", b.size, (255, 0, 255))
    out = Image.composite(overlay, base, mask)
    out.save(diff_path)
    return {"percent": round(100.0 * differing / total, 3), "pixels": differing, "bbox": mask.getbbox()}


def blink(a_path: Path, b_path: Path, gif_path: Path) -> None:
    frames = [Image.open(p).convert("P", palette=Image.ADAPTIVE, colors=256) for p in (a_path, b_path)]
    frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=650, loop=0)


def filmstrip(rows: list[tuple[list[dict], Path]], n: int, path: Path) -> None:
    """One frame per step per executor: A on the first row, B on the second. Shows the transitions."""
    w, h, pad = 192, 320, 8
    sheet = Image.new("RGB", (n * (w + pad) + 2 * pad, len(rows) * (h + pad) + 2 * pad), (12, 16, 24))
    draw = ImageDraw.Draw(sheet)
    for row, (steps, workdir) in enumerate(rows):
        for k, st in enumerate(steps[:n]):
            im = Image.open(workdir / st["png"]).convert("RGB").resize((w, h))
            x, y = pad + k * (w + pad), pad + row * (h + pad)
            sheet.paste(im, (x, y))
            if k < len(steps) - 1:
                draw.text((x + w + 1, y + h // 2), ">", fill=(200, 200, 200))
    sheet.save(path)


# ------------------------------------------------------------------- videos
def run(cmd: list[str], timeout: int = 180) -> bool:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def side_by_side(a: dict, b: dict, workdir_a: Path, workdir_b: Path, out: Path) -> str | None:
    """One video in which step i starts at the same moment on both sides."""
    raw_a = workdir_a / "raw-a.mp4" if a.get("raw_video") else None
    workdir = out
    if raw_a is None or not raw_a.exists():
        return None
    # B: its step frames held for the duration each step took on B
    segs = []
    lines = []
    sb = b["steps"]
    for k, st in enumerate(sb):
        dur = (sb[k + 1]["t"] - st["t"]) if k + 1 < len(sb) else 1.0
        lines.append(f"file '{(workdir_b / st['png']).resolve()}'")
        lines.append(f"duration {max(0.3, min(dur, 4.0)):.2f}")
    (workdir / "b.txt").write_text("\n".join(lines) + "\n")
    if not run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(workdir / "b.txt"),
                "-vf", "fps=8,format=yuv420p", str(workdir / "b.mp4")]):
        return None
    sa = a["steps"]
    parts = []
    for k in range(min(len(sa), len(sb))):
        da = (sa[k + 1]["t"] - sa[k]["t"]) if k + 1 < len(sa) else 1.0
        db = (sb[k + 1]["t"] - sb[k]["t"]) if k + 1 < len(sb) else 1.0
        dur = max(0.4, min(da, db, 4.0))
        part = workdir / f"seg{k:03d}.mp4"
        ok = run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{max(0.0, sa[k]['t']):.2f}", "-t", f"{dur:.2f}",
                  "-i", str(raw_a), "-ss", f"{max(0.0, sb[k]['t']):.2f}", "-t", f"{dur:.2f}", "-i", str(workdir / "b.mp4"),
                  "-filter_complex", "[0:v]fps=8,setsar=1[a];[1:v]fps=8,setsar=1[b];[a][b]hstack=inputs=2",
                  "-pix_fmt", "yuv420p", str(part)])
        if ok:
            parts.append(part)
    if not parts:
        return None
    (workdir / "segs.txt").write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    out = workdir / "ab.mp4"
    if run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(workdir / "segs.txt"),
            "-c", "copy", str(out)]):
        for p in parts:
            p.unlink()
        return "ab.mp4"
    return None


# --------------------------------------------------------------------- html
CSS = """
body{background:#0d1117;color:#e6edf3;font:14px system-ui,sans-serif;margin:0;padding:16px}
h1{font-size:20px} h2{font-size:16px;margin-top:28px} a{color:#58a6ff} code{color:#9cb8d6}
table{border-collapse:collapse;width:100%} td,th{vertical-align:top;padding:8px 10px;border-bottom:1px solid #21262d;text-align:left}
img.screen{width:240px;height:400px;image-rendering:auto;display:block}
.ab{position:relative;width:240px;height:400px} .ab img{position:absolute;left:0;top:0}
.ab .a{clip-path:inset(0 calc(100% - var(--x,50%)) 0 0)} .ab.blink .a{visibility:hidden}
.ab input{position:absolute;left:0;bottom:-22px;width:240px}
.pct{font-weight:bold} .hot{color:#ff5b8f} .warm{color:#ffb347} .cool{color:#3fb950}
video{width:320px} .meta{color:#8b949e}
"""
JS = """
document.querySelectorAll('.ab').forEach(function(el){
  var r=el.querySelector('input'); r.oninput=function(){el.style.setProperty('--x',r.value+'%')};
});
function blink(btn){var el=btn.closest('td').querySelector('.ab');el.classList.toggle('blink');}
"""


def html_page(story: dict, a: dict, b: dict, diffs: list[dict], videos: dict, title_a: str, title_b: str) -> str:
    n = min(len(a["steps"]), len(b["steps"]))
    cls = lambda p: "hot" if p >= 5 else ("warm" if p >= 1 else "cool")  # noqa: E731
    rows = []
    for k in range(n):
        sa, sb, df = a["steps"][k], b["steps"][k], diffs[k]
        act = f"{html.escape(str(sa.get('action')))} {html.escape(str(sa.get('label', '')))}"
        rows.append(
            f"<tr><td><b>step {k}</b><br>{act}<br><span class='meta'>{html.escape(json.dumps(sa.get('expect'), ensure_ascii=False)[:200]) if sa.get('expect') else ''}</span>"
            f"<br><span class='meta'>A: {html.escape(str(sa['screen']))}</span><br><span class='meta'>B: {html.escape(str(sb['screen']))}</span></td>"
            f"<td><div class='ab'><img class='b' src='../{html.escape(title_b)}/{sb['png']}'><img class='a' src='../{html.escape(title_a)}/{sa['png']}'>"
            f"<input type='range' min='0' max='100' value='50'></div><button onclick='blink(this)'>blink A/B</button></td>"
            f"<td><img class='screen' src='diff{k:03d}.png'><br><span class='pct {cls(df['percent'])}'>{df['percent']}%</span> of pixels differ</td></tr>")
    vids = "".join(f"<p>{html.escape(name)}<br><video controls src='{html.escape(src)}'></video></p>"
                   for name, src in videos.items() if src)
    errs = "".join(f"<p class='hot'>{html.escape(name)}: {html.escape(str(r.get('error')))}</p>" for name, r in ((title_a, a), (title_b, b)) if r.get("error"))
    mean = round(sum(d["percent"] for d in diffs) / max(1, len(diffs)), 3)
    return (f"<!doctype html><meta charset='utf-8'><title>{html.escape(story['id'])}</title><style>{CSS}</style>"
            f"<h1>A/B: {html.escape(story['id'])}</h1><p>{html.escape(story.get('title', ''))}</p>"
            f"<p>A = {html.escape(title_a)}, B = {html.escape(title_b)}. Mean diff {mean}% over {len(diffs)} steps. "
            f"Generated {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())} by tools/ab_report.py.</p>{errs}"
            f"<h2>Filmstrip (A above, B below)</h2><img src='strip.png' style='max-width:100%'>"
            f"<h2>Recordings</h2><table><tr><td>{vids}</td></tr></table>"
            f"<h2>Steps</h2><table><tr><th>step</th><th>A/B (slider)</th><th>diff (magenta = differs)</th></tr>{''.join(rows)}</table>"
            f"<script>{JS}</script>")


# ---------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--suite", help="process every story of a story file")
    ap.add_argument("--a", default="legacy_sim")
    ap.add_argument("--b", default="serial")
    ap.add_argument("--threshold", type=int, default=32, help="max channel delta for a pixel to count as different")
    ap.add_argument("--max-diff", type=float, help="exit 1 when any step differs by more than this percentage")
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    spec = load_spec()
    by_id = {s["id"]: s for s in spec["stories"]}
    if args.suite:
        ids = [s["id"] for s in json.loads(Path(args.suite).read_text()).get("stories", [])]
    else:
        ids = args.ids
    if not ids:
        ap.error("give story ids or --suite")
    out_root = Path(args.out)
    if "serial" in (args.a, args.b) and not os.environ.get("SPECTER_BOARD_CONSOLE"):
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
        os.environ["SPECTER_BOARD_CONSOLE"] = serve_loopback()
        print(f"loopback console: {os.environ['SPECTER_BOARD_CONSOLE']}", flush=True)
    index = []
    worst = 0.0
    for sid in ids:
        story = by_id.get(sid)
        if story is None:
            print(f"{sid}: unknown story")
            continue
        workdir = out_root / sid
        workdir.mkdir(parents=True, exist_ok=True)
        print(f"{sid}: recording {args.a} ...", flush=True)
        a = record(args.a, story, workdir / args.a, not args.no_video)
        print(f"{sid}: recording {args.b} ...", flush=True)
        b = record(args.b, story, workdir / args.b, not args.no_video)
        n = min(len(a["steps"]), len(b["steps"]))
        diffs = []
        for k in range(n):
            df = diff_images(workdir / args.a / a["steps"][k]["png"], workdir / args.b / b["steps"][k]["png"],
                             workdir / f"diff{k:03d}.png", args.threshold)
            df["step"] = k
            diffs.append(df)
            blink(workdir / args.a / a["steps"][k]["png"], workdir / args.b / b["steps"][k]["png"], workdir / f"blink{k:03d}.gif")
        if n:
            filmstrip([(a["steps"], workdir / args.a), (b["steps"], workdir / args.b)], n, workdir / "strip.png")
        videos = {"A (legacy, live capture)": (args.a + "/" + a["raw_video"]) if a.get("raw_video") else None}
        if not args.no_video and n:
            abv = side_by_side(a, b, workdir / args.a, workdir / args.b, workdir)
            videos["A | B side by side (every step starts together)"] = abv
        (workdir / "index.html").write_text(html_page(story, a, b, diffs, videos, args.a, args.b))
        report = {"story": sid, "a": args.a, "b": args.b, "threshold": args.threshold, "diffs": diffs,
                  "error_a": a.get("error"), "error_b": b.get("error"), "steps_a": a["steps"], "steps_b": b["steps"]}
        (workdir / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
        mean = round(sum(d["percent"] for d in diffs) / max(1, len(diffs)), 3)
        top = max(diffs, key=lambda d: d["percent"]) if diffs else {"percent": 0, "step": 0}
        worst = max(worst, top["percent"])
        status = "ok" if not (a.get("error") or b.get("error")) else "FAILED"
        index.append({"id": sid, "steps": n, "mean": mean, "worst": top, "status": status})
        print(f"{sid}: {n} steps, mean diff {mean}%, worst {top['percent']}% at step {top['step']}, {status} -> {workdir / 'index.html'}", flush=True)
    rows = "".join(f"<tr><td><a href='{r['id']}/index.html'>{html.escape(r['id'])}</a></td><td>{r['steps']}</td>"
                   f"<td>{r['mean']}%</td><td>{r['worst']['percent']}% (step {r['worst']['step']})</td><td>{r['status']}</td></tr>"
                   for r in index)
    (out_root / "index.html").write_text(
        f"<!doctype html><meta charset='utf-8'><title>A/B reports</title><style>{CSS}</style><h1>A/B visual reports</h1>"
        f"<p>A = {html.escape(args.a)}, B = {html.escape(args.b)}, threshold {args.threshold}. Diff is a review aid, not a gate.</p>"
        f"<table><tr><th>story</th><th>steps</th><th>mean diff</th><th>worst step</th><th>status</th></tr>{rows}</table>")
    print(f"index: {out_root / 'index.html'}")
    if args.max_diff is not None and worst > args.max_diff:
        print(f"FAIL: worst step differs by {worst}% > {args.max_diff}%")
        return 1
    return 1 if any(r["status"] == "FAILED" for r in index) else 0


if __name__ == "__main__":
    sys.exit(main())
