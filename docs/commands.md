# Commands

## In Claude Code

| Command | What it does |
|---|---|
| `/sukkal:review <PR> [options]` | Briefing + verified findings. You pick what to post. |
| `/sukkal:post <PR> <numbers>` | Post picked findings from the last review as a pending review |
| `/sukkal:queue [digest] [--repo o/r]` | PRs waiting for you, riskiest and oldest first |
| `/sukkal:self [PR] [--base main]` | Check your own work before review: your branch (with uncommitted changes and new files) or your pushed PR. Problems to fix, optional polish, ready or not; offers to fix |
| `/sukkal:fix [PR]` | Fix the open review comments on your PR (from your lead, a teammate or Sukkal) in your checkout. Shows the changes, commits after your yes, never pushes; after you push, replies "Fixed in `abc1234`" on each thread if you say so. With no PR yet, checks your local changes first |
| `/sukkal:feedback <PR> 1:up 2:down "why"` | Teach Sukkal what was useful, with a reason; `reasons`; `stats`; `reset <check>` |
| `/sukkal:insights [--baseline]` | Team-level insights: what reviews find, where, review times |
| `/sukkal:rules` | Turn your repeated past review comments into written rules |
| `/sukkal:config [show]` | Set up Sukkal in a repo: scans the code, proposes every setting at once, writes or audits `CLAUDE.md`, adds `REVIEW.md`, and opens a setup PR you merge. `show` prints the resolved settings |
| `/sukkal:help` | This list |

`<PR>` can be `123`, `#123`, `owner/repo#123` or a PR URL.

### Review options

| Option | Effect |
|---|---|
| `--quick` / `--standard` / `--deep` | Depth (see [profiles](configuration.md#profiles)) |
| `--only security,bugs` | Run just these checks (also runs checks that are off or muted) |
| `--skip style,tests` | Don't run these checks |
| `--task CU-123` | Use this task instead of detecting one |
| `--lang ar` | Language of the briefing |
| `--comments-lang en` | Language of posted comments |
| `--max 3` | Show at most 3 main findings |
| `--full` | Review the whole PR again instead of only new commits |
| `--author` | Check the PR as its author (what `/sukkal:self <PR>` does): nothing is posted |
| `--reviewer` | Review a PR you wrote as a reviewer — for example one Claude opened under your name |
| `--since <sha>` | Review only changes after this commit |
| `--auto` | Automatic mode for CI: one summary comment, no questions |

On a PR you wrote, `/sukkal:review` works like `/sukkal:self`: you get what to fix and a ready check,
and nothing is posted — not even the "Code review passed" comment, which would look like someone else
reviewed it. Add `--reviewer` to review your own PR the usual way.

### Re-reviews

When you review the same PR again after new commits, Sukkal reviews only what changed since your last
review, tells you which earlier findings were fixed, and never raises again what you dismissed.

It also reads the replies on its threads. When the author answers "won't fix" with a reason that holds
up in the code ("scripts/ are one-off admin tools, we don't test them"), the finding is shown as
`✋ won't fix` with that reason and counts as dismissed. A reply without a reason, a reason about something
else, or a reason the code doesn't support keeps the finding open and shows you the reply. A Critical security finding always
stays open.

Every briefing ends with what was checked and what wasn't (skipped files, checks that didn't run), so a
short review never looks more thorough than it was.

### Quick pass

A PR that changes only documentation, or at most 10 lines, gets one quick pass: your session runs the
checks itself, with no subagents and no verifier, and reports only what it traced in the code. A small
PR still gets the full review when it removes, renames or changes the signature of a function or type
(code elsewhere may break), or touches sensitive, migration, dependency or CI files. Set
`quick_pass: off` to give every PR the full review; `--deep` always does.

## The `sukkal` command line

The skills use it; you can run it too (while the plugin is enabled it's on Claude Code's PATH; from your
shell use `<plugin folder>/bin/sukkal`).

| Command | Writes? | What it does |
|---|---|---|
| `sukkal context <PR> [options]` | local only | Build the review bundle; print a summary |
| `sukkal diff <PR> [--paths a,b] [--since sha]` | — | The PR diff without skipped files |
| `sukkal file <PR> <path> [--ref head\|base\|sha] [--lines 10-40]` | — | A file at the PR head, with line numbers |
| `sukkal save <PR> < findings.json` | local only | Save review findings |
| `sukkal show <PR>` | — | The last saved review, with `dropped`: the candidates the review left out and why (duplicate, verifier, under the confidence bar, past a REVIEW.md cap) |
| `sukkal post <PR> <numbers> [--replace-pending] [--dry-run]` | **GitHub** | Create a pending review |
| `sukkal post <PR> --summary file.md` | **GitHub** | Create or update one summary comment |
| `sukkal queue [--json\|--digest] [--slack\|--webhook URL]` | webhook if asked | Your review queue |
| `sukkal feedback <PR> 1:up 2:down ["why"] \| stats \| reasons \| reset <check>` | local only | Learning signals; `reasons` lists why findings were rejected, per check |
| `sukkal rule-pr --line "…" [--section "Do not report"] [--check c] [--dry-run]` | **GitHub** | Open a PR that adds one line to `REVIEW.md` (branch `sukkal/review-rules`), built from the default branch. Your checkout is not touched |
| `sukkal insights [--days 90] [--baseline]` | — | Team insights |
| `sukkal comments [--author login] [--days 180]` | — | Past review comments, for rule mining |
| `sukkal checks` | — | All checks and whether each is on |
| `sukkal config [options]` | — | Resolved settings |
| `sukkal scan [--stage] [--offline]` | local only | What the repo is made of: languages, frameworks, commands, what CI runs, generated / vendored / migration folders, task IDs, rule files and the problems a script can see in them. `--stage` prepares the folder setup writes its proposals to |
| `sukkal setup-pr [--base main] [--branch name] [--dry-run]` | **GitHub** | Commit the staged setup files on top of the default branch and open a PR. Only `.sukkal/` files and `CLAUDE.md` / `AGENTS.md` / `REVIEW.md` are allowed; your checkout is not touched |
| `sukkal fix-list [PR]` | — | Open review comments on your PR, numbered, with any suggestion and the replies; where your checkout stands (right branch, latest commit pulled, uncommitted files). Default PR: the current branch's |
| `sukkal reply <PR> <numbers> --commit <sha> [--dry-run]` | **GitHub** | Reply "Fixed in `abc1234`" on those threads. Refuses until the commit is on the PR; never resolves a thread |
| `sukkal suggest <PR> <id> --file fix.txt [--lines 40-42]` | local only | Add a committable suggestion to a saved finding (the lines must be in one part of the diff); `--clear` removes it |
| `sukkal fix-stage <PR> <files…>` | local only | Copy files at the PR's head into `SUKKAL_HOME` to write a fix in |
| `sukkal fix-pr <PR> [--findings 2,3] [--dry-run]` | **GitHub** | Open a PR with the staged fix into the author's branch: a new branch `sukkal/fix-<PR>` built on GitHub. Never moves an existing branch; refuses fork PRs and a PR with new commits since the fix was staged |
| `sukkal init [--force]` | repo files | Add templates to the current repo |
| `sukkal doctor` | — | Check that everything Sukkal needs is in place |

`sukkal post` never submits, approves or requests changes unless you pass `--event` yourself.
