"""Load checks (markdown files with frontmatter) and decide which ones run on a change."""

import os

from . import config, paths, yamlish

CORE_ORDER = ["bugs", "security", "tests", "project-rules", "performance", "style"]


def parse_check(text, source, path, fallback_name):
    meta, body = yamlish.split_frontmatter(text)
    applies = meta.get("applies_to") or []
    if isinstance(applies, str):
        applies = [applies]
    return {
        "name": str(meta.get("name") or fallback_name),
        "description": meta.get("description") or "",
        "applies_to": [str(p) for p in applies],
        "severity": meta.get("severity") or "major",
        "default": config.enabled(meta.get("default", True)),
        "needs": meta.get("needs"),
        "source": source,
        "path": path,
        "body": body,
    }


def load_dir(directory, source):
    found = {}
    if not os.path.isdir(directory):
        return found
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md") or name.upper() == "README.MD":
            continue
        full = os.path.join(directory, name)
        with open(full, encoding="utf-8") as f:
            check = parse_check(f.read(), source, full, name[:-3])
        found[check["name"]] = check
    return found


def load_texts(texts, source):
    """Load checks from {path: text}, e.g. fetched from a repo's base branch."""
    found = {}
    for path, text in sorted(texts.items()):
        if os.path.basename(path).upper() == "README.MD":
            continue
        fallback = os.path.basename(path)[:-3]
        check = parse_check(text, source, path, fallback)
        found[check["name"]] = check
    return found


def builtin():
    return load_dir(paths.BUILTIN_CHECKS, "built-in")


def order_key(name):
    return (CORE_ORDER.index(name) if name in CORE_ORDER else len(CORE_ORDER), name)


NEEDS = {
    "task": ("has_task", "no linked task found"),
    "rules": ("has_rules", "no CLAUDE.md or AGENTS.md in this repo"),
}


def plan(available, cfg, flags, changed_paths, has_task=False, muted=(), has_rules=False):
    """Choose checks and the files each one looks at.

    Returns (to_run, skipped): to_run is [{'name', 'files'}], skipped is [{'name', 'reason'}].
    """
    switches = cfg.get("checks") or {}
    only, skip = set(flags.get("only") or []), set(flags.get("skip") or [])
    unknown = (only | skip) - set(available)
    to_run, skipped = [], [{"name": n, "reason": "no such check"} for n in sorted(unknown)]
    for name in sorted(available, key=order_key):
        check = available[name]
        if only:
            if name not in only:
                continue
        else:
            on = config.enabled(switches[name]) if name in switches else check["default"]
            if not on:
                continue
            if name in muted:
                skipped.append({"name": name, "reason": "muted: the team marked most of its findings as not useful"})
                continue
        if name in skip:
            skipped.append({"name": name, "reason": "skipped with --skip"})
            continue
        need = NEEDS.get(check.get("needs"))
        if need and not {"has_task": has_task, "has_rules": has_rules}[need[0]]:
            skipped.append({"name": name, "reason": need[1]})
            continue
        files = [p for p in changed_paths if not check["applies_to"] or paths.matches_any(p, check["applies_to"])]
        if not files:
            if check["applies_to"]:
                skipped.append({"name": name, "reason": "no changed files match this check"})
            continue
        to_run.append({"name": name, "files": files})
    return to_run, skipped


SINGLE_RUNNER_LINES = 200  # `runners: auto` gives diffs up to this many changed lines one subagent


def runner_style(runners, lines):
    """`auto` means one subagent for a small diff, groups of three checks for a bigger one."""
    if runners == "auto":
        return "single" if lines <= SINGLE_RUNNER_LINES else "grouped"
    return runners


def group(to_run, runners, lines=0):
    """Split the checks to run into subagent groups for the profile's runner style. Each subagent
    starts fresh and loads its own instructions, so fewer subagents cost less."""
    names = [c["name"] for c in to_run]
    if not names:
        return []
    runners = runner_style(runners, lines)
    if runners == "single":
        return [names]
    if runners == "per-check":
        return [[n] for n in names]
    return [names[i:i + 3] for i in range(0, len(names), 3)]
