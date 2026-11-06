# Deployment runbook

How CadenceGuard gets from your machine to `https://cadenceguard.duckdns.org`. For the server
itself (Postgres, Influx, backups, S3) see [infrastructure.md](infrastructure.md).

## How it works

```
git push to main
   ├─ backend/**  changed → .github/workflows/backend.yml
   │     pytest (Python 3.12, locked deps) → tar the code → ssh (restricted key) → release-backend
   └─ frontend/** changed → .github/workflows/frontend.yml
         oxlint + tsc + vite build → tar dist/ → ssh (restricted key) → release-frontend
```

The two workflows are independent: a frontend change never restarts the API, and a backend change
never rebuilds the frontend.

| | Backend | Frontend |
|---|---|---|
| Lives in | `/opt/cadenceguard/releases/<sha>/` (code + its own `.venv`) | `/var/www/cadenceguard/releases/<sha>/` |
| Live pointer | `/opt/cadenceguard/current` (symlink) | `/var/www/cadenceguard/current` (symlink) |
| Runs as | systemd unit `cadenceguard-api`, user `cadenceguard`, `127.0.0.1:8000` | static files served by nginx |
| Secrets | `/opt/cadenceguard/shared/.env` (mode 640, **never in git**) | none |
| History kept | last 5 releases | last 5 releases |

nginx (`deploy/nginx/cadenceguard.conf`) serves the frontend, proxies `/api/` and `/health` to the
API, and keeps `/mqtt` (Mosquitto WebSocket) and `/legacy/` (the old live page) as before. The app
signs users in itself (see Sign-in, users and roles below); nginx Basic Auth now protects only `/legacy/`.

### What a backend release does (`deploy/server/bin/release-backend`)

1. Unpack the tarball into `releases/<sha>/`.
2. Create a Python 3.12 virtualenv with `uv` and install `backend/requirements.lock`.
3. If `migrations/versions/*.py` exists: `pg_dump` the database to
   `/opt/cadenceguard/shared/pre-migration/`, then `alembic upgrade head`.
4. Flip `current` to the new release and restart the service.
5. Poll `http://127.0.0.1:8000/health` for 30 s.
   * Healthy: prune old releases, done.
   * Unhealthy: restore the previous release, restart, delete the failed release folder, exit 1
     (so the CI job turns red and prints the service log).

**Tested (2026-11-05):** a deliberately broken release crashed on startup, the server rolled back on
its own, and the previous release kept serving.

### The CI key can do almost nothing

`cadence-deploy`'s key is installed with `restrict,command="/opt/cadenceguard/bin/deploy-entry"`.
Over SSH it can only run `backend <sha>` or `frontend <sha>` (tarball on stdin). Any other command,
including a shell, is rejected. It can restart only the `cadenceguard-api` service via sudo.

## One-time GitHub setup (needs you)

The repo needs a push first (`.github/` is not on GitHub yet). Then in GitHub:
**Settings → Environments → New environment → `production`** (optionally add yourself as a required
reviewer to approve each deploy), and under **Settings → Secrets and variables → Actions** add:

| Secret | Value |
|---|---|
| `DEPLOY_HOST` | `13.232.55.68` |
| `DEPLOY_KEY` | the **entire contents** of `C:\Users\HESHAL\.ssh\cadenceguard-deploy` (the private key, including the BEGIN/END lines) |
| `DEPLOY_KNOWN_HOSTS` | `13.232.55.68 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMRRJSi7hVG2Oi/tC2L3ii+jQrfQyatPOzc70i9Wpt9X` |

Optional repository variable: `SITE_URL` (defaults to `https://cadenceguard.duckdns.org`).

After you've pasted the private key into GitHub, keep your copy private (it is only needed again if
you rotate it). If it ever leaks, replace the line in
`/home/cadence-deploy/.ssh/authorized_keys` (re-run `bootstrap.sh` with a new `--deploy-pubkey`).

## Day to day

* Merge to `main` → the matching workflow deploys. Pull requests run tests/build but **do not** deploy.
* Run a workflow by hand: GitHub → Actions → pick it → *Run workflow*.
* Look at a deploy: the Actions run log. For the service itself:

```bash
ssh -i ~/.ssh/cadenceguard-key.pem ubuntu@13.232.55.68
systemctl status cadenceguard-api --no-pager
journalctl -u cadenceguard-api -n 100 --no-pager
journalctl -u cadenceguard-api -f            # follow live
```

### Legacy page login (nginx Basic Auth)

This password protects **only** `/legacy/` (the old MQTT page). Dashboard users sign in at `/login`.
User `cadence`; the password is on the server:

```powershell
ssh -i "$HOME\.ssh\cadenceguard-key.pem" ubuntu@13.232.55.68 "cat ~/.cadenceguard-dashboard-login"
```

To change it: `sudo htpasswd`-style update of `/etc/nginx/cadenceguard.htpasswd`
(`printf 'cadence:%s\n' "$(openssl passwd -apr1 'NEWPASS')" | sudo tee /etc/nginx/cadenceguard.htpasswd`),
then update `~/.cadenceguard-dashboard-login` yourself.

## Sign-in, users and roles

> **Status: live since 2026-11-06 (roadmap R1).** The shared nginx password was removed from the app and
> API; it now guards only `/legacy/`.

**How it works**

* Accounts live in PostgreSQL (`users`). Passwords are hashed with Argon2id; the database never holds a
  usable password.
* Signing in (`POST /api/v1/auth/login`) returns a **15-minute access token** (a signed JWT) and sets a
  **14-day refresh cookie** (httpOnly, Secure, SameSite=Strict, only sent to `/api/v1/auth/*`).
  The browser keeps the access token in memory only. When it expires the app refreshes silently and
  retries; a reload restores the session from the cookie.
* Refresh tokens **rotate** on every use and only a hash is stored. Presenting an already-used one
  (outside a 30 s grace for two tabs refreshing together) is treated as theft and ends that whole
  session family.
* Every API route except `/health` and the sign-in endpoints needs a signed-in user. `/api/v1/users`
  needs the `admin` role. Roles: `viewer` < `operator` < `admin`.
* Access tokens are checked without the database, so a deactivated or demoted user keeps access for up
  to 15 minutes. They cannot refresh, and admin endpoints re-check the database every time.
* Five failed sign-ins for one email within 15 minutes block that email for the rest of the window
  (a correct sign-in resets the count). nginx also limits `/api/v1/auth/login` to 10 requests a minute
  per IP. Failures and admin actions are written to `audit_log`.

**Three sign-in pages, one per role**

| Page | Admits | Signing out returns to |
|---|---|---|
| `/user` | `viewer` accounts only | `/user` |
| `/operator` | `operator` accounts only | `/operator` |
| `/admin` | `admin` accounts only | `/admin` |

Each page sends its role with the sign-in request and the server refuses any other role *before* creating
a session (HTTP 403, "This is an operator account. Use the operator sign-in page.", audited as
`login_wrong_portal`). A wrong password still answers the same generic 401 on every page, so the page
never reveals which role an account has. `/login` redirects to the page used last on that browser
(default `/user`), an expired session sends people back to their own page, and a protected link
(e.g. `/dashboard/a1-mechanical`) is kept while switching between the pages. After signing in everyone
lands on the dashboard; the roles differ in what the account menu and the API allow.

**Create the first admin (on the server, after the backend with migration `0002` is deployed)**

From your PC, in PowerShell. It asks for the password with hidden input and sends it over SSH on stdin,
so it never appears in a command line or in the shell history:

```powershell
$s = Read-Host "Choose the admin password (12+ characters)" -AsSecureString
$p = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
$p | ssh -i "$HOME\.ssh\cadenceguard-key.pem" ubuntu@13.232.55.68 "sudo -u cadence-deploy /opt/cadenceguard/bin/cg-cli create-admin --email you@example.com --name 'Your Name' --password-stdin"
```

Other commands (same `cg-cli` wrapper): `create-user --role operator|viewer|admin` and `set-password`
(also the way back in if the only admin forgets their password).

**Unlocking / lost access**

* Locked out by failed attempts: wait out the 15 minutes, or sign in as an admin. A correct sign-in
  resets the count, so nothing needs deleting.
* Forgotten admin password: `set-password` with the CLI above. It also ends all of that user's sessions.
* Sign everyone out: change `JWT_SECRET` in `/opt/cadenceguard/shared/.env` and restart the service
  (all access tokens become invalid; refresh cookies still work, so also
  `UPDATE refresh_tokens SET revoked_at = now() WHERE revoked_at IS NULL;` to end sessions fully).

**Cutover (done on 2026-11-06; kept as the record, and as the procedure if it ever has to be repeated)**

1. Push to `main`. CI deploys the backend (runs migration `0002`) and the frontend. From this moment
   the old frontend and the new API disagree, and the new frontend cannot get through the nginx
   password (it needs the `Authorization` header for itself), so the dashboard is unusable until step 3.
2. Create the first admin (above).
3. Install the new nginx config (`sudo bash deploy/server/install-nginx.sh`): the nginx password comes
   off the app and API and stays on `/legacy/`.
4. Sign in at `https://cadenceguard.duckdns.org/login`, open **Manage users**, add the other people.

Roll back by re-running the previous release (see "Roll back by hand") and the previous nginx config
from `/var/backups/cadenceguard/nginx/`. Migration `0002` only adds tables, so the old code runs fine
against it.

## Pumps and alert rules

> **Status: built and tested (roadmap R2); goes live with the next deploy.** It adds migration `0003`.

**What exists**

* `pumps`: the pumps CadenceGuard knows about. `pump_id` is the **same value as the InfluxDB `pump_id` tag**,
  which is what links a record to its sensor data, and it can never be edited afterwards. Display name,
  site, notes and an active flag are editable. Retire a pump by deactivating it; deleting it also deletes
  its own rules.
* `alert_rules`: when to raise an alert. A rule takes the latest, average, highest or lowest value of one
  field (`mech` = A1, `water` = A2, `fused_features` = B) over a window, compares it with a threshold,
  may require the condition to hold for a while, and has a severity (`info`, `warning`, `critical`) and a
  cooldown. It applies to one pump or to every pump. `kind` is `threshold` or `ml_score`; they are
  evaluated identically for now and the field is there so ML score rules can grow their own options later.
* Rules are evaluated by the alert engine (next section).

**Who can do what:** everyone signed in can read pumps and rules; only admins can create, edit or delete
(and only admins can call `GET /api/v1/pumps/discovered`, which lists pumps that send data to InfluxDB but
are not registered yet). Admins use **Pumps and alert rules** in the account menu (`/admin/pumps`).

**Validation:** the API refuses a rule that can never work: an unknown A1/A2 field, a field from the wrong
measurement, a true/false flag compared with a number, a non-finite threshold, or a pump that does not
exist. `fused_features` field names are checked for format only, because B's field set changes with its
version. The database repeats the format and range checks as constraints.

**Migration `0003`** replaces the old id-only `pumps` placeholder. It **refuses to run if that table has
any rows**, so it can never silently drop data.

**Rehearsing a migration against real data (done for `0003`):** restore a dump of production into a scratch
database owned by the app role and upgrade that:

```bash
sudo -u postgres createdb -O cadenceguard rehearsal
sudo -u postgres pg_dump -Fc cadenceguard | sudo -u postgres pg_restore --no-owner --role=cadenceguard -d rehearsal
# point DATABASE_URL at `rehearsal`, run `alembic upgrade head` and `alembic check`, then:
sudo -u postgres dropdb rehearsal
```

## Alerts, sensor health and notifications

> **Status: built and tested (roadmap R3); not deployed yet.** It adds migration `0004` and a second
> service, `cadenceguard-alerts`. **Run `deploy/server/bootstrap.sh` on the server before pushing** (see
> 'Going live' below).

**The worker.** `python -m app.alert_worker` runs as its own systemd service (`MemoryMax=256M`). Every 60 s
it (1) refreshes sensor baselines when they are a day old, (2) checks every active pump, (3) sends due emails
and pushes, (4) writes a heartbeat. Each step has its own transaction, so one failing never blocks the others.
It reads InfluxDB directly with the read-only token (not through the fusion pipeline).

**Sensor health (the main requirement).** The nine sensors are listed in
`backend/app/platform_services/alerts/sensors.py` (A1: accelerometer, current, acoustic emission, microphone,
temperature; A2: pH, turbidity, TDS, flow). Adding a tenth is one entry there. Each check looks at the last three
5-minute windows:

| Check | Fires when | Severity |
|---|---|---|
| silent | a watched field sent nothing for 5 minutes | critical |
| device offline | every sensor of one ESP32 is silent: one alert, not one per sensor | critical |
| stuck | the value did not change at all for 15 minutes (needs 20+ readings) | critical |
| impossible | out of its physical range, NaN, or pinned to a dead-sensor value (ADC rails 0/4095, DS18B20 -127/85) in every window | warning |
| invalid / uncalibrated | the firmware's `*_valid` / `*_calibrated` flag is false in every window | warning |
| abnormal | far from this sensor's own normal (robust z-score of at least 4, same direction, all three windows) | warning |

Two things are deliberate: **event counters (acoustic emission, flow) skip the stuck and abnormal checks**
because they sit at zero when nothing happens (use a threshold rule on them), and **flow ignores
`flow_calibrated`** (it is raw pulses until calibrated). If InfluxDB cannot be read, one `data_source` alert is
raised and every sensor alert is left untouched, so an outage does not flood alerts or hide real ones.

**Baselines.** For each pump and field: the median and MAD of its 5-minute averages over the last 7 days,
stored in `sensor_baselines`, refreshed daily. No *abnormal* alerts until two days of history exist. The scale
never drops below 2 % of the median, so a near-constant signal does not make every wobble look huge.

**Alert rules** from R2 are evaluated too (aggregate over the window, compared with the threshold, held for
`for_s` by re-checking at up to 30 moments across that period). A moment with no data does not violate a
rule; missing data is the sensor checks' business.

**Alert lifecycle.** One unresolved alert per problem (`dedupe_key`, enforced by a unique index): a repeat
updates it (`occurrences`, `last_seen_at`). `open` -> `acknowledged` (an operator says 'I am on it') ->
`resolved`. It resolves itself after 3 clean checks; an operator or admin can also resolve it by hand (if the
problem persists, a new alert follows on the next check). Alerts of a deactivated pump clear themselves.

**Who is told (fixed by role).** Admins and operators: in-app, email and mobile push. Viewers: in-app only.
`notifications` is also the delivery queue: due rows are sent with `FOR UPDATE SKIP LOCKED`, failures retry with
a growing delay (2, 4, 8... minutes, up to 1 hour) and give up after 6 attempts. A repeat of an alert inside its
cooldown (15 minutes for sensor alerts, the rule's own for rules) is in-app only. At most 20 emails per person
per hour. A resolution is sent only to people who were told about the opening.

**API.** `GET /api/v1/alerts` (filters: `status` active/open/acknowledged/resolved/all, `severity`, `pump_id`),
`/alerts/summary`, `/alerts/pumps/{id}/sensors` (the nine tiles and whether the worker is alive),
`/alerts/{id}`, `POST /alerts/{id}/acknowledge|resolve` (operator or admin). `GET /api/v1/notifications`,
`/notifications/unread-count`, `POST /notifications/read`, `POST|DELETE /notifications/devices` (Expo push
tokens, one owner per token). `GET /health/alerts` is 200 while the worker's heartbeat is under 3 minutes old and
503 otherwise (open, no data; point a second uptime monitor at it).

**UI.** A bell in every header (unread count, latest notifications) and the `/alerts` page: counts, the nine
sensor tiles per pump, the alert list with Acknowledge and Resolve, and a read-only list of the rules in force.

**Safety nets.** The watchdog restarts a hung worker after 3 stale heartbeats and logs when the service is down.
`release-backend` restarts the worker after the API is healthy; a worker that will not start fails the deploy
(red CI) but leaves the site up. Migration `0004` refuses to run if the old placeholder `alerts` or
`notifications` tables contain rows.

**Email setup (Gmail).** Turn on 2-Step Verification, create an App password, then add to
`/opt/cadenceguard/shared/.env` (never commit these): `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`,
`SMTP_USER=<address>`, `SMTP_PASSWORD=<app password>`, `SMTP_FROM=CadenceGuard <address>`, then
`sudo systemctl restart cadenceguard-alerts`. Without `SMTP_HOST` no email rows are created at all. Another
provider (SES) is a new class in `notifications/channels.py`.

**Mobile push.** The registration endpoint and the Expo sender are built and unit-tested with a fake sender,
but cannot be proven on a real phone until the React Native app exists.

**Going live (order matters).**

1. On the server, update the repo files and run `sudo bash deploy/server/bootstrap.sh`: it installs the new
   unit and release script and lets the deploy user restart the worker (it does not start it).
2. Push. CI takes a pre-migration dump, runs `0004`, restarts the API, then starts the worker.
3. `curl -s https://cadenceguard.duckdns.org/health/alerts` should say `ok` within a minute.
4. Add the Gmail settings above, restart the worker, and trigger a test (e.g. a rule on a field that is
   always true).

## Manual deploy (same path CI uses)

```bash
# backend (run from the repo root)
tar -czf - -C backend --exclude='__pycache__' --exclude='*.pyc' --exclude='.venv' --exclude='tests' \
    --exclude='*.egg-info' --exclude='.pytest_cache' \
    app pyproject.toml requirements.lock alembic.ini migrations \
  | ssh -i ~/.ssh/cadenceguard-deploy -o IdentitiesOnly=yes cadence-deploy@13.232.55.68 "backend $(git rev-parse HEAD)"

# frontend
(cd frontend && npm ci && npm run build)
tar -czf - -C frontend/dist . \
  | ssh -i ~/.ssh/cadenceguard-deploy -o IdentitiesOnly=yes cadence-deploy@13.232.55.68 "frontend $(git rev-parse HEAD)"
```

The release id must be 7–40 lowercase hex characters (a git SHA).

## Roll back by hand

```bash
# backend: point at a previous release and restart
ls -1t /opt/cadenceguard/releases
sudo -u cadence-deploy ln -sfn /opt/cadenceguard/releases/<older-sha> /opt/cadenceguard/current.new \
  && sudo -u cadence-deploy mv -T /opt/cadenceguard/current.new /opt/cadenceguard/current \
  && sudo systemctl restart cadenceguard-api

# frontend: point at a previous build (no restart needed)
ls -1t /var/www/cadenceguard/releases
sudo -u cadence-deploy ln -sfn /var/www/cadenceguard/releases/<older-sha> /var/www/cadenceguard/current.new \
  && sudo -u cadence-deploy mv -T /var/www/cadenceguard/current.new /var/www/cadenceguard/current
```

If a migration ran, code rollback alone may not be enough. Restore the dump in
`/opt/cadenceguard/shared/pre-migration/` first (see the Postgres restore steps in
[infrastructure.md](infrastructure.md)). Write migrations so the **previous** release still works
with the new schema (add columns/tables first, remove old ones in a later release).

## Changing server-side config

* **Environment variables:** edit `/opt/cadenceguard/shared/.env` on the server, then
  `sudo systemctl restart cadenceguard-api`. New settings also need a field in
  `backend/app/core/config.py`.
* **nginx:** edit `deploy/nginx/cadenceguard.conf` in the repo, copy `deploy/` to the server and run
  `sudo bash deploy/server/install-nginx.sh`. It backs up the live config to
  `/var/backups/cadenceguard/nginx/`, runs `nginx -t`, and restores the old config if the test fails.
* **systemd unit, release scripts, sudoers:** edit under `deploy/server/` and re-run
  `sudo bash deploy/server/bootstrap.sh --deploy-pubkey "<contents of cadenceguard-deploy.pub>"`.
  It is idempotent and never overwrites `.env`.
* **Dependencies:** edit `backend/pyproject.toml`, then regenerate the lock for the server's platform:

```bash
uv pip compile backend/pyproject.toml --python-version 3.12 \
  --python-platform x86_64-unknown-linux-gnu --no-header --no-annotate -o backend/requirements.lock
```

## Database migrations

Alembic is wired in end to end. The first migration, `0001`, creates `users` (real) and the
placeholder tables `pumps`, `alerts` and `notifications`.

**Writing one**

```bash
cd backend
# Needs any Postgres; this starts nothing for you. Use a throwaway database ending in _test.
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/cadenceguard_test
alembic revision --autogenerate -m "short description"   # then READ the generated file and edit it
alembic upgrade head
pytest tests/test_migrations.py                          # upgrade, downgrade and drift checks
```

Review every autogenerated file: Alembic cannot see renames (it writes drop + add, which loses data),
data migrations, or server-side logic. Constraint names come from the naming convention in
`backend/app/db/base.py`, so they are stable.

**What CI checks** (`backend.yml`, against a throwaway `postgres:18` service): upgrade from an empty
database, downgrade to base and up again, and a drift check that fails if a model changed without a
migration. The tests refuse to run unless the database name ends in `_test` because they wipe the schema.

**What a deploy does:** when `migrations/versions/*.py` exists, `release-backend` first runs a
`pg_dump` to `/opt/cadenceguard/shared/pre-migration/`, then `alembic upgrade head`, then switches the
release. If the new code then fails its health check the code rolls back, but **the schema does not**.
So write migrations that the previous release can still run against (add columns and tables first,
remove old ones in a later release), and for a destructive change restore the pre-migration dump
(see the Postgres restore steps in [infrastructure.md](infrastructure.md)).

**Rehearsal on the server (done for `0001`):** copy the code to `/tmp`, create a scratch database owned
by the app role (`sudo -u postgres createdb -O cadenceguard migration_rehearsal`), point `DATABASE_URL`
at it, run `alembic upgrade head`, `alembic check` and a downgrade with the deployed virtualenv, then
`dropdb` it. The real database is never touched.

## Server hardening

Firewall, fail2ban, the watchdog and the other safeguards are in `deploy/server/harden.sh`; how they
behave and how to inspect them is in [infrastructure.md](infrastructure.md) (section 5b). Deploys are
not affected: the CI key connects on port 22, which stays open.

## Known limits

* Everything runs on one t3.small (2 GB). The API is capped at `MemoryMax=512M`. ML workers for
  components B and C will probably need a larger or second instance.
* Sign-in is live, but only a few things are role-gated so far: everything needs a signed-in user and
  user management needs `admin`. `operator`-only actions arrive with alerts (R3).
* `/mqtt` (Mosquitto WebSocket) is reachable without the dashboard login; the broker enforces its own
  usernames. `/legacy/` is behind the dashboard login because the page embeds the read-only MQTT
  `viewer` login.
