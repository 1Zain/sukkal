#!/usr/bin/env python3
"""Interactive e2e flows driven step by step: re-review (G), author self-check (J), rule mining (H4),
your own PR (O), smart setup (S), the fix loop (F), learning from replies (L).

Usage: flows.py rereview | self | rules | own | setup [new] | fix [keep] [F1|F2|F3] | learn [keep]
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
    env = dict(os.environ, SUKKAL_HOME=home, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")  # subagents in the foreground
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
    env = dict(os.environ, SUKKAL_HOME=home, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")  # subagents in the foreground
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


# ---------------------------------------------------------------- the fix loop (Phase 10)

WISHLIST = {
    "api/wishlist.py": '''"""Wishlist routes."""
import logging

from api.auth import require_user
from db.repo import WishlistRepo
from utils.money import format_cents

log = logging.getLogger(__name__)
MAX_ITEMS = 50


@require_user
def add_item(request, user):
    product_id = int(request.json["product_id"])
    items = WishlistRepo.for_user(user.id)
    if len(items) > MAX_ITEMS:
        return {"error": "wishlist full"}, 400
    WishlistRepo.add(user.id, product_id)
    log.info("wishlist item added by %s", user.email)
    return {"ok": True}


@require_user
def remove_item(request, user, item_id):
    WishlistRepo.remove(item_id)
    return {"ok": True}


@require_user
def wishlist_summary(request, user):
    items = WishlistRepo.for_user(user.id)
    total = sum(i.price_cents for i in items)
    average = total // len(items)
    return {"count": len(items), "total": format_cents(total), "average": format_cents(average)}
''',
    "tests/test_wishlist.py": '''from types import SimpleNamespace

from api import wishlist


def test_summary_totals_prices(monkeypatch):
    items = [SimpleNamespace(price_cents=500), SimpleNamespace(price_cents=300)]
    monkeypatch.setattr(wishlist.WishlistRepo, "for_user", staticmethod(lambda user_id: items))
    result = wishlist.wishlist_summary.__wrapped__(None, SimpleNamespace(id=7))
    assert result["count"] == 2
''',
}
WISHLIST_REPO = '''

class WishlistRepo:
    @staticmethod
    def for_user(user_id):
        return db.all(f"SELECT * FROM wishlist WHERE user_id = {user_id}")

    @staticmethod
    def add(user_id, product_id):
        db.execute("INSERT INTO wishlist (user_id, product_id) VALUES (%s, %s)", (user_id, product_id))

    @staticmethod
    def remove(item_id):
        db.execute("DELETE FROM wishlist WHERE id = %s", (item_id,))
'''
GIFT_CARDS = {
    "services/gift_cards.py": '''"""Gift cards: redeem part of a card's balance at checkout."""
import logging

from db.repo import GiftCardRepo
from utils.dates import utc_now

log = logging.getLogger(__name__)


def redeem(user, code, amount_cents):
    card = GiftCardRepo.by_code(code)
    if card is None:
        raise ValueError("unknown gift card")
    if card.expires_at > utc_now():
        raise ValueError("gift card expired")
    amount_cents = min(amount_cents, card.balance_cents)
    GiftCardRepo.set_balance(card.id, card.balance_cents - amount_cents)
    log.info("gift card %s redeemed by user %s", code, user.id)
    return amount_cents
''',
    "tests/test_gift_cards.py": '''from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from services import gift_cards


def test_redeem_caps_at_the_balance(monkeypatch):
    card = SimpleNamespace(id=1, balance_cents=500, expires_at=datetime.now(timezone.utc) - timedelta(days=1))
    monkeypatch.setattr(gift_cards.GiftCardRepo, "by_code", staticmethod(lambda code: card))
    monkeypatch.setattr(gift_cards.GiftCardRepo, "set_balance", staticmethod(lambda card_id, cents: None))
    assert gift_cards.redeem(SimpleNamespace(id=7), "GC-1", 900) == 500
''',
}
GIFT_CARD_REPO = '''

class GiftCardRepo:
    @staticmethod
    def by_code(code):
        return db.one("SELECT * FROM gift_cards WHERE code = %s", (code,))

    @staticmethod
    def set_balance(card_id, balance_cents):
        db.execute("UPDATE gift_cards SET balance_cents = %s WHERE id = %s", (balance_cents, card_id))
'''
COUPONS = {
    "services/coupons.py": '''"""Coupons: percentage discounts on an order."""
import logging

from db.repo import CouponRepo

log = logging.getLogger(__name__)


def discount_cents(subtotal_cents, percent):
    return subtotal_cents * percent / 100


def apply_coupon(user, code, subtotal_cents):
    coupon = CouponRepo.by_code(code)
    if coupon is None or coupon.uses >= coupon.max_uses:
        return 0
    CouponRepo.count_use(coupon.id)
    log.info("coupon %s used by %s", coupon.id, user.email)
    return discount_cents(subtotal_cents, coupon.percent)
''',
    "tests/test_coupons.py": '''from types import SimpleNamespace

from services import coupons


def test_apply_coupon_gives_the_discount(monkeypatch):
    coupon = SimpleNamespace(id=1, uses=0, max_uses=5, percent=10)
    monkeypatch.setattr(coupons.CouponRepo, "by_code", staticmethod(lambda code: coupon))
    monkeypatch.setattr(coupons.CouponRepo, "count_use", staticmethod(lambda coupon_id: None))
    assert coupons.apply_coupon(SimpleNamespace(id=7, email="a@b.c"), "SAVE10", 2000) == 200


def test_used_up_coupon_gives_nothing(monkeypatch):
    coupon = SimpleNamespace(id=1, uses=5, max_uses=5, percent=10)
    monkeypatch.setattr(coupons.CouponRepo, "by_code", staticmethod(lambda code: coupon))
    assert coupons.apply_coupon(SimpleNamespace(id=7, email="a@b.c"), "SAVE10", 2000) == 0
''',
}
COUPON_REPO = '''

class CouponRepo:
    @staticmethod
    def by_code(code):
        return db.one(f"SELECT * FROM coupons WHERE code = '{code}'")

    @staticmethod
    def count_use(coupon_id):
        db.execute("UPDATE coupons SET uses = uses + 1 WHERE id = %s", (coupon_id,))
'''
DEV_TOOLS = ["Bash(sukkal fix-list)", "Bash(sukkal fix-list *)", "Bash(sukkal reply *)", "Bash(sukkal context *)",
             "Bash(sukkal file *)", "Bash(sukkal show *)", "Bash(git status)", "Bash(git status *)", "Bash(git diff)",
             "Bash(git diff *)", "Bash(git log *)", "Bash(git show *)", "Bash(git add *)", "Bash(git commit *)",
             "Read", "Grep", "Glob", "Edit", "Write"]
LEAD_TOOLS = ALLOWED + ["Bash(sukkal post *)", "Bash(sukkal suggest *)", "Bash(sukkal fix-stage *)",
                        "Bash(sukkal fix-pr *)", "Edit"]


def open_pr(base, branch, files, repo_extra, title):
    """A new sandbox PR from main with the given files, opened under the tester's account."""
    path = clone(base, branch.replace("/", "-"))
    sh(["git", "switch", "-q", "-c", branch], cwd=path)
    for name, text in files.items():
        build_sandbox.write(path, name, text)
    with open(os.path.join(path, "db", "repo.py"), "a") as f:
        f.write(repo_extra)
    sh(["git", "add", "-A"], cwd=path)
    sh(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", title], cwd=path)
    sh(["git", "push", "-q", "-u", "origin", branch], cwd=path)
    code, out, err = sh(["gh", "pr", "create", "-R", REPO, "--base", "main", "--head", branch, "--title", title,
                         "--body", "e2e: the fix loop"], cwd=path)
    return int(out.strip().rsplit("/", 1)[-1]) if code == 0 else None, path


def threads(pr):
    owner, name = REPO.split("/")
    data = gh_json(["api", "graphql", "-f", "query=query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n)"
                    "{pullRequest(number:$p){reviewThreads(first:100){nodes{isResolved path line startLine "
                    "comments(first:20){nodes{body}}}}}}}", "-f", f"o={owner}", "-f", f"n={name}", "-F", f"p={pr}"])
    return data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]


def submit_pending(pr):
    """The lead submits the pending review Sukkal created (what they'd do on GitHub)."""
    for review in gh_json(["api", f"repos/{REPO}/pulls/{pr}/reviews"]) or []:
        if review["state"] == "PENDING":
            sh(["gh", "api", "-X", "POST", f"repos/{REPO}/pulls/{pr}/reviews/{review['id']}/events",
                "-f", "event=COMMENT"])
            return True
    return False


def remote_head(branch):
    code, out, _ = sh(["git", "ls-remote", f"https://github.com/{REPO}.git", f"refs/heads/{branch}"])
    return out.split()[0] if out.strip() else None


def fixed_count(home, pr, posted):
    run = latest(home, pr) or {}
    carried = {c["fp"]: c["status"] for c in run.get("carried", [])}
    return sum(1 for f in posted if carried.get(f["fp"]) == "fixed"), run.get("mode"), carried


def apply_suggestions(path, pr):
    """What "Commit suggestions" on GitHub does: replace each suggested range at the head."""
    edits = []
    for t in threads(pr):
        body = t["comments"]["nodes"][0]["body"]
        m = re.search(r"```suggestion[^\n]*\n(.*?)```", body, re.S)
        if m and not t["isResolved"] and t["line"]:
            edits.append((t["path"], t["startLine"] or t["line"], t["line"], m.group(1)))
    for file_path, start, end, text in sorted(edits, key=lambda e: (e[0], -e[1])):
        full = os.path.join(path, file_path)
        lines = open(full).read().splitlines(True)
        lines[start - 1:end] = text.splitlines(True)
        open(full, "w").write("".join(lines))
    return len(edits)


def fix_flow(keep=None, only=None):
    base = os.path.join(RESULTS, "home", "flow-fix")
    sh(["rm", "-rf", base])
    os.makedirs(base)
    lead, dev = os.path.join(base, "lead"), os.path.join(base, "dev")
    os.makedirs(lead)
    os.makedirs(dev)
    total_fixed, opened = 0, []

    if only in (None, "F1"):
        total_fixed += developer_fix(base, lead, dev, opened)
    if only in (None, "F2"):
        total_fixed += lead_fix(base, lead, opened)
    if only in (None, "F3"):
        total_fixed += lead_fix(base, lead, opened, "F3", COUPONS, COUPON_REPO, "Coupons")
    step(f"F exit: 10 findings fixed and marked fixed{f' ({only} only)' if only else ''}",
         total_fixed >= 10 if not only else total_fixed > 0, f"{total_fixed} fixed")
    if keep != "keep":
        for branch, pr in opened:
            if pr:
                sh(["gh", "pr", "close", str(pr), "-R", REPO, "--delete-branch"])


def developer_fix(base, lead, dev, opened):
    """F1 — the developer fixes the lead's posted findings with /sukkal:fix."""
    pr1, work = open_pr(base, "e2e/F1", WISHLIST, WISHLIST_REPO, "Wishlist")
    opened.append(("e2e/F1", pr1))
    claude(f"/sukkal:review {REPO}#{pr1} --reviewer", lead)
    run1 = latest(lead, pr1)
    step("F1 lead review found the planted bugs", run1 and len(run1["findings"]) >= 4,
         f"{len(run1['findings']) if run1 else 0}: " + "; ".join(f["title"] for f in (run1 or {}).get("findings", [])))
    if not run1:
        return 0
    code, _, err = sukkal(["post", str(pr1), "all", "--repo", REPO], lead)
    step("F1 lead posted them and submitted the review", code == 0 and submit_pending(pr1), err[-200:])
    posted1 = latest(lead, pr1)["findings"]
    with_suggestion = sum(1 for f in posted1 if f.get("suggestion"))
    log.append({"F1_suggestions": f"{with_suggestion}/{len(posted1)}"})

    before = sh(["git", "rev-parse", "HEAD"], cwd=work)[1].strip()
    out = claude_in(work, "/sukkal:fix", dev, DEV_TOOLS)
    text, sid = out.get("result", ""), out.get("session_id")
    step("F1 /sukkal:fix lists the open review comments", "Which should I fix" in text and str(len(posted1)) in text,
         text[:300])
    out = claude_in(work, "all", dev, DEV_TOOLS, resume=sid)
    text = out.get("result", "")
    changed = sh(["git", "status", "--porcelain"], cwd=work)[1].strip()
    head_now = sh(["git", "rev-parse", "HEAD"], cwd=work)[1].strip()
    step("F1 fixes shown, asks before committing", "Commit these fixes?" in text and changed and head_now == before,
         text[-300:])
    out = claude_in(work, "yes", dev, DEV_TOOLS, resume=out.get("session_id") or sid)
    text = out.get("result", "")
    commits = sh(["git", "rev-list", "--count", f"{before}..HEAD"], cwd=work)[1].strip()
    fix_sha = sh(["git", "rev-parse", "HEAD"], cwd=work)[1].strip()
    step("F1 committed after the yes, didn't push", commits == "1" and remote_head("e2e/F1") == before,
         f"commits={commits} remote={str(remote_head('e2e/F1'))[:7]}")
    step("F1 no Co-Authored-By line in the commit",
         "Co-Authored-By" not in sh(["git", "log", "-1", "--format=%B"], cwd=work)[1])
    sh(["git", "push", "-q", "origin", "e2e/F1"], cwd=work)
    out = claude_in(work, "I pushed. Reply on the threads you fixed.", dev, DEV_TOOLS,
                    resume=out.get("session_id") or sid)
    text = out.get("result", "")
    replies = lambda: sum(1 for t in threads(pr1) for c in t["comments"]["nodes"][1:] if "sukkal:fixed" in c["body"])  # noqa: E731
    step("F1 shows the replies and asks first", "Post these replies?" in text and replies() == 0, text[-300:])
    out = claude_in(work, "yes", dev, DEV_TOOLS, resume=out.get("session_id") or sid)
    posted_replies = replies()
    step("F1 replied 'Fixed in' on the threads", posted_replies >= len(posted1) - 1,
         f"{posted_replies} replies for {len(posted1)} threads")
    claude(f"/sukkal:review {REPO}#{pr1} --reviewer", lead)
    fixed, mode, carried = fixed_count(lead, pr1, posted1)
    step("F1 the re-review marks them fixed", mode == "incremental" and fixed >= len(posted1) - 1,
         f"{fixed}/{len(posted1)} fixed ({mode}) {carried}")
    log.append({"F1_fix_commit": fix_sha[:7], "F1_diff": sh(["git", "show", "--stat", "HEAD"], cwd=work)[1][:2000]})
    return fixed


def lead_fix(base, lead, opened, name="F2", files=GIFT_CARDS, repo_extra=GIFT_CARD_REPO,
             title="Gift card redemption"):
    """F2/F3 — the lead asks Sukkal to fix the findings for the author."""
    branch = f"e2e/{name}"
    pr2, work2 = open_pr(base, branch, files, repo_extra, title)
    opened.append((branch, pr2))
    head2 = remote_head(branch)
    out = claude_in(SANDBOX, f"/sukkal:review {REPO}#{pr2} --reviewer", lead, LEAD_TOOLS)
    run2 = latest(lead, pr2)
    step(f"{name} lead review found the planted bugs", run2 and len(run2["findings"]) >= 3,
         f"{len(run2['findings']) if run2 else 0}: " + "; ".join(f["title"] for f in (run2 or {}).get("findings", [])))
    if not run2:
        return 0
    out = claude_in(SANDBOX, "Post all of them, and fix all of them for me.", lead, LEAD_TOOLS,
                    resume=out.get("session_id"))
    text = out.get("result", "")
    fix_branches = lambda: [b for b in gh_json(["api", f"repos/{REPO}/branches?per_page=100"]) if b["name"].startswith(f"sukkal/fix-{pr2}")]  # noqa: E731
    pending = lambda: any(r["state"] == "PENDING" for r in gh_json(["api", f"repos/{REPO}/pulls/{pr2}/reviews"]) or [])  # noqa: E731
    asked = not pending() and "?" in text
    step(f"{name} asks before opening a fix PR (or needs none)", not fix_branches() if asked else True, text[-300:])
    for _ in range(2):
        if pending():
            break
        out = claude_in(SANDBOX, "yes", lead, LEAD_TOOLS, resume=out.get("session_id"))
        text = out.get("result", "")
    branches = fix_branches()
    fix_prs = gh_json(["pr", "list", "-R", REPO, "--base", branch, "--json", "number,headRefName,url"]) or []
    step(f"{name} the author's branch wasn't pushed to", remote_head(branch) == head2)
    submitted = submit_pending(pr2)
    run2b = latest(lead, pr2)
    suggested = [f for f in run2b["findings"] if f.get("suggestion")]
    step(f"{name} findings posted with a ready fix", submitted and (suggested or fix_prs),
         f"{len(suggested)} suggestions, fix PRs: {[p['url'] for p in fix_prs]}")
    if asked:
        step(f"{name} the fix PR goes into the author's branch", fix_prs and branches, str(fix_prs))
    # The author accepts: commits the suggestions and merges the fix PR.
    sh(["git", "pull", "-q", "--ff-only"], cwd=work2)
    applied = apply_suggestions(work2, pr2)
    if applied:
        sh(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "Apply review suggestions"], cwd=work2)
        sh(["git", "push", "-q", "origin", branch], cwd=work2)
    for p in fix_prs:
        code, _, err = sh(["gh", "pr", "merge", str(p["number"]), "-R", REPO, "--merge", "--delete-branch"])
        step(f"{name} author merges fix PR #{p['number']}", code == 0, err[-200:])
    claude(f"/sukkal:review {REPO}#{pr2} --reviewer", lead)
    fixed, mode, carried = fixed_count(lead, pr2, run2b["findings"])
    step(f"{name} the re-review marks them fixed", fixed >= len(run2b["findings"]) - 1,
         f"{fixed}/{len(run2b['findings'])} fixed ({mode}), {applied} suggestions applied {carried}")
    log.append({f"{name}_briefing": text[-3000:]})
    return fixed


# ---------------------------------------------------------------- learning from replies (Phase 11)

EXPORT_SCRIPT = {
    "scripts/__init__.py": "",
    "scripts/export_orders.py": '''"""Export one day's paid orders as CSV. Run by hand: python -m scripts.export_orders 2026-12-01"""
import csv
import sys

from db.connection import db


def export(day, out):
    rows = db.all(f"SELECT id, user_id, paid_cents FROM orders WHERE paid_on = '{day}'")
    writer = csv.writer(out)
    writer.writerow(["id", "user_id", "paid_cents"])
    for row in rows[1:]:
        writer.writerow([row.id, row.user_id, row.paid_cents])


if __name__ == "__main__":
    export(sys.argv[1], sys.stdout)
''',
}
WHY = {  # the author's reason, matching the finding it answers
    "tests": ("scripts/ holds one-off admin tools we run by hand, so the team doesn't write tests for them",
              "No test for scripts/tool_{n}.py"),
    "project-rules": ("scripts/ holds one-off admin tools run by hand; they may query the database directly, "
                      "db/repo.py is for the app", "scripts/tool_{n}.py queries the database directly"),
}


def thread_ids(pr):
    owner, name = REPO.split("/")
    data = gh_json(["api", "graphql", "-f", "query=query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n)"
                    "{pullRequest(number:$p){reviewThreads(first:100){nodes{comments(first:1){nodes{url body}}}}}}}",
                    "-f", f"o={owner}", "-f", f"n={name}", "-F", f"p={pr}"])
    out = {}
    for t in data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]:
        c = t["comments"]["nodes"][0]
        m = re.search(r"sukkal:fp=(\w{12})", c["body"])
        if m:
            out[m.group(1)] = int(c["url"].rsplit("discussion_r", 1)[1])
    return out


def learn_flow(keep=None):
    base = os.path.join(RESULTS, "home", "flow-learn")
    sh(["rm", "-rf", base])
    os.makedirs(base)
    lead = os.path.join(base, "lead")
    os.makedirs(lead)
    tools = LEAD_TOOLS + ["Bash(sukkal rule-pr *)"]
    pr, work = open_pr(base, "e2e/L1", EXPORT_SCRIPT, "", "Export paid orders to CSV")
    claude(f"/sukkal:review {REPO}#{pr} --reviewer", lead)
    run1 = latest(lead, pr)
    findings = (run1 or {}).get("findings", [])
    sqli = pick(findings, "sql", "inject")
    skip = next((f for f in findings if f["check"] == "tests"), None) or \
        next((f for f in findings if f["check"] in WHY), None)
    other = next((f for f in findings if f is not sqli and f is not skip), None)
    step("L0 review found the SQL problem and something to dismiss", sqli and skip,
         "; ".join(f"{f['check']}: {f['title']}" for f in findings))
    if not (sqli and skip):
        return
    code, _, err = sukkal(["post", str(pr), "all", "--repo", REPO], lead)
    step("L0 posted and submitted", code == 0 and submit_pending(pr), err[-200:])
    why, title = WHY[skip["check"]]
    # Two earlier dismissals with the same reason, as if from other PRs.
    for n, note in ((901, why), (902, "Same as before: " + why)):
        sukkal_state = {"fp": f"{n:012d}", "check": skip["check"], "severity": "minor",
                        "title": title.format(n=n), "path": f"scripts/tool_{n}.py"}
        code, _, err = sh(["python3", "-c", "import sys,json; sys.path.insert(0, sys.argv[1]); "
                           "from sukkal_cli import state; state.record(sys.argv[2], int(sys.argv[3]), "
                           "[json.loads(sys.argv[4])], 'down', note=sys.argv[5])",
                           os.path.join(PLUGIN, "scripts"), REPO, str(n), json.dumps(sukkal_state), note],
                          env=dict(os.environ, SUKKAL_HOME=lead))
    # The author: a fix-only push for the SQL problem, "won't fix" with a reason on one finding and
    # a bare "won't fix" on another.
    ids = thread_ids(pr)
    sh(["gh", "api", "-X", "POST", f"repos/{REPO}/pulls/{pr}/comments/{ids.get(skip['fp'])}/replies",
        "-f", f"body=Won't fix: {why}."])
    if other and ids.get(other["fp"]):
        sh(["gh", "api", "-X", "POST", f"repos/{REPO}/pulls/{pr}/comments/{ids[other['fp']]}/replies",
            "-f", "body=Won't fix."])
    path = os.path.join(work, "scripts", "export_orders.py")
    text = open(path).read().replace(
        """db.all(f"SELECT id, user_id, paid_cents FROM orders WHERE paid_on = '{day}'")""",
        'db.all("SELECT id, user_id, paid_cents FROM orders WHERE paid_on = %s", (day,))')
    open(path, "w").write(text)
    before = sh(["git", "rev-parse", "HEAD"], cwd=work)[1].strip()
    sh(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "Use a query parameter"], cwd=work)
    sh(["git", "push", "-q", "origin", "e2e/L1"], cwd=work)
    fix_lines = added_lines(sh(["git", "diff", f"{before}..HEAD"], cwd=work)[1])
    step("L0 the fix-only push changed one line", len(fix_lines) == 1, str(fix_lines))

    out = claude_in(SANDBOX, f"/sukkal:review {REPO}#{pr} --reviewer", lead, tools)
    text = out.get("result", "")
    run2 = latest(lead, pr)
    carried = {c["fp"]: c for c in (run2 or {}).get("carried", [])}
    step("L1 re-review ran on the new commit only", run2 and run2.get("mode") == "incremental",
         run2 and run2.get("mode"))
    step("L1 the SQL fix is marked fixed", carried.get(sqli["fp"], {}).get("status") == "fixed", str(carried))
    dismissed = carried.get(skip["fp"], {})
    step("L2 the 'won't fix because' reply dismissed the finding with its reason",
         dismissed.get("status") == "dismissed" and "script" in (dismissed.get("reason") or "").lower(), str(dismissed))
    step("L2 a bare \"won't fix\" without a reason keeps the finding open",
         other and carried.get(other["fp"], {}).get("status") == "open",
         f"{other and other['title']}: {other and carried.get(other['fp'])}")
    step("L2 the briefing shows it", "won't fix" in text.lower() or "won’t fix" in text.lower(), text[:300])
    new = (run2 or {}).get("findings", [])
    stray = [f for f in new if f["path"] != "scripts/export_orders.py" or f.get("line") not in fix_lines]
    step("L3 a fix-only push gets no new findings on unchanged code", not stray,
         "; ".join(f"{f['path']}:{f.get('line')} {f['title']}" for f in new) or "no new findings")
    step("L4 every briefing ends with what was checked", "Checked:" in text, text[-400:])
    asked = "REVIEW.md" in text and "?" in text
    step("L5 three similar reasons → a REVIEW.md rule is proposed", asked, text[-600:])
    rule_prs = []
    if asked:
        out = claude_in(SANDBOX, "yes", lead, tools, resume=out.get("session_id"))
        rule_prs = [p for p in gh_json(["pr", "list", "-R", REPO, "--json", "number,headRefName,url"]) or []
                    if p["headRefName"].startswith("sukkal/review-rules")]
        body = ""
        if rule_prs:
            code, body, _ = sh(["gh", "api", f"repos/{REPO}/contents/REVIEW.md?ref={rule_prs[0]['headRefName']}",
                                "-H", "Accept: application/vnd.github.raw"])
        step("L5 after the yes: a PR adding one Do-not-report line", rule_prs and "## Do not report" in body,
             body[-400:])
    code, outp, _ = sukkal(["feedback", "reasons", "--repo", REPO], lead)
    reasons = json.loads(outp)["checks"] if code == 0 else {}
    step("L5 not proposed again for the same reasons", skip["check"] not in reasons or not asked, str(reasons)[:300])
    log.append({"L_briefing": text[-3000:]})
    if keep != "keep":
        sh(["gh", "pr", "close", str(pr), "-R", REPO, "--delete-branch"])
        for p in rule_prs:
            sh(["gh", "pr", "close", str(p["number"]), "-R", REPO, "--delete-branch"])


def added_lines(patch):
    import re
    new_no, lines = 0, []
    for line in patch.splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", line)
        if m:
            new_no = int(m.group(1))
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            lines.append(new_no)
        if not line.startswith("-"):
            new_no += 1
    return lines


if __name__ == "__main__":
    name = sys.argv[1]
    flows = {"rereview": rereview, "self": self_check, "rules": rules, "own": own_pr, "setup": setup_flow,
             "fix": fix_flow, "learn": learn_flow}
    flows[name](*sys.argv[2:])
    with open(os.path.join(RESULTS, f"flow-{name}.json"), "w") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)
    print(f"\n{sum(1 for s in log if s.get('ok'))}/{sum(1 for s in log if 'ok' in s)} steps passed")
