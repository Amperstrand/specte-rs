#!/bin/bash
# e2e-assemble.sh: on ai-legion-small. The evidence of the experiment with Sparrow, gathered into
# a worktree of a branch of docs from origin/main. Nothing is written by hand except the note
# (brought separately): every file is a copy of what a tool wrote, and a manifest hashes them.
set -u
export PATH="$HOME/.local/bin:$PATH"
E="$HOME/specte-virt/e2e"
R="$HOME/specte-virt/specte-rs"
W="$HOME/specte-virt/worktrees/specte-rs-e2e-docs"
D="docs/research/experiments/2026-12-11-sparrow-end-to-end"
git -C "$R" fetch --quiet origin
[ -d "$W" ] || git -C "$R" worktree add -q -b docs/sparrow-end-to-end "$W" origin/main
cd "$W" || exit 1
mkdir -p "$D/sparrow" "$D/device" "$D/card" "$D/psbt" "$D/core" "$D/reproduce"
# --- Sparrow, as it showed it
for s in 02-import 04-import-end 07-after-open 11-unchecked 15-wallet-main 16-addresses 17-tx 19-send-filled 20-create 21-analyze 22-sign 31-loaded 33-after-broadcast 34-input-details 36-history; do
  [ -f "$E/shots/e2e-$s.png" ] && cp "$E/shots/e2e-$s.png" "$D/sparrow/"
done
# --- the device: what its panel showed and what it answered
cp "$E/run1/01-confirmation.png" "$D/device/journey-confirmation.png" 2>/dev/null
for n in sign1 sign2 sign3-cancel; do
  cp "$E/$n/01-review.png" "$D/device/$n-review.png"; cp "$E/$n/sign.json" "$D/device/$n-sign.json"
done
grep -v -E "^(<=|>) .*(\"cmd\":\"host\",\"request\":\"sign )" "$E/sign2/console.log" | head -c 20000 > "$D/device/sign2-console.log"
# --- the card: the files the device wrote, read with the DOS tools, never with the code under test
cd "$HOME/specte-virt/worktrees/specte-rs-storage" || exit 1
PY=.venv/bin/python
$PY rust/board/tools/sdcard.py list "$E/run1/card.img" > "$W/$D/card/listing.txt"
$PY rust/board/tools/sdcard.py fsck "$E/run1/card.img" >> "$W/$D/card/listing.txt" 2>&1; echo "fsck exit $?" >> "$W/$D/card/listing.txt"
cp "$E/run1/card/"* "$W/$D/card/"
sha256sum "$E/run1/card.img" | sed "s#$E/run1/##" > "$W/$D/card/image.sha256"
echo "the image itself (32 MiB) is not committed: $(( $(stat -c %s "$E/run1/card.img") / 1048576 )) MiB" >> "$W/$D/card/image.sha256"
# --- the PSBTs
cd "$W" || exit 1
cp "$E/sd/e2e.psbt.psbt" "$D/psbt/sparrow-round1.psbt"
cp "$E/sign1/signed.psbt" "$D/psbt/device-round1-signed.psbt"
cp "$E/sd/e2e2.psbt.psbt" "$D/psbt/sparrow-round2.psbt"
cp "$E/sign2/signed.psbt" "$D/psbt/device-round2-signed.psbt"
cp "$E/sign2/broadcast.hex" "$D/psbt/round2-as-broadcast-by-sparrow.hex"
cp "$E/sign2/finalized-by-core.hex" "$D/psbt/round2-as-finalized-by-core.hex"
# --- Core reads its chain: a script of reading alone
C=(bitcoin-cli -regtest -datadir="$E/core" -rpcport=18453 -rpcuser=e2e -rpcpassword=e2e)
{
  echo "# read on $(date -u +%FT%TZ) by $(basename "$0") from the node of the experiment"
  echo "chain: $("${C[@]}" getblockchaininfo | grep '"blocks"' | tr -d ' \n')"
  for pair in "1 adf394d6eb6527469dc6ec6b0f339ef6b691af5c2d55070948985fc30601fddf $E/sign1/signed.psbt" "2 a0d861d368cf4770f7f8390fea1593178a077528eac700e01cd54d75779c3420 $E/sign2/signed.psbt"; do
    read -r round tx file <<< "$pair"
    echo "=== round $round: the transaction $tx"
    HEX=$("${C[@]}" getrawtransaction "$tx")
    SIGNED=$("${C[@]}" finalizepsbt "$(tr -d '\r\n ' < "$file")" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("hex", ""))')
    echo "bytes as the chain holds them: $(( ${#HEX} / 2 )); bytes Core builds from the PSBT the device signed: $(( ${#SIGNED} / 2 ))"
    [ "$HEX" = "$SIGNED" ] && echo "THE SAME BYTES" || echo "DIFFERENT BYTES"
    echo "$HEX" | python3 -c '
import json, subprocess, sys
t = json.loads(subprocess.check_output(["bitcoin-cli", "-regtest", "-datadir=/home/ubuntu/specte-virt/e2e/core", "-rpcport=18453", "-rpcuser=e2e", "-rpcpassword=e2e", "decoderawtransaction", sys.stdin.read().strip()]))
print(" txid", t["txid"], "size", t["size"], "vsize", t["vsize"])
for o in t["vout"]:
    print("  ", o["value"], "->", (o.get("scriptPubKey") or {}).get("address"), (o.get("scriptPubKey") or {}).get("type"))
for i in t["vin"]:
    print("   input", i["txid"], i["vout"], "witness items (bytes):", [len(bytes.fromhex(x)) for x in (i.get("txinwitness") or [])])
'
    "${C[@]}" getrawtransaction "$tx" 1 | python3 -c 'import json,sys; t=json.load(sys.stdin); print(" confirmations:", t.get("confirmations"), "block:", t.get("blockhash"))'
  done
  echo "=== the three addresses of the wallet, as Core derives them from the descriptor of the file on the card"
  "${C[@]}" deriveaddresses 'wpkh([73c5da0a/84h/1h/0h]tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M/0/*)#evh9fu0w' '[0,2]'
  echo "=== what came in and went out"
  echo "the first address received: $("${C[@]}" -rpcwallet=cormorant getreceivedbyaddress bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk)"
  echo "the address Sparrow paid received, in all: $("${C[@]}" -rpcwallet=miner getreceivedbyaddress bcrt1q3e9tn8y93lg3dewekcugmfy9mtnmcuda02f0kq)"
} > "$D/core/judge.txt" 2>&1
cat "$D/core/judge.txt" | cut -c1-200
# --- the settings Sparrow was given, and the way it was started
sed 's/"coreAuth": ".*"/"coreAuth": "<a throwaway pair of regtest, not kept>"/' "$E/sparrow-home/regtest/config" > "$D/core/sparrow-config.json"
# --- how to do it again
for f in e2e-sparrow-start.sh e2e-fund.sh e2e-sign.py e2e-core-judge.sh e2e-core-judge2.sh x.sh; do cp "$E/$f" "$D/reproduce/" 2>/dev/null || cp "$HOME/specte-virt/lanes/$f" "$D/reproduce/" 2>/dev/null; done
cd "$W" && find "$D" -type f ! -name manifest.json -print0 | sort -z | xargs -0 sha256sum > "$D/manifest.sha256"
echo "files: $(find "$D" -type f | wc -l), bytes: $(du -sk "$D" | cut -f1) KiB"
git status --short | head -5
