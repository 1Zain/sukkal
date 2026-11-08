---
name: help
description: List Sukkal's commands and how to get started.
disable-model-invocation: true
---

Show this, briefly:

**Sukkal — the team lead's vizier.** It reads, checks and prepares; you decide.

| Command | What it does |
|---|---|
| `/sukkal:review <PR>` | Briefing + verified findings for a PR; you pick what to post |
| `/sukkal:post <PR> <numbers>` | Post picked findings as a draft review you submit on GitHub |
| `/sukkal:queue` | PRs waiting for you, riskiest first; `digest` for a short summary |
| `/sukkal:self` | Authors check their branch before asking for review |
| `/sukkal:feedback <PR> 2:down` | Teach Sukkal what was useful or wrong |
| `/sukkal:insights` | Team-level review insights |
| `/sukkal:rules` | Turn your repeated review comments into written rules |
| `/sukkal:config` | Set up Sukkal in a repo |

Review options: `--quick` / `--deep`, `--only security,bugs`, `--skip style`, `--task CU-123`,
`--lang ar`, `--full` (ignore the previous review), `--max 3`.

Getting started: run `/sukkal:config` in your repo, fill in `CLAUDE.md`, merge it, then
`/sukkal:review <PR>`.
