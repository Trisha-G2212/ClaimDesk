# BUILD_STATUS.md — verified progress ledger

Update after every verified stage. Keep it short enough to re-read in 30s.

## Stages

| Stage | Scope | Status | Verified by |
| --- | --- | --- | --- |
| S0 | Scaffold: 2 Vite apps + FastAPI, health endpoint, ports, env, docs | ✅ done (2026-12-12) | 3 services boot; `/api/health` 200; both UIs render + reach backend |
| S1 | Schema + seed loader + POST /api/admin/reset | ✅ done (2026-12-12) | 9/9 pytest pass (isolated DB); live reset verified |
| S2 | Read APIs (policy verify, garages, claims list/detail) | ✅ done (2026-12-12) | 15 API tests + 9 DB tests pass (24/24); live HTTP verified |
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
- 2026-12-12 (S1): 9/9 pytest pass on isolated SQLite (never the dev DB):
  fixture counts (12/8/13 + docs/lines/events), seed idempotency, FK +
  back-reference resolution, unique policy_number/claim_id enforcement,
  persistence across a simulated restart, reset restoring exact seed state,
  engine fields null before Level 2, reset endpoint roundtrip, 403 guard in
  production env.
- 2026-12-12 (S1): live services restarted via run_all.bat; `GET /api/health`
  200, `POST /api/admin/reset` 200 with counts {policies 12, garages 8,
  claims 13, documents 48, estimate_lines 31, events 33}; both UIs 200.
- 2026-12-12 (S2): 24/24 tests pass — 15 read-API tests (policy verify
  success/unknown/mismatch/422/case-insensitive, garage list + network filter,
  claims list filters computed from seed data, q search, sort/pagination,
  detail shape, unknown 404, internal fields hidden) + the 9 Stage 1 DB tests.
- 2026-12-12 (S2): live HTTP on :8000 — verify 200, unknown 404, garages 200,
  claims list 200 (13 rows), filter status=DOCS_PENDING, detail 200 with
  documents/lines/events, unknown claim 404.

## Blockers

- Official student kit (`data/*.json`, `check_practice.py`, `server_stub.py`)
  still not in the repo. Per DECISION_LOG #7, S1 runs on labelled synthetic
  fixtures in `server/fixtures/`. The fixture JSON shape is our documented
  contract (server/fixtures/README.md); the official kit may need a small
  field-mapping adapter in the seed loader — flagged in DECISION_LOG #11.

## Next

1. S3: write APIs — create claim (customer), status change + note (ops),
   all appending claim_events audit rows.
2. When the official kit arrives: point `DATA_DIR` at it; add a mapping
   adapter only if field names differ; re-run tests.
