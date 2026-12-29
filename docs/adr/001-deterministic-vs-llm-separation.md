# ADR 001: Sums decide, AI explains

**Status:** accepted, revised December 2026

## The question

Four steps: find products, read reviews, compare prices, recommend one. Which of them need an AI?

## The decision

Finding, counting, comparing and ranking are arithmetic. They use no AI.

Two things need language: describing what reviewers say, and explaining the choice. An AI may do
those, on a few short review excerpts and finished numbers. It is optional.

## What was wrong in the first version

The AI was told to explain the ranking, but its answer could name any product, and that product was
shown as the winner. It also gave a "confidence" number that nothing stood behind. Now the program
picks the winner and the label, the confidence is gone, and numbers in the AI's text are checked
against the evidence.

## What it costs us

- The score is only as good as its weights, and those are a judgement.
- Without AI, the review topics are a count of words and miss praise and complaints in other words.
- The number check catches invented figures, not a wrong sentence without figures.

## One model instead of two

An earlier note argued for a second, cheaper model (Amazon Nova Micro) for review summaries because
it was 29 times cheaper than Claude Haiku 4.5. Claude Haiku 5.5 costs about a tenth of Haiku 4.5, so
the gap is now about three times on a cost of a fraction of a cent. One model is simpler. A different
one for the reviews can still be set with `MODEL_ID_REVIEWS`.
