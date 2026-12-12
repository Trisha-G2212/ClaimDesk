# server/fixtures — SYNTHETIC development data

These files are **not** official buildathon data. They are synthetic fixtures
authored by the ClaimDesk team, derived only from the rules published in
`ACKO_Reference/2-Rules-and-API-Contract.pdf` (Parts A–B) and the shapes
implied by `1-Problem-Statement.pdf`. Every record (IDs, names, amounts,
dates) is invented for development.

- **Purpose:** unblock Stages 1–6 until the official student kit is available.
- **Isolation:** business logic must never depend on specific fixture records.
- **Replacement:** the seed loader reads a configurable `DATA_DIR`; when the
  official kit arrives, point it at the official directory — no code changes.

## Files & shape contract

| File | Rows | Shape (keys per row) |
| --- | --- | --- |
| `policies.json` | 12 | `policy_number, vehicle_registration, make, model, first_registration_date, idv_inr, start_date, end_date, zero_dep_addon, ncb_percent, base_od_premium_inr` |
| `garages.json` | 8 | `name, city, network` |
| `seed_claims.json` | 13 | `claim_id, policy_number, garage, claim_type, incident_date, reported_at, description, status, estimated_payable_inr, created_at, status_updated_at, documents[{type, provided}], estimate_lines[{part, part_type, amount_inr}], events[{actor, kind, from_status, to_status, note, created_at}]` |

Variation built in on purpose (for demos and later automation tests): vehicle
ages covering every M-4 metal bracket (0/5/10/15/25/35/40%), zero-dep on and
off, NCB 0–45%, network and non-network garages, late intimation, an incident
5 days after policy start, and all statuses named in the playbook (B1–B5).
`estimated_payable_inr` is set only on APPROVED/SETTLED claims (a human decided
those before Level 2 exists); the engine fills the rest.

