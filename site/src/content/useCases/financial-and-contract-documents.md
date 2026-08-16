---
title: Which platform preserves figures in contracts and specifications?
description: >-
  FastGPT. It retained every planted fact in the corpus with exact chunk
  visibility, and unlike the platform that scored higher on retrieval, you can
  audit what it stored.
testedOn: 2026-08-17
lastReviewed: 2026-08-17
rawData: /data/fastgpt-run.json
recommended: fastgpt
runnersUp: [dify, ragflow, anythingllm]
criteria:
  - A figure, identifier or clause must survive parsing byte-for-byte
  - You need to be able to verify what was stored, not just what came back from a search
  - Table cells must not be merged into surrounding prose in a way that detaches a value from its label
notWhen:
  - Raw recall matters more than auditability — AnythingLLM retrieved nine points better, if you can accept not being able to inspect its chunks
  - Memory is tight; FastGPT peaked at 3.5 GB against AnythingLLM's 542 MB
  - Your documents are megabyte-scale filings, where FastGPT previously timed out on three of four
---

## Why FastGPT wins this one

Two platforms retained 100% of the facts planted across the corpus — FastGPT
and Dify. FastGPT is the recommendation because it pairs that with the higher
retrieval accuracy of the two, 74% against 68%.

| | FastGPT | Dify | AnythingLLM |
|---|---|---|---|
| Parsing fidelity | **100%** | **100%** | 98% (approximate) |
| Chunk visibility | exact | exact | none |
| Retrieval accuracy | 74% | 68% | 83% |
| Peak memory | 3,479 MB | 2,620 MB | 542 MB |

## Why not AnythingLLM, which scored higher

It retrieved better — 83% against 74% — and on most workloads that would settle
it. It does not settle this one, because of what "98% parsing" means for that
platform.

AnythingLLM exposes no API that lists a document's stored chunks. Its parsing
figure had to be approximated by sweeping retrieval and collecting whatever came
back, which can only under-report and, more importantly, cannot be audited. For
a contract or a specification, "we think the figure survived" is a different
proposition from "here is the stored text containing it".

FastGPT and Dify both let you read back exactly what was stored. If your
documents are the kind where a wrong digit is worse than a missing answer, that
visibility is the feature you are buying.

## What "100% parsing" actually measured

Facts were planted in real public documents — version strings, specification
identifiers, configuration keys, precise quantities, and distinctive phrases
from running prose — each verified to occur exactly once in its document. The
score is the share of those found in the chunks the platform itself stored. No
model judged it; it is a string search you can repeat against
<a href="/benchmark/">the published data</a>.

Both FastGPT and Dify found all 180 of them.

## The caveat that used to be here

An earlier version of this page recommended FastGPT with a warning that it
dropped three of four large filings on a time limit. On this corpus it ingested
all thirty-six documents, so that warning no longer applies to the workload
described here — but it does still apply if your contracts run to hundreds of
pages. Both runs are published; the
<a href="/">ranking page</a> shows the two side by side.
