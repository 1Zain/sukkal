# Writing checks

A check is one markdown file. Put your team's checks in `.sukkal/checks/` in your repository; a file
with the same `name` as a built-in check replaces it. List all checks with `sukkal checks`.

## Format

```markdown
---
name: payments
description: Money handling is exact and safe
applies_to: ["payments/**", "billing/**"]   # leave out to run on every changed file
severity: critical                          # the highest severity this check usually reports
default: on                                 # on or off when config.yaml doesn't say
---
- Amounts are integers in the smallest unit (cents); never floats
- Every charge or refund handler is idempotent (safe to run twice)
- Currency is stored next to every amount

Don't report:
- Test fixtures
```

Optional field: `needs: task` runs the check only when a linked task was found; `needs: rules` only
when the repo has a `CLAUDE.md` or `AGENTS.md`.

## What makes a good check

- **Specific rules** someone can verify by reading a diff. "Validate all input" is too vague;
  "every new route handler validates its body with `schemas/`" is checkable.
- **A "Don't report" list.** It's what keeps reviews quiet and trusted.
- **`applies_to`** so the check only runs where it matters — it also saves time and cost. Patterns work
  like `.gitignore`: `*.sql` matches the file name anywhere, `db/**` a folder, and a leading `/` means
  the repo root (`/setup.py` is only the root one).
- **One topic per check**, so the team can turn it off without losing other rules.

## Built-in checks

| Check | Default | Runs on |
|---|---|---|
| bugs, security, tests, performance | on | all files |
| style | off | all files |
| ai-code, privacy, pr-hygiene | on | all files |
| project-rules | on | all files, when the repo has a CLAUDE.md, AGENTS.md or REVIEW.md |
| rules-freshness | on | manifests, CI and tool config, and files a rule file names, when the repo has a CLAUDE.md or AGENTS.md |
| task-fit | on | when a task is linked |
| migrations, api-breaking, dependencies, ci-weakening, infra | on | matching files only |
| error-handling, concurrency, docs, architecture | off | all files |
| accessibility, i18n | off | UI and locale files |

Read any of them in `plugins/sukkal/checks/` for examples.

## Turning rules you repeat into checks

`/sukkal:rules` reads your past review comments, finds advice you gave three or more times, and offers
to write it down as `CLAUDE.md` rules or new checks.
