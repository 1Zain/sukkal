---
name: ai-code
description: Common problems in AI-written code — duplication, invented APIs, over-engineering
severity: major
default: on
---
Coding agents write plausible code fast. Check for their typical mistakes, whoever wrote the PR.

Look for:
- Re-implemented helpers: search the repo for an existing function, utility or component that already
  does this, and name it (`src/utils/dates.ts:formatDate`)
- Calls to functions, methods, options or packages that don't exist in this codebase or library version
- Over-engineering: abstractions, factories, config options or layers with a single use
- Dead code: new functions, branches or parameters nothing calls
- Code that doesn't match the surrounding style or the patterns in CLAUDE.md / AGENTS.md
- A bug fix with no test that fails before the fix (ask for one)
- Comments that narrate the change ("// updated to use new logic") instead of explaining why

Don't report:
- Whether a human or an AI wrote the code; only the problems
- Duplication you can't point to with a file and line
