#!/usr/bin/env bash
# Builds the wasm module of the board (`specte-wasm`, the device application as a browser
# module) and its two wasm-bindgen glues: one for node (the harnesses of this directory,
# which Node runs as the TypeScript they are) and one without modules (the page), each with
# the `specte_wasm.d.ts` wasm-bindgen writes for it — the types the TypeScript here is checked
# against. For the page it then runs `npm ci`, `tsc --noEmit` and esbuild, which puts
# `app.bundle.js` (the page and jsQR from npm, one IIFE) beside the glue. Nothing here is
# committed: the output goes under `build/wasm-emulator/`, which the tree ignores.
#
#   tools/wasm-emulator/build.sh                 build both glues into build/wasm-emulator
#   tools/wasm-emulator/build.sh --nodejs        the glue of the harnesses only (no npm)
#   tools/wasm-emulator/build.sh --web           the glue and the bundle of the page only
#   SPECTE_WASM_OUT=DIR tools/wasm-emulator/build.sh   another output directory
#   SPECTE_WASM_FEATURES=seedsigner tools/wasm-emulator/build.sh   the module without the feature `krux`
#                                                                (the default: with `seedsigner` and `krux`;
#                                                                a list of features otherwise, none for the Specter frontend alone)
#
# What it needs of the host (the tree's pin gives the rest): Node 22.18 or later with npm
# (the harnesses are TypeScript Node runs itself; the page's bundle is esbuild's); the target
# `wasm32-unknown-unknown` in the pinned toolchain (`rustup target add wasm32-unknown-unknown
# --toolchain 1.100.1`, which this script does not add: the pin is the owner's), a clang that
# emits wasm objects for the C of `secp256k1-sys` (`CC_wasm32_unknown_unknown`) with an
# `llvm-ar` (`AR_wasm32_unknown_unknown`), and the `wasm-bindgen` CLI at the version the lock
# resolved for the crate (`cargo install wasm-bindgen-cli --version <that> --locked`). The
# script says each command it finds missing, and stops.
#
# The build cache is `CARGO_TARGET_DIR` where the caller set it, else
# `build/wasm-emulator/target` (a cold build takes a few minutes; the C of secp256k1 is
# compiled by clang).
set -euo pipefail

# The pin of the tree (rust/board/rust-toolchain.toml) decides the toolchain, as it does for
# the gate: an override of the host's environment is not listened to here. Two of them are
# known: `RUSTUP_TOOLCHAIN` in the environment (unset below), and a shim of a version manager
# in front of cargo (mise sets `RUSTUP_TOOLCHAIN` again inside its shim), which is why cargo
# and rustup are taken from `CARGO_HOME` where they are, not from the PATH.
unset RUSTUP_TOOLCHAIN
CARGO_BIN="${CARGO_HOME:-$HOME/.cargo}/bin/cargo"
RUSTUP_BIN="${CARGO_HOME:-$HOME/.cargo}/bin/rustup"
[[ -x $CARGO_BIN ]] || CARGO_BIN=$(command -v cargo)
[[ -x $RUSTUP_BIN ]] || RUSTUP_BIN=$(command -v rustup)
cargo() { "$CARGO_BIN" "$@"; }
rustup() { "$RUSTUP_BIN" "$@"; }

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
BOARD="$ROOT/rust/board"
OUT="${SPECTE_WASM_OUT:-$ROOT/build/wasm-emulator}"
TARGET=wasm32-unknown-unknown
TOOLCHAIN=$(sed -n 's/^channel *= *"\(.*\)"/\1/p' "$BOARD/rust-toolchain.toml")
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$OUT/target}"

want_nodejs=1 want_web=1
case "${1:-}" in
  "") ;;
  --nodejs) want_web=0 ;;
  --web) want_nodejs=0 ;;
  *) echo "usage: $0 [--nodejs|--web]" >&2; exit 2 ;;
esac

step() { echo "== $*"; }

step "the target $TARGET in the toolchain $TOOLCHAIN"
if ! rustup target list --installed --toolchain "$TOOLCHAIN" | grep -qx "$TARGET"; then
  echo "the toolchain $TOOLCHAIN has no target $TARGET: rustup target add $TARGET --toolchain $TOOLCHAIN" >&2
  exit 3
fi

step "the C compiler of the target"
if [[ -z "${CC_wasm32_unknown_unknown:-}" ]]; then
  if command -v clang >/dev/null; then export CC_wasm32_unknown_unknown=$(command -v clang)
  else echo "no clang for the C of secp256k1-sys: set CC_wasm32_unknown_unknown" >&2; exit 3; fi
fi
if [[ -z "${AR_wasm32_unknown_unknown:-}" ]]; then
  if command -v llvm-ar >/dev/null; then export AR_wasm32_unknown_unknown=$(command -v llvm-ar)
  else echo "no llvm-ar for the C of secp256k1-sys: set AR_wasm32_unknown_unknown" >&2; exit 3; fi
fi
echo "CC_wasm32_unknown_unknown=$CC_wasm32_unknown_unknown AR_wasm32_unknown_unknown=$AR_wasm32_unknown_unknown"

# The browser build is made with the features `seedsigner` and `krux`: the page chooses the
# frontend at boot (`?frontend=seedsigner`, `?frontend=krux`, the control of the header), and
# a module built without a feature refuses that choice with the device's own words
# (SEEDSIGNER_NOT_BUILT, KRUX_NOT_BUILT).
FEATURES="${SPECTE_WASM_FEATURES-seedsigner,krux}"
step "cargo build -p specte-wasm --target $TARGET --release (locked; features: ${FEATURES:-none}; CARGO_TARGET_DIR=$CARGO_TARGET_DIR)"
if [[ -n "$FEATURES" ]]; then
  (cd "$BOARD" && cargo build -q --locked -p specte-wasm --target "$TARGET" --release --features "$FEATURES")
else
  (cd "$BOARD" && cargo build -q --locked -p specte-wasm --target "$TARGET" --release)
fi
WASM="$CARGO_TARGET_DIR/$TARGET/release/specte_wasm.wasm"
[[ -f "$WASM" ]] || { echo "no $WASM after the build" >&2; exit 1; }
echo "$(stat -c '%s bytes' "$WASM"): $WASM"

step "the version of wasm-bindgen the lock resolved for the crate"
BINDGEN=$(cargo metadata --format-version 1 --locked --manifest-path "$BOARD/Cargo.toml" 2>/dev/null \
  | python3 -c 'import json,sys; m=json.load(sys.stdin); print(next(p["version"] for p in m["packages"] if p["name"]=="wasm-bindgen"))')
echo "wasm-bindgen $BINDGEN"
if ! command -v wasm-bindgen >/dev/null; then
  echo "no wasm-bindgen CLI: cargo install wasm-bindgen-cli --version $BINDGEN --locked" >&2
  exit 3
fi
HAVE=$(wasm-bindgen --version | awk '{print $2}')
if [[ "$HAVE" != "$BINDGEN" ]]; then
  echo "wasm-bindgen $HAVE on the host, the crate resolved $BINDGEN: cargo install wasm-bindgen-cli --version $BINDGEN --locked" >&2
  exit 3
fi

mkdir -p "$OUT"
if (( want_nodejs )); then
  step "wasm-bindgen --target nodejs -> $OUT/nodejs (the harnesses require $OUT/nodejs/specte_wasm.js)"
  rm -rf "$OUT/nodejs" && wasm-bindgen --target nodejs --out-dir "$OUT/nodejs" "$WASM"
fi
if (( want_web )); then
  step "wasm-bindgen --target no-modules -> $OUT/web (the page: wasm_bindgen({module_or_path}))"
  rm -rf "$OUT/web" && wasm-bindgen --target no-modules --out-dir "$OUT/web" "$WASM"
  step "the page's bundle: node, npm ci, tsc --noEmit, esbuild (tools/wasm-emulator)"
  if ! command -v npm >/dev/null; then
    echo "no npm on the host: the page's bundle needs Node 22.18 or later with npm" >&2
    exit 3
  fi
  node -e 'const [a, b] = process.versions.node.split(".").map(Number)
    if (a < 22 || (a === 22 && b < 18)) { console.error("node " + process.versions.node + ": 22.18 or later runs the TypeScript here as it is"); process.exit(3) }'
  WEB="$ROOT/tools/wasm-emulator"
  (cd "$WEB" && npm ci --no-audit --no-fund && npm run check && npm run build:web)
fi
echo "ALL BUILT: $OUT"
