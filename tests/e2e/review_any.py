#!/usr/bin/env python3
"""Review any GitHub PRs headlessly with the working copy of Sukkal, each with its own SUKKAL_HOME.

Usage:
    review_any.py --cwd <local checkout of the repo> [--concurrency 3] [--flags "--full"] owner/repo#12 owner/repo#13

Read-only: each review gets `on_pass: off` in its own personal config, and posting commands are denied
outright (a deny rule wins over the review skill's own `allowed-tools`, which include `sukkal pass`).
Results go to tests/e2e/results/real/<owner__repo>/<pr>/ (`out.json` from Claude Code, plus Sukkal's
state), and a summary of each review is printed.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(os.path.dirname(os.path.dirname(HERE)), "plugins", "sukkal")
REAL = os.path.join(HERE, "results", "real")
ALLOWED = ["Bash(sukkal context *)", "Bash(sukkal diff *)", "Bash(sukkal file *)", "Bash(sukkal show *)",
           "Bash(sukkal save *)", "Bash(gh pr view *)", "Bash(gh issue view *)", "Bash(git log *)",
           "Bash(git show *)", "Bash(git blame *)", "Read", "Grep", "Glob", "Agent", "Write"]
DENIED = ["Bash(sukkal pass *)", "Bash(sukkal post *)", "Bash(gh pr comment *)", "Bash(gh pr review *)",
          "Bash(gh api *)"]


def review(ref, cwd, flags, extra_allowed):
    repo, pr = ref.split("#")
    folder = os.path.join(REAL, repo.replace("/", "__"), pr)
    shutil.rmtree(folder, ignore_errors=True)
    home = os.path.join(folder, "home")
    os.makedirs(home)
    with open(os.path.join(home, "config.yaml"), "w") as f:
        f.write("on_pass: off   # never comment on a PR from a test run\n")
    started = time.time()
    proc = subprocess.run(["claude", "--plugin-dir", PLUGIN, "-p", f"/sukkal:review {ref} --reviewer {flags}".strip(),
                           "--output-format", "json", "--allowedTools"] + ALLOWED + extra_allowed
                          + ["--disallowedTools"] + DENIED,
                          cwd=cwd, env=dict(os.environ, SUKKAL_HOME=home, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1"), capture_output=True, text=True)
    with open(os.path.join(folder, "out.json"), "w") as f:
        f.write(proc.stdout)
    return ref, folder, proc.returncode, time.time() - started


def summary(ref, folder):
    try:
        data = json.load(open(os.path.join(folder, "out.json")))
    except (OSError, json.JSONDecodeError):
        return f"{ref}: no output"
    states = glob.glob(os.path.join(folder, "home", "state", "*", "pr-*.json"))
    findings = json.load(open(states[0]))["runs"][-1]["findings"] if states else None
    lines = [f"{ref}: ${data.get('total_cost_usd', 0):.2f}, {data.get('duration_ms', 0) / 1000:.0f}s, "
             f"{len(data.get('permission_denials') or [])} blocked, "
             f"{'not saved' if findings is None else f'{len(findings)} findings'}"]
    for finding in findings or []:
        lines.append(f"    {finding['severity']:8} {finding['check']:14} {finding['path']}:{finding.get('line')}  "
                     f"{finding['title'][:90]}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("refs", nargs="+", help="owner/repo#number")
    parser.add_argument("--cwd", required=True, help="a local checkout of the repo (read only)")
    parser.add_argument("--flags", default="", help="extra review flags, e.g. --full")
    parser.add_argument("--allow", action="append", default=[], help="extra allowed tool, e.g. an MCP read tool")
    parser.add_argument("--concurrency", type=int, default=3)
    args = parser.parse_args()
    with ThreadPoolExecutor(args.concurrency) as pool:
        done = list(pool.map(lambda r: review(r, args.cwd, args.flags, args.allow), args.refs))
    for ref, folder, code, seconds in done:
        print(summary(ref, folder) + ("" if code == 0 else f"  (exit {code})"))


if __name__ == "__main__":
    main()
