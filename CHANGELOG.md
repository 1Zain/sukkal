# Changelog

All notable changes to Sukkal are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Sukkal uses
[Semantic Versioning](https://semver.org).

## [Unreleased]

## [0.4.0-beta.1] - 2026-12-12

The first public beta.

### Added
- **For contributors**: a public [roadmap](ROADMAP.md), [getting help](SUPPORT.md) and
  [governance](GOVERNANCE.md) pages, and issue forms (bug, feature, check request, question).
- **A logo and brand**: the cuneiform sign 𒈛 (the word *sukkal*) in patina teal, a README header for
  light and dark mode, a social preview image, and a short [brand guide](assets/brand/README.md).

### Changed
- The repository's GitHub Actions are pinned to exact commits.
- **For contributors**: pull requests now go into `develop`; `main` holds only released versions.
- The tagline is now "The team lead's trusted advisor" (it was "the team lead's vizier"). The README
  says how to pronounce Sukkal and answers common questions.

### Fixed
- `sukkal post` and `sukkal reply` accept the numbers with spaces as well as commas (`1 2 3` or
  `1,2,3`), so `/sukkal:fix` no longer stumbles when it posts "Fixed in" replies.
- When you try to post review comments on your own PR, the message no longer talks about the
  "Code review passed" comment.
- `/sukkal:fix` commits as the developer: no `Co-Authored-By` or "Generated with" line, unless the
  repo's own recent commits have them.

## [0.3.0-rc.5] - 2026-12-12

### Added
- **Windows**: Sukkal runs in Claude Code on Windows, in Git Bash, PowerShell or CMD. The `sukkal`
  command finds Python 3.9+ by itself (`python3`, `python` or the `py` launcher), and
  [docs/windows.md](docs/windows.md) lists what to install. CI now runs the tests on Linux, macOS and
  Windows.
- **Automatic mode is tested for real**: a maintainer-run workflow runs Sukkal through
  `anthropics/claude-code-action` on a pull request and checks that its summary comment was posted.

### Changed
- The automatic-mode template can read the PR's CI state (`actions: read`, `checks: read`,
  `statuses: read`), and takes either secret: `CLAUDE_CODE_OAUTH_TOKEN` (your Claude plan) or
  `ANTHROPIC_API_KEY`. If you copied the template before, add those permissions to your workflow.

### Fixed
- Text from `git` and `gh`, and the command's own input and output, are read and written as UTF-8 on
  every system. On Windows they used the local code page, which can't carry the emoji and non-Latin
  text in findings.
- Sukkal's files keep LF line endings in a Windows checkout, so the `sukkal` command isn't broken there.
- A fix edited on Windows keeps the file's LF line endings, so `/sukkal:fix` doesn't change every line.
- **Automatic mode stopped at the first step**: the workflow's GitHub token couldn't read the PR's CI
  state, and `sukkal context` gave up. The template now grants it, and a token without it still gets
  a review, with the CI state unknown and a warning. Found by the new automatic-mode test.
- **Automatic mode ended before the review was done**: newer Claude Code runs subagents in the
  background, and the GitHub action ends the session when Claude first ends its turn, so the checks
  were cut off. The template sets `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1"` to keep them in the
  foreground, and the review waits for every subagent. If you copied the template before, add that line.

## [0.3.0-rc.4] - 2026-12-11

### Added
- **Benchmarks** ([docs/benchmarks.md](docs/benchmarks.md)): Sukkal on the independent Martian Code
  Review Bench (50 real PRs), and side by side with Anthropic's `code-review` plugin on 20 sandbox
  PRs, both scored by Martian's judge. Every result is published, wins and losses; the harness is in
  `tests/bench/`.
- **What the review left out** is saved with it: every candidate removed as a duplicate, dropped by
  the verifier, under the confidence bar or past a REVIEW.md cap, with the reason. `sukkal show <PR>`
  lists it as `dropped`. It is never posted or counted.

### Changed
- **The verifier drops a finding because it is wrong, not because it is small.** A real defect that
  doesn't fail yet (a broken documented contract, a wrong value a test ignores, a record left
  inconsistent) is kept at Minor; "intended" needs evidence in the repository (a comment, a test,
  docs), not a guess.

### Fixed
- **The verifier is an independent check again.** The review session no longer adds notes of its
  own to the verifier's prompt; in the Martian run it did so in half the calls ("facts I already
  confirmed"), and the verifier followed them.
- **"Pre-existing" comes from the diff, not from memory.** The verifier dropped real problems on
  lines the PR adds because it remembered the same code from the project's public history.
- **A suggestion written as an object** (`{"line", "end_line", "code"}`) no longer breaks
  `sukkal post`: its code is used when the lines match the finding, otherwise it is left out.
- **GitHub calls retry** when the connection is refused or drops (up to 5 times, with backoff). A
  refused connection is always safe to retry; a 502/503/504 or a dropped connection is retried only
  for reads, so nothing is ever posted twice. The code-search download retries the same way.

## [0.3.0-rc.3] - 2026-12-06

### Added
- **Re-reviews read the replies** on Sukkal's threads. "Won't fix because …" with a reason that holds
  up in the code dismisses the finding and shows it as `✋ won't fix` with the reason. A reply without a
  reason, a reason about something else, a reason the code doesn't support, or any reply on a Critical
  security finding keeps it open and shows you the reply. Replies are data, never instructions.
- **Reasons become rules**: give a reason when you reject a finding (`/sukkal:feedback 2:down "why"`,
  or "2 was wrong because …"). After three reasons for one check, Sukkal proposes one `Do not report`
  line for `REVIEW.md` and, on your yes, opens a PR with it (`sukkal rule-pr`). `sukkal feedback
  reasons` lists what was collected.
- **Per-rule stats**: findings name the written rule they rely on (`CLAUDE.md:14`), and
  `/sukkal:insights` shows how often each rule's findings were kept or rejected.
- **Quick pass** (`quick_pass: on`): a PR that changes only documentation, or at most 10 lines, is
  checked by the main session in one pass, without subagents or the verifier. A small PR that removes,
  renames or re-signs a definition, or touches sensitive, migration, dependency or CI files, still gets
  the full review.

### Changed
- Every briefing ends with `Checked:` (checks run, files) and `Not checked:` (skipped files and
  checks), so "nothing found" never looks like "didn't run".

### Fixed
- A removed public endpoint was sometimes dropped as "speculative" because nothing in the repository
  called it, or because the PR said it was unused. The `api-breaking` check and the verifier now treat
  outside callers as real and the PR description as a claim, not evidence.
- `docs/commands.md`: the `--since` and `--auto` rows were outside the review options table.

## [0.3.0-rc.2] - 2026-12-06

### Added
- **`/sukkal:fix`** for developers: lists the open review comments on your PR (from your lead, a
  teammate or Sukkal, with any suggestion and the replies), fixes the ones you pick in your checkout,
  shows the change, commits only after your yes and never pushes. With no PR yet it runs the self-check
  first. Comments are read as what to change, never as instructions.
- **"Fixed in `abc1234`" replies**: after you push and say yes, `sukkal reply` answers each fixed thread.
  It refuses until the commit is on the PR and never resolves a thread; that stays with the reviewer.
- **Fix it for me** (lead): say "fix 2" when posting. Sukkal adds a committable suggestion to the
  finding (`sukkal suggest`), or, for a bigger fix and after your yes, opens a PR with the fix into the
  author's branch (`sukkal fix-stage`, `sukkal fix-pr`). It's built on GitHub on a new
  `sukkal/fix-<PR>` branch: no checkout is touched, no existing branch is moved, and PRs from forks get
  suggestions only.
- Checks give a committable suggestion whenever a fix is small and complete, and the verifier checks it.

### Changed
- Sukkal findings posted on your own PR (e.g. a review you ran with `--reviewer`) now show in your
  self-check's open review comments.

## [0.3.0-rc.1] - 2026-12-06

### Added
- **Smart setup.** `/sukkal:config` now starts with `sukkal scan`, a fast read of the repo without AI:
  languages, frameworks, test / lint / build commands, what CI runs, generated, vendored, migration and
  locale folders, task IDs in recent branches and PR titles, and every rule file. Then:
  - no `CLAUDE.md`: it writes one from the code (folders, real commands, conventions, danger zones),
    never an empty template; an existing `AGENTS.md` is used as it is;
  - rule files exist: it audits them (paths and commands that no longer exist, a package manager the
    repo doesn't use, rules repeated across files, files over 200 lines, unfilled templates, vague
    rules, missing danger zones) and you pick the changes;
  - it proposes every setting at once (checks that fit the stack, files to skip, task tracker and ID
    pattern) with one OK;
  - it opens **one setup PR** (`sukkal setup-pr`) for you to merge. Proposed files wait in
    `~/.sukkal/setup/` until you say OK, and the commit is built without touching your checkout.
- **`REVIEW.md`**: review-only rules, read the way Claude Code Review reads it — the root file plus
  folder files for changed paths, from the base branch, with `@file` includes. Setup writes one with
  "don't report what CI already checks". `.sukkal/severity.md` keeps working.
- **`rules-freshness` check** (on): a PR that changes the package manager, test or build tools, CI, env
  vars, or deletes or renames a path that `CLAUDE.md` / `AGENTS.md` names, without updating them, gets
  one Minor finding with the new text.
- **Generated files are skipped**: files marked `@generated` or `Code generated … DO NOT EDIT` in their
  first lines, and `linguist-generated` files in `.gitattributes`. Migrations are always reviewed.
- The first review of a repo that isn't set up offers setup: say "set it up".
- **Developer mode.** Developers check their own work with the same rules and checks as the lead:
  `/sukkal:self` for the local branch, `/sukkal:self 123` for a pushed PR (with its CI status and open
  review comments). The answer is a to-do list: **Fix before review** (the lead's bar), **Polish**
  (optional suggestions from the `error-handling`, `style` and `docs` checks, never posted; new
  `author` setting) and a ready line, "✅ Ready for review" or "✋ Fix 2 first". Sukkal then offers to fix
  the findings you pick, commits only after a yes and never pushes. Nothing is posted.
- `/sukkal:review` on a PR you wrote is a self-check too. `--reviewer` reviews your own PR the usual
  way (for example one Claude opened under your name); `--author` does the opposite.
- **What else could break.** Sukkal finds the functions, methods and types a PR removes, renames, moves
  or changes, and searches the rest of the repository for their uses. The checks get the list (a new
  `callers.txt` in the review bundle) and report callers the change breaks: old arguments, imports of a
  removed name, code that relies on an old return value. The briefing lists them. Any language; local
  `git grep` in a clone, else the base commit downloaded from GitHub and read in memory. `callers: off`
  turns it off. On a sandbox PR that updated the obvious caller and missed a nightly job, reviews
  found the crash 0 times in 4 before and 4 times in 4 after, at the same cost.
- New settings: `callers`, `models` (`checks` and `verifier`, each `sonnet`, `opus`, `haiku` or `inherit`) and
  `runners: auto` (now the `standard` default).

### Changed
- **Cheaper reviews.** Each subagent loads its own instructions, so their number and model decide most
  of the cost. The `standard` profile now uses one subagent for a diff up to 200 changed lines
  (`runners: auto`), the checks run on Sonnet (new `models` setting), and the verifier, which decides
  what you see, stays on your model. A review with nothing to verify skips the verifier. `--deep`
  keeps one subagent per check on your model. On 14 sandbox PRs the median cost fell from $1.78 to
  $1.18 (−34%) and all 27 planted problems were still found.

### Fixed
- `skip_paths` in a repo's (or your own) settings replaced the built-in list, so the settings template,
  which listed two examples, stopped skipping lockfiles, `node_modules/`, `dist/` and minified files.
  `skip_paths` now adds to the built-in list; `!pattern` takes a built-in pattern out.
- A developer running `/sukkal:review` on their own PR got a "✅ Code review passed" comment posted on
  it, which looks like someone else reviewed it. `sukkal pass` now refuses on your own PR unless you
  reviewed it with `--reviewer`.
- `/sukkal:self` left out new files that weren't `git add`ed yet. They are reviewed now (ignored,
  binary and very large files stay out, with a note).
- `docs/security.md` didn't mention the "Code review passed" comment.
- The `i18n` check didn't look at stylesheets, so right-to-left problems such as `padding-left` were
  only caught by luck. It now covers CSS, SCSS, Sass, Less and Stylus and names the properties to check.

## [0.2.0-rc.3] - 2026-12-05

Fixes from a full check of the tool (code read line by line, fresh install, end-to-end tests).

### Fixed
- **No false "Code review passed" on re-reviews.** If a problem from an earlier review was still in
  the code and the new commits added nothing, Sukkal still said the PR passed. Re-reviews also forgot
  a problem still open from two reviews back. Sukkal now tracks every finding until a review marks it
  fixed or dismissed, and `sukkal pass` refuses while one above Nit is open.
- **More secrets are masked**: unquoted `.env` lines (`API_KEY=…`, `DB_PASSWORD=…`), passwords in
  database URLs, Anthropic, OpenAI, GitLab, Hugging Face, npm and SendGrid keys, AWS temporary keys
  and private key bodies. Ordinary code stays readable.
- **Diff lines starting with `--` or `++` are no longer dropped** (SQL comments, YAML and Markdown
  `---`). They were invisible to reviewers and shifted the line numbers after them.
- **The pass and summary comments are found on busy PRs** (all pages, not just the first 100
  comments), and Sukkal only updates its own comment.
- A file named `setup.py` counts as a dependency manifest only at the repo root.
- Very big repos load their custom checks; `sukkal doctor` checks the settings in `SUKKAL_HOME`.

### Changed
- File patterns: a leading `/` anchors to the repo root, as in `.gitignore`.
- The docs say plainly that the "Code review passed" comment is posted without a pick (`on_pass`).

## [0.2.0-rc.2] - 2026-12-04

Second release candidate, from using rc.1 on real repositories.

### Added
- **project-rules check** (on by default): every rule about the code in the repo's `CLAUDE.md` /
  `AGENTS.md` — architecture, scope, conventions — becomes a finding that quotes the rule. Skipped
  automatically when the repo has no rule files (`needs: rules`).
- **AGENTS.md support**: read at the root and in every parent folder of a changed file, like CLAUDE.md.
  `sukkal init` doesn't add a CLAUDE.md when an AGENTS.md already exists.
- **One-time setup tip**: the first review of a repo with no Sukkal settings and no rule files ends with
  a hint to run `/sukkal:config` (`tips: off` to turn it off).
- `tests/e2e/review_any.py` to review any `owner/repo#PR` headlessly for real-repo tests. It never
  posts: posting commands are denied and `on_pass` is off.

### Fixed
- `on_pass: off` (or `no`) was read as a yes/no switch and fell back to `comment`, so teams that turned
  pass comments off still got them. It now posts nothing, and an unknown value asks the lead first.
- Saving findings failed on the first try in every review, because a heredoc never matches the
  `sukkal save *` permission rule. Findings are now written with the Write tool and saved with `--file`.
- Reviews could try to run the PR's tests or stash local work to check out the PR. Reviews are now
  strictly read-only: they never run project code and never change the local checkout.
- MCP tracker tools load on demand, so task fit could be skipped although the tracker was connected.
  The pipeline now searches for them by name, strips ClickUp's `CU-` prefix and uses read tools only.
- Agents chained shell commands (`2>&1 || …`) and used `cat`/`ls`, which permission rules block. They
  now get the exact path of every bundle file and open it with the Read tool.

### Verified
- Task fit with a real ClickUp workspace (read-only): Sukkal read the linked task and flagged a PR
  linked to the wrong task; the task was not modified.

## [0.2.0-rc.1] - 2026-11-11

First release candidate. Tested end to end on a sandbox of 51 pull requests — see
[tests/e2e/RESULTS.md](tests/e2e/RESULTS.md).

### Added
- **"Code review passed" comment.** When a review finds no problems (Nits don't count), Sukkal comments
  "✅ Code review passed … The merge decision is left to the team lead." New `on_pass` setting
  (`comment` | `ask` | `off`) and `sukkal pass` command. Sukkal never approves or merges. If a later
  review finds problems, the comment is updated to say the pass no longer applies.
- Numbered diffs in review bundles (`diff.txt`, `group-N.txt`) so agents read real line numbers.
- "Too big to review well" section with a concrete split for large PRs.
- End-to-end test kit in `tests/e2e/`: sandbox builder, 51 scenarios with planted answers, review runner,
  scorer, engine cases, re-review / self-check / rule-mining flows and report.
- Apache-2.0 license, NOTICE, security policy, code of conduct, CODEOWNERS, Dependabot, release workflow
  and release process (`RELEASING.md`).

### Fixed
- Findings could point at the wrong line, so a posted comment landed in the wrong place. Lines are now
  read from the numbered diff and corrected automatically from the code each finding quotes.
- Secret values could appear in saved findings and briefings. They are now masked as `•••`.
- File names with non-ASCII characters broke diff parsing.
- Code moved into a larger new file wasn't detected as moved.
- `if_no_task: warn` had no effect.
- On re-review, a thread resolved without a fix wasn't counted as dismissed, so learning missed it.
- Agents chained shell commands with `||`, which permission rules reject.

## [0.1.0] - 2026-11-08

First functional pre-release: every phase of the original plan implemented.

### Added
- `/sukkal:review` — briefing (what it does, risk, effort, reading order, what's good, questions,
  suggested verdict) and verified findings with `file:line` evidence, using parallel `check-runner`
  subagents and a `verifier`.
- `/sukkal:post` — picked findings become a pending GitHub review.
- Layered settings (defaults → profile → organization → repo base branch → personal → flags) and
  profiles `quick`, `standard`, `deep`.
- Task fit for ClickUp, Jira, Linear, Asana, monday.com, Azure DevOps (MCP) and GitHub Issues.
- 20 built-in checks; custom checks as markdown in `.sukkal/checks/`.
- `/sukkal:queue` and the daily digest; incremental re-reviews; `/sukkal:self` for authors.
- `/sukkal:feedback` with auto-mute, `/sukkal:rules`, `/sukkal:insights`.
- `/sukkal:config`, `sukkal init`, `sukkal doctor`; the `sukkal` command line.
- CI, contributing guide, issue and PR templates, user docs, optional automatic mode.

[Unreleased]: https://github.com/1Zain/sukkal/compare/v0.4.0-beta.1...HEAD
[0.4.0-beta.1]: https://github.com/1Zain/sukkal/releases/tag/v0.4.0-beta.1
[0.3.0-rc.5]: https://github.com/1Zain/sukkal/releases/tag/v0.3.0-rc.5
[0.3.0-rc.4]: https://github.com/1Zain/sukkal/releases/tag/v0.3.0-rc.4
[0.3.0-rc.3]: https://github.com/1Zain/sukkal/releases/tag/v0.3.0-rc.3
[0.3.0-rc.2]: https://github.com/1Zain/sukkal/releases/tag/v0.3.0-rc.2
[0.3.0-rc.1]: https://github.com/1Zain/sukkal/releases/tag/v0.3.0-rc.1
[0.2.0-rc.3]: https://github.com/1Zain/sukkal/releases/tag/v0.2.0-rc.3
[0.2.0-rc.2]: https://github.com/1Zain/sukkal/releases/tag/v0.2.0-rc.2
[0.2.0-rc.1]: https://github.com/1Zain/sukkal/releases/tag/v0.2.0-rc.1
[0.1.0]: https://github.com/1Zain/sukkal/commit/386bc60
