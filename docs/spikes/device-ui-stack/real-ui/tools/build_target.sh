#!/bin/bash
# Builds every target variant in sequence, logging each one. Run from anywhere.
S=$(cd "$(dirname "$0")/../.." && pwd)
cd "$S" || exit 1
export CARGO_TARGET_DIR=$S/target
T=thumbv7em-none-eabihf
mkdir -p logs elf
SUMMARY=logs/00_target_builds_summary.txt
: > "$SUMMARY"

run() {
  # name, env-prefix (may be empty), package, features (may be empty)
  local name=$1 envp=$2 pkg=$3 feats=$4
  local bin=$pkg t0 t1 rc
  [ "$pkg" = real-ui ] && bin=real-ui
  t0=$(date +%s)
  if [ -n "$feats" ]; then
    env $envp cargo build --release --target "$T" -p "$pkg" --features "$feats" > "logs/$name.log" 2>&1; rc=$?
  else
    env $envp cargo build --release --target "$T" -p "$pkg" > "logs/$name.log" 2>&1; rc=$?
  fi
  t1=$(date +%s)
  echo "$name: cargo build --release --target $T -p $pkg ${feats:+--features $feats} ${envp:+env: $envp} -> exit $rc, $((t1 - t0)) s, $(date -u +%H:%M:%S)" | tee -a "$SUMMARY"
  if [ -f "target/$T/release/$bin" ]; then
    cp -f "target/$T/release/$bin" "elf/$name.elf"
    echo "  entry: $(readelf -h "elf/$name.elf" | grep Entry)" | tee -a "$SUMMARY"
  fi
}

run 01_baseline            ""            baseline-probe ""
run 02_toy_probe           ""            toy-probe      ""
run 03_real_ui_as_is       ""            real-ui        "as-is"
run 04_real_ui_full_nopath ""            real-ui        ""
run 05_real_ui_theme_fonts "SLINT_FONT_SIZES=16,28" real-ui ""
run 06_real_ui_v1          ""            real-ui        "v1"
run 07_real_ui_v2          ""            real-ui        "v2"
run 08_real_ui_v3          ""            real-ui        "v3"
run 09_real_ui_sparse      ""            real-ui        "sparse"
cargo tree --target "$T" -p real-ui -e normal --prefix none 2>/dev/null | sort -u > logs/40_target_deps_real_ui.txt
cargo tree --target "$T" -p real-ui -e normal --prefix "{p} [{f}]" 2>/dev/null | grep -i "slint" > logs/41_target_slint_features.txt
echo "ALL DONE $(date -u +%H:%M:%S)" | tee -a "$SUMMARY"
