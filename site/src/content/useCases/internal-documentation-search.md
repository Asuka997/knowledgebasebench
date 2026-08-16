---
title: Which platform is best for searching internal documentation?
description: >-
  AnythingLLM. It answered 83% of the questions correctly — the highest of
  anything measured — while holding a tenth of the memory of the heaviest
  platform and a fifth of the next best performer.
testedOn: 2026-08-17
lastReviewed: 2026-08-17
rawData: /data/anythingllm-run.json
recommended: anythingllm
runnersUp: [fastgpt, openwebui, ragflow, dify]
criteria:
  - Many small documents rather than a few large ones — the median document in this corpus is 15 KB
  - Mixed formats arriving continuously, with no control over how they are produced
  - "Recall matters most: the reader will notice a missing answer more than an imperfectly parsed one"
notWhen:
  - Your documents are large — on a corpus of megabyte-scale filings AnythingLLM ingested six of eleven and scored 41%, the worst result we measured
  - You need to audit how documents were chunked; it exposes no API listing stored chunks
  - The instance will be reachable from a network before you put authentication in front of it
---

## Why AnythingLLM wins this one

On a corpus shaped like a real internal knowledge base — thirty-six documents,
median size fifteen kilobytes, a mix of technical docs, policy pages,
specifications and forms — it came first on the dimension that matters most and
cost the least to run:

| | AnythingLLM | Best of the rest |
|---|---|---|
| Retrieval accuracy | **83%** | 74% (FastGPT) |
| Documents ingested | 36/36 | 36/36 (all five) |
| Peak memory | **542 MB** | 981 MB (Open WebUI) |
| Ready to serve | 146 s | 18 s (Open WebUI) |
| Containers | **1** | 1 (Open WebUI) |

Nine points of retrieval accuracy over the next best, on a fifth of the memory
of the platform in second place overall.

## The reversal you should know about

This is the same platform that, on our first corpus, ingested six documents out
of eleven and scored 41% — the worst result on that board. Nothing about
AnythingLLM changed. The documents did.

Its weakness is large files: it embeds a whole document synchronously inside the
upload call, and on megabyte-scale filings that call does not finish. Give it
the small documents an internal wiki actually contains and the weakness never
appears, while its retrieval quality does.

That is why this page is scoped to internal documentation rather than to
knowledge bases in general, and why the
<a href="/">ranking page</a> carries the same warning.

## What it costs you

**No visibility into chunking.** There is no route that lists what it stored,
so its 98% parsing figure is approximated through exhaustive retrieval and can
only under-report. If you need to audit how a document was split, FastGPT and
Dify both expose that and AnythingLLM does not.

**An open default.** A fresh deployment runs with authentication disabled and
will hand a full-access API key to an unauthenticated caller. That is fine on a
laptop and unacceptable on anything reachable. Put authentication in front of it
before you expose the port.

## If those matter more than the nine points

**FastGPT** is the safer institutional choice: 74% retrieval, 100% parsing
fidelity with exact chunk visibility, and a fully scriptable API. It costs
3.5 GB against AnythingLLM's 542 MB and takes longer to start.

**Dify** parses just as accurately but retrieved the least of the five here at
68%, which makes it hard to recommend for search specifically — its strengths
are elsewhere.
