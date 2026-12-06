# Review instructions

<!--
Sukkal template: rules for code review only. Project knowledge for every task (commands, layout,
conventions) belongs in CLAUDE.md. Sukkal and Claude Code Review both read this file from the base
branch: the root file, plus a REVIEW.md in the folders of changed files.
Keep it short. Leave out any section you have nothing real to say in.
-->

## What each severity means here

<!-- Only if the defaults don't fit, e.g. for a docs repo or a prototype.
- Critical: …
- Style, naming and refactoring suggestions are Nit at most. -->

## Do not report

<!-- What CI already enforces, and files nobody reviews.
- Anything CI already checks: <lint / formatting / type errors, from the CI workflow>
- Generated files under `<folder>/`
-->

## Always check

<!-- Team rules a diff can show, one per line.
- New API routes have an integration test.
- Database queries are scoped to the caller's tenant.
-->

## Cap the nits

<!-- e.g. Report at most five Nits per review. -->
