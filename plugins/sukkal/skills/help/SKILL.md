---
name: help
description: List Sukkal's commands and how to get started.
disable-model-invocation: true
---

Show this, briefly:

**Sukkal — the team lead's trusted advisor.** It reads, checks and prepares; you decide.

| Command | What it does |
|---|---|
| `/sukkal:review <PR>` | Briefing + verified findings for a PR; you pick what to post |
| `/sukkal:post <PR> <numbers>` | Post picked findings as a draft review you submit on GitHub |
| `/sukkal:queue` | PRs waiting for you, riskiest first; `digest` for a short summary |
| `/sukkal:self [PR]` | Developers check their own branch or PR: what to fix, optional polish, ready or not; offers to fix |
| `/sukkal:fix [PR]` | Developers fix the open review comments on their PR; commits after a yes, never pushes; replies "Fixed in …" after the push |
| `/sukkal:feedback <PR> 2:down "why"` | Teach Sukkal what was useful or wrong; three similar reasons become a proposed `REVIEW.md` rule |
| `/sukkal:insights` | Team-level review insights |
| `/sukkal:rules` | Turn your repeated review comments into written rules |
| `/sukkal:config` | Set up Sukkal in a repo: writes or audits `CLAUDE.md`, adds `REVIEW.md`, opens a setup PR |

Review options: `--quick` / `--deep`, `--only security,bugs`, `--skip style`, `--task CU-123`,
`--lang ar`, `--full` (ignore the previous review), `--max 3`.

Getting started: run `/sukkal:config` in your repo, merge the setup PR it opens, then
`/sukkal:review <PR>`. Developers run `/sukkal:self` before asking for review; `/sukkal:review` on a
PR you wrote does the same and posts nothing. After a review, developers run `/sukkal:fix`; leads say
"fix 2" when posting to hand the author a ready fix.
