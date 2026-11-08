# Measure your review baseline

Before you start using Sukkal, measure how code review works in your repository today. Run the same script again after a few weeks to see what changed.

## Run it

You need the [GitHub CLI](https://cli.github.com) logged in (`gh auth login`) with read access to the repository.

```bash
python3 plugins/sukkal/scripts/baseline.py OWNER/REPO
```

Options:

| Option | Default | Meaning |
|---|---|---|
| `--days N` | 90 | Only PRs opened and merged in the last N days |
| `--limit N` | 100 | Analyze at most N merged PRs (newest first) |
| `--include-bots` | off | Also count PRs opened by bots (Dependabot, Renovate, …) |
| `--json FILE` | — | Also save the full results, per PR, to FILE |

Example output:

```
Review baseline for The-PR-Agent/pr-agent: 39 merged PRs, last 90 days

Metric                      Median       P75
Time to first review          3.4h      6.9h
Time in review                3.9h     13.0h
Cycle time                    5.3h     12.9h
PR size (lines)                 86       184
PR size (files)                  5         7
Merged without review           0%
```

## What each metric means

| Metric | From | To |
|---|---|---|
| **Time to first review** | The PR is ready for review (opened, or moved out of draft) | The first review by a person other than the author |
| **Time in review** | The PR is ready for review | Merged |
| **Cycle time** | The first commit in the PR | Merged |
| **PR size** | Lines added + deleted, and files changed | |
| **Merged without review** | Share of PRs merged with no review by a person other than the author | |

**Median** is the typical PR. **P75** means 75% of PRs were faster (or smaller) than this number — it shows how bad the slow PRs get.

## Limits

- Only **submitted reviews** count (approve, request changes, or comment as a review). A plain comment in the conversation doesn't count as a review.
- Reviews by bots and by the PR's own author are ignored.
- Times are wall-clock hours, including nights and weekends.
- Compare numbers only for the same repository, measured the same way.
