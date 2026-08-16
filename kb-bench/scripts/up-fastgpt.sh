#!/usr/bin/env bash
# Deploy FastGPT from its official compose file and record what it cost.
#
# Timing starts before the image pull because that is the wait a real operator
# experiences on a clean host. The measurement is written as JSON for the
# harness to pick up rather than parsed back out of this log.
set -euo pipefail

DIR=/opt/bench/platforms/fastgpt
OUT=/opt/bench/results/fastgpt-deploy.json
cd "$DIR"

cp -f dc-upstream.yml docker-compose.yml

echo "=== validating merged compose ==="
docker compose config --services

START=$(date +%s)

echo "=== pulling + starting (this is the timed window) ==="
docker compose up -d

READY_AT=""
echo "=== waiting for HTTP on :3000 ==="
for i in $(seq 1 120); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/ || echo 000)
  if [ "$CODE" != "000" ] && [ "$CODE" != "502" ] && [ "$CODE" != "503" ]; then
    READY_AT=$(date +%s)
    echo "responding with HTTP $CODE after $((READY_AT - START))s"
    break
  fi
  sleep 5
done

if [ -z "$READY_AT" ]; then
  echo "NEVER BECAME READY - container states:"
  docker compose ps
  echo "--- app logs ---"
  docker compose logs --tail 60 fastgpt-app || true
  exit 1
fi

SECONDS_TO_READY=$((READY_AT - START))
CONTAINERS=$(docker compose ps -q | wc -l)
SERVICES=$(docker compose config --services | paste -sd, -)

echo "=== per-container footprint ==="
docker stats --no-stream --format '{{.Name}}|{{.MemUsage}}|{{.CPUPerc}}' $(docker compose ps -q)

python3 - "$SECONDS_TO_READY" "$CONTAINERS" "$SERVICES" > "$OUT" <<'PY'
import json, subprocess, sys

seconds_to_ready, containers, services = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]

ids = subprocess.run(["docker", "compose", "ps", "-q"], capture_output=True,
                     text=True, check=True).stdout.split()
per_container = []
if ids:
    raw = subprocess.run(
        ["docker", "stats", "--no-stream", "--format",
         "{{.Name}}|{{.MemUsage}}|{{.CPUPerc}}", *ids],
        capture_output=True, text=True, check=True).stdout
    for line in raw.splitlines():
        if line.count("|") == 2:
            name, mem, cpu = line.split("|")
            per_container.append({"name": name, "mem": mem.split("/")[0].strip(),
                                  "cpu": cpu.strip()})

print(json.dumps({
    "platform": "fastgpt",
    "seconds_to_ready": seconds_to_ready,
    "container_count": containers,
    "services": services.split(","),
    "per_container": per_container,
}, indent=2))
PY

echo "=== wrote $OUT ==="
cat "$OUT"
