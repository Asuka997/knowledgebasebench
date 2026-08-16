---
platformId: ragflow
name: RAGFlow
verdict: >-
  Complete and accurate, and the only permissive licence — at ten times the memory
bestForShort: Resale and redistribution
version: 0.26.4
title: RAGFlow 0.26.4
description: >-
  A document-understanding-first platform built around deep parsing, deployed
  and measured against the same corpus as every other platform here.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /data/ragflow-run.json
license: Apache-2.0
licenseAllowsSaaS: true
repoUrl: https://github.com/infiniflow/ragflow
docsUrl: https://ragflow.io/docs/
containers: null
idleMemoryMb: null
peakMemoryMb: null
secondsToReady: null
parsingRate: null
parsingExact: true
retrievalRate: null
latencyP50Ms: null
strengths:
  - The most permissive licence of any platform measured — Apache 2.0, with no restriction on offering it as a service
  - The fewest containers of the three purpose-built platforms, at five
  - Validates a model endpoint at the moment it is registered, so a misconfiguration surfaces immediately rather than at first use
limitations:
  - By far the heaviest memory footprint measured, driven by a bundled Elasticsearch that alone holds over four gigabytes at idle
  - Uploading a document does not start parsing; that is a separate call, and a client that only uploads waits forever for chunks that were never going to be produced
  - Answers HTTP 200 with a small non-zero status code on failure, so a client trusting the transport status will read a rejected call as a success
  - The login password must be RSA-encrypted with a public key hard-coded in the web frontend, which is not documented for API clients
  - Version 0.26 moved every route onto a new prefix, so paths from older documentation return 404
bestFor:
  - Anyone who needs to redistribute or resell the deployment — the licence is the least restrictive here
  - Document sets where parsing quality matters more than memory cost
notFor:
  - Memory-constrained hosts; the Elasticsearch requirement is not optional in the default deployment
  - Teams wanting the shortest path from container start to a working knowledge base
---

## Deployment notes

Five containers is the smallest count among the purpose-built platforms, and it
is also the most memory-hungry deployment measured — the two figures point in
opposite directions and both are worth knowing. Elasticsearch is the reason.

## Driving it

Three surfaces have to be understood before anything works: an RSA-encrypted
login, a provider-then-instance model registration flow that replaced the older
single call, and a two-step ingestion where upload and parse are separate. None
of that is difficult once known, but none of it is discoverable from the API
documentation alone.
