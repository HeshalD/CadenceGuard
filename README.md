# CadenceGuard

IoT predictive-maintenance web app for water pumps. FastAPI backend + Vite/React (JavaScript/JSX) frontend.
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
