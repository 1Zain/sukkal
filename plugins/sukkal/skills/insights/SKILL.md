---
name: insights
description: Team-level code review insights for a repo — what reviews find, where problems cluster, which checks help, and review times. Never per person.
argument-hint: "[--repo owner/name] [--days 90] [--baseline]"
allowed-tools: Bash(sukkal insights *) Bash(sukkal feedback stats*)
---

# Team insights

Arguments: `$ARGUMENTS`

1. Run `sukkal insights $ARGUMENTS` (if `sukkal` isn't found, use
   `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal" insights $ARGUMENTS`). `--baseline` also measures review
   times from GitHub; it takes longer.
2. Show the report, then add **3 suggestions at most**, each tied to a number in the report. Examples:
   - A check with a low useful rate → refine its rules in `.sukkal/checks/` or turn it off.
   - Findings cluster in one area → add rules for it to that folder's `CLAUDE.md` / `AGENTS.md` ("danger zone").
   - Many Critical security findings → consider a security walkthrough with the team.
   - Time to first review is long → try `/sukkal:queue digest` every morning.
3. Keep it team-level. If asked for numbers about individual people, explain that Sukkal doesn't
   record them, by design.
