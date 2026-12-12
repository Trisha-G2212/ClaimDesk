# BUILD_STATUS.md — verified progress ledger

Update after every verified stage. Keep it short enough to re-read in 30s.

## Stages

| Stage | Scope | Status | Verified by |
| --- | --- | --- | --- |
| S0 | Scaffold: 2 Vite apps + FastAPI, health endpoint, ports, env, docs | ✅ done (2026-12-12) | 3 services boot; `/api/health` 200; both UIs render + reach backend |
| S1 | Schema + seed loader + POST /api/admin/reset | ⬜ ready (synthetic fixtures) | — |
| S2 | Read APIs (policy verify, garages, claims list/detail) | ⬜ | — |
| S3 | Write APIs (create claim, status, note → audit events) | ⬜ | — |
| S4 | Ops app (queue + detail + actions) | ⬜ | — |
| S5 | Customer app (filing stepper + tracking timeline) | ⬜ | — |
| S6 | Polish, README final, Level 1 checklist pass | ⬜ | — |

## Verified

- 2026-12-12 (S0): Python 3.15 + fastapi 0.168.0 / sqlmodel 0.0.50 /
  pydantic 2.14.4 / sqlalchemy 2.1.10 install and import cleanly.
- 2026-12-12 (S0): backend boots on :8000, `GET /api/health` →
  `{"status":"ok","service":"claimdesk-backend","env":"dev"}`.
- 2026-12-12 (S0): customer :3000 and ops :3001 boot with `--strictPort`,
  render the stage shell, and show "Backend connected" (CORS verified).

## Blockers

- Official student kit (`data/*.json`, `check_practice.py`, `server_stub.py`)
  still not in the repo. Per DECISION_LOG #7, S1 proceeds on clearly labelled
  synthetic fixtures in `server/fixtures/`, built only from the PDF rules.
  Fixture-derived field names/statuses stay provisional until the kit arrives.

## Next

1. S1: SQLModel schema from PDF-defined shapes + synthetic fixtures +
   seed loader (`DATA_DIR` configurable) + `POST /api/admin/reset`.
2. When the official kit arrives: point `DATA_DIR` at it and re-verify
   seed/reset — no application changes expected.
