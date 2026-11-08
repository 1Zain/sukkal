---
name: post
description: Post findings from the last Sukkal review of a PR as a draft (pending) GitHub review the lead can edit and submit.
argument-hint: "<PR> <numbers|all> [--replace-pending]"
disable-model-invocation: true
allowed-tools: Bash(sukkal post *) Bash(sukkal show *)
---

# Post picked findings

Arguments: `$ARGUMENTS` — a PR, then the finding numbers from the last `/sukkal:review` (e.g. `1,3`,
`2-4`, `all`).

1. If no numbers were given, run `sukkal show <pr>` and list the saved findings (number, severity,
   title, file:line), then ask which to post. Stop until the lead answers.
2. Run `sukkal post $ARGUMENTS` (if `sukkal` isn't found: `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal" post $ARGUMENTS`).
3. Report: the review link, how many comments are inline, and which findings went into the review body
   because their lines aren't in the diff. Remind the lead the review is **pending** — only they can see
   it until they submit it on GitHub, where they can edit every comment first.

If it says a pending review already exists, explain the choice (submit or discard it on GitHub, or
replace it) and only run again with `--replace-pending` after a clear yes. Never add `--event` unless
the lead explicitly asks to submit, approve or request changes.
