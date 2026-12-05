# Sift: DoraHacks submission text

## Project name

Sift

## One-line vision

A neural network inside a Reactive contract scores every Morpho market on every event and moves lenders out of traps in seconds, trained on real market history.

## Track

Reactive Meets AI

## Full description

Lenders on Morpho Blue lose money the same way every time. A collateral token breaks, borrowers rush to take every dollar out, utilization hits 100%, and allocators that follow utilization route fresh deposits into the market that is already lost. Chaos Labs documented curators sending over $6M into the failing Resolv markets within hours of the March 2026 exploit. Bitquery documented a market whose price feed called its collateral $1.07 while it traded for pennies. Morphowatch lists 58 stuck markets out of 275.

Sift reads the market instead of following it. A monotonic 4-8-1 neural network with integer weights, trained on 4,241 real market-days from 408 Morpho markets on Ethereum and Base and labelled by the markets that actually got stuck, runs inside a Reactive contract on Lasna. Held-out test AUC is 0.9865. On the seven days before a market got stuck it scores 0.9574 against 0.8722 for utilization alone.

How it runs: Morpho Blue events, Uniswap v3 swaps of each collateral and oracle price pushes on Base Sepolia are subscribed to by `SiftReactive`. On every event the contract updates four features per market (utilization, utilization change over a day, oracle price against the real swap price, LLTV), scores every market with the network in integer math, and decides. A market past the exit line is emptied; a market scoring far above the safest one sheds part of its position. The decision becomes a Reactive callback to `SiftVault` on Base Sepolia, which withdraws from the trap market and supplies the safest market. Only the callback proxy acting for the Sift reactive contract can move vault funds.

The live loop is on chain. Market 2's collateral dumps on Uniswap while its oracle still says $1, and a borrower drains the market (Base block 67,824,448). The Lasna reactive transaction scores all three markets and requests the move: market 2 scores -1.70 against the -2.5 exit line, the two healthy markets score -3.56. The vault callback lands on Base at block 67,824,455, seven blocks and one second after the drain, moving 9,900 tUSD out of market 2 into market 0.

Five fork tests against real Morpho Blue and real Uniswap v3 prove the pieces: on-chain inference equals the Python reference exactly, calm markets never move, the Resolv replay empties the trap market, honest high utilization is left alone, and only the Sift reactive contract can rebalance the vault.

Reactive does the real work here: the model runs inside react(), every event is an inference, and the callback is the only path money takes.

## GitHub

https://github.com/kaverimeshram/sift-reactive

## Demo video

https://github.com/kaverimeshram/sift-reactive/blob/master/demo/demo.mp4 (2 minutes 39 seconds)

## Deployed contracts

Reactive Lasna (chain id 5318007)

- SiftReactive: [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://lasna.reactscan.net/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f)

Base Sepolia (chain id 84532)

- SiftVault: [`0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA`](https://sepolia.basescan.org/address/0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA)
- Sift Test USD (tUSD, loan token): [`0x7daa96A926f309bA85F4BbE96bAB8e185d37171f`](https://sepolia.basescan.org/address/0x7daa96A926f309bA85F4BbE96bAB8e185d37171f)
- Collateral tokens: [`0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d`](https://sepolia.basescan.org/address/0x3a0a4F1CA661232A2aECBEBF9ff6A8E281668b0d), [`0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4`](https://sepolia.basescan.org/address/0x8F7EEd5B3BBAf1261432164Ad189f7AD8AF310F4), [`0x3787b10BCF501e2De4159C36181d09eE55795765`](https://sepolia.basescan.org/address/0x3787b10BCF501e2De4159C36181d09eE55795765)
- Market oracles: [`0x7a60Db056722Aef3b2960E92948e31df6d282F1D`](https://sepolia.basescan.org/address/0x7a60Db056722Aef3b2960E92948e31df6d282F1D), [`0x36f7FA6dE6534061637bC28996e5F13056383e68`](https://sepolia.basescan.org/address/0x36f7FA6dE6534061637bC28996e5F13056383e68), [`0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6`](https://sepolia.basescan.org/address/0xaf474E3791CF02262BfbDd129F98eF16F0fcbFC6)
- Uniswap v3 pools: [`0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39`](https://sepolia.basescan.org/address/0xc6A2F79946e79655CEDFaE529B7Fa32e61631d39), [`0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de`](https://sepolia.basescan.org/address/0x56Eb70DC3fE9ec4510c3A0fA57a361d26560B3de), [`0x4b250082E907e987B09D9cf6246f0B97d1C7755c`](https://sepolia.basescan.org/address/0x4b250082E907e987B09D9cf6246f0B97d1C7755c)
- Morpho Blue: [`0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`](https://sepolia.basescan.org/address/0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb)

The Lasna SiftReactive and the Base Sepolia tUSD token share one address because the deployer's first contract on each chain used the same nonce.

## Transactions: the full loop

1. Origin event, Base Sepolia, block 67,824,448: drain borrow on market 2. [`0x9faad86d5fe0bbb68766fd23934309ad8298d30ce28cf0a8ec63535ce6e33a57`](https://sepolia.basescan.org/tx/0x9faad86d5fe0bbb68766fd23934309ad8298d30ce28cf0a8ec63535ce6e33a57)
2. Reactive transaction, Lasna, block 10,024,847: `react()` scores all three markets and requests the callback. [`0xadd899c292a5e648be1af5a4068f7f986f2ae272c25185ec1b49894ab4c18231`](https://lasna.reactscan.net/tx/0xadd899c292a5e648be1af5a4068f7f986f2ae272c25185ec1b49894ab4c18231)
3. Callback, Base Sepolia, block 67,824,455: `SiftVault.rebalance()` moves 9,900 tUSD from market 2 to market 0, 7 blocks and 1 second after the drain. [`0xf3dccb856778076cc217bde33c8fda4112a05129bc62bb2eeacc287766fa6f64`](https://sepolia.basescan.org/tx/0xf3dccb856778076cc217bde33c8fda4112a05129bc62bb2eeacc287766fa6f64)
4. Setup: tUSR collateral dumped on Uniswap v3 before the drain. [`0x6f17fb47f73340bcbfb8f5be263cb4dc10ff2f77118440e19ef32771cb60be72`](https://sepolia.basescan.org/tx/0x6f17fb47f73340bcbfb8f5be263cb4dc10ff2f77118440e19ef32771cb60be72)
5. Setup: vault deposit of 30,000 tUSD split across the three markets. [`0x6be83381dcb2f9eea0793933f9cfd516ff49cfa42dfdbcd24f8b5a4e57de74cf`](https://sepolia.basescan.org/tx/0x6be83381dcb2f9eea0793933f9cfd516ff49cfa42dfdbcd24f8b5a4e57de74cf)

## Tags

reactive-network, ai, neural-network, morpho, defi, lending, risk, on-chain-inference, automation, base
