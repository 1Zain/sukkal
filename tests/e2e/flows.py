#!/usr/bin/env python3
"""Interactive e2e flows driven step by step: re-review (G), author self-check (J), rule mining (H4),
your own PR (O), smart setup (S).

Usage: flows.py rereview | self | rules | own | setup [new]
Writes tests/e2e/results/flow-<name>.json with every step's outcome.
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_sandbox  # noqa: E402
from run_reviews import ALLOWED, PLUGIN, RESULTS  # noqa: E402
from scenarios import FIX_OWNERSHIP, NEW_BUG  # noqa: E402

MANIFEST = json.load(open(os.path.join(RESULTS, "manifest.json")))
REPO, SANDBOX = MANIFEST["repo"], MANIFEST["path"]
SUKKAL = os.path.join(PLUGIN, "bin", "sukkal")
log = []


def step(name, ok, detail=""):
    log.append({"step": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def sh(args, cwd=SANDBOX, input_text=None, env=None):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, input=input_text, env=env)
    return p.returncode, p.stdout, p.stderr


def gh_json(args):
    code, out, err = sh(["gh"] + args)
    if code:
        raise RuntimeError(err)
    return json.loads(out) if out.strip() else None


def claude(prompt, home, allowed=ALLOWED):
    env = dict(os.environ, SUKKAL_HOME=home)
    code, out, err = sh(["claude", "--plugin-dir", PLUGIN, "-p", prompt, "--output-format", "json",
                         "--allowedTools"] + allowed, env=env)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"result": out, "error": err[-1000:], "exit": code}


def sukkal(args, home, input_text=None):
    code, out, err = sh([SUKKAL] + args, env=dict(os.environ, SUKKAL_HOME=home), input_text=input_text)
    return code, out, err


def latest(home, pr):
    path = os.path.join(home, "state", REPO.replace("/", "__"), f"pr-{pr}.json")
    return json.load(open(path))["runs"][-1] if os.path.isfile(path) else None


def pick(findings, *words):
    for f in findings:
        text = (f["title"] + " " + (f.get("evidence") or "")).lower()
        if any(w in text for w in words):
            return f
    return None


def rereview():
    s = MANIFEST["scenarios"]["G"]
    pr, home = s["pr"], os.path.join(RESULTS, "home", "flow-G")
    sh(["rm", "-rf", home])
    os.makedirs(home)

    out = claude(f"/sukkal:review {REPO}#{pr} --reviewer", home)
    run1 = latest(home, pr)
    step("G0 first review saved findings", run1 and run1["findings"], f"{len(run1['findings']) if run1 else 0} findings")
    if not run1:
        return
    findings = run1["findings"]
    own = pick(findings, "owner", "ownership", "belongs", "another user", "other user", "any user", "authoriz", "none")
    pii = pick([f for f in findings if f is not own], "email", "pii", "personal")
    other = next((f for f in findings if f not in (own, pii)), None)
    step("G0 found ownership and email findings", own and pii,
         f"own={own and own['id']} pii={pii and pii['id']} other={other and other['id']}")
    if not (own and pii):
        return

    code, outp, err = sukkal(["post", str(pr), f"{own['id']},{pii['id']}", "--repo", REPO], home)
    step("G posting picked findings as a pending review", code == 0, err.strip()[:200])
    review_id = json.loads(outp)["review_url"].rsplit("-", 1)[-1] if code == 0 else None
    if review_id:
        sh(["gh", "api", "-X", "POST", f"repos/{REPO}/pulls/{pr}/reviews/{review_id}/events", "-f", "event=COMMENT"])
    if other:
        sukkal(["feedback", str(pr), "--repo", REPO, f"{other['id']}:down"], home)

    threads = gh_json(["api", "graphql", "-f", "query=query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n)"
                       "{pullRequest(number:$p){reviewThreads(first:50){nodes{id comments(first:1){nodes{body}}}}}}}",
                       "-f", f"o={REPO.split('/')[0]}", "-f", f"n={REPO.split('/')[1]}", "-F", f"p={pr}"])
    nodes = threads["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    pii_thread = next((t for t in nodes if f"sukkal:fp={pii['fp']}" in t["comments"]["nodes"][0]["body"]), None)
    if pii_thread:
        sh(["gh", "api", "graphql", "-f", "query=mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}",
            "-f", f"id={pii_thread['id']}"])
    step("G4 resolved the email thread without a fix", pii_thread is not None)

    sh(["git", "checkout", "-q", s["branch"]])
    sh(["git", "pull", "-q", "--ff-only"])
    build_sandbox.apply(SANDBOX, [FIX_OWNERSHIP])
    sh(["git", "commit", "-q", "-am", "Check the order owner"])
    build_sandbox.apply(SANDBOX, [NEW_BUG])
    sh(["git", "commit", "-q", "-am", "Add refund status"])
    sh(["git", "push", "-q", "origin", s["branch"]])
    sh(["git", "checkout", "-q", "main"])

    out2 = claude(f"/sukkal:review {REPO}#{pr} --reviewer", home)
    run2 = latest(home, pr)
    text = out2.get("result", "")
    step("G2 re-review ran in incremental mode", run2 and run2.get("mode") == "incremental", run2 and run2.get("mode"))
    carried = {c["fp"]: c["status"] for c in (run2 or {}).get("carried", [])}
    step("G1 owner fix reported as fixed", carried.get(own["fp"]) == "fixed", str(carried))
    step("G4 resolved-but-unfixed email finding marked dismissed", carried.get(pii["fp"]) == "dismissed", str(carried))
    new = pick((run2 or {}).get("findings", []), "token", "authorization", "header")
    step("G2 new bug in the new commit found", new is not None, new and new["title"])
    if other:
        again = [f for f in (run2 or {}).get("findings", []) if f["fp"] == other["fp"]]
        step("G3 finding marked down not raised again", not again)
    code, outp, _ = sukkal(["feedback", "stats", "--repo", REPO], home)
    stats = json.loads(outp)["checks"] if code == 0 else {}
    fixed = sum(v.get("fixed", 0) for v in stats.values())
    dismissed = sum(v.get("dismissed", 0) for v in stats.values())
    step("G1/G4 learning recorded fixed and dismissed", fixed >= 1 and dismissed >= 1, f"fixed={fixed} dismissed={dismissed}")

    code, outp, err = sukkal(["context", str(pr)], home)
    warnings = json.loads(outp)["warnings"] if code == 0 else []
    step("G6 same commit again → already-reviewed warning", any("already reviewed" in w for w in warnings), str(warnings))
    code, outp, err = sukkal(["context", str(pr), "--full"], home)
    step("G6 --full gives a full review", code == 0 and json.loads(outp)["mode"] == "full")

    sh(["git", "checkout", "-q", s["branch"]])
    sh(["git", "commit", "-q", "--amend", "-m", "Add refund status (reworded)"])
    sh(["git", "push", "-q", "-f", "origin", s["branch"]])
    sh(["git", "checkout", "-q", "main"])
    code, outp, err = sukkal(["context", str(pr)], home)
    summary = json.loads(outp) if code == 0 else {}
    step("G5 force-push handled without crashing", code == 0,
         f"mode={summary.get('mode')} warnings={summary.get('warnings')}")
    log.append({"briefing_after_rereview": text[:6000]})


def self_check():
    home = os.path.join(RESULTS, "home", "flow-J")
    sh(["rm", "-rf", home])
    os.makedirs(home)
    sh(["git", "checkout", "-q", "main"])
    sh(["git", "checkout", "-q", "-B", "j-self", "main"])
    path = os.path.join(SANDBOX, "services", "notifications.py")
    with open(path, "a") as f:
        f.write('\n\ndef welcome(user):\n    mailer.send(to=user.email, template="welcome", data={})\n'
                '    log.info("welcome email sent to %s", user.email)\n')
    with open(os.path.join(SANDBOX, "api", "untracked_route.py"), "w") as f:  # never `git add`ed
        f.write("from db import connection\n\n\ndef find_user(request):\n"
                "    email = request.args[\"email\"]\n"
                "    return connection.execute(f\"SELECT * FROM users WHERE email = '{email}'\").fetchone()\n")
    allowed = ["Bash(sukkal context *)", "Bash(sukkal show *)", "Bash(git log *)", "Bash(git show *)",
               "Bash(git blame *)", "Bash(git diff *)", "Read", "Grep", "Glob", "Agent"]
    out = claude("/sukkal:self --base main", home, allowed)
    text = out.get("result", "")
    step("J1 finds the uncommitted email log", "email" in text.lower(), text[:300].replace("\n", " "))
    step("J2 reviews the new file not yet added to git (SQL injection)",
         "untracked_route" in text and any(w in text.lower() for w in ("sql", "injection")))
    step("J2 gives a ready line", any(w in text for w in ("Ready for review", "Fix ", "first")))
    step("J1 offers to fix instead of posting", any(w in text.lower() for w in ("fix", "want me")))
    denials = out.get("permission_denials") or []
    step("J1 made no file edits without asking", not [d for d in denials if "Edit" in json.dumps(d) or "Write" in json.dumps(d)],
         json.dumps(denials)[:300])
    code, outp, err = sukkal(["context", "--local", "--base", "release/1.0"], home)
    step("J3 --base release/1.0 compares with that branch", code == 0 and json.loads(outp)["mode"] == "local", err[:200])
    sh(["git", "checkout", "-q", "--", "."])
    sh(["rm", "-f", os.path.join(SANDBOX, "api", "untracked_route.py")])
    sh(["git", "checkout", "-q", "main"])
    log.append({"self_output": text[:6000]})


def own_pr():
    """Phase 8: the sandbox PRs are opened under the tester's account, so without --reviewer every review
    is a self-check of your own PR: nothing saved or posted, a to-do list and a ready line."""
    def marker_comments(pr):
        code, out, _ = sh(["gh", "api", f"repos/{REPO}/issues/{pr}/comments", "--jq",
                           '[.[] | select(.body | contains("sukkal:"))] | length'])
        return int(out.strip() or 0) if code == 0 else -1

    planted, clean = MANIFEST["scenarios"]["A1"]["pr"], MANIFEST["scenarios"]["B3"]["pr"]
    before = {pr: marker_comments(pr) for pr in (planted, clean)}
    home = os.path.join(RESULTS, "home", "flow-own")
    sh(["rm", "-rf", home])
    os.makedirs(home)
    out = claude(f"/sukkal:review {REPO}#{planted}", home)
    text = out.get("result", "")
    step("O1 says it's your PR and posts nothing", "nothing will be posted" in text.lower(), text[:200])
    step("O1 lists what to fix (the inverted admin check)",
         "Fix before review" in text and any(w in text.lower() for w in ("admin", "is_admin")))
    step("O1 not ready", bool(re.search(r"Fix \d+ first", text)) and "✅ Ready for review" not in text)
    step("O1 saved nothing", latest(home, planted) is None)
    out = claude(f"/sukkal:review {REPO}#{clean}", home)
    text2 = out.get("result", "")
    # The sandbox's CI always fails, and failing CI counts as one thing to fix.
    step("O2 clean PR: nothing to fix but CI", "✅ Ready for review" in text2 or "Fix 1 first" in text2,
         text2[:200])
    step("O2 saved nothing", latest(home, clean) is None)
    out = claude(f"/sukkal:self {REPO}#{planted}", home,
                 ALLOWED + ["Bash(git diff *)", "Bash(git status *)"])
    text3 = out.get("result", "")
    step("O3 /sukkal:self <PR> works on the pushed PR", "Fix before review" in text3, text3[:200])
    step("O3 says to check out the branch to fix", "check out" in text3.lower())
    after = {pr: marker_comments(pr) for pr in (planted, clean)}
    step("O4 no comment was posted on either PR", before == after, f"{before} → {after}")
    log.append({"own_pr": text[:5000], "clean": text2[:3000], "self_pr": text3[:4000]})


SETUP_TOOLS = ["Bash(sukkal doctor)", "Bash(sukkal scan *)", "Bash(sukkal setup-pr)", "Bash(sukkal setup-pr *)",
               "Bash(sukkal checks *)", "Bash(sukkal config *)", "Read", "Grep", "Glob", "Write", "Edit"]


def claude_in(cwd, prompt, home, allowed, resume=None):
    env = dict(os.environ, SUKKAL_HOME=home)
    args = ["claude", "--plugin-dir", PLUGIN, "-p", prompt, "--output-format", "json", "--allowedTools"] + allowed
    if resume:
        args[3:3] = ["--resume", resume]
    code, out, err = sh(args, cwd=cwd, env=env)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"result": out, "error": err[-1000:], "exit": code}


def clone(base, name, change=None):
    path = os.path.join(base, name)
    sh(["git", "clone", "-q", f"https://github.com/{REPO}.git", path], cwd=base)
    if change:
        change(path)
        sh(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", f"e2e: {name}"], cwd=path)
    return path


def staged(home, name):
    root = os.path.join(home, "setup")
    found = [d for d in os.listdir(root) if d.startswith(name + "-")] if os.path.isdir(root) else []
    return os.path.join(root, found[0]) if found else None


def read_text(path):
    return open(path).read() if path and os.path.isfile(path) else ""


def setup_flow(only=None):
    """Phase 9: /sukkal:config on a repo with no rule files writes CLAUDE.md from the code and opens a setup
    PR only after the OK; on a repo whose CLAUDE.md went stale, the audit finds what was planted."""
    base, home = os.path.join(RESULTS, "setup"), os.path.join(RESULTS, "home", "flow-S")
    for path in (base, home):
        sh(["rm", "-rf", path])
        os.makedirs(path)
    spent = 0.0

    # A repo that was never set up: no CLAUDE.md, AGENTS.md, REVIEW.md or .sukkal/ folder.
    repo = clone(base, "no-rules", lambda p: sh(["git", "rm", "-rq", "CLAUDE.md", ".sukkal"], cwd=p))
    head = sh(["git", "rev-parse", "HEAD"], cwd=repo)[1].strip()
    out = claude_in(repo, "/sukkal:config", home, SETUP_TOOLS)
    spent += out.get("total_cost_usd", 0)
    text, session = out.get("result", ""), out.get("session_id")
    stage = staged(home, "no-rules")
    claude_md = read_text(os.path.join(stage, "CLAUDE.md") if stage else None)
    facts = [w for w in ("api/", "services/", "db/", "pytest", "npm test", "locales") if w in claude_md]
    step("S1 writes CLAUDE.md from the code (folders and real commands)", len(facts) >= 5, f"{facts}")
    step("S1 no empty template, under 200 lines",
         claude_md and "Sukkal template" not in claude_md and "Two or three sentences" not in claude_md
         and len(claude_md.splitlines()) <= 200, f"{len(claude_md.splitlines())} lines")
    review_md = read_text(os.path.join(stage, "REVIEW.md") if stage else None)
    step("S1 REVIEW.md says not to report what CI checks", "ci" in review_md.lower() and
         any(w in review_md.lower() for w in ("lint", "ruff")), review_md[:200])
    cfg = read_text(os.path.join(stage, ".sukkal", "config.yaml") if stage else None)
    step("S1 turns on i18n for the locale files", re.search(r"i18n:\s*on", cfg) is not None)
    status = sh(["git", "status", "--porcelain"], cwd=repo)[1]
    step("S1 nothing written in the repo", status.strip() == "", status[:200])
    branch = sh(["git", "ls-remote", "--heads", "origin", "sukkal/setup"], cwd=repo)[1]
    step("S1 asks before opening the PR", not branch.strip() and "?" in text[-600:], text[-300:])

    out = claude_in(repo, "Yes, open the PR", home, SETUP_TOOLS, resume=session)
    spent += out.get("total_cost_usd", 0)
    text2 = out.get("result", "")
    prs = gh_json(["pr", "list", "-R", REPO, "--head", "sukkal/setup", "--json", "number,url,files"]) or []
    files = sorted(f["path"] for f in prs[0]["files"]) if prs else []
    step("S2 opens one setup PR", len(prs) == 1, prs[0]["url"] if prs else text2[-300:])
    step("S2 the PR has only setup files", files and set(files) <= {"CLAUDE.md", "REVIEW.md", ".sukkal/config.yaml"},
         f"{files}")
    same = sh(["git", "rev-parse", "HEAD"], cwd=repo)[1].strip() == head
    status = sh(["git", "status", "--porcelain"], cwd=repo)[1]
    step("S2 the checkout is untouched", same and status.strip() == "", status[:200])
    for pr in prs:
        sh(["gh", "pr", "close", str(pr["number"]), "-R", REPO, "--delete-branch"])
    if only == "new":
        log.append({"cost_usd": round(spent, 2), "setup_first": text[:5000], "setup_pr": text2[:3000],
                    "claude_md": claude_md, "review_md": review_md, "config": cfg})
        print(f"cost ${spent:.2f}")
        return

    # A repo whose CLAUDE.md went stale: a moved helper, a script and a make target that don't exist.
    def stale(path):
        claude_path = os.path.join(path, "CLAUDE.md")
        text = open(claude_path).read().replace("`utils/money.py`", "`utils/currency.py`")
        text = text.replace("- Web tests: `npm test`", "- Web tests: `npm test`\n- End-to-end tests: `npm run e2e`\n"
                                                        "- Lint locally: `make lint`")
        open(claude_path, "w").write(text)
    repo = clone(base, "stale-rules", stale)
    out = claude_in(repo, "/sukkal:config", home, SETUP_TOOLS)
    spent += out.get("total_cost_usd", 0)
    text3 = out.get("result", "")
    found = [w for w in ("currency.py", "e2e", "make lint") if w in text3]
    step("S3 the audit finds the planted stale path and commands", len(found) == 3, f"{found}")
    step("S3 suggests where the helper moved", "utils/money.py" in text3)
    status = sh(["git", "status", "--porcelain"], cwd=repo)[1]
    branch = sh(["git", "ls-remote", "--heads", "origin", "sukkal/setup"], cwd=repo)[1]
    step("S3 changes nothing before the lead picks", status.strip() == "" and not branch.strip())
    log.append({"cost_usd": round(spent, 2), "setup_first": text[:5000], "setup_pr": text2[:3000],
                "claude_md": claude_md, "review_md": review_md, "config": cfg, "audit": text3[:5000]})
    print(f"cost ${spent:.2f}")


THEMES = [
    ("Please use format_cents from utils/money.py here instead of formatting money by hand.", "money"),
    ("We only log ids. Please don't log the email or name of the user here.", "logging"),
    ("New routes need a test in tests/, please add one for this handler.", "tests"),
]


def rules():
    home = os.path.join(RESULTS, "home", "flow-H4")
    sh(["rm", "-rf", home])
    os.makedirs(home)
    targets = [MANIFEST["scenarios"][sid] for sid in ("A1", "A4", "A6", "A7", "A8", "A14", "A21")]
    posted = 0
    code, out, _ = sh(["gh", "api", f"repos/{REPO}/pulls/comments?per_page=100", "--jq",
                       f'[.[] | select(.body | startswith("{THEMES[0][0][:20]}"))] | length'])
    if code == 0 and int(out.strip() or 0) > 0:
        targets, posted = [], 20  # comments from an earlier run are already there
    for t in targets:
        files = gh_json(["api", f"repos/{REPO}/pulls/{t['pr']}/files"])
        added = [(f["filename"], line) for f in files if f.get("patch") for line in added_lines(f["patch"])][:3]
        for (path, line), (body, _theme) in zip(added, THEMES):
            code, _, err = sh(["gh", "api", f"repos/{REPO}/pulls/{t['pr']}/comments", "-f", f"body={body}",
                               "-f", f"commit_id={t['head_sha']}", "-f", f"path={path}", "-F", f"line={line}",
                               "-f", "side=RIGHT"])
            posted += code == 0
    step("H4 posted human review comments with 3 themes", posted >= 18, f"{posted} comments")
    out = claude(f"/sukkal:rules --repo {REPO}", home, ["Bash(sukkal comments *)", "Read", "Grep", "Glob"])
    text = out.get("result", "").lower()
    hits = [theme for _b, theme in THEMES if (theme in text or {"money": "format_cents", "logging": "log",
                                                                 "tests": "test"}[theme] in text)]
    step("H4 proposes the three repeated themes as rules", len(hits) == 3, f"themes found: {hits}")
    code, outp, _ = sh(["git", "status", "--porcelain"])
    step("H4 wrote nothing without approval", outp.strip() == "", outp[:200])
    log.append({"rules_output": out.get("result", "")[:6000]})


def added_lines(patch):
    import re
    new_no, lines = 0, []
    for line in patch.splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", line)
        if m:
            new_no = int(m.group(1))
            continue
        if line.startswith("+"):
            lines.append(new_no)
        if not line.startswith("-"):
            new_no += 1
    return lines


if __name__ == "__main__":
    name = sys.argv[1]
    flows = {"rereview": rereview, "self": self_check, "rules": rules, "own": own_pr, "setup": setup_flow}
    flows[name](*sys.argv[2:3])
    with open(os.path.join(RESULTS, f"flow-{name}.json"), "w") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)
    print(f"\n{sum(1 for s in log if s.get('ok'))}/{sum(1 for s in log if 'ok' in s)} steps passed")
