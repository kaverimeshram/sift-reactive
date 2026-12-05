# Sift demo narration

Voice: macOS Samantha. One block per slide, in order. `demo/build.py` reads this file.

## 1. The blind spot

Lending markets have a blind spot. Money flows to where demand is highest. When a collateral token collapses, borrowers rush in and demand looks like a boom. After the Resolv exploit, Chaos Labs reports curators routed over six million dollars of fresh money into the failing markets. Lenders followed the signal into the trap.

## 2. It keeps happening

It keeps happening. Bitquery found a market whose price feed valued its collateral at one dollar seven while it traded for pennies. Morphowatch counts fifty-eight stuck markets. A rule that watches only utilization cannot tell demand from a trap.

## 3. The model

Sift can. A small neural network, trained on four thousand two hundred forty-one days of real Morpho history, scores every market on every event. On collateral it never saw, it ranks the week before a market got stuck at point nine five seven, against point eight seven for utilization alone.

## 4. How it works

Events from Morpho, Uniswap and the price oracles on Base Sepolia stream into a Reactive contract on Lasna. Per market it tracks how full it is, how fast that moved, how far the oracle sits from the real price, and the loan limit. The network scores each market. A trap score triggers a callback, and the vault moves the money to the safest market.

## 5. Live run: the origin event

The live run. The vault holds thirty thousand test dollars across three markets. Market two's collateral is dumped on Uniswap while its oracle still says one dollar, and a borrower drains the market. That is this transaction on Base Sepolia.

## 6. Live run: the reactive transaction

The same second, on Lasna, the Reactive contract runs. One transaction scores all three markets. Markets zero and one score minus three point six. Market two, ninety-one percent full behind a stale oracle, scores minus one point seven, past the exit line of minus two point five. The contract requests a callback.

## 7. Live run: the callback

Seven blocks and one second after the drain, the callback lands on Base. The vault pulls nine thousand nine hundred test dollars out of market two and supplies market zero.

## 8. The full loop

Origin event, reactive transaction, callback: the full loop, on chain. Ten thousand in each market became one hundred in the trap and nineteen thousand nine hundred in market zero.

## 9. Tests

Five fork tests run on real Morpho and real Uniswap. On-chain inference matches the Python reference exactly. Calm markets do not move. A broken collateral behind a stale oracle is emptied. Honest heavy borrowing is left alone. Only the Sift Reactive contract can move the vault's money.

## 10. Close

Sift is a neural network doing real work inside a Reactive contract, reading events, scoring risk and moving money in seconds. Code, addresses and transactions are in the repo.
