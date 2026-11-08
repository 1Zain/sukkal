---
name: docs
description: Docs, changelog and comments are updated with the behavior
severity: minor
default: off
---
Look for:
- New or changed config options, flags, environment variables or commands with no docs update
- Public APIs, CLI output or behavior changes with no changelog entry where the project keeps one
- READMEs or guides that now describe the old behavior
- Docstrings or comments that contradict the new code

Don't report:
- Missing docs for internal code
- Wording and grammar in docs, unless it changes the meaning
