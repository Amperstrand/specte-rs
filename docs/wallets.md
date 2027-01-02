# Three wallets: the catalogue, the evidence and the engine

`tools/wallets/` is the cross-wallet toolkit of the lane WALLET-BEHAVIOR-08: a versioned,
machine-readable behavioural catalogue of the three upstream wallets (Specter-DIY, SeedSigner,
Krux), made from their sources by AST, with nothing of them imported or run, and independent of
the Rust implementation and of the spec; the evidence of what this repository reaches of it;
and one exploration engine with a card and a tap per wallet. `docs/framework.md` claims the
method repeats for other wallets with the same tools: this is that general part. It follows the
owner's direction of 2027-01-01, the brief of WALLET-BEHAVIOR-08: "a reusable, predominantly
zero-token behavioral discovery, differential testing and generative porting framework covering
Specter-DIY, SeedSigner and Krux" (`docs/coordination/DECISIONS.md`, D25, which opens no
feature of a frontend). The brief as the lane received it is cut mid-sentence, after
"Hypothesis-based and seeded explorat": what followed is not known and is not recorded. Every
number here was read on 2027-01-01/02 on x280 at commit `40da057f9e02`.

## The files, and the schema `wallet-catalogue/1`

`spec/catalogue/wallets.json` is hand-written: the cards (`wallet-cards/1`: where each upstream
lives, its pin, its profile). The other files of `spec/catalogue/` are generated, and say "do
not edit" in their `$comment`. The code, `tools/wallets/` (`run.py` is the entry point), adds
no dependency beyond the standard library and this tree's `extract_inventory.py`, `specter_harness`.

The schema is validated by code (`catalogue.validate`, run by `run.py check`), as every format
of this tree is: there is no schema file and no schema library. Its collections and their ids,
as `catalogue.py` states them (in the file, the strings are rows `[line, kind, text]` by module):

| collection | id | what one record says |
|---|---|---|
| modules | (path) | digest and line count of a source file |
| symbols | `sym:<path>#<qualname>` | a class, a function or a method |
| views | `view:<Class>` | a screen, page or view the source defines |
| controls | `ctl:<View>:<slug>[#n]` | one actionable control of a view |
| transitions | `tr:<hash8>` | an edge: view, action, the view it leads to |
| capabilities | `cap:<menu/path>` | a menu item, with the path of labels to it |
| settings | `set:<name>` | a setting, its default and its choices |
| security | `sec:<path>#<line>:<kind>` | a place the source decides something of security |
| strings | (a group per file) | the literals a user can read, each a row `[line, kind, text]` |

A record carries its source location, and (all but a transition and a capability) a fingerprint
of 16 hex. For a symbol and a module it is the one definition the three trees share, that of
`tools/extract_inventory.py`: the sha256 of the symbol's source text, cut to 16 hex (a class of
Specter-DIY too: the tree is read again for it, the legacy inventory keeps none for classes).
Elsewhere a profile hashes the expression, the call record or the literals it reads.

A capability is one per control: the shortest path of labels from a root menu to it. One that
no root reaches (by data, or by a handler the AST could not follow) is kept, marked
`unrooted: true`, under a path from its own view: 45 of 65, 82 of 98 and 17 of 114 at this
commit. `enabled` is `true`, `false` (none at this commit: a handler a page inherits from one
of its bases is found) or `"conditional"` (Krux only; 11): `self.method if cond else None`, so the item is offered only under a condition the
record does not keep.

## Security decisions

A security record is a *candidate* found by a named rule, and `validate` refuses every `status`
but `candidate`: not a reviewed contract. Twelve rules (`SECURITY_RULES`, `profiles/common.py`):
ten over the name of a symbol, `warning-screen` over the base class of a view, `warning-text`
over the text of a literal. They are keyword rules and they make noise: `RAMKeyStore._set_pin`
and `.pin_attempts_max` are candidates of one kind by one rule. None has been reviewed.

## How each profile reads its wallet

- **Krux** (MicroPython). A view: a `Page` subclass, or a function with a menu site. A menu is
  a `Menu(ctx, [(t("Label"), handler)])` call: the label a translation call or a name bound to
  one; the handler `self.method`, a function, a lambda (not followed) or `None` (disabled). A
  transition: a handler opens a page (`X(self.ctx)`), or returns `MENU_CONTINUE` (the menu
  stays), `MENU_EXIT` (the page ends) or `MENU_SHUTDOWN` (the device exits). A setting: an attribute of a
  `SettingsNamespace` subclass. The roots: Disclaimer, TCCodeVerification, Login and Home.
- **SeedSigner** (Python). A view is a `View` subclass whose `run` returns a `Destination`
  (`None` for Home). A control is a `ButtonOption("Label")` of the class or an inline one, shown
  through `self.run_screen(<Screen>, title=…, button_data=[…])`. A transition is a branch of a
  view under its condition, kept as text: `if button_data[selected_menu_num] == self.X: return
  Destination(YView)`, `RET_CODE__BACK_BUTTON`, `RET_CODE__POWER_BUTTON`, an index, or a
  `set_redirect(...)`. A setting is a `SettingsEntry(...)`. The root is `MainMenuView`.
- **Specter-DIY** (MicroPython), through `tools/extract_inventory.py`. A view: a GUI call site
  of kind `screen`, `view:<path>#<line>`. A control: a literal button of that call, or a menu
  item, which the legacy builds as a `(code, "Label")` pair passed to `self.gui.menu(...)`. With
  `pytree` it also reads: a transition, a branch on the menu's answer (`if menuitem == 0: …`) to
  the screens it opens, itself or through a method of the same class (one hop); a setting, an
  uppercase constant of `src/config_default.py`; the roots, the menus of the `menu`, `mainmenu`
  and `initmenu` methods. No other flow transition is read statically: what a screen's buttons
  lead to is this repository's flow model (`spec/flows/*.json`). The tree of a `git archive` of
the commit counts 76 modules where the oracle inventory counts 77: `src/git_info.py` is
written by the legacy build and is not in the commit.

## How to run

`.venv/bin/python tools/wallets/run.py <command>`, as its docstring gives them:

```
run.py inventory  [--wallet W | --all] [--upstream-root DIR] [--write] [--check]
run.py check      [--pins]        the cards, the catalogues and the evidence, validated
run.py coverage   [--wallet W | --all] [--write] [--check]
run.py explore    --wallet W [--tap spec|process|recording] [--setup NAME] [--steps N] [--sessions N]
                 [--walks N] [--seed N] [--out DIR] [--binary PATH] [--network NET]
run.py report     [--out FILE] [--date-stamped]
```

- `inventory --write` writes `spec/catalogue/<wallet>.json` from the upstream at its pin, and
  `--check` builds it again and says what moved; `coverage --write` writes
  `spec/catalogue/evidence/<wallet>.json`, and `--check` says whether it is what the tree gives.
  `check` validates cards, catalogues and evidence; `--pins` also holds every place naming a pin.
- `explore` writes graph, journeys, hypotheses and walks under `build/wallets/<wallet>/<tap>/`
  (not committed). `--tap spec`: Specter-DIY on the Python spec model (no process, no cargo),
  every setup of the committed stories unless `--setup` names one. `--tap process`: the loopback
  of `specte-device` over its console. `--tap recording`: a trace of actions and observations,
  the corpus of the tree or `--recordings DIR`. Defaults: `recording`, 300 steps, 3 sessions.
- `report` writes `build/wallets/report.md`, and with `--date-stamped` a dated copy under
  `docs/research/experiments/`.

The upstreams are read once per host at `~/.cache/specte-rs/upstreams/<wallet>/`, at the pin of
the card (`--upstream-root DIR` or `SPECTE_UPSTREAM_ROOT` names another root), and never
changed; on x280 the Specter-DIY tree is an export without `.git`, so `inventory --check` holds
it by its tree digest, not by its commit. To fetch each (from `spec/catalogue/wallets.json`):

```
git clone https://github.com/cryptoadvance/specter-diy ~/.cache/specte-rs/upstreams/specter-diy && git -C ~/.cache/specte-rs/upstreams/specter-diy checkout --detach fa39eb7f9787c59a2a7f47e7970b2f281be606cd
git clone https://github.com/SeedSigner/seedsigner ~/.cache/specte-rs/upstreams/seedsigner && git -C ~/.cache/specte-rs/upstreams/seedsigner checkout --detach cffdf248151ed1b7fc1984c5ee3aa198db756e3c
git clone https://github.com/selfcustody/krux ~/.cache/specte-rs/upstreams/krux && git -C ~/.cache/specte-rs/upstreams/krux checkout --detach 659df8d38f2a1f92ca1f96180a818659a2e90240
```

## What was run, and what it gave

`run.py inventory --all` (each catalogue's `counts` say the same; `check --pins`: OK):

| wallet | tree digest | modules | symbols | views | controls | transitions | capabilities | settings | security | strings |
|---|---|---|---|---|---|---|---|---|---|---|
| specter-diy | `8c25e536e4e1df74` | 76 | 702 | 163 | 65 | 25 | 65 | 1 | 82 | 956 |
| seedsigner | `9ce35736ae897281` | 64 | 1273 | 124 | 98 | 307 | 98 | 24 | 43 | 733 |
| krux | `b4ebc030f9a9e493` | 88 | 947 | 40 | 114 | 105 | 114 | 73 | 90 | 2355 |

`run.py coverage --all` (exercised / named / unreached, of the total). No transition, setting or
security record is reached for any wallet: the evidence marks views, controls and capabilities.
Every record of the evidence says its `basis`: `shown` (a screen was seen that is this view),
`offered` (a screen a story reaches shows the control; nothing says it was pressed: the 20
controls of specter-diy), `pressed` (a story or a recording took it), `inventory` (a named
match). Krux is joined by the source file of its inventory's menu and by its labels, never by a
label alone.

| wallet | views | controls | capabilities |
|---|---|---|---|
| specter-diy | 89 / 0 / 74 of 163 | 20 / 0 / 45 of 65 | 20 / 0 / 45 of 65 |
| seedsigner | 16 / 0 / 108 of 124 | 11 / 0 / 87 of 98 | 11 / 0 / 87 of 98 |
| krux | 9 / 0 / 31 of 40 | 25 / 3 / 86 of 114 | 25 / 3 / 86 of 114 |

`run.py explore`, on the spec model and on the corpus (a hypothesis is made per control):

| command | traces | sessions | steps | nodes | edges | catalogue views seen | hypotheses |
|---|---|---|---|---|---|---|---|
| `--wallet specter-diy --tap spec --steps 6000 --sessions 8` | 3 setups | 24 | 354 | 45 | 84 | 65 | exercised 19, absent 20, offered-not-taken 2, view-unreached 24 |
| `--wallet seedsigner --tap recording` | 70 | 10 | 250 | 135 | 164 | 16 | offered-not-taken 16, absent 2, view-unreached 80 |
| `--wallet krux --tap recording` | 117 | 0 | 0 | 0 | 0 | 0 | view-unreached 114 |

The spec run gave each of three setups (those of the committed stories) 2000 steps and 8
sessions, and spent 354 of the 6000: then no screen had an action left to try. 81 edges lead to
a node and 3 are dead ends. `--tap process` is NOT_RUN in this lane: it needs the loopback
example built with the wallet's feature (`--binary`, else `SPECTE_LOOPBACK`), and the lane built
none on x280, where it was allowed no build cache (the disk read URGENT: 92 % used, 19 G free).

## What it reuses, and what it does not duplicate

- `tools/extract_inventory.py`: the Specter profile calls `extract_inventory.build(root)` and
  restates its output in the shape of the catalogue; `pytree` takes its `fingerprint` and
  `digest` for the three trees. The spec model of Specter-DIY keeps its explorers of record,
  `tools/specgen/explore.py` and `tools/crawl_legacy.py`: the common engine replaces neither.
- `spec/legacy-map.json`: the evidence of specter-diy (the GUI call sites a story reaches) and
  the join of a state of the spec model to a GUI call site (`SpecterCard.recognizes`).
- `port/ledger.json` (58 divergences: 15 decisions, 23 open findings) and the "Known
  divergences" of `docs/seedsigner.md` and `docs/krux.md` (5 each): read as written (D22).
- `docs/krux-inventory.json`, the Krux campaign's inventory: a menu is joined by its source file
  and its labels to the menu site of the catalogue, an item to the control of that label there:
  `named` when it is built and no story takes it, `exercised` when stories do (its lines do not
  always match the tree at the pin, so they are not what is joined).
- The corpus, `spec/seedsigner/recorded/*.json`, `spec/{seedsigner,krux}/stories/*.json` and
  `spec/stories/*.json`, replayed as traces.

## Limits: what is not done

- A verdict is never `verified` here: the evidence has `exercised`, `named` and `unreached`.
  `verified` is a comparison of two recordings, which `tools/krux/compare.py` and the SeedSigner
  comparison make; their summaries are not in the tree, and the evidence does not read them.
- The SeedSigner reference executor and its tools (`ssref/executor.py`, `make_stories.py`, `compare.py`, the
  two inventory scripts) are in the tree since 2027-01-02 at `tools/seedsigner/` (verbatim; its README says
  what each does and what ran). On x280 RAN: the AST inventory (64 files, 25,638 lines, 342 classes at the pin)
  and the workflow inventory without recordings; NOT_RUN, for want of `embit`, `qrcode` and `urtypes` here:
  `make_stories.py` and the reference executor, so no recording of the reference was made in this lane. The
  SeedSigner catalogue is read by the new profile, not by that executor.
- The Krux and SeedSigner key-sequence stories carry no observations: counted, they join nothing.
- Nothing ran on a board, and the full gate did not run on x280 for this change (x280 cannot run
  it to PASS: the lessons of 2026-12-31 in Amperstrand/ops). What ran: the commands above, and
  `inventory --check` and `coverage --check` (every file is what the tree gives), and
  `tools/test_wallets.py`: 114 tests, OK (49 s to 94 s on this host, under a load of 30 to 38;
  10 s where the upstream trees are not read, `WALLETS_UPSTREAMS=0`). Two other tools'
  tests fail on this host as they fail on the clean `main` of it (`test_reference_stability`,
  `test_regen`: the toolchain the mise shim forces), not from this change. No number here
  qualifies hardware, a firmware or production security.

## Next

1. Bring `ssref/` into the tree under `tools/seedsigner/`: done on 2027-01-02 (verbatim, with a README and its test; its recordings are not made here yet, Limits).
2. Put a comparison summary in the tree, so that a verdict can become `verified`.
3. Run `explore --tap process` for the three frontends where the loopback is built.
4. Review the security candidates, and let `status` say what was reviewed.
