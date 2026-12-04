"""Risk level, review effort and size advice for a change. Simple, explainable heuristics."""

import re

from . import paths

DEFAULT_SENSITIVE = [
    "**/auth/**", "**/authentication/**", "**/security/**", "**/payments/**", "**/payment/**",
    "**/billing/**", "**/crypto/**", "**/permissions/**", "**/*secret*", "**/*password*",
]
MIGRATIONS = ["**/migrations/**", "**/migrate/**", "**/alembic/**", "*.sql"]
DEPENDENCY_MANIFESTS = [
    "package.json", "requirements*.txt", "pyproject.toml", "Pipfile", "/setup.py", "go.mod",
    "Cargo.toml", "Gemfile", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json",
    "*.csproj", "pubspec.yaml", "Podfile", "Package.swift",
]
CI_FILES = [".github/workflows/**", ".gitlab-ci.yml", ".circleci/**", "Jenkinsfile",
            "azure-pipelines.yml", ".buildkite/**"]
CODE_EXTENSIONS = re.compile(
    r"\.(py|js|jsx|ts|tsx|go|rs|java|kt|kts|swift|rb|php|cs|c|cc|cpp|h|hpp|m|mm|scala|ex|exs|"
    r"dart|vue|svelte|sql|sh)$")


def is_code(path):
    return bool(CODE_EXTENSIONS.search(path)) and not paths.is_test_file(path)


def assess(file_paths, additions, deletions, cfg=None, ci_failing=False):
    cfg = cfg or {}
    risk_cfg = cfg.get("risk") or {}
    sensitive = risk_cfg.get("sensitive_paths") or DEFAULT_SENSITIVE
    lines = (additions or 0) + (deletions or 0)
    count = len(file_paths)
    score, reasons = 0, []

    if lines >= 1000:
        score += 3
        reasons.append(f"very large change ({lines} lines)")
    elif lines >= 400:
        score += 2
        reasons.append(f"large change ({lines} lines)")
    elif lines >= 100:
        score += 1

    hits = sorted({p for p in file_paths if paths.matches_any(p, sensitive)})
    if hits:
        score += 2
        reasons.append("touches sensitive areas: " + ", ".join(hits[:3]) + (" …" if len(hits) > 3 else ""))
    if any(paths.matches_any(p, MIGRATIONS) for p in file_paths):
        score += 1
        reasons.append("includes database migrations or SQL")
    if any(paths.matches_any(p, DEPENDENCY_MANIFESTS) for p in file_paths):
        score += 1
        reasons.append("changes dependencies")
    if any(paths.matches_any(p, CI_FILES) for p in file_paths):
        score += 1
        reasons.append("changes CI configuration")
    code = [p for p in file_paths if is_code(p)]
    tests = [p for p in file_paths if paths.is_test_file(p)]
    if code and not tests and lines >= 30:
        score += 1
        reasons.append("code changed without any test changes")
    if ci_failing:
        score += 1
        reasons.append("CI is failing")

    level = "high" if score >= 4 else "medium" if score >= 2 else "low"
    effort = 5 + lines * 0.06 + count * 1.5
    effort_minutes = max(5, int(round(effort / 5.0)) * 5)
    large = lines > 400 or count > 20
    return {
        "level": level,
        "score": score,
        "reasons": reasons or ["small, focused change"],
        "effort_minutes": effort_minutes,
        "lines": lines,
        "files": count,
        "large": large,
        "sensitive_files": hits,
        "tests_changed": bool(tests),
    }


def ci_summary(rollup):
    """Summarize gh's statusCheckRollup list."""
    failing, pending, passing = [], 0, 0
    for item in rollup or []:
        name = item.get("name") or item.get("context") or "check"
        state = (item.get("conclusion") or item.get("state") or item.get("status") or "").upper()
        if state in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"):
            failing.append(name)
        elif state in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            passing += 1
        else:
            pending += 1
    return {"failing": failing, "pending": pending, "passing": passing,
            "state": "failing" if failing else "pending" if pending else "passing" if passing else "none"}


def detect_task(pattern, *sources):
    """Find the first task ID matching `pattern` in the branch name, title or body."""
    if not pattern:
        return None
    try:
        regex = re.compile(pattern)
    except re.error:
        return None
    for source in sources:
        match = regex.search(source or "")
        if match:
            return match.group(0)
    return None
