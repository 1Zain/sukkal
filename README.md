# Sukkal 𒈛

> **The team lead's vizier.** It reads, checks and prepares; the lead decides.

Sukkal is a code review assistant for **team leaders and reviewers**, built as a [Claude Code](https://code.claude.com) plugin. It helps you understand any pull request fast, see only what matters, and respond in minutes — and nothing is posted without your approval.

> **Status:** early development. Nothing is usable yet. See [PLAN.md](PLAN.md) for the research and the roadmap.

## The name

**Sukkal** is a Sumerian word from ancient Iraq, about 4,500 years old. It means **the vizier**: the ruler's trusted advisor, who prepared matters, gave counsel, and carried out orders only after the ruler decided.

In this tool, **the team lead is the ruler, and Sukkal is the vizier.**

## What it will do

- **Brief you first** — what the PR does and why, its risk, how long it will take, and where to start reading.
- **Show only what matters** — a few findings, each with evidence (`file:line`) and a confidence level.
- **Let you decide** — pick the findings you want, and Sukkal posts them as a draft review under your name.
- **Fit your team** — every check is a markdown file you can turn on or off, and settings live in your repo.
- **Check the task** — read the linked task (ClickUp, Jira, Linear, …) and show what's done, missing or extra.

## Planned commands

| Command | What it does |
|---|---|
| `/sukkal:review <PR>` | Review a pull request and show the briefing |
| `/sukkal:post` | Post the findings you picked as a draft review |
| `/sukkal:queue` | List PRs waiting for you, riskiest first |
| `/sukkal:config` | Set up Sukkal for a repo by answering a few questions |
| `/sukkal:self` | Let authors check their own PR before asking for review |

## Install (once released)

```bash
claude plugin marketplace add 1Zain/sukkal
claude plugin install sukkal@sukkal
```

## Repo layout

```
.claude-plugin/marketplace.json   # this repo is a plugin marketplace
plugins/sukkal/                   # the plugin users install
├── .claude-plugin/plugin.json
├── skills/                       # /sukkal:* commands
├── agents/                       # subagents used by the review pipeline
├── checks/                       # built-in checks (markdown)
├── defaults/config.yaml          # built-in default settings
├── templates/                    # templates users copy into their repos
└── scripts/                      # helpers for GitHub
docs/                             # documentation
PLAN.md                           # research summary and roadmap
```

## License

To be decided before the public release.
