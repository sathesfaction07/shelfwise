# One sum of money, no weights

**The question.** Several suppliers make an offer. One is cheaper, one is more punctual, one has fewer faults. Someone has to choose, and later explain it.

**The usual way** gives points for each and adds them with weights. It has two problems. Nobody can say why price counts 40% and not 50%, and the weights decide. And where points depend on the best offer, one more offer that nobody wants can turn the order of the others round.

**What we do.** Everything is turned into money for this order. That needs two numbers from the buyer: what a day late costs, and what a faulty unit costs. Both can be discussed, which a weight can't. A test checks that adding or removing an offer changes nobody else's cost.

**How sure.** Past deliveries are a sample. The program draws 4,000 worlds in which these deliveries could have come about (a Bayesian bootstrap) and counts how often each supplier is the cheapest. Below 80% it says "too close to call" instead of naming a winner.

**Few deliveries.** Each record is mixed with two average deliveries. I tried one, two and five on made-up markets. Five hurt when suppliers really differ, one hurt when they are alike.

**What would change it.** All costs are straight lines in the buyer's two numbers, so the point where another supplier takes over can be worked out exactly. Those points matter more than the winner: they show which guess has to be right.
