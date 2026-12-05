# Sift model: training brief

Goal: a tiny MLP that scores a Morpho Blue market's risk of becoming a trap (stuck / bad debt / drained) from features a reactive contract can compute on-chain from events. It will run inside a Solidity contract with integer math.

## Features (exactly these, all integers)
1. util_bps: borrow / supply * 10000
2. util_delta_bps: change in util_bps over the previous 24h (signed)
3. oracle_premium_bps: (oracle price - market price of collateral) / market price * 10000, signed, clamped to [-5000, 50000]. Oracle price = what the Morpho market oracle says; market price = external USD price of the collateral asset divided by the loan asset's USD price.
4. lltv_bps: market LLTV * 10000

## Labels
Positive (1): market-days in the 7 days before a market became stuck or realized bad debt, plus days while stuck. Negative (0): market-days of markets that never got stuck.
Sources: Morpho API GraphQL https://blue-api.morpho.org/graphql (introspect the schema first; markets have state and historical state; find oracle price and collateral/loan USD prices). Stuck markets and stuck-since dates: https://morphowatch.com/bad-debt (snapshot 2026-11-30 lists 58 stuck markets, e.g. BONDUSD/USR Ethereum since 2025-04-24, GUARD/USDC and REMIT/USDC on Base since 2026-11-05). Resolv USR markets (wstUSR, RLP, USR collateral) broke on 2026-03-22.
Use real data only. If a feature is unavailable historically for some markets, drop those rows and report how many. Never synthesize rows.

## Deliverables in this folder
- fetch.py: pulls the data, writes data.csv with columns market_key,chain_id,ts,util_bps,util_delta_bps,oracle_premium_bps,lltv_bps,label and source notes.
- train.py: numpy only (no sklearn needed). 4-8-1 MLP, ReLU hidden, sigmoid-free integer output score. Split train/test BY MARKET, not by row. Report test AUC, precision/recall at the chosen threshold, and the number of markets and rows per class.
- weights.json: integer weights for Solidity: inputs scaled as given (bps), hidden = relu((W1 x + b1) / 10000), out = W2 h + b2, every weight an int scaled by 10000. Include the decision threshold on out.
- infer_int.py: reference integer inference identical to the Solidity math, plus 5 test vectors (features -> out) saved in vectors.json.
- REPORT.md: data counts, metrics, and 3 example markets with their scores before they got stuck.
Write the python with /opt/homebrew/bin/python3 -I. Do not read or print any secrets.
