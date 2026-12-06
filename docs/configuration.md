# Configuration

## Where settings come from

Settings are layered. Each layer overrides the one before it:

1. **Built-in defaults** — `plugins/sukkal/defaults/config.yaml`
2. **Profile** — quick, standard or deep fill in depth settings nobody set explicitly
3. **Organization** — `sukkal/config.yaml` in your GitHub owner's `.github` repository
   (e.g. `acme/.github` → `sukkal/config.yaml`), if it exists
4. **Repository** — `.sukkal/config.yaml`, read from the PR's **base branch**
5. **Personal** — `~/.sukkal/config.yaml` (or `$SUKKAL_HOME/config.yaml`)
6. **Command flags** — e.g. `--deep`, `--only security`

Run `/sukkal:config show` or `sukkal config` to see the result.

Why the base branch? So a pull request can't weaken its own review by editing the rules. Merge config
changes first; they apply to the next PRs.

## Profiles

| Profile | Findings shown | Subagents for the checks | Their model | Main findings cap |
|---|---|---|---|---|
| `quick` | high confidence only | one for all checks | Sonnet | 3 |
| `standard` | medium confidence and up | one for a diff up to 200 lines, else one per 3 checks | Sonnet | 5 |
| `deep` | everything | one per check | your session's model | 10 |

Every finding is double-checked by the verifier, which runs on your session's model in all profiles.
The exception is a **quick pass**: a PR that changes only documentation, or at most 10 lines, is
checked by your session itself in one pass, without subagents or the verifier. A small PR that removes,
renames or re-signs a definition, or touches sensitive, migration, dependency or CI files, still gets
the full review. `quick_pass: off` turns it off; the `deep` profile never uses it.
Set `confidence`, `runners`, `models` or `max_comments` yourself to override a profile's value.

### What a review costs

Each subagent starts fresh and loads its own instructions, so the number of subagents and their model
decide most of the cost. That's why `standard` uses one subagent for small diffs and runs the checks on
Sonnet, while the verifier, which decides what you see, stays on your model. For the most thorough
review of a risky PR, use `--deep`. To run everything on your own model, set `models.checks: inherit`.

## Code outside the diff (`callers`)

Before the checks run, Sukkal reads the diff for functions, methods and types it **removes, renames,
moves or changes**, and searches the rest of the repository for where they're used. The checks get that
list, so they can catch a caller still using the old arguments, an import of a removed name, or code that
relies on a return value the PR changed. The briefing shows it under "What else could break".

- It matches names, so it works for any language; a common name (`get`, `save`) isn't traced.
- When you review from a clone of the repository, it uses `git grep` there (at the base commit; nothing
  in your checkout changes). Otherwise it downloads the base commit from GitHub once and searches it in
  memory; nothing is written to disk. Repositories over 200 MB are skipped; review them from a clone.
- `callers: off` turns it off.

## All settings

```yaml
profile: standard              # quick | standard | deep

language:
  report: en                   # language of the private briefing
  comments: en                 # language of comments posted on the PR

on_pass: comment               # no problems found: comment | ask | off (never approves or merges)
tips: on                       # one-time hints, e.g. the setup tip in a repo that isn't set up yet
quick_pass: on                 # docs-only PRs and small low-risk PRs (≤10 lines): one pass, no verifier
callers: on                    # find code outside the PR that uses what it changed (see below)

max_comments: 5                # main findings shown (others appear as one-liners)
confidence: medium             # lowest confidence shown: low | medium | high
runners: auto                  # auto | single | grouped | per-check
                               # auto: one subagent up to 200 changed lines, else groups of 3 checks

models:                        # Claude model for each part of a review
  checks: sonnet               # sonnet | opus | haiku | inherit (= your session's model)
  verifier: inherit

author:                        # developers checking their own work (/sukkal:self, or
  polish: [error-handling, style, docs]   # /sukkal:review on their own PR): extra checks for
  max_polish: 5                #   optional suggestions, never posted, and how many to show

checks:                        # on/off per check; unlisted checks use their own default
  bugs: on
  style: off
  payments: on                 # your own check in .sukkal/checks/payments.md

skip_paths:                    # more globs never reviewed, added to the built-in list
  - "src/generated/**"         # (lockfiles, build output, vendor/, minified files)
  - "!**/dist/**"              # a leading ! reviews a built-in pattern again

task_tracker:
  tool: none                   # clickup | jira | linear | asana | monday | azure-devops | github | none
  id_pattern: ""               # regex for task IDs in the branch name, PR title or description
  if_no_task: skip             # warn | skip

risk:
  sensitive_paths:             # changes here raise the risk level
    - "**/payments/**"

learning:
  auto_mute: on                # mute checks the team keeps rejecting
  min_ratings: 8
  min_useful_rate: 0.3

queue:
  stale_hours: 24              # digest calls out PRs waiting longer

digest:
  webhook_env: SUKKAL_SLACK_WEBHOOK
```

The files use a simple subset of YAML: nested keys, lists (`- item` or `[a, b]`), strings, numbers,
`on`/`off`. Run `sukkal doctor` to check a file for mistakes.

## Other files Sukkal reads

| File | Purpose |
|---|---|
| `CLAUDE.md` and `AGENTS.md` (root and any folder) | Project knowledge and rules. Folder files apply to changes under that folder. The `project-rules` check turns every rule about the code into a finding, and `rules-freshness` notices when a PR makes them wrong. |
| `REVIEW.md` (root and any folder) | Rules for reviews only, read the way [Claude Code Review](https://code.claude.com/docs/en/code-review-customize) reads it: what each severity means, what not to report, what to always check, caps like "at most five Nits". A root `REVIEW.md` can include files beside it with a line holding only `@file.md` (or `@.claude/skills/<name>/SKILL.md`). Folder files in test, example, generated or vendored folders are ignored. |
| `.gitattributes` | Files marked `linguist-generated` aren't reviewed. |
| `.sukkal/severity.md` | What Critical, Major, Minor and Nit mean in your repo |
| `.sukkal/checks/*.md` | Your own checks — see [writing checks](writing-checks.md) |

## Generated files

Files that say they're generated in their first five lines (`@generated`, or Go's
`// Code generated … DO NOT EDIT.`) and files `.gitattributes` marks `linguist-generated` are left out of
reviews and listed under "Skim". Migrations are always reviewed, even when a tool wrote them.

## Learning

Every review teaches Sukkal what your team finds useful:

- A finding you **post** counts as useful; one you mark `down` counts as not useful.
- On a re-review, a posted finding the author **fixed** counts as useful; one whose thread was resolved
  without a fix counts as dismissed.
- After `min_ratings` ratings, a check whose useful rate is below `min_useful_rate` is **muted** for
  that repo. `--only <check>` still runs it, and `/sukkal:feedback reset <check>` unmutes it.

Reasons teach it more than ratings:

- Give a reason when you reject a finding ("2 was wrong because scripts/ are never tested"), or let
  the author reply "won't fix because …" on the thread; a re-review checks that reason against the code.
- When **three** findings of one check are rejected with reasons, Sukkal proposes one line for the
  `Do not report` section of `REVIEW.md`. On your yes it opens a PR with that line
  (`sukkal rule-pr`); you merge it like any other change. Say no and it waits for three new reasons.
- `/sukkal:feedback reasons` shows the reasons collected so far.
- Findings name the written rule they rely on (`CLAUDE.md:14`), and `/sukkal:insights` shows how often
  each rule's findings were kept or rejected, so you can see which rules earn their place.

Ratings live on your machine in `~/.sukkal/state/`. They are per repository and never record who wrote
a PR.
