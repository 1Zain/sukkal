# Severity levels

<!--
Sukkal template: what each severity means in this repository.
Copy this file to .sukkal/severity.md and adjust the examples to your project.
Sukkal uses it to decide how serious each finding is, and the `max_comments` cap
keeps the most serious findings first. Delete these comments when you're done.
-->

## 🔴 Critical — must fix before merge

The change can break production, lose or leak data, or cost money.

- Wrong results in core logic (wrong amount, wrong user, wrong permission)
- Security holes: missing auth check, injection, secrets in code, data exposed to the wrong user
- Data loss or corruption; migrations that can't run against the deployed code
- Anything that makes CI weaker: removed or skipped tests, lowered coverage, disabled checks

## 🟠 Major — should fix before merge

The change works today but will likely cause a bug, an outage or real pain soon.

- Missing error handling on a path that will fail in real use
- Missing tests for new behavior or for a bug fix
- Performance problems on a hot path (N+1 queries, unbounded loops, large payloads)
- Breaking changes to a public API without a migration path
- Duplicating code that already exists in the project

## 🟡 Minor — fix now or in a follow-up

Worth mentioning, but not worth blocking the PR.

- Confusing names or structure that will slow the next reader
- Small edge cases with low impact
- Missing docs for a new option or behavior

## ⚪ Nit — optional

Personal preference or polish. Prefix the comment with "Nit:".

- Wording, small style choices that no tool enforces

## Never report

- Anything a linter, formatter or type checker in CI already catches
- Issues that existed before this PR, unless the PR makes them worse
- Generated files, lockfiles and vendored code
- Style preferences not written in CLAUDE.md

## Evidence rule

Every finding must point to the exact `file:line` and say why it is a problem.
If a claim depends on code outside the diff, cite that code too. No citation, no finding.
