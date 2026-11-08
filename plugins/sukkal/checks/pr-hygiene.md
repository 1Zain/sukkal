---
name: pr-hygiene
description: The PR is reviewable — focused, explained, and safe to roll back
severity: minor
default: on
---
Use the PR metadata in the context (size, files, description) as well as the diff.

Look for:
- **Too big to review well**: more than ~400 changed lines or 20 files, or several unrelated changes.
  Suggest a concrete split ("1: the migration, 2: the API, 3: the UI").
- **Unclear purpose**: you can't say in one sentence what the PR does; empty or copy-pasted description.
- **Risky with no rollback plan**: migrations, data changes, infra or payment changes with nothing
  saying how to undo them or roll out safely (feature flag, staged rollout).
- **Mixed refactoring and behavior changes** that make the real change hard to see.

Report these at Minor unless the size or risk really blocks a safe review (then Major).
Put the location on the most relevant file (e.g. the first migration file).

Don't report:
- Small PRs with short descriptions
- Commit message style
