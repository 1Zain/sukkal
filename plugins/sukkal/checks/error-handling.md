---
name: error-handling
description: Errors are handled, not swallowed, and failures are visible
severity: major
default: off
---
Find failures that will be silent, confusing or unrecoverable.

Look for:
- Empty `catch` / `except` blocks, or catches that log and continue when the caller needs to know
- Catching everything (`catch (e)`, `except Exception`) where a specific error was meant
- Fallback values that hide a failure (returning `[]` or `null` on error without saying so)
- Errors re-thrown without the original cause, losing the stack or context
- Missing timeouts or retries on network calls; retries without backoff or limits
- Partial failures that leave data inconsistent (half-written records, no rollback)
- User-facing error messages that are unhelpful or leak internals

Don't report:
- Deliberate best-effort code that says so in a comment
- Error handling style that matches the rest of the project
