---
name: tests
description: Missing, weak or misleading tests for the change
severity: major
default: on
---
Check that the behavior this PR adds or fixes is tested, and that the tests would catch a regression.

Look for:
- New behavior (a function, route, branch, config option) with no test at all
- A bug fix without a test that fails on the old code and passes on the new code
- Tests that can't fail: no assertions, asserting on mocks only, assertions that are always true
- Tests that only cover the happy path when the change adds error handling or edge cases
- Tests changed to match new (possibly wrong) behavior instead of the intended behavior
- Flaky patterns: real time, sleeps, random data, network, order-dependent state

Don't report:
- Missing tests for trivial code (getters, re-exports, logging-only changes)
- Coverage percentages; talk about behaviors, not lines
- Test style preferences
