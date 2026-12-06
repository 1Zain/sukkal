import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import config, context, diff, gh, insights, main, setup, state


def finding(**kw):
    base = {"check": "docs", "severity": "minor", "title": "Missing docstring", "path": "src/a.py", "line": 3,
            "evidence": "No docstring.", "fix": "Add one."}
    base.update(kw)
    return base


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"SUKKAL_HOME": os.path.join(self.tmp.name, "home")})
        env.start()
        self.addCleanup(env.stop)

    def review(self, pr, findings, carried=None, posted=True, mode="full"):
        run = state.save_run("o/r", pr, {"head_sha": f"{pr}" * 7, "mode": mode, "findings": findings,
                                         "carried": carried or []})
        if posted:
            state.mark_posted("o/r", pr, [f["id"] for f in run["findings"]], {"id": 1})
            state.record("o/r", pr, run["findings"], "posted")
        return run


class RepliesTests(unittest.TestCase):
    def test_previous_findings_carry_the_thread_replies(self):
        body = "**🟡 Minor · docs** — Missing docstring\n\n<!-- sukkal:fp=abc123abc123 -->"
        nodes = [{"isResolved": False, "isOutdated": False, "path": "src/a.py", "line": 3, "comments": {"nodes": [
            {"body": body, "url": "u", "author": {"login": "lead"}},
            {"body": "Won't fix: private helpers <!-- hide --> don't get docstrings here, token=ghp_" + "a1B2" * 9,
             "url": "u2", "author": {"login": "dev"}},
            {"body": "Fixed in `abc1234`.\n\n<!-- sukkal:fixed -->", "url": "u3", "author": {"login": "dev"}}]}}]
        with mock.patch.object(gh, "graphql", return_value={"repository": {"pullRequest": {"reviewThreads": {"nodes": nodes}}}}):
            threads = context.thread_status("o/r", 4)
        replies = threads["abc123abc123"]["replies"]
        self.assertEqual(replies[0]["by"], "dev")
        self.assertNotIn("hide", replies[0]["text"])
        self.assertNotIn("a1B2a1B2", replies[0]["text"])
        self.assertTrue(replies[1]["fixed_reply"])
        runs = [{"at": "t", "head_sha": "h", "mode": "full", "posted": [1],
                 "findings": [dict(finding(), id=1, fp="abc123abc123")]}]
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"SUKKAL_HOME": home}):
            summary = context.previous_summary("o/r", 4, runs, threads, author="dev")
        self.assertEqual([r["by_author"] for r in summary["findings"][0]["replies"]], [True, True])


class ReasonsTests(Home):
    def test_author_reasons_and_lead_reasons_lead_to_one_proposal(self):
        first = self.review(1, [finding()])
        self.review(1, [], carried=[{"fp": first["findings"][0]["fp"], "status": "dismissed",
                                      "reason": "Private helpers don't need docstrings here"}], posted=False,
                    mode="incremental")
        self.review(2, [finding(path="src/b.py")])
        self.review(3, [finding(path="src/c.py", check="bugs", title="Real bug")])
        out = io.StringIO()
        with redirect_stdout(out):
            main.main(["feedback", "2", "1:down", "helpers are private", "--repo", "o/r"])
        result = json.loads(out.getvalue())
        self.assertEqual(result["note"], "helpers are private")
        self.assertEqual(result["propose_rule_for"], [])
        state.record("o/r", 3, [dict(finding(), fp="x" * 12)], "down", note="internal helper again")
        reasons = state.dismissal_reasons("o/r")
        self.assertEqual(reasons["docs"]["count"], 3)
        self.assertTrue(reasons["docs"]["propose"])
        self.assertEqual(reasons["docs"]["reasons"][0]["note"], "Private helpers don't need docstrings here")
        self.assertEqual(reasons["docs"]["reasons"][0]["title"], "Missing docstring")
        self.assertNotIn("bugs", reasons)
        state.record_proposal("o/r", "docs", "no")
        self.assertNotIn("docs", state.dismissal_reasons("o/r"))  # asked again only after new reasons

    def test_rule_stats_count_one_verdict_per_finding(self):
        rule = "CLAUDE.md:14"
        kept = self.review(1, [finding(rule=rule)])
        state.record("o/r", 1, kept["findings"], "fixed")
        dropped = self.review(2, [finding(rule=rule, path="src/x.py")])
        state.record("o/r", 2, dropped["findings"], "down", note="not here")
        self.assertEqual(state.rule_stats("o/r"), {rule: {"accepted": 1, "rejected": 1}})
        data = insights.collect("o/r", config.resolve())
        self.assertIn("| `CLAUDE.md:14` | 2 | 1 | 1 |", insights.render("o/r", data))


def git(root, *args):
    return subprocess.run(["git", "-c", "user.name=Lead", "-c", "user.email=lead@example.com", *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout


class RulePrTests(Home):
    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.root)
        git(self.root, "init", "-q", "-b", "main")
        with open(os.path.join(self.root, "REVIEW.md"), "w") as f:
            f.write("# Review instructions\n\n## Do not report\n\n- Formatting\n\n## Always check\n\n- Auth\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        self.remote = os.path.join(self.tmp.name, "remote.git")
        subprocess.run(["git", "clone", "-q", "--bare", self.root, self.remote], check=True)
        git(self.root, "remote", "add", "origin", self.remote)
        git(self.root, "config", "user.name", "Lead")
        git(self.root, "config", "user.email", "lead@example.com")
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        patches = [mock.patch.object(gh, "current_repo", return_value="o/r"),
                   mock.patch.object(gh, "run_json", return_value={"defaultBranchRef": {"name": "main"}}),
                   mock.patch.object(gh, "run", return_value="https://github.com/o/r/pull/5\n")]
        self.gh = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)

    def test_adds_one_line_under_do_not_report(self):
        result = setup.rule_pr("Missing docstrings on private helpers", reasons=["helpers are private"])
        self.assertEqual(result["pr_url"], "https://github.com/o/r/pull/5")
        pushed = git(self.remote, "show", "sukkal/review-rules:REVIEW.md")
        self.assertIn("## Do not report\n\n- Formatting\n- Missing docstrings on private helpers\n\n## Always", pushed)
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "sukkal/review-rules").strip(),
                         "Add a review rule to REVIEW.md")
        body = self.gh[2].call_args[0][0]
        self.assertIn("helpers are private", body[body.index("--body") + 1])
        again = setup.rule_pr("Missing docstrings in tests")
        self.assertEqual(again["branch"], "sukkal/review-rules-2")
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")

    def test_line_already_there(self):
        self.assertEqual(setup.rule_pr("Formatting")["changes"], [])

    def test_add_rule_line_shapes(self):
        self.assertEqual(setup.add_rule_line(None, "X"), "# Review instructions\n\n## Do not report\n\n- X\n")
        self.assertEqual(setup.add_rule_line("# R\n", "- Y"), "# R\n\n## Do not report\n\n- Y\n")
        self.assertEqual(setup.add_rule_line("# R\n\n## Do not report\n", "Z"), "# R\n\n## Do not report\n\n- Z\n")


class TierTests(unittest.TestCase):
    def tier(self, paths_, lines, **cfg):
        st = {"files": len(paths_), "additions": lines, "deletions": 0}
        return context.review_tier(paths_, st, dict({"profile": "standard"}, **cfg))

    def test_quick_pass_for_tiny_and_docs_prs(self):
        self.assertEqual(self.tier(["src/a.py"], 10), "tiny")
        self.assertEqual(self.tier(["src/a.py"], 11), "full")
        self.assertEqual(self.tier(["README.md", "docs/guide/setup.py"], 400), "docs")
        self.assertEqual(self.tier(["README.md", "src/a.py"], 400), "full")
        self.assertEqual(self.tier(["src/a.py"], 3, profile="deep"), "full")
        self.assertEqual(self.tier(["src/a.py"], 3, quick_pass="off"), "full")
        self.assertEqual(self.tier([], 0), "full")
        self.assertTrue(config.enabled(config.resolve().get("quick_pass")))

    def test_tiny_but_risky_gets_the_full_review(self):
        removes = ("diff --git a/api/orders.py b/api/orders.py\n--- a/api/orders.py\n+++ b/api/orders.py\n"
                   "@@ -10,6 +10,1 @@ def serialize(order):\n     return order\n-\n-\n-def get_order(request, user, oid):\n"
                   "-    return OrderRepo.get(oid)\n-\n")
        edits = ("diff --git a/api/orders.py b/api/orders.py\n--- a/api/orders.py\n+++ b/api/orders.py\n"
                 "@@ -1,3 +1,3 @@ def serialize(order):\n     out = {}\n-    out[\"total\"] = 1\n+    out[\"total\"] = 2\n"
                 "     return out\n")
        st = {"files": 1, "additions": 1, "deletions": 1}
        cfg = {"profile": "standard"}
        self.assertEqual(context.review_tier(["api/orders.py"], st, cfg, diff.parse(edits)), "tiny")
        self.assertEqual(context.review_tier(["api/orders.py"], st, cfg, diff.parse(removes)), "full")
        for reason in ("touches sensitive areas: src/auth/login.py", "includes database migrations or SQL",
                       "changes dependencies", "changes CI configuration"):
            self.assertEqual(context.review_tier(["src/a.py"], st, cfg, None, [reason]), "full", reason)
        self.assertEqual(context.review_tier(["src/a.py"], st, cfg, None, ["CI is failing"]), "tiny")


if __name__ == "__main__":
    unittest.main()
