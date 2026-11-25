---
name: self
description: Let a PR author check their own branch with the team's Sukkal rules before asking for review. Reviews local changes against the base branch; never posts anything.
argument-hint: "[--base main] [--quick|--deep] [--only a,b] [--skip a,b]"
allowed-tools: Bash(sukkal context *) Bash(sukkal show *) Bash(git log *) Bash(git show *) Bash(git blame *) Bash(git diff *) Read Grep Glob
---

# Self-check before review

Arguments: `$ARGUMENTS`

1. Run `sukkal context --local $ARGUMENTS` on its own (no `2>&1`, `||` or pipes). Only if it reports
   that `sukkal` isn't found, run `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal" context --local $ARGUMENTS`. It compares your branch,
   including uncommitted changes, with the base branch and uses this repo's local Sukkal settings.
2. Read `${CLAUDE_PLUGIN_ROOT}/skills/review/pipeline.md` and follow steps 1–6. You're talking to the
   **author**, so:
   - Leave out "Suggested verdict" and "Questions for the author".
   - Phrase findings as things to fix before asking for review.
   - Add "Before you open the PR": a one-line PR description suggestion, and split advice if the
     change is large.
3. Don't save or post anything.
4. End by offering to fix the findings: "Want me to fix 1 and 3?" Make code changes only after the
   author says yes, and only for the findings they picked.
