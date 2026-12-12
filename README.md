# ClaimDesk

Motor insurance claims platform for the ACKO Buildathon (12 Dec 2026). Two apps,
one shared backend, one database:

| Service | Who | URL |
| --- | --- | --- |
| Customer app | Policyholder filing and tracking a claim | http://localhost:3000 |
| Ops app | Claims team working the queue | http://localhost:3001 |
| Backend API + DB | Both apps, shared by design | http://localhost:8000 (`/docs` for Swagger) |

## Run it

```bash
pip install fastapi "uvicorn[standard]" sqlmodel
cd server && python -m uvicorn app.main:app --port 8000
cd apps/customer && npm install && npm run dev    # and, in another terminal: cd apps/ops && npm install && npm run dev
```

or on Windows: `run_all.bat` (opens all three in separate windows).

## Status

Level 1 build in progress — see `BUILD_STATUS.md` for verified stages, and
`DECISION_LOG.md` for the choices behind the code. The official student kit
(`data/policies.json`, `data/seed_claims.json`, …) is not yet in the repo; the
backend carries **no** sample data until it arrives.

## Layout

```
server/          FastAPI backend (routers, services, db) — port 8000
apps/customer/   React + Vite customer app — port 3000
apps/ops/        React + Vite ops app — port 3001
data/            Official datasets (pending, not synthesized)
ACKO_Reference/  Official problem documents (do not modify)
```

