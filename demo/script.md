# Sift demo script

Track: Reactive Meets AI. Narration, one breath group per line. Paragraph breaks mark the longer pauses. Scenes in order: problem with its cited incident, solution, key features, live on-chain proof (origin transaction, Lasna reactive transaction, callback transaction, measured latency), close.

In lending, money follows demand. That is the trap.
When a token breaks, borrowers rush in, utilization spikes, and the market looks like the best place to lend.
After the Resolv exploit, Chaos Labs reports that curators routed over six million dollars into the failing markets.
Lenders followed the signal straight into the loss.
Bitquery found a market whose price feed called its collateral one dollar seven, while it traded for pennies.
Morphowatch counts fifty-eight stuck markets, out of two hundred seventy-five.
A rule that only watches utilization cannot tell demand from a trap.

Sift can.
It puts a small neural network inside a reactive contract.
Every Morpho event, every Uniswap swap, every oracle update runs through it.
It reads four numbers per market: utilization, how fast utilization moved, the gap between the oracle and the real swap price, and the liquidation limit.
High utilization with an honest oracle is demand. High utilization with a lying oracle is a trap.

The network trained on four thousand two hundred forty-one market days, from four hundred eight real markets.
On collateral it had never seen, it scores ninety-eight point seven. Utilization alone scores ninety-six point four.
At the exit line it catches ninety-seven point two percent of trap days.
It is plain integer math, running inside the contract, on every event.
When a market crosses the exit line, the contract calls the vault on Base, and the vault moves the money out.

Now, the live run.
The vault holds thirty thousand across three markets. Market two's collateral dumps on Uniswap while its oracle still says one dollar.
A borrower drains it. That is the origin transaction.
On Lasna, one transaction scores all three markets.
Market two scores minus one point seven. The exit line is minus two point five. The healthy markets score minus three point five six.
Seven blocks and one second after the drain, the vault moves nine thousand nine hundred out of the trap, into the safest market.
Ten thousand in each, before. Nineteen thousand nine hundred, ten thousand, and one hundred after.

Sift.
The model is on chain. So is the decision.
