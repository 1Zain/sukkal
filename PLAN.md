# Sukkal — Research Summary & Build Plan

> **Sukkal — the team lead's vizier.** It reads, checks and prepares; the lead decides.
>
> An open-source code review assistant for **team leaders and reviewers**: understand any PR fast, see only what matters, and respond in minutes — with the reviewer always in control.
>
> Built as a Claude Code plugin, for any team and any project. Date: 2026-11-08.

---

## 0. The name

**Sukkal** (𒈛) is a Sumerian word from ancient Iraq, about 4,500 years old. It means **the vizier**: the ruler's trusted advisor, who prepared matters, gave counsel, and carried out orders only after the ruler decided. The most famous sukkal was Ninshubur, the loyal advisor of the goddess Inanna.

That is the tool's idea: **the team lead is the ruler, Sukkal is the vizier.**

Name check (2026-11-08): 9 small GitHub repos, free on npm, no software company found. Do a proper trademark check before the public launch.

---

## Status — 0.3.0 release candidates (2026-12-12)

Phases 0–13 are built; the latest release is `v0.3.0-rc.5` (2026-12-12, see `CHANGELOG.md`). Tested end
to end on a 51-PR sandbox (`tests/e2e/RESULTS.md`), on a real Go project (Bridgr), with a real ClickUp
workspace and on public benchmarks (`docs/benchmarks.md`). `v0.3.0-rc.5` is the last 0.3 release:
there is no `v0.3.0` final, because nobody else can use a release while the repo is private. Next, in
this order: Phase 14 (open-source launch as a public beta) → `v0.4.0`, with no date: the repo goes
public when everything is done; Phase 15 (real teams and public users) → `1.0`. GitLab comes after the
launch; the web UI is dropped. The license is decided: Apache-2.0.

Differences from the original design below:
- Two subagents (`check-runner`, `verifier`) instead of four: gathering is done by the `sukkal` command
  line, and the main skill writes the briefing.
- The deterministic work (config layers, diff parsing, risk, queue, posting, state) is a small Python
  command line, `plugins/sukkal/bin/sukkal`, using only the standard library.
- Review state and bundles live in `~/.sukkal` (`$SUKKAL_HOME`), so they survive plugin reinstalls.
- Organization settings come from `<owner>/.github` → `sukkal/config.yaml`.

---

## 1. The goal in one sentence

Cut the time a team lead needs to review a PR **without** lowering quality — by doing the reading, checking and preparation for them, and letting them decide what to post.

---

## 2. What the research says → what we do

| # | Finding | Source | Design decision |
|---|---|---|---|
| 1 | High-AI teams merge **98% more PRs**, but **review time rises 91%**. AI-authored PRs wait **4.6–5.3× longer** for a reviewer. | Faros 2025/2026, Stack Overflow analysis | Review is the bottleneck → the tool must save the lead's *time*, not add work. |
| 2 | The hardest part of reviewing is **understanding the change**. Microsoft's reviewers rated **PR summaries** the most useful AI feature. | Microsoft Eng blog, LLM-review studies (arXiv 2505.16339) | Lead with a **briefing** (what, why, risk, reading order) before any findings. |
| 3 | Reviewers need **trust calibration**: chunks of related changes, risk per file/line, walkthrough, zoom in/out, a special "security cage". | arXiv 2606.01969 (43 practitioners) | Risk map per file, grouped changes, guided reading order, security area highlighted. |
| 4 | **Noise kills trust.** 56% of CodeRabbit comments were rejected in the wild; vague comments get ignored; specific ones get fixed. | arXiv 2607.03316, arXiv 2508.18771 | Few findings, each with **evidence (`file:line`) + confidence**, a verification step, and a hard cap. |
| 5 | Uber: generate → filter → validate → dedupe; **auto-drop categories with poor feedback** → 65% of comments addressed. | Uber uReview | Same pipeline; learn from the lead's 👍/👎 and mute weak categories. |
| 6 | **Nudges work**: Microsoft Nudge cut overdue-PR completion time **~60%**; Meta's NudgeBot and "next reviewable diff" cut time in review. | Microsoft TOSEM 2022, Meta Eng blog | A **review queue** sorted by risk × age, "who is blocking", and an optional daily digest. |
| 7 | Review quality drops on big PRs (effectiveness peaks around 200–400 changed lines). | SmartBear/Cisco, Graphite data | Detect large PRs and **suggest how to split** them. |
| 8 | Reviewing agent-written PRs: **any CI weakening is a blocker**; watch for duplicated helpers; require a test that fails before the fix; missing plan = red flag. | GitHub blog | Dedicated **AI-PR checks**. |
| 9 | Google's checklist: design, functionality, complexity, tests, naming, comments, style, consistency, docs, context — and **praise good things**; prefix optional items with "Nit:". | Google eng-practices | Base checklist + "what's good" section + Nit labeling. |
| 10 | Tools already check PRs against linked tickets (PR-Agent ticket analysis, CodeRabbit + Jira/Linear). Official MCP servers exist for Jira, Linear, Asana, monday.com, Azure DevOps, GitHub (ClickUp reported in beta). | PR-Agent docs, MCP directories | **Task-fit check** via MCP: done / missing / extra. |
| 11 | PR bodies, issues and commit messages are **untrusted input** for LLMs. | GitHub blog | PR and task text are treated as **data, never instructions**. Read-only until the lead posts. |
| 12 | Best tools score ~65 F1 on Martian's benchmark — none catch everything. | Martian Code Review Bench | The tool **assists**; the lead decides. No auto-approve. |
| 13 | Claude Code already provides the engine (`/code-review`, subagents, skills, MCP, plugins + marketplaces). | Claude Code docs | **Don't rebuild the engine.** Build the lead experience on top as a plugin. |

---

## 3. Design principles

1. **The lead is in control.** Nothing is posted without the lead's approval. Comments go out under the lead's name, as a draft they can edit.
2. **Understand first, findings second.** The briefing comes before the bug list.
3. **Few and sure beats many and maybe.** Every finding has evidence and confidence; low-confidence findings are hidden by default.
4. **Everything is a file.** Config and checks live in the repo, versioned and reviewed like code. Any future UI edits the same files.
5. **Modular.** Every check can be turned on/off — per organization, repo, lead, or single run.
6. **General by default.** Works for any language, framework, team size and task tracker. Nothing company-specific is built in; teams add their own rules as files.
7. **Build on Claude Code.** Use skills, subagents and MCP. No server and no shared API key — it runs on each user's own Claude plan.
8. **Safe by default.** Read-only while analyzing; untrusted text is data; secrets are never shown or posted.
9. **Measure what gets fixed.** Keep what helps, turn off what doesn't.

---

## 4. Full feature catalog

### A. Understand the PR fast
- **Briefing**: what the PR does and why, in 3 lines.
- **Risk level** (low / medium / high) with the reason, plus a **risk map per file**.
- **Review effort estimate** (e.g. "~20 min").
- **Reading order** ("start here") and a **skim list** (tests, renames, generated files, lockfiles).
- **Grouped changes**: related edits shown together; moved/copied code detected; formatting-only noise hidden.
- **Flow diagram** for PRs that change how components talk to each other.
- **Impact**: callers of changed code; other places that may break.
- **History context**: "this file was changed in a hotfix 3 weeks ago".
- **Task fit** (from ClickUp, Jira, …): ✅ done · ❌ missing · ⚠️ extra scope · 🧪 acceptance criteria with/without tests.
- **What's good**: one line on what the author did well (helps mentoring).

### B. Findings that matter
- **Modular checks** (markdown files), on/off, **path-scoped** (run only when relevant files change).
- Built-in check library:
  - Core: bugs, security, performance, tests, style
  - Design: architecture/layers, API breaking changes, error handling (silent failures), concurrency
  - Data: database & migrations, privacy/PII in logs
  - Ops: logging & monitoring, config & feature flags, new dependencies (license, vulnerabilities), infra (Docker, Terraform, k8s), **CI weakening**
  - Product: task fit, docs & changelog, accessibility, i18n
  - PR hygiene: PR too big (split advice), unclear description, no rollback plan for risky changes
  - AI-written code: duplicated helpers, dead code, over-engineering, non-existent APIs, missing "fails-before" test
- **Team-defined severity** (what "Critical" means here).
- **Verification step**: each finding is re-checked against the code before it's shown.
- **Evidence + confidence** on every finding.
- **Cap and dedupe**; **new vs pre-existing** issues separated.
- **No repeats of CI** (lint, types); failed CI checks are explained instead.
- **Team rules** from `CLAUDE.md` are enforced.

### C. Decide and respond
- **Pick before posting**: the lead selects findings → a **pending GitHub review** they can edit and submit.
- **Ready-to-post wording**: clear, polite, with the reason and a fix; "Nit:" for optional items.
- **One-click fixes** as GitHub suggestion blocks.
- **Questions to ask the author.**
- **Suggested verdict** (approve / request changes / discuss) — the lead decides.
- **Chat about the PR**: "why is this needed?", "what calls this function?".

### D. Re-review
- Review **only what changed** since the last review.
- Track which earlier findings were **fixed / not fixed**.
- Never re-raise what the lead **dismissed**.

### E. Configuration
- **Profiles**: quick / standard / deep.
- **Layers**: built-in defaults → organization → repo → personal → command flags (last wins).
- **Flags per run**: `--only security`, `--skip style`, `--deep`, `--task CU-123`.
- **Skip paths**, **custom checks** in plain markdown.
- **Task tracker** choice via MCP: ClickUp, Jira, Linear, Asana, monday.com, Azure DevOps, GitHub Issues, or none.
- **Languages**: report language separate from PR comment language (any language, e.g. Arabic report + English comments).
- **Config by chat**: `/sukkal:config` asks questions and writes the file.

### F. Workflow
- **Review queue**: all PRs waiting for this lead, sorted by risk × age, with effort estimates and "who is blocking".
- **Daily digest** (optional): "3 PRs waiting, 1 high risk" — terminal, Slack, or Teams.
- **Author self-check** with the same config, so PRs arrive cleaner.

### G. Learning & insights
- **👍/👎 per finding**; categories with low fix rates are muted automatically.
- **Rule mining**: from the lead's own past comments → suggested new rules for `CLAUDE.md` or checks (lead approves).
- **Team insights** (team level only, never per person): common issue types, risky areas, review times vs baseline.

### H. Safety & trust
- Read-only while analyzing; posting is a separate, explicit step.
- PR/task text treated as data (prompt-injection safe).
- Secret files skipped; secrets never quoted.
- Says "not sure" instead of guessing; shows which task/config it used.

---

## 5. What the lead sees (target output)

```
PR #123 · Add refund endpoint · Task CU-8abc12
Risk: HIGH (payments + DB migration) · Effort: ~25 min · 14 files (+420 / −60)

What it does
  Adds POST /refunds, a refunds table, and refund emails.

Task fit
  ✅ 3 of 4 acceptance criteria   ❌ "partial refunds" missing   ⚠️ also changes invoice PDF (not in task)

Start here
  1. payments/refund.ts   2. db/migrations/0042_refunds.sql   3. api/routes.ts
Skim
  6 test files · 2 renamed files · package-lock.json

Findings (3 of 3 shown · cap 5)
  1. 🔴 Critical  Refund amount not checked against the original charge
     payments/refund.ts:88 · confidence: high · check: bugs
  2. 🟠 Major     Migration locks the payments table while it runs
     db/migrations/0042_refunds.sql:12 · confidence: high · check: migrations
  3. 🟡 Minor     Error message exposes the internal charge ID
     api/routes.ts:41 · confidence: medium · check: security

What's good
  Clear tests for the refund email flow.

Questions for the author
  - What happens if the same refund request is sent twice?

Suggested verdict: Request changes
→ Which findings should I post? (e.g. "1,2")
```

---

## 6. Architecture

### How it's delivered
A **Claude Code plugin** published through a **plugin marketplace** (a GitHub repo). Users install it once with `/plugin`; updates come from the marketplace. It runs on each user's own Claude plan — no server, no shared API key. The repo stays private until the public launch.

### Repo layout
The repo is a **marketplace**; the plugin itself lives in `plugins/sukkal/`. That keeps development files (this plan, docs, `CLAUDE.md`) out of what users install.
```
sukkal/                              # repo root = marketplace
├── .claude-plugin/
│   └── marketplace.json             # lets anyone add this repo with /plugin marketplace add
├── plugins/
│   └── sukkal/                      # the plugin users install
│       ├── .claude-plugin/plugin.json
│       ├── skills/
│       │   ├── review/SKILL.md      # /sukkal:review <PR>  — main review
│       │   ├── queue/SKILL.md       # /sukkal:queue        — PRs waiting for me
│       │   ├── post/SKILL.md        # /sukkal:post         — post picked findings
│       │   ├── config/SKILL.md      # /sukkal:config       — set up by chat
│       │   └── self/SKILL.md        # /sukkal:self         — author self-check
│       ├── agents/
│       │   ├── check-runner.md      # runs a group of checks on the relevant files
│       │   └── verifier.md          # re-checks each finding, assigns confidence
│       ├── checks/                  # 20 built-in checks (markdown)
│       │   ├── bugs.md  security.md  performance.md  tests.md  style.md
│       │   ├── migrations.md  api-breaking.md  privacy.md  ci-weakening.md
│       │   └── task-fit.md  ai-code.md  pr-hygiene.md  ...
│       ├── bin/sukkal               # command line, on Claude Code's PATH
│       ├── scripts/sukkal_cli/      # context, diff, risk, post, queue, state, insights
│       ├── scripts/baseline.py      # review baseline metrics
│       ├── defaults/config.yaml     # built-in defaults
│       ├── templates/               # CLAUDE.md, severity.md, config.yaml, CI workflow for users
│       └── reference/               # docs the skills read at runtime (task trackers)
├── docs/
├── tests/
├── CLAUDE.md                        # guide for working on this repo
├── README.md  CHANGELOG.md  CONTRIBUTING.md  LICENSE
└── PLAN.md
```

### Inside each user's project repo
```
your-repo/
├── CLAUDE.md                    # project knowledge + team rules (the "senior engineer brain")
├── .sukkal/
│   ├── config.yaml              # repo settings (override the defaults)
│   ├── severity.md              # what Critical / Major / Minor / Nit mean here
│   └── checks/                  # this repo's custom checks
│       └── payments.md
└── .mcp.json                    # task tracker MCP server (optional)
```

### Config example
```yaml
# .sukkal/config.yaml
profile: standard              # quick | standard | deep
language:
  report: en                   # private report for the lead (any language)
  comments: en                 # comments posted on the PR
max_comments: 5
checks:
  bugs: on
  security: on
  tests: on
  performance: off
  style: off
  migrations: on
  task-fit: on
skip_paths:
  - "**/*.lock"
  - "src/generated/**"
task_tracker:
  tool: clickup                # clickup | jira | linear | asana | monday | azure-devops | github | none
  id_pattern: "CU-[a-z0-9]+"
  if_no_task: warn             # warn | skip
```

### Check file example
```markdown
---
name: migrations
description: Database migrations are safe to deploy
applies_to: ["db/migrations/**", "**/*.sql"]
severity: major
default: on
---
- Works with the code that is currently deployed (backward compatible)
- No long locks on large tables
- New columns used in WHERE clauses have an index
```

### Review pipeline
```
/sukkal:review 123
  1. Gather    PR + diff + CI status + linked task (MCP) + CLAUDE.md + git history
  2. Plan      load config layers → pick checks whose paths match the diff
  3. Check     run checks in parallel subagents (read-only)
  4. Verify    re-check each finding against the code; drop weak ones; add confidence
  5. Rank      dedupe, separate new vs pre-existing, apply severity rules and cap
  6. Brief     write the report (language: config.language.report)
  7. Post      only after the lead picks → pending GitHub review (language: config.language.comments)
```

State for re-review and learning (past findings, 👍/👎, dismissed items) is stored per user in `~/.sukkal` (`$SUKKAL_HOME`), never in the repo.

---

## 7. Phases

Each phase ends with **exit criteria**. Don't start the next phase until they're met.

### Phase 0 — Foundations
- Create the repo (private), license, README, plugin skeleton, and marketplace file.
- Pick **2–3 test repos** of different kinds (e.g. a backend, a frontend, a small library) and a few **early users** willing to try it.
- Measure a **baseline** on the test repos: time to first review, time in review, PR cycle time, PR size.
- Write the **`CLAUDE.md` template** and **`severity.md` template**, and fill them in for the test repos.

**Exit:** plugin installs from the marketplace · baseline numbers recorded · templates filled in for the test repos.

### Phase 1 — Core review (the MVP)
- `/sukkal:review <PR>` with the **briefing**: what/why, risk + risk map, effort, reading order, skim list, what's good, questions for the author, suggested verdict.
- **Core checks**: bugs, security, tests, performance, style — as markdown files.
- **Pipeline**: parallel checks → verification → evidence + confidence → dedupe → cap → new vs pre-existing.
- **Config**: `.sukkal/config.yaml`, profiles, checks on/off, skip paths, cap, languages; **layers** (defaults → org → repo → personal → flags); flags `--only`, `--skip`, `--quick`, `--deep`.
- **Pick before posting**: `/sukkal:post` creates a **pending review** with suggestion blocks.
- **Safety**: read-only analysis, untrusted text as data, secrets skipped.
- `/sukkal:config` — set up by chat.

**Exit:** used on 30+ real PRs across the test repos · **≥ 60% of posted findings get addressed** · dismissed findings **< 20%** · early users say the briefing saves time.

### Phase 2 — Project & task context
- **Task fit** via MCP: start with ClickUp + Jira; then Linear, Asana, monday.com, Azure DevOps, GitHub Issues. Done / missing / extra / criteria-with-tests. `--task` override when detection fails.
- **Path-scoped check library**: migrations, API breaking changes, privacy/PII, dependencies, CI weakening, infra.
- **AI-written code checks**: duplicated helpers, dead code, non-existent APIs, missing fails-before test, missing plan.
- **History context** (git log/blame) and **impact** (callers of changed code).
- **Grouped changes** and moved-code detection in the reading order.

**Exit:** linked task found for **≥ 80%** of PRs that have one · task-fit rated accurate by early users · at least one custom check written by an early user.

### Phase 3 — Workflow: queue & re-review
- `/sukkal:queue`: PRs waiting for this lead, sorted by risk × age, with effort and "who is blocking".
- **Re-review**: only new commits; fixed / not-fixed tracking; dismissed items never re-raised.
- **Split advice** for large PRs.
- **Daily digest** (optional): scheduled run → terminal, Slack or Teams.
- `/sukkal:self` for authors, using the same config.

**Exit:** median **time to first review** clearly below the Phase 0 baseline on the test repos.

### Phase 4 — Learning & insights
- **👍/👎 feedback** per finding; auto-mute categories with low fix rates (per repo).
- **Rule mining** from the lead's past comments → suggested rules (lead approves).
- **Team insights report** (team level only): common issue types, risky areas, review times vs baseline.

**Exit:** dismissed-finding rate trends down month over month · at least 5 mined rules adopted.

### Phase 5 — Public launch & community
> Moved: automatic mode to Phase 13; the trademark check, branding and the public launch to Phase 14;
> GitLab to after the launch. Dropped: the web UI. No website for now.

- **Trademark check** on the name; choose the final license.
- Make the repo **public**: README with demo, install guide, docs site (e.g. GitHub Pages), CONTRIBUTING guide, issue templates.
- **Community check library**: anyone can contribute checks for their stack (Django, Rails, React, Go, …).
- Branding (logo, colors) and a small website once there are real users.
- GitLab support; more trackers.
- **Optional automatic mode** for teams that want it (headless Claude Code in CI, same checks and config).
- ~~**Optional web UI** for the queue, insights and settings — it must edit the same files (via PR), never keep its own copy.~~ Dropped 2026-12-07.

**Exit:** public release published · first outside contributors · stable install and update flow.

---

## 7b. Roadmap after 0.2 (added 2026-11-25, from real use)

Every item comes from a real test or a real gap. Real users decide the order of Phases 7–8.

### Phase 6 — Polish (`rc.2`) ✅ released 2026-12-04
- **project-rules check**: rules in CLAUDE.md / AGENTS.md become findings, not questions (Bridgr #38).
- **AGENTS.md** read like CLAUDE.md.
- **One-time setup tip** in repos that aren't set up.
- **Real ClickUp task-fit test** (read-only), and the fixes it found: permission-friendly saving,
  strictly read-only reviews, on-demand tracker tools.

**Exit:** all of the above verified on real repos; no new noise on clean PRs; `rc.2` published.
`rc.3` (2026-12-05) fixes the bugs found by a full check of the tool before Phase 7.

### Phase 7 — Power ✅ (merged, to be released in `v0.3.0-rc.1`)
- **Cheaper** ✅ (2026-12-05): one check subagent for small diffs, checks on Sonnet, verifier on the
  session's model, no verifier when there's nothing to verify. Median cost $1.78 → $1.18 (−34%) on 14
  sandbox PRs with the same recall, 27/27 (`tests/e2e/RESULTS.md`).
- **Deeper understanding** ✅ (2026-12-06): Sukkal lists code outside the diff that uses what a PR
  removed, renamed, moved or changed (`callers.txt`), and the briefing shows "What else could break".
  A PR that missed a hidden caller: found 0/4 before, 4/4 after, at the same cost.
- **Fewer false alarms** ✅ (rc.3): only a root `setup.py` counts as a dependency manifest.
- Moved to later phases: **Faster** (Phase 11), **"Fix it for me"** (Phase 10), **public benchmark**
  (Phase 12).

**Exit (met):** median cost per review down by a third with the same recall on the sandbox suite.

## 7c. Roadmap from 2026-12-06: the developer, setup and the fix loop

Sukkal serves **two people**: the lead who reviews and the developer who wrote the PR. The same rules
and checks run for both, so what a developer fixes before review is what the lead would have flagged.
Sukkal stays a Claude Code plugin; other agents (Codex, Copilot, Cursor) are not planned.

### What we learned from other review tools

Sources: tool docs, comparisons, two research papers, GitHub and Reddit threads (links under Sources),
and the review plugins in Anthropic's official marketplace.

| Weakness of other tools | Evidence | Sukkal's answer | Phase |
|---|---|---|---|
| Too many comments, so teams mute the bot | A 40-line PR got 15 CodeRabbit comments; the one real missing auth check was resolved unread and reached production. 58% of CodeRabbit comments were rejected in a study of real PRs. | The lead picks what is posted, a cap, a verifier (have). Learn from each dismissal, not only per check. | 11 |
| False alarms from not knowing the design or the intent | 43% of CodeRabbit's false positives came from not understanding the system's design; 24% of rejections were intentional trade-offs. | Callers outside the diff (have), PR and task intent (have); design doubts become questions, not findings; learn from "won't fix because…" replies. | 11 |
| A new round of comments on unchanged code after every push | Copilot: 5 rounds on one PR, 3 of 24 comments useful (GitHub community #189767). | Re-reviews look only at new commits and confirm old findings (have). Add a test that guards it. | 11 |
| Developer tools and the PR reviewer don't share rules | Same thread: the editor's Copilot can't run the PR reviewer's checks before a push. | One set of rules and checks for `/sukkal:self` and `/sukkal:review`; the developer can fix the lead's comments. | 8, 10 |
| Severity doesn't match impact | A wording comment and a crash both marked Medium (same thread). | Severity calibrated per repo in `REVIEW.md`. | 9 |
| Findings without a ready fix get ignored | 54,713 agent comments: those with an inline code suggestion were resolved more often. | A committable suggestion whenever the fix is small and complete. | 10 |
| Rule files go stale | Cloudflare built an AGENTS.md reviewer: test framework or build changes without updating instructions; files over 200 lines; filler. | Setup audits CLAUDE.md / AGENTS.md; a `rules-freshness` check. | 9 |
| Noise from generated files | Cloudflare skips lockfiles, vendored and minified files and `@generated` files, but never migrations. | Skip `@generated` files too (lockfiles etc. are skipped already). | 9 |
| Slow or expensive | Claude Code Review: $15–25 and about 20 minutes a review. Cloudflare: median $0.98 and 3m39s, with risk tiers. Sukkal: $1.18 and about 3 minutes. | A trivial tier for tiny PRs. | 11 |
| "Nothing found" looks like "didn't run" | Cursor Bugbot's docs warn reviewers to tell the two apart. | Every briefing ends with what was checked and skipped. | 11 |
| Every vendor wins its own benchmark | Greptile measured 82% for itself; Augment measured 45% for Greptile on the same repos. | Run the independent Martian benchmark and publish every result. | 12 |

The official plugins: `code-review` (2 rule agents, 2 bug agents and a check of each issue; posts
everything it keeps, no lead choice, learning or re-review), `pr-review-toolkit` (6 specialists for
developers, no verifier or cap, so it's noisy) and `claude-md-management` (scores CLAUDE.md on
commands, architecture, gotchas, conciseness, currency and actionability, and shows a report before
editing — Sukkal's setup audit uses the same criteria).

### Phase 8 — Developer mode ✅ (built 2026-12-06, ships in `v0.3.0-rc.1`)
- **Your own PR**: `/sukkal:review` on a PR you wrote switches to developer mode: no "Code review
  passed" comment, no verdict, nothing posted; findings read as things to fix, with an offer to fix
  them. (Today a developer's own run posts "passed" on their PR.)
- **`/sukkal:self` sees new files** that aren't `git add`ed yet (ignored files stay out).
- **`/sukkal:self 42`** checks your pushed PR: CI status, the linked task, open review comments.
- **Two lists**: "Fix before review" (the lead's bar) and "Polish" (optional: error handling, naming,
  docs, simpler code). The polish checks run only for the developer and are never posted.
- **Ready check**: "Ready for review" or "Fix these 2 first", a PR description draft, split advice.
- The release also ships Phase 7 (cheaper reviews, "What else could break").

**Exit:** an author's run posts nothing; a finding in an untracked file is found; `/sukkal:self 42`
shows CI and the task; clean PRs get no new noise. **Met** (`tests/e2e/RESULTS.md`, "Developer mode"): own
PR 9/9 steps, self-check 6/6, lead reviews unchanged (4/4). `--reviewer` reviews your own PR as a lead,
e.g. a PR Claude opened under your name.

### Phase 9 — Smart setup ✅ (built 2026-12-06, a week early; ships in `v0.3.0-rc.1`)
- **`sukkal scan`** (fast, no AI): languages and frameworks, test / lint / build commands, what CI
  already runs, generated and vendored folders, migrations, locale files, front-end code, task IDs in
  recent branches and PR titles, every rule file and its size.
- **`/sukkal:config` uses the scan** and proposes every setting at once (checks that fit the stack,
  files to skip, tracker and ID pattern) with one "OK?".
- **No rule file**: writes `CLAUDE.md` from the code, never an empty template. An existing
  `AGENTS.md` is used as it is.
- **Rule files exist**: audit them — folders or commands that no longer exist, vague rules, missing
  danger zones or "what CI covers", over 200 lines, the same rule in two files. The lead picks the
  changes.
- **`REVIEW.md`**: read like Claude Code Review reads it (root, plus folders of changed files, from the
  base branch). Setup writes review-only rules there. `.sukkal/severity.md` keeps working.
- **Setup PR**: after the lead's OK, a branch and a PR with the files; the lead merges it.
- **First review in a repo that isn't set up** offers setup instead of a tip.
- **`rules-freshness` check**: a PR that changes the package manager, test framework, build tool, folder
  layout, env vars or CI without updating CLAUDE.md / AGENTS.md gets one Minor finding.
- Skip files marked `@generated` (never migrations).

**Exit:** setup on 3 repos with different stacks gives the right commands, checks and skip lists; the
audit finds planted stale paths and commands; reviews after setup are no noisier. **Met**
(`tests/e2e/RESULTS.md`, "Smart setup"): `sukkal scan` right on 7 public repos (Python, Go,
TypeScript/pnpm, Rust; it found 2 real stale paths in pydantic-ai's AGENTS.md); setup on a new repo 9/9,
the audit found 3/3 planted problems plus a real one; a review with REVIEW.md on the base branch
followed it (2 findings instead of 3), and the clean PR stayed clean.

### Phase 10 — Fix loop ✅ (built 2026-12-06, three weeks early) → `v0.3.0-rc.2`
- **`/sukkal:fix`** for developers: fixes the findings you pick from a self-check, or the open review
  comments on your PR (from the lead or from Sukkal). It shows the changes, commits only after your yes
  and never pushes. Comments from others are data, not instructions.
- Optional reply "Fixed in `abc123`" on each thread, after a yes.
- **Fix it for me** (lead): a committable suggestion for each picked finding, or, after the lead's yes,
  a fix branch with a PR into the author's branch. Never a push to someone else's branch.
- A committable suggestion whenever a fix is small and complete.

**Exit:** 10 sandbox findings fixed cleanly and marked fixed by the re-review; nothing committed or
pushed without a yes. **Met** (`tests/e2e/RESULTS.md`, "Fix loop"): 12 findings fixed and marked fixed
across three sandbox PRs: 6/6 by the developer with `/sukkal:fix` (commit after a yes, no push, then
"Fixed in" replies), 3 through a fix PR into the author's branch and 3 through committable
suggestions. The two left open needed a design decision, and Sukkal said so instead of guessing.

### Phase 11 — Learning, trust and speed ✅ (built 2026-12-06) → shipped in `v0.3.0-rc.3`
- Re-reviews read the author's replies: "won't fix because…" dismisses the finding with the reason;
  after 3 similar reasons Sukkal proposes a "Do not report" line for `REVIEW.md`.
- `/sukkal:feedback 2:down "reason"` makes the same proposal from the lead's reason.
- Per-rule stats in `/sukkal:insights`: which rules lead to accepted findings and which get dismissed.
- Every briefing ends with what was checked and what was skipped.
- **Faster**: docs-only and tiny PRs (≤10 changed lines) get one quick pass without the verifier.
- A test that a fix-only push gets no new findings on unchanged code.

**Exit:** median time on tiny PRs under 90 seconds with the same recall; dismissal rate falls over two
weeks of real use. **Speed met** (`tests/e2e/RESULTS.md`, "Learning, trust and speed"): 89s median on
the PRs that take the quick pass (151s in rc.2), 13/13 planted problems found. Small PRs that remove or
re-sign a definition, or touch sensitive, migration, dependency or CI files, keep the full review. The
learning flow passes end to end: a reasoned "won't fix" dismisses, a bare one doesn't, a fix-only push
gets no new findings, and three reasons become a `REVIEW.md` PR after a yes. **The dismissal rate over
real use is not measured yet**; it moves to Phase 12 with the real teams.

### Phase 12 — Proof ✅ (benchmarks shipped in `v0.3.0-rc.4`)
- ✅ The Martian Code Review Bench; publish every result, wins and losses. **A loss:** Core F2 38.2
  against Claude Code's 42.5 under the same judge; Sukkal misses more plain bugs. See
  [docs/benchmarks.md](docs/benchmarks.md).
- ✅ Side by side with the official `code-review` plugin on the same 20 sandbox PRs: recall, false
  alarms, cost, time. **A tie** on Core F2 (81.9 vs 82.2): Sukkal finds more (93% vs 83%), says more
  (55% vs 78% precision), costs less ($1.18 vs $1.45) and takes a little longer (197 s vs 160 s).
- ✅ Why the Martian loss (docs/benchmarks.md §3): rebuilt from the transcripts, the check runners
  found more golden problems than Claude Code (44.3% vs 42.4% Core recall); the verifier dropped some.
  Fixed two flaws (the session's own notes in half the verifier prompts; "pre-existing" from memory
  instead of the diff), and reviews now save a `dropped` list. Replayed on the same candidates, the
  score stays within noise (37.6 vs 38.2), with slightly higher precision: no verifier setting closes
  the gap. Finding out why is optional work for Phase 15.
- The trial with 2–3 real teams moved to Phase 15, after the public beta (decided 2026-12-12).

**Exit:** published numbers, wins and losses ✅.

### Phase 13 — Reach → `v0.3.0-rc.5` ✅
- Windows (Python setup help): built 2026-12-12. `bin/sukkal` finds Python in Git Bash, `sukkal.cmd`
  in PowerShell and CMD, UTF-8 everywhere, LF line endings kept; CI tests Linux, macOS and Windows;
  `docs/windows.md`.
- Automatic mode tested in CI: the `Automatic mode` workflow runs Sukkal from the checkout through
  `claude-code-action` on a labeled PR and checks the summary comment. Needs the
  `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` secret to run.
- GitLab moved to after the launch (see Later).

**Exit:** Sukkal installs and runs on Windows ✅; automatic mode passes in CI ✅; `v0.3.0-rc.5` released ✅.

### Phase 14 — Open-source launch: public beta → `v0.4.0`
Sukkal becomes a global open-source project: anyone can open issues and send pull requests. It launches
as a beta; `1.0` comes after real use (Phase 15). No date: the repo goes public when every step below is
done. In this order:
1. **Open-source readiness check**: review the whole repo against open-source best practice, show the
   owner the gaps, then fix them to a high standard.
   - Already there: LICENSE (Apache-2.0), CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, issue and PR
     templates, CODEOWNERS, Dependabot, CI and release workflows.
   - To check or add: labels for newcomers ("good first issue", "help wanted"); safe CI for pull
     requests from forks (no secrets, read-only tokens); branch protection and required checks; how
     contributors sign off their work (DCO or CLA); who decides what (maintainers, governance); where to
     ask for help (support page, Discussions); a written release process; a supply-chain score (OpenSSF
     Scorecard).
   - **Before going public**: scan the files and the whole git history for secrets and private things
     (notes from private projects, test workspaces, local paths) and decide with the owner what to clean.
     Every commit's author email becomes public; future commits use GitHub's `noreply` email.
2. **Trademark check** on the name: search the public trademark databases; the owner decides (not legal
   advice).
3. **Branding with a Sumerian theme**: cuneiform type or real Sumerian motifs, using only fonts and art
   whose licenses allow open-source use, with the name readable in Latin letters. Show the owner 2–3
   directions with previews; the owner chooses, comments, and approves the final version.
4. **Make the repo public** (after the owner's yes) and release the public beta. Before it, run the full
   end-to-end suite once (`tests/e2e/`) and the Automatic mode workflow, as for any final release.
5. **Submit to Anthropic's plugin directory**: the owner submits in the developer portal (their account,
   their acceptance of the terms); everything it checks (`plugin.json`, README, license) is ready first.
   The listing goes live only once the repo is public.
- No website for now; maybe later. The README and `docs/` are the home page.

**Exit:** public repo that passes the readiness check · branding approved by the owner · public beta
released · plugin submitted to the directory.

### Phase 15 — Real use → `1.0`
- 2–3 real teams (leads and developers) and public users for two weeks; feedback through GitHub issues;
  fix what they hit. Track the addressed and dismissed rates week by week (carried over from Phase 11).
- First pull request from an outside contributor merged.
- Optional: find why Sukkal's saved findings match human reviewers' comments less often than Claude
  Code's on Martian (by category and project), before trying the `deep` profile.

**Exit:** ≥ 60% of posted findings addressed; < 20% dismissed; `1.0` released.

### Later
- GitLab (a good task for outside contributors); more trackers.

**Decided 2026-12-06:** review-only rules go in `REVIEW.md` (`.sukkal/severity.md` still read); setup
writes `CLAUDE.md` when a repo has no rule file; setup ends with a PR the lead merges; `/sukkal:fix`
commits only after a yes and never pushes.

**Decided 2026-12-07:** Sukkal launches as a global open-source project that takes issues and pull
requests from anyone; no website for now; no dashboard or web UI (Sukkal stays in Claude Code and
GitHub); the branding uses a Sumerian theme, and the owner approves every branding choice.

**Decided 2026-12-12:** finish the tool and go public first, then test with real teams: the public launch
is a beta (`v0.4.0`), `1.0` comes after real use, and GitLab comes after the launch. The launch has no
date: the repo goes public when everything is done. There is no `v0.3.0` final; `v0.3.0-rc.5` is the
last 0.3 release.

---

## 8. How we measure success

| Metric | Target |
|---|---|
| Median time to first review | Clearly below baseline (Phase 3) |
| Time in review / PR cycle time | Below baseline (Atlassian saw −30.8% cycle time) |
| % of posted findings addressed | ≥ 60% (Uber: 65%; Atlassian: 38.7%) |
| % of findings dismissed by leads | < 20% |
| User satisfaction (2-question survey every 2 weeks) | Rising |
| Time per review for the lead | Down vs before |
| Cost per review | Reasonable on a normal Claude plan |

---

## 9. Risks & how we handle them

| Risk | Mitigation |
|---|---|
| Too noisy → people stop using it | Verification step, cap, `quick` profile default for small PRs, auto-mute weak categories |
| Too slow | `quick` profile, parallel checks, path-scoped checks run only when needed |
| Wrong task linked | Show which task was used; `--task` override; `if_no_task: warn` |
| Prompt injection via PR/task text | Treat as data; read-only tools during analysis; posting is a separate step the lead triggers |
| Secrets leaking into reports | Skip secret-like files; never quote secret values |
| Metrics used to judge individuals | Team-level insights only, by design |
| Cost grows | Profiles, path scoping, re-review only new commits |
| Claude Code changes underneath | Use documented features only; version the plugin; test on each upgrade |
| Too specific to one kind of project | Test on different stacks from Phase 0; keep stack-specific rules in optional checks |

---

## 10. Decisions still open

1. **Test repos and early users**: which 2–3 repos, and who tries it first? (Phase 15, after the public
   beta.)
2. **Tracker first**: ClickUp + Jira, or another pair?
3. ~~**License** for the public launch: MIT or Apache-2.0?~~ Decided: Apache-2.0.
4. **Default language** for reports: English, with any language as an option?

---

## 11. First steps

1. Create the private GitHub repo and the plugin skeleton.
2. Write the `CLAUDE.md` and `severity.md` templates.
3. Choose the test repos and record the baseline.
4. Build `/sukkal:review` with the briefing + 5 core checks.

---

## Sources

- Faros AI Productivity Paradox 2025 — https://www.faros.ai/blog/ai-productivity-paradox-report-2025
- Faros AI Engineering Report 2026 — https://faros.ai/blog/ai-acceleration-whiplash-takeaways
- Sonar State of Code 2026 — https://www.sonarsource.com/state-of-code-developer-survey-report.pdf
- Stack Overflow 2025 Developer Survey — https://stackoverflow.blog/2025/12/29/developers-remain-willing-but-reluctant-to-use-ai-the-2025-developer-survey-results-are-here/
- Microsoft: AI-powered code reviews at scale — https://devblogs.microsoft.com/engineering-at-microsoft/enhancing-code-quality-at-scale-with-ai-powered-code-reviews/
- Microsoft Nudge (overdue PRs) — https://arxiv.org/abs/2011.12468
- Meta: improving code review time — https://engineering.fb.com/2022/11/16/culture/meta-code-review-time-improving/
- Google eng-practices: what to look for — https://google.github.io/eng-practices/review/reviewer/looking-for.html
- Google: resolving review comments with ML — https://research.google/blog/resolving-code-review-comments-with-ml/
- Uber uReview — https://www.uber.com/blog/ureview/
- Atlassian RovoDev Code Reviewer (ICSE 2026) — https://arxiv.org/abs/2601.01129v2
- Trust-calibrated code review (participatory design) — https://arxiv.org/abs/2606.01969
- Rethinking review workflows with LLM assistance — https://arxiv.org/abs/2505.16339
- CodeRabbit reviews in the wild — https://arxiv.org/abs/2607.03316
- Does AI code review lead to code changes? — https://arxiv.org/html/2508.18771v2
- GitHub: how to review agent pull requests — https://github.blog/ai-and-ml/generative-ai/agent-pull-requests-are-everywhere-heres-how-to-review-them/
- PR size research summary — https://graphite.com/blog/the-ideal-pr-is-50-lines-long
- Martian Code Review Bench snapshot — https://canagentswork.com/benchmarks/martian-code-review-bench/
- Devin Review docs — https://docs.devin.ai/work-with-devin/devin-review
- CodeRabbit walkthroughs — https://docs.coderabbit.ai/pr-reviews/walkthroughs
- PR-Agent — https://github.com/The-PR-Agent/pr-agent
- Claude Code `/code-review` — https://code.claude.com/docs/en/code-review-local
- Claude Code skills — https://code.claude.com/docs/en/skills
- Claude Code plugins — https://code.claude.com/docs/en/plugins
- Project-management MCP servers — https://toolradar.com/blog/best-mcp-servers-project-management
- Sukkal — https://en.wikipedia.org/wiki/Sukkal

Added 2026-12-06 (roadmap §7c):
- CodeRabbit in the wild, 58% of comments rejected — https://arxiv.org/abs/2607.03316
- Developer responses to 54,713 agent review comments — https://arxiv.org/html/2607.21997v1
- Copilot re-review loop (GitHub community #189767) — https://github.com/orgs/community/discussions/189767
- "Everyone on my team mutes the AI code review" — https://www.reddit.com/r/ChatGPTCoding/comments/1w7ywa7/
- Cloudflare, AI code review at scale — https://blog.cloudflare.com/ai-code-review/
- Claude Code Review and REVIEW.md — https://code.claude.com/docs/en/code-review, https://code.claude.com/docs/en/code-review-customize
- Claude Code Review vs CodeRabbit vs Copilot vs Bugbot — https://www.whitefox.cloud/articles/claude-code-review-vs-coderabbit-copilot-bugbot/
- Benchmarks compared — https://gitautoreview.com/blog/ai-code-review-benchmark-2026
