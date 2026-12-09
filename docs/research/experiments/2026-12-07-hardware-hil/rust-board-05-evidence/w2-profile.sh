#!/bin/bash
# The wallet firmware of one tree in as many profiles as the environment can name, without a
# file changed: one line per build with what links and what it weighs. The image and the ELF
# of each build are kept; the target directory (private to each build) is not.
# Usage: w2-profile.sh <tree> <tag> [variants...]   (tree = a checkout with rust/board;
#        tag names the files; variants: z, o2, sc (opt "s" with the five crypto crates at 3))
TREE=$1; TAG=$2; shift 2
O=/tmp/opencode/mission/w2-profile; mkdir -p $O
cd $TREE/rust/board || exit 97
OBJ=arm-none-eabi-objcopy
one() { name=$1; base=$2; shift 2; cfg=("$@")
  T=/root/.cargo-target-specte-mission-profile-$name-$TAG
  rm -rf $T
  CARGO_TARGET_DIR=$T CARGO_PROFILE_RELEASE_OPT_LEVEL=$base nice -n 5 cargo build -vv --release --target thumbv7em-none-eabihf -p specte-board $FEATURES "${cfg[@]}" > $O/$name-$TAG.log 2>&1; r=$?
  ELF=$T/thumbv7em-none-eabihf/release/specte-board
  if [ $r -eq 0 ]; then
    $OBJ -O binary $ELF $O/specte-board-wallet-$TAG-$name.bin
    cp $ELF $O/specte-board-wallet-$TAG-$name.elf
    said=$(arm-none-eabi-size -A $ELF | awk '$1 ~ /^\.(text|rodata|data|vector_table|bss)$/ {printf "%s=%s ", $1, $2}')
    echo "VARIANT $name rc=0 $(stat -c %s $O/specte-board-wallet-$TAG-$name.bin) bytes: $said optlevels: $(grep -o "OPT_LEVEL='[a-z0-9]*'" $O/$name-$TAG.log | sort | uniq -c | tr -s ' ' | tr '\n' ';') $(date -u +%H:%M:%SZ)"
  else
    echo "VARIANT $name rc=$r: $(grep -m3 -E 'overflowed|error' $O/$name-$TAG.log | tr -s ' ' | cut -c1-260) $(date -u +%H:%M:%SZ)"
  fi
  rm -rf $T
}
for v in "$@"; do case $v in
  s) FEATURES="--features wallet"; one s s;;
  z) FEATURES="--features wallet"; one z z;;
  o2) FEATURES="--features wallet"; one o2 2;;
  sc) FEATURES="--features wallet"; one sc s --config profile.release.package.secp256k1-sys.opt-level=3 --config profile.release.package.secp256k1.opt-level=3 --config profile.release.package.bitcoin_hashes.opt-level=3 --config profile.release.package.bip39.opt-level=3 --config profile.release.package.specte-crypto.opt-level=3;;
  d3) FEATURES=""; one d3 3;;
  ds) FEATURES=""; one ds s;;
  *) echo "VARIANT $v unknown";;
esac; done
echo "W2_PROFILE_DONE $TAG $(date -u +%H:%M:%SZ)"
