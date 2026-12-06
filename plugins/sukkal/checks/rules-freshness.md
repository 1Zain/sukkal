---
name: rules-freshness
description: CLAUDE.md and AGENTS.md still match the project after this change
severity: minor
needs: rules
default: on
applies_to: ["package.json", "pyproject.toml", "requirements*.txt", "Pipfile", "setup.cfg", "/setup.py", "tox.ini", "pytest.ini", "go.mod", "Cargo.toml", "Gemfile", "composer.json", "pom.xml", "build.gradle*", "settings.gradle*", "Makefile", "justfile", "**/Dockerfile*", "**/docker-compose*.yml", "**/compose*.yml", ".github/workflows/**", ".gitlab-ci.yml", ".circleci/**", "**/.env.example", "**/.env.sample", "**/.env.template", "**/jest.config*", "**/vitest.config*", "**/tsconfig*.json", "**/eslint.config*", "**/.eslintrc*", "**/ruff.toml", ".pre-commit-config.yaml", ".nvmrc", ".node-version", ".python-version", ".tool-versions", "pnpm-workspace.yaml", "turbo.json", "nx.json"]
---
The project's rule files (`docs/**/CLAUDE.md` and `docs/**/AGENTS.md` in the bundle, from the base
branch) tell people and AI tools how this project works: its commands, folders, tools and settings.
Find where this PR makes them wrong.

Look at changes to:
- the package manager, or the commands to install, build, test or lint (package.json scripts, Makefile
  targets, CI steps)
- the test framework, linter, formatter or build tool
- the folder layout: files or folders a rule file names that this PR deletes, renames or moves
- environment variables, when a rule file lists them
- what CI runs, when a rule file says what CI covers

Report only when a rule file **now says something false** — a command, path, tool or setting that no
longer exists or works that way — or lists environment variables and misses a new required one, and the
PR doesn't update that file. Give **one finding for the whole PR**, Minor:
- `path` / `line`: the changed line that makes the rule file wrong.
- `evidence`: quote the stale text with its file and line (`CLAUDE.md:14 says "Run npm test"`), then
  what changed.
- `fix`: the new text for the rule file, in one line.

If a list of paths follows below, check each one before reporting it: a folder may still exist when only
some of its files moved (look at the PR's other files, or `sukkal file <pr> <path>` for a file in it).

Don't report:
- Rule files that don't mention what changed.
- Changes a rule file in this PR already reflects.
- README or other docs (the `docs` check covers them).
