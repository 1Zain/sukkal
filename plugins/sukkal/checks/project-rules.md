---
name: project-rules
description: The change follows the rules written in the project's CLAUDE.md, AGENTS.md and REVIEW.md
severity: major
needs: rules
default: on
---
The project's rule files (`docs/**/CLAUDE.md`, `docs/**/AGENTS.md` and `docs/**/REVIEW.md` in the
bundle) are the team's own standards, read from the base branch. REVIEW.md's "always check" items are
rules too. A file in a folder applies to changes under that folder; the root
file applies everywhere. When two files disagree, the more specific folder file wins.

1. List the rules that are about the code: architecture and layer boundaries, what belongs in this
   repository and what doesn't (scope), conventions ("always…", "never…", "use X instead of Y"),
   required tests or docs, and danger zones that need extra care.
2. Check the change against each rule that applies to the changed files. Report every clear violation:
   - In `evidence`, quote the rule and the file it comes from — for example
     `CLAUDE.md: "Don't add module features to the core"` — then say how the change breaks it.
   - Point `line` at the code that breaks the rule. For a new file that shouldn't exist at all, use
     its first line.
   - Severity follows `severity.md`. Breaking an architecture, scope or "never" rule is at least Major.

Don't report:
- Rules about how people work rather than what the code does — branch names, commit messages or
  signing, who reviews or merges, release steps, commands to run locally. A diff can't show them.
  (A PR size limit is the exception: report it at Minor.)
- Rules the change follows, or rules that don't apply to the changed files.
- Advice that isn't written as a rule ("we like small functions").
- Rules that only restate general good practice another check already covers (for example
  "no SQL injection"): report those only when the rule asks for something more specific than that check.
