---
name: config
description: Set up Sukkal for a repository by answering a few questions — profile, languages, checks, task tracker — and draft the project's CLAUDE.md. Use when someone wants to configure or install Sukkal in a repo.
argument-hint: "[show]"
allowed-tools: Bash(sukkal doctor) Bash(sukkal init *) Bash(sukkal checks *) Bash(sukkal config *) Read Grep Glob
---

# Set up Sukkal in this repo

Arguments: `$ARGUMENTS`

If the argument is `show`: run `sukkal config` and `sukkal checks`, explain the resolved settings
briefly, and stop.

Otherwise (if `sukkal` isn't found, use `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal"`):

1. **Check the setup**: run `sukkal doctor`. Fix-or-explain each ✘ line before going on (e.g.
   `gh auth login`).
2. **Add the templates**: run `sukkal init`. It creates `.sukkal/config.yaml`, `.sukkal/severity.md`,
   `.sukkal/checks/README.md` and `CLAUDE.md`, and keeps files that already exist.
3. **Ask the lead** (one AskUserQuestion call, up to 4 questions):
   - Review depth: quick / standard / deep
   - Report language and PR comment language (e.g. English, Arabic)
   - Task tracker: none / ClickUp / Jira / Linear / Asana / monday.com / Azure DevOps / GitHub Issues
   - Extra checks to turn on (multi-select): error-handling, concurrency, accessibility, i18n, docs,
     architecture, style
4. **Write `.sukkal/config.yaml`** from the answers (edit the file; keep its comments). For a tracker,
   set `task_tracker.tool` and a matching `id_pattern`, e.g. ClickUp `CU-[a-z0-9]+` (or `#[a-z0-9]{7,9}`),
   Jira `[A-Z][A-Z0-9]+-[0-9]+`, Linear `[A-Z]{2,5}-[0-9]+`, GitHub Issues `#[0-9]+`. Ask the lead for
   their real ID format if unsure.
5. **Task tracker connection**: if a tracker was picked, read
   `${CLAUDE_PLUGIN_ROOT}/reference/task-trackers.md` and show the lead the MCP setup command for it, to
   run themselves, then `/mcp` to sign in. Don't run it for them.
6. **Draft CLAUDE.md** — if the repo already keeps its rules in `AGENTS.md`, `sukkal init` leaves
   CLAUDE.md out and Sukkal reads `AGENTS.md`; offer to improve that file instead. Otherwise offer it:
   "Want me to draft CLAUDE.md from the code?" If yes, explore the repo (structure, main modules, how tests and lint run, error and logging patterns, risky areas) and fill
   the template's sections with what you can see, marking guesses with `<!-- check: … -->`. Never
   invent incidents or rules.
7. **Finish**: list the files changed and remind the lead to commit them and merge into the default
   branch — Sukkal reads its rules from a PR's base branch, so changes in an open PR don't apply to
   that PR.
