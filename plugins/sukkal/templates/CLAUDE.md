# <Project name>

<!--
Sukkal template: project knowledge for reviewers.
Copy this file to the root of your repository as CLAUDE.md and fill in each section.
Claude Code reads it on every task, and Sukkal reads it on every review, so a change
that breaks a rule written here becomes a finding.
Keep it short and specific: one clear rule beats a paragraph of advice.
Delete these comments and any section that doesn't apply.
-->

## What this project is

<!-- Two or three sentences: what it does, who uses it, what matters most (speed, safety, money, data…). -->

## Architecture

<!--
The main parts and how they talk to each other. Name the directories.
Example:
- `api/` — HTTP handlers. Thin: validate input, call a service, return.
- `services/` — business logic. No HTTP or database code here.
- `db/` — queries and migrations. Every query goes through `db/repo.ts`.
-->

## Commands

<!--
How to build, test and lint, so reviewers know what CI already covers.
Example:
- Test: `npm test`
- Lint: `npm run lint` (runs in CI — don't report lint issues in review)
-->

## Conventions

<!--
Rules the team follows. Write each as one line someone can check.
Examples:
- Errors: never swallow an exception; log it with the request ID and rethrow or return an error.
- Logging: never log emails, tokens, passwords or full request bodies.
- Names: functions are verbs (`createInvoice`), booleans start with `is`/`has`.
- Tests: every bug fix comes with a test that fails without the fix.
-->

## Danger zones

<!--
Places where a small mistake is expensive. Reviews look harder here.
Examples:
- `payments/` — money. Amounts are integers in cents; never use floats.
- `db/migrations/` — must work with the code that is currently deployed.
- `auth/` — every route needs a permission check.
Past incidents worth remembering (one line each, with the date):
- 2026-03 — refund sent twice because the handler was not idempotent.
-->

## Review notes

<!--
What reviewers should and shouldn't spend time on.
Examples:
- Ignore: generated files in `src/gen/`, lockfiles, anything CI already checks.
- Always check: new API routes have an integration test.
- Always check: feature flags are removed once a feature is fully released.
-->

## Glossary

<!--
Domain words a newcomer (or a reviewer) wouldn't know.
Example:
- Settlement — the daily batch that moves captured payments to merchants.
-->
