---
name: dependencies
description: New or changed dependencies are needed, maintained, safe and licensed
applies_to: ["package.json", "requirements*.txt", "pyproject.toml", "Pipfile", "/setup.py", "setup.cfg", "go.mod", "Cargo.toml", "Gemfile", "*.gemspec", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "*.csproj", "pubspec.yaml", "Podfile", "Package.swift"]
severity: major
default: on
---
Review dependency manifest changes.

Look for:
- A new dependency for something the project already has, or the standard library already does
- Packages with names that look like typos of popular ones (typosquatting)
- Very old, unmaintained or deprecated packages, or pre-release versions in production code
- Version ranges looser than the project's convention (e.g. `*`, `latest`, `>=` with no upper bound)
- Major version bumps with breaking changes and no matching code changes
- Licenses that may conflict with the project's (e.g. GPL/AGPL in a closed or permissive project)
- Dev-only tools added as runtime dependencies

Say what you're unsure about ("I can't check the license from the diff") instead of guessing.

Don't report:
- Lockfile churn (lockfiles are skipped by default)
- Patch and minor updates of well-known packages
