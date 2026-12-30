# Shelfwise

**Which supplier should we buy from, and can we defend the choice?**

The lowest price is easy to defend and often wrong: late and faulty deliveries cost money too. Points and weights ("quality 30%, price 40%") hide the choice in the weights, and nobody can say where they came from.

Shelfwise puts everything into one sum of money for the order you are about to place. It says how sure your past deliveries make it, what speaks against the choice, and what would have to be different for another supplier to win. Then it writes one page you can file.

```bash
git clone https://github.com/sathesfaction07/shelfwise && cd shelfwise
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
shelfwise suppliers examples/offers.csv examples/deliveries.csv --quantity 400 --late-day 150 --faulty-unit 45 --within 14 --must certified -o output/decision.md
```

```
Too close to call between Cedar Trade and Birch & Co. The past deliveries don't separate them, so another reason may decide. On average Birch & Co costs the least, by 15.

What 400 units really cost
                  price     late   faulty   in total   likely between
Birch & Co        8,020       61      186      8,267   8,215 and 8,347
Cedar Trade       7,960       86      236      8,282   8,142 and 8,629
Alder Works       7,450      573      525      8,547   8,329 and 8,787

What that is based on
  Birch & Co: 3 of 41 deliveries late, 1.0% of units faulty
  Cedar Trade: 0 of 4 deliveries late, 1.1% of units faulty
  Alder Works: 12 of 34 deliveries late, 3.0% of units faulty

Left out
  Dogwood: needs 30 days, and you have 14
  Elder Supply: not certified

What speaks against Birch & Co
  Cedar Trade asks 0.30 less a unit, promises delivery 3 day(s) sooner
  Alder Works asks 1.50 less a unit, promises delivery 2 day(s) sooner

Another supplier would be the better choice
  Alder Works, if a day late cost you less than 68 instead of 150
  Cedar Trade, if a faulty unit cost you less than 31 instead of 45
  Cedar Trade, if Birch & Co's price rose by more than 0.04 a unit (0.2%)
```

Alder Works has the lowest price of the three and costs the most in the end. Cedar Trade has never been late, but four deliveries are too few to prove much, and it says so. The page it writes looks [like this](examples/decision.md). The suppliers are invented, by [examples/make.py](examples/make.py).

## With your own numbers

- **Offers:** a CSV file with `supplier` and `price` for one unit. If you have them: `shipping`, `days` until delivery, `minimum` order, and any yes/no column such as `certified`.
- **Past deliveries:** a CSV file with `supplier`, `promised`, `delivered`, `units` and `faulty`.
- **`--late-day` and `--faulty-unit`:** what one day late and one faulty unit cost you. Only you know this, so the program asks and doesn't guess. If you aren't sure, look at the last lines: here Birch & Co stays ahead of Alder Works as long as a day late costs more than 68.
- **`--within 14` and `--must certified`:** what an offer has to meet to count at all. Everything left out is listed with the reason.

A short record is mixed with two average deliveries, so three lucky ones don't make a supplier perfect, and a new supplier gets the average. No AI is used, and nothing leaves your computer.

## Does it choose well?

[scripts/check_suppliers.py](scripts/check_suppliers.py) makes up markets where the truth is known. This is what each way of choosing cost more than the supplier that was really the cheapest, for an order of about 8,000:

| | Lowest price | Each supplier's own record | Shelfwise |
|:--|--:|--:|--:|
| Suppliers differ a lot, 3 deliveries each | 110 | 23 | 34 |
| the same, 10 deliveries | 72 | 19 | 18 |
| the same, 40 deliveries | 99 | 7 | 4 |
| Suppliers are much alike, 3 deliveries each | 6 | 30 | 12 |
| the same, 10 deliveries | 8 | 18 | 13 |
| the same, 40 deliveries | 7 | 9 | 7 |

So the big step is to count late and faulty deliveries at all. If all suppliers are much alike, simply taking the lowest price is just as good or better. When it said it was about 88% sure, it was right 84% of the time, and at 99% it was right 99% of the time.

The one setting, two average deliveries, was picked on other made-up markets. These numbers come from fresh ones ([full output](results/suppliers.txt)).

## What it can't tell you

- Whether a supplier is close to bankruptcy, treats people well, or can be replaced quickly.
- What happens if everything comes from one supplier.
- Anything the past doesn't show. A new factory or a new owner makes old deliveries worth less.
- It hasn't been used for a real purchase.

---

# Choosing a product

The project began with a shopper's question, and that part still works, with a web page.

Which one should I buy? Shelfwise compares products on evidence, picks one, and says why: recent
reviews, star rating, price against its usual price, and whether buyers are getting happier or not.
The choice is plain sums. An AI is optional, may only write the explanation, and has a hard daily
limit on what it can cost.

The most stars is often not the best buy. In the built-in sample shop the headphones with 4.7 stars
come last, because their newer buyers report broken hinges and the price just went up. A pair with
five stars from one single buyer doesn't win either.

## See it work

Choosing headphones, a product with no history, and what happens when the money runs out.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/demo/demo-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-wide.svg">
  <img src="docs/demo/demo-light-wide.svg" width="860" alt="Shelfwise demo: choosing a product on evidence, with a limit on what the AI may spend. The same scenes are written out below.">
</picture>

<details>
<summary>Read the demo as text</summary>

**1. Which one to buy.** A shopper asks: Headphones A or headphones B?

- *Going by the stars:* A has 4.7 stars, B has 4.4. Buy A. **✗ A’s price is up 30%, and its latest ratings are falling.**
- *With Shelfwise:* B is 20% cheaper than usual. B’s ratings are rising. Buy B. A scores 0.44, B scores 0.78. **✓ Plain sums. No AI needed.**

**2. Not making things up.** A shopper asks: Is the price of this new product going up or down?

- *What there is to go on:* One price, from one day: $34.99.
- *With Shelfwise:* Price now: $34.99. Trend: not available. **✓ Says it doesn’t know yet.**

**3. A limit on spending.** The owner sets a limit: Spend no more than 5 cents on AI today

- *What happens:* Each search uses about half a cent of AI. People keep searching.
- *With Shelfwise:* Pays for 8 searches: 4.8 cents. “Daily AI budget of $0.05 reached”. **✓ The ninth would go over, so it stops.**

Two of its four agents never use AI, because sums don’t need it. The sums and the limit are the real program. The products are invented, and no AI was called here.

The sums and the spending limit are the real program: [run it yourself](docs/demo/run.py). The products and reviews are invented, the cost of a search is an example, and no AI was called.

</details>

## How It Works

Four steps, one after the other. The code calls them agents.

1. **Discovery** finds products and leaves out those outside your limits or disliked by 30% or more
   of buyers. Every product left out is listed with the reason.
2. **Review Intelligence** counts the reviews of the last 90 days and what they talk about.
3. **Price and Rating** compares today's price with the usual (middle) price of the last 90 days,
   and newer reviews with older ones.
4. **Recommendation** ranks by score and explains the winner.

The score has four parts from 0 to 1:

| Part | Weight | What it looks at |
|:--|--:|:--|
| Recent reviews | 35% | share of recent reviews with 4 or 5 stars |
| Star rating | 25% | the shop's own average |
| Price | 20% | today against its usual price, not against other products |
| Direction | 20% | newer reviews against older ones, with at least 3 on each side |

Two rules keep thin evidence from winning. Reviews and ratings start with ten undecided votes, so one
5-star review counts for little. A part without evidence counts as 0.5 and is shown as "not known",
and a product with little evidence is never called a strong choice.

The weights are a judgement, not something learned from sales. You can change them in the settings.

## Try it

You need Python 3.11 or newer. No account, no key, no cost.

```bash
git clone https://github.com/sathesfaction07/shelfwise
cd shelfwise
bash setup.sh        # installs into .venv and opens the sample shop on http://localhost:5050
```

Or without the script:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
python app.py                      # the web page
shelfwise "electric kettle"        # or straight in the terminal
shelfwise "yoga mat" --max-price 40 --json
```

The sample shop has headphones, kettles and yoga mats. All its products, prices and reviews are
invented.

## Switching the AI on

Off by default. With `AWS_MODE=aws`, Claude Haiku 5.5 on Amazon Bedrock writes the review summaries
and the explanation: one call per product and one at the end. **This costs money**: by the
price list, less than half a cent for a search with five products. That is a calculation; no paid
call was made to check it.

```bash
pip install -e ".[aws]"
AWS_MODE=aws python app.py         # uses your own AWS keys and settings
```

- **It can't pass the limit.** Before each call, the most it could cost is checked against what is
  left of `DAILY_COST_BUDGET_USD` ($1 to start with). The total is kept in a file, so a restart
  doesn't reset it. A model without a listed price is refused. These are estimates, not the AWS bill.
- **It can't change the choice.** It gets the finished ranking and explains it.
- **It is checked.** Topics that appear in no review are dropped. A text with a number that isn't in
  the evidence is thrown away, and the plain version is shown with a note.
- **You are told** whenever the AI failed or the budget ran out.

`docs/FLOCI.md` explains how to use a model on your own computer instead.

## Live Amazon pages

Shelfwise can read real Amazon pages with your own Chrome (`pip install -e ".[amazon]"` and
`DATA_SOURCE=amazon`). **Amazon's Conditions of Use forbid this without its written permission**, so
it is off, and it is your decision to turn it on. It doesn't hide what it is, solves no robot checks
and stops when Amazon asks for one. For real use, apply for Amazon's official product API and write a
provider for it: `providers/base.py` lists the three functions it needs.

It knows 25 marketplaces and their ways of writing dates, stars and prices. Amazon shows no price
history, so Shelfwise remembers the prices it has seen itself; the price part stays "not known" until
the second day. The same search is answered from a file for the rest of the day.

## Settings

Copy `.env.example` to `.env`. The ones that matter most:

| Setting | Starts as | Meaning |
|:--|:--|:--|
| `DATA_SOURCE` | `sample` | `sample` or `amazon` |
| `AWS_MODE` | `off` | `off`, `aws` (costs money) or `floci` (local AI) |
| `DAILY_COST_BUDGET_USD` | `1.0` | most the AI may cost per day (UTC) |
| `REVIEW_WINDOW_DAYS` | `90` | how far back to read reviews, 7 to 366 |
| `MAX_PRODUCTS` | `5` | how many products to compare |
| `SCORE_WEIGHT_REVIEW`, `_RATING`, `_PRICE`, `_TREND` | 0.35, 0.25, 0.20, 0.20 | must add up to 1 |

## On AWS

`infrastructure/template.yaml` makes three alarms that e-mail you (failed AI calls, unusual amounts
of text, the day's cost) and a policy with only the rights the program needs. `agentcore/runtime.py`
runs the same four steps as an Amazon Bedrock AgentCore agent. Neither has been set up in a real AWS
account; the template passes AWS's own checker (`cfn-lint`), and the agent was run on one computer.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

152 tests, 95% of the code covered. None contacts Amazon or AWS. Some start real Chrome and read
imitation shop pages made by the test; without Chrome those are skipped.

The reader for prices, stars and dates was also tried once on 34 lines it had not been written for,
in ten languages: 33 were right. The miss, "1er février" in French, was fixed afterwards. These
lines were written for the test in Amazon's style, not collected from Amazon.

## What it can't do

- Without AI, topics are found by looking for words. "The battery could be better" in a 4-star review
  counts as a good review that mentions the battery.
- Nobody has checked whether its choices match what buyers are happy with later.
- Amazon changes its pages often. The live reader worked in October 2026, was largely rewritten since
  and has not been run on Amazon again. Outside English shops it doesn't find the "bought in past
  month" note or the split of all ratings.
- It doesn't notice fake reviews.
- One search at a time, and no sign-in. It only listens on your own computer unless you change `HOST`.

## Where things are

| Path | What |
|:--|:--|
| `src/product_intelligence/suppliers.py` | choosing a supplier; it shares nothing with the rest |
| `src/product_intelligence/pipeline.py` | the four steps, used by the page, the terminal and AgentCore |
| `src/product_intelligence/agents/` | one file per step, and the checks on AI text |
| `src/product_intelligence/analysis/` | the sums: reviews, prices, direction, topics, score |
| `src/product_intelligence/providers/` | the sample shop, live pages, reading prices and dates |
| `src/product_intelligence/finops/` | the daily limit and the price list |
| `ARCHITECTURE.md` | how it fits together, and why |
