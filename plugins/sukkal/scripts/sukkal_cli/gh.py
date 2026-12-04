"""Thin wrappers around the GitHub CLI (`gh`). All GitHub access goes through here."""

import json
import subprocess
from functools import lru_cache


class GhError(RuntimeError):
    pass


def run(args, input_text=None):
    try:
        result = subprocess.run(["gh"] + list(args), input=input_text, capture_output=True, text=True)
    except FileNotFoundError:
        raise GhError("the GitHub CLI (gh) is not installed: https://cli.github.com")
    if result.returncode != 0:
        raise GhError(result.stderr.strip() or f"gh {' '.join(args)} failed")
    return result.stdout


def run_json(args, input_text=None):
    out = run(args, input_text)
    return json.loads(out) if out.strip() else None


def api(path, method="GET", body=None, headers=None, paginate=False):
    """Call the REST API. With paginate=True, fetch every page of a list and return one list."""
    args = ["api", path, "-X", method]
    for name, value in (headers or {}).items():
        args += ["-H", f"{name}: {value}"]
    if paginate:
        args += ["--paginate", "--slurp"]
    if body is not None:
        args += ["--input", "-"]
        return run_json(args, json.dumps(body))
    data = run_json(args)
    if paginate and isinstance(data, list):
        return [item for page in data for item in (page if isinstance(page, list) else [page])]
    return data


def api_raw(path, ref=None):
    """Fetch a file's raw contents. Returns None if it doesn't exist."""
    query = f"?ref={ref}" if ref else ""
    try:
        return run(["api", f"{path}{query}", "-H", "Accept: application/vnd.github.raw"])
    except GhError as err:
        if "404" in str(err) or "Not Found" in str(err):
            return None
        raise


def graphql(query, **variables):
    args = ["api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        if value is None:
            continue
        flag = "-F" if isinstance(value, (int, bool)) else "-f"
        args += [flag, f"{name}={json.dumps(value) if isinstance(value, bool) else value}"]
    data = run_json(args)
    if data.get("errors"):
        raise GhError("; ".join(e.get("message", "GraphQL error") for e in data["errors"]))
    return data["data"]


@lru_cache(maxsize=1)
def viewer():
    return run(["api", "user", "--jq", ".login"]).strip()


@lru_cache(maxsize=1)
def current_repo():
    """The GitHub repo of the current directory, e.g. owner/name."""
    try:
        return run(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]).strip()
    except GhError:
        raise GhError("couldn't tell which GitHub repo this is; pass --repo owner/name or a PR URL")
