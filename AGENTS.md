# AGENTS.md — ClaimDesk working brief

Read this before touching code. Keep it current; it is the cheap replacement
for re-analyzing the repo.

## What we are building

ClaimDesk: motor insurance claims platform for the ACKO Buildathon (treat today
as 12 Dec 2026). Level 1 (50% of score) = two apps + shared backend + database.
Level 2 (30%) = deterministic rules engine per the ops playbook. Level 3 (20%)
= one AI agent with tools, human in control. A level only counts if the level
below works. Do not implement Level 2/3 features early.

## Hard requirements (from ACKO_Reference/1-Problem-Statement.pdf §3)

- THREE processes, always: customer app :3000, ops app :3001, backend :8000.
  Never one app with a customer/ops toggle; never per-app databases.
- Customer app: file claim (policy no. + vehicle registration, type, incident
  date + description, garage, documents held, estimate lines) + track claim
  (status timeline: what's happening / what's needed / what's next).
- Ops app: queue with real filters + sorting; claim detail (policy, vehicle,
  documents, estimate, history); change status; add note. Every ops change
  goes to an audit trail.
- Cross-app: customer filing shows in ops queue; ops action visible to customer.
- Data survives restart (SQLite). Reset restores exactly seed_claims.json.
- README: run in ≤3 commands. Taste is graded: copy, hierarchy, empty states,
  errors, mobile width.
- Git: no squash/rebase/force-push — history is read by judges.

## Architecture (agreed)

- React 19 + Vite, two independent apps in `apps/customer` and `apps/ops`.
- FastAPI + SQLModel + SQLite in `server/`. Modular monolith: `routers/` (HTTP),
  `services/` (business logic), `core/` (config). Services own all DB access.
- Level 2 drops in as `server/services/{triage,payout,sla}.py` — no refactor.
- `claims` table already has nullable `flags` JSON + `estimated_payable_inr`
  columns; `claim_events` = audit trail AND customer timeline (one source);
  `notifications` outbox table exists, unused until Level 2.
- Timestamps: IST strings, no timezone suffix (matches Part C contract).
- CORS: :3000 + :3001 only. Config via env vars only (`.env.example` at root);
  the repo is public — never commit keys. LLM key name: `ACKO_LLM_API_KEY`.
- Frontend fetch base: `VITE_API_BASE` (default http://localhost:8000).

## Conventions

- Python: plain functions, type hints, docstrings that say WHY where subtle.
- JS: ESM, no UI/state libraries (plain React hooks), no CSS framework.
- CSS: design tokens only via `var(--*)` from `src/styles/tokens.css`
  (keep customer + ops copies identical). Identity: warm paper `#f7f5ef`,
  ink-green accent, serif display + sans UI, hairline borders, NO gradients,
  no generic card-grid dashboards.
- No placeholder dashboards; build real screens per stage or leave an
  intentional stage note.
- Reference files in ACKO_Reference/ and datasets in Data/ are never modified
  or regenerated. Never invent claim IDs, statuses or field names.

## Blockers (do not fake around them)

- Official student kit missing: `data/policies.json`, `garages.json`,
  `seed_claims.json`, `practice_claims.json`, `practice_expected.json`,
  `check_practice.py`, `starter/server_stub.py`. Integration pending.
- Consequence: schema field names for estimate lines and the full status
  vocabulary are provisional until the kit arrives — see DECISION_LOG.md.

## Current state

See BUILD_STATUS.md (verified stages, next steps). DECISION_LOG.md is a scored
deliverable: add a timed line for every real choice, 5–8 lines total.
