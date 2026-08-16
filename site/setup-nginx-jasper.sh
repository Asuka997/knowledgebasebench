#!/usr/bin/env bash
# One-time server setup on the shared Jasper host: the server block and the
# certificate.
#
# Kept separate from deploying because certbot rewrites this file when it
# installs a certificate. A deploy script that regenerates the config would undo
# that on every push and take HTTPS down without any error appearing.
#
# Safe to re-run: it refuses to overwrite a config certbot has already touched.
set -euo pipefail

HOST="jasper@47.237.253.189"
PORT=2222
KEY="${JASPER_KEY:-$HOME/.ssh/jasper-key}"
DOMAIN="knowledgebasebench.com"
TARGET="/opt/geo-jasper/knowledgebasebench"
EMAIL="${CERTBOT_EMAIL:-zhengguangzhi@muyixing.com}"

SSH=(ssh -i "$KEY" -p "$PORT" -o BatchMode=yes "$HOST")

if "${SSH[@]}" "grep -q 'managed by Certbot' /etc/nginx/sites-available/$DOMAIN 2>/dev/null"; then
  echo "Certificate already installed for $DOMAIN — leaving the config alone."
  echo "Delete /etc/nginx/sites-available/$DOMAIN by hand first if you really"
  echo "want to regenerate it."
  exit 0
fi

echo "=== installing the server block ==="
"${SSH[@]}" "sudo tee /etc/nginx/sites-available/$DOMAIN > /dev/null" <<NGINX
# knowledgebasebench.com — static site.
# Scoped to this hostname so the other sites on this host are unaffected.
# certbot will add the TLS listener and redirect below; do not regenerate this
# file afterwards.
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN www.$DOMAIN;

    root $TARGET/public;
    index index.html;

    # Astro emits directories containing index.html; serve those without a
    # redirect loop and fall back to a real 404 rather than the front page.
    location / {
        try_files \$uri \$uri/ \$uri/index.html =404;
    }

    # Files the site asks to be read by machines, served as text rather than
    # offered as downloads.
    location = /llms.txt { default_type text/plain; }
    location = /robots.txt { default_type text/plain; }

    # Raw results are the evidence behind every published figure.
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

echo "=== enabling ==="
"${SSH[@]}" "sudo ln -sf /etc/nginx/sites-available/$DOMAIN /etc/nginx/sites-enabled/$DOMAIN && sudo nginx -t && sudo systemctl reload nginx"

echo "=== requesting a certificate ==="
"${SSH[@]}" "sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN \
  --non-interactive --agree-tos --email $EMAIL --redirect 2>&1 | tail -6"

echo "=== done ==="
