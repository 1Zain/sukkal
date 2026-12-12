<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/sukkal-hero-dark.svg">
    <img src="assets/brand/sukkal-hero-light.svg" alt="Sukkal 𒈛: the team lead's trusted advisor for Claude Code" width="830">
  </picture>
</p>

# Sukkal: AI code review for pull requests, in Claude Code

[![CI](https://github.com/1Zain/sukkal/actions/workflows/ci.yml/badge.svg)](https://github.com/1Zain/sukkal/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Version](https://img.shields.io/badge/version-0.3.0--rc.5-12838A.svg)

> **The team lead's trusted advisor.** It reads, checks and prepares; the lead decides.

Sukkal is a free, open-source **AI code review assistant** for **team leads and reviewers**, built as a
[Claude Code](https://code.claude.com) plugin. It reviews GitHub pull requests: it helps you understand
any PR fast, shows only the few findings that matter, each with `file:line` evidence, and posts nothing
until you pick it. **Developers** use the same rules on their own work before asking for review.

> **Status:** 0.3.0-rc.5 — release candidate: Windows support, automatic mode tested on GitHub,
> published benchmarks, an independent verifier, learning from replies, quick reviews of small PRs,
> the fix loop, developer mode and smart setup.
> Tested end to end on 51 pull requests ([results](tests/e2e/RESULTS.md)), on real repositories and
> on public benchmarks ([wins and losses](docs/benchmarks.md)). See the [changelog](CHANGELOG.md).

## The name

**Sukkal** (said *sook-KAHL*) is a Sumerian word from ancient Iraq, about 4,500 years old. It means the
**trusted advisor**, often translated "vizier": the official who prepared matters, gave counsel, and
acted only after the decision was made. It is written with one cuneiform sign, 𒈛, which also means
"to refine"; that sign is Sukkal's logo. In this tool, **the team lead decides; Sukkal reads, checks
and prepares.**

## What it does

```
/sukkal:review 123
```

```
acme/api#123 · Add refund endpoint · CU-8abc12
Risk: HIGH (touches sensitive areas, includes database migrations) · Effort: ~25 min · 14 files (+420 / −60)

What it does
  Adds POST /refunds, a refunds table, and refund emails.
Task fit
  ✅ 3 of 4 criteria   ❌ "partial refunds" missing   ⚠️ extra: invoice PDF changes
Start here
  1. payments/refund.ts — the refund logic   2. db/migrations/0042_refunds.sql   3. api/routes.ts
What else could break
  ⚠️ chargeAmount() — signature changed · used in 2 places outside the diff: billing/invoice.ts:41, …
Findings (3)
  1. 🔴 Critical  Refund amount not checked against the original charge
     payments/refund.ts:88 · confidence: high · check: bugs
  2. 🟠 Major     Migration locks the payments table while it runs
  3. 🟡 Minor     Error message exposes the internal charge ID
Suggested verdict: Request changes

Checked: bugs, security, tests, migrations on 14 files
Not checked: 1 file (package-lock.json)

→ Which findings should I post as a draft review? (e.g. 1,2)
```

- **Briefing first** — what the PR does, its risk and effort, and where to start reading.
- **Few, verified findings** — each check runs in parallel; a second agent re-checks every finding
  against the code; each one has `file:line` evidence and a confidence level.
- **Sees past the diff** — finds the code elsewhere in the repo that calls what the PR removed, renamed
  or changed, and checks it still works. Any language; nothing is uploaded or run.
- **You decide** — picked findings become a *pending* GitHub review under your name, to edit and submit.
  When a PR has no problems, Sukkal leaves one "✅ Code review passed" comment (never an approval);
  set `on_pass: ask` or `off` to change that.
- **Fits your team** — every check is a markdown file; settings are layered (org → repo → you → flags)
  and read from the base branch.
- **Sets itself up** — `/sukkal:config` scans the repo, writes `CLAUDE.md` from the code (or audits the
  one you have for stale paths and commands), adds `REVIEW.md` for review-only rules, and opens one setup
  PR for you to merge.
- **Checks the task** — reads the linked ClickUp / Jira / Linear / Asana / monday.com / Azure DevOps /
  GitHub issue and shows what's done, missing or extra.
- **Hands over a ready fix** — say "fix 2" when you post: the author gets a committable suggestion,
  or a fix PR into their branch for bigger fixes. Never a push to their branch.
- **Gets quieter over time** — learns from what you post, fix and reject, and mutes checks your team
  keeps ignoring. When the author replies "won't fix because …" and the reason holds up, the finding is
  dropped; three similar reasons become a proposed `REVIEW.md` rule, in a PR you merge.
- **Says what it didn't check** — every briefing ends with what was checked and what was skipped, and
  tiny or docs-only PRs get one quick pass.

### For developers

```
/sukkal:self          # your branch, with uncommitted changes and new files
/sukkal:self 123      # your pushed PR, with its CI status and open review comments
/sukkal:fix           # fix the open review comments on your PR
```

The same checks and rules your lead's review uses, so you fix things before anyone else looks. You get
**Fix before review** (the lead's bar), **Polish** (optional: error handling, naming, docs) and a ready
check, then Sukkal offers to fix what you pick. It commits only after you say yes and never pushes.
Nothing is posted; `/sukkal:review` on your own PR does the same.

After the review, `/sukkal:fix` lists the open comments (from your lead, a teammate or Sukkal), fixes
the ones you pick, commits after your yes and never pushes. Once you push, it can reply
"Fixed in `abc1234`" on each thread; the reviewer resolves them.

## Commands

| Command | What it does |
|---|---|
| `/sukkal:review <PR>` | Briefing + verified findings; you pick what to post |
| `/sukkal:post <PR> <numbers>` | Post picked findings as a pending review |
| `/sukkal:queue` | PRs waiting for you, riskiest first; `digest` for a daily summary |
| `/sukkal:self [PR]` | Developers check their own branch or PR before asking for review, and fix what they pick |
| `/sukkal:fix [PR]` | Developers fix the open review comments on their PR, then reply "Fixed in …" |
| `/sukkal:feedback <PR> 2:down "why"` | Teach Sukkal what was useful or wrong; three similar reasons become a proposed `REVIEW.md` rule |
| `/sukkal:insights` | Team-level insights: what reviews find and where |
| `/sukkal:rules` | Turn your repeated review comments into written rules |
| `/sukkal:config` | Set up Sukkal in a repo: writes or audits `CLAUDE.md`, adds `REVIEW.md`, opens a setup PR |

Options: `--quick` / `--deep`, `--only security,bugs`, `--skip style`, `--task CU-123`, `--lang ar`,
`--max 3`, `--full`. See [docs/commands.md](docs/commands.md).

## Install

Requirements: Claude Code, the [GitHub CLI](https://cli.github.com) (`gh auth login`), Python 3.9+.
Works on macOS, Linux and Windows ([Windows setup](docs/windows.md)).

```bash
claude plugin marketplace add 1Zain/sukkal
claude plugin install sukkal@sukkal
```

Then, in your repository: `/sukkal:config`. Full guide: [docs/getting-started.md](docs/getting-started.md).

## Docs

- [Getting started](docs/getting-started.md)
- [Sukkal on Windows](docs/windows.md)
- [Commands](docs/commands.md)
- [Configuration](docs/configuration.md)
- [Writing checks](docs/writing-checks.md)
- [Task trackers](docs/task-trackers.md)
- [Daily digest](docs/digest.md)
- [Automatic mode (CI)](docs/automatic-mode.md)
- [Measure your review baseline](docs/baseline.md)
- [Security and privacy](docs/security.md)
- [Benchmarks](docs/benchmarks.md): every result, wins and losses
- [Roadmap](ROADMAP.md): what's next

## Questions

**How is Sukkal different from other AI code review tools?** It runs inside your own Claude Code, so
there is no separate service to sign up for. It posts nothing until you pick it, and it never approves
or merges. It is free and open source (Apache-2.0), and its [benchmarks](docs/benchmarks.md) show the
losses as well as the wins.

**Can it review every pull request automatically?** Yes: [automatic mode](docs/automatic-mode.md) runs
it in GitHub Actions and posts one summary comment per pull request.

**Which languages and platforms?** Any programming language. Pull requests on GitHub today; GitLab is on
the [roadmap](ROADMAP.md).

## Repo layout

```
.claude-plugin/marketplace.json   # this repo is a plugin marketplace
plugins/sukkal/                   # the plugin users install
├── skills/                       # /sukkal:* commands (review/pipeline.md is the shared pipeline)
├── agents/                       # check-runner and verifier subagents
├── checks/                       # 22 built-in checks (markdown)
├── bin/sukkal                    # command line, on Claude Code's PATH while the plugin is enabled
├── scripts/sukkal_cli/           # the command line's code (Python standard library only)
├── scripts/baseline.py           # review baseline metrics
├── defaults/config.yaml          # built-in settings
├── templates/                    # files users copy into their repos
└── reference/                    # docs the skills read at runtime
docs/                             # user documentation
tests/                            # unit tests
ROADMAP.md                        # where Sukkal is going
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) (pull requests go into `develop`) and how releases are made in
[RELEASING.md](RELEASING.md).

## License

[Apache License 2.0](LICENSE) © 2026 1Zain. See [NOTICE](NOTICE).

Security issues: see [SECURITY.md](SECURITY.md). Community rules: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
