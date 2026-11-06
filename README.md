# CadenceGuard

IoT predictive-maintenance web app for water pumps. FastAPI backend + Vite/React frontend (JavaScript/JSX; the monitoring dashboard is TypeScript).
InfluxDB, Mosquitto and Telegraf run separately (not in `docker-compose.yml`).

## Components

| Component | Owner | Backend | Frontend |
|-----------|-------|---------|----------|
| A1 Mechanical | Heshal | `backend/app/components/a1_mechanical` | `frontend/src/modules/a1-mechanical` |
| A2 Water Quality | Heshal | `backend/app/components/a2_water_quality` | `frontend/src/modules/a2-water-quality` |
| B Fusion | Masimbula | `backend/app/components/b_fusion` | `frontend/src/modules/b-fusion` |
| C Prediction | Sanjana | `backend/app/components/c_prediction` | `frontend/src/modules/c-prediction` |

Shared features live in `backend/app/platform_services/` (named so it can't shadow Python's stdlib `platform`) and `frontend/src/platform/`.

## Rules

- Components must not import from each other. Shared code goes in `shared/`.
- B reads A1/A2 data from InfluxDB, and C reads B's output. They do not call each other directly.
- Each component exposes only `router` as its public entry point (frontend: only what `index.js` exports).
- Stay inside your own folder; `CODEOWNERS` enforces this on PRs.

## Auto-registration

- Backend: `app/main.py` mounts every `components/<name>` router at `/api/v1/<name>` and every `platform_services/<name>` router likewise. Add a folder with a `router` and it appears; no edits to `main.py`.
- Frontend: `App.jsx` globs `src/modules/*/index.js` and builds routes and sidebar from each module's `routes` and `navItem` exports.

## Run

Copy `.env.example` to `.env` and fill it in.

Backend:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
# http://localhost:8000/docs
pytest
```

Frontend:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Docker (backend, frontend, postgres): `docker compose up --build`.

### Sign-in (users, roles, the first admin)

Every API route except `/health` and the sign-in endpoints requires a signed-in user. Accounts live in
PostgreSQL, so a development machine needs one:

```bash
createdb cadenceguard                                   # or use docker compose's postgres
cd backend
# in .env: DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/cadenceguard
#          COOKIE_SECURE=false      (plain http on localhost)
alembic upgrade head                                    # create the tables
python -m app.cli create-admin --email you@example.com --name "Your Name"   # asks for a password
uvicorn app.main:app --reload
```

Then open the frontend and sign in at `/user` (viewers), `/operator` or `/admin`: each page admits only
that role. Roles: `viewer` (look), `operator` (also acknowledge and resolve alerts),
`admin` (also manage users at `/admin/users`). More: `python -m app.cli --help`, and
[docs/deployment.md](docs/deployment.md) for how sign-in works and the production steps.

Admins can register pumps (the pump ID must equal the InfluxDB `pump_id` tag) and define alert rules at
`/admin/pumps`.

### Alerts and sensor health

A separate worker watches every active pump: it checks the nine sensors (stopped, stuck, impossible values,
invalid flags, abnormal behaviour) and your alert rules, raises alerts, and notifies people (in-app bell and the
`/alerts` page for everyone; email and mobile push for operators and admins). It needs PostgreSQL and the
InfluxDB read token, like the API:

```bash
cd backend
python -m app.alert_worker      # runs until stopped; checks every ALERT_CYCLE_S seconds (default 60)
```

Email stays off until `SMTP_HOST` is set (see `.env.example`). Details, thresholds and the go-live steps are in
[docs/deployment.md](docs/deployment.md), 'Alerts, sensor health and notifications'.

Tests that touch the database only run against a throwaway database whose name ends in `_test`:
`DATABASE_URL=postgresql+psycopg://.../cadenceguard_test pytest`. Without it they are skipped.

## Monitoring dashboard (A1/A2, read-only)

A live dashboard for the A1 (mechanical) and A2 (water quality) nodes, served at `/dashboard`.
The API lives in `backend/app/platform_services/monitoring/` and is auto-mounted at
`/api/v1/monitoring/...` (`health`, `pumps`, `fields`, `latest`, `status`, `series`, `quality`,
`fused/fields`, `fused/latest`, `fused/series`, `meta/features`). OpenAPI docs: `/docs`.

**It is read-only.** It only ever runs Flux queries with a read token; it never writes, deletes
or seeds data. Missing values stay missing (gaps in charts, `n/a` on cards) and are never shown
as 0. Pumps whose id starts with `demo` or equals `test` are marked as simulated on every page.

### Environment

Set these in the repo-root `.env` (or `backend/.env`); see `.env.example`. `.env` is gitignored.

| Variable | Default | Purpose |
|---|---|---|
| `INFLUX_URL` | `http://localhost:8086` | InfluxDB address |
| `INFLUX_ORG` | `cadenceguard` | Organisation |
| `INFLUX_BUCKET` | `pumps` | A1/A2 telemetry bucket |
| `INFLUX_READ_TOKEN` | — | **Read-only** token. Stays on the server; never sent to the browser or logged |
| `INFLUX_FUSED_BUCKET` | `fused_features` | Component B output; the Health page is hidden if the token can't read it |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Bind address for `python -m app.serve` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Dev origins allowed by CORS |
| `DASH_USER` / `DASH_PASSWORD` | — | Optional extra HTTP Basic Auth for everything except `/health` (the app has its own sign-in now; production does not use this) |
| `MONITORING_CACHE_TTL_S` | `8` | In-memory response cache shared by all browser tabs |

### Run in development

```bash
# terminal 1 — API on http://127.0.0.1:8000
cd backend
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# terminal 2 — Vite on http://localhost:5173 (proxies /api to the API)
cd frontend
npm install
npm run dev                        # open http://localhost:5173/dashboard
```

Set `VITE_API_PROXY` if the API isn't on `http://127.0.0.1:8000`.

### Build and serve in production (one process, one port)

```bash
cd frontend && npm ci && npm run build      # type-checks, then writes frontend/dist
cd ../backend && python -m app.serve        # serves the API and frontend/dist on HOST:PORT
```

FastAPI serves `frontend/dist` (override with `FRONTEND_DIST`), falling back to `index.html`
for client-side routes such as `/dashboard/water`.

`python -m app.serve` binds to `127.0.0.1` and **refuses to bind to any other interface unless
`DASH_USER` and `DASH_PASSWORD` are set**. The dashboard has no login of its own, so never expose
it without Basic Auth, and put it behind HTTPS (Basic Auth sends credentials on every request).

### Reaching InfluxDB when it only runs on the server

Forward the port over SSH and point the API at the local end:

```bash
ssh -L 8086:localhost:8086 <user>@<server>
# then, in .env:
INFLUX_URL=http://localhost:8086
```

### Dashboard structure: one module per component

The dashboard shell lives in `frontend/src/dashboard/` (top bar, pump and time-range controls,
API client, shared charts and cards). Each component owns a folder in `frontend/src/modules/`,
matching `CODEOWNERS`:

| Component | Folder | Pages |
|---|---|---|
| A1 Mechanical | `modules/a1-mechanical` | Overview, Charts, Data quality |
| A2 Water quality | `modules/a2-water-quality` | Overview, Charts (incl. validity timeline), Data quality |
| B Fusion | `modules/b-fusion` | Health indices (hidden until `fused_features` is readable) |

Routes are `/dashboard/<module-id>/<page>`, e.g. `/dashboard/a2-water-quality/charts`.

To add a component (for example C), create `modules/c-prediction/index.tsx` that default-exports a
`DashboardModule` (see `dashboard/module.ts`: `id`, `code`, `label`, `title`, `summary`, `order`,
`pages`, optional `isAvailable`). The shell finds it automatically; nothing in `dashboard/` needs
editing. Reuse `Panel`, `TimeChart`, `StatCard`, `NodeQuality` and the `useSeries` hook from
`dashboard/` so every component looks and behaves the same.

The UI uses Coolvetica only (regular, italic and condensed); it has no bold, so emphasis comes from
size and italics, never from `font-weight`.

### Checks

```bash
cd backend && pytest && mypy               # tests use a mocked InfluxDB client; no live DB needed
cd frontend && npm run typecheck && npm run lint && npm run build
```

Field labels, units and descriptions for every A1/A2 field live in
`backend/app/platform_services/monitoring/features_meta.json` (served at `/api/v1/monitoring/meta/features`).
