#!/usr/bin/env python3
"""Interactive e2e flows driven step by step: re-review (G), author self-check (J), rule mining (H4).

Usage: flows.py rereview | self | rules
Writes tests/e2e/results/flow-<name>.json with every step's outcome.
"""

import json
import os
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

    out = claude(f"/sukkal:review {REPO}#{pr}", home)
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

    out2 = claude(f"/sukkal:review {REPO}#{pr}", home)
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
    with open(os.path.join(SANDBOX, "api", "untracked_route.py"), "w") as f:
        f.write("def ping(request):\n    return {'ok': True}\n")
    allowed = ["Bash(sukkal context *)", "Bash(sukkal show *)", "Bash(git log *)", "Bash(git show *)",
               "Bash(git blame *)", "Bash(git diff *)", "Read", "Grep", "Glob", "Agent"]
    out = claude("/sukkal:self --base main", home, allowed)
    text = out.get("result", "")
    step("J1 finds the uncommitted email log", "email" in text.lower(), text[:300].replace("\n", " "))
    step("J2 warns that untracked files are left out", "untracked" in text.lower())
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
    {"rereview": rereview, "self": self_check, "rules": rules}[name]()
    with open(os.path.join(RESULTS, f"flow-{name}.json"), "w") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)
    print(f"\n{sum(1 for s in log if s.get('ok'))}/{sum(1 for s in log if 'ok' in s)} steps passed")
