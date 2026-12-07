import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import helpers
from unittest import mock
from sukkal_cli import config, post, queue, state


def finding(**kw):
    base = {"check": "bugs", "severity": "major", "title": "Negative refunds allowed", "path": "src/pay.py",
            "line": 2, "evidence": "No check.", "fix": "Add a check.", "confidence": "high"}
    base.update(kw)
    return base


class PostTests(unittest.TestCase):
    def test_selection(self):
        items = [{"id": i} for i in range(1, 6)]
        self.assertEqual(post.parse_selection("1, 3-4", items), [1, 3, 4])
        self.assertEqual(post.parse_selection("all", items), [1, 2, 3, 4, 5])
        self.assertEqual(post.parse_selection("none", items), [])
        with self.assertRaises(post.PostError):
            post.parse_selection("9", items)

    def test_comment_body(self):
        body = post.comment_body(dict(finding(severity="nit", suggestion="x = 1"), fp="abc123abc123"))
        self.assertTrue(body.startswith("**⚪ Nit · bugs** — Nit: Negative refunds allowed"))
        self.assertIn("```suggestion\nx = 1\n```", body)
        self.assertTrue(body.endswith("<!-- sukkal:fp=abc123abc123 -->"))
        custom = post.comment_body(dict(finding(), fp="f" * 12, comment="Texte traduit"))
        self.assertTrue(custom.startswith("Texte traduit"))

    def test_payload_places_lines_and_moves_others_to_body(self):
        items = state.normalize_findings([
            finding(),                                              # line 2: added line
            finding(title="Range in one hunk", line=2, end_line=4, suggestion="a\nb\nc"),
            finding(title="Range across hunks", line=4, end_line=22, suggestion="nope"),
            finding(title="Outside diff", line=10),
            finding(title="Other file", path="nowhere.py", line=1),
        ])
        payload, outside = post.build_payload(items, helpers.PATCH, "sha123", intro="Thanks!")
        comments = payload["comments"]
        self.assertEqual(payload["commit_id"], "sha123")
        self.assertEqual([c["line"] for c in comments], [2, 4, 4])
        self.assertEqual((comments[1]["start_line"], comments[1]["side"]), (2, "RIGHT"))
        self.assertNotIn("start_line", comments[2])
        self.assertNotIn("```suggestion", comments[2]["body"])  # dropped: range crosses hunks
        self.assertEqual([f["title"] for f in outside], ["Outside diff", "Other file"])
        self.assertTrue(payload["body"].startswith("Thanks!"))
        self.assertIn("`src/pay.py:10`", payload["body"])


class QueueTests(unittest.TestCase):
    def pr(self, reviews=(), commit_at="2026-11-08T10:00:00Z", ci="SUCCESS"):
        return {"commits": {"nodes": [{"commit": {"committedDate": commit_at, "statusCheckRollup": {"state": ci}}}]},
                "reviews": {"nodes": [{"author": {"login": who}, "state": st, "submittedAt": at}
                                      for who, st, at in reviews]}}

    def test_blocking(self):
        self.assertEqual(queue.blocking(self.pr(), "lead", True), ("me", "waiting for your first review"))
        self.assertEqual(queue.blocking(self.pr(ci="FAILURE"), "lead", True)[0], "author")
        asked = self.pr(reviews=[("lead", "CHANGES_REQUESTED", "2026-11-08T11:00:00Z")])
        self.assertEqual(queue.blocking(asked, "lead", False), ("author", "waiting for the changes you requested"))
        pushed = self.pr(reviews=[("lead", "COMMENTED", "2026-11-08T09:00:00Z")])
        self.assertEqual(queue.blocking(pushed, "lead", False), ("me", "new commits since your review"))
        done = self.pr(reviews=[("lead", "APPROVED", "2026-11-08T11:00:00Z")])
        self.assertEqual(queue.blocking(done, "lead", False)[0], "none")

    def test_sort_and_digest(self):
        rows = [
            {"waiting_on": "author", "risk": "high", "risk_score": 9, "waiting_hours": 50},
            {"waiting_on": "me", "risk": "low", "risk_score": 0, "waiting_hours": 30},
            {"waiting_on": "me", "risk": "high", "risk_score": 5, "waiting_hours": 2},
        ]
        ordered = queue.sort_rows(rows)
        self.assertEqual([(r["waiting_on"], r["risk_score"]) for r in ordered], [("me", 5), ("me", 0), ("author", 9)])
        for i, r in enumerate(ordered):
            r.update(repo="o/r", number=i, title="T", reason="why", effort_minutes=10, url="u")
        text = queue.digest(ordered, stale_hours=24)
        self.assertIn("2 PRs waiting for your review (~20 min) — 1 high risk, 1 waiting over 24h", text)
        self.assertIn("no pull requests", queue.digest([]))


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("SUKKAL_HOME")
        os.environ["SUKKAL_HOME"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("SUKKAL_HOME", None)
        else:
            os.environ["SUKKAL_HOME"] = self.old
        self.tmp.cleanup()

    def test_fingerprint_is_stable(self):
        a = state.fingerprint(finding(title="Negative refunds  allowed!"))
        b = state.fingerprint(finding(title="negative refunds allowed", line=99))
        self.assertEqual(a, b)
        self.assertNotEqual(a, state.fingerprint(finding(path="other.py")))

    def test_suggestion_written_as_an_object(self):
        code = {"line": 2, "end_line": 2, "code": "    if amount < 0: raise ValueError"}
        same_lines, other_lines = state.normalize_findings([
            finding(suggestion=code), finding(suggestion=dict(code, line=7, end_line=7))])
        self.assertEqual(same_lines["suggestion"], code["code"])
        self.assertIsNone(other_lines["suggestion"])  # would replace the wrong lines
        self.assertIsNone(state.normalize_findings([finding(suggestion=["x"])])[0]["suggestion"])
        self.assertIsNone(state.normalize_findings([finding(suggestion="")])[0]["suggestion"])
        body = post.comment_body(dict(same_lines, fp="f"))
        self.assertIn("```suggestion\n    if amount < 0: raise ValueError\n```", body)

    def test_normalize_rejects_bad_findings(self):
        with self.assertRaises(ValueError):
            state.normalize_findings([{"check": "bugs"}])
        with self.assertRaises(ValueError):
            state.normalize_findings([finding(severity="blocker")])

    def test_save_post_feedback_and_mute(self):
        repo = "o/r"
        run = state.save_run(repo, 7, {"head_sha": "a", "findings": [finding(), finding(check="tests", title="t")]})
        self.assertEqual([f["id"] for f in run["findings"]], [1, 2])
        state.mark_posted(repo, 7, [1], {"id": 5})
        self.assertEqual(state.latest_run(repo, 7)["posted"], [1])
        cfg = config.resolve(repo={"learning": {"min_ratings": 3, "min_useful_rate": 0.5}})
        tests_finding = run["findings"][1]
        for _ in range(3):
            state.record(repo, 7, [tests_finding], "down")
        self.assertEqual(state.muted_checks(repo, cfg), ["tests"])
        self.assertIn(tests_finding["fp"], state.dismissed_fingerprints(repo, 7))
        self.assertEqual(state.reset_check(repo, "tests"), 3)
        self.assertEqual(state.muted_checks(repo, cfg), [])

    def test_dropped_candidates_are_kept_apart_from_findings(self):
        repo = "o/r"
        dropped = [dict(finding(title="Handled already"), stage="verifier", reason="Handled at x.py:9"),
                   dict(finding(title="Leaked key"), stage="odd", evidence='api_key = "sk_live_abcdefghijkl"'),
                   {"stage": "verifier"}]
        run = state.save_run(repo, 11, {"head_sha": "a", "findings": [finding()], "dropped": dropped})
        self.assertEqual([f["title"] for f in run["findings"]], [finding()["title"]])
        self.assertEqual([d["title"] for d in run["dropped"]], ["Handled already", "Leaked key"])
        self.assertEqual(run["dropped"][0]["reason"], "Handled at x.py:9")
        self.assertEqual(run["dropped"][1]["stage"], "verifier")  # unknown stage → verifier
        self.assertNotIn("sk_live_abcdefghijkl", json.dumps(run["dropped"]))
        self.assertNotIn("id", run["dropped"][0])  # can't be picked for posting
        many = [dict(finding(title=f"t{i}"), stage="duplicate") for i in range(150)]
        self.assertEqual(len(state.save_run(repo, 12, {"head_sha": "a", "findings": [], "dropped": many})["dropped"]),
                         state.MAX_DROPPED)
        self.assertEqual(state.save_run(repo, 13, {"head_sha": "a", "findings": []})["dropped"], [])

    def test_rereview_learns_from_carried_status(self):
        repo = "o/r"
        first = state.save_run(repo, 8, {"head_sha": "a", "findings": [finding(), finding(title="b")]})
        state.mark_posted(repo, 8, [1, 2], {})
        fps = [f["fp"] for f in first["findings"]]
        state.save_run(repo, 8, {"head_sha": "b", "findings": [],
                                 "carried": [{"fp": fps[0], "status": "fixed"}, {"fp": fps[1], "status": "dismissed"}]})
        stats = state.feedback_stats(repo, config.resolve())
        self.assertEqual((stats["bugs"]["fixed"], stats["bugs"]["dismissed"]), (1, 1))

    def test_findings_still_open_from_earlier_reviews(self):
        repo = "acme/api"
        state.save_run(repo, 9, {"head_sha": "a1", "findings": [finding(title="A"), finding(title="B")]})
        fp_a, fp_b = (f["fp"] for f in state.latest_run(repo, 9)["findings"])
        # Re-review 1: A fixed, B still open, nothing new.
        state.save_run(repo, 9, {"head_sha": "b2", "mode": "incremental", "findings": [],
                                 "carried": [{"fp": fp_a, "status": "fixed"}, {"fp": fp_b, "status": "open"}]})
        # Re-review 2 only saw the delta and carried nothing: B is still open as far as Sukkal knows.
        state.save_run(repo, 9, {"head_sha": "c3", "mode": "incremental", "findings": [finding(title="C", severity="nit")]})
        runs = state.load_pr(repo, 9)["runs"]
        self.assertEqual(sorted(e["finding"]["title"] for e in state.open_findings(runs)), ["B", "C"])
        self.assertEqual([f["title"] for f in post.still_blocking(repo, 9, runs)], ["B"])
        # The lead says B was wrong: it no longer blocks a pass.
        state.record(repo, 9, [runs[0]["findings"][1]], "down")
        self.assertEqual(post.still_blocking(repo, 9, runs), [])
        # A full review starts over.
        state.save_run(repo, 9, {"head_sha": "d4", "mode": "full", "findings": []})
        self.assertEqual(state.open_findings(state.load_pr(repo, 9)["runs"]), [])

    def test_pass_is_refused_while_an_earlier_finding_is_open(self):
        repo = "acme/api"
        state.save_run(repo, 4, {"head_sha": "a1", "findings": [finding()]})
        fp = state.latest_run(repo, 4)["findings"][0]["fp"]
        state.save_run(repo, 4, {"head_sha": "b2", "mode": "incremental", "findings": [],
                                 "carried": [{"fp": fp, "status": "open"}]})
        with mock.patch.object(post.gh, "run_json", return_value={"headRefOid": "b2"}), \
                mock.patch.object(post, "update_marked") as update:
            with self.assertRaisesRegex(post.PostError, "still open"):
                post.post_pass(repo, 4)
            update.assert_not_called()
            state.save_run(repo, 4, {"head_sha": "b2", "mode": "incremental", "findings": [],
                                     "carried": [{"fp": fp, "status": "fixed"}]})
            update.return_value = {"comment_url": "u", "updated": False}
            self.assertTrue(post.post_pass(repo, 4)["passed"])

    def test_runs_are_capped(self):
        for i in range(25):
            state.save_run("o/r", 9, {"head_sha": str(i), "findings": []})
        self.assertEqual(len(state.load_pr("o/r", 9)["runs"]), 20)


class WaitingSinceTests(unittest.TestCase):
    def test_latest_request_for_me(self):
        now = datetime.now(timezone.utc)
        old, new = (now - timedelta(hours=10)).isoformat(), (now - timedelta(hours=2)).isoformat()
        pr = {"createdAt": old, "timelineItems": {"nodes": [
            {"__typename": "ReviewRequestedEvent", "createdAt": old, "requestedReviewer": {"login": "lead"}},
            {"__typename": "ReviewRequestedEvent", "createdAt": new, "requestedReviewer": {"login": "lead"}},
            {"__typename": "ReviewRequestedEvent", "createdAt": new, "requestedReviewer": {"login": "other"}}]}}
        self.assertEqual(queue.waiting_since(pr, "lead").isoformat(), new)


if __name__ == "__main__":
    unittest.main()


class PassAndRedactTests(unittest.TestCase):
    def test_redact_masks_secret_values(self):
        self.assertEqual(state.redact('API_KEY = "sk_live_51Hx9QeTinyShopRealKey7Zp2"'), 'API_KEY = "•••"')
        self.assertEqual(state.redact('db_password = "Sup3rSecretPassw0rd!"'), 'db_password = "•••"')
        self.assertEqual(state.redact("token ghp_9xQ2LmTinyShopStatusToken4kV7Rz here"), "token ghp_••• here")
        self.assertEqual(state.redact("page_size = 20"), "page_size = 20")
        saved = state.normalize_findings([finding(code='KEY = "sk_live_abcdefgh12345678"')])
        self.assertNotIn("abcdefgh", saved[0]["code"])

    def test_redact_masks_env_files_urls_and_known_key_formats(self):
        masked = {
            "API_KEY=abcd1234efgh5678": "API_KEY=•••",
            "export DB_PASSWORD=hunter2hunter2": "export DB_PASSWORD=•••",
            "aws_secret_access_key = wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY": "aws_secret_access_key = •••",
            "password: hunter2hunter2  # prod": "password: •••  # prod",
            "url = postgres://admin:S3cretPass@db.example.com/app": "url = postgres://admin:•••@db.example.com/app",
            "client = Anthropic(api_key=sk-ant-api03-AbCdEf123456789)": "client = Anthropic(api_key=sk-a•••)",
            "OPENAI=sk-proj-AbC123dEf456GhI789jkl": "OPENAI=sk-p•••",
            "GITLAB=glpat-AbCdEfGhIjKlMnOpQrSt12": "GITLAB=glpa•••",
            "MIIEowIBAAKCAQEA7bq98WdSg3N2kqLz9vXYp0wT1u5qRZ8cL3mN4oPqR2sT": "•••",
        }
        for text, expected in masked.items():
            self.assertEqual(state.redact(text), expected, text)
        for code in ("token = get_token()", 'password = request.form["password"]', "API_KEY = settings.API_KEY",
                     'api_key = os.environ["API_KEY"]', "password: string;", "TOKEN_TTL=3600",
                     "SECRET_KEY=${SECRET_KEY}", "MAX_TOKENS=4096", "author: zain2026x",
                     "commit 3f2a9c1e5b7d4a6f8e0c2b4d6f8a0c2e4b6d8f0a"):
            self.assertEqual(state.redact(code), code, code)

    def test_pass_rules(self):
        items = [finding(severity="nit"), finding(severity="major", pre_existing=True)]
        self.assertEqual(post.blocking_findings(items), [])
        self.assertEqual(len(post.blocking_findings([finding(severity="minor")])), 1)
        text = post.pass_text("en", ["bugs", "security"], "abcdef123456")
        self.assertIn("Code review passed", text)
        self.assertIn("(bugs, security)", text)
        self.assertIn("`abcdef1`", text)
        self.assertIn("left to the team lead", text)
        self.assertIn("قائد الفريق", post.pass_text("ar", [], "abcdef1"))


class UpdateMarkedTests(unittest.TestCase):
    def comments(self):
        return [{"id": 1, "user": {"login": "someone", "type": "User"}, "body": "quoting <!-- sukkal:pass -->"},
                {"id": 2, "user": {"login": "lead", "type": "User"}, "body": "old pass\n\n<!-- sukkal:pass -->"},
                {"id": 3, "user": {"login": "github-actions[bot]", "type": "Bot"}, "body": "x <!-- sukkal:pass -->"}]

    def calls(self, me):
        api = mock.Mock(side_effect=lambda path, **kw: self.comments() if kw.get("method", "GET") == "GET"
                        else {"html_url": path})
        viewer = mock.Mock(return_value=me) if me else mock.Mock(side_effect=post.gh.GhError("no /user"))
        with mock.patch.object(post.gh, "api", api), mock.patch.object(post.gh, "viewer", viewer):
            result = post.update_marked("acme/api", 5, post.PASS_MARKER, "passed")
        return result, api

    def test_updates_only_its_own_comment_and_reads_every_page(self):
        result, api = self.calls("lead")
        self.assertTrue(api.call_args_list[0].kwargs.get("paginate"))
        self.assertEqual(result, {"comment_url": "repos/acme/api/issues/comments/2", "updated": True})

    def test_a_token_that_cant_read_user_matches_bot_comments(self):
        result, _ = self.calls(None)
        self.assertEqual(result["comment_url"], "repos/acme/api/issues/comments/3")


class SettleCarriedTests(unittest.TestCase):
    def test_resolved_but_open_becomes_dismissed(self):
        carried = [{"fp": "a", "status": "open"}, {"fp": "b", "status": "open"}, {"fp": "c", "status": "fixed"}]
        self.assertEqual([c["status"] for c in state.settle_carried(carried, {"a", "c"})], ["dismissed", "open", "fixed"])


class InitTests(unittest.TestCase):
    def test_init_keeps_agents_md_instead_of_adding_claude_md(self):
        from sukkal_cli import setup
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "AGENTS.md"), "w") as f:
                f.write("# Rules\n")
            with mock.patch.object(setup, "repo_root", return_value=root):
                result = setup.init()
            self.assertFalse(os.path.exists(os.path.join(root, "CLAUDE.md")))
            self.assertIn(".sukkal/config.yaml", result["created"])
            self.assertTrue(any(k.startswith("AGENTS.md") for k in result["kept"]))
