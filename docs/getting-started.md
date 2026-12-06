# Getting started

## What you need

- [Claude Code](https://code.claude.com) — Sukkal runs inside it, on your own Claude plan
- The [GitHub CLI](https://cli.github.com), logged in: `gh auth login`
- Python 3.9 or newer (`python3 --version`); nothing else to install

## 1. Install the plugin

```bash
claude plugin marketplace add 1Zain/sukkal
claude plugin install sukkal@sukkal
```

Or inside Claude Code: `/plugin marketplace add 1Zain/sukkal`, then `/plugin install sukkal@sukkal`.

## 2. Set up your repo

Open Claude Code in your repository and run:

```
/sukkal:config
```

It checks your setup, adds the templates, asks a few questions (review depth, languages, task
tracker, extra checks) and can draft your `CLAUDE.md` from the code. If your repo already keeps its
rules for AI tools in `AGENTS.md`, Sukkal reads that instead.

Then **edit `CLAUDE.md`**. This is the most important step: it's how Sukkal knows your architecture,
conventions and danger zones. Commit and merge it into your default branch — Sukkal reads its rules
from the PR's base branch.

## 3. Review a pull request

```
/sukkal:review 123
```

You get a briefing first — what the PR does, its risk, how long it will take, where to start reading —
then a short, numbered list of verified findings. Nothing is posted yet.

No setup at all? Reviews still work with built-in defaults; the first review of such a repo ends with a
one-time tip pointing to `/sukkal:config`.

Reply with the numbers you want (e.g. `1,3`), `all` or `none`. Sukkal creates a **pending** review on
GitHub: only you can see it until you open it, edit anything you like, and submit.

## 4. Make it yours

- Too much noise? `/sukkal:review 123 --quick`, lower `max_comments`, or turn checks off in
  `.sukkal/config.yaml`.
- Tell Sukkal when a finding was wrong: "2 was wrong" or `/sukkal:feedback 123 2:down`. Checks your
  team keeps rejecting get muted automatically.
- Add your own rules as checks in `.sukkal/checks/` — see [writing checks](writing-checks.md).
- Link your task tracker so reviews check the code against the task — see [task trackers](task-trackers.md).

## 5. Every day

- `/sukkal:queue` — what's waiting for you, riskiest first. `/sukkal:queue digest` for a summary.
- `/sukkal:self` — developers check their own branch (or `/sukkal:self 123` for their PR) before
  asking for review: what to fix, optional polish, and an offer to fix it. Nothing is posted.
- `/sukkal:insights` — what your reviews find, team-level.

Next: [commands](commands.md) · [configuration](configuration.md) · [security & privacy](security.md)
