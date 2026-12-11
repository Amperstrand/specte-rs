#!/bin/bash
# legacy_root.sh [<dest>]: the tree of the legacy as the tools of this lane read it, for
# SPECTER_LEGACY_ROOT (whose default, /root/src/specter-diy, is not on every host).
#
#   SPECTER_LEGACY_ROOT=<dest> python3 -m unittest discover -s rust/board/tools -p 'test_*.py'
#   SPECTER_LEGACY_ROOT=<dest> .venv/bin/python tools/validate_spec.py
#
# What is needed: `src/` of the oracle (the recorded stories were made on it) and
# `f469-disco/libs/common/embit/src/embit/`, whose bip39 judges a request no app knows
# (python/specter_harness/spec.py) and whose bip32, bip39, bip85 and descriptor make the
# expectations of rust/board/tools/legacy_files.py. The ref trees of the host have the one
# without the other, so this puts both under one root:
#   <dest>/src          a link to the `src` of the oracle (read-only, changed by nobody)
#   <dest>/f469-disco   a clone of the firmware at the commit the tree of the oracle names,
#                       with its submodule embit alone (the other three are not needed)
# Nothing is built, and nothing of a ref tree is changed. The clones are read from GitHub.
set -eu
DEST=${1:-$HOME/specte-virt/lanes/storage-scratch/legacy-root}
ORACLE=${SPECTER_ORACLE:-$HOME/specte-virt/ref/specter-diy-fa39eb7}
F469=9dd8515aaa0de80cf5d2ae1499de14beb33f863a   # f469-disco, named by the tree of the oracle
EMBIT=eb6104fd85d3becabba628756cd5e1b75619f3a1   # embit, named by f469-disco at that commit
[ -f "$ORACLE/src/apps/xpubs/xpubs.py" ] || { echo "no oracle at $ORACLE (SPECTER_ORACLE)" >&2; exit 2; }
mkdir -p "$DEST"
cd "$DEST"
if [ ! -d f469-disco/.git ]; then
  git clone -q --no-checkout https://github.com/Amperstrand/f469-disco f469-disco
fi
git -C f469-disco checkout -q "$F469"
[ "$(git -C f469-disco submodule status libs/common/embit | cut -c1-40)" = "$EMBIT" ] || \
  git -C f469-disco submodule update --init --depth 1 libs/common/embit
ln -sfn "$ORACLE/src" src
echo "SPECTER_LEGACY_ROOT=$DEST"
ls "$DEST/f469-disco/libs/common/embit/src/embit/bip85.py" "$DEST/src/apps/xpubs/xpubs.py"
