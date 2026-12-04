---
name: bugs
description: Logic errors that make the code do the wrong thing
severity: critical
default: on
---
Find changes that will produce wrong results or crash in real use.

Look for:
- Wrong conditions: inverted checks, off-by-one, `<` vs `<=`, wrong operator precedence
- Null / undefined / empty values that aren't handled where the new code assumes them
- Wrong variable, field or argument used (copy-paste mistakes, swapped parameters)
- State that isn't updated, updated twice, or updated in the wrong order
- Return values or errors ignored where the caller depends on them
- Async mistakes: missing `await`, unhandled promise, callback called twice
- Type or unit confusion: seconds vs milliseconds, cents vs units, strings vs numbers
- Resource leaks: files, connections or locks not closed on every path
- Behavior that contradicts the PR's stated intent or the code around it
- Code outside the diff that the change breaks (listed in `callers.txt`): calls with the old arguments,
  imports of a removed, renamed or moved name, callers that rely on the old return value or errors

Don't report:
- Style, naming or structure (other checks cover those)
- "Could be null" guesses without tracing where the value comes from
- Problems in code the PR didn't touch, unless the change triggers them
