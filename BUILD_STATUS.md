# BUILD_STATUS.md — verified progress ledger

Update after every verified stage. Keep it short enough to re-read in 30s.

## Stages

| Stage | Scope | Status | Verified by |
| --- | --- | --- | --- |
| S0 | Scaffold: 2 Vite apps + FastAPI, health endpoint, ports, env, docs | ✅ done (2026-12-12) | 3 services boot; `/api/health` 200; both UIs render + reach backend |
| S1 | Schema + seed loader + POST /api/admin/reset | ⛔ blocked on kit data | — |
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
  missing from repo. Blocks S1 (schema field names, status vocabulary, claim ID
  format all come from the kit). No replacement data will be synthesized.

## Next

1. Obtain kit → copy `data/` into `Data/` (gitignored until committed
   deliberately).
2. S1: SQLModel schema finalized against real seed JSON + reset endpoint.
