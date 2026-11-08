---
name: ci-weakening
description: Any change that makes CI or tests catch less is a blocker
applies_to: [".github/workflows/**", ".gitlab-ci.yml", ".circleci/**", "Jenkinsfile", "azure-pipelines.yml", ".buildkite/**", "**/jest.config*", "**/vitest.config*", "**/pytest.ini", "**/tox.ini", "**/.coveragerc", "**/codecov.yml", "**/.nycrc*", "**/karma.conf*", "**/phpunit.xml*", "**/test/**", "**/tests/**", "**/__tests__/**", "*_test.*", "*.test.*", "*.spec.*", "test_*.py", "package.json", "pyproject.toml", "setup.cfg", "Makefile"]
severity: critical
default: on
---
Treat any change that weakens CI as Critical. This matters most for AI-written PRs, which sometimes
"fix" failing checks by switching them off.

Look for:
- Tests deleted, skipped (`skip`, `xit`, `@Ignore`, `pytest.mark.skip`, `.only` left in) or commented out
- Assertions loosened or removed so a failing test passes
- Coverage thresholds lowered; files excluded from coverage or linting
- Workflows that no longer run on pull requests or forks, new `if:` conditions that skip steps,
  `continue-on-error: true`, or `|| true` added to test commands
- Lint or type-check rules disabled, or new `# noqa`, `eslint-disable`, `@ts-ignore` without a reason
- Required checks or branch protections changed in config files
- Broader workflow permissions or secrets exposed to untrusted code (`pull_request_target` with checkout of the PR head)

Don't report:
- Tests removed together with the feature they tested
- Skips with a linked issue and a clear reason, unless they hide the change under review
