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
