#!/usr/bin/env python3
"""Measure a repository's code review baseline from its merged pull requests.

Run it before adopting Sukkal and again later to see what changed.
Needs the GitHub CLI (`gh`) logged in with read access to the repository.

Usage:
    baseline.py OWNER/REPO [--limit 100] [--days 90] [--include-bots] [--json FILE]

Metrics (medians and 75th percentiles over the merged PRs found):
    time to first review   ready for review -> first review by a human other than the author
    time in review         ready for review -> merged
    cycle time             first commit -> merged
    PR size                lines added + deleted, and files changed
    merged without review  share of PRs merged with no human review
"""

import argparse
import json
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone

QUERY = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: MERGED, first: 50, after: $after,
                 orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        createdAt
        mergedAt
        additions
        deletions
        changedFiles
        author { login __typename }
        reviews(first: 50) {
          nodes { submittedAt author { login __typename } }
        }
        timelineItems(itemTypes: [READY_FOR_REVIEW_EVENT], first: 1) {
          nodes { ... on ReadyForReviewEvent { createdAt } }
        }
        commits(first: 1) {
          nodes { commit { authoredDate } }
        }
      }
    }
  }
}
"""


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def is_bot(actor):
    if not actor:
        return True  # deleted ("ghost") accounts count as non-human
    return actor.get("__typename") == "Bot" or actor.get("login", "").endswith("[bot]")


def fetch_merged_prs(owner, name, limit, since):
    prs, cursor = [], None
    while len(prs) < limit:
        cmd = ["gh", "api", "graphql", "-f", f"query={QUERY}",
               "-F", f"owner={owner}", "-F", f"name={name}"]
        if cursor:
            cmd += ["-f", f"after={cursor}"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            sys.exit(f"gh api failed: {result.stderr.strip()}")
        page = json.loads(result.stdout)["data"]["repository"]["pullRequests"]
        for pr in page["nodes"]:
            # Ordered by creation, so stop once PRs were opened before the window.
            if parse_time(pr["createdAt"]) < since:
                return prs
            if parse_time(pr["mergedAt"]) >= since:
                prs.append(pr)
            if len(prs) >= limit:
                return prs
        if not page["pageInfo"]["hasNextPage"]:
            return prs
        cursor = page["pageInfo"]["endCursor"]
    return prs


def measure(pr):
    author = (pr["author"] or {}).get("login")
    merged = parse_time(pr["mergedAt"])
    ready_events = pr["timelineItems"]["nodes"]
    ready = parse_time(ready_events[0]["createdAt"]) if ready_events else parse_time(pr["createdAt"])

    human_reviews = sorted(
        parse_time(r["submittedAt"])
        for r in pr["reviews"]["nodes"]
        if r["submittedAt"] and not is_bot(r["author"]) and r["author"]["login"] != author
    )
    commits = pr["commits"]["nodes"]
    first_commit = parse_time(commits[0]["commit"]["authoredDate"]) if commits else parse_time(pr["createdAt"])

    hours = lambda delta: max(delta.total_seconds(), 0) / 3600
    return {
        "number": pr["number"],
        "first_review_hours": hours(human_reviews[0] - ready) if human_reviews else None,
        "review_hours": hours(merged - ready),
        "cycle_hours": hours(merged - first_commit),
        "lines": pr["additions"] + pr["deletions"],
        "files": pr["changedFiles"],
        "reviewed": bool(human_reviews),
    }


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * p
    low, high = int(k), min(int(k) + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (k - low)


def summarize(values):
    values = [v for v in values if v is not None]
    if not values:
        return {"median": None, "p75": None, "count": 0}
    return {"median": statistics.median(values), "p75": percentile(values, 0.75), "count": len(values)}


def format_hours(h):
    if h is None:
        return "—"
    if h < 1:
        return f"{h * 60:.0f}m"
    if h < 48:
        return f"{h:.1f}h"
    return f"{h / 24:.1f}d"


def main():
    parser = argparse.ArgumentParser(description="Measure a repository's code review baseline.")
    parser.add_argument("repo", help="OWNER/REPO")
    parser.add_argument("--limit", type=int, default=100, help="most merged PRs to analyze (default 100)")
    parser.add_argument("--days", type=int, default=90, help="only PRs merged in the last N days (default 90)")
    parser.add_argument("--include-bots", action="store_true", help="include PRs opened by bots")
    parser.add_argument("--json", metavar="FILE", help="also write the full results to FILE")
    args = parser.parse_args()

    if args.repo.count("/") != 1:
        sys.exit("repo must look like OWNER/REPO")
    owner, name = args.repo.split("/")
    since = datetime.now(timezone.utc) - timedelta(days=args.days)

    prs = fetch_merged_prs(owner, name, args.limit, since)
    if not args.include_bots:
        prs = [pr for pr in prs if not is_bot(pr["author"])]
    if not prs:
        sys.exit(f"No merged PRs found in {args.repo} in the last {args.days} days.")

    rows = [measure(pr) for pr in prs]
    summary = {
        "repo": args.repo,
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_days": args.days,
        "prs": len(rows),
        "time_to_first_review_hours": summarize(r["first_review_hours"] for r in rows),
        "time_in_review_hours": summarize(r["review_hours"] for r in rows),
        "cycle_time_hours": summarize(r["cycle_hours"] for r in rows),
        "pr_size_lines": summarize(r["lines"] for r in rows),
        "pr_size_files": summarize(r["files"] for r in rows),
        "merged_without_review_pct": 100 * sum(not r["reviewed"] for r in rows) / len(rows),
    }

    print(f"Review baseline for {args.repo}: {len(rows)} merged PRs, last {args.days} days\n")
    print(f"{'Metric':<24}{'Median':>10}{'P75':>10}")
    for label, key in [("Time to first review", "time_to_first_review_hours"),
                       ("Time in review", "time_in_review_hours"),
                       ("Cycle time", "cycle_time_hours")]:
        s = summary[key]
        print(f"{label:<24}{format_hours(s['median']):>10}{format_hours(s['p75']):>10}")
    for label, key in [("PR size (lines)", "pr_size_lines"), ("PR size (files)", "pr_size_files")]:
        s = summary[key]
        print(f"{label:<24}{s['median']:>10.0f}{s['p75']:>10.0f}")
    print(f"{'Merged without review':<24}{summary['merged_without_review_pct']:>9.0f}%")

    if args.json:
        with open(args.json, "w") as f:
            json.dump({"summary": summary, "prs": rows}, f, indent=2)
        print(f"\nFull results written to {args.json}")


if __name__ == "__main__":
    main()
