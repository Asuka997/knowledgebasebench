#!/usr/bin/env bash
# Deploy one platform and record what it cost, identically for every platform.
#
# Usage: deploy.sh <platform> <ready-url> [ready-timeout-seconds]
#
# Timing starts before the image pull because that is the wait a real operator
# experiences on a clean host. Readiness means the platform answered an HTTP
# request on its own front door — not that Docker reported the containers up,
# which several of these stacks do well before they can serve anything.
set -euo pipefail

PLATFORM="${1:?usage: deploy.sh <platform> <ready-url> [timeout]}"
READY_URL="${2:?usage: deploy.sh <platform> <ready-url> [timeout]}"
READY_TIMEOUT="${3:-900}"

DIR="/opt/bench/platforms/${PLATFORM}"
OUT="/opt/bench/results/${PLATFORM}-deploy.json"
cd "$DIR"

echo "=== ${PLATFORM}: services in merged compose ==="
docker compose config --services | paste -sd, -

START=$(date +%s)

echo "=== pulling + starting (timed window) ==="
docker compose up -d

READY_AT=""
DEADLINE=$((START + READY_TIMEOUT))
echo "=== waiting for ${READY_URL} ==="
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  # curl writes the code to stdout AND exits non-zero when it cannot connect,
  # so a `|| echo 000` fallback would concatenate two values and produce a
  # string that matches nothing — silently reporting a dead stack as ready.
  CODE=$(curl -s -o /dev/null -m 10 -w "%{http_code}" "$READY_URL" 2>/dev/null) || CODE=""
  [ -z "$CODE" ] && CODE=000
  case "$CODE" in
    000|502|503|504) ;;
    *) READY_AT=$(date +%s); echo "responding HTTP ${CODE} after $((READY_AT - START))s"; break ;;
  esac
  sleep 5
done

if [ -z "$READY_AT" ]; then
  echo "NEVER BECAME READY after ${READY_TIMEOUT}s"
  docker compose ps
  echo "--- recent logs ---"
  docker compose logs --tail 60 2>&1 | tail -80
  exit 1
fi

echo "=== settling for 60s before sampling idle footprint ==="
sleep 60

python3 - "$PLATFORM" "$((READY_AT - START))" > "$OUT" <<'PY'
import json, subprocess, sys

platform, seconds_to_ready = sys.argv[1], int(sys.argv[2])


def sh(args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


ids = sh(["docker", "compose", "ps", "-q"]).split()
services = [s for s in sh(["docker", "compose", "config", "--services"]).split() if s]

per_container = []
total_mb = 0.0
if ids:
    raw = sh(["docker", "stats", "--no-stream", "--format",
              "{{.Name}}|{{.MemUsage}}|{{.CPUPerc}}", *ids])
    for line in raw.splitlines():
        if line.count("|") != 2:
            continue
        name, mem, cpu = line.split("|")
        used = mem.split("/")[0].strip()
        per_container.append({"name": name, "mem": used, "cpu": cpu.strip()})
        value, unit = used[:-3], used[-3:].lower()
        try:
            number = float(value)
        except ValueError:
            continue
        total_mb += number * {"kib": 1 / 1024, "mib": 1.0, "gib": 1024.0}.get(unit, 0.0)

images = sh(["docker", "compose", "images", "--format", "json"])
image_names = set()
for line in images.splitlines():
    try:
        row = json.loads(line)
    except json.JSONDecodeError:
        continue
    for entry in (row if isinstance(row, list) else [row]):
        if isinstance(entry, dict) and entry.get("Repository"):
            image_names.add(f"{entry.get('Repository')}:{entry.get('Tag')}")

print(json.dumps({
    "platform": platform,
    "seconds_to_ready": seconds_to_ready,
    "running_containers": len(ids),
    "declared_services": len(services),
    "idle_mem_mb": round(total_mb, 1),
    "images": sorted(image_names),
    "per_container": sorted(per_container, key=lambda r: r["name"]),
}, indent=2))
PY

echo "=== wrote ${OUT} ==="
python3 -c "
import json,sys
d=json.load(open('${OUT}'))
print(f\"  ready in      {d['seconds_to_ready']}s\")
print(f\"  containers    {d['running_containers']} running / {d['declared_services']} declared\")
print(f\"  idle memory   {d['idle_mem_mb']} MB\")
print(f\"  images        {len(d['images'])}\")
"
