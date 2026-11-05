# CadenceGuard infrastructure reference

Status as of **2026-11-05** (updated after the first deployment). This records what exists on the
server today, how to reach it, how the backups work, and what is still to do. How releases are
deployed is in [deployment.md](deployment.md). It contains no passwords or tokens. Secrets live on the
server (locations are listed below) and nowhere in git.

---

## 1. Big picture

```
ESP32 (A1 / A2)
   │  MQTT over TLS
   ▼
AWS IoT Core (ap-south-1)
   │  Telegraf subscribes: nwsdb/badulla/+/a1/telemetry, nwsdb/badulla/+/a2/telemetry
   ▼
EC2 (ap-south-1b)  ─────────────────────────────────────────────────────────────
   Telegraf ──▶ InfluxDB 2.9.1   bucket `pumps`, org `cadenceguard`   (telemetry, ML outputs)
                PostgreSQL 18.6  database `cadenceguard`              (users, alerts, notifications...)
   nginx  :443  https://cadenceguard.duckdns.org  (Let's Encrypt cert, managed by certbot)
   Mosquitto    :8883 (TLS) and 127.0.0.1:9001 (WebSocket, proxied by nginx at /mqtt)
   ──────────────────────────────────────────────────────────────────────────────
   Nightly backups ──▶ local disk + S3 bucket `cadenceguard-backups`
```

**Data split (design decision):**

| Store | Holds |
|---|---|
| InfluxDB | Telemetry and ML outputs (time series) |
| PostgreSQL | Users, roles, pump metadata, alert rules, alert events, notifications, preferences, audit log |

Sensor charts come from Influx. Operational charts (alerts per day, response times) come from Postgres.

---

## 2. The server

| Item | Value |
|---|---|
| Public IP | `13.232.55.68` |
| Instance | `i-01890f953f7c14ef7`, type **t3.small** (2 vCPU, ~1.9 GB RAM, 2 GB swap) |
| Region / AZ | `ap-south-1` / `ap-south-1b` |
| OS | Ubuntu 26.04 LTS |
| Disk | 19 GB root volume (~13 GB free at last check) |
| Domain | `cadenceguard.duckdns.org` (DuckDNS, free) |
| SSH key | `~/.ssh/cadenceguard-key.pem`, user `ubuntu`, passwordless `sudo` |
| Other OS user | `compb` (unknown owner, **not yet identified**) |

**Installed and running (all systemd services, no Docker):**
`influxdb`, `postgresql`, `mosquitto`, `telegraf`, `nginx`, `cron`, and **`cadenceguard-api`** (the
FastAPI backend, `127.0.0.1:8000`).

**Not installed:** Docker, Node.js. System Python is 3.14.4; the API uses a `uv`-managed Python 3.12
under `/opt/cadenceguard/python`. `uv` 0.13.7 (`/usr/local/bin/uv`) and `awscli` 2.31.35 were
installed for deployment and the S3 backups.

**Users:** `ubuntu` (admin, your SSH key), `cadence-deploy` (CI deploys only, restricted forced-command
key, no password), `cadenceguard` (runs the API, no login), `compb` (unknown owner).

**Rough memory use** (idle): about 680 MB used of 1.9 GB. Plan for the API (~150 MB), an alert
worker (~100 MB) and any ML worker on top of that. The C models will probably need a bigger or a
second instance.

### Connecting

```powershell
# Plain shell
ssh -i "$HOME\.ssh\cadenceguard-key.pem" ubuntu@13.232.55.68

# InfluxDB UI/API on http://localhost:8086
ssh -i "$HOME\.ssh\cadenceguard-key.pem" -N -L 8086:localhost:8086 ubuntu@13.232.55.68
```

For Postgres use pgAdmin's built-in SSH tunnel (section 3), or a terminal tunnel:

```powershell
ssh -i "$HOME\.ssh\cadenceguard-key.pem" -N -L 5433:localhost:5432 ubuntu@13.232.55.68
# then connect any client to localhost:5433
```

### nginx today

Config source of truth: `deploy/nginx/cadenceguard.conf` (installed as
`/etc/nginx/sites-available/cadence`, with `snippets/cadenceguard-headers.conf` and
`conf.d/cadenceguard-limits.conf`). Previous configs are saved in `/var/backups/cadenceguard/nginx/`.

| Path | Goes to | Auth |
|---|---|---|
| `/` | React build in `/var/www/cadenceguard/current` (SPA fallback to `index.html`) | Basic Auth |
| `/api/` | FastAPI `127.0.0.1:8000`, rate limited to 30 req/s per IP | Basic Auth |
| `/api/v1/realtime/` | same, no buffering, 1 h timeout (SSE/WebSocket ready) | Basic Auth |
| `/health` | FastAPI liveness probe | open |
| `/mqtt` | Mosquitto WebSocket `127.0.0.1:9001` | none (broker auth) |
| `/legacy/` | the previous live page, from `/var/www/cadence/` | open |

Dashboard login: user `cadence`, password in `~/.cadenceguard-dashboard-login` on the server.
**`/legacy/` embeds the MQTT username/password in its JavaScript and is public**, so treat those MQTT
credentials as exposed (see section 8).

---

## 3. PostgreSQL

| Item | Value |
|---|---|
| Version | PostgreSQL 18.6 (Ubuntu package), cluster `18/main` |
| Listens on | `127.0.0.1:5432` only, **not reachable from the internet** |
| Database / role | both named `cadenceguard` |
| Password | random, stored on the server in `~/.cadenceguard-db` (mode 600, user `ubuntu`) |
| Tuning file | `/etc/postgresql/18/main/conf.d/cadenceguard.conf` |
| Tables | **none yet.** They arrive through Alembic migrations |

Tuning applied for a shared 2 GB host: `max_connections=20`, `shared_buffers=128MB`,
`effective_cache_size=512MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, `wal_compression=on`,
`log_min_duration_statement=500`.

**Read the password:**

```powershell
ssh -i "$HOME\.ssh\cadenceguard-key.pem" ubuntu@13.232.55.68 "cat ~/.cadenceguard-db"
```

**pgAdmin 4 (Register → Server):**

| Tab | Field | Value |
|---|---|---|
| Connection | Host / Port | `127.0.0.1` / `5432` (this is resolved from the server's side) |
| Connection | Maintenance database / Username | `cadenceguard` / `cadenceguard` |
| SSH Tunnel | Use tunneling | Yes: host `13.232.55.68`, port `22`, user `ubuntu`, identity file = the `.pem` |

**App connection string** (goes in the server's `.env`, never in git):

```
DATABASE_URL=postgresql+psycopg://cadenceguard:<password>@127.0.0.1:5432/cadenceguard
```

Moving to RDS later means changing this one value plus a dump and restore.

---

## 4. InfluxDB

| Item | Value |
|---|---|
| Version | 2.9.1, systemd service `influxdb` |
| Org / main bucket | `cadenceguard` / `pumps` (also `fused_features` for B-Fusion output) |
| Written by | Telegraf, which reaches Influx at `http://127.0.0.1:8086` |
| Data size | ~3.7 MB on disk, ~482k points in `pumps` at last check |
| CLI profiles | none on the server (no stored login) |

Influx listens on `127.0.0.1:8086` only (bound on 2026-11-05 via `http-bind-address` in
`/etc/influxdb/config.toml`; the previous config is in `/var/backups/cadenceguard/config/`). Telegraf, the
API and your SSH tunnel all connect through localhost.

---

## 5. Backups

Two nightly jobs, each keeping a local copy and uploading to S3.

| | Postgres | InfluxDB |
|---|---|---|
| Script | `/usr/local/bin/cadenceguard-pg-backup` | `/usr/local/bin/cadenceguard-influx-backup` |
| Cron file | `/etc/cron.d/cadenceguard-backup` | `/etc/cron.d/cadenceguard-influx-backup` |
| Time | 02:30 UTC (08:00 Sri Lanka) | 02:45 UTC (08:15 Sri Lanka) |
| Local path | `/var/backups/cadenceguard/postgres/{daily,weekly}/` | `/var/backups/cadenceguard/influx/{daily,weekly}/` |
| Files | `cadenceguard-<ts>.dump` (custom format) and `globals-<ts>.sql` (roles) | `influx-<ts>.tar.gz` |
| Retention (local) | 7 days daily, Sunday copies kept 28 days | same |
| S3 location | `s3://cadenceguard-backups/postgres/` | `s3://cadenceguard-backups/influx/` |

- **Log:** `/var/log/cadenceguard-backup.log` (both jobs).
- **Backup folder** is root-only (mode 700). Run backup commands with `sudo`.
- Each dump is validated before it is kept (`pg_restore --list`, `tar -tzf`), written under a temp
  name and then renamed.
- A failed upload makes the script exit non-zero (visible in the log) but never removes the local copy.
- **Config:** `/etc/cadenceguard/backup.env` holds `S3_BUCKET=cadenceguard-backups` and
  `AWS_REGION=ap-south-1` (mode 600). The scripts read from it.
- **Influx operator token:** `/etc/cadenceguard/influx-backup.token` (root-only, mode 600).
  `influx backup` needs an **operator** token. An "All Access" token fails with
  `401 read:authorizations is unauthorized`.

### S3 and IAM

| Item | Value |
|---|---|
| Bucket | `cadenceguard-backups` (ap-south-1) |
| Intended settings | Block all public access ON, versioning ON, lifecycle: expire current versions after 30 days, delete noncurrent versions after 7 days, remove expired delete markers |
| IAM policy | `cadenceguard-backup-s3`: `s3:ListBucket` on the bucket, `s3:PutObject` and `s3:GetObject` on `bucket/*`. **No delete, by design** |
| IAM role | `cadenceguard-ec2-role`, attached to the instance. **No AWS keys on disk** |

**Not verified:** the role cannot read bucket settings, so versioning, the public-access block and
the lifecycle rule were never confirmed from the server. Check them once in the S3 console.

A harmless test object, `_test/s3-test.txt`, is in the bucket. The server cannot delete it. Delete
it in the console or let the lifecycle rule remove it.

### Restore runbooks

Take a fresh backup first if the system is still running. Restoring over live data is destructive.

**Postgres** (from a local or S3 copy):

```bash
# S3 → server (optional)
aws s3 cp s3://cadenceguard-backups/postgres/cadenceguard-<ts>.dump /tmp/ --region ap-south-1
# Into a scratch database to inspect (safe):
sudo -u postgres createdb restore_test
sudo -u postgres pg_restore --no-owner -d restore_test /tmp/cadenceguard-<ts>.dump
# To replace the real database (stop the API first):
sudo -u postgres pg_restore --clean --if-exists --no-owner -d cadenceguard /tmp/cadenceguard-<ts>.dump
```

Roles are in the matching `globals-<ts>.sql`; replay it with `psql` only when rebuilding a server
from nothing.

**InfluxDB:**

```bash
tar -xzf influx-<ts>.tar.gz -C /tmp/restore            # produces /tmp/restore/backup/
influx restore /tmp/restore/backup --full --host http://127.0.0.1:8086 --token <operator-token>
```

`--full` replaces **everything**, including users and tokens. Test it on a scratch instance first:
start `influxd` with temporary `--bolt-path`, `--engine-path`, `--sqlite-path` and
`--http-bind-address 127.0.0.1:8087`, then run `influx setup` using the **same operator token**
as the backup (see lesson below), then restore into it.

### Tested results (2026-11-05)

- **Postgres:** dump restored into a scratch database with no errors (the database was empty, so
  this proved the mechanism rather than the data).
- **Influx:** restored into a scratch instance, 482,213 points in `pumps` against 482,363 live
  (the gap is data that arrived in between).
- **S3:** both uploads confirmed by listing the bucket.

---

## 5b. Security posture and monitoring

Set up with `deploy/server/harden.sh` (each step is idempotent; files in `deploy/server/hardening/`).

| Area | State |
|---|---|
| Firewall | `ufw` on, default deny incoming. Open: 22, 80, 443, 8883. Verified from outside: 8086, 5432, 8000, 9001 closed |
| SSH | key-only (`PasswordAuthentication no`), root login by key only |
| fail2ban | jails `sshd` (4 tries) and `nginx-http-auth` (5 wrong dashboard passwords); 1 h ban; **ignored IP: 111.223.167.135** (add yours with `harden.sh fail2ban --ignore-ip <ip>` if it changes). Ban path tested |
| Influx / Postgres | localhost only |
| OS updates | `unattended-upgrades` installs security updates; **never reboots by itself** |
| Logs | journald capped at 200 MB / 1 month; backup log rotated weekly |
| Watchdog | `cadenceguard-healthcheck.timer`, every minute (details below) |

**Watchdog** (`/usr/local/bin/cadenceguard-healthcheck`): restarts the API after 3 failed `/health`
checks in a row (tested by stopping it: noticed, logged, restarted and recovered in 140 s), and logs
when a service is down, disk is over 85%, available memory is under 150 MB, a backup is older than
30 h, or no telemetry has reached Influx for 30 min (checked every 5 min). Problems are logged once
and repeated every 30 min while they last:

```bash
journalctl -t cadenceguard-health --since "1 day ago"
sudo fail2ban-client status sshd            # also: nginx-http-auth
sudo fail2ban-client set sshd unbanip <ip>  # un-ban yourself
sudo ufw status verbose
```

The watchdog **cannot tell you the whole server is down**, and nothing sends you a message yet.
Add an external monitor (free): UptimeRobot (or similar) with an HTTPS check on
`https://cadenceguard.duckdns.org/health` every 5 minutes and e-mail alerts. Optionally also an EC2
console alarm on the instance **status check failed** metric.

---

## 6. Lessons and gotchas

- `influx backup` needs an **operator** token, not All Access.
- During `influx restore --full`, the KV step replaces all tokens, so a scratch instance set up
  with a different token gets `401` halfway through. Set up the scratch instance with the **same
  operator token** as the backup.
- `influx setup` saves a CLI profile and refuses to run again while one exists. Pass `--name` and
  remove the profile afterwards (`influx config rm <name>`).
- Run `apt` with `NEEDRESTART_MODE=l` and `DEBIAN_FRONTEND=noninteractive` on this box so a package
  install can't auto-restart live services such as Telegraf or nginx.
- Backup folders are root-only. A shell glob expanded without `sudo` finds nothing, so wrap it as
  `sudo bash -c '...'`.
- The IAM policy is bucket-name specific. A policy written for a different bucket name gives
  `AccessDenied` even though the role is attached correctly.

---

## 7. Deployment (built and live)

Full runbook: [deployment.md](deployment.md). Summary:

- **Frontend:** built by GitHub Actions, tarred over SSH to `/var/www/cadenceguard/releases/<sha>/`,
  `current` symlink flipped. No Node on the server.
- **Backend:** released to `/opt/cadenceguard/releases/<sha>/` with its own Python 3.12 virtualenv
  (`uv`, locked deps from `backend/requirements.lock`), run by systemd as `python -m app.serve` on
  `127.0.0.1:8000` with `MemoryMax=512M`. Secrets in `/opt/cadenceguard/shared/.env` (mode 640).
  `SERVE_FRONTEND=false` there, because nginx serves the static files.
- **Two independent workflows** (`.github/workflows/backend.yml`, `frontend.yml`) trigger by path.
  Deploys use the restricted `cadence-deploy` key (forced command, can only run `backend <sha>` or
  `frontend <sha>`), not the personal `.pem`.
- **Backend release safety:** health check on `/health`; on failure it restores the previous
  release automatically (tested with a deliberately broken release). With migrations present it
  dumps Postgres first, then runs `alembic upgrade head`.
- **Influx access for the API:** a dedicated **read-only** token scoped to `pumps` and
  `fused_features`, stored only in the server `.env`. It was minted by `bootstrap.sh` and never
  printed.
- **Auth:** nginx `auth_basic` in front of everything except `/health`, `/mqtt` and `/legacy/`,
  until real login ships (R1).
- **Process model:** `cadenceguard-api` now; `cadenceguard-worker` (alert evaluation and
  notification delivery) after online; `cadenceguard-ml-*` workers later, each with `MemoryMax=`.
- **Repo files:** `deploy/server/` (bootstrap, release scripts, systemd unit, nginx installer),
  `deploy/nginx/` (site config, headers snippet, rate-limit zone).

### Operational roadmap (after the dashboard is online)

| # | Step | Notes |
|---|---|---|
| R1 | Users and auth | Argon2, JWT access and refresh tokens, roles (admin, operator, viewer), login rate limiting, audit log. Replaces nginx Basic Auth and is what the mobile app needs |
| R2 | Pumps and alert rules | Pump metadata in Postgres keyed by the same `pump_id` as the Influx tag |
| R3 | Alert engine and notifications | Worker evaluates rules; Postgres-backed outbox queue (`FOR UPDATE SKIP LOCKED`), no Redis or Celery. Channels: in-app, email (SES), later SMS (SNS) and mobile push |
| R4 | Realtime and operational charts | SSE or WebSocket alert feed, saved views and preferences |
| R5 | Mobile-ready API | Versioned API, token refresh, push-token registration |
| R6 | ML workers (B, C) | Separate units reading Influx and writing results back |

The current repo state for these: `auth`, `users`, `alerts`, `notifications`, `pumps`, `realtime`
under `backend/app/platform_services/` and the models in `backend/app/db/models/` are stubs, and
`backend/migrations/versions/` is empty. CORS currently allows only `GET`.

### ML placement

- A1 and A2: Isolation Forest runs **on the ESP32s**. The server only receives results over MQTT/Influx.
- B and C: server-side models, run as separate workers. Train on a PC, ship small model files
  (joblib or ONNX) with a deploy, and run inference only on the server.

---

## 8. Open items

**Done (2026-11-05):**

- [x] Postgres installed, tuned and backed up; Influx backed up; both copied to S3
- [x] Dashboard and API deployed behind nginx with HTTPS, Basic Auth, SPA fallback and rate limiting
- [x] Restricted CI deploy key, release scripts, automatic rollback (tested)
- [x] Dedicated read-only Influx token for the API
- [x] Rebooted onto kernel 7.0.0-1016-aws (2026-11-05); every service and the firewall came back by themselves
- [x] Hardening: Influx bound to localhost, ufw (22/80/443/8883), fail2ban, auto security updates, log caps, per-minute watchdog
- [x] `.env.example` token replaced with a placeholder (the old value is still in git history, so it must still be rotated)

**Do these next (they need you):**

- [ ] **Add the GitHub secrets and push** so CI can deploy (steps in [deployment.md](deployment.md))
- [ ] **Rotate the Influx operator token.** The old one is in `.env.example` history. Create a new operator token on the server, update `/etc/cadenceguard/influx-backup.token`, then delete the old one in Influx
- [ ] **Rotate the MQTT credentials** used by `/legacy/` (they sit in public JavaScript), and put `/legacy/` behind auth or retire the page
- [ ] EBS snapshot of the instance (console)
- [ ] Review the AWS Security Group too (a second layer): 22 restricted to your IP, then 80, 443, 8883. The server firewall already blocks the rest, but the SG should match
- [ ] Billing alarm and free-tier / credit expiry check
- [ ] Check the instance's CPU credit mode is **standard**, not "unlimited" (unlimited can bill extra on a t3)
- [ ] Verify the S3 bucket settings in the console (public access block, versioning, lifecycle); delete `_test/s3-test.txt` (optional)

**Server hardening (I can do these):**

- [ ] **External uptime monitor** on `/health` with e-mail alerts (see section 5b), and an EC2 status-check alarm
- [ ] CloudWatch alarms for CPU credits (needs the CloudWatch agent for memory, which costs RAM)
- [ ] Influx retention / downsampling task so charts stay fast and the disk doesn't fill
- [ ] Identify the `compb` user

**Engineering:**

- [ ] First Alembic migration, then add the Postgres service and migration check to the backend CI job
- [ ] Widen CORS methods beyond `GET` when the first write endpoint is built (R1)

**Decisions still open:**

- Notification channels needed first (in-app, email, SMS, mobile push)?
- Roles: is admin / operator / viewer enough, or per-site / per-pump access?
- Native Postgres (chosen for now) vs RDS later, once the ML workers need the RAM.

Decided by default during the first deployment (change if you disagree): the old page moved to
`/legacy/`, and one shared Basic Auth login protects the app until R1.

---

## 9. Useful commands

```bash
# Service state
systemctl is-active influxdb postgresql mosquitto telegraf nginx cron

# Memory and disk
free -m; df -h /

# Backups
sudo ls -la /var/backups/cadenceguard/postgres/daily /var/backups/cadenceguard/influx/daily
sudo tail -30 /var/log/cadenceguard-backup.log
aws s3 ls s3://cadenceguard-backups/ --recursive --human-readable --region ap-south-1
sudo /usr/local/bin/cadenceguard-pg-backup        # run a backup now
sudo /usr/local/bin/cadenceguard-influx-backup

# Postgres
sudo -u postgres psql -d cadenceguard
sudo -u postgres psql -d cadenceguard -c "select pid, usename, application_name, state from pg_stat_activity where datname='cadenceguard';"

# Influx health
curl -s http://127.0.0.1:8086/health
```
