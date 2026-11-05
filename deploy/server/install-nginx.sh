#!/bin/bash
# Install the CadenceGuard nginx config safely: backup -> install -> nginx -t -> reload,
# restoring the backup automatically if the test fails.
#
#   sudo bash deploy/server/install-nginx.sh
#
# Also creates /etc/nginx/cadenceguard.htpasswd on first run with a random password, written to
# /home/ubuntu/.cadenceguard-dashboard-login (mode 600). It does not overwrite an existing one.
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # .../deploy
SITE=/etc/nginx/sites-available/cadence
LIMITS=/etc/nginx/conf.d/cadenceguard-limits.conf
SNIPPET=/etc/nginx/snippets/cadenceguard-headers.conf
HTPASSWD=/etc/nginx/cadenceguard.htpasswd
LOGIN_FILE=/home/ubuntu/.cadenceguard-dashboard-login
BACKUP_DIR=/var/backups/cadenceguard/nginx
TS="$(date -u +%Y%m%dT%H%M%SZ)"

# The live site must have something to serve before we point nginx at it.
[ -f /var/www/cadenceguard/current/index.html ] || { echo "no frontend deployed yet (/var/www/cadenceguard/current/index.html)" >&2; exit 1; }

install -d -m 700 "$BACKUP_DIR"
cp -a "$SITE" "$BACKUP_DIR/cadence.$TS"
[ -f "$LIMITS" ] && cp -a "$LIMITS" "$BACKUP_DIR/cadenceguard-limits.conf.$TS" || true
[ -f "$SNIPPET" ] && cp -a "$SNIPPET" "$BACKUP_DIR/cadenceguard-headers.conf.$TS" || true
echo "[install-nginx] backed up the current config to $BACKUP_DIR (*.$TS)"

if [ ! -f "$HTPASSWD" ]; then
  PW="$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-20)"
  printf 'cadence:%s\n' "$(openssl passwd -apr1 "$PW")" > "$HTPASSWD"
  chown root:www-data "$HTPASSWD"
  chmod 640 "$HTPASSWD"
  umask 077
  printf 'user=cadence\npassword=%s\n' "$PW" > "$LOGIN_FILE"
  chown ubuntu:ubuntu "$LOGIN_FILE"
  echo "[install-nginx] created dashboard login (user 'cadence'); password is in $LOGIN_FILE"
fi

install -m 644 "$HERE/nginx/snippets/cadenceguard-headers.conf" "$SNIPPET"
install -m 644 "$HERE/nginx/conf.d/cadenceguard-limits.conf" "$LIMITS"
install -m 644 "$HERE/nginx/cadenceguard.conf" "$SITE"

if nginx -t; then
  systemctl reload nginx
  echo "[install-nginx] nginx reloaded with the new config"
else
  echo "[install-nginx] nginx -t FAILED, restoring the previous config" >&2
  cp -a "$BACKUP_DIR/cadence.$TS" "$SITE"
  [ -f "$BACKUP_DIR/cadenceguard-limits.conf.$TS" ] && cp -a "$BACKUP_DIR/cadenceguard-limits.conf.$TS" "$LIMITS" || rm -f "$LIMITS"
  [ -f "$BACKUP_DIR/cadenceguard-headers.conf.$TS" ] && cp -a "$BACKUP_DIR/cadenceguard-headers.conf.$TS" "$SNIPPET" || rm -f "$SNIPPET"
  nginx -t
  exit 1
fi
