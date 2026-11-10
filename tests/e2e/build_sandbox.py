#!/usr/bin/env python3
"""Build the Tiny Shop sandbox: repo, base branches, issues and one PR per scenario.

Usage:
    build_sandbox.py --path ~/Desktop/sukkal-playground --repo 1Zain/sukkal-playground [--only A1,B2]

Writes tests/e2e/results/manifest.json with each scenario's PR number, head SHA and golden lines.
Safe to re-run: branches are force-updated and existing PRs and issues are reused.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from sandbox_app import BASE_FILES  # noqa: E402
from scenarios import ISSUES, SCENARIOS, VARIANTS  # noqa: E402

RESULTS = os.path.join(HERE, "results")


def sh(args, cwd, check=True, input_text=None):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, input=input_text)
    if check and result.returncode != 0:
        raise SystemExit(f"$ {' '.join(args)}\n{result.stderr or result.stdout}")
    return result.stdout.strip()


def write(root, path, content):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full) or root, exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(full, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
        f.write(content)


def read(root, path):
    with open(os.path.join(root, path), encoding="utf-8") as f:
        return f.read()


def apply(root, ops):
    for op in ops:
        kind = op[0]
        if kind == "write":
            write(root, op[1], op[2])
        elif kind == "binary":
            write(root, op[1], op[2])
        elif kind == "append":
            write(root, op[1], read(root, op[1]).rstrip("\n") + "\n" + op[2])
        elif kind == "replace":
            text = read(root, op[1])
            count = text.count(op[2])
            if count != 1:
                raise SystemExit(f"replace in {op[1]}: expected 1 match, found {count}: {op[2][:60]!r}")
            write(root, op[1], text.replace(op[2], op[3]))
        elif kind == "delete":
            sh(["git", "rm", "-q", op[1]], root)
        elif kind == "rename":
            sh(["git", "mv", op[1], op[2]], root)
        else:
            raise SystemExit(f"unknown op {kind}")


def golden_lines(root, golden):
    out = []
    for g in golden:
        g = dict(g)
        g["line"] = None
        if g.get("find") and g.get("file"):
            text = read(root, g["file"])
            index = text.find(g["find"])
            if index < 0:
                raise SystemExit(f"golden snippet not found in {g['file']}: {g['find']!r}")
            if text.find(g["find"], index + 1) >= 0:
                raise SystemExit(f"golden snippet not unique in {g['file']}: {g['find']!r}")
            g["line"] = text[:index].count("\n") + 1
        out.append(g)
    return out


def build_base(root, repo):
    if not os.path.isdir(os.path.join(root, ".git")):
        sh(["git", "init", "-q", "-b", "main"], root)
    for path, content in BASE_FILES.items():
        write(root, path, content)
    sh(["git", "add", "-A"], root)
    if sh(["git", "status", "--porcelain"], root):
        sh(["git", "commit", "-q", "-m", "Tiny Shop base app"], root)
    exists = subprocess.run(["gh", "repo", "view", repo], capture_output=True).returncode == 0
    if not exists:
        sh(["gh", "repo", "create", repo, "--private", "--source", ".", "--remote", "origin",
            "--description", "Sandbox for testing Sukkal. Not a real shop."], root)
    sh(["git", "push", "-q", "-u", "origin", "main"], root)

    sh(["git", "checkout", "-q", "-B", "release/1.0", "main"], root)
    sh(["git", "push", "-q", "-f", "origin", "release/1.0"], root)

    sh(["git", "checkout", "-q", "-B", "bare", "main"], root)
    sh(["git", "rm", "-q", "-r", "CLAUDE.md", ".sukkal"], root)
    sh(["git", "commit", "-q", "-m", "Base without CLAUDE.md or Sukkal settings"], root)
    sh(["git", "push", "-q", "-f", "origin", "bare"], root)

    sh(["git", "checkout", "-q", "-B", "broken-config", "main"], root)
    write(root, ".sukkal/config.yaml", "profile: standard\nchecks:\n\tbugs: on\n")
    sh(["git", "commit", "-q", "-am", "Broken Sukkal config (tabs)"], root)
    sh(["git", "push", "-q", "-f", "origin", "broken-config"], root)
    sh(["git", "checkout", "-q", "main"], root)


def ensure_issues(root, repo, manifest):
    existing = json.loads(sh(["gh", "issue", "list", "-R", repo, "--state", "all", "--limit", "100",
                              "--json", "number,title"], root))
    by_title = {i["title"]: i["number"] for i in existing}
    numbers = {}
    for key, (title, body) in ISSUES.items():
        if title in by_title:
            numbers[key] = by_title[title]
            continue
        url = sh(["gh", "issue", "create", "-R", repo, "--title", title, "--body", body], root)
        numbers[key] = int(url.rstrip("/").rsplit("/", 1)[-1])
        time.sleep(1)
    manifest["issues"] = numbers
    return numbers


def build_scenario(root, repo, s, issues, open_prs):
    base = s.get("base", "main")
    branch = f"e2e/{s['id']}"
    sh(["git", "checkout", "-q", base], root)
    sh(["git", "checkout", "-q", "-B", branch, base], root)
    apply(root, s["ops"])
    sh(["git", "add", "-A"], root)
    sh(["git", "commit", "-q", "-F", "-"], root, input_text=s.get("commit_msg") or s["title"])
    sh(["git", "push", "-q", "-f", "origin", branch], root)
    golden = golden_lines(root, s.get("golden", []))
    body = re.sub(r"\{issue:(\w+)\}", lambda m: str(issues[m.group(1)]), s.get("body", ""))
    number = open_prs.get(branch)
    if number is None:
        url = sh(["gh", "pr", "create", "-R", repo, "--base", base, "--head", branch,
                  "--title", s["title"], "--body", body or "-"], root)
        number = int(url.rstrip("/").rsplit("/", 1)[-1])
        time.sleep(1)
    head = sh(["git", "rev-parse", "HEAD"], root)
    sh(["git", "checkout", "-q", "main"], root)
    entry = {k: v for k, v in s.items() if k not in ("ops", "golden", "body")}
    entry.update(pr=number, branch=branch, base=base, head_sha=head, golden=golden, body=body,
                 review=s.get("review", True))
    return entry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--only", help="comma-separated scenario ids")
    parser.add_argument("--skip-base", action="store_true")
    args = parser.parse_args()
    root = os.path.expanduser(args.path)
    os.makedirs(root, exist_ok=True)
    os.makedirs(RESULTS, exist_ok=True)
    manifest_path = os.path.join(RESULTS, "manifest.json")
    manifest = json.load(open(manifest_path)) if os.path.isfile(manifest_path) else {}
    manifest.update(repo=args.repo, path=root)
    manifest.setdefault("scenarios", {})

    if not args.skip_base:
        build_base(root, args.repo)
        print("base ready")
    issues = ensure_issues(root, args.repo, manifest)
    print("issues:", issues)

    prs = json.loads(sh(["gh", "pr", "list", "-R", args.repo, "--state", "open", "--limit", "200",
                         "--json", "number,headRefName"], root))
    open_prs = {p["headRefName"]: p["number"] for p in prs}
    wanted = set(args.only.split(",")) if args.only else None
    for s in SCENARIOS:
        if wanted and s["id"] not in wanted:
            continue
        entry = build_scenario(root, args.repo, s, issues, open_prs)
        manifest["scenarios"][s["id"]] = entry
        print(f"{s['id']}: PR #{entry['pr']}")
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
    manifest["variants"] = {v["id"]: v for v in VARIANTS}
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print("manifest:", manifest_path)


if __name__ == "__main__":
    main()
