"""Turn the findings a lead picked into a *pending* GitHub review they can edit and submit.

Sukkal never approves, requests changes or submits on its own: the review stays a draft
until the lead submits it on GitHub, unless they explicitly pass --event.
"""

from . import context, diff, gh, state

ICONS = {"critical": "🔴 Critical", "major": "🟠 Major", "minor": "🟡 Minor", "nit": "⚪ Nit"}
EVENTS = {"COMMENT", "REQUEST_CHANGES", "APPROVE"}
SUMMARY_MARKER = "<!-- sukkal:summary -->"
PASS_MARKER = "<!-- sukkal:pass -->"
PASS_TEXT = {
    "en": "✅ **Code review passed.** Sukkal checked this PR ({checks}) and found no problems at commit `{sha}`.\n\n"
          "The merge decision is left to the team lead.",
    "ar": "✅ **اجتاز طلب الدمج المراجعة.** فحص Sukkal هذا الطلب ({checks}) ولم يجد أي مشاكل في الإصدار `{sha}`.\n\n"
          "قرار الدمج متروك لقائد الفريق.",
}
PASS_SUPERSEDED = {
    "en": "⚠️ **The earlier review pass no longer applies.** A later Sukkal review of commit `{sha}` found problems; "
          "see the latest review.",
    "ar": "⚠️ **لم تعد نتيجة النجاح السابقة سارية.** وجدت مراجعة لاحقة من Sukkal للإصدار `{sha}` مشاكل؛ "
          "راجع آخر مراجعة.",
}


class PostError(RuntimeError):
    pass


def parse_selection(text, findings, what="finding"):
    ids = {f["id"] for f in findings}
    text = (text or "").strip().lower()
    if text in ("all", "*"):
        return sorted(ids)
    if text in ("", "none"):
        return []
    chosen = set()
    for part in text.replace(" ", ",").split(","):
        if not part:
            continue
        if "-" in part:
            low, high = part.split("-", 1)
            chosen |= set(range(int(low), int(high) + 1))
        else:
            chosen.add(int(part))
    missing = sorted(chosen - ids)
    if missing:
        where = "in the last review" if what == "finding" else "in the list"
        raise PostError(f"no {what} numbered {', '.join(map(str, missing))} {where}")
    return sorted(chosen)


def comment_body(finding):
    """The comment text. A finding may carry its own `comment` (e.g. already translated)."""
    marker = f"\n\n<!-- sukkal:fp={finding['fp']} -->"
    if finding.get("comment"):
        return finding["comment"].rstrip() + marker
    title = finding["title"]
    if finding["severity"] == "nit" and not title.lower().startswith("nit"):
        title = "Nit: " + title
    parts = [f"**{ICONS.get(finding['severity'], finding['severity'])} · {finding['check']}** — {title}"]
    if finding.get("evidence"):
        parts.append(finding["evidence"].strip())
    if finding.get("fix"):
        parts.append("**Fix:** " + finding["fix"].strip())
    if finding.get("suggestion") is not None and finding.get("suggestion") != "":
        parts.append("```suggestion\n" + finding["suggestion"].rstrip("\n") + "\n```")
    return "\n\n".join(parts) + marker


def place(finding, commentable):
    """Return GitHub comment position fields, or None if the lines aren't in the diff."""
    lines = commentable.get(finding["path"])
    line = finding.get("line")
    if not lines or not isinstance(line, int) or line not in lines:
        return None
    end = finding.get("end_line")
    if isinstance(end, int) and end > line:
        if end not in lines or lines[end] != lines[line]:
            return {"line": line, "side": "RIGHT"}  # range crosses hunks: anchor on the first line
        return {"start_line": line, "start_side": "RIGHT", "line": end, "side": "RIGHT"}
    return {"line": line, "side": "RIGHT"}


def build_payload(findings, patch, head_sha, intro=None):
    parsed = diff.parse(patch)
    commentable = {path: diff.commentable_lines(info) for path, info in parsed.items()}
    comments, outside = [], []
    for finding in findings:
        position = place(finding, commentable)
        if position is None:
            outside.append(finding)
            continue
        spans = isinstance(finding.get("end_line"), int) and finding["end_line"] > finding["line"]
        if spans and position.get("start_line") is None:
            # A multi-line suggestion anchored on one line would replace the wrong code.
            finding = dict(finding, suggestion=None)
        comments.append(dict(position, path=finding["path"], body=comment_body(finding)))
    lines = [intro.strip()] if intro else []
    if outside:
        lines.append("Findings on lines outside this diff:")
        for finding in outside:
            where = f"`{finding['path']}:{finding['line']}`" if finding.get("line") else f"`{finding['path']}`"
            lines.append(f"- {where} — " + comment_body(finding).replace("\n\n", "\n  ").replace("\n", "\n  "))
    payload = {"commit_id": head_sha, "comments": comments}
    if lines:
        payload["body"] = "\n\n".join(lines)
    return payload, outside


def pending_review(repo, number):
    me = gh.viewer()
    for review in gh.api(f"repos/{repo}/pulls/{number}/reviews?per_page=100", paginate=True) or []:
        if review.get("state") == "PENDING" and (review.get("user") or {}).get("login") == me:
            return review
    return None


def post(repo, number, selection, replace_pending=False, event=None, intro=None, dry_run=False):
    run = state.latest_run(repo, number)
    if not run:
        raise PostError(f"no saved review for {repo}#{number}; run /sukkal:review {number} first")
    ids = parse_selection(selection, run["findings"])
    if not ids:
        raise PostError("nothing selected")
    picked = [f for f in run["findings"] if f["id"] in ids]
    info = gh.run_json(["pr", "view", str(number), "-R", repo, "--json", "headRefOid,author"])
    head, author = info["headRefOid"], (info.get("author") or {}).get("login")
    if author and run.get("role") != "reviewer" and gh.viewer().lower() == author.lower():
        raise PostError("you wrote this PR, so Sukkal won't post 'Code review passed' on it: that comment "
                        "means someone reviewed it. To review your own PR as a reviewer, run "
                        "/sukkal:review with --reviewer")
    if run.get("head_sha") and head != run["head_sha"]:
        raise PostError(f"the PR has new commits since this review ({run['head_sha'][:7]} → {head[:7]}); "
                        "review it again first")
    patch = context.pr_patch(repo, number, [])
    payload, outside = build_payload(picked, patch, head, intro)
    if event:
        event = event.upper()
        if event not in EVENTS:
            raise PostError(f"--event must be one of {', '.join(sorted(EVENTS))}")
        payload["event"] = event
    if dry_run:
        return {"dry_run": True, "payload": payload, "outside_diff": [f["id"] for f in outside]}

    existing = pending_review(repo, number)
    if existing:
        if not replace_pending:
            raise PostError("you already have a pending review on this PR. Submit or discard it on GitHub, "
                            "or run again with --replace-pending to discard it and create a new one")
        gh.api(f"repos/{repo}/pulls/{number}/reviews/{existing['id']}", method="DELETE")
    review = gh.api(f"repos/{repo}/pulls/{number}/reviews", method="POST", body=payload)
    lang = run.get("language") or "en"
    update_marked(repo, number, PASS_MARKER,
                  PASS_SUPERSEDED.get(lang, PASS_SUPERSEDED["en"]).format(sha=head[:7]), create=False)
    state.mark_posted(repo, number, ids, {"id": review.get("id"), "url": review.get("html_url"),
                                         "state": review.get("state")})
    state.record(repo, number, picked, "posted")
    not_picked = [f for f in run["findings"] if f["id"] not in ids]
    if not_picked:
        state.record(repo, number, not_picked, "skipped")
    return {"review_url": review.get("html_url"), "state": review.get("state"), "inline": len(payload["comments"]),
            "in_body": [f["id"] for f in outside], "posted_ids": ids}


def is_mine(comment, me):
    """Sukkal's own comment: written by this account, or by a bot when the token can't tell who it is
    (a GitHub Actions token can't read /user)."""
    user = comment.get("user") or {}
    return user.get("login") == me if me else user.get("type") == "Bot"


def update_marked(repo, number, marker, text, create=True):
    """Create or update the one PR comment carrying `marker`. With create=False, only update."""
    body = text.rstrip() + "\n\n" + marker
    try:
        me = gh.viewer()
    except gh.GhError:
        me = None
    for comment in gh.api(f"repos/{repo}/issues/{number}/comments?per_page=100", paginate=True) or []:
        if is_mine(comment, me) and marker in (comment.get("body") or ""):
            updated = gh.api(f"repos/{repo}/issues/comments/{comment['id']}", method="PATCH", body={"body": body})
            return {"comment_url": updated.get("html_url"), "updated": True}
    if not create:
        return None
    created = gh.api(f"repos/{repo}/issues/{number}/comments", method="POST", body={"body": body})
    return {"comment_url": created.get("html_url"), "updated": False}


def upsert_summary(repo, number, text):
    """Create or update one Sukkal summary comment on the PR (used by automatic mode)."""
    return update_marked(repo, number, SUMMARY_MARKER, text)


def blocking_findings(findings):
    """Findings that stop a pass: anything above Nit that this PR introduced."""
    return [f for f in findings if f["severity"] != "nit" and not f.get("pre_existing")]


def pass_text(lang, checks, sha):
    template = PASS_TEXT.get(lang, PASS_TEXT["en"])
    return template.format(checks=", ".join(checks) if checks else "all enabled checks", sha=sha[:7])


def still_blocking(repo, number, runs):
    """Findings above Nit that are still open on the PR, from this review or an earlier one, leaving
    out those the lead marked as wrong or dismissed."""
    dismissed = set(state.dismissed_fingerprints(repo, number))
    return blocking_findings([entry["finding"] for entry in state.open_findings(runs)
                              if entry["finding"]["fp"] not in dismissed])


def post_pass(repo, number, lang=None):
    """Write the 'code review passed' comment. Never approves or merges: that stays with the lead."""
    runs = state.load_pr(repo, number)["runs"]
    if not runs:
        raise PostError(f"no saved review for {repo}#{number}; run /sukkal:review {number} first")
    run = runs[-1]
    blocking = still_blocking(repo, number, runs)
    if blocking:
        raise PostError(f"{len(blocking)} finding(s) above Nit are still open on this PR (from this review "
                        "or an earlier one); it didn't pass")
    info = gh.run_json(["pr", "view", str(number), "-R", repo, "--json", "headRefOid,author"])
    head, author = info["headRefOid"], (info.get("author") or {}).get("login")
    if author and run.get("role") != "reviewer" and gh.viewer().lower() == author.lower():
        raise PostError("you wrote this PR, so Sukkal won't post 'Code review passed' on it: that comment "
                        "means someone reviewed it. To review your own PR as a reviewer, run "
                        "/sukkal:review with --reviewer")
    if run.get("head_sha") and head != run["head_sha"]:
        raise PostError(f"the PR has new commits since this review ({run['head_sha'][:7]} → {head[:7]}); "
                        "review it again first")
    lang = lang or run.get("language") or "en"
    result = update_marked(repo, number, PASS_MARKER, pass_text(lang, run.get("checks") or [], head))
    return dict(result, passed=True, nits=len(run["findings"]))
