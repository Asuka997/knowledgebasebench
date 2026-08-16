---
platformId: openwebui
name: Open WebUI
verdict: >-
  Lightest platform that ingested everything, with thin knowledge controls
bestForShort: Chat first, retrieval second
version: 0.11.0
title: Open WebUI 0.11.0
description: >-
  A chat front-end that grew retrieval features, deployed and measured against
  the same corpus as every other platform here.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /data/openwebui-run.json
license: Open WebUI License (BSD-3-Clause with branding conditions)
licenseAllowsSaaS: true
repoUrl: https://github.com/open-webui/open-webui
docsUrl: https://docs.openwebui.com/
containers: null
idleMemoryMb: null
peakMemoryMb: null
secondsToReady: null
parsingRate: null
parsingExact: false
retrievalRate: null
latencyP50Ms: null
strengths:
  - A single container, second only to AnythingLLM on footprint
  - Signup returns a usable token immediately, making it the least ceremonious platform to automate
  - Strong chat experience if a knowledge base is a supporting feature rather than the point
limitations:
  - Retrieval is a feature of a chat product rather than the product, and the knowledge APIs are correspondingly thinner
  - Embedding configuration is global rather than per knowledge base, so every collection shares one model whether that suits it or not
  - Uploading a file and attaching it to a collection are separate steps, and attaching before text extraction finishes is rejected with a message about empty content rather than a retryable status
  - Signup is open by default and the first account silently becomes an administrator
  - Exposes no API listing a document's stored chunks, so parsing fidelity here can only be approximated through retrieval
bestFor:
  - Teams that primarily want a chat interface and will use retrieval occasionally
  - Deployments already standardised on Ollama
notFor:
  - Knowledge-base-first workloads where chunking and retrieval need tuning per collection
  - Anything exposed publicly without closing signup first
---

## Deployment notes

The upstream compose builds from a Dockerfile and bundles its own Ollama. For a
comparison where every platform must use the same embedding model, that is not
usable as published, so the compose here pins the released image and points at
the shared embedding service instead. The file says so at the top.

## Why its parsing figure carries a tilde

Like AnythingLLM, there is no route listing a document's stored chunks. The
parsing measurement is taken by sweeping retrieval, which can only
under-report — a missing fact means *not observed*, not *dropped*.
