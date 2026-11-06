#!/bin/bash
# One-time (idempotent) server setup for the CadenceGuard API and frontend deploys.
#
# Run as root from a copy of this repo's deploy/ folder:
#   sudo bash deploy/server/bootstrap.sh --deploy-pubkey "ssh-ed25519 AAAA... github-actions"
#
# What it does:
#   * users: `cadenceguard` (runs the API, no login) and `cadence-deploy` (CI deploys, restricted key)
#   * directories under /opt/cadenceguard and /var/www/cadenceguard
#   * uv (pinned release, checksum verified) for Python 3.12 virtualenvs
#   * systemd unit, sudoers rule, release scripts
#   * /opt/cadenceguard/shared/.env  (created only if missing; includes a NEW read-only Influx token)
#   * the forced-command SSH key for CI
# It does NOT start the API (no code is deployed yet) and does NOT touch nginx.
set -euo pipefail

UV_VERSION="0.13.7"
DEPLOY_PUBKEY=""
OPERATOR_TOKEN_FILE=/etc/cadenceguard/influx-backup.token
DB_CREDS_FILE=/home/ubuntu/.cadenceguard-db
SITE_ORIGIN="https://cadenceguard.duckdns.org"

while [ $# -gt 0 ]; do
  case "$1" in
    --deploy-pubkey) DEPLOY_PUBKEY="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
[ -n "$DEPLOY_PUBKEY" ] || { echo "--deploy-pubkey is required" >&2; exit 2; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log() { echo "[bootstrap] $*"; }

# ---- users ---------------------------------------------------------------------------------
id cadenceguard > /dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin cadenceguard
id cadence-deploy > /dev/null 2>&1 || useradd --create-home --shell /bin/bash cadence-deploy
usermod -aG cadenceguard,systemd-journal cadence-deploy
passwd -l cadence-deploy > /dev/null 2>&1 || true
log "users ok"

# ---- directories ---------------------------------------------------------------------------
install -d -m 755 -o cadence-deploy -g cadenceguard /opt/cadenceguard /opt/cadenceguard/releases /opt/cadenceguard/bin
install -d -m 750 -o cadence-deploy -g cadenceguard /opt/cadenceguard/shared
install -d -m 755 -o cadence-deploy -g cadenceguard /opt/cadenceguard/python /opt/cadenceguard/.uv-cache
install -d -m 755 -o cadence-deploy -g cadence-deploy /var/www/cadenceguard /var/www/cadenceguard/releases
log "directories ok"

# ---- uv (pinned, checksum verified) ----------------------------------------------------------
if ! command -v uv > /dev/null 2>&1 || ! uv --version | grep -q "$UV_VERSION"; then
  tmp="$(mktemp -d)"
  base="https://github.com/astral-sh/uv/releases/download/${UV_VERSION}"
  file="uv-x86_64-unknown-linux-gnu.tar.gz"
  curl -fsSL -o "$tmp/$file" "$base/$file"
  curl -fsSL -o "$tmp/$file.sha256" "$base/$file.sha256"
  (cd "$tmp" && sha256sum -c "$file.sha256")
  tar -xzf "$tmp/$file" -C "$tmp"
  install -m 755 "$tmp"/uv-x86_64-unknown-linux-gnu/uv /usr/local/bin/uv
  install -m 755 "$tmp"/uv-x86_64-unknown-linux-gnu/uvx /usr/local/bin/uvx
  rm -rf "$tmp"
fi
log "uv: $(uv --version)"

# ---- release scripts, unit, sudoers ------------------------------------------------------------
for f in deploy-entry release-backend release-frontend cg-cli; do
  install -m 755 -o root -g root "$HERE/bin/$f" "/opt/cadenceguard/bin/$f"
done
install -m 644 "$HERE/cadenceguard-api.service" /etc/systemd/system/cadenceguard-api.service
install -m 644 "$HERE/cadenceguard-alerts.service" /etc/systemd/system/cadenceguard-alerts.service

cat > /etc/sudoers.d/cadenceguard-deploy << 'EOF'
cadence-deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart cadenceguard-api, /usr/bin/systemctl is-active cadenceguard-api, /usr/bin/systemctl restart cadenceguard-alerts, /usr/bin/systemctl is-active cadenceguard-alerts
EOF
chmod 440 /etc/sudoers.d/cadenceguard-deploy
visudo -cf /etc/sudoers.d/cadenceguard-deploy > /dev/null

systemctl daemon-reload
# The alert worker is only enabled here; the first release that contains it starts it.
systemctl enable cadenceguard-api cadenceguard-alerts > /dev/null 2>&1
log "scripts, unit and sudoers ok"

# ---- CI deploy key (forced command, nothing else allowed) --------------------------------------
install -d -m 700 -o cadence-deploy -g cadence-deploy /home/cadence-deploy/.ssh
printf 'restrict,command="/opt/cadenceguard/bin/deploy-entry" %s\n' "$DEPLOY_PUBKEY" > /home/cadence-deploy/.ssh/authorized_keys
chown cadence-deploy:cadence-deploy /home/cadence-deploy/.ssh/authorized_keys
chmod 600 /home/cadence-deploy/.ssh/authorized_keys
log "deploy key installed (forced command only)"

# ---- pgpass for the pre-migration dump -----------------------------------------------------------
if [ -f "$DB_CREDS_FILE" ]; then
  DB_PW="$(grep '^password=' "$DB_CREDS_FILE" | cut -d= -f2-)"
  printf '127.0.0.1:5432:cadenceguard:cadenceguard:%s\n' "$DB_PW" > /opt/cadenceguard/shared/.pgpass
  chown cadence-deploy:cadence-deploy /opt/cadenceguard/shared/.pgpass
  chmod 600 /opt/cadenceguard/shared/.pgpass
fi

# ---- production .env (created once; never overwritten) ---------------------------------------------
ENV_FILE=/opt/cadenceguard/shared/.env
if [ -f "$ENV_FILE" ]; then
  log ".env already exists, leaving it alone"
else
  [ -s "$OPERATOR_TOKEN_FILE" ] || { echo "missing $OPERATOR_TOKEN_FILE (needed once to mint the read-only token)" >&2; exit 1; }
  OP="$(tr -d '\r\n[:space:]' < "$OPERATOR_TOKEN_FILE")"
  HOST_URL=http://127.0.0.1:8086

  ids="$(influx bucket list --host "$HOST_URL" --token "$OP" --org cadenceguard --json | python3 -c '
import json, sys
want = {"pumps", "fused_features"}
print(" ".join(b["id"] for b in json.load(sys.stdin) if b["name"] in want))')"
  [ -n "$ids" ] || { echo "could not find the pumps / fused_features buckets" >&2; exit 1; }
  args=()
  for id in $ids; do args+=(--read-bucket "$id"); done

  READ_TOKEN="$(influx auth create --host "$HOST_URL" --token "$OP" --org cadenceguard \
      --description "cadenceguard-api read-only" "${args[@]}" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')"
  JWT_SECRET="$(openssl rand -hex 32)"
  DB_URL=""
  if [ -n "${DB_PW:-}" ]; then
    DB_URL="postgresql+psycopg://cadenceguard:${DB_PW}@127.0.0.1:5432/cadenceguard"
  fi

  umask 027
  cat > "$ENV_FILE" << EOF
# CadenceGuard production environment. Created by bootstrap.sh. Never commit this file.
INFLUX_URL=http://127.0.0.1:8086
INFLUX_ORG=cadenceguard
INFLUX_BUCKET=pumps
INFLUX_FUSED_BUCKET=fused_features
INFLUX_READ_TOKEN=${READ_TOKEN}

HOST=127.0.0.1
PORT=8000
CORS_ORIGINS=${SITE_ORIGIN}
SERVE_FRONTEND=false

DATABASE_URL=${DB_URL}
JWT_SECRET=${JWT_SECRET}
EOF
  chown cadence-deploy:cadenceguard "$ENV_FILE"
  chmod 640 "$ENV_FILE"
  log ".env created (read-only Influx token scoped to: $ids)"
fi

log "done"
