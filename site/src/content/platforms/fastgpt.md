---
platformId: fastgpt
name: FastGPT
verdict: >-
  Perfect parsing fidelity and strong retrieval, at a moderate memory cost
bestForShort: Documents where exactness matters
version: 4.15.8
title: FastGPT 4.15.8
description: >-
  A knowledge-base-first platform with a visual workflow builder, deployed and
  measured against the same corpus as every other platform here.
testedOn: 2026-08-16
lastReviewed: 2026-08-16
rawData: /data/fastgpt-run.json
license: FastGPT Open Source License
licenseAllowsSaaS: false
repoUrl: https://github.com/labring/FastGPT
docsUrl: https://doc.fastgpt.io/
containers: null
idleMemoryMb: null
peakMemoryMb: null
secondsToReady: null
parsingRate: null
parsingExact: true
retrievalRate: null
latencyP50Ms: null
strengths:
  - Fully scriptable — every step of setup, ingestion and retrieval is reachable over HTTP with no browser involved
  - A dedicated retrieval-only endpoint, which makes its search behaviour measurable independently of any language model
  - The lightest memory footprint of the three purpose-built platforms despite running the most containers
limitations:
  - The published compose file does not start unmodified — two required values ship empty and the failure surfaces as a generic environment-validation error rather than pointing at the file
  - Guidance in that file is written in Chinese even in the repository's `global` variant
  - Model setup spans two systems — a bundled gateway with its own token and its own database, plus a separate catalogue in FastGPT itself, and configuring one without the other fails at knowledge-base creation
  - Its model-activation endpoint returns success without persisting a partial update, so a client that trusts the response silently misconfigures the instance
  - The licence permits commercial use but prohibits offering the software as a service
bestFor:
  - Teams that want a knowledge base running quickly and will drive it from scripts rather than a UI
  - Deployments where memory is constrained but container count is not
notFor:
  - Anyone intending to resell it as a hosted service — the licence forbids it
  - Air-gapped setups that cannot tolerate a multi-service stack
---

## Deployment notes

The stack is larger than its reputation suggests: thirteen containers including
two separate Postgres instances, MongoDB, Redis and MinIO. Container count and
memory tell opposite stories here — it runs the most containers of any platform
measured and holds the least memory of the three purpose-built ones.

The first-start failure is worth calling out because it costs time in a way that
is hard to diagnose. `FE_DOMAIN` and the sandbox proxy URL both ship as empty
strings with a comment saying they must be filled in; leaving them produces a
crash loop whose error names the variable but not the file, and the comment
explaining it is in Chinese in the file served from the repository's `global`
directory.

## Getting a machine credential

Three calls, none of which need a browser: a pre-login request returns a
single-use anti-replay code, the login itself expects the password already
SHA-256 hashed by the caller, and a third call mints an API key. The documented
`ROOT_KEY` is not accepted by the dataset routes despite reaching them.
