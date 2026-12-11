import unittest
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import context, diff, gh


class PrPatchTests(unittest.TestCase):
    def test_falls_back_to_per_file_patches_when_the_diff_is_too_large(self):
        files = [{"filename": "a.py", "status": "modified", "patch": "@@ -1 +1 @@\n-x\n+y"},
                 {"filename": "logo.png", "status": "added"},
                 {"filename": "new.py", "status": "added", "patch": "@@ -0,0 +1 @@\n+z"}]
        warnings = []
        too_large = gh.GhError("HTTP 406: Sorry, the diff exceeded the maximum number of files (300).")
        with mock.patch.object(gh, "run", side_effect=too_large), mock.patch.object(gh, "api", return_value=files):
            patch = context.pr_patch("o/r", 5, warnings)
        self.assertEqual(list(diff.parse(patch)), ["a.py", "new.py"])
        self.assertEqual(diff.parse(patch)["new.py"]["status"], "added")
        self.assertTrue(any("very large" in w for w in warnings))

    def test_other_errors_are_not_swallowed(self):
        with mock.patch.object(gh, "run", side_effect=gh.GhError("HTTP 404: Not Found")):
            with self.assertRaises(gh.GhError):
                context.pr_patch("o/r", 5, [])


class UnreadableCiTests(unittest.TestCase):
    def test_a_token_that_cant_read_checks_still_gets_the_pr(self):
        denied = gh.GhError("GraphQL: Resource not accessible by integration "
                            "(repository.pullRequest.statusCheckRollup.nodes.0.commit.statusCheckRollup)")
        calls = []

        def run_json(args):
            calls.append(args[-1])
            if "statusCheckRollup" in args[-1]:
                raise denied
            return {"number": 7, "headRefOid": "abc"}

        warnings = []
        with mock.patch.object(gh, "run_json", side_effect=run_json):
            pr = context.fetch_pr("o/r", 7, warnings)
        self.assertEqual(pr, {"number": 7, "headRefOid": "abc", "statusCheckRollup": None})
        self.assertNotIn("statusCheckRollup", calls[1])
        self.assertIn("checks: read", warnings[0])

    def test_other_errors_still_stop(self):
        with mock.patch.object(gh, "run_json", side_effect=gh.GhError("HTTP 404: Not Found")):
            with self.assertRaisesRegex(gh.GhError, "404"):
                context.fetch_pr("o/r", 7, [])


class NoTaskWarningTests(unittest.TestCase):
    def test_warns_only_when_asked(self):
        tracker = {"tool": "github", "id_pattern": "#[0-9]+", "if_no_task": "warn"}
        self.assertEqual(len(context.no_task_warning(tracker, None)), 1)
        self.assertEqual(context.no_task_warning(tracker, {"id": "#1"}), [])
        self.assertEqual(context.no_task_warning(dict(tracker, if_no_task="skip"), None), [])
        self.assertEqual(context.no_task_warning(dict(tracker, tool="none"), None), [])


if __name__ == "__main__":
    unittest.main()


class RuleFileTests(unittest.TestCase):
    def test_rule_doc_paths_cover_root_and_parent_folders(self):
        wanted = context.rule_doc_paths(["services/payments/refund.py"])
        for path in ("CLAUDE.md", "AGENTS.md", "services/CLAUDE.md", "services/AGENTS.md",
                     "services/payments/CLAUDE.md", "services/payments/AGENTS.md"):
            self.assertIn(path, wanted)
        self.assertTrue(context.is_rule_doc("web/AGENTS.md"))
        self.assertFalse(context.is_rule_doc("docs/AGENTS.md.bak"))

    def test_remote_files_include_agents_md_from_the_base_branch(self):
        tree = {"tree": [{"path": p, "type": "blob"} for p in
                         ("AGENTS.md", "api/CLAUDE.md", "web/AGENTS.md", "README.md", ".sukkal/config.yaml")]}
        fetched = []

        def raw(path, ref=None):
            fetched.append((path.split("/contents/", 1)[1], ref))
            return "text"

        with mock.patch.object(gh, "api", return_value=tree), mock.patch.object(gh, "api_raw", side_effect=raw):
            files = context.remote_repo_files("o/r", "base-sha", ["api/orders.py"])
        self.assertEqual(sorted(files), [".sukkal/config.yaml", "AGENTS.md", "api/CLAUDE.md"])
        self.assertTrue(all(ref == "base-sha" for _, ref in fetched))


class SetupTipTests(unittest.TestCase):
    def setUp(self):
        import os
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"SUKKAL_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_shown_once_for_a_repo_without_rules_or_settings(self):
        from sukkal_cli import config
        cfg = config.resolve()
        self.assertIn("/sukkal:config", context.setup_tip("o/r", {}, cfg))
        self.assertIsNone(context.setup_tip("o/r", {}, cfg))      # second review: no tip
        self.assertIsNotNone(context.setup_tip("o/other", {}, cfg))  # other repos still get it once

    def test_not_shown_when_the_repo_is_set_up_or_tips_are_off(self):
        from sukkal_cli import config
        cfg = config.resolve()
        self.assertIsNone(context.setup_tip("o/a", {"AGENTS.md": "rules"}, cfg))
        self.assertIsNone(context.setup_tip("o/b", {"api/CLAUDE.md": "rules"}, cfg))
        self.assertIsNone(context.setup_tip("o/c", {".sukkal/config.yaml": "profile: quick"}, cfg))
        self.assertIsNone(context.setup_tip("o/d", {}, config.resolve(personal={"tips": False})))


class BigRepoTests(unittest.TestCase):
    def test_custom_checks_load_when_the_tree_is_truncated(self):
        def api(path, **kw):
            if "git/trees" in path:
                return {"tree": [], "truncated": True}
            return [{"type": "file", "path": ".sukkal/checks/money.md"}, {"type": "dir", "path": ".sukkal/checks/x"}]

        def raw(path, ref=None):
            return "rule" if path.endswith("/.sukkal/checks/money.md") else None

        with mock.patch.object(gh, "api", api), mock.patch.object(gh, "api_raw", raw):
            files = context.remote_repo_files("a/b", "sha1", ["src/x.py"])
        self.assertEqual(list(files), [".sukkal/checks/money.md"])


class BundleFilesTests(unittest.TestCase):
    def test_bundle_lists_every_file_by_path(self):
        import os
        import tempfile
        from sukkal_cli import checks
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"SUKKAL_HOME": home}):
            ctx = {"warnings": []}
            check_defs = {"bugs": checks.builtin()["bugs"]}
            context.write_bundle("o/r", 5, ctx, "diff text", ["group one", "group two"], {"AGENTS.md": "rules"},
                                 check_defs, "severity", {"findings": []})
            files = ctx["files_in_bundle"]
            for key in ("context", "numbered_diff", "severity", "previous"):
                self.assertTrue(os.path.isfile(files[key]), key)
            self.assertEqual(len(files["groups"]), 2)
            self.assertTrue(all(os.path.isfile(p) and p.endswith(".txt") for p in files["groups"]))
            self.assertTrue(os.path.isfile(files["checks"]["bugs"]))
            self.assertTrue(files["docs"][0].replace(os.sep, "/").endswith("docs/AGENTS.md"))
