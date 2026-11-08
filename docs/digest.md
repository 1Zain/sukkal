# Daily review digest

```
/sukkal:queue digest
```

prints something like:

```
Sukkal: 3 PRs waiting for your review (~55 min) — 1 high risk, 1 waiting over 24h
• [high] acme/api#412 Add refund endpoint — waiting for your first review, waiting 26h, ~25 min — https://…
• [medium] acme/web#88 New checkout page — new commits since your review, waiting 3h, ~20 min — https://…
• [low] acme/api#415 Fix typo in error — waiting for your first review, waiting 1h, ~5 min — https://…
```

## Send it to Slack

Create a Slack [incoming webhook](https://api.slack.com/messaging/webhooks), then:

```bash
export SUKKAL_SLACK_WEBHOOK="https://hooks.slack.com/services/…"
sukkal queue --digest --slack
```

Any service that accepts `{"text": "…"}` works with `--webhook <URL>`. Keep the webhook URL secret —
don't commit it.

## Every morning, automatically

The digest only needs the GitHub CLI, so a plain scheduled job works. With cron on macOS or Linux
(`crontab -e`), every weekday at 9:00:

```cron
0 9 * * 1-5 SUKKAL_SLACK_WEBHOOK="https://hooks.slack.com/services/…" /path/to/plugins/sukkal/bin/sukkal queue --digest --slack
```

Find the plugin path with `claude plugin details sukkal`. You can also ask Claude Code to schedule
`/sukkal:queue digest` as a recurring task.

## How the queue decides

A PR is **waiting on you** when your review was requested and you haven't reviewed it, or when there are
new commits since your last review. It's **waiting on the author** when CI is failing or you requested
changes and nothing was pushed since. PRs waiting on you come first, then by risk, then by how long
they've waited. Drafts are left out unless you pass `--drafts`.
