# Commands

## In Claude Code

| Command | What it does |
|---|---|
| `/sukkal:review <PR> [options]` | Briefing + verified findings. You pick what to post. |
| `/sukkal:post <PR> <numbers>` | Post picked findings from the last review as a pending review |
| `/sukkal:queue [digest] [--repo o/r]` | PRs waiting for you, riskiest and oldest first |
| `/sukkal:self [PR] [--base main]` | Check your own work before review: your branch (with uncommitted changes and new files) or your pushed PR. Problems to fix, optional polish, ready or not; offers to fix |
| `/sukkal:feedback <PR> 1:up 2:down` | Teach Sukkal what was useful; `stats`; `reset <check>` |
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

On a PR you wrote, `/sukkal:review` works like `/sukkal:self`: you get what to fix and a ready check,
and nothing is posted — not even the "Code review passed" comment, which would look like someone else
reviewed it. Add `--reviewer` to review your own PR the usual way.
| `--since <sha>` | Review only changes after this commit |
| `--auto` | Automatic mode for CI: one summary comment, no questions |

### Re-reviews

When you review the same PR again after new commits, Sukkal reviews only what changed since your last
review, tells you which earlier findings were fixed, and never raises again what you dismissed.

## The `sukkal` command line

The skills use it; you can run it too (while the plugin is enabled it's on Claude Code's PATH; from your
shell use `<plugin folder>/bin/sukkal`).

| Command | Writes? | What it does |
|---|---|---|
| `sukkal context <PR> [options]` | local only | Build the review bundle; print a summary |
| `sukkal diff <PR> [--paths a,b] [--since sha]` | — | The PR diff without skipped files |
| `sukkal file <PR> <path> [--ref head\|base\|sha] [--lines 10-40]` | — | A file at the PR head, with line numbers |
| `sukkal save <PR> < findings.json` | local only | Save review findings |
| `sukkal show <PR>` | — | The last saved review |
| `sukkal post <PR> <numbers> [--replace-pending] [--dry-run]` | **GitHub** | Create a pending review |
| `sukkal post <PR> --summary file.md` | **GitHub** | Create or update one summary comment |
| `sukkal queue [--json\|--digest] [--slack\|--webhook URL]` | webhook if asked | Your review queue |
| `sukkal feedback <PR> 1:up 2:down \| stats \| reset <check>` | local only | Learning signals |
| `sukkal insights [--days 90] [--baseline]` | — | Team insights |
| `sukkal comments [--author login] [--days 180]` | — | Past review comments, for rule mining |
| `sukkal checks` | — | All checks and whether each is on |
| `sukkal config [options]` | — | Resolved settings |
| `sukkal scan [--stage] [--offline]` | local only | What the repo is made of: languages, frameworks, commands, what CI runs, generated / vendored / migration folders, task IDs, rule files and the problems a script can see in them. `--stage` prepares the folder setup writes its proposals to |
| `sukkal setup-pr [--base main] [--branch name] [--dry-run]` | **GitHub** | Commit the staged setup files on top of the default branch and open a PR. Only `.sukkal/` files and `CLAUDE.md` / `AGENTS.md` / `REVIEW.md` are allowed; your checkout is not touched |
| `sukkal init [--force]` | repo files | Add templates to the current repo |
| `sukkal doctor` | — | Check that everything Sukkal needs is in place |

`sukkal post` never submits, approves or requests changes unless you pass `--event` yourself.
