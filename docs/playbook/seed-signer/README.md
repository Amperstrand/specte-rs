# SeedSigner against the lane's spec vocabulary: the fit verdict

Taken 2026-12-06 08:20 to 09:08 by agent `seed-signer-survey`, task file `prompts/10a-seed-signer-skin.md`,
read-only, nothing of SeedSigner or of the lane executed. Evidence for decision D15 in `../reasoning.md`.

Files here: `seed-signer-screens.json`, `seed-signer-flows.json`, `seed-signer-stories.json` (drafts in the lane's
vocabulary) and `crawl_seed_signer.py` (regenerates everything from the SeedSigner source). The three large
inventories it also writes (`seed-signer-inventory.json` 276 KB, `seed-signer-navigation.json` 183 KB,
`seed-signer-strings.json` 113 KB) stay in the scratch directory `/tmp/opencode/specter-seed-signer/` until the
second skin is built; they are derived data.

---

# SeedSigner against the lane's vocabulary: what fits

SeedSigner `dev` at `de8de4f`, read only through `crawl_seed_signer.py` (syntax tree, nothing imported or
executed). Lane: `/root/rewrite/specte-rs/spec` (theme, screens, menus, flows, stories),
`python/specter_harness/spec.py` (the model that replays stories), `tools/validate_spec.py`. Line numbers on the
SeedSigner side are relative to `src/seedsigner/`; every one of them was cross-checked against the crawler's
navigation data. Nothing of the lane was run; statements about replay come from reading its code.

Counts used below: 57 modules, 308 classes, 895 functions, 124 View classes, 58 Screen classes deriving from
`BaseScreen` (55 in `gui/screens/`, 3 in `views/screensaver.py`; the base itself not counted), 339 navigation
calls, 254 distinct edges, 56 of them the back sentinel, 3 cycles, 583 user-visible strings.

## Verdicts

| Construct | SeedSigner fact | Lane file and key | Verdict |
|---|---|---|---|
| Theme tokens | No token table in the five crawled directories. Colours, fonts and sizes are Python constants of a class `GUIConstants` that is defined outside them (name search finds no definition) and that screens read as defaults (`gui/screens/screen.py:319-322`, button font name and size). Display geometry is the driver's, at run time (`hardware/displays/display_driver.py:22` width, `:27` height; one driver is 240 by 320, `hardware/displays/ili9341.py:44-45`). The camera runs at 480 by 480 (`gui/screens/scan_screens.py:45`). Images named in the tree: `btc_logo_60x60.png`, `logo_black_240.png`. | `spec/theme.json`: `display`, `colors`, `fonts`, `styles` | fits with an addition to the vocabulary: the lane has one fixed `display`; a SeedSigner skin needs geometry and font sizes per display driver |
| `lvgl_symbols` | No LVGL anywhere. A menu entry is `ButtonOption(label, icon, return_data)` (`gui/screens/screen.py:296`, used at `views/view.py:192-195`): the icon is an argument of the entry, chosen from `SeedSignerIconConstants` or `FontAwesomeIconConstants`, both defined outside the crawled directories. Screens are drawn with renderer primitives (the crawler records 40 draw calls in 19 screen files). | `spec/theme.json`: `lvgl_symbols`; `spec/screens.json`: `widgets[].type` (label, page, btn, qrcode, arc, sw, ta, btnm, table, mbox) | fits with an addition to the vocabulary: an icon table (constant to image) and an image widget; the lane's glyph table has no counterpart |
| `back_button` | One back control, on the top bar of every list screen: `BaseTopNavScreen` (`gui/screens/screen.py:208`). The joystick's left key selects the top bar (`:243`, `:491`), which returns its selected button (`:258`, `:567`); the screens' return code is `RET_CODE__BACK_BUTTON = 1000` (`:25`). A view turns it into `Destination(BackStackView)` (for example `views/seed_views.py:188-189`) and the controller pops its own stack (`controller.py:346-358`). 56 of the 339 navigation calls are this sentinel. | `spec/theme.json`: `back_button`; `spec/screens.json`: `screens.<id>.inputs` ("click back"); `python/specter_harness/spec.py:389-394` (`$pop`) | fits unchanged: a named control that pops one level; only the physical input differs (a key, not a click) |
| Screen base types | `BaseScreen` (`gui/screens/screen.py:31`) and below it `BaseTopNavScreen` (`:208`), `ButtonListScreen` (`:296`), `LargeButtonScreen` (`:576`), `LargeIconStatusScreen` (`:915`), `WarningScreen` (`:1041`), `DireWarningScreen` (`:1054`), `ErrorScreen` (`:1064`), `ResetScreen` (`:1075`), `PowerOffNotRequiredScreen` (`:1090`), `KeyboardScreen`, `QRDisplayScreen` (`:743`), `ScanScreen` (`gui/screens/scan_screens.py:18`), and in `views/screensaver.py` `LogoScreen` (`:21`), `OpeningSplashScreen` (`:57`), `ScreensaverScreen` (`:147`). The 58 screen classes by the class they extend: `ButtonListScreen` 27; `BaseTopNavScreen` 10 (lists and simple pages, among them the keyboard and mnemonic entry screens and the base of the icon menu); `BaseScreen` 7 (the top bar's base, QR display, scan, two camera preview screens, SeedQR zoom, logo); `KeyboardScreen` 4; `WarningEdgesMixin` 4 (text pages inside a warning frame); `WarningScreen` 2 and `LargeIconStatusScreen` 1; `LogoScreen` 2; `LargeButtonScreen` 1 (`MainMenuScreen`, the icon menu, `screen.py:1326`). | `spec/screens.json`: `screen_base`, `screens.<id>.base` (Screen, mnemonic, modal, prompt, alert, qr_alert) | fits with an addition to the vocabulary: list, status, warning and QR screens map on prompt, alert, qr_alert; keyboard, live camera preview and splash have no counterpart |
| Menu model | Menus are lists of `ButtonOption` objects built by each view (`views/view.py:192-195`, `views/seed_views.py:163-167`, `:529-535`). The view identifies the chosen entry by comparing the returned object with its own option, not by label: `button_data[selected_menu_num] == self.SCAN` (`views/view.py:209`), `== self.TYPE_12WORD` (`views/seed_views.py:195`). So labels need not be unique: Tools has two entries named "New seed" (`views/tools_views.py:22-23`). Lists are built at run time: one entry per seed in memory (`views/seed_views.py:45`), only seeds matching the transaction (`views/psbt_views.py:48`), options enabled in settings (`views/seed_views.py:176`). | `spec/menus.json`: `menus.<id>.items` (`value`, `label`, `when`), `back` | fits with an addition to the vocabulary: `value` matches `return_data`; entries must be addressable by value or position, and lists must come from model variables |
| Flow state machine (`do`, `arg`) | One mechanism: a view's `run()` returns `Destination(View_cls, view_args=..., skip_current_view=True, clear_history=True)` (class at `views/view.py:127`; loop at `controller.py:238-374`). 339 calls in 124 views. A view passes arguments forward (`cur_word_index`, `views/seed_views.py:254`; `address_num`, `views/psbt_views.py:374`), redirects without input (`views/seed_views.py:1010-1021`, `:1742-1768`; `views/psbt_views.py:39-42`), and computes in a thread (`views/psbt_views.py:107`, `views/seed_views.py:1871`). Input is a five-way joystick and three buttons polled on GPIO (`hardware/buttons.py:11`, `:67-136`, constants `:169-205`); there is no touch. The five drafts in `seed-signer-flows.json`: 41 states, 120 transitions; `do` click 63, key 31, auto 15, scan 6, text 5; `to` a state 89, `$pop` 28, `error` 3. | `spec/flows/core.json` and the three other flow files: `transitions[]` with `from`, `do`, `arg`, `when`, `to`, `set`, `push`; `python/specter_harness/spec.py:386-424` (`$pop`, automatic transitions) and `:460-565` (matching, `act`) | fits with an addition to the vocabulary: every SeedSigner mechanism is expressible. Additions: cursor selection as an input, open templated labels, a push by default, a variable name for typed digits |
| Host transport over USB | No host link. The name search over every class, function and constant in the five directories finds nothing for USB, serial, CDC, HID, UART or sockets (the only matches are substrings of Failed, Unhandled, Disabled). QR codes are the only way in (`DecodeQR.add_image`, `models/decode_qr.py:50`; decoders `:622-1171`). | `spec/flows/host.json`: `commands`, `pipeline`; `do: "host"` | fits unchanged: the construct is a separate flow file; a SeedSigner skin has no host flow and uses the existing `do: "scan"` |
| Wallet registry and storage | Seeds are held in memory for the session only: `SeedStorage` (`models/seed_storage.py:7`) keeps a list (`self.seeds.append()`, `:27`) and makes no other call but `discard_pending_mnemonic` (`:98`); a seed is pending until finalized (`set_pending_seed` `:15`, `finalize_pending_seed` `:23`). There is no wallet registry: a multisig wallet is one descriptor held by the controller (`views/seed_views.py:1755`, `views/psbt_views.py:519`), loaded from a QR code. Settings do persist, in a file on the microSD: `/mnt/microsd/settings.json` (`models/settings.py:24`; `Settings.save` `:130`, `update` `:141`). | `spec/menus.json` (wallet menus), `spec/flows/wallets.json`; `python/specter_harness/spec.py:582-604` (`wallets`, `wallet.name`) | fits with an addition to the vocabulary: a session list of seeds that is neither registered nor persisted, and the settings file as a stored table |
| Stories | The five journeys need: choose an entry (click, 40 steps), type on the keyboard screen (text, 13), scan with the camera (scan, 2), a key (2). Drafted in `seed-signer-stories.json`: 5 stories, 57 steps, 30 of 41 states and 38 of 120 transitions walked by them. | `spec/stories/recorded.json`: `stories[]` (`id`, `title`, `tags`, `setup.state`, `setup.vars`, `steps`); `tools/validate_spec.py:98-140` (replay) | fits with an addition to the vocabulary: a `scan` step. The schema itself holds every step |

Tally: fits unchanged 2 of 9 (`back_button`; host transport, which SeedSigner does not need). Fits with an
addition 7 of 9. Does not fit 0 of 9: no construct of the vocabulary has to change its meaning for SeedSigner.

Two things are not in the tally because they are not vocabulary, and they matter for a replay:

- The lane's model code has Specter-specific places that a SeedSigner replay runs into: `$pop` on an empty
  stack lands on a state named `menu.main` (`python/specter_harness/spec.py:392`, Specter's id; the drafts
  reuse the name); templated labels are matched against a fixed list (`:510-527`); the `digits` action always
  writes the variable `account_input` (`:536-542`); the `set` keys for lists are written for wallets
  (`:592-603`).
- Rendering is not compared. SeedSigner draws with Pillow primitives on a framebuffer; the lane renders LVGL.
  A SeedSigner skin is a re-implementation in the lane's widgets, using the icon images above.

## Three lists

Fits unchanged:

1. `back_button`: one back control on the top bar, popping one level of the controller's stack.
2. Host transport over USB: SeedSigner does not need it, so nothing has to be added.

Fits with an addition to the vocabulary:

1. Theme tokens: geometry and font sizes per display driver, where the lane has one `display`.
2. Icons: a table from an icon constant to an image, and an image widget, where the lane has `lvgl_symbols`.
3. Screen base types: keyboard, live camera preview and splash screens have no counterpart among
   Screen, mnemonic, modal, prompt, alert, qr_alert.
4. Menu model: entries addressed by value or position (SeedSigner compares objects, labels repeat), and
   lists built from model variables.
5. Flow state machine: cursor selection as an input; templated labels beyond the fixed list; a push by
   default (`skip_current_view` is SeedSigner's exception, a `push` on every transition is the lane's rule);
   a variable name for typed digits; a `scan` that says what kind of code it read.
6. Wallet registry and storage: a list of seeds that lives for one session and is not registered, and the
   settings file as a stored table.
7. Stories: a `scan` step.

Does not fit; the core would have to change: none of the nine constructs. The Specter-specific places in
the model code are listed above the lists so that they are not mistaken for vocabulary; they are small and
localised, not a redesign.

## Screen classes

All 58 screen classes that derive from `BaseScreen` are entries of `seed-signer-screens.json`. The ones
with no counterpart among the lane's base types, which is the addition named in the table:

- Keyboard family (4): `seed_bip85_select_child_index`, `seed_export_xpub_custom_derivation`,
  `tools_coin_flip_entry`, `tools_dice_entropy_entry`.
- Drawn in the full frame, directly on `BaseScreen` (6, plus the base of the top bar,
  `base_top_nav`, which is chrome): `scan`, `tools_image_entropy_live_preview`, `tools_image_entropy_final_image`,
  `seed_transcribe_seed_qr_zoomed_in`, `logo`, `qr_display`.
- Logo family (2): `opening_splash`, `screensaver`.

The other 46 are lists, status, warning and error screens (the keyboard family's own base, `keyboard`, is
counted with the lists); they map on prompt and alert.

## Could the lane replay the stories as they are?

No. Neither `tools/validate_spec.py` nor `python/specter_harness/spec.py` was run (the task allows only the
crawler); this comes from reading their code.

1. Layout. `load_spec` reads one flow per file from `flows/*.json` and merges the states flat, rejecting a
   repeated state id (`python/specter_harness/spec.py:91-95`, `:113-122`). `seed-signer-flows.json` is one
   file holding five flows in a `journeys` array, with the shared states defined once in journey (a). It
   splits into five files as it is.
2. Root files. The loader wants `theme.json`, `screens.json` and `menus.json` (`spec.py:84-85`;
   `tools/validate_spec.py:32`). A SeedSigner root needs a `menus.json` (beyond the two network tables of
   `tools/validate_spec.py:84-85` it can be nearly empty) and a `theme.json`.
3. `scan` steps. The validator's replay knows pin, click, text, digits, mnemonic, key and host and reports
   `unknown action` for anything else (`tools/validate_spec.py:111-128`): 2 steps.
4. Clicks on run-time labels. The model matches a templated `arg` only against a fixed list of names
   (`spec.py:510-527`); `{{fingerprint}}`, `{{candidate word}}`, `{{script type}}` and `{{qr format}}` are not
   in it, so the click finds no transition (`spec.py:545`): 16 steps.
5. Checks written for Specter. Integrity wants every state reachable from a state named `boot`
   (`tools/validate_spec.py:82`) and the two network tables of `menus.json` (`:84-85`). The drafts start at
   `menu.main` or `seed.options`.
6. Not checked: whether the model evaluates a `set` value written as `"$page + 1"`. Its `_value_of`
   (`spec.py:607-656`) resolves some values by literal strings (`"$account_input or 0"`, `:633-644`); whether
   `$name` and `$name + 1` are resolved in general was not read.

What would be needed: the files of 1 and 2; a `scan` step in the validator's replay; the four template names
accepted, or an open list; a start state per flow or a `boot` state. The rest already matches: automatic
transitions are followed on entry (`spec.py:408-416`), `$pop` (`:389-394`), `set` with `stack: clear`
(`:586-588`), guards over variables (`:208-300`).

What was checked instead: `check_flows_stories.py` in this directory walks the five stories through the merged
flows with a small evaluator for the guards used in them. Result: 5 stories, 57 steps, 0 errors, 38 of the 120
transitions and 29 of the 41 states walked. It is not the lane's model.

## What SeedSigner has that the Specter skin lacks

- Camera scan loop: `ScanScreen` (`gui/screens/scan_screens.py:18`) starts the camera (`:62`), reads frames
  (`:237`), feeds the decoder (`:239`), stops it (`:246`, `:264`). `Camera` (`hardware/camera.py:16`):
  `start_video_stream_mode` `:30`, `read_video_stream` `:44`, `stop_video_stream_mode` `:56`,
  `start_single_frame_mode` `:62`, `capture_frame` `:77`.
- Multi-part QR codes: parts are counted while scanning (`gui/screens/scan_screens.py:255-261`); animated
  decoders (`models/decode_qr.py:648` `BaseAnimatedQrDecoder`, `:689` `SpecterPsbtQrDecoder`, `:724`
  `BBQRPsbtQrDecoder`); fountain codes (`helpers/ur2/ur_decoder.py:98`, `URDecoder.receive_part`).
- Seeds held in memory for one session: `models/seed_storage.py:7-101` (list `:27`, finalize `:23`, discard
  `:101`).
- Animated QR display: `QRDisplayScreen` (`gui/screens/screen.py:743`; worker threads `:870-874`; brightness
  keys `:893-901`). Encoders (`models/encode_qr.py`): `:191` simple animated, `:241` Specter legacy xpub,
  `:282` fountain, `:327` `UrXpubQrEncoder`, `:400` `UrPsbtQrEncoder`.
- Settings file: `models/settings.py:21` (`Settings`), `:24` (`/mnt/microsd/settings.json`), save `:130`,
  update `:141`. MicroSD hardware: `hardware/microsd.py:11-12`.
- Hardware: buttons `hardware/buttons.py:11` and `:169-205` (five-way joystick and three buttons on GPIO);
  displays `hardware/displays/display_driver.py:22-27` and drivers such as `hardware/displays/ili9341.py:44-45`;
  camera `hardware/camera.py:16`.
- LEDs and buzzer: listed in the task file, absent in the tree at this commit. The name search over every
  class, function and constant finds no LED, NeoPixel, buzzer or speaker; its seven matches are the endings of
  Failed and shuffled.
- Beyond the task file's list: entropy tools (dice `views/tools_views.py:232-288`, camera `:41-42`, coin flip
  `ToolsCoinFlipEntryScreen`), a test of the written-down mnemonic (`views/seed_views.py:1244-1322`), BIP-85
  child seeds (`:621`), message signing (`:138`, `:615`), an address explorer (`views/tools_views.py:51`),
  "Calc 12th/24th word" (`:48`), Electrum seeds (`views/seed_views.py:166`), transcription of a SeedQR, a
  screensaver (`views/screensaver.py:147`).

## What Specter has that SeedSigner lacks

- Touch. The lane's screens take clicks (inputs such as "click item", "click back", "click confirm").
  SeedSigner has no touch code in the five directories (the name search has two matches,
  `amounts_and_scripts` and `parts_count`); every input goes through `HardwareButtons`
  (`hardware/buttons.py:11`).
- The USB link to a desktop: `spec/flows/host.json`. No such code in SeedSigner (see the table).
- The wallet registry: `spec/flows/wallets.json` and `wallets` in the model (`python/specter_harness/spec.py:582-604`).
  SeedSigner has a list of seeds in memory and at most one multisig descriptor (`views/seed_views.py:1755`).
- Wallet storage on the SD card. SeedSigner's microSD carries the settings file only
  (`models/settings.py:24`); the slot exists (`hardware/microsd.py:11`).
- Smartcard: none in SeedSigner (name search: no match for smartcard, SE050, APDU).

## Premises of the task file that did not hold

- LEDs and buzzer: absent (above).
- The SD card is listed as Specter-only. SeedSigner has a microSD slot and keeps its settings on it.
- Screen classes: the task file names 56 in `gui/screens/*.py`. The crawl finds 55 there that derive from
  `BaseScreen`, plus the base itself, plus 3 in `views/screensaver.py`: 58 deriving classes in all.
