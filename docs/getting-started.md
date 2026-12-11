# Getting started

## What you need

- [Claude Code](https://code.claude.com) — Sukkal runs inside it, on your own Claude plan
- The [GitHub CLI](https://cli.github.com), logged in: `gh auth login`
- Python 3.9 or newer (`python3 --version`); nothing else to install

On Windows, see [Sukkal on Windows](windows.md) for the same list with Windows install commands.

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

It scans the repo (languages, frameworks, test and lint commands, what CI runs, generated folders,
task IDs in your branches), then:

- **No `CLAUDE.md`?** It writes one from the code: your folders, real commands, conventions and danger
  zones. Never an empty template. If you keep rules in `AGENTS.md`, Sukkal uses that.
- **Already have one?** It audits it: paths and commands that no longer exist, vague rules, missing danger
  zones, rules repeated across files, files over 200 lines. You pick the changes.
- **`REVIEW.md`**: review-only rules, such as "don't report what CI already checks".
- **Settings**: checks that fit your stack, files to skip, your task tracker — all in one proposal.

Say OK and it opens **one setup PR**. Your checkout isn't touched. Read it, edit anything, and merge it:
Sukkal reads its rules from a PR's base branch, so they apply once the PR is merged.

## 3. Review a pull request

```
/sukkal:review 123
```

You get a briefing first — what the PR does, its risk, how long it will take, where to start reading —
then a short, numbered list of verified findings. Nothing is posted yet.

No setup at all? Reviews still work with built-in defaults; the first review of such a repo offers to
set it up: say "set it up".

Reply with the numbers you want (e.g. `1,3`), `all` or `none`. Sukkal creates a **pending** review on
GitHub: only you can see it until you open it, edit anything you like, and submit.

Want the author to get a ready fix? Add "fix 3": Sukkal adds a committable suggestion to that finding,
or, for a bigger fix and after your yes, opens a PR into the author's branch (`sukkal/fix-<PR>`) that
they can merge.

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
- `/sukkal:fix` — developers work through the open review comments on their PR: Sukkal fixes the ones
  they pick, commits after a yes, and after they push replies "Fixed in `abc1234`" on each thread.
- `/sukkal:insights` — what your reviews find, team-level.

Next: [commands](commands.md) · [configuration](configuration.md) · [security & privacy](security.md)
