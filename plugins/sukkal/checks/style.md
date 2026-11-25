---
name: style
description: Readability, naming and consistency with the project's conventions
severity: minor
default: off
---
Find code that will slow down the next person who reads it. Follow the project's CLAUDE.md /
AGENTS.md conventions first; only fall back to general practice where it says nothing.

Look for:
- Names that don't say what a thing is or does, or that mislead
- Functions doing several unrelated things, or deeply nested logic that could be flattened
- Inconsistency with the code around it (patterns, error style, file layout)
- Comments that describe *what* instead of *why*, or that are now wrong
- Dead code, commented-out code, leftover debug output

Use the "Nit:" severity for anything that is preference rather than a real readability cost.

Don't report:
- Anything a formatter or linter in CI already enforces
- Personal taste that isn't written in CLAUDE.md / AGENTS.md
