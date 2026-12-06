---
name: api-breaking
description: Changes that break clients of a public API, SDK or contract
applies_to: ["**/api/**", "**/apis/**", "**/routes/**", "**/controllers/**", "**/handlers/**", "*.proto", "**/openapi*", "**/swagger*", "*.graphql", "**/graphql/**", "**/schema/**", "**/public/**", "**/sdk/**"]
severity: major
default: on
---
Find changes that will break code or systems that depend on this one.

Look for:
- Removed or renamed endpoints, fields, parameters, enum values or exported functions
- Changed types, formats, units or meaning of an existing field
- A field that becomes required, or a response field that can now be missing or null
- Changed status codes, error shapes or pagination behavior
- Protobuf / GraphQL changes that reuse field numbers or remove fields without deprecation
- No versioning, deprecation notice or migration note where the project uses them

Say who breaks ("mobile clients on old versions", "the billing service") when you can tell.

A public endpoint can have callers outside this repository, so a removed or renamed one is a finding
even when nothing in the repo calls it. "Unused" in the PR description is the author's claim, not
evidence: report it, and say what would prove it (a deprecation period, access logs).

Don't report:
- Additive changes (new optional fields, new endpoints)
- Internal modules that aren't part of a public contract
