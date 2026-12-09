#!/bin/env bash
# ra.sh -- run a rust-anything release binary CONFINED (spike 005).
#   RA_BIN   the extracted binary (required)
#   RA_WORK  a scratch directory (required): the only writable place; the tree to study is
#            $RA_WORK/specter-diy, unless RA_CWD (inside RA_WORK) names another directory
#   usage: RA_BIN=... RA_WORK=... ./ra.sh <rust-anything arguments>
# Confined: empty network namespace; a root made of read-only /usr only (nothing of /root, /etc,
# /home, /var); HOME and TMPDIR inside RA_WORK; the process dies with this shell.
# The binary is third-party and has no build attestation: do not run it without this wrapper.
set -euo pipefail
: "${RA_BIN:?set RA_BIN to the extracted rust-anything binary}"
: "${RA_WORK:?set RA_WORK to a scratch directory}"
exec bwrap --unshare-net --new-session --die-with-parent --tmpfs / \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --proc /proc --dev /dev \
  --ro-bind "$RA_BIN" "$RA_BIN" \
  --bind "$RA_WORK" "$RA_WORK" \
  --setenv HOME "$RA_WORK/home" --setenv TMPDIR "$RA_WORK/tmp" --setenv PATH /usr/bin:/bin \
  --chdir "$RA_WORK/${RA_CWD:-specter-diy}" \
  -- "$RA_BIN" "$@"
