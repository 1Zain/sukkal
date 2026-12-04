"""File locations and glob matching."""

import os
import re
from functools import lru_cache

PLUGIN_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULTS_FILE = os.path.join(PLUGIN_ROOT, "defaults", "config.yaml")
BUILTIN_CHECKS = os.path.join(PLUGIN_ROOT, "checks")
TEMPLATES = os.path.join(PLUGIN_ROOT, "templates")


def sukkal_home():
    """Where Sukkal keeps personal settings and review state (SUKKAL_HOME, default ~/.sukkal)."""
    return os.path.expanduser(os.environ.get("SUKKAL_HOME", "~/.sukkal"))


def personal_config_file():
    return os.path.join(sukkal_home(), "config.yaml")


def repo_state_dir(repo):
    return os.path.join(sukkal_home(), "state", repo.replace("/", "__"))


def runs_dir(repo, pr):
    return os.path.join(sukkal_home(), "runs", repo.replace("/", "__"), str(pr))


@lru_cache(maxsize=512)
def glob_regex(pattern):
    """Translate a glob into a regex. `**` crosses directories, `*` and `?` don't."""
    i, out = 0, ""
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile(out + r"\Z")


def matches(path, pattern):
    """Gitignore-like matching: a pattern without `/` matches the file name anywhere; a leading `/`
    anchors it to the repo root (`/setup.py` is only the root one)."""
    pattern = pattern.strip()
    if not pattern:
        return False
    if pattern.startswith("/"):
        return bool(glob_regex(pattern[1:]).match(path))
    if "/" not in pattern:
        return bool(glob_regex(pattern).match(path.rsplit("/", 1)[-1]))
    return bool(glob_regex(pattern).match(path))


def matches_any(path, patterns):
    return any(matches(path, p) for p in patterns or [])


TEST_PATTERNS = [
    "**/test/**", "**/tests/**", "**/__tests__/**", "**/spec/**", "**/specs/**",
    "*_test.*", "*.test.*", "*_spec.*", "*.spec.*", "test_*.py", "*Test.java", "*Tests.cs",
]

DOC_PATTERNS = ["*.md", "*.mdx", "*.rst", "*.txt", "docs/**", "**/docs/**"]


def is_test_file(path):
    return matches_any(path, TEST_PATTERNS)


def is_doc_file(path):
    return matches_any(path, DOC_PATTERNS)
