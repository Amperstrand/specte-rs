#!/bin/bash
# vcard_inputs.sh [dir] — the inputs of a Satochip with no hardware (`vcard_satochip.sh`, the
# keyword `Start Simulator Card` of the Robot library), each from its source and taken only if
# it is of the sha256 pinned here. Default dir: build/trusted-reader/sim, which git ignores.
#
#   simulator.jar           Amperstrand/specter-javacard      0d2fea4   MIT repository; the jar Apache-2.0
#   vicc.py                 the lane electrum-satochip, 97b6d6d (not on its remote: VCARD_ELECTRUM)
#   PowerSimCli.java        the lane electrum-satochip, 97b6d6d (not on its remote: VCARD_ELECTRUM)
#                           both MIT (a work of one of cryptoadvance's)
#   api_classic-3.0.4.jar   martinpaljak/oracle_javacard_sdks  7cad0e68  Oracle's Java Card API, to compile against
#   Farm-sato-v0.14-0.2/    Toporin/SatochipApplet 4a7c1199, compiled here   AGPL-3.0
#   Farm-sato-v0.16-0.1/    Toporin/SatochipApplet 048d789a, compiled here   AGPL-3.0
#
# The applet is AGPL and the kit is Oracle's: neither is committed with specte-rs; a run fetches
# them here. The classes are what jCardSim runs (it loads classes, not a CAP), so `javac` is the
# whole build: the API of Java Card 3.0.4, class files of Java 8, as the build of the applet
# itself does. PROVENANCE says what was built, by hash, and where each thing came from.
set -euo pipefail

DIR="${1:-$(cd "$(dirname "$0")/../../.." && pwd)/build/trusted-reader/sim}"
[ -n "$DIR" ] || { echo "the directory of the inputs is an empty word" >&2; exit 2; }
mkdir -p "$DIR/src" "$DIR/out"

have() { [ -f "$2" ] && [ "$(sha256sum < "$2" | cut -c1-64)" = "$1" ]; }

from_github() {  # what, repository, ref, path, sha256, destination
  have "$5" "$6" && { echo "have $1"; return 0; }
  echo "fetch $1: $2/$4 at $3" >&2
  gh api "repos/$2/contents/$4?ref=$3" --jq .content | base64 -d > "$6"
  have "$5" "$6" || { echo "$1 is not of the content pinned here ($5)" >&2; exit 1; }
}

from_lane() {  # what, path, sha256, destination: a file of the lane electrum-satochip that is
  # not on its remote yet (branch satochip-lane-stable-4.8.4), from a checkout of it named by
  # VCARD_ELECTRUM; the hash is what counts, wherever it was taken from
  have "$3" "$4" && { echo "have $1"; return 0; }
  local lane="${VCARD_ELECTRUM:-}"
  if [ -z "$lane" ] || [ ! -f "$lane/$2" ]; then
    gh api "repos/Amperstrand/electrum/contents/$2?ref=97b6d6d470321afc3f60dc63800c3b488910d3ce" --jq .content 2> /dev/null | base64 -d > "$4" 2> /dev/null || true
    if have "$3" "$4"; then echo "fetched $1: Amperstrand/electrum at 97b6d6d470321afc3f60dc63800c3b488910d3ce"; return 0; fi
    echo "$1 is not here, and VCARD_ELECTRUM names no checkout of the lane electrum-satochip holding $2 (branch satochip-lane-stable-4.8.4)" >&2
    exit 1
  fi
  cp "$lane/$2" "$4"
  have "$3" "$4" || { echo "$1 of the checkout given is not of the content pinned here ($3)" >&2; exit 1; }
  echo "took $1 from the checkout of the lane electrum-satochip"
}

applet() {  # tag, name of the directory of the classes, where the sources are
  local tag="$1" name="$2" where="$3" tmp commit
  if [ -d "$DIR/$name/org/satochip/applet" ]; then echo "have $name"; return 0; fi
  commit="$(gh api "repos/Toporin/SatochipApplet/commits/$tag" --jq .sha)"
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/satochip-src-XXXXXX")"
  echo "build $name: Toporin/SatochipApplet $commit" >&2
  curl -sSL "https://codeload.github.com/Toporin/SatochipApplet/tar.gz/$commit" | tar xz -C "$tmp"
  rm -rf "${DIR:?}/$name"; mkdir -p "$DIR/$name"
  javac --release 8 -nowarn -cp "$DIR/src/api_classic-3.0.4.jar" -d "$DIR/$name" "$tmp"/*/"$where"/*.java
  rm -rf "$tmp"
}

from_github "simulator.jar" Amperstrand/specter-javacard 0d2fea4 simulator.jar \
  f482d64f7439e31a0d105549e06602351a1610e393000914d370a88c4b77fbe8 "$DIR/simulator.jar"
from_lane "vicc.py" scripts/satochip_sim/vicc.py \
  22bb23ea58fdef2393f1ea76f6e24ae8d3393992dc2dfc153d20a1dc9ab0629d "$DIR/vicc.py"
from_lane "PowerSimCli.java" scripts/satochip_sim/PowerSimCli.java \
  8aeee1e7459aff4b6e6c62c78e3b9c1ef5cf24ca5b29eb24976277360c241d84 "$DIR/src/PowerSimCli.java"
from_github "api_classic-3.0.4.jar" martinpaljak/oracle_javacard_sdks 7cad0e6870977a8ba39851eb64c7941bce1ddb23 \
  jc320v25.0_kit/lib/api_classic-3.0.4.jar \
  9f49da27b8d25418af4f3f03779a10bac68b145cc612a6364435a528a5c75a43 "$DIR/src/api_classic-3.0.4.jar"

applet 4a7c1199 Farm-sato-v0.14-0.2 src/org/satochip/applet
applet 048d789a Farm-sato-v0.16-0.1 src/main/java/org/satochip/applet

if [ ! -f "$DIR/out/satochip/sim/PowerSimCli.class" ] || [ "$DIR/src/PowerSimCli.java" -nt "$DIR/out/satochip/sim/PowerSimCli.class" ]; then
  rm -rf "${DIR:?}/out"; javac -cp "$DIR/simulator.jar" -d "$DIR/out" "$DIR/src/PowerSimCli.java"
  echo "built PowerSimCli.class"
fi

tree_hash() { (cd "$1" && find . -type f -name '*.class' | sort | xargs sha256sum | sha256sum | cut -c1-64); }
{
  echo "# PROVENANCE of the inputs of a virtual Satochip ($(date -u +%Y-%m-%dT%H:%M:%SZ)), by sha256"
  for f in simulator.jar vicc.py src/PowerSimCli.java src/api_classic-3.0.4.jar; do
    printf '%s  %s\n' "$(sha256sum < "$DIR/$f" | cut -c1-64)" "$f"
  done
  for d in Farm-sato-v0.14-0.2 Farm-sato-v0.16-0.1; do
    [ -d "$DIR/$d" ] && printf '%s  %s  (%s classes, %s)\n' "$(tree_hash "$DIR/$d")" "$d" \
      "$(find "$DIR/$d" -name '*.class' | wc -l)" "$(cd "$DIR/$d" && find . -name '*.class' | sort | tr '\n' ' ')"
  done
  echo "# javac: $(javac -version 2>&1)"
} > "$DIR/PROVENANCE"
cat "$DIR/PROVENANCE"
