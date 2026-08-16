#!/usr/bin/env bash
# Publish the built site to the shared Jasper host.
#
# This box already serves other production sites, so the deployment is additive:
# a new Nginx server block for this hostname only, and files under the account's
# own directory. Nothing existing is touched, and `nginx -t` gates the reload so
# a bad config cannot take the other sites down.
set -euo pipefail

HOST="jasper@47.237.253.189"
PORT=2222
KEY="${JASPER_KEY:-$HOME/.ssh/jasper-key}"
DOMAIN="knowledgebasebench.com"
TARGET="/opt/geo-jasper/knowledgebasebench"

SSH=(ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST")

echo "=== 1. build ==="
npx astro build

echo "=== 2. create target directory ==="
"${SSH[@]}" "mkdir -p $TARGET/public"

echo "=== 3. upload ==="
# tar over ssh rather than rsync: rsync is not present on a default Windows
# Git Bash, and this has to run from whichever machine did the build.
# The remote directory is emptied first so a page deleted locally does not
# linger on the server as a stale URL in the sitemap.
"${SSH[@]}" "rm -rf $TARGET/public && mkdir -p $TARGET/public"
tar -czf - -C dist . | "${SSH[@]}" "tar -xzf - -C $TARGET/public"

echo "=== 4. install the server block ==="
"${SSH[@]}" "sudo tee /etc/nginx/sites-available/$DOMAIN > /dev/null" <<NGINX
# knowledgebasebench.com — static site, added by deploy-jasper.sh.
# Scoped to this hostname so the other sites on this host are unaffected.
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN www.$DOMAIN;

    root $TARGET/public;
    index index.html;

    # Astro emits directories with index.html; serve those without a redirect
    # loop and fall back to a real 404 rather than the site's front page.
    location / {
        try_files \$uri \$uri/ \$uri/index.html =404;
    }

    # These are the files the site asks to be read by machines, so they must be
    # served as plain text rather than downloaded.
    location = /llms.txt { default_type text/plain; }
    location = /robots.txt { default_type text/plain; }

    # Raw results are the evidence behind every published figure; make them
    # cheap to fetch and explicitly cacheable.
    location /data/ {
        default_type application/json;
        add_header Cache-Control "public, max-age=3600";
    }

    location ~* \\.(css|js|svg|png|jpg|webp|woff2)\$ {
        add_header Cache-Control "public, max-age=604800";
    }

    access_log /var/log/nginx/$DOMAIN.access.log;
    error_log  /var/log/nginx/$DOMAIN.error.log;
}
NGINX

echo "=== 5. enable and reload ==="
"${SSH[@]}" "sudo ln -sf /etc/nginx/sites-available/$DOMAIN /etc/nginx/sites-enabled/$DOMAIN && sudo nginx -t && sudo systemctl reload nginx"

echo "=== 6. verify ==="
"${SSH[@]}" "curl -s -o /dev/null -w 'local HTTP %{http_code}\n' -H 'Host: $DOMAIN' http://127.0.0.1/"

echo
echo "Deployed. HTTPS still needs DNS pointing at this host, then:"
echo "  sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN"
