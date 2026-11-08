---
name: security
description: Vulnerabilities, secrets and missing access checks
severity: critical
default: on
---
Find changes that let someone do or see what they shouldn't.

Look for:
- Injection: SQL, shell, template, LDAP, path traversal, unsafe deserialization, `eval`
- Missing or weakened authentication / authorization on new routes, handlers or queries
- Data scoped to the wrong user or tenant (queries without the owner/tenant filter)
- Secrets, tokens, keys or passwords added to code, config or logs
- User input reaching HTML without escaping (XSS), redirects without allow-lists (open redirect)
- Server-side requests to user-controlled URLs (SSRF)
- Weak crypto: home-made crypto, MD5/SHA1 for passwords, hard-coded IVs, disabled TLS verification
- Insecure defaults: CORS `*` with credentials, debug mode on, permissive file permissions
- Sensitive data in error messages or API responses

Name the vulnerability class (e.g. "OWASP A01: Broken Access Control") in the finding.

Don't report:
- Theoretical issues with no path from untrusted input
- Test fixtures and example values that are clearly fake
