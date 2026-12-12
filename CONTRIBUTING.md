# Contributing to Sukkal

Thanks for helping. Sukkal is a Claude Code plugin; most of it is markdown (skills, agents, checks) plus a
small Python command line with no dependencies beyond the standard library.

**First time?** Fix something small in the docs or a check, or look for issues labeled
[good first issue](https://github.com/1Zain/sukkal/labels/good%20first%20issue) or
[help wanted](https://github.com/1Zain/sukkal/labels/help%20wanted). Have an idea? Open an issue first
so we can talk about it. Small pull requests are welcome, and you can open one early as a draft to ask
for help.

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

- **Pull requests go into `develop`**, not `main`: `main` holds only released versions, which is what
  people install. Branch from `develop` (`feat/…`, `fix/…`, `docs/…`, `test/…`), and when you open the
  pull request, set the base branch to `develop` (GitHub suggests `main`). If you forget, a check tells
  you, and you can change it with **Edit** next to the title.
- Write commit messages that say what changed and why, in the imperative ("Fix wrong line numbers…").
- One topic per pull request. Add a line under `## [Unreleased]` in `CHANGELOG.md` for user-visible changes.
- Releases follow [RELEASING.md](RELEASING.md).

By contributing, you agree that your work is licensed under the [Apache License 2.0](LICENSE).

### Using AI tools

You're welcome to use Claude or other AI tools. You are the author of what you send: read and test it,
and stand behind it as your own. Credit lines such as `Co-Authored-By` may stay in your commits.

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
| `.claude-plugin/marketplace.json` | This repo is a plugin marketplace |
| `plugins/sukkal/` | The plugin users install (only this folder is installed) |
| `plugins/sukkal/skills/` | The `/sukkal:*` commands |
| `plugins/sukkal/skills/review/pipeline.md` | The review pipeline shared by `review` and `self` |
| `plugins/sukkal/agents/` | `check-runner` and `verifier` subagents |
| `plugins/sukkal/checks/` | Built-in checks |
| `plugins/sukkal/bin/sukkal` | The command line's launcher, on Claude Code's PATH while the plugin is on |
| `plugins/sukkal/scripts/sukkal_cli/` | The `sukkal` command line (Python, standard library only) |
| `plugins/sukkal/defaults/config.yaml` | Built-in settings |
| `plugins/sukkal/reference/` | Docs the skills read at runtime |
| `plugins/sukkal/templates/` | Files users copy into their repos |
| `docs/` | User documentation |
| `tests/` | Unit tests; `tests/e2e/` and `tests/bench/` for end-to-end runs and benchmarks |
| `ROADMAP.md` | Where Sukkal is going |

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
