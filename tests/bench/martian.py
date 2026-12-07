"""Sukkal on Martian's Code Review Bench, offline set (https://github.com/withmartian/code-review-benchmark).

The benchmark's 50 PRs live as public forks in the `code-review-benchmark` org, one per tool. Sukkal
reviews the `claude-code` fork of each (same code as every other fork) read-only, as a reviewer, and
never posts. `export` turns each review into exactly what `sukkal post <PR> all` would post (inline
comments, plus one comment for findings outside the diff); `inject` adds them to Martian's
`benchmark_data.json` as the tool `sukkal`. Martian's own pipeline then extracts, deduplicates and
judges them (see tests/bench/README.md).

    python3 tests/bench/martian.py review --data <offline>/results/benchmark_data.json --out <dir> [--only 1,5] [--concurrency 3]
    python3 tests/bench/martian.py export --data … --out <dir> [--raw]
    python3 tests/bench/martian.py inject --data … --out <dir> [--raw]

`--raw` exports every candidate the check runners found, the saved findings plus the review's
`dropped` list (duplicates, verifier drops, under the confidence bar), as the tool `sukkal-raw`:
judging both shows whether a golden problem was never found or found and then dropped.

The review session can't run `gh pr view` / `gh issue view`: the forks carry other tools' comments,
and Sukkal's own context leaves other reviewers' threads out of a reviewer's review.
"""

import argparse
import concurrent.futures
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PLUGIN = os.environ.get("SUKKAL_E2E_PLUGIN", os.path.join(ROOT, "plugins", "sukkal"))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests", "e2e"))

from run_reviews import ALLOWED  # noqa: E402
from sukkal_cli import post, state  # noqa: E402

TOOL = "sukkal"
FORK_OF = "claude-code"
BENCH_ALLOWED = [a for a in ALLOWED if not a.startswith(("Bash(gh pr view", "Bash(gh issue view"))]


def targets(data):
    """(index from 1, upstream URL, fork PR URL, slug) for every benchmark PR, in the data's order."""
    rows = []
    for i, (url, entry) in enumerate(data.items(), 1):
        fork = next((r for r in entry["reviews"] if r["tool"] == FORK_OF), entry["reviews"][0])
        rows.append((i, url, fork["pr_url"], fork["repo_name"]))
    return rows


def review_one(out, row):
    i, url, fork, slug = row
    home, cwd = os.path.join(out, "home", slug), os.path.join(out, "cwd", slug)
    result_path = os.path.join(out, "runs", f"{slug}.json")
    if latest_run(home)[0] is not None:
        return i, "done before", 0
    for attempt in range(2):  # once more if no review was saved (e.g. GitHub unreachable)
        for path in (home, cwd):
            shutil.rmtree(path, ignore_errors=True)
            os.makedirs(path)
        args = ["claude", "--plugin-dir", PLUGIN, "-p", f"/sukkal:review {fork} --reviewer", "--output-format",
                "json", "--allowedTools"] + BENCH_ALLOWED
        start = time.time()
        proc = subprocess.run(args, cwd=cwd, env=dict(os.environ, SUKKAL_HOME=home), capture_output=True,
                              text=True, timeout=1800)
        if latest_run(home)[0] is not None:
            break
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        result = {"raw": proc.stdout[-4000:]}
    result["_run"] = {"index": i, "upstream": url, "pr_url": fork, "exit_code": proc.returncode, "attempts": attempt + 1,
                      "saved": latest_run(home)[0] is not None,
                      "wall_seconds": round(time.time() - start, 1), "stderr_tail": proc.stderr[-2000:]}
    result["exit_code"] = proc.returncode
    os.makedirs(os.path.dirname(result_path), exist_ok=True)
    json.dump(result, open(result_path, "w"), indent=1)
    return i, f"exit={proc.returncode}", result["_run"]["wall_seconds"]


def cmd_review(args, data):
    rows = targets(data)
    if args.only:
        wanted = {int(x) for x in args.only.split(",")}
        rows = [r for r in rows if r[0] in wanted]
    print(f"{len(rows)} PRs, concurrency {args.concurrency}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(args.concurrency) as pool:
        for i, status, secs in pool.map(lambda r: review_one(args.out, r), rows):
            print(f"#{i}: {status} {secs:.0f}s", flush=True)


def latest_run(home):
    """The saved review and its bundle folder, or (None, None)."""
    states = glob.glob(os.path.join(home, "state", "*", "pr-*.json"))
    if not states:
        return None, None
    run = json.load(open(states[0]))["runs"][-1]
    bundles = sorted(glob.glob(os.path.join(home, "runs", "*", "*", "*", "diff.patch")))
    return run, (os.path.dirname(bundles[-1]) if bundles else None)


def tool_name(args):
    return TOOL + "-raw" if args.raw else TOOL


def review_findings(run, raw):
    if not raw:
        return run["findings"]
    dropped = [dict(d, fp=state.fingerprint(d)) for d in run.get("dropped") or []
               if d.get("path") and d.get("severity") in post.ICONS]
    return run["findings"] + dropped


def cmd_export(args, data):
    reviews, missing = {}, []
    for i, url, fork, slug in targets(data):
        run, bundle = latest_run(os.path.join(args.out, "home", slug))
        if run is None or bundle is None:
            missing.append(i)
            continue
        patch = open(os.path.join(bundle, "diff.patch")).read()
        findings = review_findings(run, args.raw)
        payload, _outside = post.build_payload(findings, patch, run.get("head_sha"))
        comments = [{"path": c["path"], "line": c["line"], "body": c["body"]} for c in payload["comments"]]
        if payload.get("body"):
            comments.append({"path": None, "line": None, "body": payload["body"]})
        result = json.load(open(os.path.join(args.out, "runs", f"{slug}.json")))
        reviews[url] = {"tool": tool_name(args), "repo_name": slug, "pr_url": fork, "review_comments": comments,
                        "findings": len(run["findings"]), "dropped": len(run.get("dropped") or []),
                        "cost_usd": result.get("total_cost_usd"),
                        "session_seconds": round((result.get("duration_ms") or 0) / 1000),
                        "wall_seconds": result.get("_run", {}).get("wall_seconds")}
    path = os.path.join(args.out, f"{tool_name(args)}_reviews.json".replace("-", "_"))
    json.dump(reviews, open(path, "w"), indent=1)
    print(f"{len(reviews)} reviews → {path}" + (f"; missing: {missing}" if missing else ""))


def cmd_inject(args, data):
    tool = tool_name(args)
    reviews = json.load(open(os.path.join(args.out, f"{tool}_reviews.json".replace("-", "_"))))
    backup = args.data + ".orig"
    if not os.path.exists(backup):
        shutil.copy(args.data, backup)
    for url, entry in data.items():
        entry["reviews"] = [r for r in entry["reviews"] if r["tool"] != tool]
        if url in reviews:
            r = reviews[url]
            entry["reviews"].append({k: r[k] for k in ("tool", "repo_name", "pr_url", "review_comments")})
    json.dump(data, open(args.data, "w"), indent=2)
    print(f"added {len(reviews)} {tool} reviews to {args.data} (original kept as {backup})")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["review", "export", "inject"])
    parser.add_argument("--data", required=True, help="Martian's offline/results/benchmark_data.json")
    parser.add_argument("--out", required=True, help="where Sukkal's runs and exports go")
    parser.add_argument("--only", help="benchmark PR numbers (1-50, in the data's order)")
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--raw", action="store_true", help="export/inject every runner candidate as sukkal-raw")
    args = parser.parse_args(argv)
    data = json.load(open(args.data))
    os.makedirs(args.out, exist_ok=True)
    {"review": cmd_review, "export": cmd_export, "inject": cmd_inject}[args.command](args, data)


if __name__ == "__main__":
    main()
