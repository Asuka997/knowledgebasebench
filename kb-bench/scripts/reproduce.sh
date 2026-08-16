#!/usr/bin/env bash
# One-command reproduction of the whole benchmark.
#
# Everything the run needs is fetched from public sources, so a fresh host with
# Docker and an API key can rebuild the corpus and re-measure every platform.
set -euo pipefail

: "${KBBENCH_CHAT_API_KEY:?export KBBENCH_CHAT_API_KEY first (used only to phrase questions)}"

ROOT="${KBBENCH_ROOT:-/opt/bench}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== 0. host ==="
free -g | sed -n 2p
df -h / | tail -1
docker --version

echo "=== 1. layout ==="
mkdir -p "$ROOT"/{corpus,results,platforms,harness}
cp -r "$HERE/harness/." "$ROOT/harness/"
for p in fastgpt dify ragflow anythingllm openwebui flowise; do
  mkdir -p "$ROOT/platforms/$p"
  cp -r "$HERE/platforms/$p/." "$ROOT/platforms/$p/" 2>/dev/null || true
done
mkdir -p "$ROOT/platforms/shared"
cp "$HERE/platforms/shared/docker-compose.yml" "$ROOT/platforms/shared/"

echo "=== 2. shared embedding service ==="
bash "$HERE/scripts/up-shared.sh"

echo "=== 3. fetch upstream compose files ==="
bash "$HERE/scripts/fetch-upstream.sh"

echo "=== 4. rebuild the exact corpus the published run used ==="
# Discovering fresh documents would fetch whatever arXiv published most
# recently, giving a different corpus and numbers that cannot be compared
# with the published ones. The manifest pins every source URL.
if [ -f "$HERE/corpus/manifest.json" ]; then
  cp "$HERE/corpus/manifest.json" "$HERE/corpus/queries.json" "$ROOT/corpus/"
  python3 "$ROOT/harness/build_corpus.py" --from-manifest "$ROOT/corpus/manifest.json"
else
  echo "no manifest found; discovering a new corpus instead"
  python3 "$ROOT/harness/build_corpus.py" --arxiv 25 --sec 15
  python3 "$ROOT/harness/build_queries.py" --per-document 2 --multi-hop 1
  python3 "$ROOT/harness/apply_corpus_cap.py" --cap-kb 1300 --per-type 5
fi

echo "=== 5. run every platform ==="
python3 -u "$ROOT/harness/run_benchmark.py" --top-k 5 --index-timeout 1200

echo "=== 6. summarise ==="
python3 "$ROOT/harness/summarise.py"

echo "=== done: raw results in $ROOT/results ==="
