# From one firmware to the next: the mirror pipeline

specter-diy is the first project run through this method. The method is meant
to be repeated for Krux, SeedSigner and similar wallets with the same tools
and the same agent briefs. This note records what is general and what is
specific to one project, so the second port starts from the general part.

## The pipeline

| step | tool (specter-diy instance) | output | general? |
|---|---|---|---|
| 1. Inventory | `tools/extract_inventory.py` (AST; `--check` holds the files to the tree) | every module, class, function (end line, fingerprint), GUI call site (each once), string (docstring, text of a screen, other) | yes for Python firmware; C firmware needs a different front end |
| 2. Tap | `tools/legacy_sim/trace_sim.py` + the unix build | input injection and a screen snapshot protocol | per UI toolkit: LVGL here, canvas drawing for Krux, Qt for SeedSigner |
| 3. Crawl | `tools/crawl_legacy.py` | every reachable path, recorded from the device itself | yes, given a tap; the per-project table is small (PIN screen, keyboards, buttons never to press) |
| 4. Host crawl | `tools/crawl_legacy.py host` | every host command, confirmed and declined | yes; the request list comes from the spec's command table |
| 5. Spec | `spec/*.json` | screens, menus, flows, stories with source citations | schema is general; content is the project |
| 6. Model | `python/specter_harness/spec.py`, `rust/model` | the spec made executable | yes |
| 7. Gates | `tools/gate.sh`, Robot suites | same stories on spec, legacy, port | yes |
| 8. Port map | `port/map.json`, `tools/port_map.py` | spec row -> Rust module -> UI element -> tests | yes |
| 9. Sync | re-run 1 to 4 on a new upstream release, diff stories | the upstream delta as work units | yes |

## What an agent needs to be given (and nothing more)

- The skill for the method (gates, oracle rule, how to read a trace).
- The project card: tap facts (ports, boot time, screens that must not be
  pressed, how a PIN and a keyboard are driven), the location of the legacy
  tree and its simulator build.
- One unit of work: a story id, or a flow node, with the evidence attached
  (gate output, trace paths).

## What is specific to each project

| | specter-diy | Krux | SeedSigner |
|---|---|---|---|
| language | MicroPython | MicroPython | Python (PyQt) |
| UI toolkit | LVGL 6 | own canvas drawing | Qt widgets |
| simulator | unix port (SDL) | to verify (pytest mocks exist) | desktop (it is a Linux app) |
| input model | touch, on-screen keyboard | buttons and touch, depends on the board | rotary encoder, buttons |
| host link | USB serial text protocol, QR, SD | QR (camera), SD | QR (camera), SD, USB |

The tap is the only piece that has to be written per project. For Krux and
SeedSigner the tap hooks the drawing layer instead of LVGL (text drawn, image
or QR shown) and the input abstraction (button press, encoder turn, touch).
The crawl, the spec schema, the model, the gates and the port map are reused
as they are; the action vocabulary already has `key`, `digits`, `text`,
`mnemonic`, `pin`, `click` and needs `nav` for encoder style input.

## Spike to prove the framework claim (one or two days)

1. Build or find a simulator for the second project and write a tap that
   produces the same snapshot events (`screen`, `title`, `note`, `buttons`).
2. Run the crawler unchanged (plus its project card) and count screens and edges.
3. Write three stories by hand and make them pass on the legacy device.
4. If steps 2 and 3 work without changing the crawler or the schema, the method
   is a framework; whatever had to be changed becomes the next generalisation.

## The second port starts here: the catalogue and the common engine

Since 2027-01-01 (WALLET-BEHAVIOR-08, D25) the general part has a home of its own:
`tools/wallets/` reads the three upstreams at their pins into one behavioural catalogue
(`spec/catalogue/<wallet>.json`: views, controls, transitions, capabilities, settings, security
candidates, every record with its source location and fingerprint), `spec/catalogue/evidence/`
says what this repository reaches of it, and one exploration engine (`tools/wallets/engine.py`)
walks any executor behind a tap, with a card per wallet (`tools/wallets/taps.py`). What the
spike above asked — a tap per project and the crawl run unchanged — is the engine's `--tap
process` (the loopback of the device) and `--tap recording` (the corpus in the tree).
`docs/wallets.md` says what runs, what was run, and what was not.
