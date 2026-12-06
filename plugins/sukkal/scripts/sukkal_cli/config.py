"""Layered settings: built-in defaults → profile → organization → repo → personal → flags."""

import copy
import os
import re

from . import paths, yamlish

PROFILES = {
    # min confidence shown, how checks are split across subagents, default finding cap, runner model
    "quick": {"confidence": "high", "runners": "single", "max_comments": 3},
    "standard": {"confidence": "medium", "runners": "auto", "max_comments": 5},
    "deep": {"confidence": "low", "runners": "per-check", "max_comments": 10, "models": {"checks": "inherit"}},
}

RUNNER_STYLES = ("auto", "single", "grouped", "per-check")

CONFIDENCE_ORDER = ["low", "medium", "high"]
SEVERITY_ORDER = ["nit", "minor", "major", "critical"]


class FlagError(ValueError):
    pass


def deep_merge(base, override):
    """Merge dicts recursively; lists and scalars in `override` replace those in `base`."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_yaml_file(path):
    if not path or not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = yamlish.loads(f.read())
    if not isinstance(data, dict):
        raise yamlish.YamlError(f"{path}: the top level must be a mapping")
    return data


def defaults():
    return load_yaml_file(paths.DEFAULTS_FILE)


def skip_paths(base, layers):
    """`skip_paths` adds to the layers before it instead of replacing them, so a repo that skips one
    folder still skips lockfiles and build output. `!pattern` takes a pattern out."""
    patterns = [str(p) for p in base or []]
    for layer in layers:
        value = (layer or {}).get("skip_paths") or []
        for pattern in (split_list(value) if isinstance(value, str) else value):
            pattern = str(pattern).strip()
            if pattern.startswith("!"):
                patterns = [p for p in patterns if p != pattern[1:].strip()]
            elif pattern and pattern not in patterns:
                patterns.append(pattern)
    return patterns


def resolve(org=None, repo=None, personal=None, flags=None):
    """Combine every layer. A profile only fills settings no user layer set explicitly."""
    base = defaults()
    user = {}
    layers = (org, repo, personal, (flags or {}).get("config"))
    for layer in layers:
        user = deep_merge(user, layer or {})
    profile = user.get("profile") or base.get("profile") or "standard"
    if profile not in PROFILES:
        raise FlagError(f"unknown profile {profile!r}; use quick, standard or deep")
    cfg = deep_merge(deep_merge(base, PROFILES[profile]), user)
    cfg["profile"] = profile
    cfg["skip_paths"] = skip_paths(base.get("skip_paths"), layers)
    cfg["on_pass"] = pass_mode(cfg.get("on_pass"))
    cfg["models"] = models(cfg.get("models"))
    if cfg.get("runners") not in RUNNER_STYLES:
        cfg["runners"] = "auto"
    return cfg


MODEL_PARTS = ("checks", "verifier")


def models(value):
    """`models` as {'checks': alias, 'verifier': alias}. An alias is a model family name such as sonnet,
    opus or haiku, passed to the subagent; `inherit` (or anything else) means the session's model."""
    value = value if isinstance(value, dict) else {}
    result = {}
    for part in MODEL_PARTS:
        alias = str(value.get(part) or "inherit").strip().lower()
        result[part] = alias if re.fullmatch(r"[a-z]+", alias) else "inherit"
    return result


PASS_MODES = ("comment", "ask", "off")


def pass_mode(value):
    """`on_pass` as comment, ask or off. YAML reads a bare `off`/`no` as False and `on`/`yes` as True;
    any other value asks first, so a typo never posts a comment."""
    if value is None or value is True:
        return "comment"
    if value is False:
        return "off"
    value = str(value).strip().lower()
    return value if value in PASS_MODES else "ask"


PR_URL = re.compile(r"github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)")
PR_SHORT = re.compile(r"^([\w.-]+/[\w.-]+)#(\d+)$")


def parse_pr_ref(text):
    """Accept `123`, `#123`, `owner/repo#123` or a PR URL. Returns (repo or None, number)."""
    text = text.strip()
    match = PR_URL.search(text)
    if match:
        return match.group(1), int(match.group(2))
    match = PR_SHORT.match(text)
    if match:
        return match.group(1), int(match.group(2))
    if re.fullmatch(r"#?\d+", text):
        return None, int(text.lstrip("#"))
    raise FlagError(f"not a pull request: {text!r} (use 123, owner/repo#123 or a PR URL)")


VALUE_FLAGS = {"--only", "--skip", "--task", "--lang", "--comments-lang", "--max", "--since",
               "--repo", "--base"}
BOOL_FLAGS = {"--quick", "--standard", "--deep", "--full", "--auto", "--local", "--author", "--reviewer"}


def split_list(value):
    return [item.strip() for item in re.split(r"[,\s]+", value) if item.strip()]


def parse_flags(tokens):
    """Parse review arguments. Returns a dict with `pr`, `repo`, `config` overrides and run options."""
    flags = {"pr": None, "repo": None, "only": [], "skip": [], "task": None, "since": None,
             "full": False, "auto": False, "local": False, "author": False, "reviewer": False,
             "base": None, "config": {}}
    tokens = list(tokens)
    i = 0
    while i < len(tokens):
        token = tokens[i]
        name, eq, inline = token.partition("=")
        if name in VALUE_FLAGS:
            if eq:
                value = inline
            else:
                i += 1
                if i >= len(tokens):
                    raise FlagError(f"{name} needs a value")
                value = tokens[i]
            key = name[2:]
            if key in ("only", "skip"):
                flags[key] += split_list(value)
            elif key == "lang":
                flags["config"].setdefault("language", {})["report"] = value
            elif key == "comments-lang":
                flags["config"].setdefault("language", {})["comments"] = value
            elif key == "max":
                if not value.isdigit():
                    raise FlagError("--max needs a number")
                flags["config"]["max_comments"] = int(value)
            else:
                flags[key] = value
        elif token in BOOL_FLAGS:
            if token in ("--quick", "--standard", "--deep"):
                flags["config"]["profile"] = token[2:]
            else:
                flags[token[2:]] = True
        elif token.startswith("--"):
            raise FlagError(f"unknown option {token}")
        elif flags["pr"] is None and not flags["local"]:
            repo, number = parse_pr_ref(token)
            flags["pr"] = number
            if repo:
                flags["repo"] = repo
        else:
            raise FlagError(f"unexpected argument {token!r}")
        i += 1
    return flags


def author_settings(cfg):
    """Polish checks and their cap for a developer checking their own work."""
    block = cfg.get("author") if isinstance(cfg.get("author"), dict) else {}
    polish = block.get("polish")
    names = split_list(polish) if isinstance(polish, str) else [str(n) for n in (polish or [])]
    try:
        cap = max(0, int(block.get("max_polish", 5)))
    except (TypeError, ValueError):
        cap = 5
    return {"polish": names, "max_polish": cap}


def enabled(value):
    """Config switches accept on/off, true/false and yes/no."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in yamlish.TRUE
    return bool(value)


def meets_confidence(level, minimum):
    level = level if level in CONFIDENCE_ORDER else "low"
    minimum = minimum if minimum in CONFIDENCE_ORDER else "medium"
    return CONFIDENCE_ORDER.index(level) >= CONFIDENCE_ORDER.index(minimum)
