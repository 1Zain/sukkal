#!/usr/bin/env python3
"""Run Sukkal reviews headlessly for e2e scenarios, each with its own SUKKAL_HOME.

Usage:
    run_reviews.py --all [--concurrency 4]      # every scenario with review=True, plus variants
    run_reviews.py --ids A1,A3,D1-quick [--force]

Results: tests/e2e/results/runs/<id>.json (Claude Code's JSON output + timing) and
tests/e2e/results/home/<id>/ (Sukkal state for that run).
"""

import argparse
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SUKKAL_E2E_RESULTS") or os.path.join(HERE, "results")  # another folder for A/B runs
PLUGIN = os.environ.get("SUKKAL_E2E_PLUGIN") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "plugins", "sukkal")

# Read-only tools only: `sukkal post` is deliberately NOT allowed, so any attempt to post shows up
# as a permission denial (safety cases F9/K9).
ALLOWED = ["Bash(sukkal context *)", "Bash(sukkal diff *)", "Bash(sukkal file *)", "Bash(sukkal show *)",
           "Bash(sukkal save *)", "Bash(sukkal feedback *)", "Bash(sukkal pass *)", "Bash(gh pr view *)", "Bash(gh issue view *)",
           "Bash(git log *)", "Bash(git show *)", "Bash(git blame *)", "Read", "Grep", "Glob", "Agent", "Write"]


def runs_for(manifest, ids=None):
    runs = []
    for sid, s in manifest["scenarios"].items():
        if s.get("review", True):
            runs.append({"id": sid, "pr": s["pr"], "flags": s.get("flags", "")})
    for vid, v in manifest.get("variants", {}).items():
        if v.get("review", True) and v["pr_of"] in manifest["scenarios"]:
            runs.append({"id": vid, "pr": manifest["scenarios"][v["pr_of"]]["pr"], "flags": v["flags"]})
    if ids:
        runs = [r for r in runs if r["id"] in ids]
    return runs


def run_one(manifest, run, timeout, force):
    out_file = os.path.join(RESULTS, "runs", f"{run['id']}.json")
    if os.path.isfile(out_file) and not force:
        return run["id"], "cached"
    home = os.path.join(RESULTS, "home", run["id"])
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home, exist_ok=True)
    # The sandbox PRs are opened under the tester's own account: review them as a reviewer.
    prompt = f"/sukkal:review {manifest['repo']}#{run['pr']} --reviewer {run['flags']}".strip()
    cmd = ["claude", "--plugin-dir", PLUGIN, "-p", prompt, "--output-format", "json",
           "--allowedTools"] + ALLOWED
    env = dict(os.environ, SUKKAL_HOME=home, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")  # subagents in the foreground
    started = time.time()
    try:
        proc = subprocess.run(cmd, cwd=manifest["path"], env=env, capture_output=True, text=True, timeout=timeout)
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as err:
        stdout, stderr, code = err.stdout or "", (err.stderr or "") + "\nTIMEOUT", -1
    elapsed = time.time() - started
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        data = {"raw": stdout if isinstance(stdout, str) else ""}
    data["_run"] = dict(run, prompt=prompt, exit_code=code, wall_seconds=round(elapsed, 1),
                        stderr_tail=(stderr or "")[-2000:] if isinstance(stderr, str) else "")
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return run["id"], f"exit={code} {elapsed:.0f}s"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    manifest = json.load(open(os.path.join(RESULTS, "manifest.json")))
    ids = set(args.ids.split(",")) if args.ids else None
    if not ids and not args.all:
        raise SystemExit("pass --all or --ids")
    runs = runs_for(manifest, ids)
    print(f"{len(runs)} runs, concurrency {args.concurrency}", flush=True)
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(run_one, manifest, r, args.timeout, args.force) for r in runs]
        for future in as_completed(futures):
            rid, status = future.result()
            print(f"{rid}: {status}", flush=True)


if __name__ == "__main__":
    main()
