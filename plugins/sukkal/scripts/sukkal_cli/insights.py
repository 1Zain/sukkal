"""Team-level insights from Sukkal's saved reviews. Never per person, by design."""

import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import gh, state

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def area(path, depth=2):
    parts = path.split("/")
    return "/".join(parts[:depth]) if len(parts) > depth else (parts[0] if len(parts) > 1 else "(root)")


def collect(repo, cfg, days=90):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    runs = []
    for data in state.all_prs(repo):
        for run in data["runs"]:
            at = datetime.fromisoformat(run["at"])
            if at >= since:
                runs.append(dict(run, pr=data["pr"]))
    findings = [f for run in runs for f in run["findings"]]
    posted_ids = {(run["pr"], i) for run in runs for i in run.get("posted", [])}
    posted = [f for run in runs for f in run["findings"] if (run["pr"], f["id"]) in posted_ids]
    return {
        "days": days,
        "reviews": len(runs),
        "prs": len({run["pr"] for run in runs}),
        "findings": len(findings),
        "posted": len(posted),
        "by_check": Counter(f["check"] for f in findings),
        "posted_by_check": Counter(f["check"] for f in posted),
        "by_severity": Counter(f["severity"] for f in findings),
        "by_area": Counter(area(f["path"]) for f in findings),
        "feedback": state.feedback_stats(repo, cfg),
        "by_rule": Counter(f["rule"] for f in findings if f.get("rule")),
        "rules": state.rule_stats(repo),
    }


def baseline_numbers(repo, days):
    sys.path.insert(0, SCRIPTS)
    import baseline  # scripts/baseline.py

    owner, name = repo.split("/")
    since = datetime.now(timezone.utc) - timedelta(days=days)
    prs = [p for p in baseline.fetch_merged_prs(owner, name, 200, since) if not baseline.is_bot(p["author"])]
    rows = [baseline.measure(p) for p in prs]
    if not rows:
        return None
    return {
        "prs": len(rows),
        "first_review": baseline.summarize(r["first_review_hours"] for r in rows),
        "in_review": baseline.summarize(r["review_hours"] for r in rows),
        "cycle": baseline.summarize(r["cycle_hours"] for r in rows),
        "size": baseline.summarize(r["lines"] for r in rows),
        "format": baseline.format_hours,
    }


def render(repo, data, base=None):
    out = [f"# Sukkal insights — {repo}", f"Last {data['days']} days · {data['reviews']} reviews of "
           f"{data['prs']} PRs · {data['findings']} findings · {data['posted']} posted", ""]
    if base:
        fmt = base["format"]
        out += ["## Review flow (merged PRs)", "", "| Metric | Median | P75 |", "|---|---|---|"]
        for label, key in (("Time to first review", "first_review"), ("Time in review", "in_review"),
                           ("Cycle time", "cycle")):
            out.append(f"| {label} | {fmt(base[key]['median'])} | {fmt(base[key]['p75'])} |")
        out += [f"| PR size (lines) | {base['size']['median']:.0f} | {base['size']['p75']:.0f} |", ""]
    if data["findings"]:
        out += ["## What reviews find", "", "| Check | Findings | Posted | Useful rate | Muted |", "|---|---|---|---|---|"]
        for check, count in data["by_check"].most_common():
            fb = data["feedback"].get(check, {})
            rate = fb.get("useful_rate")
            out.append(f"| {check} | {count} | {data['posted_by_check'].get(check, 0)} | "
                       f"{'—' if rate is None else f'{rate:.0%}'} | {'yes' if fb.get('muted') else ''} |")
        out += ["", "## Where findings cluster", ""]
        for name, count in data["by_area"].most_common(8):
            out.append(f"- `{name}` — {count}")
        if data.get("by_rule"):
            out += ["", "## Team rules", "",
                    "Which written rules (CLAUDE.md, AGENTS.md, REVIEW.md) lead to findings the team keeps, "
                    "and which get rejected. A rule that's mostly rejected may need rewording.", "",
                    "| Rule | Findings | Kept | Rejected |", "|---|---|---|---|"]
            for rule, count in data["by_rule"].most_common(15):
                row = data["rules"].get(rule, {})
                out.append(f"| `{rule}` | {count} | {row.get('accepted', 0)} | {row.get('rejected', 0)} |")
        sev = data["by_severity"]
        out += ["", "## Severity mix", "",
                " · ".join(f"{s}: {sev.get(s, 0)}" for s in ("critical", "major", "minor", "nit")), ""]
    else:
        out += ["No saved reviews in this period yet. Run `/sukkal:review <PR>` to start collecting data.", ""]
    out.append("_Team-level only: Sukkal doesn't record who wrote or reviewed each PR._")
    return "\n".join(out)


def review_comments(repo, author, days=180, limit=300):
    """The author's own past review comments, for mining team rules. Sukkal's comments are left out."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, page = [], 1
    while len(out) < limit and page <= 30:
        batch = gh.api(f"repos/{repo}/pulls/comments?sort=created&direction=desc&since={since}"
                       f"&per_page=100&page={page}") or []
        if not batch:
            break
        for c in batch:
            body = (c.get("body") or "").strip()
            if (c.get("user") or {}).get("login") != author or "sukkal:fp=" in body or len(body) < 20:
                continue
            pr = c.get("pull_request_url", "").rsplit("/", 1)[-1]
            out.append({"pr": int(pr) if pr.isdigit() else None, "path": c.get("path"),
                        "body": body, "created_at": c.get("created_at"), "url": c.get("html_url")})
        page += 1
    return out[:limit]
