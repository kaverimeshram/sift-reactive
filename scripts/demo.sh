#!/usr/bin/env bash
# Live run on Base Sepolia: three Morpho markets, Sift's vault spread across them. Market 2's collateral
# breaks on Uniswap while its hardcoded oracle still says $1; borrowers drain it. The neural model inside
# the Lasna reactive contract scores the trap and the vault moves its money to the safest market.
# Every tx hash goes to evidence/demo.md.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
BASE=${BASE_SEPOLIA_RPC:-https://sepolia.base.org}
LASNA=${LASNA_RPC:-https://lasna-rpc.rnk.dev/}
D=deployments/all.json
USD=$(jq -r .tUSD $D); VAULT=$(jq -r .vault $D); RX=$(jq -r .reactive $D)
MORPHO=0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb; IRM=0x46415998764C29aB2a25CbeA6254146D50D22687
ROUTER=0x94cC0AaC535CCDB3C01d6787D6413C739ae12bc4
C=(); MP=()
for m in 0 1 2; do C[$m]=$(jq -r .collateral$m $D); MP[$m]="($USD,${C[$m]},$(jq -r .oracle$m $D),$IRM,860000000000000000)"; done
ME=$(cast wallet address --private-key "$PRIVATE_KEY")
key() { cast keccak "$(cast abi-encode 'f(uint256,string)' "$PRIVATE_KEY" "$1")"; }
tx() { cast send "$@" --rpc-url "$BASE" --json | jq -r .transactionHash; }
S=$(cast keccak "supply((address,address,address,address,uint256),uint256,uint256,address,bytes)" | cut -c1-10)
mkdir -p evidence; log=evidence/demo.md
echo "# Sift live run $(date -u +%FT%TZ)" > $log
E18=000000000000000000

# Other lenders and the Sift depositor (the deployer)
tx $USD "mint(address,uint256)" $ME 330000$E18 --private-key "$PRIVATE_KEY" >/dev/null
tx $USD "approve(address,uint256)" $MORPHO "$(cast max-uint)" --private-key "$PRIVATE_KEY" >/dev/null
tx $USD "approve(address,uint256)" $VAULT "$(cast max-uint)" --private-key "$PRIVATE_KEY" >/dev/null
for m in 0 1 2; do tx $MORPHO "supply((address,address,address,address,uint256),uint256,uint256,address,bytes)" "${MP[$m]}" 100000$E18 0 $ME 0x --private-key "$PRIVATE_KEY" >/dev/null; done
echo "- Sift vault deposit 30,000 tUSD, split across 3 markets: $(tx $VAULT 'deposit(uint256)' 30000$E18 --private-key "$PRIVATE_KEY")" >> $log

# Ordinary borrowing in every market (40% utilization)
BPK=$(key borrower); B=$(cast wallet address --private-key "$BPK")
tx $B --value 0.003ether --private-key "$PRIVATE_KEY" >/dev/null
for m in 0 1 2; do
  tx ${C[$m]} "mint(address,uint256)" $B 400000$E18 --private-key "$BPK" >/dev/null
  tx ${C[$m]} "approve(address,uint256)" $MORPHO "$(cast max-uint)" --private-key "$BPK" >/dev/null
  tx $MORPHO "supplyCollateral((address,address,address,address,uint256),uint256,address,bytes)" "${MP[$m]}" 120000$E18 $B 0x --private-key "$BPK" >/dev/null
  echo "- Market $m: ordinary borrow 40,000: $(tx $MORPHO 'borrow((address,address,address,address,uint256),uint256,uint256,address,address)' "${MP[$m]}" 40000$E18 0 $B $B --private-key "$BPK")" >> $log
done
sleep 10
echo "- Vault per market before: $(for m in 0 1 2; do cast call $VAULT 'supplied(uint256)(uint256)' $m --rpc-url $BASE | awk '{print $1}'; done | tr '\n' ' ')" >> $log

# Market 2's collateral breaks on Uniswap; the oracle is hardcoded at $1
tx ${C[2]} "approve(address,uint256)" $ROUTER "$(cast max-uint)" --private-key "$BPK" >/dev/null
echo "- Market 2 collateral dumped on Uniswap v3: $(tx $ROUTER 'exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))' "(${C[2]},$USD,3000,$B,200000$E18,0,0)" --private-key "$BPK")" >> $log
sleep 8
# Borrowers drain market 2 against collateral the oracle still prices at $1
r=$(cast send $MORPHO 'borrow((address,address,address,address,uint256),uint256,uint256,address,address)' "${MP[2]}" 60100$E18 0 $B $B --rpc-url $BASE --private-key "$BPK" --json)
b1=$(cast to-dec "$(echo "$r" | jq -r .blockNumber)"); t1=$(cast block $b1 --field timestamp --rpc-url $BASE)
echo "- Drain borrow on market 2 (block $b1): $(echo "$r" | jq -r .transactionHash)" >> $log
EV=$(cast keccak "Rebalanced(uint8,uint8,uint256,int256,int256,uint256)")
found=""
for _ in $(seq 1 120); do
  found=$(cast logs --address $VAULT $EV --from-block $b1 --rpc-url $BASE --json | jq -c '[.[] | select(.data[2:66] != "0000000000000000000000000000000000000000000000000000000000000000")][0] // empty')
  [ -n "$found" ] && break; sleep 0.5
done
[ -n "$found" ] || { echo "no rebalance within 60s"; cat $log; exit 1; }
b2=$(cast to-dec "$(echo "$found" | jq -r .blockNumber)"); t2=$(cast block $b2 --field timestamp --rpc-url $BASE)
lb=$(cast block-number --rpc-url $LASNA)
echo "- Lasna reactive (model scored the trap, requested the move): $(cast logs --address $RX "$(cast keccak 'MoveRequested(uint8,uint8,uint256,int256,int256,uint256)')" --from-block $((lb-300)) --rpc-url $LASNA --json | jq -r '.[-1].transactionHash')" >> $log
echo "- Vault moved out of market 2 (block $b2, $((b2-b1)) blocks / $((t2-t1))s after the drain): $(echo "$found" | jq -r .transactionHash)" >> $log
sleep 6
echo "- Vault per market after: $(for m in 0 1 2; do cast call $VAULT 'supplied(uint256)(uint256)' $m --rpc-url $BASE | awk '{print $1}'; done | tr '\n' ' ')" >> $log
cat $log
