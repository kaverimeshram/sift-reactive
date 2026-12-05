# Sift

**Live demo: [sift-reactive.vercel.app](https://sift-reactive.vercel.app)**, a lab readout of the model and both contracts, read live from Base Sepolia and Reactive Lasna.

Sift runs a neural network inside a Reactive contract. It scores every Morpho Blue market on every event, and its vault moves lenders out of the markets the model calls traps, within seconds.

Track: Reactive Meets AI.

## The problem

Allocators on lending protocols follow utilization: money goes where demand is highest. When a collateral token breaks, utilization spikes and the oracle keeps quoting the old price, so the failing market looks like the best place to lend. Three documented incidents:

1. **Resolv, 22 March 2026.** An attacker minted tens of millions of unbacked USR. Chaos Labs (2026-03-23): "Several risk curators, including Gauntlet, routed over $6M in capital INTO the affected markets, effectively supplying liquidity to already-defaulted positions." The allocators saw utilization surge and sent fresh USDC to be borrowed against impaired collateral. Source: [DeFi's Contagion Loop, Chaos Labs](https://chaoslabs.xyz/posts/defi-s-contagion-loop-when-risk-curators-become-the-risk).
2. **Stream Finance sdeUSD market and the three Resolv markets.** Bitquery (2026-09-23): the sdeUSD market's price feed "kept calling the collateral $1.07 while it traded for pennies, then stopped working, so the loan can never be liquidated." Over three days, 79 wallets borrowed $8.5M of USDC against Resolv tokens whose feeds never moved. Source: [Morpho Zombie Markets, Bitquery](https://bitquery.io/investigations/morpho-zombie-markets).
3. **GUARD/USDC and REMIT/USDC on Base, stuck since 2026-11-05.** Morphowatch's bad-debt tracker (snapshot 2026-11-30 09:01 UTC) lists 58 stuck markets out of 275 and $7.70M written off, with $25.26M and $25.25M lent into the two Base markets. Source: [morphowatch.com/bad-debt](https://morphowatch.com/bad-debt).

A rule that watches utilization alone follows the money into the trap. Sift reads utilization, how fast it moved, and the gap between the market oracle and the collateral's real swap price, and learns that high utilization plus a mispriced oracle is a trap while high utilization with an honest oracle is demand.

## How it works

```mermaid
flowchart LR
  subgraph Base["Base Sepolia: origin events and callback target"]
    M["Morpho Blue<br/>Supply, Withdraw, Borrow, Repay, AccrueInterest"]
    U["Uniswap v3 pools<br/>Swap"]
    O["Push oracles<br/>PriceSet"]
    V["SiftVault<br/>rebalance()"]
  end
  subgraph Lasna["Reactive Lasna"]
    R["SiftReactive.react()<br/>features, 4-8-1 MLP, decision"]
  end
  M -->|event| R
  U -->|event| R
  O -->|event| R
  R -->|"callback: rebalance(from, to, bps, risk, risk, originBlock)"| V
  V -->|"withdraw, supply"| M
```

1. Origin events on Base Sepolia (Morpho market events, Uniswap v3 swaps of each collateral, oracle price pushes) are subscribed to by the reactive contract on Lasna. Twenty subscriptions cover three markets.
2. Each event triggers `SiftReactive.react()`. The contract updates that market's live state, recomputes all four features for every market, and runs the neural network on each.
3. If a market the vault lends to scores past the exit line, the contract calls `requestCallbackV_1_0` with a `rebalance` payload addressed to `SiftVault` on Base Sepolia.
4. The Reactive Network delivers the callback. `SiftVault.rebalance()` accepts calls only from the Reactive callback proxy and only on behalf of the Sift reactive contract, withdraws from the trap market and supplies the safest market.

## What the reactive contract computes

For each of three Morpho markets the contract maintains, from events alone:

| Feature | Source event | Meaning |
|---|---|---|
| `util_bps` | Supply, Withdraw, Borrow, Repay, AccrueInterest | borrow / supply in basis points |
| `util_delta_bps` | same, against a 24 hour snapshot | how fast utilization moved |
| `oracle_premium_bps` | Uniswap v3 `Swap` and oracle `PriceSet` | (oracle price minus real swap price) / real price, clamped to [-5000, 50000] |
| `lltv_bps` | market config | the market's liquidation LTV |

The model is a 4-8-1 ReLU network in pure integer math (`src/SiftModel.sol`): `hidden_j = relu((W1_j . x + b1_j) / 1e4)`, `out = W2 . hidden + b2`, every weight an integer scaled by 1e4. The first three weights of every hidden unit are non-negative, so a market's risk never falls as utilization, utilization change or oracle premium rises.

The decision rule (`SiftReactive._decide`):

- Every market is scored on every event, and a `Scored` event is emitted per market with the features and the risk.
- A market whose risk is at or above `dangerThreshold` (-250,000,000) is emptied: 100% of the vault's position moves to the lowest-risk market.
- A market scoring at least `driftGap` (100,000,000) above the safest market for two consecutive events sheds 30% of the position to the safest market.
- A 3 block cooldown per market, and callbacks carry 1,200,000 gas.

On the full 4,241 market-day history, the -250,000,000 exit line flags 1,545 of 1,590 trap days (97.2% recall) at 77.6% precision (computed with `model/infer_int.py` logic over `model/data.csv`).

## The model

Trained on real Morpho Blue history: 4,241 market-days from 408 markets on Ethereum and Base, labelled by the markets that actually got stuck (54 stuck markets, 354 that never did). Features and labels are in `model/data.csv`; the metrics below are in `model/metrics.json`. The train/test split holds out whole collateral-asset groups, so no collateral seen in training appears in test.

| Held-out test | Sift (integer weights) | Utilization alone | Oracle premium alone |
|---|---|---|---|
| AUC, trap days vs healthy days | **0.9865** | 0.9636 | 0.6822 |
| AUC, the 7 days before a market got stuck vs healthy days | **0.9574** | 0.8722 | |

Five-fold group cross-validation AUC averages 0.9689. The integer model and the float model agree to the fourth decimal (0.9865 vs 0.9865).

## Live deployment

Chain labels matter: the first contract a fresh deployer creates lands on the same address on Base Sepolia and Lasna when the nonce matches. Here `0x7daa96A9...171f` is the Sift Test USD token on Base Sepolia and the Sift reactive contract on Lasna.

### Reactive Lasna (chain id 5318007)

| Contract | Address |
|---|---|
| SiftReactive (neural network, 20 subscriptions) | [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://lasna.reactscan.net/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f) |

### Base Sepolia (chain id 84532)

| Contract | Address |
|---|---|
| SiftVault (callback target) | [`0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA`](https://sepolia.basescan.org/address/0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA) |
| Sift Test USD, tUSD (loan token) | [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://sepolia.basescan.org/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f) |
| Morpho Blue | [`0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`](https://sepolia.basescan.org/address/0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb) |
| Market 0 collateral, tWETH | [`0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d`](https://sepolia.basescan.org/address/0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d) |
| Market 1 collateral, tSTETH | [`0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4`](https://sepolia.basescan.org/address/0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4) |
| Market 2 collateral, tUSR | [`0x3787b10BCF501e2De4159C36181d09eE55795765`](https://sepolia.basescan.org/address/0x3787b10BCF501e2De4159C36181d09eE55795765) |
| Market 0 oracle (pushes `PriceSet`) | [`0x7a60Db056722Aef3b2960E92948e31df6d282F1D`](https://sepolia.basescan.org/address/0x7a60Db056722Aef3b2960E92948e31df6d282F1D) |
| Market 1 oracle (pushes `PriceSet`) | [`0x36f7FA6dE6534061637bC28996e5F13056383e68`](https://sepolia.basescan.org/address/0x36f7FA6dE6534061637bC28996e5F13056383e68) |
| Market 2 oracle (hardcoded at $1, the zombie pattern) | [`0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6`](https://sepolia.basescan.org/address/0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6) |
| Market 0 Uniswap v3 pool | [`0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39`](https://sepolia.basescan.org/address/0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39) |
| Market 1 Uniswap v3 pool | [`0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de`](https://sepolia.basescan.org/address/0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de) |
| Market 2 Uniswap v3 pool | [`0x4b250082E907e987B09D9cf6246f0B97d1C7755c`](https://sepolia.basescan.org/address/0x4b250082E907e987B09D9cf6246f0B97d1C7755c) |
| Reactive callback proxy | [`0x476F44b11F5C942c58f4c8E3d0300E5710743585`](https://sepolia.basescan.org/address/0x476F44b11F5C942c58f4c8E3d0300E5710743585) |

Morpho market ids: `0x8cad3fad5f42fc692957f8a1529343303317f130df59d2c94d07fdffd6eef2c3`, `0xf81a85835de28c8b523d1020af327c2638caa5c8a623004b6f5db1cdf073ee54`, `0x6b432e1cf4128423996b6c4389d5f9d60797696de29d4601dba2aa5c6c434d88`. Machine-readable copy: `deployments/all.json`.

## The full loop, live

Market 2's collateral (tUSR) breaks on Uniswap while its oracle still says $1; a borrower drains the market; the model inside the Lasna reactive contract scores the trap; the vault leaves. Every hash below is in `evidence/demo.md`.

| Step | Chain | Transaction | Block |
|---|---|---|---|
| Vault deposit, 30,000 tUSD split across 3 markets | Base Sepolia | [`0x6be83381...de74cf`](https://sepolia.basescan.org/tx/0x6be83381dcb2f9eea0793933f9cfd516ff49cfa42dfdbcd24f8b5a4e57de74cf) | |
| Ordinary borrow, market 0, 40,000 tUSD | Base Sepolia | [`0x33eead7d...7ae398`](https://sepolia.basescan.org/tx/0x33eead7d240593b819fb42e059fb573d872eb1fc70a8101c34ef09707a7ae398) | |
| Ordinary borrow, market 1, 40,000 tUSD | Base Sepolia | [`0x40131824...87ada0`](https://sepolia.basescan.org/tx/0x40131824b7487b109cf4d501688c185659542ec33391e65de1e41ac31b87ada0) | |
| Ordinary borrow, market 2, 40,000 tUSD | Base Sepolia | [`0xc6385fb4...daa212`](https://sepolia.basescan.org/tx/0xc6385fb4c76f28e3d16be0274926a5fc3b58df45b1965380d7f7206b65daa212) | |
| tUSR dumped on Uniswap v3 | Base Sepolia | [`0x6f17fb47...60be72`](https://sepolia.basescan.org/tx/0x6f17fb47f73340bcbfb8f5be263cb4dc10ff2f77118440e19ef32771cb60be72) | 67,824,398 |
| **Origin event:** drain borrow of 60,100 tUSD on market 2 | Base Sepolia | [`0x9faad86d...e33a57`](https://sepolia.basescan.org/tx/0x9faad86d5fe0bbb68766fd23934309ad8298d30ce28cf0a8ec63535ce6e33a57) | 67,824,448 |
| **Reactive transaction:** `react()` scores all three markets and requests the callback | Lasna | [`0xadd899c2...c18231`](https://lasna.reactscan.net/tx/0xadd899c292a5e648be1af5a4068f7f986f2ae272c25185ec1b49894ab4c18231) | 10,024,847 |
| **Callback:** `SiftVault.rebalance()` moves 9,900 tUSD from market 2 to market 0 | Base Sepolia | [`0xf3dccb85...fa6f64`](https://sepolia.basescan.org/tx/0xf3dccb856778076cc217bde33c8fda4112a05129bc62bb2eeacc287766fa6f64) | 67,824,455 |

The Lasna transaction page lists the callback as `#7 -> Base Sepolia (84532) CONFIRMED` with the destination transaction above.

**Latency.** Drain on Base block 67,824,448 (timestamp 1796486758, 2026-12-05 16:05:58 UTC). Reactive transaction on Lasna block 10,024,847, same timestamp 1796486758. Callback on Base block 67,824,455, timestamp 1796486759. Origin event to callback landed in **7 blocks and 1 second**.

**What the Lasna transaction computed** (decoded from its three `Scored` events and its `MoveRequested` event):

| Market | util_bps | util_delta_bps | oracle_premium_bps | Risk (1e8 scale) | Outcome |
|---|---|---|---|---|---|
| 0 | 3,636 | 3,636 | 0 | -355,770,235 | stays |
| 1 | 3,636 | 3,636 | 0 | -355,770,235 | stays |
| 2 | 9,100 | 9,100 | 50,000 (clamped) | -169,796,684 | at or above the -250,000,000 exit line: 100% requested out, to market 0 |

**Vault position per market** (read with `SiftVault.supplied(i)`, values in tUSD): before the drain 10,000.00 / 10,000.00 / 10,000.00; after the callback 19,900.00 / 10,000.00 / 100.00. The vault took every dollar of cash market 2 still held (110,000 supplied minus 100,100 borrowed = 9,900).

## Tests

`forge test` runs five fork tests in `test/Sift.t.sol` against real Morpho Blue and real Uniswap v3 on Base Sepolia (fork of `https://sepolia.base.org`). The tests deploy markets, pools, oracles, the vault and the reactive contract, and deliver the recorded origin logs to `react()` the way the Reactive Network does, then execute the resulting callbacks from the callback proxy address.

| Test | What it proves |
|---|---|
| `test_onchainInferenceMatchesTrainingCode` | The Solidity model returns exactly the Python reference output on the five vectors in `model/vectors.json`. |
| `test_calmMarketsDoNotMove` | Three markets at ordinary utilization, a day of trading: no callback is requested. |
| `test_trapMarketIsEmptiedIntoSafestMarket` | Resolv replay. Collateral dumps while the oracle says $1, an oracle gap alone with idle cash moves nothing, then borrowers drain the market and the vault's position falls below a tenth of its start while the safe markets hold over 29,000 tUSD. |
| `test_honestHighUtilizationIsNotATrap` | Chaos Labs' point inverted: a market driven to 91% utilization with collateral price and oracle in agreement keeps its money. |
| `test_onlyOurReactiveCanMoveMoney` | `rebalance` reverts for any caller other than the callback proxy acting for the Sift reactive contract. |

Reference check of the integer math outside Solidity: `python3 model/infer_int.py` asserts the five vectors against the weights and prints `ok 5 vectors match`.

## Run it yourself

```bash
git clone https://github.com/kaverimeshram/sift-reactive && cd sift-reactive   # dependencies are vendored in lib/
forge test                          # five fork tests
python3 model/infer_int.py          # Python reference inference vs vectors.json
```

Deploy and rerun the live scenario with a funded key (Base Sepolia ETH and Lasna lREACT; see `.env.example`):

```bash
cp .env.example .env                # set PRIVATE_KEY, keep .env out of git
bash scripts/deploy.sh              # tops up lREACT from the Reactive faucet, deploys Base side, then the Lasna reactive contract at the precomputed address, writes deployments/all.json
bash scripts/demo.sh                # deposits, borrows, breaks market 2's collateral, drains it, waits for the vault callback, writes evidence/demo.md
```

`scripts/demo.sh` polls the vault for a `Rebalanced` event with a nonzero amount and fails if none arrives within 60 seconds, so a run that prints its evidence file has completed the whole loop.

Retrain the model (`numpy` only): `python3 model/fetch.py` pulls Morpho API history, oracle prices and DefiLlama prices into `model/data.csv`; `python3 model/train.py` writes `model/weights.json`, `model/vectors.json` and `model/metrics.json`.

## Layout

| Path | Contents |
|---|---|
| `src/SiftReactive.sol` | Reactive contract: subscriptions, feature state, scoring, callbacks |
| `src/SiftModel.sol` | Integer 4-8-1 MLP |
| `src/SiftVault.sol` | Pooled lender over three Morpho markets, callback-gated `rebalance` |
| `src/PushOracle.sol`, `src/FixedPriceOracle.sol`, `src/TestToken.sol` | Morpho market oracles and the test tokens |
| `script/` | Forge deploy scripts for Base Sepolia and Lasna |
| `scripts/` | `deploy.sh` and `demo.sh` |
| `model/` | Data fetcher, trainer, weights, metrics, reference inference |
| `demo/` | Narration script, video build, `demo.mp4` |
