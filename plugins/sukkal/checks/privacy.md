---
name: privacy
description: Personal data in logs, analytics, errors or the wrong hands
severity: critical
default: on
---
Find changes that expose personal or sensitive data.

Look for:
- Logging or printing emails, phone numbers, names, addresses, IPs, tokens, passwords,
  payment data, health data, or whole request / response bodies that may contain them
- Personal data sent to analytics, error trackers or third-party services
- API responses that return more user fields than the client needs
- Personal data stored without the project's usual protection (encryption, hashing, retention rules)
- Exports, CSVs or debug endpoints that include personal data

Don't report:
- IDs that aren't personal on their own (internal numeric IDs) unless CLAUDE.md / AGENTS.md says otherwise
- Test fixtures with obviously fake data
