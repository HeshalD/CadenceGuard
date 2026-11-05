#!/bin/bash
# Server hardening for the CadenceGuard EC2 box. Run as root from a copy of deploy/.
# Each step is idempotent and can be run on its own:
#
#   sudo bash deploy/server/harden.sh influx                 bind InfluxDB to 127.0.0.1
#   sudo bash deploy/server/harden.sh ufw                    firewall: 22, 80, 443, 8883 only
#   sudo bash deploy/server/harden.sh ufw-confirm            cancel the 5 minute auto-disable
#   sudo bash deploy/server/harden.sh fail2ban --ignore-ip <your public IP> [--ignore-ip ...]
#   sudo bash deploy/server/harden.sh housekeeping           journald cap, logrotate, auto security updates
#   sudo bash deploy/server/harden.sh watchdog               per-minute health watchdog (systemd timer)
#   sudo bash deploy/server/harden.sh status                 show the resulting state
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
CFG_BACKUP=/var/backups/cadenceguard/config
log() { echo "[harden] $*"; }

step="${1:-}"; shift || true

case "$step" in

influx)
  CFG=/etc/influxdb/config.toml
  install -d -m 700 "$CFG_BACKUP"
  cp -a "$CFG" "$CFG_BACKUP/influxdb-config.toml.$TS"
  if grep -q '^http-bind-address' "$CFG"; then
    sed -i 's|^http-bind-address.*|http-bind-address = "127.0.0.1:8086"|' "$CFG"
  else
    printf '\n# Only local clients (Telegraf, the API, SSH tunnels) may connect.\nhttp-bind-address = "127.0.0.1:8086"\n' >> "$CFG"
  fi
  systemctl restart influxdb
  for _ in $(seq 1 30); do curl -fsS -m 2 http://127.0.0.1:8086/health > /dev/null 2>&1 && break; sleep 1; done
  curl -fsS -m 3 http://127.0.0.1:8086/health > /dev/null || { echo "influx did not come back, restoring config" >&2; cp -a "$CFG_BACKUP/influxdb-config.toml.$TS" "$CFG"; systemctl restart influxdb; exit 1; }
  ss -tlnp | grep ':8086' || true
  if ss -tln | awk '{print $4}' | grep -qE '^(\*|0\.0\.0\.0|\[::\]):8086$'; then
    echo "WARNING: influx is still listening on all interfaces; the config path may differ" >&2; exit 1
  fi
  log "influx now listens on 127.0.0.1:8086 only (old config saved as $CFG_BACKUP/influxdb-config.toml.$TS)"
  ;;

ufw)
  # Safety net first: if you cannot log in again and run `ufw-confirm`, ufw switches itself off in 5 min.
  systemctl stop cg-ufw-revert.timer cg-ufw-revert.service 2> /dev/null || true
  systemd-run --quiet --unit=cg-ufw-revert --on-active=300 /usr/sbin/ufw disable
  ufw default deny incoming > /dev/null
  ufw default allow outgoing > /dev/null
  ufw allow 22/tcp comment 'ssh' > /dev/null
  ufw allow 80/tcp comment 'http (redirect)' > /dev/null
  ufw allow 443/tcp comment 'https' > /dev/null
  ufw allow 8883/tcp comment 'mosquitto tls' > /dev/null
  ufw --force enable > /dev/null
  ufw status verbose
  log "ufw is ON. Open a NEW ssh session to check you can still get in, then run: harden.sh ufw-confirm"
  log "(otherwise ufw turns itself off again in 5 minutes)"
  ;;

ufw-confirm)
  systemctl stop cg-ufw-revert.timer 2> /dev/null || true
  systemctl reset-failed 2> /dev/null || true
  systemctl is-active --quiet cg-ufw-revert.timer && { echo "could not cancel the revert timer" >&2; exit 1; }
  ufw status | head -1
  log "auto-disable cancelled; ufw stays on"
  ;;

fail2ban)
  ignore="127.0.0.1/8 ::1"
  while [ $# -gt 0 ]; do
    case "$1" in
      --ignore-ip) ignore="$ignore $2"; shift 2 ;;
      *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
  done
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
  apt-get install -y -qq fail2ban > /tmp/fail2ban-install.log 2>&1 || { tail -15 /tmp/fail2ban-install.log; exit 1; }
  cat > /etc/fail2ban/jail.d/cadenceguard.local << EOF
# Managed by deploy/server/harden.sh
[DEFAULT]
ignoreip = $ignore
bantime  = 1h
findtime = 10m
maxretry = 5

[sshd]
enabled  = true
backend  = systemd
maxretry = 4

# Repeated wrong dashboard passwords.
[nginx-http-auth]
enabled  = true
port     = http,https
logpath  = /var/log/nginx/error.log
EOF
  fail2ban-client -t > /dev/null
  systemctl enable --now fail2ban > /dev/null 2>&1
  systemctl restart fail2ban
  sleep 2
  fail2ban-client status
  log "fail2ban active; never-banned addresses: $ignore"
  ;;

housekeeping)
  install -d /etc/systemd/journald.conf.d
  install -m 644 "$HERE/hardening/journald-cadenceguard.conf" /etc/systemd/journald.conf.d/cadenceguard.conf
  systemctl restart systemd-journald
  install -m 644 "$HERE/hardening/logrotate-cadenceguard" /etc/logrotate.d/cadenceguard
  logrotate -d /etc/logrotate.d/cadenceguard > /dev/null 2>&1 || { echo "logrotate config invalid" >&2; exit 1; }
  # Security updates install themselves; the box is never rebooted automatically.
  cat > /etc/apt/apt.conf.d/52cadenceguard-unattended << 'EOF'
Unattended-Upgrade::Automatic-Reboot "false";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
EOF
  systemctl enable --now unattended-upgrades > /dev/null 2>&1 || true
  log "journald capped at 200M, backup log rotated weekly, security updates automatic (no auto-reboot)"
  [ -f /var/run/reboot-required ] && log "NOTE: a reboot is pending (reboot-required exists)"
  ;;

watchdog)
  install -m 755 "$HERE/hardening/cadenceguard-healthcheck" /usr/local/bin/cadenceguard-healthcheck
  install -m 644 "$HERE/hardening/cadenceguard-healthcheck.service" /etc/systemd/system/cadenceguard-healthcheck.service
  install -m 644 "$HERE/hardening/cadenceguard-healthcheck.timer" /etc/systemd/system/cadenceguard-healthcheck.timer
  systemctl daemon-reload
  systemctl enable --now cadenceguard-healthcheck.timer > /dev/null 2>&1
  /usr/local/bin/cadenceguard-healthcheck
  systemctl list-timers cadenceguard-healthcheck.timer --no-pager | head -3
  log "watchdog installed (every minute). Problems are logged under: journalctl -t cadenceguard-health"
  ;;

status)
  echo "--- listening"; ss -tlnp | awk 'NR==1 || /LISTEN/' | awk '{print $4}' | sort -u | column -c 100
  echo "--- ufw"; ufw status | head -12
  echo "--- fail2ban"; fail2ban-client status 2> /dev/null || echo "not running"
  echo "--- timers"; systemctl list-timers --no-pager 2> /dev/null | grep -E "healthcheck|NEXT" || true
  echo "--- unattended-upgrades"; systemctl is-enabled unattended-upgrades 2> /dev/null || true
  ;;

*)
  sed -n '2,13p' "${BASH_SOURCE[0]}"
  exit 2
  ;;
esac
