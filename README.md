# ClaimDesk

Motor insurance claims, handled like a working ledger: a calm guided journey for
the customer on their worst day, and one-screen case review for the ops person
handling claim number 200 of the day. Two apps, one shared backend, one database.

## Run it (2 commands)

```bat
pip install -r server/requirements.txt
run_all.bat
```

`run_all.bat` starts all three services in separate windows (first run also
installs the frontend dependencies). Without it, start each service manually:

```bash
cd server && python -m uvicorn app.main:app --port 8000
cd apps/customer && npm install && npm run dev
cd apps/ops && npm install && npm run dev
```

## Architecture

```
┌────────────────────┐      ┌────────────────────┐
│  Customer app      │      │  Ops app           │
│  file + track      │      │  queue + review    │
│  React/Vite  :3000 │      │  React/Vite  :3001 │
└─────────┬──────────┘      └─────────┬──────────┘
          │  HTTP (JSON)              │
          ▼                           ▼
┌─────────────────────────────────────────────┐
│  Backend API — FastAPI  :8000 (/docs)       │
│  routers → services → SQLModel              │
└──────────────────────┬──────────────────────┘
                       ▼
              SQLite  server/claimdesk.db
```

| Part | Port |
| --- | --- |
| Customer app | 3000 |
| Ops app | 3001 |
| Backend API | 8000 |

## API documentation

Base URL: `http://localhost:8000` · interactive docs at `/docs`

- **GET /api/health** — liveness probe and row counts.
  Example: `{"status":"ok","counts":{"policies":12,"claims":13,...}}`
- **POST /api/admin/reset** — restore the database to exactly the seed data.
  Request body: none. Disabled (403) when `APP_ENV=production`.
- **POST /api/policies/verify** — match a policy before filing.
  Request body: `{"policy_number":"MP-1002","vehicle_registration":"PB10CD5678"}`
  Response: policy snapshot (vehicle, cover window, IDV, add-ons). Unknown
  number or mismatched registration → 404 (no policy enumeration).
- **GET /api/garages** — list garages with network (cashless) flag.
- **GET /api/claims** — ops queue. Query params: `q` (ID/policy/registration),
  `status`, `type`, `needs_estimate` (`true` = the garage-assessment
  worklist: claims with no costed estimate yet), `sort`
  (`newest|oldest|incident|status|id`), `limit`.
  Response: queue rows with status, type, garage, network tag,
  `has_estimate`.
- **POST /api/claims** — file a claim.
  Request body: `{"policy_number","vehicle_registration","claim_type",
  "incident_date","description","garage_id","documents":[...],
  "damaged_parts":["rear bumper",...],
  "estimate_lines":[{"part","part_type","amount_inr"}]}` (lines may be empty —
  defer to garage; damaged parts are names only, never costs).
  Response `201`: claim with tracking ID `CL-####`.
- **GET /api/claims/{id}** — full claim detail: policy, garage, documents
  (required ∪ provided), estimate lines, damaged parts, estimate
  source/timestamp/revision history, and the full event history.
- **PATCH /api/claims/{id}/status** — change status, optional note.
  Request body: `{"status":"DOCS_PENDING","note":"..."}` → audited event.
- **POST /api/claims/{id}/notes** — add an ops note → audited event.
- **PATCH /api/claims/{id}/estimate** *(Level 3)* — ops repair assessment:
  replace the itemised estimate (`lines`, `note`,
  `source`: `garage_manual|garage_email|garage_phone|workshop_portal`);
  the deterministic engine re-triages the claim (status, flags, payout) in
  one audited transaction. Every save appends a revision snapshot. Finalised
  claims (settled/rejected/auto-closed) are locked: `409`.
- **POST /api/agent/draft** *(Level 3)* — the claim-filing assistant. The
  customer's own words (+ optional document attachments the model reads)
  in, a structured claim draft out: what we extracted, what's still missing,
  a rules-engine estimate, and the full tool log. Requires an LLM key for
  the selected provider in the environment (503 without it). The model acts
  only through read-only tools; nothing is filed here.
- **POST /api/agent/draft/{id}/message** — the customer answers the
  assistant's question; the same session, draft and tool log continue.
- **PATCH /api/agent/draft/{id}** — the customer edits the draft card
  (human action, no model involved; every field re-validated server-side).
- **POST /api/agent/confirm** — the customer's explicit yes on a draft.
  Refuses (409) while anything is still missing.
- **POST /api/agent/submit** — files the confirmed draft through the same
  write path as `POST /api/claims`. One-shot; refuses (409) unless the
  customer confirmed first. The model can never set that flag.
- **POST /api/agent/ops/ask** *(Level 3)* — "Ask ClaimDesk AI" for ops:
  grounded, read-only answers about claims, documents, SLA and payouts.
  Send `claim_id` to anchor the conversation on the claim the handler is
  viewing; the model can call `rules_lookup` to quote the policy rules and
  ops playbook verbatim (M-4 depreciation, R-routes, SLA clocks…). Citations
  and the tool log come back with every answer. No write tool exists.

Both AI features run on a configurable provider: `ACKO_LLM_PROVIDER=acko`
(the buildathon OpenAI-compatible gateway) or `gemini` (Google, supports
document reading via attachments). Keys come only from the environment
(`ACKO_LLM_API_KEY` / `GEMINI_API_KEY`) and never reach the frontend or logs.

Every mutation appends to `claim_events` — the audit trail for ops and the
customer's timeline are the same persisted record.

## Data

`server/fixtures/` holds **synthetic** dev data (12 policies, 8 garages,
13 seed claims) built only from the rules in the reference PDFs — the official
student kit is not part of the repo. Point `DATA_DIR` at the official files
when they arrive; no code changes needed. All testing so far is synthetic;
official `check_practice.py` verification has not been run.

## Level 3 option chosen

None yet — Level 3 starts only after the PO's go-ahead.

## What's done, what isn't

- [x] Level 1 — customer filing + tracking (:3000), ops queue + review + actions (:3001), shared FastAPI/SQLite backend (:8000), persistence across restart, seed reset, README
- [ ] Level 2 (`python3 check_practice.py <url>` → not attempted — rules engine (triage, payout, flags, SLA) intentionally not started)
- [ ] Level 3 — awaiting PO go-ahead
