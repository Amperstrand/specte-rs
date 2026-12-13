# Two small fixes of the tools, 2026-12-12 (lane `tools-small`)

Pull request #324, branch `tools/small-fixes-1212`, from `origin/main` at `401e8681d9755bde9e038acb360fb18f4704f457`.

- Unit A: the test of the flag `--usb` reads where the flag is read (#297, #318). `rust/board/tools/test_usb_wire.py`.
- Unit B: the story report labels the frames of the wallet as the wallet's (#304). `rust/board/tools/story_report.py`.

Every command below was run from the root of the worktree.

## Unit A: the test of the flag `--usb` (#297, #318)

**Why red on `main`.** #293 (`8940c91`) moved the reading of the arguments of the example out of
`rust/board/device/examples/loopback.rs` into `rust/board/device/examples/loopback/common.rs`
(`DeviceArgs::parse`, line 266 there: `arg.strip_prefix("--usb=")`). The test
`test_the_example_reads_the_flag_the_tool_writes` read `loopback.rs` alone.

**The change.** `example_sources()` returns the example and the modules under the directory of its
name (`examples/loopback/*.rs`), and the test reads that. Nothing else changes: the example, the
console tool and the flag are as they were.

The suite, with the example built once (`SPECTE_LOOPBACK=<built examples/loopback>`, the build
through `heavy`):

| | `rust/board/tools/test_usb_wire.py` |
|---|---|
| on `main` (`401e868`) | `Ran 20 tests in 201.720s`, `FAILED (failures=1, skipped=1)` (`unit-a-before.txt`) |
| on this branch, the final code | `Ran 20 tests in 198.136s`, `OK (skipped=1)` (`unit-a-after.txt`) |

The one skipped, before and after: `test_the_legacy_serial_client_speaks_to_the_port_through_a_pty`,
"pyserial and hwilib are needed (uv pip install hwi): No module named 'hwilib'".

**Two mutants**, each in a scratch copy of `rust/board/tools`, `rust/board/device/examples` and
`rust/board/device/tests`; the worktree is only read (`unit-a-mutants.txt`):

1. The expression gone from `examples/loopback/common.rs`: the test FAILS
   (`AssertionError: 'arg.strip_prefix("--usb=")' not found in ...`). Undone: OK.
2. The expression only outside `examples/loopback/` (a comment in `examples/window.rs` and a new
   `examples/elsewhere/common.rs`), gone from `examples/loopback/common.rs`: the test FAILS. The
   test reads the example's directory, not the tree.

## Unit B: the story report labels the frames of the wallet (#304)

**What was wrong.** `story_report.py` called every frame the device's. In the report of #301
(`../2026-12-12-qr-sign/loopback-qr-sign/`) eight of the 24 frames are the codes the wallet showed
the device, drawn by `qr_sign.py` (`_wallet_code`); the report said `24 device frames, 0 host
screens`, and the band of the video over a code of the wallet read `qr-sign | device`.

**The choice.** The report reads the name the picture is given today: `NN-wallet-<form>-code-MM.png`,
which `qr_sign.py` writes beside the picture of the device the code goes with (`NN` is the number
of that picture). Not a directory of their own: that is a change to what the journey writes and to
`test_qr_sign.py`, and it would leave every run made so far, the evidence of #301 among them,
without the label. The name is where the frame was taken, as the side that drew it wrote it; the
record of the journey is not read for it. The rule is on the name of the file:
`WALLET_PICTURE = r"\d+-wallet-[a-z0-9]+-code-\d+\.png$"`.

**What changes, for a picture of the wallet** (the frames of the device change nothing):

- `timeline.json`: every frame has a `device`, `the wallet` for these and `the device` for the others.
- statistics: `wallet_frames` is new; `device_frames` counts the frames of the device.
- the line the tool prints: `16 device frames, 8 wallet frames, 0 host screens`.
- the page: `FRAMES 16 device, 8 wallet, 0 host`; the frames of the wallet stand under their own
  heading, `FRAMES OF THE WALLET`, captioned `the wallet: <name> — placed by ...`.
- the band of the video: `qr-sign | the wallet | 03-wallet-text-code-01.png | 0.40s`.
- `output.xml`: the caption `the wallet: <name> — placed by ...`.

**Tests** (`rust/board/tools/test_story_report.py`: 14 before, 3 new; `Ran 17 tests in 1.167s`,
`OK`):

- `test_two_of_the_device_and_one_of_the_wallet`: a made run with two pictures of the device and
  one of the wallet gives `2 device frames, 1 wallet frames`, the page `2 device, 1 wallet, 0
  host`, the frame labelled `the wallet` in the timeline and in `output.xml`.
- `test_the_band_of_the_video_names_the_wallet`: the band of the video says `device` over
  `02-export.png` and `the wallet` over `02-wallet-text-code-01.png`.
- `test_the_run_of_qr_sign_left_on_disk_is_read_as_it_was_taken`: the record of #301 on disk names
  eight pictures under `the_wallet_shows`: they are the wallet's for the report; the fifteen under
  `the_scan_opens`, `the_review`, `the_device_reads` and `the_wallet_reads` are the device's; the
  report of that run counts 16 and 8.

**Before and after, on the same made run** (`unit-b-made-run/journey-run/`: two pictures of the
device, and beside the second the code the wallet shows, named as `qr_sign.py` names it):

| `main` (`401e868`) (`unit-b-main-says.txt`) | this branch (`unit-b-made-run/summary.txt`) |
|---|---|
| `3 device frames, 0 host screens` | `2 device frames, 1 wallet frames, 0 host screens` |
| `FRAMES 3 device, 0 host` | `FRAMES 2 device, 1 wallet, 0 host` |
| band `export \| device \| 02-wallet-text-code-01.png \| 0.40s` | band `export \| the wallet \| 02-wallet-text-code-01.png \| 0.40s` |

The three tests against the `story_report.py` of `main` fail (`unit-b-before.txt`):
`AttributeError: module 'story_report' has no attribute 'origin_of'`, `KeyError: 'wallet_frames'`,
and the band `export | device | 02-wallet-text-code-01.png | 0.40s` not matching `the wallet`.

**The report of #301, made again from its run directory, no new journey** (`unit-b-qr-sign-301/`):

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/story_report.py \
        docs/research/experiments/2026-12-12-qr-sign/loopback-qr-sign \
        --out docs/research/experiments/2026-12-12-tools-small/unit-b-qr-sign-301 \
        --title "A signature by the camera, end to end, in the three forms of the legacy (loopback, regtest)"

    PASS: A signature by the camera, end to end, in the three forms of the legacy (loopback, regtest) — 46 steps (46 PASS, 0 FAIL, 0 SKIP), 64/64 checks, 16 device frames, 8 wallet frames, 0 host screens

The 46 steps, the 24 frames and their placements are those of the report committed with #301;
eight frames are labelled `the wallet` (`unit-b-qr-sign-301/timeline.json`, `summary.txt`). Nothing
of the run directory is written. Kept here: `timeline.json`, `summary.txt` and two bands of the
video; not kept: `index.html`, `output.xml` and `story.mp4`, made again by the command above.

**What I saw, opening the pictures** (each a frame of `story.mp4` taken with `ffmpeg -ss`, the band
of 56 pixels above the picture):

- `unit-b-made-run/band-of-the-video-wallet.png`: a green line `#007 [PASS] tap Single key`, under
  it in grey `export | the wallet | 02-wallet-text-code-01.png | 0.40s`; on the dark body a white
  square, the made code of the wallet.
- `unit-b-made-run/band-of-the-video-device.png`: `#005 [PASS] host request: sign (8 chars)`, under
  it `recover | device | 01-confirmation.png | 1.20s`; the body is the made panel of the device, blue.
- `unit-b-made-run/page-step.png`, the page of the made run at step #7 as a browser draws it: the
  block `FRAMES 2 device, 1 wallet, 0 host`; under `DEVICE SCREEN FRAMES` the green panel, captioned
  `02-export.png — placed by journey.json: records the screen it shows (open original)`; under
  `FRAMES OF THE WALLET` the white square, captioned `the wallet: 02-wallet-text-code-01.png — placed
  by journey.json: records the screen it shows (open original)`; every step of the tree at the left
  still tagged `the device`.
- `unit-b-qr-sign-301/band-of-the-video-wallet.png`: `#014 [PASS] qr {"frame": "p1of2
  cHNidP8BAHECAAAAAU...`, under it `qr-sign | the wallet | 03-wallet-text-code-01.png | 0.40s`; the
  body a white square with a black QR code, its three finder patterns in the corners.
- `unit-b-qr-sign-301/band-of-the-video-device.png`, the same step #14: the same first line, under
  it `qr-sign | device | 03-qr-text-code-01.png | 0.40s`; the body the panel of the device: a ring
  progress indicator, `Point scanner to the QR code`, a button `Cancel`.

## How the evidence was made

- `unit-a-mutants.txt`: `mutants_a.py`, below.
- `unit-b-made-run/` and `unit-b-qr-sign-301/`: `evidence_b.py`, below. The page was taken with
  headless Chrome (`google-chrome --headless=new --screenshot`) from a copy of `index.html` with one
  line more at the end, `renderStep(7)`: the call a click on the step in the tree makes. The copy
  was removed after.
- `unit-b-main-says.txt`: the made run read by the `story_report.py` of `main`
  (`git show origin/main:rust/board/tools/story_report.py` in a scratch copy), `before_b.py`.

### `mutants_a.py`

```python
#!/usr/bin/env python3
"""The two mutants of unit A, in a scratch copy of three directories of the tree. The worktree
is read here; nothing of it is changed.

    PYTHONDONTWRITEBYTECODE=1 <worktree>/.venv/bin/python /tmp/opencode/tools-small/mutants_a.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path("/root/src/worktrees/specte-rs-tools-small")
SCRATCH = Path("/tmp/opencode/tools-small/mutant-a")
TEST = "test_usb_wire.TheConsoleTool.test_the_example_reads_the_flag_the_tool_writes"
NEEDLE = 'arg.strip_prefix("--usb=")'
OTHER = 'arg.strip_prefix("--not-the-wire=")'


def fresh() -> Path:
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    board = SCRATCH / "rust" / "board"
    for part in ("tools", "device/examples", "device/tests"):
        shutil.copytree(REPO / "rust" / "board" / part, board / part)
    return board


def run(label: str) -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "-v", TEST],
        cwd=SCRATCH / "rust" / "board" / "tools",
        capture_output=True,
        text=True,
    )
    print(f"=== {label}: rc={proc.returncode} ===")
    for line in (proc.stdout + proc.stderr).splitlines():
        if line.startswith(("test_", "Ran ", "OK", "FAILED", "FAIL:", "AssertionError:")):
            print("    " + line[:110])
    return proc.returncode


def main() -> None:
    board = fresh()
    examples = board / "device" / "examples"
    common = examples / "loopback" / "common.rs"
    unmutated = common.read_text(encoding="utf-8")
    assert unmutated.count(NEEDLE) == 1, unmutated.count(NEEDLE)
    results: list[tuple[str, int, int]] = []

    results.append(("0. the scratch copy as the branch has it", 0, run("0. the scratch copy as the branch has it")))

    common.write_text(unmutated.replace(NEEDLE, OTHER), encoding="utf-8")
    results.append(("1. mutant 1: the expression gone from examples/loopback/common.rs", 1, run("1. mutant 1: the expression gone from examples/loopback/common.rs")))

    common.write_text(unmutated, encoding="utf-8")
    results.append(("1b. mutant 1 undone: common.rs as the branch has it", 0, run("1b. mutant 1 undone: common.rs as the branch has it")))

    common.write_text(unmutated.replace(NEEDLE, OTHER), encoding="utf-8")
    (examples / "window.rs").write_text(
        (examples / "window.rs").read_text(encoding="utf-8") + f"\n// {NEEDLE}\n", encoding="utf-8"
    )
    (examples / "elsewhere").mkdir()
    (examples / "elsewhere" / "common.rs").write_text(f"// {NEEDLE}\n", encoding="utf-8")
    results.append(("2. mutant 2: the expression only outside examples/loopback/", 1, run("2. mutant 2: the expression only outside examples/loopback/")))

    print()
    for label, wanted, got in results:
        print(f"{'as wanted' if wanted == got else 'NOT AS WANTED'}: {label}: rc={got}")


if __name__ == "__main__":
    main()

```

### `evidence_b.py`

```python
#!/usr/bin/env python3
"""The evidence of unit B, written under docs/research/experiments/2026-12-12-tools-small/:
the report of a made run (two frames of the device, one of the wallet), the report of the run of
#301 made again from its run directory, and the band of the video of each, taken as a picture.

    PYTHONDONTWRITEBYTECODE=1 <worktree>/.venv/bin/python /tmp/opencode/tools-small/evidence_b.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path("/root/src/worktrees/specte-rs-tools-small")
sys.path.insert(0, str(WT / "rust" / "board" / "tools"))
import story_report as sr  # noqa: E402
import test_story_report as made  # noqa: E402

OUT = WT / "docs" / "research" / "experiments" / "2026-12-12-tools-small"
QR = WT / "docs" / "research" / "experiments" / "2026-12-12-qr-sign" / "loopback-qr-sign"
SCRATCH = Path("/tmp/opencode/tools-small/unit-b")
STAT = re.compile(r'<div class="stat"><b>Frames</b>[^<]*</div>')


def slides(story: sr.Story) -> list[tuple[Path, str, int, float, float]]:
    """Every slide of the video as `build_video` lays it: the file, where it was taken, the step,
    the second it begins, how long it stays."""
    out: list[tuple[Path, str, int, float, float]] = []
    began = 0.0
    for step in story.steps:
        visuals = [(p, sr.origin_of(p)) for p, _ in step.frames] + [(p, step.device) for p in step.host_screens]
        if not visuals:
            continue
        if step.seconds is not None and step.seconds > 0:
            per = max(sr.MIN_HOLD, min(step.seconds / len(visuals), sr.MAX_HOLD))
        else:
            per = sr.DEFAULT_HOLD
        for path, origin in visuals:
            out.append((path, origin, step.n, began, per))
            began += per
    return out


def grab(mp4: Path, at: float, png: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{at:.3f}", "-i", str(mp4), "-frames:v", "1", str(png)],
        check=True,
        timeout=120,
    )


def say(res: dict) -> list[str]:
    page = res["index_html"].read_text(encoding="utf-8")
    lines = [
        "the line the tool prints: " + sr.format_summary_line(res["story"], res["stats"]),
        "the block FRAMES of the page: " + STAT.search(page).group(0),
        "statistics of timeline.json: "
        + ", ".join(f"{k}={res['stats'][k]}" for k in ("device_frames", "wallet_frames", "host_screens")),
    ]
    for path, origin, n, began, per in slides(res["story"]):
        lines.append(f"    slide at {began:6.2f} s for {per:.2f} s: step #{n:<3} {origin:<10} {path.name}")
    return lines


def made_run() -> None:
    folder = OUT / "unit-b-made-run"
    shutil.rmtree(folder, ignore_errors=True)
    run = made.make_wallet_run(folder)
    res = sr.build_report(run, video=True)
    lines = ["the made run (journey-run/), its report in journey-run/report/:", *say(res)]
    first: dict[str, tuple[Path, float]] = {}
    for path, origin, _n, began, per in slides(res["story"]):
        first.setdefault(origin, (path, began + per / 2))
    for origin, (_path, at) in first.items():
        name = f"band-of-the-video-{origin.removeprefix('the ')}.png"
        grab(res["out"] / "story.mp4", at, folder / name)
        lines.append(f"the band taken from story.mp4 at {at:.2f} s: {name}")
    (folder / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def page_of_the_made_run() -> None:
    folder = OUT / "unit-b-made-run"
    src = folder / "journey-run" / "report" / "index.html"
    tl = json.loads((folder / "journey-run" / "report" / "timeline.json").read_text(encoding="utf-8"))
    step = next(st["n"] for st in tl["steps"] for f in st["frames"] if f["device"] == sr.WALLET)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    # the page beside the original (its relative links hold), with one line more at the end:
    # the call a click on the step in the tree makes
    copy = src.with_name("page-of-the-step.html")
    copy.write_text(
        src.read_text(encoding="utf-8").replace("</body>", f"<script>renderStep({step});</script>\n</body>"),
        encoding="utf-8",
    )
    subprocess.run(
        [
            "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
            f"--user-data-dir={SCRATCH / 'chrome'}", "--window-size=1300,2600",
            f"--screenshot={folder / 'page-step.png'}", copy.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    copy.unlink()
    print(f"the page of the made run at step #{step}, as a browser draws it: page-step.png")


def qr_sign_again() -> None:
    folder = OUT / "unit-b-qr-sign-301"
    shutil.rmtree(folder, ignore_errors=True)
    was = json.loads((QR / "report" / "timeline.json").read_text(encoding="utf-8"))
    res = sr.build_report(QR, out_dir=folder, title=was["title"], video=True)
    old = ", ".join(f"{k}={was['statistics'][k]}" for k in ("device_frames", "host_screens"))
    lines = [
        "the run of #301 (../2026-12-12-qr-sign/loopback-qr-sign/), its report made again with --out;",
        "nothing of the run directory is written (the report committed with #301 stays as it was);",
        "timeline.json as committed with #301: " + old + ";",
        "made again on this branch:",
        *say(res),
    ]
    first: dict[str, tuple[Path, float, int]] = {}
    for path, origin, n, began, per in slides(res["story"]):
        first.setdefault(origin, (path, began + per / 2, n))
    (wallet, at_wallet, n), (device, _at_device, _n) = first[sr.WALLET], first[sr.DEVICE]
    grab(res["out"] / "story.mp4", at_wallet, folder / "band-of-the-video-wallet.png")
    lines.append(f"the band taken from story.mp4 at {at_wallet:.2f} s, step #{n} {wallet.name}: band-of-the-video-wallet.png")
    beside = next(
        (began + per / 2, path.name)
        for path, origin, step, began, per in slides(res["story"])
        if step == n and origin == sr.DEVICE
    )
    grab(res["out"] / "story.mp4", beside[0], folder / "band-of-the-video-device.png")
    lines.append(f"the band of the frame of the device beside it, at {beside[0]:.2f} s, {beside[1]}: band-of-the-video-device.png")
    for name in ("index.html", "output.xml", "story.mp4"):
        (folder / name).unlink()
    lines.append("not kept here (made again by the command in README.md): index.html, output.xml, story.mp4")
    (folder / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    made_run()
    page_of_the_made_run()
    qr_sign_again()

```

### `before_b.py`

```python
#!/usr/bin/env python3
"""What `main` (401e868) says of the made run of unit B: run with PYTHONPATH naming the scratch
copy of the story_report.py of `main`, so that the report read here is the one of `main`.

    PYTHONPATH=/tmp/opencode/tools-small/before-b/rust/board/tools \\
        <worktree>/.venv/bin/python /tmp/opencode/tools-small/before_b.py
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path
from unittest import mock

from PIL import ImageDraw

import story_report as sr

assert "before-b" in sr.__file__, sr.__file__
OUT = Path("/root/src/worktrees/specte-rs-tools-small/docs/research/experiments/2026-12-12-tools-small")
run = OUT / "unit-b-made-run" / "journey-run"

with tempfile.TemporaryDirectory() as td:
    res = sr.build_report(run, out_dir=Path(td) / "report", video=False)
    print("story_report.py read:", sr.__file__)
    print("the line the tool prints: " + sr.format_summary_line(res["story"], res["stats"]))
    page = res["index_html"].read_text(encoding="utf-8")
    print("the block FRAMES of the page: " + re.search(r'<div class="stat"><b>Frames</b>[^<]*</div>', page).group(0))
    print(f"statistics of timeline.json: device_frames={res['stats']['device_frames']}, host_screens={res['stats']['host_screens']}")
    with mock.patch.object(ImageDraw.ImageDraw, "text", autospec=True) as text:
        sr.build_report(run, out_dir=Path(td) / "report-video", video=True)
    for call in text.call_args_list:
        if call.args[1] == (10, 31):
            print("the band of the video: " + call.args[2])

```

## Not done here

- No journey was run: `qr_sign.py` and the other journey tools are untouched, and `test_qr_sign.py`
  was not run (it needs the legacy tree and the two decoders; nothing it reads changed).
- The reports committed with the other runs that hold pictures of the wallet
  (`../2026-12-12-qr-sign/stale-panel/`, `../2026-12-12-animated-redraw/loopback-qr-sign/`) were
  not made again: they record what the tool said then.
- The band says `device` over a frame of the panel, as it always did; only the pictures of the
  wallet get a new word.
