# How Shelfwise fits together

Choosing a supplier is one file, `suppliers.py`, that uses nothing else here; see
`docs/adr/002-one-sum-of-money.md`. The rest of this page is about choosing a product.

```
web page, terminal, AgentCore
            |
       pipeline.run()          one stream of events: say, candidates, product_result, ...
            |
  1 Discovery  ->  2 Review Intelligence  ->  3 Price and Rating  ->  4 Recommendation
            |              |                          |                       |
        provider        provider                  provider                    |
   (sample or amazon)      |                                                  |
                           +---------- llm.ask(), only if AI is on -----------+
                                            |
                               daily budget, then Amazon Bedrock
```

## Choices, and why

**Sums decide, AI explains.** The same evidence always gives the same ranking, it can be tested, and
it works without any AI. See `docs/adr/001-deterministic-vs-llm-separation.md`.

**One pipeline.** The web page, the terminal and AgentCore read the same stream, so they can't drift
apart. They used to be separate copies, and one no longer ran at all.

**Not knowing is a result.** A page that didn't load, a shop that sent a robot check and a product
without reviews are three different things, and each says so. A missing number is never filled in.

**The limit is checked before spending.** `finops/budget.py` compares the most a call could cost with
what is left. A call that got no reply is counted in full, because AWS may still bill it.

**Metrics are sent twice**, per agent and in total. CloudWatch treats those as separate series, and
an alarm on the total never sees the per-agent ones. A test compares the template with the code.

**The daily answer** is stored under the exact search and every setting that affects it. Answers that
came out without the AI text you asked for are not stored.

**The search runs in its own thread.** The page gets a sign of life every two seconds, and a visitor
who closes the page doesn't leave the program locked.

## Adding a shop

Write a class with the functions in `providers/base.py` and return it from `make_provider()` in
`pipeline.py`. Raise `ProviderError` when a search fails and `PageUnreadableError` when one product
can't be read. Leave unknown values as `None`.
