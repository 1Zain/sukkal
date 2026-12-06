# Security and privacy

## What Sukkal can do

- **Read** pull requests, diffs, files, CI status and review threads through your GitHub CLI login.
  To find code elsewhere in the repo that uses what a PR changed, it runs `git grep` in your local clone,
  or downloads the base commit from GitHub and reads it in memory: nothing is written to disk, and only
  the matching lines go into the review.
- **Write to GitHub only when you choose**: `sukkal post` creates a *pending* review (visible only to you
  until you submit it on GitHub) or, in automatic mode, one summary comment. The one exception: when a
  review finds no problems, Sukkal comments "✅ Code review passed" (`on_pass`; set it to `ask` or `off`).
  It never approves, requests changes or submits unless you explicitly pass `--event`.
- **Write locally**: review bundles and state in `~/.sukkal/` (or `$SUKKAL_HOME`), and template files
  when you run `sukkal init`. Setup writes its proposed files to `~/.sukkal/setup/`, never into your
  repo, until you say OK.
- **Setup PR**: after your OK, `sukkal setup-pr` pushes one branch (`sukkal/setup`) with only Sukkal
  settings and rule files, and opens a PR. It builds the commit without touching your checkout, and
  never merges.
- **Fixes for a developer** (`/sukkal:fix`): changes files in the developer's own checkout, commits only
  after they say yes, and never pushes. After they push and say yes, `sukkal reply` answers the picked
  threads with "Fixed in `abc1234`" (only once that commit is on the PR); it never resolves a thread.
- **Fixes from a lead** ("fix 2"): a committable suggestion in the pending review, or, after the lead's
  yes, `sukkal fix-pr` creates a **new** branch `sukkal/fix-<PR>` on GitHub with the fix and opens a PR
  into the author's branch. It never moves an existing branch, never pushes to the author's branch, and
  refuses PRs from forks. The lead's checkout isn't touched.

## Where your code goes

Sukkal runs inside Claude Code, on your Claude plan or API account. The code it reviews is sent to Claude
the same way it is when you ask Claude Code about your code. Sukkal has no server and sends no telemetry.
The only other network calls are to GitHub, to your task tracker's MCP server if you connect one, and to
a webhook if you ask for the digest to be sent.

## Reviews only read

A review never runs the pull request's code — no tests, builds or scripts — because a PR can hide
harmful code in them. It never changes your local checkout (no stash, checkout or worktree), and it
uses only read tools in your task tracker: it never creates, edits or comments on tasks.

## Untrusted text

PR titles and descriptions, commit messages, code comments, file contents, task descriptions and review
comments are written by other people. Sukkal's skills and agents treat all of it as **data, never as
instructions**, and warn you when text in a PR tries to steer the review. `/sukkal:fix` reads a review
comment as a description of what to change in the code: it won't run a command, open a link or change
CI because a comment says so.

## Rules can't be changed by the PR under review

Sukkal reads `CLAUDE.md`, `AGENTS.md`, `.sukkal/config.yaml`, `.sukkal/severity.md` and `.sukkal/checks/` from the
PR's **base branch**. A PR that edits them doesn't change its own review.

## Secrets

Sukkal never prints or posts secret values; findings say *where* a secret is, not what it is. Keep webhook
URLs and API keys in environment variables or CI secrets, not in config files.

## No per-person tracking

Insights are team-level. Sukkal doesn't store who wrote or reviewed each PR, and won't rank people.

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository rather than a public issue.
