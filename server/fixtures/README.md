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
