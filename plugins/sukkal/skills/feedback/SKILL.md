---
name: feedback
description: Tell Sukkal which review findings were useful or wrong so it learns; checks the team keeps rejecting get muted automatically. Also shows learning stats.
argument-hint: "<PR> 1:up 2:down 3:fixed | stats | reset <check>"
allowed-tools: Bash(sukkal feedback *) Bash(sukkal show *)
---

# Feedback

Arguments: `$ARGUMENTS`

Signals: `up` (useful), `down` (wrong or not useful), `fixed` (the author fixed it), `dismissed`
(resolved without a change). A finding the lead posts already counts as useful.

- `stats` → run `sukkal feedback stats` and show a table: check, useful rate, ratings, muted. Explain
  that a check is muted after `learning.min_ratings` ratings with a useful rate under
  `learning.min_useful_rate` (see `.sukkal/config.yaml`), and that `--only <check>` still runs it.
- `reset <check>` → run `sukkal feedback reset <check>` to clear its ratings and unmute it.
- Otherwise, if the lead described feedback in words ("2 was wrong, 3 was great"), turn it into
  `N:signal` items. If you need the numbers, run `sukkal show <pr>` first. Then run
  `sukkal feedback <pr> <items>`; add `--note "<reason>"` when the lead gave one.

(If `sukkal` isn't found, use `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal"`.)

Confirm what was recorded in one line, and mention any check that is now muted.
