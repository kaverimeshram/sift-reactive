**Live demo:** [sift-reactive.vercel.app](https://sift-reactive.vercel.app) | **GitHub:** [kaverimeshram/sift-reactive](https://github.com/kaverimeshram/sift-reactive) | **Demo video:** [2 min 26 s walkthrough](https://github.com/kaverimeshram/sift-reactive/blob/master/demo/demo.mp4)

Track: **Reactive Meets AI**

![Sift live readout: three Morpho markets scored by the on-chain model, the origin event to react() to callback loop, 7 blocks and 1 s](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/01-hero.png)

## The problem

Lending money follows demand. A collateral token breaks, borrowers rush to pull out every dollar they can before the price catches up, and utilization jumps to the ceiling. The market now looks like the best place to lend: borrowers are lining up and utilization is the highest anywhere. The oracle still quotes the old price, so nothing in the on-chain data says otherwise.

The people who lose are the depositors behind allocators that chase utilization. Three documented cases:

1. **Resolv, 22 March 2026.** An attacker minted tens of millions of unbacked USR. Chaos Labs (2026-03-23): "Several risk curators, including Gauntlet, routed over $6M in capital INTO the affected markets, effectively supplying liquidity to already-defaulted positions." Fresh USDC went in to be borrowed against impaired collateral. Source: [DeFi's Contagion Loop, Chaos Labs](https://chaoslabs.xyz/posts/defi-s-contagion-loop-when-risk-curators-become-the-risk).
2. **Stream Finance sdeUSD and three Resolv markets.** Bitquery (2026-09-23): the sdeUSD market's price feed "kept calling the collateral $1.07 while it traded for pennies, then stopped working, so the loan can never be liquidated." Over three days, 79 wallets borrowed $8.5M of USDC against Resolv tokens whose feeds never moved. Source: [Morpho Zombie Markets, Bitquery](https://bitquery.io/investigations/morpho-zombie-markets).
3. **GUARD/USDC and REMIT/USDC on Base, stuck since 2026-11-05.** Morphowatch's bad-debt tracker (snapshot 2026-11-30 09:01 UTC) lists 58 stuck markets out of 275 and $7.70M written off, with $25.26M and $25.25M lent into the two Base markets. Source: [morphowatch.com/bad-debt](https://morphowatch.com/bad-debt).

A rule that reads utilization alone follows the money into the trap, because in all three cases utilization was exactly what the failure inflated.

## The solution

Sift is a lending vault with a neural network for a risk manager. The vault spreads deposits across Morpho Blue markets. The network watches every market on every event and, when one starts to look like the cases above, the vault pulls its money out and puts it in the safest market. It takes seconds, and no human or server is in the loop.

The model reads four numbers per market: utilization, how fast utilization moved, the gap between the market's oracle and the collateral's real Uniswap price, and the liquidation limit. High utilization with an honest oracle is demand, and the vault stays. High utilization with an oracle that disagrees with the swap price is a trap, and the vault leaves.

It trained on real history: 4,241 market-days from 408 Morpho markets on Ethereum and Base, labelled by the 54 markets that got stuck. On held-out collateral it never saw, AUC is 0.9865 against 0.9636 for utilization alone.

![Live state: each market's four features, its model score against the exit line at -2.50, and the vault's position](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/02-live-state.png)

## How it works

1. **Origin event on Base Sepolia.** A Morpho Blue Supply, Withdraw, Borrow, Repay or AccrueInterest on one of the three markets, a Uniswap v3 Swap of a collateral token, or an oracle PriceSet.
2. **`react()` on Reactive Lasna.** `SiftReactive` updates that market's live state, rebuilds all four features for every market, runs the 4-8-1 integer network on each, and decides. A market at or above the exit line (-250,000,000 on the 1e8 scale) is emptied; a market that scores far above the safest one for two events in a row sheds 30%.
3. **Callback on Base Sepolia.** The contract requests a `rebalance` callback with 1,200,000 gas. `SiftVault.rebalance()` withdraws from the trap market and supplies the lowest-risk one.

![The recorded full loop: eight transactions from vault deposit to callback, each linked to its explorer, with the live vault position per market](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/04-recorded-loop.png)

## Why Reactive is the core, not an add-on

The model does not sit next to the system. It is the system. Every Morpho, oracle and Uniswap event that reaches the reactive contract runs the network, inside `react()`, on Lasna. There is no off-chain AI server to bribe, take down or tell to post a wrong verdict. Anyone can read the weights, replay the events and get the same score, with no API key anywhere in the path.

**What `react()` computes on-chain, per event:**

- Applies the event to that market's state: supply, borrow, the vault's own supply, the collateral's swap price, the oracle's price.
- Rolls the 24 hour snapshot, then derives `util_bps`, `util_delta_bps`, `oracle_premium_bps` (clamped to [-5000, 50000]) and `lltv_bps`.
- Runs `hidden_j = relu((W1_j . x + b1_j) / 1e4)` and `out = W2 . hidden + b2` in integer math for all three markets, and emits a `Scored` event for each.
- Picks the safest market, applies the exit line and the drift rule with a 3 block cooldown, and calls `requestCallbackV_1_0` toward the vault.

The first three weights of every hidden unit are non-negative, so a market's risk never falls as utilization, utilization change or oracle premium rises. The model cannot be talked into calling a worse market safer.

**What it subscribes to.** Twenty subscriptions cover three markets: five Morpho events per market, filtered by the market id in topic 1 (15), one Uniswap v3 `Swap` per collateral pool (3), and `PriceSet` on the two oracles that emit it (2). Everything else is a wildcard.

**Why an off-chain bot or cron is worse here.** A bot needs a server, and a server can go down during the exact hour a market breaks. It needs a key to sign the rebalance, and a key can be stolen or bribed. It polls, so it sees the market one interval late, and the interval is the window in which borrowers drain the cash. It is one process, one operator, one point of failure, and its verdict cannot be checked by anyone who can't read its code. With Reactive the subscription, the inference and the callback are all contract state: the network delivers the event, the contract decides, and the vault accepts the call only from the Reactive callback proxy acting for that one contract.

**Why Omni's roughly 1 s blocks change what is possible.** A trap closes in blocks. The drain in the live run is one borrow, and the exit has to land before the next borrower takes the rest. With instant finality the event is final the moment `react()` sees it, so the vault never acts on a transaction that could reorder away, and the whole loop completes in one second. In the recorded run the Lasna transaction carries the same timestamp as the drain (1796486758) and the callback lands one second later.

**On-chain inference matches the Python reference exactly.** A fork test runs the deployed Solidity model on five vectors from `model/vectors.json` and asserts equality with the training code's output. The live site recomputes the network from `weights.json` in the browser and compares it with `SiftReactive.infer()` on Lasna for each market: 3 of 3 match.

![The network read from weights.json, the held-out metrics, and the replica check against the deployed contract](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/03-network-metrics.png)

## Features

- A neural network scores every market on every origin event, inside the reactive contract.
- Four features per market built from events alone: utilization, utilization change over 24 hours, oracle price against the real swap price, LLTV.
- A monotonic 4-8-1 ReLU network with integer weights, trained on 4,241 real market-days; held-out AUC 0.9865, and 0.9574 on the seven days before a market got stuck.
- Exit rule: a market at or above the line loses 100% of the vault's position to the safest market. At that line the model flags 1,545 of 1,590 trap days (97.2% recall at 77.6% precision).
- Drift rule: a market scoring far above the safest one on two consecutive events sheds 30%.
- Callback-gated vault: `rebalance` accepts only the Reactive callback proxy acting for the Sift reactive contract.
- Pooled lending across three Morpho Blue markets with pro-rata deposit and withdraw.
- A live readout at sift-reactive.vercel.app that reads Base Sepolia and Lasna directly: the model weights, the live scores, the vault's positions, and the event feeds from `eth_getLogs`.

## Live proof

Market 2's collateral (tUSR) breaks on Uniswap while its oracle still says $1. A borrower drains 60,100 tUSD from the market. The model inside the Lasna contract scores the trap, and the vault leaves.

| Step | Chain | Transaction | Block | Time |
|---|---|---|---|---|
| Vault deposit, 30,000 tUSD split across 3 markets | Base Sepolia | [`0x6be83381...de74cf`](https://sepolia.basescan.org/tx/0x6be83381dcb2f9eea0793933f9cfd516ff49cfa42dfdbcd24f8b5a4e57de74cf) | setup | |
| tUSR dumped on Uniswap v3 | Base Sepolia | [`0x6f17fb47...60be72`](https://sepolia.basescan.org/tx/0x6f17fb47f73340bcbfb8f5be263cb4dc10ff2f77118440e19ef32771cb60be72) | 67,824,398 | setup |
| **Origin event:** drain borrow, market 2 | Base Sepolia | [`0x9faad86d...e33a57`](https://sepolia.basescan.org/tx/0x9faad86d5fe0bbb68766fd23934309ad8298d30ce28cf0a8ec63535ce6e33a57) | 67,824,448 | t = 0 (1796486758) |
| **Reactive transaction:** `react()` scores all three markets and requests the callback | Lasna | [`0xadd899c2...c18231`](https://lasna.reactscan.net/tx/0xadd899c292a5e648be1af5a4068f7f986f2ae272c25185ec1b49894ab4c18231) | 10,024,847 | same second (1796486758) |
| **Callback:** `SiftVault.rebalance()` moves 9,900 tUSD from market 2 to market 0 | Base Sepolia | [`0xf3dccb85...fa6f64`](https://sepolia.basescan.org/tx/0xf3dccb856778076cc217bde33c8fda4112a05129bc62bb2eeacc287766fa6f64) | 67,824,455 | +7 blocks, +1 s (1796486759) |

Origin event to callback: **7 blocks and 1 second.**

What the Lasna transaction computed, decoded from its three `Scored` events and its `MoveRequested` event:

| Market | util_bps | util_delta_bps | oracle_premium_bps | Risk (1e8 scale) | Outcome |
|---|---|---|---|---|---|
| 0 | 3,636 | 3,636 | 0 | -355,770,235 | stays |
| 1 | 3,636 | 3,636 | 0 | -355,770,235 | stays |
| 2 | 9,100 | 9,100 | 50,000 (clamped) | -169,796,684 | past the -250,000,000 exit line: 100% requested out, to market 0 |

The vault's position per market in tUSD, read with `SiftVault.supplied(i)`: 10,000.00 / 10,000.00 / 10,000.00 before the drain, 19,900.00 / 10,000.00 / 100.00 after the callback. The vault took every dollar of cash market 2 still held (110,000 supplied minus 100,100 borrowed = 9,900).

The Lasna transaction used 389,796 gas of 900,000 to score three markets and queue the callback, and its page lists the callback as `#7 -> Base Sepolia (84532) CONFIRMED` with the destination transaction above.

![Base Sepolia callback transaction: Deliver Callback through the Reactive proxy, 9,900 tUSD moved out of Morpho and back in, block 67,824,455](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/05-base-callback-tx.png)

![Reactscan Lasna transaction: react() at block 10,024,847, callback #7 to Base Sepolia CONFIRMED with the destination transaction](https://raw.githubusercontent.com/kaverimeshram/sift-reactive/master/docs/screens/06-lasna-reactive-tx.png)

## Tests

```bash
git clone https://github.com/kaverimeshram/sift-reactive && cd sift-reactive
forge test                  # five fork tests, real Morpho Blue and real Uniswap v3 on a Base Sepolia fork
python3 model/infer_int.py  # Python reference inference vs vectors.json, prints "ok 5 vectors match"
```

The tests deploy markets, pools, oracles, the vault and the reactive contract, deliver the recorded origin logs to `react()` the way the Reactive Network does, then execute the resulting callbacks from the callback proxy address.

| Test | What it proves |
|---|---|
| `test_onchainInferenceMatchesTrainingCode` | The Solidity model returns exactly the Python reference output on five vectors. |
| `test_calmMarketsDoNotMove` | Three markets at ordinary utilization over a day of trading request no callback. |
| `test_trapMarketIsEmptiedIntoSafestMarket` | The Resolv replay: collateral dumps while the oracle says $1, an oracle gap alone with idle cash moves nothing, then borrowers drain the market and the vault's position falls below a tenth of its start while the safe markets hold over 29,000 tUSD. |
| `test_honestHighUtilizationIsNotATrap` | A market driven to 91% utilization with collateral price and oracle in agreement keeps its money. |
| `test_onlyOurReactiveCanMoveMoney` | `rebalance` reverts for every caller except the callback proxy acting for the Sift reactive contract. |

## Deployed contracts

**Reactive Lasna (chain id 5318007)**

| Contract | Address |
|---|---|
| SiftReactive (neural network, 20 subscriptions) | [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://lasna.reactscan.net/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f) |

**Base Sepolia (chain id 84532)**

| Contract | Address |
|---|---|
| SiftVault (callback target) | [`0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA`](https://sepolia.basescan.org/address/0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA) |
| Sift Test USD, tUSD (loan token) | [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://sepolia.basescan.org/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f) |
| Morpho Blue | [`0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`](https://sepolia.basescan.org/address/0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb) |
| Reactive callback proxy | [`0x476F44b11F5C942c58f4c8E3d0300E5710743585`](https://sepolia.basescan.org/address/0x476F44b11F5C942c58f4c8E3d0300E5710743585) |
| Market 0 collateral, tWETH | [`0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d`](https://sepolia.basescan.org/address/0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d) |
| Market 1 collateral, tSTETH | [`0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4`](https://sepolia.basescan.org/address/0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4) |
| Market 2 collateral, tUSR | [`0x3787b10BCF501e2De4159C36181d09eE55795765`](https://sepolia.basescan.org/address/0x3787b10BCF501e2De4159C36181d09eE55795765) |
| Market 0 oracle (pushes `PriceSet`) | [`0x7a60Db056722Aef3b2960E92948e31df6d282F1D`](https://sepolia.basescan.org/address/0x7a60Db056722Aef3b2960E92948e31df6d282F1D) |
| Market 1 oracle (pushes `PriceSet`) | [`0x36f7FA6dE6534061637bC28996e5F13056383e68`](https://sepolia.basescan.org/address/0x36f7FA6dE6534061637bC28996e5F13056383e68) |
| Market 2 oracle (hardcoded at $1, the zombie pattern) | [`0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6`](https://sepolia.basescan.org/address/0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6) |
| Market 0 Uniswap v3 pool | [`0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39`](https://sepolia.basescan.org/address/0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39) |
| Market 1 Uniswap v3 pool | [`0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de`](https://sepolia.basescan.org/address/0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de) |
| Market 2 Uniswap v3 pool | [`0x4b250082E907e987B09D9cf6246f0B97d1C7755c`](https://sepolia.basescan.org/address/0x4b250082E907e987B09D9cf6246f0B97d1C7755c) |

The Lasna `SiftReactive` and the Base Sepolia tUSD token share one address: the deployer's first contract on each chain used the same nonce.

## What we learned building on Reactive Omni

1. **The callback proxy overwrites the first argument.** Reactive replaces the first parameter of every callback with the RVM address, so the payload carries `address(0)` there and the vault's `rebalance(address sender, ...)` reads the real origin from it. The vault therefore needs both `onlyServiceProvider` (the call came from the callback proxy) and `onlyCallbackSender(sender)` (it came on behalf of our reactive contract). Either check alone leaves a hole, and `test_onlyOurReactiveCanMoveMoney` fails if one is dropped.
2. **Precompute the reactive address from the Lasna nonce.** The vault on Base Sepolia must whitelist the reactive contract at construction, but the reactive contract deploys second. `scripts/deploy.sh` computes the address from the deployer's next Lasna nonce, hands it to the Base deploy, then deploys on Lasna and checks that code exists at exactly that address. The fork test does the same with `vm.computeCreateAddress`.
3. **Base Sepolia's blocks are too fast to count.** Seven Base blocks landed in one second in the live run, so a block count is not a clock. The 24 hour utilization window in `SiftReactive` rolls on `block.timestamp`, and the test advances it with `vm.warp`. The window also rolls before the event is applied, so a burst is measured against the window's start.
4. **Wildcard subscriptions keep the feed narrow.** Morpho Blue emits every market's events from one address, so each subscription filters on topic 1 (the market id) and wildcards the rest; the Uniswap subscription filters only on the `Swap` signature. That is how three markets fit in 20 subscriptions.
5. **A fixed oracle emits nothing, and that is the signal.** Market 2's oracle is hardcoded at $1, the same pattern as the real zombie markets, so there is no `PriceSet` to subscribe to. The contract keeps the configured price and reads the real price from Uniswap swaps; the gap between the two is the oracle premium feature.
6. **Base RPC caps `eth_getLogs` at 200 blocks.** The live site walks Base Sepolia in 190-block windows, six at a time, while Lasna's RPC takes 29,000-block ranges. The recorded run's receipts fill in rows older than the scanned window.

## Track

**Reactive Meets AI.** The model runs inside `react()`, every event is an inference, and the callback is the only path money takes.
