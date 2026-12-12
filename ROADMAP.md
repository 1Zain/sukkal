# Roadmap

Where Sukkal is going. There are no dates: each step ships when it's ready. Ideas and questions are
welcome: [open an issue](https://github.com/1Zain/sukkal/issues/new/choose).

## Now: the public beta (0.4.0-beta)

Built and tested (see the [changelog](CHANGELOG.md)):

- **Reviews for the lead**: a briefing first (what the PR does, its risk, where to start reading), then
  a few verified findings with `file:line` evidence. Nothing is posted until the lead picks it.
- **Developer mode** (`/sukkal:self`): the same rules on your own work before you ask for review.
- **The fix loop** (`/sukkal:fix`): fix the findings you choose; Sukkal commits only after your yes.
- **Learning**: Sukkal learns from the team's replies and stops raising what the team dismisses.
- **Smart setup** (`/sukkal:config`), **task fit** with ClickUp, Jira, Linear, Asana, monday.com,
  Azure DevOps or GitHub Issues, and an **automatic mode** for GitHub Actions.
- **macOS, Linux and Windows**.
- Tested end to end on 51 pull requests and on public benchmarks, with
  [wins and losses](docs/benchmarks.md).

## Next: 0.4.0

1. **Anthropic's plugin directory**: list Sukkal so it's easy to find and install.
2. **The first public users**: fix what they run into, in `0.4.0-beta.2`, `beta.3`…
3. **The full end-to-end run** before `0.4.0`.

## Then: 1.0

- Real teams and public users; fix what they run into.
- The bar for 1.0: at least 60% of posted findings get fixed, and fewer than 20% are dismissed.
- The first pull request from an outside contributor is merged.
- Find out why Sukkal's findings match human reviewers' comments less often than Claude Code's on the
  Martian benchmark.

## Later

- **GitLab** support: a good project for contributors.
- More task trackers.

## Not planned

- **A dashboard or web UI**: Sukkal lives in Claude Code and on GitHub.
- **Approving or merging pull requests**: Sukkal prepares; the lead decides.
- **Metrics about individual people**: insights are for the team only.
- **A website**, for now: the README and `docs/` are the home page.
