---
a: dify
b: ragflow
title: Dify vs RAGFlow
description: >-
  Both ingested the entire corpus. Dify retrieved half again as many answers on
  a quarter of the memory; RAGFlow is the only one of the two you may legally
  resell.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /benchmark/
verdict: >-
  Dify on the measurements — 66% retrieval against 45%, 2.6 GB peak against
  10.3 GB, and 11 minutes against 25 on identical input. RAGFlow if you need
  Apache 2.0, or if you cannot depend on an external plugin marketplace to
  reach a model at all.
pickA:
  - Retrieval accuracy is what you are buying; this is a 21-point gap
  - Memory is constrained — RAGFlow needs four times as much, almost all of it Elasticsearch
  - You want the fastest path from a clean host to a working knowledge base
pickB:
  - You need to redistribute or resell the deployment; RAGFlow is Apache 2.0 and Dify's licence is not
  - The host has no reliable outbound internet; Dify ships with no model providers and installs them from a marketplace
  - You prefer a stack that validates a model endpoint at registration rather than failing later
---

## Neither of these dropped a document

This is the cleanest comparison on the site, because both platforms ingested all
eleven documents including the large SEC filings that FastGPT and AnythingLLM
could not finish. Nothing here is distorted by partial coverage.

## Where Dify pulls ahead

| | Dify | RAGFlow |
|---|---|---|
| Retrieval accuracy | 66% | 45% |
| Parsing fidelity | 82% | 80% |
| Chunks stored | 1,149 | 393 |
| Peak memory | 2,573 MB | 10,326 MB |
| Time to first request | 39 s | 511 s |
| Corpus ingestion | 11 min | 25 min |
| Containers | 15 | 5 |

Parsing fidelity is effectively a tie — two points apart, well inside what one
run can distinguish. Retrieval is not: 21 points, and the reason is visible in
the chunk counts. Dify split the same documents into nearly three times as many
pieces, and the smaller pieces ranked better against specific questions.

RAGFlow's memory figure deserves its own sentence. It runs the fewest containers
of any purpose-built platform here and needs the most memory by a factor of
four, because it bundles Elasticsearch, which holds over four gigabytes before a
single document arrives. Container count and memory are separate questions and
this pair is the proof.

## Where RAGFlow is the right answer anyway

**The licence.** RAGFlow is Apache 2.0 with no restriction on offering it as a
service. Dify's licence adds conditions that prohibit exactly that. If you are
building something you intend to host for customers, this single line outweighs
every measurement above.

**No marketplace dependency.** Dify ships without a single model provider;
they are plugins fetched from an external marketplace. On an air-gapped or
egress-restricted host, Dify cannot reach a model at all, while RAGFlow's
providers are built in.

**It tells you sooner when a model is misconfigured.** RAGFlow verifies a model
endpoint at the moment you register it and refuses the registration if it cannot
reach it. Dify accepts the configuration and surfaces the problem later.

## Both have a rough edge worth knowing

RAGFlow answers HTTP 200 with a small non-zero status code in the body when a
call fails, so a client that trusts the transport status reads a rejection as a
success. And uploading a document does not start parsing — that is a separate
call, without which the document sits at zero chunks indefinitely.

Dify's edge is the cached provider list described above, plus the fact that
`docker compose down --volumes` does not reset it, because its state lives in
host-mounted directories that named-volume removal leaves untouched.
