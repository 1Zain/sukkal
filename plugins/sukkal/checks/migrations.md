---
name: migrations
description: Database migrations are safe to deploy and roll back
applies_to: ["**/migrations/**", "**/migrate/**", "**/alembic/**", "**/db/schema*", "*.sql", "**/prisma/schema.prisma"]
severity: critical
default: on
---
Migrations run against production data while old and new code may both be live.

Look for:
- Not backward compatible: dropping or renaming a column/table the currently deployed code still uses
- Adding a NOT NULL column without a default on a table that has rows
- Long locks on large tables: adding indexes without `CONCURRENTLY` (Postgres), rewriting tables,
  changing column types in place
- Data migrations mixed with schema changes in one transaction on large tables
- No down / rollback path where the project normally has one, or a rollback that loses data
- Indexes missing for columns the PR starts filtering or joining on
- Migration order or naming that conflicts with the project's convention

Don't report:
- Style of migration files
- Changes to tables that are clearly new in this PR (no existing rows yet)
