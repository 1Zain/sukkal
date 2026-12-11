"""Thin wrappers around the GitHub CLI (`gh`). All GitHub access goes through here."""

import json
import random
import subprocess
import time
from functools import lru_cache

RETRIES = 5
# The request never left this machine, so trying again is safe even for a write.
NOT_SENT = ("connection refused", "couldn't connect", "no such host", "network is unreachable",
            "temporary failure in name resolution")
# The request may have reached GitHub: try again only when it only reads.
TRANSIENT = ("http 502", "http 503", "http 504", "connection reset", "i/o timeout", "tls handshake timeout",
             "unexpected eof")
READ_COMMANDS = {("pr", "view"), ("pr", "diff"), ("pr", "list"), ("pr", "checks"), ("issue", "view"),
                 ("repo", "view")}


class GhError(RuntimeError):
    pass


def is_read(args):
    """True when `gh <args>` only reads, so repeating it can't change anything."""
    args = list(args)
    if args[:1] == ["api"]:
        if args[1:2] == ["graphql"]:
            return not any(a.startswith("query=") and "mutation" in a.split("{", 1)[0] for a in args)
        return api_method(args) == "GET"
    return tuple(args[:2]) in READ_COMMANDS


def api_method(args):
    """The HTTP method `gh api <args>` uses: the one set with -X/--method, else POST when fields or a
    body are sent (gh's own rule), else GET. An unreadable method counts as a write."""
    for i, a in enumerate(args):
        if a in ("-X", "--method"):
            return args[i + 1].upper() if i + 1 < len(args) else "?"
        if a.startswith("--method="):
            return a.split("=", 1)[1].upper()
        if a.startswith("-X"):
            return a[2:].upper()
    sends = any(a in ("-f", "-F", "--field", "--raw-field", "--input") or a[:2] in ("-f", "-F")
                or a.startswith(("--field=", "--raw-field=", "--input=")) for a in args)
    return "POST" if sends else "GET"


def should_retry(args, stderr):
    err = stderr.lower()
    return any(s in err for s in NOT_SENT) or (is_read(args) and any(s in err for s in TRANSIENT))


def run(args, input_text=None):
    for attempt in range(RETRIES + 1):
        try:
            result = subprocess.run(["gh"] + list(args), input=input_text, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace")
        except FileNotFoundError:
            raise GhError("the GitHub CLI (gh) is not installed: https://cli.github.com")
        if result.returncode == 0:
            return result.stdout
        if attempt < RETRIES and should_retry(args, result.stderr):
            time.sleep(min(0.5 * 2 ** attempt, 4) + random.random() / 2)  # a flaky network or GitHub hiccup
            continue
        raise GhError(result.stderr.strip() or f"gh {' '.join(args)} failed")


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
