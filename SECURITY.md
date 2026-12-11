# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.3.x (including release candidates) | ✅ |
| 0.2.x and older | ❌ — please upgrade |

## Reporting a vulnerability

Please **don't open a public issue** for security problems.

Report privately through GitHub: **Security → Report a vulnerability**
(<https://github.com/1Zain/sukkal/security/advisories/new>).

Include what you found, how to reproduce it, and the impact you see. You'll get a reply within
**5 working days**, and a fix or a plan within **30 days** for confirmed issues. We'll credit you in the
release notes unless you'd rather stay anonymous.

## What counts

Sukkal reads pull requests written by other people, so these matter most:

- Text in a PR, commit, code comment or task that makes Sukkal follow instructions (prompt injection)
- Sukkal posting, approving or changing anything without the lead's choice
- Secret values appearing in briefings, saved findings or posted comments
- A PR changing the rules used to review that same PR
- Anything that sends code or data somewhere other than GitHub, the user's Claude account, a tracker
  they connected, or a webhook they configured

See [docs/security.md](docs/security.md) for how Sukkal handles these by design.
