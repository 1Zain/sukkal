"""Sukkal and Anthropic's official `code-review` plugin, side by side on 20 sandbox PRs.

Both run headless (`claude -p`) from the sandbox clone on the same PRs, one tool after the other.
Neither posts anything: Sukkal reviews as a reviewer and never posts; `code-review` runs without
`--comment`. Then both outputs go through Martian's Code Review Bench pipeline (extract, dedup, judge)
against plain-language golden comments for the planted problems (sandbox_golden.json), so one judge
scores both. Four clean PRs measure false alarms (Martian skips PRs with no golden comments, so
`report` counts those separately).

    python3 tests/bench/sandbox.py run sukkal --out <dir> [--concurrency 3]
    python3 tests/bench/sandbox.py run code-review --out <dir> [--concurrency 3]
    python3 tests/bench/sandbox.py build --out <dir>        # → <dir>/bench/results/benchmark_data.json
    (judge with Martian's pipeline, see README.md)
    python3 tests/bench/sandbox.py report --out <dir> --model anthropic_claude-opus-4-5-20251101
"""

import argparse
import concurrent.futures
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tests", "e2e"))
sys.path.insert(0, HERE)

from martian import PLUGIN, latest_run  # noqa: E402
from run_reviews import ALLOWED  # noqa: E402
from sukkal_cli import post  # noqa: E402

MANIFEST = json.load(open(os.path.join(ROOT, "tests", "e2e", "results", "manifest.json")))
REPO, SANDBOX = MANIFEST["repo"], MANIFEST["path"]
GOLDEN = json.load(open(os.path.join(HERE, "sandbox_golden.json")))["prs"]
OFFICIAL = os.environ.get("CODE_REVIEW_PLUGIN", os.path.expanduser(
    "~/.claude/plugins/marketplaces/claude-plugins-official/plugins/code-review"))
# code-review's own allowed-tools (minus `gh pr comment`: it never posts without --comment), plus
# what its subagents need to read code.
OFFICIAL_ALLOWED = ["Bash(gh issue view:*)", "Bash(gh search:*)", "Bash(gh issue list:*)", "Bash(gh pr diff:*)",
                    "Bash(gh pr view:*)", "Bash(gh pr list:*)", "Read", "Grep", "Glob", "Agent", "TodoWrite",
                    "Bash(git log *)", "Bash(git show *)", "Bash(git blame *)", "Bash(git diff *)",
                    "Bash(git branch -a)"]
TOOLS = {
    "sukkal": (PLUGIN, lambda pr: f"/sukkal:review {REPO}#{pr} --reviewer", ALLOWED),
    "code-review": (OFFICIAL, lambda pr: f"/code-review:code-review https://github.com/{REPO}/pull/{pr}",
                    OFFICIAL_ALLOWED),
}


def run_one(tool, out, sid):
    plugin, prompt, allowed = TOOLS[tool]
    pr = GOLDEN[sid]["pr"]
    home = os.path.join(out, tool, "home", sid)
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    args = ["claude", "--plugin-dir", plugin, "-p", prompt(pr), "--output-format", "json", "--allowedTools"] + allowed
    start = time.time()
    proc = subprocess.run(args, cwd=SANDBOX, env=dict(os.environ, SUKKAL_HOME=home), capture_output=True, text=True,
                          timeout=1800)
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        result = {"raw": proc.stdout[-4000:]}
    result["_run"] = {"id": sid, "pr": pr, "tool": tool, "exit_code": proc.returncode,
                      "wall_seconds": round(time.time() - start, 1), "stderr_tail": proc.stderr[-2000:]}
    os.makedirs(os.path.join(out, tool, "runs"), exist_ok=True)
    json.dump(result, open(os.path.join(out, tool, "runs", f"{sid}.json"), "w"), indent=1)
    return sid, proc.returncode, result["_run"]["wall_seconds"]


def cmd_run(args):
    ids = args.only.split(",") if args.only else list(GOLDEN)
    print(f"{args.tool}: {len(ids)} PRs, concurrency {args.concurrency}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(args.concurrency) as pool:
        for sid, code, secs in pool.map(lambda s: run_one(args.tool, args.out, s), ids):
            print(f"{sid}: exit={code} {secs:.0f}s", flush=True)


def sukkal_comments(out, sid):
    run, bundle = latest_run(os.path.join(out, "sukkal", "home", sid))
    if run is None:
        return None
    payload, _ = post.build_payload(run["findings"], open(os.path.join(bundle, "diff.patch")).read(), run.get("head_sha"))
    comments = [{"path": c["path"], "line": c["line"], "body": c["body"]} for c in payload["comments"]]
    if payload.get("body"):
        comments.append({"path": None, "line": None, "body": payload["body"]})
    return comments


def official_comments(out, sid):
    path = os.path.join(out, "code-review", "runs", f"{sid}.json")
    if not os.path.isfile(path):
        return None
    text = (json.load(open(path)).get("result") or "").strip()
    return [{"path": None, "line": None, "body": text}] if text else []


def cmd_build(args):
    bench = os.path.join(args.out, "bench")
    os.makedirs(os.path.join(bench, "results"), exist_ok=True)
    data = {}
    for sid, g in GOLDEN.items():
        url = f"https://github.com/{REPO}/pull/{g['pr']}"
        reviews = []
        for tool, get in (("sukkal", sukkal_comments), ("code-review", official_comments)):
            comments = get(args.out, sid)
            if comments is not None:
                reviews.append({"tool": tool, "repo_name": f"{sid}-{tool}", "pr_url": url, "review_comments": comments})
        data[url] = {"pr_title": sid, "original_url": None, "source_repo": "sukkal-playground",
                     "golden_comments": g["comments"], "golden_source_file": "sandbox_golden.json",
                     "az_comment": None, "reviews": reviews}
    path = os.path.join(bench, "results", "benchmark_data.json")
    json.dump(data, open(path, "w"), indent=1)
    print(f"{len(data)} PRs → {path}")


def cmd_report(args):
    """Time, cost and false alarms on clean PRs, per tool (recall and precision come from Martian's
    score_profiles)."""
    bench = os.path.join(args.out, "bench", "results")
    data = json.load(open(os.path.join(bench, "benchmark_data.json")))
    cands = {}
    cand_path = os.path.join(bench, args.model, "candidates.json")
    if os.path.isfile(cand_path):
        cands = json.load(open(cand_path))
    rows = {}
    for tool in TOOLS:
        runs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(args.out, tool, "runs", "*.json")))]
        # The session's own time: a few runs of both tools waited minutes after the session ended.
        secs = sorted(round((r.get("duration_ms") or r["_run"]["wall_seconds"] * 1000) / 1000) for r in runs)
        cost = sorted(r.get("total_cost_usd") or 0 for r in runs)
        clean_alarms = {}
        for sid, g in GOLDEN.items():
            if g["comments"]:
                continue
            url = f"https://github.com/{REPO}/pull/{g['pr']}"
            found = (cands.get(url) or {}).get(tool)
            clean_alarms[sid] = len(found) if isinstance(found, list) else 0
        med = lambda xs: round(statistics.median(xs), 2) if xs else None  # noqa: E731
        rows[tool] = {"runs": len(runs), "median_seconds": med(secs), "median_cost_usd": med(cost),
                      "total_cost_usd": round(sum(cost), 2), "false_alarms_on_clean_prs": clean_alarms}
    print(json.dumps(rows, indent=1))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "build", "report"])
    parser.add_argument("tool", nargs="?", choices=list(TOOLS))
    parser.add_argument("--out", required=True)
    parser.add_argument("--only")
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--model", default="anthropic_claude-opus-4-5-20251101")
    args = parser.parse_args(argv)
    {"run": cmd_run, "build": cmd_build, "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    main()
