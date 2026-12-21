---
name: demo-db-migrations
description: "Write, test and roll out a database schema migration. Use when a change touches the schema."
---

# Database migrations

1. Write one migration per schema change, with a rollback.
2. Add new columns as nullable, backfill them in batches, then add the constraint.
3. Create indexes concurrently so writes are not blocked.
4. Run the migration and its rollback against a copy of staging.
5. Drop a column only after a release that no longer reads it.
