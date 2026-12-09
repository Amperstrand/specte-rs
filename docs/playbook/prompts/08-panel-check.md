# Task: panel check, camera photo versus firmware framebuffer (Part 08)

> **UNDER REVISION, do not run as written (after Part 00, 2026-12-05).** `prior-art.md` found that
> two in-house labgrid rigs exist (`micronuts/tools/hil`, `gm65-scanner/tools/hil`) whose rig
> pattern should be reused instead of a new workspace. The file is rewritten against that survey before it is used again.


You are a computer-vision engineer. Goal: a tool that decides whether the panel of a device shows
what its firmware says it drew. It compares a camera photo with the firmware's own framebuffer
dump. It never compares with simulator images.

## Where things are

- New workspace: `/tmp/opencode/specter-panelcheck/`. Create it, `git init`, no commits.
- Python 3.12 virtual environment in the workspace: `uv venv --python 3.12 .venv`, packages with
  `uv pip install --python .venv/bin/python ...`. Stay under 500 MB; the root filesystem is nearly
  full.
- Read-only references:
  - `/root/rewrite/specte-rs/spec/theme.json` (display 480x800, colours).
  - The design note for this tool:
    `/root/rewrite/specte-rs/docs/playbook/appendix/BLOCKERS-STUBS-AGENTIC-PIPELINE.md`, section 5.
  - Framebuffer dump format of the legacy board firmware:
    `git -C /root/src/specter-diy show feature/hil:docs/hil-architecture.md` (section 9.2).
  - Bench wiring of the camera seat (read, do not use): `/root/src/conwrt-bench/labgrid/seed.yaml`
    (the `f469-specter-film` place and `s20-camera`) and
    `/root/src/conwrt-bench/deploy/exporter-nfc-small.yaml`.

## What to deliver

A Python package `panelcheck` in the workspace with:

1. A pipeline: load photo -> find the screen quad (ArUco corner markers preferred, fallback: the
   largest bright quadrilateral) -> warp to 480x800 -> run OCR -> compare.
2. Three checks, each returning a verdict with a numeric score and a reason:
   - text: the labels found by OCR against the expected texts (structure level);
   - regions: per-region agreement between the warped photo and the framebuffer PNG (structural
     similarity or perceptual hash), robust to brightness, glare and moiré;
   - physical: screen found, not blank, not dominated by one colour, in focus.
3. Outputs per run: `report.json` (verdicts, scores, boxes), an annotated PNG, the warped image.
4. A Robot Framework keyword library `PanelCheck` with at least:
   `Load Panel Photo`, `Load Framebuffer`, `Panel Should Match Framebuffer`,
   `Panel Text Should Contain`.
5. A CLI: `panelcheck compare <photo> <framebuffer.png> [--expect-text a,b,c] [--out dir]`.
6. Tests with synthetic data only. Render fake 480x800 screens with Pillow, photograph them
   synthetically (perspective warp, rotation, brightness and glare gradient, Gaussian noise,
   moiré pattern, slight blur), and assert:
   - a faithful photo passes;
   - wrong text, a missing button, a blank panel and an upside-down panel fail, each with the
   right reason.
7. A README: what it does, thresholds and how they were chosen, how to run the tests, and a
   "bench procedure" section marked UNTESTED ON THE BENCH: fixed rig, locked exposure and focus,
   corner markers, how a frame would be fetched from the `s20-camera` resource according to the
   two config files above.

Packages (all verified on PyPI): `opencv-python-headless`, `rapidocr-onnxruntime`,
`pillow`, `numpy`, `robotframework`, `pytest`. `tesseract` is installed on the host
(`pytesseract`) as a fallback OCR; make the engine selectable.

## Definition of done

- `.venv/bin/pytest -q` passes, including every negative case.
- `.venv/bin/robot` runs a small suite in `tests/robot/` that uses the keyword library on
  synthetic inputs and passes.
- The CLI demo on synthetic inputs produces `report.json` and the annotated PNG; keep the demo
  script and its outputs under `demo/`.
- No network access needed at test time (models ship inside the wheel; if a first download is
  needed, it happens once at install time and is documented).
- `du -sh` of the workspace under 500 MB.

## Standing rules

- English only.
- No commits, no pushes, no pull requests.
- Do not use the bench: no `labgrid-client` acquire, no flashing, no camera is touched. The bench
  procedure is written, not run.
- Do not start, repair or mention restoring any CI runner.
- Never kill a process you did not start; use exact PIDs or `pgrep -x`, never `pgrep -f`.
- Do not modify anything outside the workspace.
- If a premise above is false, stop and report it instead of improvising.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains real command output.
