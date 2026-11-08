"""The lead's review queue: open PRs waiting on them, riskiest and oldest first."""

import json
import urllib.request
from datetime import datetime, timezone

from . import gh, risk

SEARCH = """
query($q: String!) {
  search(query: $q, type: ISSUE, first: 50) {
    nodes {
      ... on PullRequest {
        number title url isDraft createdAt additions deletions changedFiles reviewDecision
        repository { nameWithOwner }
        author { login }
        files(first: 100) { nodes { path } }
        commits(last: 1) { nodes { commit { committedDate statusCheckRollup { state } } } }
        reviews(last: 30) { nodes { author { login } state submittedAt } }
        timelineItems(last: 30, itemTypes: [REVIEW_REQUESTED_EVENT, READY_FOR_REVIEW_EVENT]) {
          nodes {
            __typename
            ... on ReviewRequestedEvent { createdAt requestedReviewer { ... on User { login } } }
            ... on ReadyForReviewEvent { createdAt }
          }
        }
      }
    }
  }
}
"""


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def blocking(pr, me, requested):
    """Who the PR is waiting on, and why. Returns (who, reason) with who in me/author/none."""
    commit = (pr["commits"]["nodes"] or [{}])[-1].get("commit") or {}
    last_commit = parse_time(commit.get("committedDate"))
    ci_state = ((commit.get("statusCheckRollup") or {}).get("state") or "").upper()
    mine = [r for r in pr["reviews"]["nodes"] if (r.get("author") or {}).get("login") == me
            and r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "COMMENTED")]
    my_last = mine[-1] if mine else None
    my_last_at = parse_time(my_last["submittedAt"]) if my_last else None

    if ci_state in ("FAILURE", "ERROR"):
        return "author", "CI is failing"
    if my_last and my_last["state"] == "CHANGES_REQUESTED" and (not last_commit or last_commit <= my_last_at):
        return "author", "waiting for the changes you requested"
    if my_last and last_commit and last_commit > my_last_at:
        return "me", "new commits since your review"
    if requested and not my_last:
        return "me", "waiting for your first review"
    if requested:
        return "me", "your review was requested again"
    return "none", "nothing waiting on you"


def waiting_since(pr, me):
    times = []
    for item in pr["timelineItems"]["nodes"]:
        if item["__typename"] == "ReviewRequestedEvent":
            if ((item.get("requestedReviewer") or {}).get("login")) == me:
                times.append(parse_time(item["createdAt"]))
        elif item["__typename"] == "ReadyForReviewEvent":
            times.append(parse_time(item["createdAt"]))
    return max(times) if times else parse_time(pr["createdAt"])


def collect(repo=None, include_drafts=False, cfg=None):
    me = gh.viewer()
    scope = f" repo:{repo}" if repo else ""
    requested_q = f"is:pr is:open archived:false review-requested:{me}{scope}"
    reviewed_q = f"is:pr is:open archived:false reviewed-by:{me} -author:{me}{scope}"
    seen, rows = set(), []
    for query, requested in ((requested_q, True), (reviewed_q, False)):
        for pr in gh.graphql(SEARCH, q=query)["search"]["nodes"]:
            if not pr or "number" not in pr:
                continue
            key = (pr["repository"]["nameWithOwner"], pr["number"])
            if key in seen or (pr["isDraft"] and not include_drafts):
                continue
            seen.add(key)
            who, reason = blocking(pr, me, requested)
            if who == "none":
                continue
            files = [f["path"] for f in pr["files"]["nodes"]]
            ci_state = ((((pr["commits"]["nodes"] or [{}])[-1].get("commit") or {})
                         .get("statusCheckRollup") or {}).get("state") or "").upper()
            assessment = risk.assess(files, pr["additions"], pr["deletions"], cfg,
                                     ci_failing=ci_state in ("FAILURE", "ERROR"))
            since = waiting_since(pr, me)
            hours = (datetime.now(timezone.utc) - since).total_seconds() / 3600 if since else 0
            rows.append({
                "repo": key[0], "number": pr["number"], "title": pr["title"], "url": pr["url"],
                "author": (pr.get("author") or {}).get("login"), "waiting_on": who, "reason": reason,
                "waiting_hours": round(hours, 1), "risk": assessment["level"], "risk_score": assessment["score"],
                "risk_reasons": assessment["reasons"], "effort_minutes": assessment["effort_minutes"],
                "lines": assessment["lines"], "files": pr["changedFiles"], "large": assessment["large"],
            })
    return sort_rows(rows)


def sort_rows(rows):
    return sorted(rows, key=lambda r: (r["waiting_on"] != "me", -r["risk_score"], -r["waiting_hours"]))


def format_hours(hours):
    if hours < 1:
        return f"{int(hours * 60)}m"
    if hours < 48:
        return f"{hours:.0f}h"
    return f"{hours / 24:.0f}d"


def digest(rows, stale_hours=24):
    mine = [r for r in rows if r["waiting_on"] == "me"]
    if not mine:
        return "Sukkal: no pull requests are waiting for your review. 🎉"
    high = [r for r in mine if r["risk"] == "high"]
    stale = [r for r in mine if r["waiting_hours"] >= stale_hours]
    total = sum(r["effort_minutes"] for r in mine)
    head = f"Sukkal: {len(mine)} PR{'s' if len(mine) != 1 else ''} waiting for your review (~{total} min)"
    extras = []
    if high:
        extras.append(f"{len(high)} high risk")
    if stale:
        extras.append(f"{len(stale)} waiting over {stale_hours}h")
    lines = [head + (f" — {', '.join(extras)}" if extras else "")]
    for r in mine[:10]:
        lines.append(f"• [{r['risk']}] {r['repo']}#{r['number']} {r['title']} — {r['reason']}, "
                     f"waiting {format_hours(r['waiting_hours'])}, ~{r['effort_minutes']} min — {r['url']}")
    return "\n".join(lines)


def send_webhook(url, text):
    """Post the digest to a Slack (or compatible) incoming webhook."""
    request = urllib.request.Request(url, data=json.dumps({"text": text}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.status
