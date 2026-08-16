#!/usr/bin/env bash
# Publish the built site to the shared Jasper host.
#
# This syncs files and nothing else. It deliberately does not touch the Nginx
# configuration: certbot edits that file when it installs a certificate, and an
# earlier version of this script rewrote it on every deploy, silently removing
# the HTTPS server block and leaving port 443 with no match. Server setup lives
# in setup-nginx-jasper.sh and is run once.
set -euo pipefail

HOST="jasper@47.237.253.189"
PORT=2222
KEY="${JASPER_KEY:-$HOME/.ssh/jasper-key}"
DOMAIN="knowledgebasebench.com"
TARGET="/opt/geo-jasper/knowledgebasebench"

SSH=(ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST")

echo "=== 1. build ==="
npx astro build

echo "=== 2. check the server block is installed ==="
if ! "${SSH[@]}" "test -f /etc/nginx/sites-enabled/$DOMAIN"; then
  echo "!! no server block for $DOMAIN — run setup-nginx-jasper.sh first"
  exit 1
fi

echo "=== 3. upload ==="
# tar over ssh rather than rsync: rsync is not present on a default Windows
# Git Bash, and this has to run from whichever machine did the build.
# The directory is emptied first so a page deleted locally does not linger on
# the server as a stale URL still listed in the sitemap.
"${SSH[@]}" "rm -rf $TARGET/public && mkdir -p $TARGET/public"
tar -czf - -C dist . | "${SSH[@]}" "tar -xzf - -C $TARGET/public"

echo "=== 4. verify over HTTPS ==="
"${SSH[@]}" "curl -s -o /dev/null -m 15 -w 'https local: %{http_code}\n' \
  --resolve $DOMAIN:443:127.0.0.1 https://$DOMAIN/"

echo "=== 5. confirm the other sites on this host are unaffected ==="
"${SSH[@]}" "for h in geocomparehub.com tools.xstrastar.ai; do \
  printf '  %s ' \"\$h\"; \
  curl -s -o /dev/null -m 15 -w '%{http_code}\n' -H \"Host: \$h\" http://127.0.0.1/; \
done"

echo "=== deployed ==="
