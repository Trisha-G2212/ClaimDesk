# DECISION_LOG.md

Per the official template: one line per real choice, timed, "I chose X over Y
because Z". Keep to 5–8 lines by submission; add lines as we go, including
course changes.

1. 12:00: I chose a modular monolith (one FastAPI service with routers/services layers) over microservices because the buildathon requires exactly three processes and Level 2 drops into one service without restructure.
2. 12:01: I chose SQLModel over raw sqlite3 because its Pydantic models double as API schemas, cutting duplication, while still exposing plain SQLAlchemy when Level 2 needs precise queries.
3. 12:02: I designed the audit trail as a single claim_events table serving both ops history and the customer timeline over two separate logs, because one source of truth guarantees the customer sees exactly what ops records.
4. 12:03: PROVISIONAL (needs kit/PO confirmation): estimate lines are entered per part with a type from the M-4 depreciation table (plastic/rubber, fibreglass, glass, paint, labour, metal) because the rules depreciate by part type; field names to be matched to practice_claims.json when the kit arrives.
5. 12:04: PROVISIONAL (needs kit/PO confirmation): ops may set any status from the seeded vocabulary rather than a restricted transition graph, because the Level 1 spec only says "change the status"; a transition guard can be added without schema change.
6. 12:05: I start the claims table with nullable flags/estimated_payable_inr columns and an unused notifications outbox now, over adding them later, because Level 2 then needs no migration and the Level 1 API shape stays stable.
7. 12:06: With the official kit unavailable, I chose clearly labelled synthetic dev fixtures derived from the PDF rules over waiting, because every Level 1 screen can be built against the shapes the PDFs define; fixtures live in server/fixtures/ (separate from official data), and the seed loader will read a configurable DATA_DIR so the official kit imports later without code changes.
8. 13:35: I store money as integer rupees and timestamps as IST ISO-8601 strings without a timezone suffix over floats and tz-aware datetimes, because the rules round to the nearest rupee and the API contract expects unsuffixed IST timestamps.
9. 13:36: I gate POST /api/admin/reset to non-production environments (403 otherwise) because a destructive endpoint must never be reachable when real evaluation data is live.
10. 13:37: I let only APPROVED/SETTLED fixture claims carry a decided payable amount over inventing engine outputs for the rest, because payouts before Level 2 exists must look human-decided, not pre-computed.
11. 13:38: PROVISIONAL (needs kit/PO confirmation): a freshly filed claim starts at status SUBMITTED before triage, and the fixture JSON shape is our documented contract — the official kit may need a field-mapping adapter in the seed loader.
12. 13:41: I made policy verification fail closed — an unknown policy number and a registration mismatch return the same 404 — over field-specific errors, because confirming the registration while the policy number has a typo would leak data in the guided filing flow.
13. 13:51: I persist document slots as the B1-required set for the claim type unioned with what the customer ticks (provided = ticked) over storing only ticked items, because the ops detail screen must show which required documents are missing without running Level 2 logic.
14. 13:52: I generate tracking IDs as CL-#### sequential from the database (retry on race) over random UUIDs, because the problem statement shows CL-style ids, they stay readable on the ops queue, and uniqueness is enforced by the DB constraint, not the generator. Notes deliberately never move status_updated_at, protecting the Level 2 SLA clock (B5).
