# Custom checks

Each markdown file in this folder is a check Sukkal runs on pull requests, next to its built-in checks.
A file here with the same `name` as a built-in check replaces it.

Sukkal reads this folder from the PR's base branch, so a pull request can't change its own review rules.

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
```

The body is plain instructions: what to look for, and what not to report. Keep each rule something a
reviewer can check by reading the diff. Turn a check on or off in `.sukkal/config.yaml` under `checks:`.
