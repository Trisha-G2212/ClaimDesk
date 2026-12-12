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
| S8 | L2: B2 flags + B3 triage (R1–R8) wired into filing, Part C contract | ✅ done (2026-12-12) | 137/137 tests; every rule + boundary + priority + duplicate + NCB |
| S9 | L2: B4 notification outbox + B5 SLA job + POST /api/admin/run-sla | ✅ done (2026-12-12) | 149/149 tests; every trigger, SLA boundary, repeat-dedup, reset |
| S10 | L2 surfaced in both apps: decision/payout/SLA/outbox in ops, payout/NCB-decision/automated timeline in customer; SLA scheduler (config-gated) | ✅ done (2026-12-12) | 153/153 tests; both builds clean; both journeys verified live in browser |
| S11 | Visual redesign: ops command centre (sidebar, live summary cards, SVG charts, click-through filters) + customer policy dashboard (IDV/NCB/cover cards, claims ring, history ledger); premium styling across both apps | ✅ done (2026-12-12) | 156/156 tests (3 new summary tests); both builds clean; command centre + policy dashboard + filter click-throughs verified live in browser, zero console errors |
| S11b | Landing reduced to one field: policy number → morphing card with file/track destinations; track demands registration inline before showing claims; file prefills the wizard | ✅ done (2026-12-12) | Landing flows verified live (ask→choose→verify→dashboard, ask→choose→file prefill, wrong-registration 404 copy); 156/156 tests; builds clean |
| S11c | Bold two-column landing: statement hero + gate card, quick-start claim-type circles (preselect wizard type), live cashless-garage fact, journey-preview art card (real statuses), rings/sparkle ornament — same palette | ✅ done (2026-12-12) | Desktop + 845px verified live; Theft bubble → wizard preselect verified; gate flows re-checked; 156/156 tests; builds clean |
| S11d | Identity pass: lime accent + gradients + sage wash tokens, icon nav (File/Track/My policy/History) with intent-aware gate, gradient policy hero with IDV + financial strip + zero-dep/claims rings, ops money band + lime bars + gradient trend, wizard step transitions | ✅ done (2026-12-12) | All four nav intents + type bubble + Docs-pending click-through verified live; ring class collision + missing space tokens found and fixed; 156/156 tests; both builds clean |
| S12 | Level 3 foundation (option 3A): /api/agent draft→confirm→submit; bounded tool-calling loop over the buildathon gateway (env-configured); tools = policy verify, garage lookup, B1 docs, engine estimate, gated submission; every call logged; UI intentionally not started | ✅ done (2026-12-12) | 166/166 tests (10 new, scripted fake LLM, no network/credit); live 503-without-key verified on restarted backend; DB reset to seed |
| S13 | Level 3 completion sprint: Gemini as a second provider behind one client (pure wire converters, thought-signature echo, document attachments); customer AI chat view (Landing CTA + nav bubble → describe → editable draft card → confirm → file → track); ops repair-assessment editor (PATCH /estimate, engine re-run) + "Ask ClaimDesk AI" read-only panel | ✅ done (2026-12-12) | 186/186 tests (20 new incl. provider conversion + no-key-leak checks); live Gemini verified: chat, 3-tool customer round, grounded 2-turn ops answer; 429/503 degrade honestly over HTTP; both builds clean; backend restarted with all 7 new routes |
| S14 | Accuracy + assessment sprint: customer agent tracks damaged parts & corrections, follow-ups carry known-fields context (no re-asking); ops assistant grounded in the verbatim rule books (`rules_lookup` over app/data/*.txt, claim-anchored via `claim_id`); garage-assessment worklist (`needs_estimate` filter, dashboard card, `has_estimate` on rows); estimate PATCH gains source + revision history + finalised-claim lock (409); customer tracking shows "Awaiting garage assessment" (never ₹0) until costed | ✅ done (2026-12-12) | 195/195 tests (9 new); full assessment loop verified live over HTTP + in-browser (worklist 2→1, engine re-run R3, revision + audit + notification); ₹0-payout bug found in browser and fixed; both builds clean; UI verified in browser incl. graceful 429 degradation |

## Verified

- 2026-12-12 (S14): the whole assessment loop ran live against the running
  backend and in the browser: worklist card showed CL-0113/CL-0102 → opened
  CL-0113 → recorded a garage estimate in the new editor (live gross total,
  source selector) → engine re-triaged to DOCS_PENDING (R3, missing FIR),
  payout ₹3,49,000 = IDV − deductible (theft semantics preserved), revision
  snapshot + ESTIMATE_UPDATED audit event + DOCS_MISSING notification all
  present → worklist dropped to 1. A fresh claim filed over the API with
  `damaged_parts` shows them in ops "Reported scope" and shows the customer
  "Awaiting garage assessment" — the ₹0 "Estimated payout" card that used to
  appear for un-costed claims was caught in the browser and is now gated on
  having estimate lines (theft keeps its IDV card). The customer agent's
  damaged-parts accumulation, correction handling and known-fields follow-up
  context are covered by new scripted tests; the ops assistant's rules
  grounding (`rules_lookup`, 28 sections) and claim-context anchoring are
  tested with a scripted model. Live Gemini re-run was blocked by the key's
  exhausted daily quota (hard 429) — the previous sprint's live tool-calling
  rounds plus this sprint's scripted tests stand in; graceful degradation was
  re-verified live and in the browser (friendly error, session survives,
  no simulated answer). 195/195 tests; both builds clean; DB reset to seed.
- 2026-12-12 (S13): provider abstraction verified both ways. Gemini live
  (real key from the environment): trivial chat OK; the customer agent ran a
  real 3-tool round (verify_policy / find_garage / document_requirements,
  all ok=true in the tool log); the ops assistant produced a grounded 2-turn
  answer quoting the real desk summary (13 claims, per-status counts) and
  theft document requirements. Found and fixed LIVE: Gemini 3.x rejects
  follow-up turns whose functionCall parts lost their thoughtSignature —
  signatures now echo through the converters, covered by a round-trip unit
  test. Quota exhaustion (429) degrades to a friendly error state over HTTP
  (200 + status:"error"), never a crash or a simulated answer. The customer
  draft's final emit_draft turn could not be re-run live after the free-tier
  quota ran out — the identical multi-turn mechanics (tools + signature echo)
  were proven by the ops answer and the scripted suite. acko gateway path is
  byte-identical to the Stage 12 client (unit-tested URL, Bearer header,
  body). 186/186 tests; both app builds clean; backend restarted with all
  seven Level 3 routes registered.
- 2026-12-12 (S12): agent foundation verified against a scripted fake LLM
  (no network, no credit): happy-path draft absorbs policy/type/date/garage/
  documents, resolves the garage name server-side, and returns a REAL engine
  estimate (docs-incomplete accident → DOCS_PENDING with the R3 missing-docs
  list); the never-invent path drops unknown types/dates/garages into plain
  missing-questions; prose-only turns become the model's question; the loop
  stops at MAX_TURNS; unknown tools are logged, not fatal; LLM failures read
  as friendly error states. The confirmation gate: submit_claim tool + HTTP
  submit both refuse until POST /api/agent/confirm, filing goes through
  claims.create_claim (claim count +1, one-shot session, 404 after). Live
  backend restarted: /api/agent/draft without a key → 503 "not configured";
  DB reset to exact seed (13 claims) afterwards. NOT yet verified live: one
  real gateway call (key unavailable) — wire format validated only by the
  OpenAI-compatible spec; DECISION_LOG #32 records how to run it.
- 2026-12-12 (S11): `/api/summary` aggregates (counts, money sums of stored
  engine output, status/type counters, 30-day trend, SLA-breach ids from
  persisted notifications) — 3 data-driven tests assert the dashboard can
  never disagree with the claims list. Ops command centre verified live:
  stat cards, donut + legend, type bars, trend, urgent list all from real
  seed data; "Docs pending" legend click-through landed on the queue with
  the filter applied and 3 rows. Customer policy dashboard (MP-1002) shows
  IDV ₹6,20,000, NCB 20% (₹3,700 at stake), zero-dep chip, 1 active claim
  with amber docs flag; row click-through opens tracking. Both builds clean
  (ops 250 kB/77 gz, customer 260 kB/80 gz); zero console errors; DB reset
  to seed afterwards.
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
- 2026-12-12 (S8): Level 2 triage wired into filing — `services/triage.py`
  (pure, DB-free): B2 flags in table order (EARLY_CLAIM <15d after start,
  LATE_INTIMATION >7d, DUPLICATE_SUSPECTED within 3d excluding
  REJECTED/AUTO_CLOSED siblings, TOTAL_LOSS_CANDIDATE gross >75% IDV and not
  theft, HIGH_VALUE payout >₹1,00,000, ZERO_DEP_EXHAUSTED, NCB_ADVISORY via
  R6), then B3 first-match-wins R1–R8 (R1/R2 → REJECT_RECOMMENDED with payout
  0 — human confirms, never auto-REJECTED). POST /api/claims returns the exact
  Part C six-field contract; the decision (matched rule, per-flag reasoning,
  payout breakdown, NCB at stake) persists in claims.flags and is audited as
  a SYSTEM STATUS_CHANGED event. 43 new tests, 137/137 total: every rule, all
  flag boundaries (day 0/14/15, 7/8 days, 0/3/4 days, 75% exact/over, ₹1,00,000
  and ₹25,000 exact/over, payout == NCB), rule priorities (R1>R2, R3>R4,
  R4>R5, R5>R7, R6>R7), duplicate detection through a real second filing
  (reasoning cites the sibling claim_id), zero-dep exhaustion driven via real
  approvals, NCB customer-decision recorded through the ops status change.
  M-6 exclusions have no structured input in the claim shape — R2 stays an
  explicit hook the API never feeds; flagged, not invented. No
  notifications/SLA yet (S9). Level 1 UI untouched.
- 2026-12-12 (S9): B4 outbox + B5 SLA wired. `services/notifications.py`:
  the exact B4 templates only (ACK any new claim; DOCS_MISSING with the
  missing list; APPROVED with the amount; NCB_ADVISORY with payout + NCB at
  stake; REMINDER/AUTO_CLOSED/SLA_BREACH from the SLA job) — status-entry
  templates emit however the status was reached (engine or ops), deduped
  once per claim; REJECT_RECOMMENDED/REJECTED emit NOTHING, ever.
  `services/sla.py`: pure on-demand job with a supplied now — S1 reminders
  (≥72h since last reminder or status_updated_at, cap 3, clock-ordered
  before S2), S2 auto-close (3 reminders + ≥15 days, STATUS_CHANGED event
  by SYSTEM), S3 breach (MANUAL/SENIOR >48h, once per (status,
  waiting_since) episode, to OPS_LEAD). POST /api/admin/run-sla returns the
  exact Part C {"actions": [{claim_id, action}]}, validates the now format
  (tz-aware rejected), not production-guarded (contract endpoint).
  create_claim/change_status write outbox rows inside the same transaction;
  POST /api/claims now returns the claim's real outbox entries. 12 new
  tests, 149/149: every trigger, 72h/15d/48h boundaries (exact vs off-by-1s),
  3-reminder cap, same-now repeat → zero actions globally, episode re-arm,
  ACK-only on rejections, reset clears outbox + counters. Level 1 UI
  untouched; no Level 3.
- 2026-12-12 (S10): the automation is now visible in both apps, all data
  from live API responses (no duplicated business logic in the browser).
  Ops (desktop-first): queue rows awaiting a human get an amber edge +
  REVIEW tag (B3 statuses); the detail desk opens with the engine's decision
  banner (matched rule, outcome sentence, risk-flag chips), an itemised
  payout calculation (per-line gross/dep%/depreciation/after-dep, subtotal,
  deductible, IDV cap / ₹0 floor rows, zero-dep note), the server-computed
  SLA clock (new `sla` block on claim detail — reminders n/3, next reminder,
  auto-close or breach deadline, alerted state), notification outbox history,
  and SYSTEM events labelled "Automated" in the audit trail. Customer
  (mobile-first): "Estimated payout" card in the customer's terms with the
  deduction lines, missing-documents next-step hint, the R6 NCB advisory as
  a decision card (payout vs NCB at stake, PROCEED → review / WITHDRAW →
  closed with NCB preserved) via POST /api/claims/{id}/ncb-decision (409
  when not awaiting; CUSTOMER audit event; no invented B4 template),
  "Automated" chips + friendly reminder copy on the timeline (SLA breach
  alerts excluded — they go to the ops lead only). Backend: detail carries
  `sla`; SLA scheduler optional via SLA_SCHEDULER_ENABLED/SLA_SCHEDULER_
  SECONDS (default off; same run_sla as the on-demand endpoint, so on-demand
  determinism is untouched). 153/153 tests (4 new: detail SLA block, NCB
  decision proceed/withdraw/repeat-guard/guards, scheduler config gate);
  ops build 240 kB (74 gzip), customer 250 kB (77 gzip); both journeys and
  the NCB decision clicked through live in the browser at desktop width,
  zero console errors; structural no-overflow check passed; DB reset to
  seed afterwards. Mobile widths inherit the S6 hardening (tokens, touch
  targets, overflow-wrap) — not re-probed per-width this stage (limitation
  noted below).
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

1. When the official kit arrives: point `DATA_DIR` at it; add a mapping
   adapter only if field names differ; re-run tests; run check_practice.py.
2. Level 3 (only if time remains): one AI agent with tools, human in control
   — the deterministic engine stays authoritative.
