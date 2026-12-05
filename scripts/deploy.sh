#!/usr/bin/env bash
# Deploys Sift end to end with the funded key in .env.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
BASE=${BASE_SEPOLIA_RPC:-https://sepolia.base.org}
LASNA=${LASNA_RPC:-https://lasna-rpc.rnk.dev/}
ME=$(cast wallet address --private-key "$PRIVATE_KEY")
bal=$(cast balance "$ME" --rpc-url "$LASNA" --ether)
if (( $(echo "$bal < 2.5" | bc -l) )); then
  cast send 0x2afaFD298b23b62760711756088F75B7409f5967 "request(address)" "$ME" --value 0.03ether --rpc-url "$BASE" --private-key "$PRIVATE_KEY" >/dev/null
  for _ in $(seq 1 60); do bal=$(cast balance "$ME" --rpc-url "$LASNA" --ether); (( $(echo "$bal >= 2.5" | bc -l) )) && break; sleep 5; done
fi
RX_ADDR=$(cast compute-address "$ME" --nonce "$(cast nonce "$ME" --rpc-url "$LASNA")" | awk '{print $NF}')
export RX_ADDR
mkdir -p deployments
forge script script/DeployBase.s.sol --rpc-url "$BASE" --broadcast --slow -q
forge script script/DeployReactive.s.sol --rpc-url "$LASNA" --broadcast --slow -q
code=$(cast code "$RX_ADDR" --rpc-url "$LASNA")
[ "${#code}" -gt 10 ] || { echo "reactive not at $RX_ADDR"; exit 1; }
cp deployments/base-sepolia.json deployments/all.json
echo "done: reactive $RX_ADDR, deployments/all.json"
