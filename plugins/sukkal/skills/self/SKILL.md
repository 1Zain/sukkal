---
name: self
description: Check your own work before asking for review, with your team's Sukkal rules — your local branch (including uncommitted changes and new files) or your pushed PR. Gives problems to fix, optional polish and a ready check, and offers to fix them. Never posts anything.
argument-hint: "[PR number or URL] [--base main] [--quick|--deep] [--only a,b] [--skip a,b]"
allowed-tools: Bash(sukkal context *) Bash(sukkal file *) Bash(sukkal show *) Bash(git log *) Bash(git show *) Bash(git blame *) Bash(git diff *) Bash(git status *) Read Grep Glob
---

# Check your own work

Arguments: `$ARGUMENTS`

1. Build the context with one command, on its own (no `2>&1`, `||` or pipes):
   - **A PR number or URL in the arguments** (your pushed PR): `sukkal context $ARGUMENTS --author`.
     It reads the PR from GitHub with the team's rules from its base branch, its CI status and the
     open review comments.
   - **Otherwise** (your local branch): `sukkal context --local $ARGUMENTS`. It compares your branch
     with the base branch, including uncommitted changes and new files not yet added to git (ignored
     files stay out), and uses this repo's Sukkal settings.

   Only if it reports that `sukkal` isn't found, run the same command as
   `python3 "${CLAUDE_PLUGIN_ROOT}/bin/sukkal" context …`.
2. Read `${CLAUDE_PLUGIN_ROOT}/skills/review/pipeline.md` and follow steps 1–5.
3. Write the briefing and finish as `${CLAUDE_PLUGIN_ROOT}/skills/review/author.md` says. Don't save,
   post or comment anything.
