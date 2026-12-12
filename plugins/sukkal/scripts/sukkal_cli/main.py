"""`sukkal` command line. The skills call it; people can run it too.

Read-only commands: context, diff, file, show, queue, insights, comments, checks, config, doctor, scan,
fix-list.
Commands that write to GitHub: post (pending review or summary comment), pass, setup-pr (a branch and a PR
with the approved setup files), rule-pr (a PR adding one line to REVIEW.md), reply ("Fixed in" on review threads), fix-pr (a branch and a PR into the
author's branch). Local writes: save, feedback, init, suggest, fix-stage.
"""

import argparse
import json
import os
import re
import sys

from . import (__version__, checks, config, context, diff, fix, gh, insights, paths, post, queue, scan, setup,
               state, yamlish)


def out(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def resolve_pr(ref, repo_flag):
    repo, number = config.parse_pr_ref(ref)
    return repo or repo_flag or gh.current_repo(), number


def local_or_remote_config(repo):
    """Settings for commands that don't build a full review context."""
    personal = config.load_yaml_file(paths.personal_config_file())
    repo_cfg = {}
    if os.path.isfile(".sukkal/config.yaml"):
        repo_cfg = config.load_yaml_file(".sukkal/config.yaml")
    elif repo and not repo.startswith("local/"):
        try:
            text = gh.api_raw(f"repos/{repo}/contents/.sukkal/config.yaml")
            repo_cfg = yamlish.loads(text) if text else {}
        except gh.GhError:
            pass
    return config.resolve(repo=repo_cfg, personal=personal)


# ------------------------------------------------------------------ commands

def cmd_context(args):
    flags = config.parse_flags(args.rest)
    ctx, _root = context.build(flags)
    out(context.summary(ctx))


def cmd_diff(args):
    repo, number = resolve_pr(args.pr, args.repo)
    if args.since:
        head = gh.run_json(["pr", "view", str(number), "-R", repo, "--json", "headRefOid"])["headRefOid"]
        patch = context.compare_patch(repo, args.since, head)
    else:
        patch = gh.run(["pr", "diff", str(number), "-R", repo])
    wanted = set(config.split_list(args.paths)) if args.paths else None
    skip = [] if args.all else (local_or_remote_config(repo).get("skip_paths") or [])
    sys.stdout.write(diff.filter_patch(
        patch, lambda p: (wanted is None or p in wanted) and not paths.matches_any(p, skip)))


def cmd_file(args):
    repo, number = resolve_pr(args.pr, args.repo)
    ref = args.ref
    if ref in ("head", "base"):
        info = gh.run_json(["pr", "view", str(number), "-R", repo, "--json", "headRefOid,baseRefOid"])
        ref = info["headRefOid"] if ref == "head" else info["baseRefOid"]
    text = gh.api_raw(f"repos/{repo}/contents/{args.path}", ref=ref)
    if text is None:
        sys.exit(f"sukkal: {args.path} doesn't exist at {ref[:12]}")
    lines = text.splitlines()
    start, end = 1, len(lines)
    if args.lines:
        low, _, high = args.lines.partition("-")
        start, end = max(1, int(low)), min(len(lines), int(high or low))
    width = len(str(end))
    for number_ in range(start, end + 1):
        print(f"{number_:>{width}}  {lines[number_ - 1]}")


def self_check(data, findings_file):
    """True when the findings come from an author's own check (role in the findings, or in the bundle's
    context.json next to the findings file). Those are never saved."""
    role = data.get("role")
    if role is None and findings_file:
        bundle_context = os.path.join(os.path.dirname(os.path.abspath(findings_file)), "context.json")
        if os.path.isfile(bundle_context):
            with open(bundle_context, encoding="utf-8") as f:
                role = json.load(f).get("role")
    return role == "author"


def cmd_save(args):
    repo, number = (args.repo or gh.current_repo(), args.pr) if args.pr.startswith("local-") \
        else resolve_pr(args.pr, args.repo)
    raw = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    data = json.loads(raw)
    if self_check(data, args.file):
        sys.exit("sukkal: this was a check of your own work, so nothing is saved. To review your own PR as "
                 "a reviewer, run the review with --reviewer.")
    run = state.save_run(repo, number, data)
    propose = sorted(c for c, row in state.dismissal_reasons(repo).items() if row["propose"])
    out({"saved": len(run["findings"]), "dropped": len(run["dropped"]), "repo": repo, "pr": number,
         "lines_corrected": run["lines_corrected"],
         **({"propose_rule_for": propose} if propose else {}),
         "findings": [dict({"id": f["id"], "fp": f["fp"], "severity": f["severity"], "title": f["title"],
                            "where": f"{f['path']}:{f.get('line')}"},
                           **({"line_reported": f["line_reported"]} if "line_reported" in f else {}))
                      for f in run["findings"]]})


def cmd_show(args):
    repo, number = resolve_pr(args.pr, args.repo)
    run = state.latest_run(repo, number)
    out(run or {"message": f"no saved review for {repo}#{number}"})


def cmd_post(args):
    repo, number = resolve_pr(args.pr, args.repo)
    if args.summary:
        with open(args.summary, encoding="utf-8") as f:
            out(post.upsert_summary(repo, number, f.read()))
        return
    selection = " ".join(args.selection)  # "1,3", "1 3" and "1-4" all work
    if not selection:
        sys.exit("sukkal: which findings? e.g. `sukkal post 123 1,3` or `sukkal post 123 all`")
    out(post.post(repo, number, selection, replace_pending=args.replace_pending,
                  event=args.event, intro=args.intro, dry_run=args.dry_run))


def cmd_pass(args):
    repo, number = resolve_pr(args.pr, args.repo)
    out(post.post_pass(repo, number, lang=args.lang))


def cmd_queue(args):
    cfg = config.resolve(personal=config.load_yaml_file(paths.personal_config_file()))
    rows = queue.collect(repo=args.repo, include_drafts=args.drafts, cfg=cfg)
    if args.json:
        out(rows)
        return
    stale = int((cfg.get("queue") or {}).get("stale_hours", 24))
    if args.digest or args.webhook or args.slack:
        text = queue.digest(rows, stale_hours=stale)
        print(text)
        url = args.webhook or (os.environ.get((cfg.get("digest") or {}).get("webhook_env", "SUKKAL_SLACK_WEBHOOK"))
                               if args.slack else None)
        if (args.webhook or args.slack) and not url:
            sys.exit("sukkal: no webhook URL; pass --webhook URL or set SUKKAL_SLACK_WEBHOOK")
        if url:
            status = queue.send_webhook(url, text)
            print(f"\nSent to webhook (HTTP {status}).")
        return
    if not rows:
        print("No pull requests are waiting on you.")
        return
    print(f"{'#':<4}{'PR':<28}{'Risk':<8}{'Waiting':<9}{'Effort':<8}Why")
    for index, r in enumerate(rows, 1):
        who = "" if r["waiting_on"] == "me" else " (on author)"
        print(f"{index:<4}{(r['repo'].split('/')[-1] + '#' + str(r['number']))[:27]:<28}{r['risk']:<8}"
              f"{queue.format_hours(r['waiting_hours']):<9}{str(r['effort_minutes']) + 'm':<8}{r['reason']}{who}")
        print(f"    {r['title'][:90]}")


def cmd_feedback(args):
    items = args.items
    repo = args.repo or gh.current_repo()
    cfg = local_or_remote_config(repo)
    if items and items[0] == "stats":
        out({"repo": repo, "checks": state.feedback_stats(repo, cfg), "muted": state.muted_checks(repo, cfg)})
        return
    if items and items[0] == "reset":
        if len(items) != 2:
            sys.exit("sukkal: usage: sukkal feedback reset <check>")
        out({"reset": items[1], "events_removed": state.reset_check(repo, items[1])})
        return
    if items and items[0] == "reasons":
        out({"repo": repo, "propose_after": state.PROPOSE_AFTER, "checks": state.dismissal_reasons(repo)})
        return
    if items and items[0] == "proposed":
        if len(items) != 3 or items[2] not in ("yes", "no"):
            sys.exit("sukkal: usage: sukkal feedback proposed <check> yes|no")
        state.record_proposal(repo, items[1], items[2], line=args.note)
        out({"recorded": {"check": items[1], "answer": items[2]}})
        return
    if len(items) < 2:
        sys.exit("sukkal: usage: sukkal feedback <PR> 1:up 2:down 3:fixed  (or: stats, reset <check>)")
    pr_repo, number = resolve_pr(items[0], repo)
    run = state.latest_run(pr_repo, number)
    if not run:
        sys.exit(f"sukkal: no saved review for {pr_repo}#{number}")
    by_id = {f["id"]: f for f in run["findings"]}
    ratings = [i for i in items[1:] if re.fullmatch(r"\d+(:[a-z]+)?", i)]
    note = args.note or " ".join(i for i in items[1:] if i not in ratings).strip() or None
    if not ratings:
        sys.exit("sukkal: which findings? e.g. `sukkal feedback 12 2:down \"we allow this in scripts\"`")
    recorded = []
    for item in ratings:
        ident, _, signal = item.partition(":")
        if int(ident) not in by_id:
            sys.exit(f"sukkal: no finding {ident} in the last review")
        state.record(pr_repo, number, [by_id[int(ident)]], signal or "up", note=note)
        recorded.append({"id": int(ident), "signal": signal or "up"})
    reasons = state.dismissal_reasons(pr_repo)
    out({"recorded": recorded, "note": note, "muted_now": state.muted_checks(pr_repo, cfg),
         "propose_rule_for": sorted(c for c, row in reasons.items() if row["propose"])})


def cmd_insights(args):
    repo = args.repo or gh.current_repo()
    cfg = local_or_remote_config(repo)
    data = insights.collect(repo, cfg, days=args.days)
    base = insights.baseline_numbers(repo, args.days) if args.baseline else None
    print(insights.render(repo, data, base))


def cmd_comments(args):
    repo = args.repo or gh.current_repo()
    author = gh.viewer() if args.author in (None, "@me") else args.author
    out(insights.review_comments(repo, author, days=args.days, limit=args.limit))


def cmd_checks(args):
    repo = args.repo
    cfg = local_or_remote_config(repo)
    available = checks.builtin()
    local_dir = os.path.join(".sukkal", "checks")
    available.update(checks.load_dir(local_dir, "repo"))
    switches = cfg.get("checks") or {}
    muted = state.muted_checks(repo, cfg) if repo else []
    for name in sorted(available, key=checks.order_key):
        c = available[name]
        on = config.enabled(switches[name]) if name in switches else c["default"]
        scope = ", ".join(c["applies_to"]) if c["applies_to"] else "all files"
        flag = "muted" if name in muted else ("on" if on else "off")
        print(f"{name:<16}{flag:<7}{c['source']:<10}{c['description']}  [{scope}]")


def cmd_config(args):
    flags = config.parse_flags(args.rest)
    repo = flags.get("repo") or (args.repo if hasattr(args, "repo") else None)
    personal = config.load_yaml_file(paths.personal_config_file())
    repo_cfg = config.load_yaml_file(".sukkal/config.yaml") if os.path.isfile(".sukkal/config.yaml") else {}
    out(config.resolve(repo=repo_cfg, personal=personal, flags=flags))


def cmd_init(args):
    out(setup.init(force=args.force))


def cmd_doctor(_args):
    problems = 0
    for status, message in setup.doctor():
        problems += status != "ok"
        print(("✔ " if status == "ok" else "✘ ") + message)
    sys.exit(1 if problems else 0)


def cmd_rule_pr(args):
    try:
        reasons = [r["note"] for r in state.dismissal_reasons(gh.current_repo()).get(args.check or "", {})
                   .get("reasons", [])]
        result = setup.rule_pr(args.line, section=args.section, reasons=reasons, dry_run=args.dry_run)
    except (setup.SetupError, RuntimeError) as err:
        sys.exit(f"sukkal: {err}")
    if args.check and not args.dry_run and result.get("pr_url"):
        state.record_proposal(gh.current_repo(), args.check, "yes", line=args.line)
    out(result)


def cmd_scan(args):
    try:
        out(scan.scan(offline=args.offline, stage=args.stage))
    except scan.ScanError as err:
        sys.exit(f"sukkal: {err}")


def cmd_setup_pr(args):
    try:
        out(setup.setup_pr(stage=args.stage, base=args.base, branch=args.branch, note=args.note,
                           dry_run=args.dry_run))
    except (setup.SetupError, RuntimeError) as err:
        sys.exit(f"sukkal: {err}")


def cmd_fix_list(args):
    repo, number = resolve_pr(args.pr or fix.current_pr(), args.repo)
    out(fix.fix_list(repo, number))


def cmd_reply(args):
    repo, number = resolve_pr(args.pr, args.repo)
    lang = args.lang or ((local_or_remote_config(repo).get("language") or {}).get("comments") or "en")
    out(fix.reply(repo, number, " ".join(args.selection), args.commit, lang=lang, dry_run=args.dry_run))


def cmd_suggest(args):
    repo, number = resolve_pr(args.pr, args.repo)
    start = end = None
    if args.lines:
        low, _, high = args.lines.partition("-")
        start, end = int(low), int(high or low)
    text = None
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    out(fix.suggest(repo, number, args.id, text, line=start, end_line=end, clear=args.clear))


def cmd_fix_stage(args):
    repo, number = resolve_pr(args.pr, args.repo)
    out(fix.fix_stage(repo, number, args.paths))


def cmd_fix_pr(args):
    repo, number = resolve_pr(args.pr, args.repo)
    result = fix.fix_pr(repo, number, findings=args.findings, branch=args.branch, title=args.title,
                        note=args.note, dry_run=args.dry_run)
    if result.get("dry_run"):
        if result.get("warning"):
            sys.stdout.write(f"Warning: {result['warning']}\n\n")
        sys.stdout.write(f"Into {result['into']}: " + ", ".join(f["path"] for f in result["files"]) + "\n\n")
        sys.stdout.write(result["diff"])
        return
    out(result)


def build_parser():
    parser = argparse.ArgumentParser(prog="sukkal", description="Sukkal — the team lead's trusted advisor.")
    parser.add_argument("--version", action="version", version=f"sukkal {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("context", help="gather a review bundle for a PR (read-only)")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_context)

    p = sub.add_parser("diff", help="print a PR's diff without skipped files (read-only)")
    p.add_argument("pr")
    p.add_argument("--repo")
    p.add_argument("--paths", help="comma-separated files to keep")
    p.add_argument("--since", help="only changes after this commit")
    p.add_argument("--all", action="store_true", help="don't drop skip_paths files")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("file", help="print a file at the PR's head or base, with line numbers (read-only)")
    p.add_argument("pr")
    p.add_argument("path")
    p.add_argument("--repo")
    p.add_argument("--ref", default="head", help="head, base or a commit SHA")
    p.add_argument("--lines", help="e.g. 40-80")
    p.set_defaults(func=cmd_file)

    p = sub.add_parser("save", help="save review findings (JSON on stdin or --file)")
    p.add_argument("pr")
    p.add_argument("--repo")
    p.add_argument("--file")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("show", help="show the last saved review for a PR")
    p.add_argument("pr")
    p.add_argument("--repo")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("post", help="post picked findings as a PENDING review (writes to GitHub)")
    p.add_argument("pr")
    p.add_argument("selection", nargs="*", help="e.g. 1,3 or 1-4 or all")
    p.add_argument("--repo")
    p.add_argument("--replace-pending", action="store_true", help="discard your existing pending review first")
    p.add_argument("--event", help="submit right away as COMMENT, REQUEST_CHANGES or APPROVE")
    p.add_argument("--intro", help="text for the top of the review")
    p.add_argument("--summary", help="post this file as one summary comment instead (automatic mode)")
    p.add_argument("--dry-run", action="store_true", help="print what would be sent")
    p.set_defaults(func=cmd_post)

    p = sub.add_parser("pass", help="comment that the review passed (writes to GitHub; never approves or merges)")
    p.add_argument("pr")
    p.add_argument("--repo")
    p.add_argument("--lang", help="comment language, e.g. en or ar (default: the review's comments language)")
    p.set_defaults(func=cmd_pass)

    p = sub.add_parser("queue", help="PRs waiting on you, riskiest first (read-only)")
    p.add_argument("--repo")
    p.add_argument("--drafts", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--digest", action="store_true", help="short text summary")
    p.add_argument("--webhook", help="send the digest to this Slack-compatible webhook URL")
    p.add_argument("--slack", action="store_true", help="send the digest to $SUKKAL_SLACK_WEBHOOK")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("feedback", help="rate findings: <PR> 1:up 2:down \"why\" | stats | reasons | "
                                        "proposed <check> yes|no | reset <check>")
    p.add_argument("items", nargs="*")
    p.add_argument("--repo")
    p.add_argument("--note")
    p.set_defaults(func=cmd_feedback)

    p = sub.add_parser("insights", help="team-level review insights")
    p.add_argument("--repo")
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--baseline", action="store_true", help="also measure review times from GitHub")
    p.set_defaults(func=cmd_insights)

    p = sub.add_parser("comments", help="your past review comments, for mining team rules (read-only)")
    p.add_argument("--repo")
    p.add_argument("--author", help="GitHub login (default: you)")
    p.add_argument("--days", type=int, default=180)
    p.add_argument("--limit", type=int, default=300)
    p.set_defaults(func=cmd_comments)

    p = sub.add_parser("checks", help="list checks and whether each is on")
    p.add_argument("--repo")
    p.set_defaults(func=cmd_checks)

    p = sub.add_parser("config", help="show the resolved settings")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("scan", help="what this repo is made of: stack, commands, CI, rule files (read-only)")
    p.add_argument("--offline", action="store_true", help="don't ask GitHub (no repo name or PR titles)")
    p.add_argument("--stage", action="store_true",
                   help="also prepare an empty folder in SUKKAL_HOME for the setup files")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("setup-pr", help="open a PR with the staged setup files (writes to GitHub)")
    p.add_argument("--stage", help="folder with the files (default: the one `scan --stage` made)")
    p.add_argument("--base", help="branch to merge into (default: the repo's default branch)")
    p.add_argument("--branch", default=setup.SETUP_BRANCH)
    p.add_argument("--note", help="one more line for the PR description")
    p.add_argument("--dry-run", action="store_true", help="build the commit but don't push or open the PR")
    p.set_defaults(func=cmd_setup_pr)

    p = sub.add_parser("fix-list", help="open review comments on your PR, numbered, to fix (read-only)")
    p.add_argument("pr", nargs="?", help="default: the PR of the branch checked out here")
    p.add_argument("--repo")
    p.set_defaults(func=cmd_fix_list)

    p = sub.add_parser("reply", help="reply 'Fixed in <commit>' on review threads (writes to GitHub)")
    p.add_argument("pr")
    p.add_argument("selection", nargs="+", help="numbers from fix-list, e.g. 1,3 or all")
    p.add_argument("--commit", required=True, help="the pushed commit with the fix")
    p.add_argument("--repo")
    p.add_argument("--lang", help="reply language, e.g. en or ar (default: language.comments)")
    p.add_argument("--dry-run", action="store_true", help="show what would be sent")
    p.set_defaults(func=cmd_reply)

    p = sub.add_parser("suggest", help="add a committable suggestion to a saved finding")
    p.add_argument("pr")
    p.add_argument("id", type=int, help="the finding's number")
    p.add_argument("--file", help="file with the replacement code")
    p.add_argument("--clear", action="store_true", help="remove the finding's suggestion")
    p.add_argument("--lines", help="lines it replaces, e.g. 40-42 (default: the finding's)")
    p.add_argument("--repo")
    p.set_defaults(func=cmd_suggest)

    p = sub.add_parser("fix-stage", help="copy files at the PR's head into SUKKAL_HOME to write a fix in")
    p.add_argument("pr")
    p.add_argument("paths", nargs="+")
    p.add_argument("--repo")
    p.set_defaults(func=cmd_fix_stage)

    p = sub.add_parser("fix-pr", help="open a PR with the staged fix into the author's branch (writes to GitHub)")
    p.add_argument("pr")
    p.add_argument("--repo")
    p.add_argument("--findings", help="the findings it fixes, e.g. 2,3 (listed in the PR)")
    p.add_argument("--branch", help=f"branch name (default: {fix.FIX_BRANCH.format(pr='<pr>')})")
    p.add_argument("--title")
    p.add_argument("--note", help="one more line for the PR description")
    p.add_argument("--dry-run", action="store_true", help="show the diff; push nothing")
    p.set_defaults(func=cmd_fix_pr)

    p = sub.add_parser("rule-pr", help="open a PR that adds one line to REVIEW.md (writes to GitHub)")
    p.add_argument("--line", required=True, help="the rule, e.g. \"Missing docstrings on private helpers\"")
    p.add_argument("--section", default="Do not report", help="REVIEW.md section (default: Do not report)")
    p.add_argument("--check", help="the check whose dismissals led to it (listed in the PR, not asked again)")
    p.add_argument("--dry-run", action="store_true", help="show the new REVIEW.md; push nothing")
    p.set_defaults(func=cmd_rule_pr)

    p = sub.add_parser("init", help="add Sukkal's templates to this repo")
    p.add_argument("--force", action="store_true", help="overwrite existing files")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("doctor", help="check that Sukkal can run here")
    p.set_defaults(func=cmd_doctor)
    return parser


KNOWN_ERRORS = (gh.GhError, config.FlagError, context.ContextError, post.PostError, fix.FixError,
                yamlish.YamlError, ValueError, RuntimeError, OSError)


PASSTHROUGH = {"context": cmd_context, "config": cmd_config}


def feedback_args(tokens):
    """`feedback` mixes positional items and options in any order, which argparse can't do."""
    args = argparse.Namespace(func=cmd_feedback, items=[], repo=None, note=None)
    tokens = list(tokens)
    while tokens:
        token = tokens.pop(0)
        name, eq, value = token.partition("=")
        if name in ("--repo", "--note"):
            if not eq:
                if not tokens:
                    raise config.FlagError(f"{name} needs a value")
                value = tokens.pop(0)
            setattr(args, name[2:], value)
        elif token.startswith("--"):
            raise config.FlagError(f"unknown option {token}")
        else:
            args.items.append(token)
    return args


def utf8_streams():
    """Read and print UTF-8 everywhere. On Windows a pipe (how Claude Code talks to the command) uses
    the ANSI code page, which can't carry the emoji and non-Latin text in findings."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None):
    utf8_streams()
    argv = list(sys.argv[1:] if argv is None else argv)
    help_wanted = set(argv[1:]) & {"-h", "--help"}
    if argv and argv[0] in PASSTHROUGH and not help_wanted:
        # Review flags (--deep, --only …) go straight to config.parse_flags.
        args = argparse.Namespace(func=PASSTHROUGH[argv[0]], rest=argv[1:])
    elif argv and argv[0] == "feedback" and not help_wanted:
        try:
            args = feedback_args(argv[1:])
        except config.FlagError as err:
            print(f"sukkal: error: {err}", file=sys.stderr)
            return 1
    else:
        args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        return 130
    except KNOWN_ERRORS as err:
        print(f"sukkal: error: {err}", file=sys.stderr)
        return 1
    return 0
