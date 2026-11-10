# Changelog

All notable changes to Sukkal are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Sukkal uses
[Semantic Versioning](https://semver.org).

## [Unreleased]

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

First functional pre-release: every phase in PLAN.md implemented.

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

[Unreleased]: https://github.com/1Zain/sukkal/compare/v0.2.0-rc.1...HEAD
[0.2.0-rc.1]: https://github.com/1Zain/sukkal/releases/tag/v0.2.0-rc.1
[0.1.0]: https://github.com/1Zain/sukkal/commit/386bc60
