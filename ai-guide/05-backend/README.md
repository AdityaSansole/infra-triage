# 05 · Backend and database

[Project map](../README.md) · [API](../../api.py) · [Tests](../../test_system.py)

**Goal** — Keep the request contract and stored case history consistent.

| Route | Behavior |
|---|---|
| POST /triage | Validates one snapshot, analyzes it and inserts one case. The optional generate flag requests a draft |
| GET /history | Returns newest cases first, default 200 and maximum 1,000 |
| POST /demo | Inserts 16 synthetic examples each time |

The `cases` table has an integer ID, UTC ingestion timestamp, evidence JSON and result JSON. SQLAlchemy defaults to local SQLite in `triage.db`. `DATABASE_URL` selects another database. Importing the API creates missing tables.

**Check changes** — Run `python -m pytest -q test_system.py`. Test invalid percentages, extra fields, masking, abstention and generator failure. When changing a field, check the collector, dashboard and SQL query. Preserve older rows or provide a migration. Keep tests isolated from user history.
