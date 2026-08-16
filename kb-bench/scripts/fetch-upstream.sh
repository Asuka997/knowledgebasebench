#!/usr/bin/env bash
# Fetch each platform's own deployment files at the pinned version.
#
# Versions are pinned rather than tracking latest so a re-run measures the same
# software the published numbers came from. Two platforms need their whole
# docker directory, not just a compose file, because the compose references
# configuration that lives beside it.
set -euo pipefail

ROOT="${KBBENCH_ROOT:-/opt/bench}"
P="$ROOT/platforms"

FASTGPT_VERSION="v4.15"
DIFY_VERSION="1.16.1"
RAGFLOW_VERSION="v0.26.4"

echo "--- FastGPT ${FASTGPT_VERSION} (single self-contained compose) ---"
mkdir -p "$P/fastgpt"
curl -fsSL -o "$P/fastgpt/dc-upstream.yml" \
  "https://raw.githubusercontent.com/labring/FastGPT/main/document/public/deploy/docker/${FASTGPT_VERSION}/global/docker-compose.pg.yml"
# The published file ships two required values empty and the app refuses to
# start until both are filled in, reporting only a generic env-validation error.
sed -i "s|^x-fe-domain: &x-fe-domain .*|x-fe-domain: \&x-fe-domain 'http://localhost:3000'|" \
  "$P/fastgpt/dc-upstream.yml"
sed -i "s|^x-agent-sandbox-proxy-url: &x-agent-sandbox-proxy-url .*|x-agent-sandbox-proxy-url: \&x-agent-sandbox-proxy-url 'ws://localhost:3006'|" \
  "$P/fastgpt/dc-upstream.yml"
cp -f "$P/fastgpt/dc-upstream.yml" "$P/fastgpt/docker-compose.yml"

echo "--- Dify ${DIFY_VERSION} (whole docker directory) ---"
mkdir -p "$P/dify"
curl -fsSL "https://github.com/langgenius/dify/archive/refs/tags/${DIFY_VERSION}.tar.gz" \
  -o /tmp/dify.tgz
OVERRIDE=$(mktemp)
cp "$P/dify/docker-compose.override.yaml" "$OVERRIDE" 2>/dev/null || true
tar xzf /tmp/dify.tgz --strip-components=2 -C "$P/dify" "dify-${DIFY_VERSION}/docker"
[ -s "$OVERRIDE" ] && cp "$OVERRIDE" "$P/dify/docker-compose.override.yaml"
cp -f "$P/dify/.env.example" "$P/dify/.env"
# Left empty the key is auto-generated per process, which breaks login on a
# multi-container deployment.
KEY=$(openssl rand -base64 42)
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${KEY}|" "$P/dify/.env"

echo "--- RAGFlow ${RAGFLOW_VERSION} (whole docker directory) ---"
mkdir -p "$P/ragflow"
curl -fsSL "https://github.com/infiniflow/ragflow/archive/refs/tags/${RAGFLOW_VERSION}.tar.gz" \
  -o /tmp/ragflow.tgz
OVERRIDE=$(mktemp)
cp "$P/ragflow/docker-compose.override.yml" "$OVERRIDE" 2>/dev/null || true
tar xzf /tmp/ragflow.tgz --strip-components=2 -C "$P/ragflow" \
  "ragflow-${RAGFLOW_VERSION#v}/docker"
[ -s "$OVERRIDE" ] && cp "$OVERRIDE" "$P/ragflow/docker-compose.override.yml"

echo "--- AnythingLLM / Open WebUI / Flowise ---"
echo "    compose files are authored here rather than taken upstream;"
echo "    each file explains why in a comment at the top."

echo "--- done ---"
