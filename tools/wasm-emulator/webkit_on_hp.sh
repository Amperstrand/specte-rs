#!/usr/bin/env bash
# tools/wasm-emulator/webkit_on_hp.sh — the WebKit leg of verify_live.py in a disposable job VM on the HP (#627).
#
#   tools/wasm-emulator/webkit_on_hp.sh [--ref REF] [--url URL] [--hp HOST] [--dir DIR] [--follow]
#   (REF: a branch, a tag or a commit of Amperstrand/specte-rs on origin; default main)
#
# Why: playwright's WebKit needs system libraries a workstation cannot install without a root
# action, so the live test of the research page (verify_live.py, #624) ran its WebKit leg nowhere.
# The owner's decision of 2026-12-30 (#627): test it on the HP, in a disposable job VM of the
# session host's factory (kali-live-headless `tools/ci-jobvm.sh`, the `shell` mode), where the
# libraries are installed at the image's build and nothing needs a word.
#
# What it does, in order, on the HP over ssh (every path is under DIR, a directory of its own):
#   1. a store of its own (DIR/store): a copy of the factory's core image, and the layer this script
#      declares — `specte-webkit`: pip and the system libraries WebKit needs on Debian 13, the
#      package list of Playwright's own `install-deps webkit` for that platform (read from its
#      bundle, copied into the profile: a build VM reaches deb.debian.org alone, and the list the
#      host installed for builds has no PyPI), built once by `ci-jobvm.sh image build`, and again
#      only when missing;
#   2. a shallow checkout of this repository at REF (the leg's files travel from that checkout:
#      a branch not yet on main is given by its name or sha);
#   3. one job VM of that image (`ci-jobvm.sh shell`: the egress proxy of a job, with an allowlist
#      of the run's own — the tree's default, PyPI included, plus github.io, the page, and the two
#      hosts Playwright downloads its browsers from; no runner, no GitHub token, nothing imported);
#      in it, as the VM user, with no root: the Python package of Playwright at one version into
#      the user's site, `playwright install webkit` into the user's cache, then
#      `verify_live.py URL --engine=webkit` — the WebKit leg alone, against the live page over https;
#   4. the console of the VM comes back on stdout: the `ok`/`FAIL` lines of the leg and its timings
#      (load, boot, recovery), with the wall of each step; the exit status is the leg's (0: every
#      line ok; 1: a FAIL; 2: the script's own refusal).
#
# The run is made on the HP inside a tmux session of its own (DIR/run.sh > DIR/run.log), so a
# dropped ssh kills nothing; --follow attaches to a run in progress instead of starting another.
# A VM this script launches is this script's to end: the tool ends it when the command is done
# (--max-lifetime 1800 s bounds a hang), and its layer goes with it. Nothing else on the host is
# touched: not the factory's store, not a session's VM, not the default allowlist.
#
# The HP is named by the operator, never written here (no host of the lab is in this file): HP, an
# ssh host; DIR, this script's directory there; KLH, the kali-live-headless checkout of the session
# host (`tools/ci-jobvm.sh` and its profiles); ENTER, the door into the factory's toolchain root on
# that host (the session runner's `enter.sh`: git lives there, the host's own PATH has none). Each
# is an option or an environment variable of its name, and the script refuses without one. The HP
# must have the CI tunnel up (`ci-jobvm.sh net-status`) and tmux. Measured on 2026-12-30:
# docs/research/experiments/2026-12-30-browser-module-live.md, "The WebKit leg in a job VM on the HP".
#
# Test material: the public vector of the stories, through the page itself. Nothing here is the
# gate's; the suite under node is.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

HP=${HP:-}        # an ssh host: the session host
DIR=${DIR:-}      # this script's directory on the HP (any writable directory of its own)
ENTER=${ENTER:-}  # the door into the factory's toolchain root on the HP
KLH=${KLH:-}      # the kali-live-headless checkout on the HP
PROFILE=specte-webkit                   # the layer this script builds: golden-<PROFILE>.qcow2 in its store
PLAYWRIGHT_VERSION=${PLAYWRIGHT_VERSION:-1.66.1}
SMP=${SMP:-4} MEM=${MEM:-4096} RAM_LIMIT_GB=${RAM_LIMIT_GB:-6} MAX_LIFETIME=${MAX_LIFETIME:-1800}
URL=https://amperstrand.github.io/specte-rs/
REF=main
FOLLOW=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ref) REF=$2; shift 2 ;;
    --url) URL=$2; shift 2 ;;
    --hp) HP=$2; shift 2 ;;
    --dir) DIR=$2; shift 2 ;;
    --klh) KLH=$2; shift 2 ;;
    --enter) ENTER=$2; shift 2 ;;
    --follow) FOLLOW=1; shift ;;
    -h|--help) sed -n '2,45p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "webkit_on_hp.sh: unknown option $1" >&2; exit 2 ;;
  esac
done

die() { echo "webkit_on_hp.sh: $*" >&2; exit 2; }
command -v ssh >/dev/null || die "no ssh"
[[ $URL == https://* ]] || die "--url takes the page over https (got $URL)"
[[ -n $HP && -n $DIR && -n $KLH && -n $ENTER ]] || die "give the session host and its facts: --hp HOST --dir DIR --klh DIR --enter FILE (or HP, DIR, KLH, ENTER in the environment)"
[[ $DIR == /* ]] || die "--dir takes an absolute path (got $DIR)"

# The system libraries playwright's WebKit needs on Debian 13: its own list for debian13-x64
# (`install-deps webkit`: driver/package/lib/coreBundle.js of the package, nativeDeps, "webkit"),
# and the fonts of its "tools" list (without xvfb: the leg is headless). Read on 2026-12-30 from
# 1.66.1; a Playwright of another version may name other packages (`playwright install-deps
# webkit --dry-run` prints its list), and the image then says which version it was made for.
WEBKIT_PACKAGES="libsoup-3.0-0 gstreamer1.0-libav gstreamer1.0-plugins-bad gstreamer1.0-plugins-base gstreamer1.0-plugins-good libatk-bridge2.0-0t64 libatk1.0-0t64 libcairo2 libdbus-1-3 libdrm2 libegl1 libenchant-2-2 libepoxy0 libevdev2 libfontconfig1 libfreetype6 libgbm1 libgdk-pixbuf-2.0-0 libgles2 libglib2.0-0t64 libglx0 libgstreamer-gl1.0-0 libgstreamer-plugins-base1.0-0 libgstreamer1.0-0 libgtk-4-1 libgudev-1.0-0 libharfbuzz-icu0 libharfbuzz0b libhyphen0 libicu76 libjpeg62-turbo liblcms2-2 libmanette-0.2-0 libnotify4 libopengl0 libopenjp2-7 libopus0 libpango-1.0-0 libpng16-16t64 libproxy1v5 libsecret-1-0 libwayland-client0 libwayland-egl1 libwayland-server0 libwebp7 libwebpdemux2 libwoff1 libx11-6 libxcomposite1 libxdamage1 libxkbcommon0 libxml2 libxslt1.1 libatomic1 libevent-2.1-7t64 libavif16"
TOOLS_PACKAGES="fonts-noto-color-emoji fonts-unifont xfonts-scalable fonts-liberation fonts-ipafont-gothic fonts-wqy-zenhei fonts-tlwg-loma-otf fonts-freefont-ttf"

# ---- what travels to the HP: the layer's profile and hook, the run's allowlist, and the script
# the HP runs (it reads nothing from this workstation again)
WORK=$(mktemp -d "webkit-on-hp.XXXXXX")
trap 'rm -rf -- "$WORK"' EXIT

cat > "$WORK/$PROFILE.sh" <<EOF
# $PROFILE: the image of the WebKit leg of specte-rs's live page (#627) — a layer on the factory's
# core holding only what the leg needs and no root gives at run time: pip, and the system libraries
# Playwright's WebKit needs on Debian 13 — the package list of playwright $PLAYWRIGHT_VERSION's own
# \`install-deps webkit\` for debian13-x64 (driver/package/lib/coreBundle.js, nativeDeps), copied here
# because a build VM reaches deb.debian.org alone. Playwright itself and its WebKit are installed
# at run time by the VM user (webkit_on_hp.sh, in the VM). No credential, nothing of a session: a
# job VM boots it as any image.
PROFILE_NAME=$PROFILE
PROFILE_LAYER=project
PROFILE_FEATURES="rust"
PROFILE_PACKAGES="python3-pip $WEBKIT_PACKAGES $TOOLS_PACKAGES"
PROFILE_BUILD_HOOK=$DIR/$PROFILE.hook.sh
EOF

cat > "$WORK/$PROFILE.hook.sh" <<EOF
# The $PROFILE image's own build step: a note in the image of what its package list is and for
# which Playwright, so that a run can tell a stale layer from the version it installs.
printf '%s\\n' "playwright $PLAYWRIGHT_VERSION: the webkit and tools packages of debian13-x64, read from its nativeDeps on 2026-12-30" > /etc/ci-jobvm/playwright-webkit-deps
EOF

# the run's allowlist: the factory's default (copied on the HP from the tree) plus the page and
# Playwright's hosts
cat > "$WORK/allow.added.list" <<EOF
# Added for the WebKit leg of specte-rs's live page (#627): the page itself, and the two hosts
# playwright downloads its browsers from (driver/package/lib/coreBundle.js of playwright
# $PLAYWRIGHT_VERSION). Nothing else: the VM has no GitHub token and imports nothing.
github.io
cdn.playwright.dev
playwright.download.prss.microsoft.com
EOF

cat > "$WORK/run.sh" <<'OUTER'
#!/usr/bin/env bash
# The HP side of webkit_on_hp.sh: runs inside a tmux session on the HP, writes run.log and run.status.
set -uo pipefail
DIR=$1; PROFILE=$2; KLH=$3; ENTER=$4; REF=$5; URL=$6; SMP=$7; MEM=$8; RAM_LIMIT_GB=$9; MAX_LIFETIME=${10}; PLAYWRIGHT_VERSION=${11}
cd "$DIR" || exit 2
t0=$(date +%s); stamp() { date -u +%FT%TZ; }
note() { printf '\n== %s (%s, +%ss)\n' "$*" "$(stamp)" "$(( $(date +%s) - t0 ))"; }
refuse() { echo "webkit_on_hp: $*" >&2; echo 2 > run.status.tmp; mv run.status.tmp run.status; exit 2; }
store=$DIR/store; checkout=$DIR/specte-rs; allow=$DIR/allow.list; added=$DIR/allow.added.list
jobvm=(bash "$KLH/tools/ci-jobvm.sh")
inside() { "$ENTER" env CI_JOBVM_STORE="$store" CI_JOBVM_ALLOWLIST="$allow" "$@"; }
# git is the toolchain root's (the host's own PATH has none): every git call goes through enter.sh
gitIn() { "$ENTER" git -C "$checkout" "$@"; }

note "the factory's tunnel"
inside "${jobvm[@]}" net-status || refuse "the CI tunnel is down on the HP (ci-jobvm.sh net-up is by hand, per boot)"

note "the store: the core image copied once from the factory's store"
mkdir -p "$store/logs"
core_src=/var/lib/ci-jobvm/store-accel20
for f in golden-core.qcow2 golden-core.packages golden-core.manifest; do
  [ -e "$store/$f" ] || "$ENTER" cp "$core_src/$f" "$store/$f"
done
"$ENTER" ls -la "$store" | sed 's/^/     /'

note "the allowlist of the run: the tree's default plus what the leg needs"
cat "$KLH/tools/ci-jobvm-allow.list" "$added" > "$allow"
printf '     %s entries beyond the default: %s\n' "$(grep -cvE '^[[:space:]]*(#|$)' "$added")" "$(grep -vE '^[[:space:]]*(#|$)' "$added" | tr '\n' ' ')"

note "the checkout of specte-rs at $REF (shallow)"
[ -d "$checkout/.git" ] || { mkdir -p "$checkout"; "$ENTER" git -C "$checkout" init -q; gitIn remote add origin https://github.com/Amperstrand/specte-rs.git; }
gitIn fetch -q --depth 1 origin "$REF" || refuse "could not fetch $REF from origin"
gitIn checkout -q --detach FETCH_HEAD
[ -f "$checkout/tools/wasm-emulator/verify_live.py" ] || refuse "$REF has no tools/wasm-emulator/verify_live.py"
printf '     %s\n' "$(gitIn log -1 --format='%h %s' | cut -c1-120)"

if [ ! -e "$store/golden-$PROFILE.qcow2" ] || ! cmp -s "$DIR/$PROFILE.hook.sh" "$DIR/$PROFILE.hook.built"; then
  note "building the layer $PROFILE in a build VM (cold: a few minutes; once)"
  cp "$DIR/$PROFILE.hook.sh" "$DIR/$PROFILE.hook.built"
  inside "${jobvm[@]}" image build --profile "$DIR/$PROFILE.sh" 2>&1 | tee build.log | tail -40
  rc=${PIPESTATUS[0]}
  [ -e "$store/golden-$PROFILE.qcow2" ] && [ "$rc" -eq 0 ] || refuse "the image build did not give golden-$PROFILE.qcow2 (rc $rc; build.log)"
  printf '     cold: the image built in %ss\n' "$(( $(date +%s) - t0 ))"
else
  note "the layer $PROFILE is in the store (warm): golden-$PROFILE.qcow2, built $(stat -c %y "$store/golden-$PROFILE.qcow2" | cut -c1-19)"
fi
t_warm=$(date +%s)

note "one job VM of that image: playwright and its WebKit as the VM user, then the WebKit leg of verify_live.py against $URL"
# what the VM runs: inside the checkout, so that it travels with it (untracked files travel; .git does not)
cat > "$checkout/in-vm.sh" <<'INNER'
#!/bin/sh
# What the VM runs, as its user, in the VM's work directory — the checkout's files, without .git.
set -u
URL=$1; PLAYWRIGHT_VERSION=$2
t0=$(date +%s)
echo "webkit_on_hp: in the VM: $(uname -srm), $(. /etc/os-release && echo "$PRETTY_NAME"), $(nproc) CPUs, $(free -m | awk '/^Mem:/ {print $2}') MiB"
echo "== playwright $PLAYWRIGHT_VERSION: the Python package into the user's site ($(date -u +%FT%TZ))"
python3 -m pip install --user --break-system-packages --no-cache-dir "playwright==$PLAYWRIGHT_VERSION" || { echo "FAIL webkit: the Python package of playwright did not install" >&2; exit 1; }
python3 -m playwright --version
sed 's/^/     the image: /' /etc/ci-jobvm/playwright-webkit-deps 2>/dev/null
echo "== playwright install webkit ($(date -u +%FT%TZ))"
python3 -m playwright install webkit || { echo "FAIL webkit: playwright install webkit did not succeed" >&2; exit 1; }
du -sh "$HOME/.cache/ms-playwright" 2>/dev/null | sed 's/^/     /'
echo "== the WebKit leg: verify_live.py --engine=webkit ($(date -u +%FT%TZ))"
python3 tools/wasm-emulator/verify_live.py "$URL" --engine=webkit
rc=$?
echo "webkit_on_hp: the leg took $(( $(date +%s) - t0 )) s in the VM (the download of WebKit included)"
exit $rc
INNER
# --layer-tmpfs: the VM's layer in memory, bounded by --ram-limit-gb, never on a disk (the tool takes
# the limit for a shell only then)
inside "${jobvm[@]}" shell --profile "$DIR/$PROFILE.sh" --dir "$checkout" --smp "$SMP" --mem "$MEM" \
    --layer-tmpfs --ram-limit-gb "$RAM_LIMIT_GB" --max-lifetime "$MAX_LIFETIME" \
    -- sh in-vm.sh "$URL" "$PLAYWRIGHT_VERSION" 2>&1 | tee vm.log
rc=${PIPESTATUS[0]}
note "the VM ended: the leg's status is $rc (warm part: $(( $(date +%s) - t_warm )) s)"
echo "$rc" > run.status.tmp && mv run.status.tmp run.status
OUTER
chmod +x "$WORK/run.sh"

# ---- on the HP: the directory of this script's own, the files, the manifest
ssh "$HP" "set -e; mkdir -p '$DIR'; test -w '$DIR'" || die "cannot make $DIR on $HP"
ssh "$HP" "cat > '$DIR/INDEX.md'" <<EOF
# $DIR — the WebKit leg of specte-rs's live page in a job VM on the HP (#627)

- what: $PROFILE.sh (the layer's profile: pip and WebKit's system libraries of Debian 13), $PROFILE.hook.sh (its
  one build step, a note in the image), allow.added.list (what the run's egress allowlist adds to the
  tree's default), run.sh (what runs here), specte-rs/in-vm.sh (what the VM runs); store/ (a copy of the
  factory's core image and the layer golden-$PROFILE.qcow2 with its manifest and package list);
  specte-rs/ (a shallow checkout of Amperstrand/specte-rs at the ref asked); run.log, vm.log,
  build.log, run.status of the last run.
- why: the owner's decision of 2026-12-30 on specte-rs #627 — playwright's WebKit needs system
  libraries a workstation cannot install without a root action; here they are an image's.
- made: $(date -u +%FT%TZ) by tools/wasm-emulator/webkit_on_hp.sh (session ops #653).
- remove (with no VM of this script running: pgrep -af qemu-system shows none with this store):
  rm -rf --one-file-system $DIR
  Everything under it is regenerable: the core image is a copy (the factory's store is not touched).
- nothing here is a credential; the VM imports nothing and has no token.
EOF
scp -q "$WORK/run.sh" "$WORK/$PROFILE.sh" "$WORK/$PROFILE.hook.sh" "$WORK/allow.added.list" "$HP:$DIR/"
ssh "$HP" "chmod +x '$DIR/run.sh'; test -e '$DIR/$PROFILE.hook.built' || cp '$DIR/$PROFILE.hook.sh' '$DIR/$PROFILE.hook.built'; ls -la '$DIR' | sed 's/^/     /'"

# ---- a run in tmux on the HP, then its console here
SESSION=specte-webkit
pid=$(ssh "$HP" "cat '$DIR/run.pid' 2>/dev/null" || true)
alive=0
if [[ -n ${pid:-} ]] && ssh "$HP" "kill -0 '$pid' 2>/dev/null"; then alive=1; fi
if [[ $FOLLOW -eq 1 || $alive -eq 1 ]]; then
  [[ $alive -eq 1 ]] || die "--follow: no run is in progress on $HP (last status: $(ssh "$HP" "cat '$DIR/run.status' 2>/dev/null" || echo none))"
  echo "== a run is in progress on $HP (pid $pid): following $DIR/run.log"
else
  ssh "$HP" "tmux kill-session -t '$SESSION' 2>/dev/null || true; rm -f '$DIR/run.status' '$DIR/run.pid'; tmux new-session -d -s '$SESSION' \"bash '$DIR/run.sh' '$DIR' '$PROFILE' '$KLH' '$ENTER' '$REF' '$URL' '$SMP' '$MEM' '$RAM_LIMIT_GB' '$MAX_LIFETIME' '$PLAYWRIGHT_VERSION' > '$DIR/run.log' 2>&1; sleep 2\""
  # the pid of run.sh in that session, for --follow
  runpid=$(ssh "$HP" "pgrep -f '^bash $DIR/run.sh ' | head -n 1" || true)
  [[ -n ${runpid:-} ]] && ssh "$HP" "printf '%s\n' '$runpid' > '$DIR/run.pid'"
  echo "== started on $HP in tmux '$SESSION': $DIR/run.log (follow with: $0 --follow)"
fi
runpid=$(ssh "$HP" "cat '$DIR/run.pid' 2>/dev/null" || true)
# the console as it comes: until run.sh ends, then the whole of it
ssh "$HP" "tail --pid=${runpid:-0} -n +1 -f '$DIR/run.log' 2>/dev/null || cat '$DIR/run.log'"
status=$(ssh "$HP" "cat '$DIR/run.status' 2>/dev/null" || echo 2)
echo "== webkit_on_hp.sh: the leg's status on $HP is $status ($DIR/run.log)"
exit "${status:-2}"
