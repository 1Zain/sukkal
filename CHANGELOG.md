# Changelog

## 0.1.0 — Unreleased

First functional pre-release: every phase in PLAN.md is implemented. Not yet tried on real teams.

### Phase 1 — Core review
- `/sukkal:review`: briefing (what it does, risk, effort, reading order, skim list, what's good,
  questions, suggested verdict) and verified findings with `file:line` evidence and confidence.
- Parallel `check-runner` subagents per check group and a `verifier` subagent that drops weak findings.
- `/sukkal:post` and `sukkal post`: picked findings become a **pending** GitHub review with inline
  comments and suggestion blocks; findings outside the diff go in the review body.
- Layered settings: defaults → profile → organization (`<owner>/.github`) → repo (base branch) →
  personal → flags. Profiles `quick`, `standard`, `deep`.
- `/sukkal:config`, `sukkal init` and `sukkal doctor` for setup.
- The `sukkal` command line (`bin/sukkal`), Python standard library only.

### Phase 2 — Project and task context
- Task fit via MCP for ClickUp, Jira, Linear, Asana, monday.com and Azure DevOps, and GitHub Issues
  via `gh`; task ID detection from branch, title or description; `--task` override.
- 20 built-in checks, path-scoped where it makes sense: migrations, API breaking changes, privacy,
  dependencies, CI weakening, infra, AI-written code, PR hygiene and more.
- Moved-code detection; review rules always read from the base branch.

### Phase 3 — Workflow
- `/sukkal:queue`: PRs waiting on you, riskiest and oldest first, with who is blocking.
- Daily digest (`/sukkal:queue digest`, `--slack`, `--webhook`).
- Re-reviews cover only new commits, report fixed and still-open findings, and never re-raise
  dismissed ones.
- `/sukkal:self` for authors.

### Phase 4 — Learning and insights
- `/sukkal:feedback`; posted, fixed and dismissed findings feed learning; auto-mute for checks the team
  keeps rejecting.
- `/sukkal:rules`: mines your past review comments for repeated advice.
- `/sukkal:insights`: team-level report, optionally with review-time metrics.

### Phase 5 — Launch preparation
- CI (unit tests on Python 3.9 and 3.12, plugin validation), CONTRIBUTING guide, issue and PR templates.
- Optional automatic mode: GitHub Actions template that keeps one summary comment per PR.
- Documentation in `docs/`.

### Earlier
- Project skeleton, templates (`CLAUDE.md`, `severity.md`, `config.yaml`) and `scripts/baseline.py`.
