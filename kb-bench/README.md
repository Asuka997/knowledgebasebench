# kb-bench

A reproducible benchmark for self-hosted AI knowledge base platforms.

Every platform is deployed from its own published image, pointed at the same
embedding model, fed the same documents, and asked the same questions. Scoring
is deterministic — no language model judges any result — so anyone can re-run
this and check the numbers.

## Why this exists

Comparisons of these products are almost entirely written from vendor
documentation. This one is written from deployments: each platform is installed
on a clean host, driven through its own public API, and measured.

That turns up things documentation does not mention. Some of it is unflattering
to platforms we might have expected to do well, and it is reported anyway —
a comparison that only ever confirms expectations is not worth running.

## What is measured

| Dimension | How | Model involved |
|---|---|---|
| Deploy cost | Time from `compose up` to first served request, image pull included | none |
| Footprint | Container count, and memory sampled every 5s during ingestion | none |
| Parsing fidelity | Whether facts planted in source documents survive into the chunks the platform stored | none |
| Retrieval accuracy | Whether the platform's own retrieval returns context containing the correct fact | none |
| Latency | p50 / p95 over the query set | none |

**Nothing is scored by a language model.** A model is used in exactly one
place: phrasing a natural question around a fact that was already extracted
from the source document deterministically. It never decides what the answer
is and never judges a response. If it phrases a question badly, the question
is simply harder for everyone equally; it cannot mark a wrong answer right.

## Platforms

| Platform | Version tested | Status |
|---|---|---|
| FastGPT | 4.15.8 | full run |
| Dify | 1.16.1 | full run |
| RAGFlow | 0.26.4 | full run |
| AnythingLLM | 1.16.0 | full run |
| Open WebUI | 0.11.0 | full run |
| Flowise | 3.0.6 | deployment metrics only — see below |

Flowise is measured for deployment only, for two reasons that are findings in
their own right. Its current published image (`3.1.4`, also tagged `latest` at
time of testing) does not start: a clean container using the project's own
quickstart command crashes with `TypeError: this.db.exec is not a function`.
And in the open-source build there is no way to obtain an API credential
without the browser UI, so the knowledge-base API cannot be driven
programmatically at all.

## Controls

- **One embedding model for everyone.** `bge-m3`, served locally through
  Ollama. Retrieval differences therefore reflect each platform's chunking and
  ranking, not a difference in embeddings.
- **One host, one platform at a time.** Stacks are run serially. Memory
  measured while five other stacks compete for the same machine measures the
  machine.
- **Published images, official compose files** wherever upstream provides one
  that starts. Where the harness authored a compose file instead, the file says
  why in a comment at the top.
- **Timing includes the image pull**, because that is the wait an operator
  actually experiences on a clean host.

## Corpus

23 public documents — arXiv papers, SEC filings, US tax forms — listed with
their source URLs in `corpus/manifest.json`. Nothing is written for the test:
synthetic documents are too uniform to separate one parser from another, and a
reader cannot verify them.

Documents above 1.5 MB are excluded. Those were large SEC HTML filings whose
bulk is markup rather than content; one 11 MB filing produces more chunks than
forty other documents combined, and leaving them in would have made the whole
run a measurement of four outliers. The full uncapped manifest is preserved
next to the capped one.

Each document carries **probe markers**: strings verified to occur exactly once
in it. Parsing is scored by searching for those strings in the chunks the
platform stored. A document that yields no unambiguous marker is dropped rather
than scored on guesswork.

## Reproducing

Requirements: a Linux host with Docker, roughly 32 GB RAM and 100 GB disk, and
an API key for a chat model (used only to phrase questions).

```bash
export KBBENCH_CHAT_API_KEY=...      # only used to write questions
bash scripts/reproduce.sh
```

That will start the shared embedding service, build the corpus from its public
sources, generate the query set, and run every platform in turn. Expect several
hours; embedding on CPU is the bottleneck.

To run a single platform:

```bash
python3 harness/run_benchmark.py --platforms fastgpt
```

## Output

Raw, per-item results land in `results/`:

- `<platform>-deploy.json` — deploy timing, container count, per-container memory
- `<platform>-run.json` — per-document ingestion outcome, per-marker parsing
  result, per-query retrieval result, latency percentiles, resource samples

Aggregates are computed from those rows rather than stored, so a published
score can always be traced to the measurement behind it and recomputed by
someone who disagrees with the weighting.

Failures are recorded, never dropped. A document that would not ingest and a
query that errored both appear in the output — a platform that failed on half
the corpus should not read like one that handled it.

## Limitations

- **CPU-only embedding.** Throughput, not quality, is affected. Every platform
  is equally affected.
- **Two platforms expose no chunk listing.** AnythingLLM and Open WebUI have no
  API that lists a document's stored chunks, so their parsing score is
  approximated by exhaustive retrieval and is flagged as approximate. A missing
  marker for those two means "not observed", not "definitely dropped".
- **One run per platform.** Latency figures are indicative, not rigorous.
- **A single host configuration.** Results may differ on other hardware; the
  spec is recorded in the run manifest.

## Licence

MIT. See `LICENSE`.
