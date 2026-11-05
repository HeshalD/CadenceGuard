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
sits behind temporary Basic Auth until real user login exists.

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

### Dashboard login

User `cadence`; the password is on the server:

```powershell
ssh -i "$HOME\.ssh\cadenceguard-key.pem" ubuntu@13.232.55.68 "cat ~/.cadenceguard-dashboard-login"
```

To change it: `sudo htpasswd`-style update of `/etc/nginx/cadenceguard.htpasswd`
(`printf 'cadence:%s\n' "$(openssl passwd -apr1 'NEWPASS')" | sudo tee /etc/nginx/cadenceguard.htpasswd`),
then update `~/.cadenceguard-dashboard-login` yourself.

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

## Adding database migrations (when the first one lands)

1. Create it locally with Alembic; commit under `backend/migrations/versions/`.
2. Add a Postgres service container and an `alembic upgrade head` / `alembic check` step to the
   `test` job in `.github/workflows/backend.yml` (marked with a comment there).
3. The release script then dumps the database and runs `alembic upgrade head` automatically before
   switching over.

## Server hardening

Firewall, fail2ban, the watchdog and the other safeguards are in `deploy/server/harden.sh`; how they
behave and how to inspect them is in [infrastructure.md](infrastructure.md) (section 5b). Deploys are
not affected: the CI key connects on port 22, which stays open.

## Known limits

* Everything runs on one t3.small (2 GB). The API is capped at `MemoryMax=512M`. ML workers for
  components B and C will probably need a larger or second instance.
* Basic Auth is temporary. Real users, JWT and roles come with the operational roadmap (R1).
* `/legacy/` and `/mqtt` are public, as they were before. The legacy page embeds MQTT connection
  details in its JavaScript, so treat that path as public information.
