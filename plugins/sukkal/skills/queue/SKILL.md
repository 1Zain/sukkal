---
name: queue
description: Show the pull requests waiting for the lead's review, riskiest and oldest first, with effort estimates and who each PR is waiting on. Also writes the daily review digest.
argument-hint: "[--repo owner/name] [digest] [--slack] [--drafts]"
allowed-tools: Bash(sukkal queue *)
---

# Review queue

Arguments: `$ARGUMENTS`

- If the arguments contain `digest`, run `sukkal queue --digest` (plus `--repo …` if given) and show the
  text. With `--slack`, add `--slack` (sends to the webhook in `$SUKKAL_SLACK_WEBHOOK`; only do this
  when the lead asked to send it).
- Otherwise run `sukkal queue --json` (plus `--repo …` / `--drafts` if given).

(If `sukkal` isn't found, use `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal"`.)

Show the queue as a short table, in the order given (waiting on the lead first, then riskiest, then
oldest):

| # | PR | Risk | Waiting | Effort | Why |
|---|----|------|---------|--------|-----|

Then:
- Total effort for the PRs waiting on the lead ("~45 min of review").
- Call out PRs waiting longer than a day and high-risk ones.
- PRs marked large: suggest asking the author to split them.
- PRs waiting on the author: list them separately and briefly; the lead may want to nudge them.

End with the next step: "Start with #1? → `/sukkal:review <repo>#<number>`".

If nothing is waiting, say so in one line.

To get the digest every morning, see `docs/digest.md` (a scheduled task or cron job running
`sukkal queue --digest --slack`).
