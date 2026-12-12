# 2026-12-12: the card as a host (`Open SD card file`)

Lane `sd-host`. Issue: #136. Unit: the card is a host — a request is opened from a file of the
card, and the answer is written next to it. This directory is the evidence of the unit; it is
filled as the unit goes.

Status: in course. Nothing below is a result until a run file says so.

## What the legacy does (read, not run)

Oracle: `/root/src/specter-diy`, read only. Lines are of that checkout.

- `SDHost.button = "Open SD card file"` (`src/hosts/sd.py:16`); the main menu calls
  `host.get_data()` (`src/specter.py:379`), and sends the answer back with `host.send_data(*res)`
  (`src/specter.py:387`) when the app returned something that is not `True`, `False` or `None`.
- `get_data` (`src/hosts/sd.py:43-64`): `reset_and_mount`, then
  `select_file([".psbt", ".txt", ".json"])`. `None` means the user cancelled. The file chosen is
  copied to the frame; a `.psbt` (as `endswith` sees the name: with regard to the case) that
  does not already start with `sign ` gets that prefix (`:55-60`).
- `reset_and_mount` (`src/hosts/sd.py:26-33`): `HostError("SD card is not inserted")` when no
  card is in the device; the mount itself raises `RuntimeError` (`src/platform.py:76-77`).
- `select_file` (`src/hosts/sd.py:71-100`): the files of the root whose name ends with one of
  the extensions (lower-cased) and that are files (`0x8000`); none → `HostError` (`:80-82`);
  sorted; grouped by extension in the order of the extensions; a group without a file shows
  `<ext> files - No files`; names over 33 characters are `18 + "..." + 12` (`:66-69`); the menu
  `Select a file`, last button `Cancel`.
- `completed_filename` (`src/hosts/sd.py:102-111`): the suffix is `.` + the fingerprint of the
  device; `.psbt` → `.signed<suffix>.psbt` (every `.psbt` of the name is replaced); otherwise
  `completed<suffix>` goes before the last part of the name.
- `send_data` (`src/hosts/sd.py:114-142`): mounts again; a file of that name already there →
  prompt `Overwrite?` / `File <name> exists. Overwrite?`, and `Cancel` writes nothing and shows
  nothing more; the answer is written whole; prompt `Success!` / `\n\nProcessed request is saved
  to\n\n<name>\n\nShow as QR code?`; `Confirm` → the QR of what was saved (`_show_qr`, `:148-187`:
  base64 is decoded first, and a PSBT then offers `Text`, `Crypto-psbt`, `Legacy BCUR`).
- An error of an app reaches the user as `HostError(str(e))` (`src/specter.py` —
  `process_host_request`): the alert is titled `Host error` and carries the message alone
  (`src/errors.py:1-6`: a `BaseError` prints no name of its own). The exception unwinds to the
  main loop, so the navigation stack is gone (`src/specter.py:204-218`).

## What the spec says (frozen here: a change to it is proposed on the pull request, not made)

- `spec/flows/core.json:757-775`: from the main menu, `Open SD card file` goes to
  `alert.sd_no_files` (no guard), and to `sd.select_file` behind the prose guard *the SD card has
  a file with an allowed extension* (compiled to `["flag", …]`, `rust/model/spec.json:28186-28202`).
- `spec/flows/host.json:276-306`: the states `sd.select_file`, `alert.sd_no_files`,
  `prompt.sd_saved`, `menu.sd_qr_format`.
- `spec/menus.json:712-764`: the menu `sd.select_file` (three sections, each `{{path}}` /
  `{{truncated name}}`, repeated over *files on the card*; `Cancel`), the menu `sd.qr_format`.
- `port/obligations.json`: the three states are *a state no story reaches*, and the five
  transitions out of them *a transition no story fires*.

## What origin/main does with a card that holds a request

(to be recorded here by the probe of the A/B/A: `before/`)

## The change

(in course)

## Runs

(to be written: `before/`, `after/`, `after-again/`)
