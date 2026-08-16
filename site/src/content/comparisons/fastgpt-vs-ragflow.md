---
a: fastgpt
b: ragflow
title: FastGPT vs RAGFlow
description: >-
  Both deployed on the same host against the same documents with the same
  embedding model. FastGPT keeps more of what it parses; RAGFlow ingests
  everything and does it in a quarter of the time.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /benchmark/
verdict: >-
  FastGPT if the documents matter more than the throughput — it retained 97% of
  the facts planted in the corpus against RAGFlow's 80%, on a third of the
  memory. RAGFlow if the corpus is large or messy — it was the only one of the
  two to ingest every document, and did it in a quarter of the time.
pickA:
  - Your documents contain figures, table cells or identifiers that must survive parsing intact — this is the clearest gap between the two
  - Memory is the binding constraint on your host; FastGPT peaked at 3.2 GB against RAGFlow's 10.3 GB
  - You want to drive everything from scripts — every step is reachable over HTTP with no browser
pickB:
  - Your corpus includes large or awkward documents; RAGFlow ingested all eleven where FastGPT managed eight
  - Ingestion time matters — the same corpus took 25 minutes against FastGPT's 93
  - You may need to redistribute or resell the deployment; RAGFlow is Apache 2.0 and FastGPT's licence forbids offering it as a service
---

## Where the difference actually is

The two headline numbers point in opposite directions, and both are real.

**FastGPT keeps more of what it reads.** Of the facts planted across the
corpus — long grouped figures of the kind that live inside tables, high-precision
decimals, rare compound proper nouns — FastGPT retained 97% in the chunks it
stored. RAGFlow retained 80%. For a knowledge base whose value depends on a
number surviving from a filing into an answer, that is the gap that matters.

**RAGFlow finishes the job.** It ingested all eleven documents; FastGPT ingested
eight, with three large filings exceeding the per-document time limit. And it
did the whole corpus in 25 minutes against 93. On a bigger or messier corpus
that difference compounds.

Retrieval accuracy came out close — 45% for RAGFlow against 41% for FastGPT —
but the comparison there is not clean, because FastGPT was answering questions
about a corpus it had only partly ingested. Read the retrieval figures alongside
the ingestion column, not on their own.

## What the latency figures do and do not say

FastGPT's p50 of 19 seconds is not a property of FastGPT. Its three timed-out
documents kept embedding in the background after ingestion was abandoned, and
queries issued into that backlog measured the queue rather than the platform.
RAGFlow's 452 ms is the more representative figure of the two. The harness now
waits for the embedding service to fall idle before querying; that fix landed
after this run and the figure will be re-measured.

Saying so costs FastGPT nothing here and keeps the rest of the table worth
trusting.

## The cost of running them

Five containers against thirteen — and the platform with fewer containers is
the one that needs three times the memory. RAGFlow bundles Elasticsearch, which
alone holds over four gigabytes before a single document arrives. FastGPT
spreads more services across less memory, including two Postgres instances, a
MongoDB, a Redis and an object store.

Container count and memory are not the same question, and a requirements page
that quotes one of them tells you very little.
