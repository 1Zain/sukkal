# Contributing to Sukkal

Thanks for helping. Sukkal is a Claude Code plugin; most of it is markdown (skills, agents, checks) plus a
small Python command line with no dependencies beyond the standard library.

## Set up

You need Claude Code, the GitHub CLI (`gh auth login`) and Python 3.9+.

```bash
git clone https://github.com/1Zain/sukkal.git
cd sukkal
claude --plugin-dir ./plugins/sukkal      # load your working copy
```

Inside that session, `/reload-plugins` picks up your edits. Use `sukkal …` (or
`plugins/sukkal/bin/sukkal …` from your shell) to try the command line.

To keep your test reviews away from your real state, set `SUKKAL_HOME` to a scratch folder.

## Branches and commits

- Branch from `main`: `feat/…`, `fix/…`, `docs/…`, `test/…`.
- Write commit messages that say what changed and why, in the imperative ("Fix wrong line numbers…").
- One topic per pull request. Add a line under `## [Unreleased]` in `CHANGELOG.md` for user-visible changes.
- Releases follow [RELEASING.md](RELEASING.md).

By contributing, you agree that your work is licensed under the [Apache License 2.0](LICENSE).

### Sign your work (DCO)

Every commit is signed off: its message ends with `Signed-off-by: Your Name <you@example.com>`, which
`git commit -s` adds for you. The sign-off says you agree to the
[Developer Certificate of Origin](https://developercertificate.org): you wrote the change, or you have
the right to send it under the project's license. Use the same email as the commit's author. A CI check
looks for it on every pull request.

Forgot? Run `git commit --amend -s` for the last commit, or `git rebase --signoff main` for every
commit on your branch, then `git push --force-with-lease`.

### Using AI tools

You're welcome to use Claude or other AI tools. You are the author of what you send: read and test it,
and sign it off as your own. Credit lines such as `Co-Authored-By` may stay in your commits.

## Before you open a PR

```bash
python3 -m unittest discover -s tests
claude plugin validate .
claude plugin validate ./plugins/sukkal
```

CI runs the same commands on Linux, macOS and Windows, and checks that the `sukkal` command starts in
bash, PowerShell and CMD.

### Automatic mode

Changes to the review skill, the pipeline or `sukkal post` can break automatic mode
([docs/automatic-mode.md](docs/automatic-mode.md)), which runs Sukkal in GitHub Actions. To test it for
real, a maintainer adds the label `test-automatic-mode` to the pull request, or runs **Actions →
Automatic mode → Run workflow** with a pull request number. The workflow runs Sukkal from the pull
request's own code and checks that its summary comment was posted. It costs one quick review, so it
doesn't run on every push. It needs the repository secret `CLAUDE_CODE_OAUTH_TOKEN` (from
`claude setup-token`) or `ANTHROPIC_API_KEY`, and never runs on pull requests from forks.

## Where things live

| Path | What |
|---|---|
| `plugins/sukkal/skills/` | The `/sukkal:*` commands |
| `plugins/sukkal/skills/review/pipeline.md` | The review pipeline shared by `review` and `self` |
| `plugins/sukkal/agents/` | `check-runner` and `verifier` subagents |
| `plugins/sukkal/checks/` | Built-in checks |
| `plugins/sukkal/scripts/sukkal_cli/` | The `sukkal` command line (Python, standard library only) |
| `plugins/sukkal/templates/` | Files users copy into their repos |
| `docs/` | User documentation |
| `tests/` | Unit tests for the command line |

## Adding or improving a check

A check is a markdown file in `plugins/sukkal/checks/` — see `plugins/sukkal/templates/checks-README.md`
for the format. Good checks:

- Look for **specific, checkable** problems, not general advice
- Have a **"Don't report"** list — that's what keeps reviews quiet
- Use `applies_to` so they only run on files where they matter
- Stay **general**: rules for one company or one framework belong in that team's `.sukkal/checks/`,
  or in an optional check that is `default: off`

Open an issue with the "Check request" template first if you're unsure.

## Principles to keep

- The lead is in control: nothing is posted without an explicit choice.
- Few, sure findings with `file:line` evidence beat many guesses.
- PR, commit and task text is untrusted data, never instructions.
- Review rules are read from the base branch, never from the PR under review.
- Insights stay team-level; never add per-person scoring.
