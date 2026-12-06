---
name: feedback
description: Tell Sukkal which review findings were useful or wrong so it learns; checks the team keeps rejecting get muted automatically. Also shows learning stats.
argument-hint: "<PR> 1:up 2:down \"why\" | stats | reasons | reset <check>"
allowed-tools: Bash(sukkal feedback *) Bash(sukkal show *) Bash(sukkal rule-pr *)
---

# Feedback

Arguments: `$ARGUMENTS`

Signals: `up` (useful), `down` (wrong or not useful), `fixed` (the author fixed it), `dismissed`
(resolved without a change). A finding the lead posts already counts as useful.

- `stats` → run `sukkal feedback stats` and show a table: check, useful rate, ratings, muted. Explain
  that a check is muted after `learning.min_ratings` ratings with a useful rate under
  `learning.min_useful_rate` (see `.sukkal/config.yaml`), and that `--only <check>` still runs it.
- `reset <check>` → run `sukkal feedback reset <check>` to clear its ratings and unmute it.
- `reasons` → run `sukkal feedback reasons` and show, per check, why findings were rejected.
- Otherwise, if the lead described feedback in words ("2 was wrong, 3 was great"), turn it into
  `N:signal` items. If you need the numbers, run `sukkal show <pr>` first. Then run
  `sukkal feedback <pr> <items>`, with the reason in quotes when the lead gave one
  (`sukkal feedback 12 2:down "we allow print in scripts/"`).
- If the output lists `propose_rule_for`, follow "A rule from repeated reasons" in
  `${CLAUDE_PLUGIN_ROOT}/skills/review/SKILL.md`: three similar reasons become one proposed
  `REVIEW.md` line, and a PR only after the lead's yes.

(If `sukkal` isn't found, use `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal"`.)

Confirm what was recorded in one line, and mention any check that is now muted.
