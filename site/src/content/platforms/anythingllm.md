---
platformId: anythingllm
name: AnythingLLM
verdict: >-
  Highest retrieval accuracy of anything measured, on a tenth of the memory
bestForShort: Most workloads on a small host
version: 1.16.0
title: AnythingLLM 1.16.0
description: >-
  A single-container knowledge base and chat application, deployed and measured
  against the same corpus as every other platform here.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /data/anythingllm-run.json
license: MIT
licenseAllowsSaaS: true
repoUrl: https://github.com/Mintplex-Labs/anything-llm
docsUrl: https://docs.anythingllm.com/
containers: null
idleMemoryMb: null
peakMemoryMb: null
secondsToReady: null
parsingRate: null
parsingExact: false
retrievalRate: null
latencyP50Ms: null
strengths:
  - One container and a few hundred megabytes at idle — an order of magnitude lighter than the purpose-built platforms
  - The fastest path from nothing to a working knowledge base of anything measured
  - MIT licensed, with no restriction on commercial use or resale
limitations:
  - Ships wide open — the default deployment runs with authentication disabled, and the endpoint that mints a full-access API key answers without any credential at all
  - Model settings are written through one untyped environment endpoint, and a numeric value where it expects a string crashes the handler with a bare HTTP 500
  - Exposes no API listing a document's stored chunks, so parsing fidelity here can only be approximated through retrieval
  - Uploading a document does not attach it to a workspace; that is a separate call, and without it the document is never embedded
bestFor:
  - Small teams or single users who want a knowledge base running in minutes
  - Hosts where memory is the binding constraint
  - Anyone who needs a permissive licence
notFor:
  - Anything exposed to a network without putting authentication in front of it first
  - Buyers who need auditable visibility into how documents were chunked
---

## Deployment notes

The lightest deployment measured by a wide margin: one container, a few hundred
megabytes, ready in a couple of minutes. If the comparison were only about cost
to run, this would win it outright.

## The default security posture

Worth stating plainly because it is easy to miss: a fresh deployment reports
`RequiresAuth: false` and `MultiUserMode: false`, and
`POST /api/system/generate-api-key` returns a working key to an unauthenticated
caller. That is convenient for automation and dangerous for anything reachable
from a network. Put authentication in front of it before exposing the port.

## Why its parsing figure carries a tilde

There is no route that lists the chunks stored for a document, so the parsing
measurement is taken by sweeping retrieval with a wide top-N and collecting
what comes back. That can only under-report: a chunk retrieval never surfaces
is invisible to the measurement. A missing fact here means *not observed*, not
*dropped*.
