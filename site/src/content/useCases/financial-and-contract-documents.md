---
title: Which platform preserves figures in financial and contract documents?
description: >-
  FastGPT retained 97% of the exact figures planted in the corpus, the highest
  of anything measured — but it is also the platform most likely to fail on a
  large filing, so the answer depends on document size as much as document type.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /data/fastgpt-run.json
recommended: fastgpt
runnersUp: [dify, ragflow]
criteria:
  - A figure must survive parsing byte-for-byte — "2,904,118" must not become "2904118" or "2,904,11"
  - Table cells must not be merged into surrounding prose in a way that detaches a number from its label
  - The document set is made of contracts, statements or specifications rather than free prose
notWhen:
  - Your documents are large HTML filings — FastGPT failed to ingest three of the four SEC filings in this corpus within twenty minutes each, while Dify, RAGFlow and Open WebUI ingested all of them
  - You need high recall more than high fidelity; FastGPT preserved the most facts but retrieved the fewest of any platform that completed the corpus
  - You are indexing at volume — FastGPT took 93 minutes on a corpus Dify finished in 11
---

## Why FastGPT wins this one

Parsing fidelity was measured by planting facts in real documents — long grouped
figures of the kind that live inside tables, high-precision decimals, rare
compound identifiers — and then searching for those exact strings in the chunks
each platform stored. FastGPT retained 97% of them, against 82% for Dify and 80%
for RAGFlow.

For a knowledge base built on contracts or financial statements, that is the
number that matters most. An answer that reports a figure with a digit missing
is worse than no answer, because it looks correct.

## The catch, stated plainly

FastGPT's 97% is marked with an asterisk on our tables because it covers only
the eight documents it managed to ingest. The three it dropped were all large
SEC filings, and they were dropped on a twenty-minute per-document limit rather
than on an error — the platform was still working, just not fast enough.

So the honest form of the recommendation is narrower than the headline: **FastGPT
preserves figures better than anything else measured, on documents it can
finish.** If your contracts are ordinary documents rather than hundred-page
filings, that caveat costs you nothing. If they are filings, look at Dify.

## Why not simply pick the highest recall

Dify retrieved 66% of the answers against FastGPT's 41%, and on most use cases
that would settle it. It does not settle this one, because the two numbers
measure different failures.

Recall asks whether the platform found the passage. Fidelity asks whether the
figure inside that passage is still correct. A platform that retrieves the right
page with a corrupted number has failed in a way that is much harder to notice
than one that returns nothing.

If your documents are small enough that FastGPT finishes them, you can have the
higher fidelity. If they are not, Dify's combination of complete ingestion and
82% fidelity is the safer trade.
