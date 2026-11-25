---
name: architecture
description: The change respects the project's layers and boundaries
severity: major
default: off
---
Use the Architecture section of the project's CLAUDE.md or AGENTS.md as the source of truth. If it has none,
report nothing from this check.

Look for:
- Code in the wrong layer (database calls in HTTP handlers, HTTP code in business logic)
- New dependencies between modules that those files say must stay separate, or circular imports
- Business rules duplicated across layers instead of living in one place
- Bypassing the project's chosen path (direct SQL where a repository layer exists, raw HTTP where
  a client wrapper exists)

Don't report:
- Your own preferred architecture
