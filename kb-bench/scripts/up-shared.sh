#!/usr/bin/env bash
# Bring up the shared embedding service and verify it answers on the
# OpenAI-compatible route that every platform under test will call.
set -euo pipefail

EMBED_MODEL="${EMBED_MODEL:-bge-m3}"

cd /opt/bench/platforms/shared

echo "=== tearing down any previous shared stack ==="
docker compose down --remove-orphans 2>/dev/null || true

echo "=== starting shared stack ==="
docker compose up -d

echo "=== waiting for ollama ==="
for i in $(seq 1 30); do
  if curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "ollama up after ~$((i * 5))s"
    break
  fi
  sleep 5
done

if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "OLLAMA DID NOT START - recent logs:"
  docker logs --tail 40 kbbench-ollama
  exit 1
fi

echo "=== pulling embedding model: ${EMBED_MODEL} ==="
docker exec kbbench-ollama ollama pull "${EMBED_MODEL}"

echo "=== installed models ==="
docker exec kbbench-ollama ollama list

echo "=== OpenAI-compatible /v1/embeddings smoke test ==="
curl -sS -X POST http://localhost:11434/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d "{\"input\":\"retrieval augmented generation\",\"model\":\"${EMBED_MODEL}\"}" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); v=d["data"][0]["embedding"]; print("dims:", len(v)); print("first 5:", [round(x,5) for x in v[:5]])'

echo "=== throughput probe (32 chunks) ==="
python3 - "${EMBED_MODEL}" <<'PY'
import json, sys, time, urllib.request
model = sys.argv[1]
texts = [f"Segment {i}: " + ("lorem ipsum dolor sit amet " * 40) for i in range(32)]
body = json.dumps({"input": texts, "model": model}).encode()
req = urllib.request.Request(
    "http://localhost:11434/v1/embeddings",
    data=body,
    headers={"Content-Type": "application/json"},
)
start = time.time()
with urllib.request.urlopen(req, timeout=600) as resp:
    data = json.load(resp)
elapsed = time.time() - start
print(f"embedded {len(data['data'])} chunks in {elapsed:.1f}s "
      f"({len(data['data'])/elapsed:.1f} chunks/s)")
PY

echo "=== done ==="
