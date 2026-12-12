# BUILD_STATUS.md — verified progress ledger

Update after every verified stage. Keep it short enough to re-read in 30s.

## Stages

| Stage | Scope | Status | Verified by |
| --- | --- | --- | --- |
| S0 | Scaffold: 2 Vite apps + FastAPI, health endpoint, ports, env, docs | ✅ done (2026-12-12) | 3 services boot; `/api/health` 200; both UIs render + reach backend |
| S1 | Schema + seed loader + POST /api/admin/reset | ✅ done (2026-12-12) | 9/9 pytest pass (isolated DB); live reset verified |
| S2 | Read APIs (policy verify, garages, claims list/detail) | ✅ done (2026-12-12) | 15 API tests + 9 DB tests pass (24/24); live HTTP verified |
| S3 | Write APIs (create claim, status, note → audit events) | ✅ done (2026-12-12) | 14 write tests; 38/38 total; live lifecycle verified |
| S4 | Ops app (queue + detail + actions) | ✅ done (2026-12-12) | Build ✓; live UI flows verified at desktop + mobile widths |
| S5 | Customer app (filing stepper + tracking timeline) | ✅ done (2026-12-12) | Build ✓; full file→track→ops→track loop verified in browser |
| S6 | Polish, device targets, README, Level 1 sign-off | ✅ done (2026-12-12) | §3.3 checklist verified; ops desktop + customer 360/390/430px verified |
| S7 | L2: B1 doc check + Part A payout engine (pure, tested) | ✅ done (2026-12-12) | 94/94 tests; boundary/zero-dep/deductible/IDV-cap covered |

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
- 2026-12-12 (S3): 38/38 tests pass — 14 write-API tests added: create
  success (transactional counts: +1 claim, +4 doc slots, +2 lines, +1 event),
  empty estimate lines allowed, sequential unique CL-ids, unknown
  policy/garage and invalid inputs persist NOTHING, status change audit
  (from→to, note), same-status 409, invalid status 422, note without SLA-clock
  change, full FILED→STATUS_CHANGED→NOTE→STATUS_CHANGED lifecycle, reset
  restores 13 seed claims afterwards.
- 2026-12-12 (S3): live workflow on :8000 — created claim (201, SUBMITTED,
  B1∪held doc slots), status → DOCS_PENDING (audited), note appended,
  detail shows 3 events; admin/reset returned counts to seed state.
- 2026-12-12 (S4): ops app — `npm run build` clean (234 kB JS / 73 kB gzip);
  in-browser verification against the running backend: queue renders 13
  claims with status/type/policy/garage-network/date; filters (status, type),
  sort options and debounced search wired to GET /api/claims; master-detail
  selection loads the full workspace (policy/coverage, incident, garage,
  documents with missing-state chips, estimate with INR totals, audit
  timeline); status change SUBMITTED→…→APPROVED and ops note executed through
  the UI, history and queue refreshed from the DB afterwards; reset restored
  13 seed claims; zero console errors; 390px/768px widths render the stacked
  mobile layout (list view; detail view verified at desktop width only).
  Backend regression: 38/38 tests still pass.
- 2026-12-12 (S6): Level 1 sign-off — both builds clean; backend 38/38.
  §3.3 verified: three services on 3000/3001/8000; customer-filed claim
  appeared in the ops queue and ops actions surfaced in customer tracking
  (note body redacted by design); persistence proven by killing and
  restarting uvicorn (claim CL-0114 intact with its event); admin/reset
  restored exactly the seed counts (13/48/31/33); README rewritten on the
  official template (2-command run, architecture, API docs). Device targets:
  ops desktop probe (no overflow, sticky action deck), customer probes at
  360/390/430px across home, all six wizard steps (incl. long-word wrap and
  estimate lines) and tracking — zero horizontal overflow everywhere.
  All test claims removed via reset; no official-kit verification run.
- 2026-12-12 (S7): Level 2 calculator stage — pure modules, no API/DB/UI
  wiring yet. `services/documents.py` (B1 missing-document identification,
  stable order) and `services/payout.py` (M-2 IDV cap, M-3 deductible, M-4
  part-wise depreciation incl. metal by full-month age with day-of-month
  boundaries, M-5 zero-dep with the 2-approved-claim limit, theft = IDV −
  ₹1,000, exact Fraction arithmetic, one half-up rounding after the clamp,
  structured explainable breakdown). 56 focused tests: metal band edges
  (6/7, 12/13, 24/25, 36/37, 48/49, 60/61), leap-year and day boundaries,
  per-part-type table, half-rupee rounding (once, not per line), deductible
  floor, IDV cap, zero-dep applied/exhausted, theft, empty estimates, M-7
  inclusive window. 94/94 total. No official practice data available yet —
  expectations hand-derived from the PDFs only.
- 2026-12-12 (S5): customer app — `npm run build` clean (246 kB JS / 76 kB
  gzip). In-browser verification on the running backend: policy verify
  (found/404 copy), incident step with type cards, garage picker with
  cashless tags, B1 document checklist with reassuring counter, estimate
  defer-to-garage default, review → submit → confirmation with tracking ID
  (CL-0114, CL-0115), auto-search tracking with status guide (what's
  happening / needed from you / next), amber missing-documents box, friendly
  timeline. Customer→ops→customer loop verified: ops moved CL-0115 to
  DOCS_PENDING with a note; customer tracking immediately showed "Documents
  needed" plus the note. DB reset to 13 seed claims afterwards; zero console
  errors; 390px/768px widths verified for home, wizard and tracking.
  Backend regression: 38/38 tests still pass.

## Blockers

- Official student kit (`data/*.json`, `check_practice.py`, `server_stub.py`)
  still not in the repo. Per DECISION_LOG #7, S1 runs on labelled synthetic
  fixtures in `server/fixtures/`. The fixture JSON shape is our documented
  contract (server/fixtures/README.md); the official kit may need a small
  field-mapping adapter in the seed loader — flagged in DECISION_LOG #11.

## Next

1. S8: B2 flags + B3 triage (R1–R8, first match wins) wired to claim filing,
   Part C create response (flags, estimated_payable_inr, missing_documents),
   storing the payout breakdown and zero-dep exhaustion in the DB.
2. S9: B4 notifications outbox; B5 SLA job + POST /api/admin/run-sla.
3. When the official kit arrives: point `DATA_DIR` at it; add a mapping
   adapter only if field names differ; re-run tests; run check_practice.py.
